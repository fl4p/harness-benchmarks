"""Summarize paired first attempts and complete retry policies from the public CSV."""

import argparse
from collections import defaultdict
import csv
import hashlib
import json
from math import comb, isfinite
from pathlib import Path
from random import Random
from statistics import median

ARMS = ("pi-high", "fh-low", "fh-medium", "fh-high")
METRICS = (
    "seconds",
    "tools",
    "requests",
    "input",
    "cached",
    "output",
    "reasoning",
    "estimated_usd",
)


def read(path):
    data = path.read_bytes()
    manifest = json.loads(path.with_suffix(".json").read_text())
    if hashlib.sha256(data).hexdigest() != manifest["csv"]:
        raise ValueError("CSV fingerprint mismatch")
    with path.open() as file:
        rows = list(csv.DictReader(file))
    groups = defaultdict(list)
    tasks = {}
    for row in rows:
        key, arm = row["task"], row["arm"]
        meta = (row["kind"], row["family"])
        assignment = manifest["tasks"].get(key)
        if (
            not assignment
            or (assignment["kind"], assignment["family"]) != meta
            or arm not in ARMS
            or tasks.setdefault(key, meta) != meta
        ):
            raise ValueError((key, arm))
        for k in ("attempt", "passed", *METRICS):
            row[k] = (float if k in ("seconds", "estimated_usd") else int)(row[k])
        if (
            row["passed"] not in (0, 1)
            or any(not isfinite(row[k]) or row[k] < 0 for k in METRICS)
            or row["cached"] > row["input"]
            or row["reasoning"] > row["output"]
        ):
            raise ValueError(f"Bad metrics for {key} {arm}")
        groups[key, arm].append(row)
    if (
        tasks.keys() != manifest["tasks"].keys()
        or len(tasks) != 30
        or len({r["run"] for r in rows}) != len(rows)
    ):
        raise ValueError("Incomplete or duplicated assignments")
    for key in tasks:
        for arm in ARMS:
            pair = groups[key, arm]
            if not pair or [r["attempt"] for r in pair] != (
                [1] if pair[0]["passed"] else [1, 2]
            ):
                raise ValueError((key, arm))
    return groups, tasks


def totals(groups, keys, arm, once=False):
    trials = [groups[k, arm][: 1 if once else 2] for k in keys]
    success = sum(pair[-1]["passed"] for pair in trials)
    total = {k: sum(r[k] for pair in trials for r in pair) for k in METRICS}
    return dict(
        **total,
        count=len(keys),
        passed=success,
        retries=sum(len(pair) - 1 for pair in trials),
        median=median(sum(r["seconds"] for r in pair) for pair in trials),
        per_pass=total["estimated_usd"] / success if success else None,
    )


def paired(groups, keys, arm, ref="fh-high", reps=10000):
    """Resample whole assignments, preserving both routes and all attempts together."""

    def sample(k, a):
        pair = groups[k, a]
        return sum(r["estimated_usd"] for r in pair), pair[-1]["passed"]

    values = [(*sample(k, arm), *sample(k, ref)) for k in keys]
    wins = sum(y > z for x, y, w, z in values)
    losses = sum(y < z for x, y, w, z in values)
    n = wins + losses
    p = min(1, 2 * sum(comb(n, k) for k in range(min(wins, losses) + 1)) / 2**n)
    rng = Random(1214)
    draws = []
    for _ in range(reps):
        cost, hits, base, passed = map(sum, zip(*rng.choices(values, k=len(keys))))
        if hits and passed:
            draws.append(100 * (cost * passed / (base * hits) - 1))
    draws.sort()
    bounds = (
        [round(draws[int(q * len(draws))], 1) for q in (0.025, 0.975)] if draws else []
    )
    return dict(
        wins=wins,
        losses=losses,
        exact_p=round(p, 4),
        cost_delta_pct=bounds,
        undefined=reps - len(draws),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    groups, tasks = read(args.csv)
    for name in (
        "all",
        "code",
        "code-except-claims",
        "code-except-standalone",
        "dsdig",
        "decoder",
        "report",
        "docs",
        "standalone",
        "localized",
        "localized-code",
        "multi",
    ):
        keys = [
            k
            for k, m in tasks.items()
            if name == "all"
            or (
                name == "code-except-standalone"
                and m[1] != "docs"
                and m[0] != "standalone"
            )
            or (name == "localized-code" and m[0] == "localized" and m[1] != "docs")
            or name in m
            or (
                m[1] != "docs"
                and (name == "code" or (name == "code-except-claims" and k != "claims"))
            )
        ]
        print(name, len(keys))
        for arm in ARMS:
            a = totals(groups, keys, arm, True)
            b = totals(groups, keys, arm)
            print(
                arm,
                a["passed"],
                round(a["estimated_usd"], 6),
                b["passed"],
                b["retries"],
                round(b["estimated_usd"], 6),
                round(b["per_pass"], 6) if b["per_pass"] else "—",
                round(b["seconds"], 1),
                round(b["median"], 1),
                b["tools"],
                b["requests"],
                b["input"] - b["cached"],
                b["cached"],
                b["output"],
                b["reasoning"],
            )
            if name in ("all", "code", "code-except-claims", "code-except-standalone"):
                for ref in ("fh-high", "pi-high"):
                    if arm != ref and arm != "fh-high":
                        print(arm, "vs", ref, paired(groups, keys, arm, ref))


if __name__ == "__main__":
    main()
