"""Issue-paired marginal effects and interaction in the two-paragraph experiment."""

from collections import defaultdict
import csv
import json
from pathlib import Path
import random
from statistics import quantiles
import math

ARMS = ("plain", "edit", "group", "both")


def clusters(rows, expected=36):
    tasks = defaultdict(lambda: {a: [0, 0, 0, 0, 0] for a in ARMS})
    seen = set()
    for r in rows:
        t, a, rep = r["task"], r["arm"], int(r["rep"])
        key = (t, a, rep)
        if (
            key in seen
            or rep not in (1, 2, 3)
            or a not in ARMS
            or r["passed"] not in ("0", "1")
        ):
            raise ValueError(f"Bad trial {key}")
        seen.add(key)
        amount = float(r["observed_usd"])
        if (
            not math.isfinite(amount)
            or amount < 0
            or int(r["requests"]) <= 0
            or int(r["metered"]) != int(r["requests"])
        ):
            raise ValueError(f"Invalid meter {key}")
        cells = tasks[t][a]
        for i, v in enumerate(
            (
                amount,
                int(r["passed"]),
                int(r["requests"]),
                int(r["tools"]),
                int(r["requests"]) - int(r["metered"]),
            )
        ):
            cells[i] += v
    if len(tasks) != expected or len(seen) != expected * 12:
        raise ValueError(f"Expected complete {expected}-issue design")
    return [tuple(tasks[t][a] for a in ARMS) for t in sorted(tasks)]


def combine(*vectors):
    return tuple(map(sum, zip(*vectors)))


def effects(sample):
    p, e, g, b = totals = [combine(*part) for part in zip(*sample)]
    if not all(v[1] for v in totals):
        raise ValueError("Undefined cost per fix")
    pairs = {
        "edit": (combine(e, b), combine(p, g)),
        "group": (combine(g, b), combine(p, e)),
        "both_vs_plain": (b, p),
    }

    def cost(v):
        return v[0] / v[1]

    result = {}
    for name, (left, right) in pairs.items():
        attempts = len(sample) * (3 if name == "both_vs_plain" else 6)
        result[name] = dict(
            cost_pct=100 * (cost(left) / cost(right) - 1),
            pass_pp=100 * (left[1] - right[1]) / attempts,
            requests_pct=100 * (left[2] / right[2] - 1),
            tools_pct=100 * (left[3] / right[3] - 1),
        )
    result["interaction"] = dict(
        cost_pct=100 * (cost(b) * cost(p) / (cost(e) * cost(g)) - 1)
    )
    return totals, result


def summarize(rows, draws=10000, *, expected=36):
    sample = clusters(rows, expected)
    totals, point = effects(sample)
    rng = random.Random(2026121901)
    sims = [effects(rng.choices(sample, k=len(sample)))[1] for _ in range(draws)]
    result = {}
    for name, metrics in point.items():
        result[name] = {}
        for metric, value in metrics.items():
            n = 80 if name in ("edit", "group") and metric == "cost_pct" else 40
            bounds = quantiles([s[name][metric] for s in sims], n=n, method="inclusive")
            result[name][metric] = dict(
                estimate=value, level=1 - 2 / n, interval=[bounds[0], bounds[-1]]
            )
    raw = {
        arm: dict(
            usd=v[0],
            passed=v[1],
            requests=v[2],
            tools=v[3],
            unmetered=v[4],
            usd_per_fix=v[0] / v[1],
        )
        for arm, v in zip(ARMS, totals)
    }
    return dict(seed=2026121901, draws=draws, arms=raw, effects=result)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path, nargs="+")
    parser.add_argument(
        "--issues", type=int, choices=(4, 29, 36, 65, 69, 70), default=36
    )
    args = parser.parse_args()
    rows = []
    for source in args.csv:
        with source.open() as stream:
            rows.extend(csv.DictReader(stream))
    print(json.dumps(summarize(rows, expected=args.issues), indent=2, allow_nan=False))
