"""Estimate the cost and outcome of replacing a low patch with a fresh high patch."""

import argparse
from collections import Counter
import csv
import itertools
import json
import math
from pathlib import Path
import statistics

from triage_data import (
    DATA,
    PAIRS,
    SIZES,
    HIGH,
    digest,
    export,
    fingerprints,
    read,
    require,
    source,
)
from triage_rules import signals
from triage_stats import paired


def boolean(value):
    require(value in ("True", "False"), "missing or invalid label")
    return value == "True"


def load(path=PAIRS, high=HIGH):
    meta = read(path.with_suffix(".json"))
    require(
        meta["csv"] == digest(path) and meta["inputs"] == fingerprints(high),
        "changed data or rules",
    )
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    require(Counter(r["cohort"] for r in rows) == SIZES, "incomplete cohorts")
    seen = set()
    for r in rows:
        c = r["cohort"]
        for arm in ("low", "high"):
            uid = r[arm + "_id"]
            require(uid and uid not in seen, "missing or duplicate attempt")
            seen.add(uid)
            r[arm] = boolean(r[arm])
            for k in ("_usd", "_s"):
                v = float(r[arm + k])
                require(math.isfinite(v) and v > 0, "invalid cost or time")
                r[arm + k] = v
        usage = {k: int(r[k]) for k in ("tools", "output", "reasoning", "uncached")}
        require(
            min(usage.values()) >= 0 and 0 < usage["output"] >= usage["reasoning"],
            "invalid tokens",
        )
        files = None if c in ("replay", "recovery", "visible") else int(r["files"])
        require(files is None or files >= 0, "invalid file count")
        flags = signals(**usage, files=files or 0)
        if files is None:
            del flags["multiple_files"]
        if c in ("original", "fresh"):
            flags["caveat"] = boolean(r["caveat"])
        if c == "original":
            flags["public_issue"] = boolean(r["public_issue"])
            r["check_s"] = float(r["check_s"])
            require(
                math.isfinite(r["check_s"]) and r["check_s"] > 0, "missing check time"
            )
        r["flags"] = flags
    for c in SIZES:
        group = [r for r in rows if r["cohort"] == c]
        repeats = range(1, 4) if c in ("direct", "ultra") else [1]
        tasks = {r["task"] for r in group}
        require(
            all(tasks)
            and Counter((r["task"], int(r["repeat"])) for r in group)
            == Counter((t, i) for t in tasks for i in repeats),
            "missing or duplicate pairs",
        )
    return rows


def policy(rows, mode, draws=5000):
    """High alone never pays for low. All retry policies pay for both calls when selected."""
    trigger = []
    observations = []
    seconds = []
    for r in rows:
        if mode == "low":
            take = False
        elif mode == "high":
            take = True
        elif mode == "perfect_detection":
            take = not r["low"]
        elif mode == "only_recoveries":
            take = not r["low"] and r["high"]
        else:
            take = r["flags"][mode]
        if take:
            trigger.append(r)
        obs = dict(
            task=r["task"],
            low=r["low"],
            low_usd=r["low_usd"],
            final=r["high"] if take else r["low"],
            final_usd=(0 if mode == "high" else r["low_usd"])
            + (r["high_usd"] if take else 0),
        )
        observations.append(obs)
        seconds.append(
            (0 if mode == "high" else r["low_s"])
            + (r["high_s"] if take else 0)
            + (r["check_s"] if mode == "public_issue" else 0)
        )
    passed = sum(o["final"] for o in observations)
    cost = math.fsum(o["final_usd"] for o in observations)
    return dict(
        selected=len(trigger),
        caught=sum(not r["low"] for r in trigger),
        gained=sum(not r["low"] and r["high"] for r in trigger),
        lost=sum(r["low"] and not r["high"] for r in trigger),
        passed=passed,
        usd=cost,
        usd_per_pass=cost / passed if passed else None,
        median_seconds=statistics.median(seconds),
        seconds=sum(seconds),
        **paired(observations, draws=draws),
    )


