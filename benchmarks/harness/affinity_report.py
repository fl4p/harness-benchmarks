"""Offline paired analysis for affinity_probe.py. Resample whole pairs within effort."""

import argparse
import csv
import json
import math
from pathlib import Path
import random
from statistics import median, quantiles

from affinity_probe import ARMS, TURNS, schedule
from boundary_report import require

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples/affinity.csv"


def load(path, pairs, seed):
    plan = schedule(pairs, seed)
    with path.open() as fp:
        rows = list(csv.DictReader(fp))
    require(len(rows) == pairs * 2 * TURNS, "incomplete comparison")
    result = []
    it = iter(rows)
    for i, (effort, first) in enumerate(plan, 1):
        inputs = None
        pair = {}
        for arm in sorted(ARMS, key=lambda a: a != first):
            group = []
            for n in range(1, TURNS + 1):
                r = next(it)
                require(
                    (int(r["pair"]), r["arm"], r["effort"], int(r["turn"]))
                    == (i, arm, effort, n),
                    "unexpected schedule",
                )
                for k in ("input", "cached", "output"):
                    r[k] = int(r[k])
                for k in ("seconds", "first_s"):
                    r[k] = float(r[k])
                require(
                    0 <= r["cached"] <= r["input"]
                    and 0 < r["output"] <= 24
                    and 0 < r["first_s"] <= r["seconds"] < math.inf,
                    "invalid observation",
                )
                group.append(r)
            lengths = [r["input"] for r in group]
            require(
                lengths[0] > 0
                and lengths == sorted(set(lengths))
                and (inputs is None or inputs == lengths),
                "unmatched input",
            )
            inputs = lengths
            require(
                group[0]["cached"] == 0
                and all(b["cached"] <= a["input"] for a, b in zip(group, group[1:])),
                "unexpected credit for fresh history",
            )
            sums = {
                k: sum(r[k] for r in group)
                for k in ("input", "cached", "output", "first_s", "seconds")
            }
            uncached = sums["input"] - sums["cached"]
            pair[arm] = dict(
                **sums,
                uncached=uncached,
                zeros=sum(not r["cached"] for r in group[1:]),
                near=sum(
                    a["input"] - b["cached"] <= 130 for a, b in zip(group, group[1:])
                ),
                usd=(uncached * 0.15 + sums["cached"] * 0.003 + sums["output"] * 0.60)
                / 1e6,
            )
        result.append((effort, pair))
    return result


def compare(pairs, draws=5000):
    def total(arm, k):
        return math.fsum(p[arm][k] for _, p in pairs)

    stats = {arm: {k: total(arm, k) for k in pairs[0][1][arm]} for arm in ARMS}
    largest = max(
        range(len(pairs)),
        key=lambda i: abs(
            pairs[i][1]["affinity"]["uncached"] - pairs[i][1]["plain"]["uncached"]
        ),
    )
    stats["largest_gap_pair_in_subset"] = largest + 1
    slowest = max(
        range(len(pairs)), key=lambda i: sum(pairs[i][1][a]["seconds"] for a in ARMS)
    )
    stats["slowest_pair_in_subset"] = slowest + 1
    # Reuse the paired resamples for all outcomes.
    groups = [
        [i for i, (e, _) in enumerate(pairs) if e == level] for level in ("high", "low")
    ]
    rng = random.Random(9217)
    samples = [
        sum((rng.choices(g, k=len(g)) for g in groups if g), []) for _ in range(draws)
    ]
    for k in ("uncached", "usd", "first_s", "seconds"):
        a, b = ([p[arm][k] for _, p in pairs] for arm in ARMS)

        def delta(indices):
            return 100 * (sum(b[i] for i in indices) / sum(a[i] for i in indices) - 1)

        ci = quantiles([delta(s) for s in samples], n=40, method="inclusive")
        stats[k] = dict(
            change_pct=delta(range(len(a))),
            interval=[ci[0], ci[-1]],
            lower=sum(y < x for x, y in zip(a, b)),
            higher=sum(y > x for x, y in zip(a, b)),
            tied=sum(y == x for x, y in zip(a, b)),
            median_paired_delta=median(y - x for x, y in zip(a, b)),
            without_largest_gap_pct=delta([i for i in range(len(a)) if i != largest]),
            without_slowest_pct=delta([i for i in range(len(a)) if i != slowest]),
        )
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path, nargs="?", default=DATA)
    p.add_argument("--pairs", type=int, default=32)
    p.add_argument("--seed", type=int, default=18122026)
    args = p.parse_args()
    pairs = load(args.path, args.pairs, args.seed)
    print(
        json.dumps(
            {
                level: compare([p for p in pairs if level in ("all", p[0])])
                for level in ("all", "high", "low")
            },
            indent=2,
            allow_nan=False,
        )
    )
