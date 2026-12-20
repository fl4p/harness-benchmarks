"""Exact paired sign-flip sensitivity for absent vs required, conditional on issue symmetry."""

from bisect import bisect_left
from collections import defaultdict
import csv
from decimal import Decimal
import json
from pathlib import Path


def sums(values):
    out = [0]
    for v in values:
        out = [s + v for s in out] + [s - v for s in out]
    return sorted(out)


def probability(values):
    """Two-sided tail including ties. Integer arithmetic avoids threshold roundoff."""
    target = abs(sum(values))
    if not target:
        return 1.0
    k = len(values) // 2
    left, right = sums(values[:k]), sums(values[k:])
    tail = sum(len(right) - bisect_left(right, target - v) for v in left)
    return 2 * tail / (len(left) * len(right))


def analyze(rows):
    tasks = defaultdict(lambda: [0, 0])
    cost = passes = 0
    keys = set()
    for r in rows:
        if r["arm"] == "optional":
            continue
        key = (r["task"], int(r["rep"]), r["arm"])
        if key in keys or r["metered"] != r["requests"]:
            raise ValueError("Repeated or unmetered row")
        keys.add(key)
        amount = Decimal(r["observed_usd"]) * 10**9
        if (
            not amount.is_finite()
            or amount != int(amount)
            or amount < 0
            or r["passed"] not in ("0", "1")
        ):
            raise ValueError("Expected whole nanodollars and a binary grade")
        amount = int(amount)
        passed = int(r["passed"])
        sign = 1 if r["arm"] == "absent" else -1
        cost += amount
        passes += passed
        tasks[r["task"]][0] += sign * amount
        tasks[r["task"]][1] += sign * passed
    if (
        len(tasks) != 36
        or keys
        != {(t, i, a) for t in tasks for i in (1, 2, 3) for a in ("absent", "required")}
        or not passes
    ):
        raise ValueError("Incomplete paired sample or no fixes")
    # Total spend and total successes are invariant to any issue-wise exchange.
    # This score equals twice the cross product of arm spend and opposing passes.
    score = [passes * c - cost * p for c, p in tasks.values()]
    return dict(
        issues=len(tasks), assignments=2 ** len(tasks), two_sided_p=probability(score)
    )


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[2] / "docs/harness-samples/bash-field.csv"
    with path.open() as stream:
        print(json.dumps(analyze(csv.DictReader(stream)), indent=2))
