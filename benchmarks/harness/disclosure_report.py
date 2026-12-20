"""Summarize paired per-task disclosure results from a CSV file."""

import argparse
import csv
from itertools import combinations
from math import comb, isfinite
from pathlib import Path

COLUMNS = (
    "task",
    "arm",
    "passed",
    "remaining",
    "seconds",
    "tools",
    "output",
    "estimated_usd",
)


def _flag(raw, name, where):
    value = "" if raw is None else raw.strip()
    if value not in ("0", "1"):
        raise ValueError(f"Bad {name} for {where}")
    return value == "1"


def _nonnegative(raw, name, where):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"Bad {name} for {where}") from None
    if not isfinite(value) or value < 0:
        raise ValueError(f"Bad {name} for {where}")
    return value


def load(path):
    """Read and validate one row per task per arm, with matching task sets."""
    with Path(path).open(newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError("Empty CSV")
        missing = [name for name in COLUMNS if name not in reader.fieldnames]
        if missing:
            raise ValueError("Missing columns: " + ", ".join(missing))
        rows = {}
        for raw in reader:
            task = (raw.get("task") or "").strip()
            arm = (raw.get("arm") or "").strip()
            where = (task or "<blank task>", arm or "<blank arm>")
            if not task or not arm:
                raise ValueError(f"Missing task or arm for {where}")
            key = (task, arm)
            if key in rows:
                raise ValueError(f"Duplicate row for {task} {arm}")
            rows[key] = dict(
                task=task,
                arm=arm,
                passed=_flag(raw.get("passed"), "passed", where),
                remaining=_flag(raw.get("remaining"), "remaining", where),
                seconds=_nonnegative(raw.get("seconds"), "seconds", where),
                tools=_nonnegative(raw.get("tools"), "tools", where),
                output=_nonnegative(raw.get("output"), "output", where),
                estimated_usd=_nonnegative(
                    raw.get("estimated_usd"), "estimated_usd", where
                ),
            )
            if rows[key]["passed"] and not rows[key]["remaining"]:
                raise ValueError(f"Full pass with failed withheld tests for {where}")
            for name in ("tools", "output"):
                if not rows[key][name].is_integer():
                    raise ValueError(f"Fractional {name} for {where}")
    if not rows:
        raise ValueError("CSV has no data rows")
    arms = sorted({row["arm"] for row in rows.values()})
    tasks = {row["task"] for row in rows.values()}
    for arm in arms:
        arm_tasks = {row["task"] for row in rows.values() if row["arm"] == arm}
        if arm_tasks != tasks:
            raise ValueError(f"Arm {arm} does not cover the same tasks")
    return arms, tasks, rows


def exact_sign_p(wins, losses):
    """Two-sided exact binomial sign test for discordant full-pass outcomes."""
    n = wins + losses
    if not n:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(wins, losses) + 1))
    return min(1.0, 2 * tail / 2**n)


def arm_totals(rows, arm, tasks):
    selected = [rows[task, arm] for task in sorted(tasks)]
    full_pass = sum(row["passed"] for row in selected)
    usd = sum(row["estimated_usd"] for row in selected)
    return dict(
        tasks=len(selected),
        full_pass=full_pass,
        remaining_pass=sum(row["remaining"] for row in selected),
        usd=usd,
        usd_per_pass=usd / full_pass if full_pass else None,
        seconds=sum(row["seconds"] for row in selected),
        tools=sum(row["tools"] for row in selected),
        output=sum(row["output"] for row in selected),
    )


def compare(rows, arms, tasks):
    pairs = []
    for first, second in combinations(sorted(arms), 2):
        first_only = sum(
            rows[task, first]["passed"] and not rows[task, second]["passed"]
            for task in tasks
        )
        second_only = sum(
            rows[task, second]["passed"] and not rows[task, first]["passed"]
            for task in tasks
        )
        discordant = first_only + second_only
        pairs.append(
            dict(
                first=first,
                second=second,
                first_only=first_only,
                second_only=second_only,
                discordant=discordant,
                exact_p=exact_sign_p(first_only, second_only),
            )
        )
    return pairs


def _fmt(value, places=6):
    if value is None:
        return "-"
    return f"{float(value):.{places}g}"


def summarize(path):
    """Print arm totals and paired full-pass comparisons; return both."""
    arms, tasks, rows = load(path)
    totals = {arm: arm_totals(rows, arm, tasks) for arm in arms}
    pairs = compare(rows, arms, tasks)

    print("Arm totals")
    print(
        "| Arm | Tasks | Full pass | Remaining passes | USD | USD/pass | "
        "Seconds | Tools | Output |"
    )
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for arm in arms:
        row = totals[arm]
        print(
            "| "
            + " | ".join(
                (
                    arm,
                    str(row["tasks"]),
                    str(row["full_pass"]),
                    str(row["remaining_pass"]),
                    _fmt(row["usd"]),
                    _fmt(row["usd_per_pass"]),
                    _fmt(row["seconds"]),
                    _fmt(row["tools"]),
                    _fmt(row["output"]),
                )
            )
            + " |"
        )

    if pairs:
        print()
        print(
            "Paired full-pass comparisons (discordant wins; two-sided exact sign test)"
        )
        print("| Pair | First wins | Second wins | Discordant | Exact p |")
        print("| --- | ---: | ---: | ---: | ---: |")
        for pair in pairs:
            print(
                "| "
                + " | ".join(
                    (
                        f"{pair['first']} vs {pair['second']}",
                        str(pair["first_only"]),
                        str(pair["second_only"]),
                        str(pair["discordant"]),
                        _fmt(pair["exact_p"]),
                    )
                )
                + " |"
            )

    return dict(arms=totals, comparisons=pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    summarize(args.csv)


if __name__ == "__main__":
    main()
