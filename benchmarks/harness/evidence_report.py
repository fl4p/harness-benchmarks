"""Audit one frozen phase per process and combine strategy costs once."""

import csv
import json
from pathlib import Path
import sys

import evidence_run
import evidence_stats
import neighbor_behavior
import rules_report


def export(root):
    evidence_run.setup(root, root.name)
    trials = rules_report.collect(root)
    observed = {}
    for row in neighbor_behavior.collect([root]):
        key = row["task"], row["arm"]
        if key in observed:
            raise ValueError(f"Duplicate trace {key}")
        observed[key] = row
    for r in trials:
        v = observed.pop((r["task"], r["arm"]))
        if (
            r["rep"] != v["rep"]
            or r["tools"] != v["tool_calls"]
            or r["requests"] != v["requests"]
        ):
            raise ValueError("Trace counts changed")
        r.update(after_write=v["after_write"], inline_assert=v["inline_assert"])
    if observed:
        raise ValueError("Unexpected traces")
    return trials


def strategies(rows):
    cells = {}
    for row in rows:
        k = row["task"], row["arm"]
        if k in cells or row["arm"] not in evidence_stats.ARMS:
            raise ValueError(f"Unexpected or duplicate cell {k}")
        cells[k] = row
    tasks = sorted({t for t, a in cells})
    if not tasks or len(cells) != 3 * len(tasks):
        raise ValueError("Incomplete design")
    for t in tasks:
        for a in evidence_stats.ARMS:
            r = cells[t, a]
            parts = [r]
            if a == "review":
                parts.append(cells[t, "both"])
            yield dict(
                task=t,
                arm=a,
                passed=int(r["passed"]),
                requests=sum(int(v["requests"]) for v in parts),
                tools=sum(int(v["tools"]) for v in parts),
                usd=round(sum(float(v["observed_usd"]) for v in parts), 9),
            )


def write(rows):
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def policy(rows):
    plans = list(strategies(rows))
    triggers = {
        r["task"]
        for r in rows
        if r["arm"] == "both"
        and (int(r["requests"]) >= 30 or int(r["after_write"]) == 0)
    }
    selected = [
        r for r in plans if r["arm"] == ("review" if r["task"] in triggers else "both")
    ]
    baseline = {r["task"]: r["passed"] for r in plans if r["arm"] == "both"}
    passed = sum(r["passed"] for r in selected)
    usd = sum(r["usd"] for r in selected)
    return dict(
        flagged=sorted(triggers),
        tasks=len(selected),
        passed=passed,
        gains=sum(r["passed"] > baseline[r["task"]] for r in selected),
        losses=sum(r["passed"] < baseline[r["task"]] for r in selected),
        requests=sum(r["requests"] for r in selected),
        usd=usd,
        cost_per_pass=usd / passed if passed else None,
    )


if __name__ == "__main__":
    if sys.argv[1] == "export":
        write(export(Path(sys.argv[2]).resolve()))
    else:
        rows = []
        for name in sys.argv[2:]:
            with open(name) as stream:
                rows.extend(csv.DictReader(stream))
        if sys.argv[1] == "combine":
            write(list(strategies(rows)))
        elif sys.argv[1] == "policy":
            print(json.dumps(policy(rows), indent=2, allow_nan=False))
        else:
            raise SystemExit("Expected export, combine or policy")
