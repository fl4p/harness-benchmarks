"""Sensitivity to provider changes and prediction across suites at fixed effort."""

import csv
import gzip
import json
from pathlib import Path
import sys
import numpy as np
from deepseek_effort import load, HASHES


def rank(x):
    return np.array([np.sum(x < v) + 0.5 * np.sum(x == v) for v in x])


def sensitivity(path, summary):
    cells = load(path, HASHES[0])
    providers = {}
    with gzip.open(path, "rt") as stream:
        for r in csv.DictReader(stream):
            if r["model"] == "deepseek-ai/DeepSeek-V4.1-Flash" and r["attempt"]:
                key = r["harness"], r["benchmark"], r["task"]
                providers.setdefault(key, set()).add(r["provider"])
    result = {}
    for b in ("both", "deep-swe", "terminal-bench-2.1"):
        eligible = [
            k
            for k, s in providers.items()
            if len(s) == 1 and (b == "both" or k[1] == b)
        ]
        d = dict(pairs=len(eligible), harnesses=len({k[0] for k in eligible}))
        for e in ("low", "high"):
            cost, passed, n = np.sum([cells[(*k, e)][:3] for k in eligible], axis=0)
            d[e] = dict(passes=int(passed), attempts=int(n), per_pass=cost / passed)
        result[b] = d
    with Path(summary).open() as stream:
        rows = [
            r
            for r in csv.DictReader(stream)
            if r["group"] == "original" and r["harness"] != "pooled"
        ]

    def values(bench, k):
        return np.array(
            [
                float(r[k])
                for r in sorted(rows, key=lambda a: a["harness"])
                if r["benchmark"] == bench
            ]
        )

    for src, dst in (
        ("deep-swe", "terminal-bench-2.1"),
        ("terminal-bench-2.1", "deep-swe"),
    ):
        for e in ("low", "high"):
            target = rank(values(dst, e + "_per_pass"))
            result[src + " predictors of " + dst + " " + e] = {
                k: float(np.corrcoef(rank(values(src, e + "_" + k)), target)[0, 1])
                for k in ("calls", "output", "cached", "uncached", "cost", "per_pass")
            }
    return result


if __name__ == "__main__":
    print(json.dumps(sensitivity(*sys.argv[1:]), indent=2))
