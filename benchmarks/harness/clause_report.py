"""Audit and summarize the randomized first-response screen.

Use ROOT --out DIR to export a clean public data file from private captures.
Use clause_first.csv --out DIR to recompute the effects from its public data.
"""

import argparse
from collections import Counter
import csv
from pathlib import Path
import statistics

import numpy as np

import clause_run as trial
import history_fixtures as h
import paired
from paired_export import check
from paired_stats import write_csv
import run

OUTCOMES = ("multi", "calls", "output", "reasoning", "input", "cached", "uncached")
BOOT_SEED = 9132
DRAWS = 30000


def audit(root, out):
    frame = run.read(root / "frame.json")
    mem = (root / "memory").read_text()
    m = run.read(root / "manifest.json")
    expected, _ = trial.design(root, frame, mem)
    check(expected == {k: v for k, v in m.items() if k != "project"}, "manifest drift")
    rows = []
    for i, job in enumerate(m["plan"]):
        response = run.read(trial.path_for(root, i))
        n = response["calls"]
        check(
            type(n) is int
            and n >= 0
            and response["finish"] == ("tool_calls" if n else "stop"),
            "call count",
        )
        check(
            response["model"] == m["model"]
            and response["request_hash"] == m["requests"][i]
            and all(response[k] == v for k, v in job.items()),
            "request association",
        )
        u = response["usage"]
        inp = u["prompt_tokens"]
        output = u["completion_tokens"]
        reasoning = u["completion_tokens_details"]["reasoning_tokens"]
        cached = u["prompt_tokens_details"]["cached_tokens"]
        check(
            all(type(q) is int for q in (inp, output, reasoning, cached))
            and 0 <= cached <= inp
            and 0 <= reasoning <= output
            and inp > 0
            and output > 0
            and u["total_tokens"] == inp + output,
            "invalid usage",
        )
        rows.append(
            dict(
                index=i,
                **job,
                multi=int(n >= 2),
                calls=n,
                output=output,
                reasoning=reasoning,
                input=inp,
                cached=cached,
                uncached=inp - cached,
            )
        )
    check(len(list(root.glob("response-*.json"))) == len(rows), "extra records")
    write_csv(out / "clause_first.csv", rows)
    public = {k: v for k, v in m.items() if k not in ("project", "requests", "plan")}
    public.update(
        failed_attempts=len(list(run.lines(root / "failed.jsonl")))
        if (root / "failed.jsonl").exists()
        else 0,
        data_hash=h.digest((out / "clause_first.csv").read_bytes()),
        report_hash=h.digest(Path(__file__).read_bytes()),
        draws=DRAWS,
        bootstrap_seed=BOOT_SEED,
        primary="multi",
        schema=trial.exp.fingerprint(frame["tools"]),
    )
    paired.save(out / "clause_manifest.json", public)
    return rows


def load(path):
    m = run.read(path.with_name("clause_manifest.json"))
    check(
        m["data_hash"] == h.digest(path.read_bytes())
        and m["factors"] == list(trial.FACTORS),
        "wrong data or factors",
    )
    with path.open() as file:
        return [
            dict(row, **{k: int(row[k]) for k in ("index", *OUTCOMES)})
            for row in csv.DictReader(file)
        ]


def sign_flip(values):
    """Two-sided exact sign-flip tail under sign symmetry across tasks."""
    counts = Counter({0: 1})
    for x in values:
        new = Counter()
        for v, n in counts.items():
            new[v + x] += n
            new[v - x] += n
        counts = new
    return sum(n for v, n in counts.items() if abs(v) >= abs(sum(values))) / (
        2 ** len(values)
    )


def holm(tests):
    ordered = sorted(tests, key=lambda x: x["p_sign_flip"])
    floor = 0
    for i, test in enumerate(ordered):
        floor = max(floor, min(1, (len(ordered) - i) * test["p_sign_flip"]))
        test["p_holm"] = floor


def summarize(rows):
    for i, (r, j) in enumerate(zip(rows, trial.schedule(), strict=True)):
        check(
            r["index"] == i and r["task"] == j["task"] and r["variant"] == j["variant"],
            "schedule mismatch",
        )
        check(
            r["multi"] == int(r["calls"] >= 2)
            and r["calls"] >= 0
            and 0 <= r["cached"] <= r["input"]
            and r["uncached"] == r["input"] - r["cached"]
            and 0 <= r["reasoning"] <= r["output"],
            "bad row",
        )
    tasks = [[r for r in rows if r["task"] == t] for t in trial.ISSUES]
    draws = np.random.default_rng(BOOT_SEED).integers(
        0, len(tasks), size=(DRAWS, len(tasks))
    )
    result = []
    tests = []
    for i, factor in enumerate((*trial.FACTORS, "controls")):
        if factor == "controls":
            groups = [
                [[r for r in block if r["variant"] == v] for v in ("stock", "adapted")]
                for block in tasks
            ]
        else:
            groups = [
                [
                    [
                        r
                        for r in block
                        if r["variant"].isdigit() and r["variant"][i] == v
                    ]
                    for v in "01"
                ]
                for block in tasks
            ]
        width = len(groups[0][0])
        check(
            width == (1 if factor == "controls" else 8)
            and all(len(g) == width for pair in groups for g in pair),
            "unbalanced cells",
        )
        for key in OUTCOMES:
            levels = [[sum(r[key] for r in g) for g in pair] for pair in groups]
            diff = [b - a for a, b in levels]
            delta = np.array(diff) / width
            lo, hi = np.percentile(delta[draws].mean(axis=1), [2.5, 97.5])
            row = dict(
                factor=factor,
                metric=key,
                n_per_side=width * len(tasks),
                off=statistics.mean(a for a, b in levels) / width,
                on=statistics.mean(b for a, b in levels) / width,
                delta=delta.mean(),
                lo=lo,
                hi=hi,
                positive=int((delta > 0).sum()),
                ties=int((delta == 0).sum()),
                negative=int((delta < 0).sum()),
            )
            result.append(row)
            if key == "multi" and factor != "controls":
                row["p_sign_flip"] = sign_flip(diff)
                tests.append(row)
    holm(tests)
    return [
        {
            k: round(float(v), 7) if isinstance(v, (float, np.floating)) else v
            for k, v in r.items()
        }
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
    write_csv(arg.out / "clause_effects.csv", effects)
    for r in effects:
        if r["metric"] == "multi":
            print(r)


if __name__ == "__main__":
    main()
