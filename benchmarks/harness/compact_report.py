"""Reproduce the five-arm FreeHand and Pi comparisons from a redacted export."""

import argparse
from math import isfinite
from pathlib import Path
import time
from unittest.mock import patch

import compact_audit as audit
import compact_run as exp
import decision_report as measures
from paired_export import check
from paired_stats import DATA, write_csv
import prompt_report
import run
import trial_consistency as stats


def load(data):
    m = run.read(data / "compact-manifest.json")
    check(m["audit_hashes"] == audit.hashes(), "analysis source drift")
    with patch.object(prompt_report, "design", audit.design):
        rows = prompt_report.load(data, exp, "compact")
    for r in rows:
        r["multi_open"] = int(int(r["opening"]) > 1)
        check(
            all(isfinite(float(r[k])) and float(r[k]) >= 0 for k in measures.MEASURES)
            and 0 <= int(r["reasoning"]) <= int(r["output"])
            and int(r["requests"]) == 1 + int(r["turns"])
            and int(r["client_retries"]) == int(r["missing"]) >= 0
            and float(r["api_s"]) <= float(r["worker_s"]) + 0.02,
            "usage or timing mismatch",
        )
    return rows


def match(rows, left, right):
    arms = [[r for r in rows if r["arm"] == arm] for arm in (left, right)]
    keys = [[(r["task"], int(r["repeat"])) for r in arm] for arm in arms]
    expected = {(task, r) for task in exp.ISSUES for r in (1, 2, 3)}
    check(
        keys[0] == keys[1]
        and len(keys[0]) == len(expected)
        and set(keys[0]) == expected,
        "unmatched assignment",
    )
    yield "all", arms
    clean = [
        (a, b)
        for a, b in zip(*arms, strict=True)
        if not int(a["missing"]) and not int(b["missing"])
    ]
    if len(clean) != len(arms[0]):
        check(clean, "no fully metered pairs")
        yield "metered_pairs", list(zip(*clean, strict=True))


def summary(rows):
    passes = sum(r["passed"] for r in rows)
    calls = sum(int(r["tools"]) for r in rows)
    return dict(
        **measures.summary(rows),
        tools_per_pass=calls / passes if passes else None,
        **{
            k: sum(int(r[k]) for r in rows)
            for k in (
                "tools",
                "requests",
                "inputs",
                "cached",
                "uncached",
                "reasoning",
                "output",
                "turns",
                "batched",
                "multi_open",
                "edit_calls",
                "failed_edit_calls",
                "http_errors",
                "cutoffs",
            )
        },
        interrupted_s=sum(float(r["interrupted_s"]) for r in rows),
    )


def analyze(data):
    rows = load(data)
    summaries = []
    for arm in exp.ARMS:
        group = [r for r in rows if r["arm"] == arm]
        for rep in ("all", "1", "2", "3"):
            g = [r for r in group if rep == "all" or r["repeat"] == rep]
            summaries.append(dict(arm=arm, repeat=rep, **summary(g)))
    ratios, effects, primary = [], [], []
    for left, right in exp.CONTRASTS:
        for sample, arms in match(rows, left, right):
            label = dict(left=left, right=right, sample=sample, n=len(arms[0]))
            passed = [sum(r["passed"] for r in group) for group in arms]
            effects.extend(dict(**label, **row) for row in measures.contrasts(arms))
            for row in stats.stats(arms):
                ratios.append(
                    dict(**label, left_pass=passed[0], right_pass=passed[1], **row)
                )
                if sample == "all" and row["metric"] == "usd":
                    primary.append(ratios[-1])
    check(len(primary) == len(exp.CONTRASTS), "comparison coverage")
    for r, p in zip(
        primary, measures.holm([v["swap_p"] for v in primary]), strict=True
    ):
        r["holm_p"] = p
    for name, table in (
        ("summary", summaries),
        ("ratios", ratios),
        ("effects", effects),
    ):
        write_csv(data / f"compact-{name}.csv", table)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--audit", type=Path)
    opt = parser.parse_args()
    with exp.combined():
        if opt.audit:
            audit.export(opt.audit.resolve())
        start = time.monotonic()
        analyze(opt.audit or opt.data)
        print("Analysis seconds", round(time.monotonic() - start, 1))
