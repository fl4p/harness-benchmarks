"""Exploratory equal-study summary of the two FreeHand description experiments."""

from collections import defaultdict
import csv
import json
from math import sqrt
from pathlib import Path
import random

from field_effects import _ci95

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"


def clusters(name, clean=False):
    with (DATA / name).open() as stream:
        rows = list(csv.DictReader(stream))
    old = name == "schema.csv"
    arms = {"base", "lean"} if old else {"required", "optional", "absent"}
    ids = {r["task"] for r in rows}
    keys = [(r["task"], int(r["repeat" if old else "rep"]), r["arm"]) for r in rows]
    if (
        len(ids) != (24 if old else 36)
        or len(keys) != len(set(keys))
        or set(keys) != {(t, i, a) for t in ids for i in (1, 2, 3) for a in arms}
    ):
        raise ValueError(f"Incomplete or duplicate study rows in {name}")
    if not old and any(r["metered"] != r["requests"] for r in rows):
        raise ValueError("Incomplete new meter data")
    skip = {r["pair"] for r in rows if clean and int(r["missing"])}
    issues = defaultdict(lambda: [[0, 0, 0, 0, 0], [0, 0, 0, 0, 0]])
    for r in rows:
        if r["arm"] == "optional" or r.get("pair") in skip:
            continue
        i = int(r["arm"] in ("lean", "absent"))
        totals = issues[r["task"]][i]
        totals[0] += float(r.get("usd") or r["observed_usd"])
        totals[1] += int(r["grade"] == "pass") if "grade" in r else int(r["passed"])
        totals[2] += int(r.get("batched") or r["multi"])
        totals[3] += int(r.get("turns") or r["tool_turns"])
        totals[4] += 1
    return list(issues.values())


def study(sample):
    base, lean = (list(map(sum, zip(*(issue[i] for issue in sample)))) for i in (0, 1))
    return (
        lean[0] * base[1] / (base[0] * lean[1]),
        lean[1] / lean[4] - base[1] / base[4],
        lean[2] / lean[3] - base[2] / base[3],
    )


def combine(a, b):
    x, y = study(a), study(b)
    return (100 * (sqrt(x[0] * y[0]) - 1), 50 * (x[1] + y[1]), 50 * (x[2] + y[2]))


def estimate(clean):
    a = clusters("schema.csv", clean)
    b = clusters("bash-field.csv")
    rng = random.Random(20261218)
    samples = [
        combine(rng.choices(a, k=len(a)), rng.choices(b, k=len(b)))
        for _ in range(10000)
    ]
    return {
        key: dict(estimate=value, ci95=_ci95(draws))
        for key, value, draws in zip(
            ("cost_per_pass_pct", "pass_pp", "batching_pp"),
            combine(a, b),
            zip(*samples),
        )
    }


if __name__ == "__main__":
    print(
        json.dumps(
            dict(all_pairs=estimate(False), metered_pairs=estimate(True)), indent=2
        )
    )
