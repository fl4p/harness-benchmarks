"""Per-solve summaries, two-factor selection on development tasks, paired task sensitivity."""

import argparse
import csv
from collections import defaultdict
from statistics import median
import random
from paired_stats import sign_test


def totals(rows):
    n = sum(r["grade"] == "pass" for r in rows)

    def total(k):
        return sum(float(r[k]) for r in rows)

    return dict(
        n=len(rows),
        passed=n,
        cost=total("usd") / n,
        seconds=total("wall_s") / n,
        median=median(float(r["wall_s"]) for r in rows),
        calls=total("tools") / len(rows),
        out=total("output") / len(rows),
        reasoning=total("reasoning") / len(rows),
        fresh=(total("inputs") - total("cached")) / len(rows),
        reuse=total("cached") / total("inputs"),
        rejected=int(total("rejected_429")),
    )


def analyze(path):
    groups = defaultdict(list)
    with open(path) as f:
        for r in csv.DictReader(f):
            groups[r["variant"]].append(r)
    t = {k: totals(v) for k, v in groups.items()}
    base = t["base"]

    def score(k):
        return t[k]["cost"] / base["cost"] * t[k]["seconds"] / base["seconds"]

    ranked = sorted(
        (k for k in groups if k != "base" and "+" not in k),
        key=lambda k: (t[k]["passed"] < base["passed"], score(k), k),
    )
    print(path)
    for k in sorted(groups):
        print(k, {a: round(b, 6) for a, b in t[k].items()}, round(score(k), 4))
    if base["n"] == 90:
        print(
            "Top pair",
            "+".join(ranked[:2]),
            "exploratory"
            if any(t[k]["passed"] < base["passed"] or score(k) >= 1 for k in ranked[:2])
            else "qualified",
        )
    tasks = sorted({r["task"] for r in groups["base"]})

    def bytask(k):
        out = []
        for task in tasks:
            rs = [r for r in groups[k] if r["task"] == task]
            if sorted(r["repeat"] for r in rs) != ["1", "2", "3"]:
                raise ValueError("unpaired")
            out.append(
                (
                    sum(r["grade"] == "pass" for r in rs),
                    sum(float(r["usd"]) for r in rs),
                    sum(float(r["wall_s"]) for r in rs),
                )
            )
        return out

    a = bytask("base")
    for k in sorted(groups):
        if k == "base":
            continue
        b = bytask(k)
        rng = random.Random(6103)
        samples = [[], [], []]
        for _ in range(5000):
            ids = rng.choices(range(len(tasks)), k=len(tasks))
            x = [sum(a[i][j] for i in ids) for j in range(3)]
            y = [sum(b[i][j] for i in ids) for j in range(3)]
            samples[0].append((y[0] - x[0]) / (3 * len(ids)))
            for j in [1, 2]:
                samples[j].append(y[j] * x[0] / (x[j] * y[0]) - 1)
        for j, label in enumerate(["pass", "usd", "wall"]):
            s = sorted(samples[j])
            wins = sum(v[j] < u[j] for u, v in zip(a, b))
            losses = sum(v[j] > u[j] for u, v in zip(a, b))
            if j == 0:
                wins, losses = losses, wins
            print(
                k,
                label,
                "wins/losses",
                wins,
                losses,
                "sign",
                sign_test(wins, losses),
                "95%",
                round(s[125], 4),
                round(s[4874], 4),
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tables", nargs="+")
    for table in p.parse_args().tables:
        analyze(table)