def feedback(group, name):
    """Reprice only actually observed linked retries, never impute a fix on a pass."""
    meta = read(DATA / (name + ".json"))
    manual = name == "revision-manual"
    parent = "worker-recovery" if manual else "revision-fresh"
    require(meta["prior"] == digest(DATA / (parent + ".csv")), "changed retry parent")
    eligible = (
        {r["task"] for r in group}
        if manual
        else {t for t, a in meta["eligible"] if a == "low"}
    )
    base = {r["task"]: r for r in group if r["task"] in eligible}
    require(len(base) == len(eligible) == (21 if manual else 17), "wrong retry cohort")
    retries = [r for r in source(name) if r["effort"] == "low"]
    require(
        len(retries) == len({r["task"] for r in retries}) == (16 if manual else 5),
        "incomplete retries",
    )
    for r in retries:
        b = base[r["task"]]
        require(
            r["parent"] == b["low_id"] and not b["low"] and r["passed"] in ("0", "1"),
            "wrong retry",
        )
    batches = {"feedback": retries}
    if manual:
        blind = [
            r | dict(estimated_usd=r["usd"])
            for r in source(parent)
            if r["stage"] == "blind-high"
        ]
        require(
            Counter((r["task"], r["parent"]) for r in blind)
            == Counter((r["task"], r["parent"]) for r in retries),
            "different first attempts",
        )
        batches["blind"] = blind
    result = {}
    for arm, attempts in batches.items():
        wins = [r for r in attempts if r["passed"] == "1"]
        passed = sum(r["low"] for r in base.values()) + len(wins)
        usd = sum(r["low_usd"] for r in base.values()) + sum(
            float(r["estimated_usd"]) for r in attempts
        )
        result[arm] = dict(
            n=len(base),
            retried=len(attempts),
            gained=len(wins),
            passed=passed,
            usd=usd,
            usd_per_pass=usd / passed if passed else None,
            gains_flagged={
                k: sum(base[r["task"]]["flags"][k] for r in wins)
                for k in next(iter(base.values()))["flags"]
            },
        )
    return result


def rematch(group):
    """Use each of the six global permutations of high repeat numbers."""
    high = {(r["task"], int(r["repeat"])): r for r in group}
    out = []
    for order in itertools.permutations((1, 2, 3)):
        matched = []
        for r in group:
            alt = high[r["task"], order[int(r["repeat"]) - 1]]
            matched.append(
                r | {k: alt[k] for k in ("high", "high_usd", "high_s", "high_id")}
            )
        p = policy(matched, "long_output", draws=1)
        out.append(
            dict(order=order, passed=p["passed"], usd_per_pass=p["usd_per_pass"])
        )
    return out


def analyze(rows, draws=5000):
    results = {}
    groups = {k: [r for r in rows if r["cohort"] == k] for k in SIZES}
    groups["combined_swe"] = groups["original"] + groups["fresh"]
    for name, group in groups.items():
        modes = set.intersection(*(set(r["flags"]) for r in group))
        estimates = {
            m: policy(group, m, draws)
            for m in [
                "low",
                "high",
                *sorted(modes),
                "perfect_detection",
                "only_recoveries",
            ]
        }
        # An unattainable cost floor for low followed by any subset of these high attempts.
        # Sorting by price gives the cheapest k recoveries for every k.
        gains = sorted(r["high_usd"] for r in group if not r["low"] and r["high"])
        low = estimates["low"]
        best = min(
            ((low["usd"] + sum(gains[:k])) / (low["passed"] + k), k)
            for k in range(len(gains) + 1)
            if low["passed"] + k
        )
        results[name] = dict(
            attempts=len(group),
            tasks=len({r["task"] for r in group}),
            policies=estimates,
            floor=dict(usd_per_pass=best[0], recoveries=best[1]),
        )
    for name in ("direct", "ultra"):
        results[name]["rematched"] = rematch(groups[name])
    results["recovery"]["linked"] = feedback(groups["recovery"], "revision-manual")
    results["visible"]["linked"] = feedback(groups["visible"], "revision-followup")
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path, default=PAIRS)
    p.add_argument("--export", type=Path, nargs=2, metavar=("REPAIRS", "NEW_HIGH_JSON"))
    args = p.parse_args()
    if args.export:
        export(*args.export, args.csv)
    print(
        json.dumps(
            analyze(load(args.csv, args.export[1] if args.export else HIGH)),
            indent=2,
            allow_nan=False,
        )
    )
