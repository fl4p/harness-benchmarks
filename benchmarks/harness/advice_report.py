"""Audit the two-order FreeHand transcript-advice experiment on complete repairs."""

import argparse
from math import isfinite
from pathlib import Path
import time

import advice_retry
import advice_run as exp
import decision_report as measures
import history_fixtures as h
import paired
from paired_export import check
from paired_stats import DATA, write_csv
import prompt_report
import run
import trial_consistency as paired_stats

STEM = "advice"


def sources():
    return {
        name: h.digest((run.HERE / name).read_bytes())
        for name in (
            "advice_report.py",
            "advice_retry.py",
            "advice_run.py",
            "decision_report.py",
            "trial_consistency.py",
            "price.py",
            "paired_stats.py",
        )
    }


def audit(root):
    m = run.read(root / "manifest.json")
    exp.verify(m)
    with advice_retry.worker_view(root, m["plan"]):
        prompt_report.export(root, exp, STEM)
    path = root / "advice-manifest.json"
    manifest = run.read(path)
    manifest["audit_hashes"].update(sources())
    paired.save(path, manifest)


def groups(rows):
    by_arm = [[r for r in rows if r["arm"] == a] for a in exp.ARMS]
    ids = [[(r["task"], r["repeat"]) for r in group] for group in by_arm]
    check(
        rows and ids[0] == ids[1] and len(rows) == len(set(ids[0])) * 2,
        "unpaired sample",
    )
    return by_arm


def prepare(rows):
    for r in rows:
        r["multi_open"] = int(int(r["opening"]) > 1)
        check(
            all(isfinite(float(r[k])) and float(r[k]) >= 0 for k in measures.MEASURES)
            and 0 <= int(r["reasoning"]) <= int(r["output"])
            and int(r["requests"]) == 1 + int(r["turns"])
            and int(r["missing"]) >= 0,
            "invalid usage or turns",
        )


def samples(rows):
    yield "all", rows
    for repeat in ("1", "2"):
        yield "round_" + repeat, [r for r in rows if r["repeat"] == repeat]
    missing = {r["pair"] for r in rows if int(r["missing"])}
    if missing:
        full = [r for r in rows if r["pair"] not in missing]
        check(full, "no pairs with complete usage")
        yield "metered_pairs", full


def analyze(data):
    m = run.read(data / "advice-manifest.json")
    exp.verify(m)
    check(
        all(m["audit_hashes"][k] == v for k, v in sources().items()),
        "analysis source changed",
    )
    rows = prompt_report.load(data, exp, STEM)
    prepare(rows)
    summaries, ratios, effects = [], [], []
    for label, selected in samples(rows):
        arms = groups(selected)
        for arm, g in zip(exp.ARMS, arms, strict=True):
            summaries.append(
                dict(
                    sample=label,
                    arm=arm,
                    **measures.summary(g),
                    **{
                        k: sum(int(r[k]) for r in g)
                        for k in (
                            "requests",
                            "tools",
                            "inputs",
                            "cached",
                            "output",
                            "reasoning",
                            "batched",
                            "multi_open",
                            "edit_calls",
                            "failed_edit_calls",
                            "http_errors",
                            "cutoffs",
                        )
                    },
                )
            )
        if label.startswith("round_"):
            continue
        effects.extend(dict(sample=label, **row) for row in measures.contrasts(arms))
        for row in paired_stats.stats(arms):
            ratios.append(
                dict(
                    sample=label,
                    **{
                        k: v
                        for k, v in row.items()
                        if not k.startswith("lower_all_three")
                    },
                )
            )
    for name, table in (
        ("summary", summaries),
        ("ratios", ratios),
        ("effects", effects),
    ):
        write_csv(data / f"advice-{name}.csv", table)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    with exp.combined():
        if args.audit:
            audit(args.audit.resolve())
        start = time.monotonic()
        analyze(args.audit or args.data)
        print("Analysis seconds", round(time.monotonic() - start, 2))
