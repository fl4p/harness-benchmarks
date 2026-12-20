"""Check matched trial coverage, optionally regrade private submissions, then aggregate."""

import argparse
import csv
from itertools import product
import json
import math
from pathlib import Path
from statistics import median

from startup_run import (
    ARMS,
    CASES,
    PACKS,
    ROUTE,
    STANDARD,
    brief,
    estimate,
    grade,
    plan,
    sha,
    submission,
)


def read(path, reverse, regrade=False):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    pairs = plan()
    if reverse:
        pairs.reverse()
    if len(rows) != 2 * len(pairs):
        raise ValueError(f"{path}: incomplete or duplicate trials")
    hashes = json.loads(Path(__file__).with_name("startup_guides.json").read_text())
    for i, r in enumerate(rows):
        pack, name, flip = pairs[i // 2]
        arm = ARMS[(i % 2) ^ flip ^ reverse]
        for k in (
            "input",
            "first_input",
            "output",
            "cached",
            "tools",
            "requests",
            "metered",
            "reasoning",
        ):
            r[k] = int(r[k])
            if r[k] < 0:
                raise ValueError(f"negative {k}")
        r["usd"] = float(r["usd"])
        r["seconds"] = float(r["seconds"])
        if not (
            int(r["index"]) == i
            and (r["pack"], r["name"], r["arm"]) == (pack, name, arm)
            and r["reported_model"] == STANDARD
            and r["passed"] in ("True", "False")
            and r["guide_sha256"] == hashes[pack + "." + arm]
            and r["task_sha256"]
            in {sha(brief(name, x).encode()) for x in (True, False)}
            and r["usd"] == estimate(ROUTE, r)
            and 0 < r["seconds"] < math.inf
            and 0 < r["first_input"] <= r["input"]
            and r["reasoning"] <= r["output"]
        ):
            raise ValueError(f"{path} row {i} inconsistent")
        r["passed"] = r["passed"] == "True"
        if regrade:
            source = submission(path.parent / f"{i:03d}")
            if sha(source) != r["solution_sha256"]:
                raise ValueError("submission drift")
            verdict = grade(name, source)
            if verdict != r["passed"]:
                print("Regrade changed", path, i, verdict)
            r["passed"] = verdict
    return rows


def exact(diffs):
    total = abs(sum(diffs))
    return sum(
        abs(sum(d * s for d, s in zip(diffs, signs))) >= total - 1e-10
        for signs in product([-1, 1], repeat=len(diffs))
    ) / 2 ** len(diffs)


def report(rows):
    for name in CASES:
        if len({r["task_sha256"] for r in rows if r["name"] == name}) != 1:
            raise ValueError("unmatched briefs")
    for pack in (*PACKS, "pooled"):
        parts = [
            [
                r
                for r in rows
                if (pack == "pooled" or r["pack"] == pack) and r["arm"] == arm
            ]
            for arm in ARMS
        ]
        for arm, rs in zip(ARMS, parts):
            sums = {
                k: round(sum(r[k] for r in rs), 8)
                for k in (
                    "passed",
                    "seconds",
                    "usd",
                    "tools",
                    "input",
                    "cached",
                    "output",
                    "reasoning",
                )
            }
            print(
                pack,
                arm,
                len(rs),
                sums,
                "median_s",
                round(median(r["seconds"] for r in rs), 3),
            )
        for key in ("first_input", "seconds", "usd"):
            totals = [sum(r[key] for r in part) for part in parts]
            diffs = [
                sum(
                    r[key] * sign
                    for sign, part in zip((-1, 1), parts)
                    for r in part
                    if r["name"] == name
                )
                for name in CASES
            ]
            print(
                key,
                "mean",
                *[round(t / len(parts[0]), 6) for t in totals],
                "delta%",
                round((totals[1] / totals[0] - 1) * 100, 2),
                "lower",
                sum(x < 0 for x in diffs),
                "p",
                round(exact(diffs), 5),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("forward", type=Path)
    parser.add_argument("reverse", type=Path, nargs="?")
    parser.add_argument(
        "--regrade",
        action="store_true",
        help="Needs original private trial directories",
    )
    args = parser.parse_args()
    report(
        read(args.forward, False, args.regrade)
        + (read(args.reverse, True, args.regrade) if args.reverse else [])
    )
