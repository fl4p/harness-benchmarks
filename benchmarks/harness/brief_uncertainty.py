"""Resample whole paired repair tasks within repository, retaining all three runs."""

from collections import defaultdict
from pathlib import Path
import random
from statistics import median, quantiles

from brief_report import ARMS, ROUNDS, load


def measures(groups):
    totals = []
    for arm in ARMS:
        rows = [r for g in groups for r in g[arm]]
        usd = sum(r["estimated_usd"] for r in rows)
        passed = sum(r["strict"] for r in rows)
        seconds = [r["seconds"] for r in rows]
        totals.append(
            (
                usd,
                usd / passed if passed else None,
                sum(seconds),
                median(seconds),
                sum(r["tools"] for r in rows),
                sum(r["output"] for r in rows),
            )
        )
    return [100 * (b / a - 1) if a and b is not None else None for a, b in zip(*totals)]


def intervals(path, n=10000):
    repos, keys, rows = load(path)
    strata = defaultdict(list)
    for repo, key in sorted(keys):
        strata[repo].append(
            {a: [rows[(repo, key, a, i)] for i in ROUNDS] for a in ARMS}
        )
    rng = random.Random(121422)
    point = measures([g for repo in repos for g in strata[repo]])
    samples = [[] for _ in point]
    for _ in range(n):
        sample = [rng.choice(strata[repo]) for repo in repos for _ in strata[repo]]
        for values, value in zip(samples, measures(sample)):
            if value is not None:
                values.append(value)
    for label, v, values in zip(
        ("USD", "USD/pass", "total s", "median s", "tools", "output"), point, samples
    ):
        if len(values) != n or v is None:
            print(label, "undefined in at least one sample")
            continue
        qs = quantiles(values, n=1000, method="inclusive")
        print(f"{label} {v:+.2f}% [{qs[24]:+.2f}%, {qs[974]:+.2f}%]")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    intervals(parser.parse_args().csv)
