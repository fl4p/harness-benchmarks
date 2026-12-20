#!/usr/bin/env python3
"""Print per-suite and combined claim verdict summaries with a task-swap test."""

import argparse
import csv
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

ARMS = ("native-low", "native-high")
VERDICTS = ("S", "F", "R", "U")
COLUMNS = ("id", "suite", "task", "order", "arm", "item", "sha256", "verdict")


def load(path):
    with Path(path).open(newline="") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames is None or any(
            col not in reader.fieldnames for col in COLUMNS
        ):
            raise ValueError(f"CSV header must include: {', '.join(COLUMNS)}")
        rows = []
        for line, raw in enumerate(reader, 2):
            if any(raw.get(col) is None for col in COLUMNS):
                raise ValueError(f"line {line}: missing required column value")
            suite = raw["suite"].strip()
            task = raw["task"].strip()
            arm = raw["arm"].strip()
            verdict = raw["verdict"].strip()
            if not suite or not task:
                raise ValueError(f"line {line}: suite and task must be nonempty")
            if arm not in ARMS:
                raise ValueError(f"line {line}: unknown arm {arm!r}")
            if verdict not in VERDICTS:
                raise ValueError(f"line {line}: unknown verdict {verdict!r}")
            rows.append(
                {
                    "suite": suite,
                    "task": task,
                    "arm": arm,
                    "verdict": verdict,
                }
            )
    if not rows:
        raise ValueError("CSV contains no data rows")
    return rows


def empty_counts():
    return {verdict: 0 for verdict in VERDICTS}


def count_rows(rows):
    counts = {arm: empty_counts() for arm in ARMS}
    for row in rows:
        counts[row["arm"]][row["verdict"]] += 1
    return counts


def ratio(numerator, denominator):
    return Fraction(numerator, denominator) if denominator else None


def metrics(counts):
    total = sum(counts.values())
    support = ratio(counts["S"], total)
    adverse = ratio(counts["F"] + counts["R"], total)
    unresolved = ratio(counts["U"], total)
    return {
        "counts": counts,
        "all": total,
        "support": support,
        "adverse": adverse,
        "unresolved": unresolved,
    }


def pooled_difference(task_counts, contrast):
    """Pooled low-minus-high difference and exact task-swap p-value."""
    groups = []
    for family in sorted(task_counts):
        low = task_counts[family]["native-low"]
        high = task_counts[family]["native-high"]
        groups.append(
            (
                sum(low[k] for k in contrast),
                sum(low.values()),
                sum(high[k] for k in contrast),
                sum(high.values()),
            )
        )

    def difference(mask):
        low_supported = low_total = high_supported = high_total = 0
        for index, (ls, la, hs, ha) in enumerate(groups):
            if mask & (1 << index):
                ls, hs = hs, ls
                la, ha = ha, la
            low_supported += ls
            low_total += la
            high_supported += hs
            high_total += ha
        low = ratio(low_supported, low_total)
        high = ratio(high_supported, high_total)
        if low is None or high is None:
            return None
        return low - high

    observed = difference(0)
    if observed is None:
        return None, None
    extreme = defined = 0
    for mask in range(1 << len(groups)):
        value = difference(mask)
        if value is None:
            continue
        defined += 1
        if abs(value) >= abs(observed):
            extreme += 1
    return observed, Fraction(extreme, defined) if defined else None


def summarize(rows, contrast="S"):
    def summary(label, selected, family_key):
        tasks = defaultdict(lambda: {arm: empty_counts() for arm in ARMS})
        for row in selected:
            tasks[family_key(row)][row["arm"]][row["verdict"]] += 1
        counts = count_rows(selected)
        diff, p_value = pooled_difference(tasks, contrast)
        return {
            "suite": label,
            "arms": {arm: metrics(counts[arm]) for arm in ARMS},
            "diff": diff,
            "p": p_value,
        }

    entries = [
        summary(
            suite,
            [row for row in rows if row["suite"] == suite],
            lambda row: row["task"],
        )
        for suite in sorted({row["suite"] for row in rows})
    ]
    entries.append(summary("combined", rows, lambda row: (row["suite"], row["task"])))
    return entries


def fmt_fraction(value):
    return "n/a" if value is None else f"{float(value):.4f}"


def fmt_p(value):
    return "n/a" if value is None else f"{float(value):.4g}"


def render(entries, contrast="S"):
    lines = [
        "| Suite | Arm | S | F | R | U | All | Support | Adverse | Unresolved |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for entry in entries:
        for arm in ARMS:
            m = entry["arms"][arm]
            counts = m["counts"]
            lines.append(
                f"| {entry['suite']} | {arm} | "
                + " | ".join(str(counts[verdict]) for verdict in VERDICTS)
                + f" | {m['all']} | {fmt_fraction(m['support'])} | "
                f"{fmt_fraction(m['adverse'])} | {fmt_fraction(m['unresolved'])} |"
            )
    lines += [
        "",
        "| Suite | Low-high support diff | P |"
        if contrast == "S"
        else f"| Suite | Low-high {contrast} diff | P |",
        "|---|---:|---:|",
    ]
    for entry in entries:
        lines.append(
            f"| {entry['suite']} | {fmt_fraction(entry['diff'])} | "
            f"{fmt_p(entry['p'])} |"
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="path to claim verdict CSV")
    parser.add_argument(
        "--contrast",
        choices=("S", "F", "FR"),
        default="S",
        help="Compare support, contradiction or contradiction plus irrelevance rates",
    )
    args = parser.parse_args()
    try:
        rows = load(args.csv)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(render(summarize(rows, args.contrast), args.contrast))


if __name__ == "__main__":
    main()
