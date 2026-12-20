"""Recompute published worker policies using only Python's standard library."""

import argparse
import csv
from hashlib import sha256
import json
from math import comb
from pathlib import Path


def load(path):
    meta = json.loads(path.with_suffix(".json").read_bytes())
    if meta["csv"] != sha256(path.read_bytes()).hexdigest():
        raise ValueError(f"CSV changed: {path}")
    with path.open() as file:
        return list(csv.DictReader(file)), meta


def summarize(first, extra):
    tasks = {row["task"]: row for row in first}
    if not tasks or len(first) != len(tasks):
        raise ValueError("Missing or repeated first attempts")
    used = set()
    for row in extra:
        k = row["task"]
        if k in used or tasks[k]["run"] != row["parent"] or tasks[k]["passed"] != "0":
            raise ValueError("Unmatched or repeated continuation")
        used.add(k)
        tasks[k] = row
    wins = {k for k, v in tasks.items() if v["passed"] == "1"}
    total = {
        k: sum(float(row[k]) for row in first + extra)
        for k in (
            "estimated_usd",
            "seconds",
            "tools",
            "requests",
            "output",
            "reasoning",
        )
    }
    return wins, total


def compare(left, right):
    a, b = len(left - right), len(right - left)
    p = min(1, 2 * sum(comb(a + b, i) for i in range(min(a, b) + 1)) / 2 ** (a + b))
    return f"{a} vs {b} discordant, p={p:.4g}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder",
        type=Path,
        nargs="?",
        default=Path(__file__).parents[2] / "docs/harness-samples",
    )
    folder = parser.parse_args().folder
    old, prior = load(folder / "worker-recovery.csv")
    for row in old:
        row["estimated_usd"] = row["usd"]
    manual, manual_meta = load(folder / "revision-manual.csv")
    fresh, first_meta = load(folder / "revision-fresh.csv")
    extra, second_meta = load(folder / "revision-followup.csv")
    if (
        manual_meta["prior"] != prior["csv"]
        or second_meta["prior"] != first_meta["csv"]
    ):
        raise ValueError("Wrong baseline")
    if len(manual) != 16 or len(fresh) != 40 or len(extra) != 10:
        raise ValueError("Incomplete published cohort")
    eligible = {task for task, _ in second_meta["eligible"]}
    reference = {}
    for effort in ("low", "high"):
        original = [v for v in old if v["stage"] == effort]
        new = [v for v in fresh if v["effort"] == effort]
        fixes = [v for v in extra if v["effort"] == effort]
        for label, first, next_attempt in (
            (
                "manual",
                original,
                manual
                if effort == "low"
                else [v for v in old if v["stage"] == "feedback"],
            ),
            ("fresh", new, []),
            ("eligible", [v for v in new if v["task"] in eligible], []),
            ("second", [v for v in new if v["task"] in eligible], fixes),
            ("combined", new, fixes),
        ):
            wins, totals = summarize(first, next_attempt)
            usd = totals["estimated_usd"]
            print(
                label,
                effort,
                len(wins),
                len(first),
                round(usd, 6),
                round(usd / len(wins), 5) if wins else None,
                round(totals["seconds"] / 60, 2),
                *(int(totals[k]) for k in ("tools", "requests", "output", "reasoning")),
            )
            if effort == "low":
                reference[label] = wins
            else:
                print(compare(reference[label], wins))


if __name__ == "__main__":
    main()
