"""Resample shared source commits jointly and summarize complete-price subsets."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
from statistics import quantiles

import neighbor_effects as ne


def report(trials, roster):
    expected, _ = ne.load_roster(roster)
    rows = ne.validate_rows(
        [r for path in trials for r in ne.load_trial_csv(path)[0]], expected
    )
    with roster.open() as stream:
        records = {
            r["instance_id"]: r
            for r in csv.DictReader(stream)
            if r["verified"] == "True"
        }
    clusters = defaultdict(list)
    by_issue = defaultdict(int)
    by_round = Counter()
    pairs = defaultdict(dict)
    incomplete = set()
    for r in rows:
        t = r["task"]
        a = r["arm"]
        value = r["passed"] * (1 if a == "neighbor" else -1)
        by_issue[t] += value
        by_round[r["rep"]] += value
        pairs[t, r["rep"]][a] = r["passed"]
        if r["requests"] != r["metered"]:
            incomplete.add(t)
    for task in expected:
        clusters[records[task]["base_commit"]].append(task)
    units = [
        (sum(by_issue[t] for t in members), len(members) * 3)
        for members in clusters.values()
    ]
    rng = random.Random(ne.SEED)
    values = []
    for _ in range(ne.DRAWS):
        d, n = zip(*rng.choices(units, k=len(units)))
        values.append(100 * sum(d) / sum(n))
    bounds = quantiles(values, n=40, method="inclusive")
    pairs_diff = Counter(x["neighbor"] - x["both"] for x in pairs.values())
    result = dict(
        tasks=len(expected),
        commits=len(units),
        draws=ne.DRAWS,
        seed=ne.SEED,
        shared=[v for v in clusters.values() if len(v) > 1],
        commit_bootstrap_ci95_pp=[bounds[0], bounds[-1]],
        commit_flip_p=ne.sign_flip_p([v for v, n in units]),
        gains_by_round=dict(by_round),
        pairs=dict(gained=pairs_diff[1], lost=pairs_diff[-1], tied=pairs_diff[0]),
        issues_missing_prices=sorted(incomplete),
    )
    if incomplete and len(incomplete) < len(expected):
        subset = ne.summarize(
            [r for r in rows if r["task"] not in incomplete], set(expected) - incomplete
        )
        result["fully_priced_issues_only"] = dict(
            primary=subset["primary"],
            cost=subset["secondary"]["model_spend_per_pass"],
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", required=True, type=Path)
    parser.add_argument("trials", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.trials, args.roster), indent=2, allow_nan=False))
