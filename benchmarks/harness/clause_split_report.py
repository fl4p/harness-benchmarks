"""Audit the paragraph split and estimate prespecified task-level contrasts."""

import argparse
import csv
from pathlib import Path
import tempfile
from unittest.mock import patch

import numpy as np

import clause_report as first
import clause_split as split
import history_fixtures as h
import paired
from paired_export import check
from paired_stats import write_csv
import run

SEED = 9134
COMPARISONS = {
    "remove_both": (("11",), ("00",)),
    "remove_transcript": (("10", "11"), ("00", "01")),
    "remove_image": (("01", "11"), ("00", "10")),
}


def audit(root, out):
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(first.trial, "design", split.design),
    ):
        rows = first.audit(root, Path(tmp))
        manifest = run.read(Path(tmp) / "clause_manifest.json")
        manifest.update(
            bootstrap_seed=SEED,
            split_report_hash=h.digest(Path(__file__).read_bytes()),
            registration_hash=h.digest((root / "manifest.json").read_bytes()),
        )
    write_csv(out / "clause_split.csv", rows)
    check(
        h.digest((out / "clause_split.csv").read_bytes()) == manifest["data_hash"],
        "CSV mismatch",
    )
    paired.save(out / "clause_split_manifest.json", manifest)
    return rows


def load(path):
    manifest = run.read(path.with_name("clause_split_manifest.json"))
    check(
        manifest["data_hash"] == h.digest(path.read_bytes())
        and manifest["preregistration"] == split.PREREG,
        "data or design drift",
    )
    with path.open() as f:
        return [
            dict(row, **{k: int(row[k]) for k in ("index", "repeat", *first.OUTCOMES)})
            for row in csv.DictReader(f)
        ]


def summarize(rows):
    for i, (r, j) in enumerate(zip(rows, split.schedule(), strict=True)):
        check(
            r["index"] == i and all(r[k] == v for k, v in j.items()),
            "schedule mismatch",
        )
        check(
            r["multi"] == int(r["calls"] >= 2)
            and r["calls"] >= 0
            and 0 <= r["cached"] <= r["input"]
            and r["input"] > 0
            and r["uncached"] == r["input"] - r["cached"]
            and 0 <= r["reasoning"] <= r["output"]
            and r["output"] > 0,
            "invalid response",
        )
    tasks = [[r for r in rows if r["task"] == task] for task in split.screen.ISSUES]
    draws = np.random.default_rng(SEED).integers(
        0, len(tasks), size=(first.DRAWS, len(tasks))
    )
    result = []
    secondaries = []
    for contrast, arms in COMPARISONS.items():
        groups = [
            [[r for r in task if r["variant"] in side] for side in arms]
            for task in tasks
        ]
        n = 3 * len(arms[0])
        check(all(len(g) == n for pair in groups for g in pair), "unbalanced arms")
        for key in first.OUTCOMES:
            levels = np.array(
                [[sum(r[key] for r in g) for g in pair] for pair in groups]
            )
            raw = levels[:, 1] - levels[:, 0]
            delta = raw / n
            lo, hi = np.percentile(delta[draws].mean(axis=1), [2.5, 97.5])
            row = dict(
                contrast=contrast,
                metric=key,
                n_per_side=n * len(tasks),
                before=float(levels[:, 0].mean() / n),
                after=float(levels[:, 1].mean() / n),
                delta=float(delta.mean()),
                lo=float(lo),
                hi=float(hi),
                positive=int((delta > 0).sum()),
                ties=int((delta == 0).sum()),
                negative=int((delta < 0).sum()),
            )
            result.append(row)
            if key == "multi":
                row["p_sign_flip"] = first.sign_flip(raw.tolist())
                if contrast != "remove_both":
                    secondaries.append(row)
    first.holm(secondaries)
    return [
        {k: round(v, 9) if isinstance(v, float) else v for k, v in r.items()}
        for r in result
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    arg = parser.parse_args()
    arg.out.mkdir(exist_ok=True, parents=True)
    rows = load(arg.input) if arg.input.is_file() else audit(arg.input, arg.out)
    effects = summarize(rows)
    write_csv(arg.out / "clause_split_effects.csv", effects)
    for v in split.ARMS:
        print(v, sum(r["multi"] for r in rows if r["variant"] == v), "/ 96")
    for r in effects:
        if r["metric"] == "multi":
            print(r)


if __name__ == "__main__":
    main()
