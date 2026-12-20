"""Task-paired DeepSeek effort analysis. Pass the frozen 0.1.18 then 0.1.20 trial files."""

import csv
import gzip
import hashlib
from pathlib import Path
import sys
import numpy as np

HASHES = (
    "9f45f64df2cf89416e0a467ca876a67cb2a8d482a65341b63976d5523e8dda3b",
    "c63b5d2e2ecf0be40b512981e3a3448843b146291535c667c966b4bca6ff7ba6",
)


def load(path, digest):
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise ValueError("Wrong release")
    cells = {}
    with gzip.open(path, "rt") as stream:
        for r in csv.DictReader(stream):
            if r["model"] != "deepseek-ai/DeepSeek-V4.1-Flash":
                continue
            k = r["harness"], r["benchmark"], r["task"], r["effort"]
            z = cells.setdefault(k, np.zeros(9))
            cost = float(r["cost_usd"])
            if not r["attempt"]:
                z[3] += cost
                z[4] += 1
                continue
            z[0] += cost
            z[1] += r["verdict"] == "pass"
            z[2] += 1
            z[5] += int(r["calls"] or 0)
            z[6] += int(r["output_tokens"] or 0)
            cached = int(r["cached_tokens"] or 0)
            z[7] += int(r["input_tokens"] or 0) - cached
            z[8] += cached
    if any(v[2] != 3 for v in cells.values()):
        raise ValueError("Incomplete task")
    return cells


def compare(x, weights):
    # Task x effort x metric. Aggregate over the same tasks and harnesses.
    p = x.sum(0)
    costs = p[:, 0] / p[:, 1]
    result = {}
    for i, e in enumerate(("low", "high")):
        c, s, n, extra, bad, calls, out, uncached, cached = p[i]
        result.update(
            {
                e + "_passes": int(s),
                e + "_attempts": int(n),
                e + "_cost": c,
                e + "_per_pass": c / s,
                e + "_exclusions": int(bad),
                e + "_including_excluded_per_pass": (c + extra) / s,
                e + "_calls": calls / n,
                e + "_output": out / n,
                e + "_uncached": uncached / n,
                e + "_cached": cached / n,
            }
        )
    boot = (weights @ x[:, :, :3].reshape(len(x), 6)).reshape(-1, 2, 3)
    cost, passed, n = boot.transpose(2, 0, 1)
    per_pass = cost / passed
    for name, value, samples in [
        ("saving_pct", 1 - costs[0] / costs[1], 1 - per_pass[:, 0] / per_pass[:, 1]),
        (
            "pass_diff_pp",
            (p[0, 1] - p[1, 1]) / p[0, 2],
            (passed[:, 0] - passed[:, 1]) / n[:, 0],
        ),
    ]:
        result[name] = 100 * value
        result[name + "_lo"], result[name + "_hi"] = np.quantile(
            100 * samples, [0.025, 0.975]
        )
    return {
        k: round(float(v), 6) if not isinstance(v, int) else v
        for k, v in result.items()
    }


def components(pairs):
    # Filter before pooling across harnesses. One pair is a harness and task.
    result = {}
    perfect = (pairs[:, :, 1] == 3).all(axis=1)
    for key, selected in (("all", pairs), ("both3", pairs[perfect])):
        result[key + "_pairs"] = len(selected)
        if not len(selected):
            raise ValueError("No matching tasks")
        low, high = selected.mean(axis=0) / 3
        delta = high - low
        result.update(
            {
                key + "_low_usd": low[0],
                key + "_high_usd": high[0],
                key + "_fewer_calls": delta[5],
                key + "_output_saved": delta[6] * 0.59e-6,
                key + "_uncached_saved": delta[7] * 0.13e-6,
                key + "_cached_saved": delta[8] * 0.002e-6,
            }
        )
    return {
        k: round(float(v), 9) if not isinstance(v, int) else v
        for k, v in result.items()
    }


def analyze(old, new):
    first = load(old, HASHES[0])
    latest = load(new, HASHES[1])
    original = {k[0] for k in first}
    added = {k[0] for k in latest} - original
    tasks = sorted({k[1:3] for k in first})
    rng = np.random.default_rng(20261220)
    draws = np.zeros((20000, len(tasks)))
    for bench in sorted({b for b, t in tasks}):
        mask = np.array([b == bench for b, t in tasks])
        n = int(mask.sum())
        draws[:, mask] = rng.multinomial(n, np.full(n, 1 / n), len(draws))
    writer = None
    for group, hs, cells in (("original", original, first), ("added", added, latest)):
        arr = np.array(
            [
                [[cells[h, b, t, e] for e in ("low", "high")] for b, t in tasks]
                for h in sorted(hs)
            ]
        )
        for bench in ("deep-swe", "terminal-bench-2.1", "both"):
            mask = np.array([bench in (b, "both") for b, t in tasks])
            weights = draws[:, mask].copy()
            for h, x in [("pooled", arr.sum(0)), *zip(sorted(hs), arr)]:
                row = dict(
                    group=group,
                    benchmark=bench,
                    harness=h,
                    **compare(x[mask], weights),
                    **components(
                        arr[:, mask].reshape(-1, 2, arr.shape[-1])
                        if h == "pooled"
                        else x[mask]
                    ),
                )
                if writer is None:
                    writer = csv.DictWriter(
                        sys.stdout, fieldnames=row, lineterminator="\n"
                    )
                    writer.writeheader()
                writer.writerow(row)


if __name__ == "__main__":
    analyze(*sys.argv[1:])
