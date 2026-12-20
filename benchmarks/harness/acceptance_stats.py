"""Recompute paired results from a harness-samples directory using only stdlib."""

import csv
from decimal import Decimal
import json
from pathlib import Path
import re
import sys

from countercheck_stats import sign_test_p

ARMS = ("initial", "old_ordinary", "old_probe", "alone", "ordinary", "probe")
OUTCOMES = ("independent", "full", "joint", "direct")


def analyze(rows, expected=20):
    grouped = {}
    for row in rows:
        t, a = row["task"], row["arm"]
        group = grouped.setdefault(t, {})
        if not t or a not in ARMS or a in group:
            raise ValueError((t, a))
        for k in ("sha", "start", "script"):
            if not re.fullmatch("[0-9a-f]{64}", row[k]):
                raise ValueError(k)
        if a == "initial" and row["start"] != row["sha"]:
            raise ValueError(t)
        scores = {}
        for k in ("full", "direct", "independent", "invalid"):
            if k == "independent" and row[k] == "":
                scores[k] = None
            elif row[k] in ("0", "1"):
                scores[k] = int(row[k])
            else:
                raise ValueError((t, k))
        if scores["full"] > scores["direct"] or (
            scores["invalid"] and (scores["direct"] or scores["independent"])
        ):
            raise ValueError(t)
        scores["joint"] = (
            None
            if scores["independent"] is None
            else scores["independent"] * scores["full"]
        )
        for k in ("revision_usd", "review_usd"):
            amount = Decimal(row[k])
            if not amount.is_finite() or amount < 0:
                raise ValueError(k)
            scores[k] = amount
        for k in ("unmetered", "requests", "tools"):
            if not row[k].isdecimal():
                raise ValueError(k)
            scores[k] = int(row[k])
        if scores["unmetered"] > scores["requests"]:
            raise ValueError(t)
        scores["inputs"] = row["start"], row["script"], scores["independent"] is None
        group[a] = scores
    if len(grouped) != expected:
        raise ValueError("Incomplete issue set")
    for t, group in grouped.items():
        if set(group) != set(ARMS) or len({v["inputs"] for v in group.values()}) != 1:
            raise ValueError(t)
    report = {}
    for arm in ARMS:
        totals = {
            k: sum(g[arm][k] for g in grouped.values())
            for k in (
                "requests",
                "tools",
                "unmetered",
                "invalid",
                "revision_usd",
                "review_usd",
            )
        }
        totals["usd"] = totals["revision_usd"] + totals["review_usd"]
        report[arm] = totals
        for outcome in OUTCOMES:
            subset = [g for g in grouped.values() if g[arm][outcome] is not None]
            counts = dict(n=len(subset), passed=sum(g[arm][outcome] for g in subset))
            controls = ["initial"] if arm != "initial" else []
            if arm in ("ordinary", "probe"):
                controls.append("alone")
            for control in controls:
                delta = [g[arm][outcome] - g[control][outcome] for g in subset]
                gains, losses = delta.count(1), delta.count(-1)
                counts["vs_" + control] = dict(
                    gains=gains,
                    losses=losses,
                    p=sign_test_p(gains, losses) if subset else None,
                )
            totals[outcome] = counts
    return report


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def study(folder):
    rows = read_csv(folder / "acceptance-trials.csv")
    controls = read_csv(folder / "acceptance-controls.csv")
    inputs = read_csv(folder / "countercheck-inputs.csv")
    frozen = {r["task"]: r for r in controls}
    starts = {r["task"]: r["patch_sha256"] for r in inputs}
    if (
        len(controls) != 20
        or len(inputs) != 20
        or len(frozen) != 20
        or set(frozen) != set(starts)
    ):
        raise ValueError("Invalid controls or inputs")
    for row in rows:
        t = row["task"]
        c = frozen[t]
        if (
            row["start"] != starts[t]
            or row["script"] != c["script"]
            or c["base_rc"] != "1"
            or c["reference_rc"] not in ("0", "1")
            or c["eligible"] != str(int(c["reference_rc"] == "0"))
            or bool(row["independent"]) != (c["eligible"] == "1")
        ):
            raise ValueError(t)
    return analyze(rows)


if __name__ == "__main__":
    print(json.dumps(study(Path(sys.argv[1])), default=str, indent=2))
