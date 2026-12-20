#!/usr/bin/env python3
"""Print Markdown summaries of two-arm Pi reviewer results from a CSV file."""

import argparse
import csv
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import median

ARMS = ("native", "native-investigate")
EFFORT_ARMS = ("native-high", "native-low")
COLUMNS = (
    "suite",
    "task",
    "repeat",
    "arm",
    "possible",
    "hits",
    "alarms",
    "seconds",
    "tools",
    "requests",
    "input",
    "cached",
    "output",
    "reasoning",
    "estimated_usd",
)
TOKEN_COLUMNS = ("input", "cached", "output", "reasoning")


def parse_int(raw, name, positive=False):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an integer: {raw!r}") from None
    if value < 0 or (positive and value == 0):
        raise ValueError(
            f"{name} must be {'positive' if positive else 'nonnegative'}: {raw!r}"
        )
    return value


def parse_decimal(raw, name):
    try:
        value = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{name} must be a number: {raw!r}") from None
    if not value.is_finite() or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative: {raw!r}")
    return value


def load(path, arms=ARMS):
    with Path(path).open(newline="") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames is None or any(
            c not in reader.fieldnames for c in COLUMNS
        ):
            raise ValueError(f"CSV header must include: {', '.join(COLUMNS)}")
        rows = []
        for line, raw in enumerate(reader, 2):
            if any(raw.get(c) is None for c in COLUMNS):
                raise ValueError(f"line {line}: missing required column value")
            suite = raw["suite"].strip()
            task = raw["task"].strip()
            arm = raw["arm"].strip()
            if not suite or not task:
                raise ValueError(f"line {line}: suite and task must be nonempty")
            if arm not in arms:
                raise ValueError(f"line {line}: unknown arm {arm!r}")
            fixed = parse_int(raw.get("fixed", "0"), f"line {line} fixed")
            if fixed not in (0, 1):
                raise ValueError(f"line {line}: invalid fixed flag")
            possible = parse_int(
                raw["possible"], f"line {line} possible", positive=not fixed
            )
            if fixed and possible:
                raise ValueError("corrected controls cannot add opportunities")
            hits = parse_int(raw["hits"], f"line {line} hits")
            if hits > possible:
                raise ValueError(
                    f"line {line}: hits {hits} exceeds possible {possible}"
                )
            row = {
                "suite": suite,
                "task": task,
                "fixed": fixed,
                "repeat": parse_int(raw["repeat"], f"line {line} repeat"),
                "arm": arm,
                "possible": possible,
                "hits": hits,
                "alarms": parse_int(raw["alarms"], f"line {line} alarms"),
            }
            for col in (
                "seconds",
                "tools",
                "requests",
                *TOKEN_COLUMNS,
                "estimated_usd",
            ):
                row[col] = parse_decimal(raw[col], f"line {line} {col}")
            rows.append(row)
    if not rows:
        raise ValueError("CSV contains no data rows")

    pairs = defaultdict(dict)
    tasks_by_suite = defaultdict(set)
    for row in rows:
        key = (row["suite"], row["task"], row["repeat"], row["fixed"])
        if row["arm"] in pairs[key]:
            raise ValueError(f"duplicate arm for {key}")
        pairs[key][row["arm"]] = row["possible"]
        tasks_by_suite[row["suite"]].add(row["task"])
    for key, counts in pairs.items():
        if len(counts) != 2 or len(set(counts.values())) != 1:
            raise ValueError(f"missing or mismatched pair for {key}")
        if "fixed" in reader.fieldnames and (*key[:-1], 1 - key[-1]) not in pairs:
            raise ValueError(f"missing buggy or corrected version for {key}")
    for suite, tasks in tasks_by_suite.items():
        if len(tasks) > 12:
            raise ValueError(f"suite {suite!r} has more than 12 tasks")
    return rows


def sign_flip_p(differences):
    """Exact two-sided paired sign-flip p-value."""
    n = len(differences)
    observed = abs(sum(differences, 0))
    extreme = 0
    for mask in range(1 << n):
        total = sum((d if mask & (1 << i) else -d) for i, d in enumerate(differences))
        if abs(total) >= observed:
            extreme += 1
    return extreme / (1 << n)


