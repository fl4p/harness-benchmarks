"""Recompute v0.1.18 cost ranks and paired task intervals from trials.csv.gz."""

import collections
import csv
import gzip
import sys
import numpy as np


def analyze(path):
    rows = collections.defaultdict(list)
    with gzip.open(path, "rt") as stream:
        for r in csv.DictReader(stream):
            if not r["attempt"] or "Ripple" in r["model"]:
                continue
            key = (r["harness"], r["model"], r["effort"], r["benchmark"], r["task"])
            rows[key].append(
                [
                    float(r["cost_usd"]),
                    int(r["verdict"] == "pass"),
                    *[
                        int(r[k] or 0)
                        for k in (
                            "calls",
                            "input_tokens",
                            "cached_tokens",
                            "output_tokens",
                        )
                    ],
                ]
            )
    hs = sorted({k[0] for k in rows})
    setups = sorted({k[1:3] for k in rows})
    tasks = sorted({k[3:] for k in rows})
    models = collections.Counter(m for m, e in setups)
    weights = np.array([1 / len(models) / models[m] for m, e in setups])
    ds = next(
        i
        for i, (m, e) in enumerate(setups)
        if m.startswith("deepseek-ai/") and e == "high"
    )
    sums = np.array(
        [
            [[np.sum(rows[h, m, e, b, t], axis=0) for h in hs] for b, t in tasks]
            for m, e in setups
        ]
    )
    counts = np.array(
        [[[len(rows[h, m, e, b, t]) for h in hs] for b, t in tasks] for m, e in setups]
    )
    rng = np.random.default_rng(20261220)
    draws = np.zeros((20000, len(tasks)))
    for bench in sorted({b for b, t in tasks}):
        mask = np.array([b == bench for b, t in tasks])
        n = int(mask.sum())
        draws[:, mask] = rng.multinomial(n, np.full(n, 1 / n), len(draws))
    costs = sums[:, :, :, 0]
    means = costs.sum(axis=1) / counts.sum(axis=1)
    overall = weights @ means
    samples = sum(
        w * ((draws @ c) / (draws @ n)) for w, c, n in zip(weights, costs, counts)
    )
    high = (draws @ costs[ds]) / (draws @ counts[ds])
    print("Scored", counts.sum(), "Tasks", len(tasks))
    for i in np.argsort(overall):
        print(hs[i], round(overall[i], 6), round(means[ds, i], 6))
    for a, b in [
        ("openhands-sdk", "mistral-vibe"),
        ("fx", "mistral-vibe"),
        ("fx", "openhands-sdk"),
        ("pi", "mistral-vibe"),
        ("deepseek-harness", "openhands-sdk"),
        ("antigravity", "mistral-vibe"),
        ("openhands-sdk", "pi"),
    ]:
        i, j = hs.index(a), hs.index(b)
        for label, point, reps in [("all", overall, samples), ("DS", means[ds], high)]:
            print(
                label,
                a,
                b,
                np.round(
                    [
                        point[i] - point[j],
                        *np.quantile(reps[:, i] - reps[:, j], [0.025, 0.975]),
                    ],
                    6,
                ),
            )
    for i in np.argsort(overall)[:4]:
        print("Cheapest share", hs[i], np.mean(samples.argmin(axis=1) == i))
    for h in (
        "pi",
        "openhands-sdk",
        "deepseek-harness",
        "mistral-vibe",
        "fx",
        "antigravity",
    ):
        i = hs.index(h)
        cost, passed, calls, inp, cached, out = (
            sums[ds, :, i].sum(axis=0) / counts[ds, :, i].sum()
        )
        print(
            h,
            "DS high: USD, raw pass rate, calls, uncached, cached, output, repriced at local rates",
            cost,
            passed,
            calls,
            inp - cached,
            cached,
            out,
            ((inp - cached) * 0.15 + cached * 0.003 + out * 0.6) / 1e6,
        )
        print("By setup", np.round(means[:, i], 5))
    print(setups)
    keep = np.array([m != "RecursiveSI/flint" for m, e in setups])
    print(
        "Without Flint",
        dict(zip(hs, (weights[keep] @ means[keep] / weights[keep].sum()).tolist())),
    )


if __name__ == "__main__":
    analyze(sys.argv[1])
