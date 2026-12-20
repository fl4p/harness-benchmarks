"""Summarize paired trials, retaining all graded failures in cost and time totals."""

import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import json
from math import ceil, comb
from pathlib import Path
from statistics import median

from price import price

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"
ROUTES = ["ultra/pi", "ultra/freehand", "astra/pi", "astra/freehand", "astra/codex"]


def sign_test(wins, losses):
    n = wins + losses
    if not n:
        return None
    tail = sum(comb(n, k) for k in range(min(wins, losses) + 1))
    return min(1.0, 2 * tail / (2**n))


def median_interval(values):
    """Unadjusted two-sided 95% or wider order-statistic interval."""
    xs = sorted(values)
    n = len(xs)
    # Tail mass P(Bin(n, .5) <= k) <= .025.
    tail = 0
    bounds = {}
    for k in range(n // 2):
        tail += comb(n, k)
        if 40 * tail > 2**n:
            break
        bounds = dict(ratio_low=round(xs[k], 5), ratio_high=round(xs[-1 - k], 5))
    return bounds


def summarize(rows):
    completed = [r for r in rows if r["grade"] == "pass"]
    priced = [r for r in rows if r.get("usd")]
    times = sorted(float(r["wall_s"]) for r in rows if r["wall_s"])
    verified = len(completed)
    costs = sum(Decimal(r["usd"]) for r in priced)
    result = dict(
        attempts=len(rows),
        passed=verified,
        priced=len(priced),
        priced_total_usd=costs if priced else None,
    )
    if times and len(times) == len(rows):
        result.update(
            median_s=median(times),
            p95_s=times[ceil(0.95 * len(times)) - 1],
            seconds_per_pass=sum(times) / verified if verified else None,
        )
    if len(priced) == len(rows) and verified:
        result["cost_per_pass"] = costs / verified
    if priced:
        for key in [
            "inputs",
            "cached",
            "output",
            "first_input",
            "tools",
            "requests",
            "reasoning",
            "shell_commands",
        ]:
            values = [int(r[key]) for r in priced if r.get(key)]
            if len(values) == len(priced):
                result["mean_" + key] = sum(values) / len(values)
        result["read_share"] = sum(int(r["cached"]) for r in priced) / sum(
            int(r["inputs"]) for r in priced
        )
    return {
        k: round(v, 8) if isinstance(v, (float, Decimal)) else v
        for k, v in result.items()
    }


SEARCH = ["ultra/freehand-rules", "astra/freehand-rules"]


def load(path, routes=ROUTES):
    with path.open(newline="") as src:
        rows = list(csv.DictReader(src))
    tasks = defaultdict(set)
    counts = Counter()
    for r in rows:
        route = r["model"] + "/" + r["client"]
        if route not in routes or (
            r["grade"] == "pass" and (r["hidden"], r["public"]) != ("pass", "pass")
        ):
            raise ValueError(f"Unexpected route or unsupported pass: {r['order']}")
        tasks[r["group"]].add(r["task"])
        counts[r["task"], route, int(r["repeat"])] += 1
        r.update(price(r))
        r["route"] = route
    if (
        len(rows) != 90 * len(routes)
        or len(tasks) != 6
        or any(len(ts) != 5 for ts in tasks.values())
        or any(
            counts[t, h, i] != 1
            for ts in tasks.values()
            for t in ts
            for h in routes
            for i in [1, 2, 3]
        )
        or len({t for ts in tasks.values() for t in ts}) != 30
    ):
        raise ValueError(
            "Expected 30 distinct tasks × requested routes × three repeats"
        )
    return rows


def compare(rows):
    # The task is the unit. Compare all attempts using the within-task median.
    # Costs with unknown counters cannot be compared. Quality uses the pass count.
    cells = defaultdict(list)
    for r in rows:
        cells[r["task"], r["route"]].append(r)
    comparisons = []
    for a, b in [
        (ROUTES[0], ROUTES[1]),
        (ROUTES[2], ROUTES[3]),
        (ROUTES[2], ROUTES[4]),
        (ROUTES[3], ROUTES[4]),
        (ROUTES[0], ROUTES[2]),
        (ROUTES[1], ROUTES[3]),
        (SEARCH[0], ROUTES[1]),
        (SEARCH[1], ROUTES[3]),
    ]:
        for metric in ("wall_s", "usd", "failures"):

            def value(attempts):
                if len(attempts) != 3:
                    return None
                if metric == "failures":
                    return sum(x["grade"] != "pass" for x in attempts)
                if all(x.get(metric) for x in attempts):
                    return median(Decimal(x[metric]) for x in attempts)

            wins = losses = ties = 0
            ratios = []
            for task in sorted({r["task"] for r in rows}):
                x, y = value(cells[task, a]), value(cells[task, b])
                if x is None or y is None:
                    continue
                wins += x < y
                losses += x > y
                ties += x == y
                if metric != "failures" and y:
                    ratios.append(float(x / y))
            comparisons.append(
                dict(
                    first=a,
                    second=b,
                    metric=metric,
                    wins=wins,
                    losses=losses,
                    ties=ties,
                    excluded=30 - wins - losses - ties,
                    median_ratio=round(median(ratios), 5) if ratios else None,
                    p=sign_test(wins, losses),
                    **median_interval(ratios),
                )
            )
    adjusted = 0.0
    for i, r in enumerate(
        sorted(comparisons, key=lambda x: 1 if x["p"] is None else x["p"])
    ):
        if r["p"] is not None:
            adjusted = max(adjusted, min(1.0, (len(comparisons) - i) * r["p"]))
            r["p_holm"] = adjusted
    return comparisons


def write_csv(path, rows):
    with path.open("w", newline="") as dst:
        writer = csv.DictWriter(
            dst,
            fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input", type=Path, nargs="?", default=DATA / "paired-results.csv"
    )
    parser.add_argument("--out", type=Path, default=DATA)
    parser.add_argument("--search", type=Path, default=DATA / "search-results.csv")
    args = parser.parse_args()
    rows = load(args.input) + load(args.search, SEARCH)
    if len({(r["task"], r["group"]) for r in rows}) != 30:
        raise ValueError("Task set changed")
    summary = []
    for route in ROUTES + SEARCH:
        sub = [r for r in rows if r["route"] == route]
        summary.append(dict(route=route, group="all", **summarize(sub)))
        for group in sorted({r["group"] for r in sub}):
            summary.append(
                dict(
                    route=route,
                    group=group,
                    **summarize([r for r in sub if r["group"] == group]),
                )
            )
    write_csv(args.out / "paired-costs.csv", rows)
    write_csv(args.out / "paired-summary.csv", summary)
    write_csv(args.out / "paired-comparisons.csv", compare(rows))
    print(json.dumps(summarize(rows), default=str))


if __name__ == "__main__":
    main()