def summarize(rows, arms=ARMS):
    by_suite = defaultdict(list)
    for row in rows:
        by_suite[row["suite"]].append(row)
    summaries = []
    for suite in sorted(by_suite):
        suite_rows = by_suite[suite]
        tasks = sorted({r["task"] for r in suite_rows})
        by_task = defaultdict(list)
        for r in suite_rows:
            by_task[r["task"], r["arm"]].append(r)

        def total(task, arm, metric):
            return sum(r[metric] for r in by_task[task, arm])

        arm_stats = {}
        for arm in arms:
            arm_rows = [r for r in suite_rows if r["arm"] == arm]
            hits = sum(r["hits"] for r in arm_rows)
            possible = sum(r["possible"] for r in arm_rows)
            seconds = [r["seconds"] for r in arm_rows]
            tokens = {k: sum(r[k] for r in arm_rows) for k in TOKEN_COLUMNS}
            usd = sum((r["estimated_usd"] for r in arm_rows), Decimal(0))
            task_recalls = [
                total(t, arm, "hits") / total(t, arm, "possible") for t in tasks
            ]
            arm_stats[arm] = {
                "hits": hits,
                "possible": possible,
                "alarms": sum(r["alarms"] for r in arm_rows),
                "micro_recall": hits / possible,
                "family_recall": sum(task_recalls) / len(task_recalls),
                "usd": usd,
                "usd_per_hit": usd / hits if hits else None,
                "total_s": sum(seconds, Decimal(0)),
                "median_s": median(seconds),
                "tools": sum((r["tools"] for r in arm_rows), Decimal(0)),
                "requests": sum((r["requests"] for r in arm_rows), Decimal(0)),
                "tokens": tokens,
            }
        p_values = {}
        for metric in ("hits", "estimated_usd", "seconds"):
            differences = [
                total(t, arms[0], metric) - total(t, arms[1], metric) for t in tasks
            ]
            p_values[metric] = sign_flip_p(differences)
        summaries.append(
            {
                "suite": suite,
                "tasks": len(tasks),
                "families": {
                    task: {
                        arm: (
                            total(task, arm, "hits"),
                            total(task, arm, "estimated_usd"),
                        )
                        for arm in arms
                    }
                    for task in tasks
                },
                "arms": arm_stats,
                "p_hits": p_values["hits"],
                "p_usd": p_values["estimated_usd"],
                "p_seconds": p_values["seconds"],
            }
        )
    return summaries


def fmt_decimal(value, places):
    return "n/a" if value is None else f"{value:.{places}f}"


def render(summaries, arms=ARMS):
    lines = [
        "| Suite | Arm | Hits | Possible | Micro recall | Mean family recall | Alarms | USD | USD/hit | Total s | Median s | Tools | Requests | Input | Cached | Output | Reasoning |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for entry in summaries:
        for arm in arms:
            m = entry["arms"][arm]
            lines.append(
                f"| {entry['suite']} | {arm} | {m['hits']} | {m['possible']} | "
                f"{m['micro_recall']:.4f} | {m['family_recall']:.4f} | {m['alarms']} | "
                f"{m['usd']:.6f} | {fmt_decimal(m['usd_per_hit'], 6)} | "
                f"{m['total_s']:.2f} | {m['median_s']:.2f} | {m['tools']:.0f} | "
                f"{m['requests']:.0f} | "
                + " | ".join(str(m["tokens"][k]) for k in TOKEN_COLUMNS)
                + " |"
            )
    arm_labels = [arm[:1].upper() + arm[1:] for arm in arms]
    lines += [
        "",
        "| Suite | Tasks | P(hits) | P(USD) | P(seconds) |",
        "|---|---:|---:|---:|---:|",
    ]
    for entry in summaries:
        lines.append(
            f"| {entry['suite']} | {entry['tasks']} | {entry['p_hits']:.4g} | "
            f"{entry['p_usd']:.4g} | {entry['p_seconds']:.4g} |"
        )
    lines += [
        "",
        f"| Suite | Family | {arm_labels[0]} hits | {arm_labels[0]} USD | {arm_labels[1]} hits | {arm_labels[1]} USD |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for entry in summaries:
        for task, values in entry["families"].items():
            (ha, ca), (hb, cb) = [values[arm] for arm in arms]
            lines.append(
                f"| {entry['suite']} | {task} | {ha} | {ca:.6f} | {hb} | {cb:.6f} |"
            )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="path to reviewer results CSV")
    parser.add_argument(
        "--effort-pair",
        action="store_true",
        help="compare native-high and native-low instead of native and native-investigate",
    )
    args = parser.parse_args()
    arms = EFFORT_ARMS if args.effort_pair else ARMS
    try:
        rows = load(args.csv, arms)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(render(summarize(rows, arms), arms))


if __name__ == "__main__":
    main()
