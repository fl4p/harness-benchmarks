#!/usr/bin/env python3
"""Paired issue-cluster effects for the required/optional/absent field trial.

The CLI reads a trial CSV with columns ``rep,task,arm,passed,requests,tools,
observed_usd,worker_s`` and writes one JSON object to stdout.  Arms are
``required``, ``optional`` and ``absent``.  The parent checks that the design
is complete and balanced.

Comparisons are ``absent_vs_required`` (primary), ``optional_vs_required``
(exploratory) and ``absent_vs_optional`` (exploratory).  For a comparison of
``left`` against ``right``, relative changes are
``100 * (left / right - 1)`` and pass-rate differences are
``left_rate - right_rate`` in percentage points.  Cost and worker-time
endpoints divide total spend/time, including failed trials, by passes.

Uncertainty comes from 10,000 paired bootstrap resamples of whole issue
clusters.  A cluster contains every round and every arm for one task.
Undefined denominators produce a null point estimate or null interval and are
counted explicitly in the bootstrap draw counts.
"""

import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import random
import sys

SEED = 20261218
DRAWS = 10000
ARMS = ("required", "optional", "absent")
REQUIRED_COLUMNS = (
    "rep",
    "task",
    "arm",
    "passed",
    "requests",
    "tools",
    "observed_usd",
    "worker_s",
)
COMPARISONS = (
    ("absent_vs_required", "absent", "required", "primary"),
    ("optional_vs_required", "optional", "required", "exploratory"),
    ("absent_vs_optional", "absent", "optional", "exploratory"),
)
RATIO_METRICS = ("observed_usd_per_pass", "worker_s_per_pass", "requests", "tools")


def _nonnegative(value, label):
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a finite nonnegative number")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError(f"{label} must be a finite nonnegative number")
        try:
            number = float(text)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"{label} must be a finite nonnegative number") from exc
    elif isinstance(value, (int, float)):
        number = value
    else:
        raise ValueError(f"{label} must be a finite nonnegative number")
    try:
        finite = math.isfinite(number)
    except (OverflowError, TypeError):
        finite = False
    if not finite or number < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    return float(number)


def _passed(value, label):
    if isinstance(value, str):
        text = value.strip()
        if text in ("0", "1"):
            return int(text)
    elif type(value) is bool:
        return int(value)
    elif type(value) is int and value in (0, 1):
        return value
    raise ValueError(f"{label} must be 0 or 1")


def _rep(value, label):
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label} must be a nonempty rep identifier")
    if isinstance(value, str):
        if not value.strip():
            raise ValueError(f"{label} must be a nonempty rep identifier")
        return value
    if isinstance(value, int):
        return str(value)
    raise ValueError(f"{label} must be a nonempty rep identifier")


def _coerce_rows(rows, arms=ARMS):
    if not isinstance(rows, list):
        raise TypeError("rows must be a list of dict records")
    if not rows:
        raise ValueError("trial CSV contains no rows")

    prepared = []
    seen = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TypeError(f"rows[{index}] must be a dict")
        missing = [column for column in REQUIRED_COLUMNS if column not in row]
        if missing:
            raise ValueError(f"rows[{index}] missing columns: {missing}")

        task = row["task"]
        if not isinstance(task, str):
            raise ValueError(f"rows[{index}][task] must be a string")
        if not task.strip():
            raise ValueError(f"rows[{index}][task] must be nonempty")
        rep = _rep(row["rep"], f"rows[{index}][rep]")
        arm = row["arm"]
        if arm not in arms:
            raise ValueError(f"rows[{index}][arm] must be one of {arms}, got {arm!r}")
        key = (task, rep, arm)
        if key in seen:
            raise ValueError(
                f"duplicate trial: task={task!r}, rep={rep!r}, arm={arm!r}"
            )
        seen.add(key)

        prepared.append(
            {
                "rep": rep,
                "task": task,
                "arm": arm,
                "passed": _passed(row["passed"], f"rows[{index}][passed]"),
                "requests": _nonnegative(row["requests"], f"rows[{index}][requests]"),
                "tools": _nonnegative(row["tools"], f"rows[{index}][tools]"),
                "observed_usd": _nonnegative(
                    row["observed_usd"], f"rows[{index}][observed_usd]"
                ),
                "worker_s": _nonnegative(row["worker_s"], f"rows[{index}][worker_s]"),
            }
        )

    prepared.sort(key=lambda row: (row["task"], row["rep"], row["arm"]))
    return prepared


def _read_csv(stream):
    reader = csv.DictReader(stream)
    if reader.fieldnames is None:
        raise ValueError("trial CSV has no header")
    missing = [column for column in REQUIRED_COLUMNS if column not in reader.fieldnames]
    if missing:
        raise ValueError(f"trial CSV missing required columns: {missing}")
    return _coerce_rows(list(reader))


def load(path):
    """Load and validate a trial CSV path (or ``-`` for stdin)."""
    if str(path) == "-":
        return _read_csv(sys.stdin)
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        return _read_csv(stream)


def _quantile(ordered, probability):
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * probability
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return float(ordered[low])
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _ci95(values):
    if not values:
        return None
    ordered = sorted(values)
    return [_quantile(ordered, 0.025), _quantile(ordered, 0.975)]


def _prepare_clusters(rows, arms):
    grouped = defaultdict(lambda: {arm: [] for arm in arms})
    reps = set()
    for row in rows:
        grouped[row["task"]][row["arm"]].append(row)
        reps.add(row["rep"])

    tasks = sorted(grouped)
    for task in tasks:
        for arm in arms:
            if {r["rep"] for r in grouped[task][arm]} != reps:
                raise ValueError(f"Unpaired rows for {task}/{arm}")
    clusters = []
    for task in tasks:
        per_arm = []
        for arm in arms:
            part = grouped[task][arm]
            per_arm.append(
                (
                    len(part),
                    sum(row["passed"] for row in part),
                    *(
                        math.fsum(row[k] for row in part)
                        for k in ("observed_usd", "worker_s", "requests", "tools")
                    ),
                )
            )
        clusters.append(tuple(per_arm))
    return tasks, sorted(reps), clusters


def _sum_clusters(clusters, indices):
    totals = [[0, 0, 0.0, 0.0, 0.0, 0.0] for _ in clusters[0]]
    for index in indices:
        cluster = clusters[index]
        for arm_index, values in enumerate(cluster):
            total = totals[arm_index]
            total[0] += values[0]
            total[1] += values[1]
            total[2] += values[2]
            total[3] += values[3]
            total[4] += values[4]
            total[5] += values[5]
    return totals


def summarize(rows, draws=DRAWS, seed=SEED, *, arms=ARMS, comparisons_spec=COMPARISONS):
    """Return paired issue-cluster bootstrap effects and raw arm totals."""
    if isinstance(draws, bool) or not isinstance(draws, int) or draws < 1:
        raise ValueError("draws must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    prepared = _coerce_rows(rows, arms)
    tasks, reps, clusters = _prepare_clusters(prepared, arms)
    n_tasks = len(tasks)

    def metrics(v):
        n, passed, usd, seconds, requests, tools = v
        return dict(
            trials=n,
            passes=passed,
            pass_rate=passed / n,
            observed_usd=usd,
            worker_s=seconds,
            requests=requests,
            tools=tools,
            observed_usd_per_pass=usd / passed if passed else None,
            worker_s_per_pass=seconds / passed if passed else None,
        )

    def totals(indices):
        return dict(zip(arms, map(metrics, _sum_clusters(clusters, indices))))

    def compare(pair, left, right, metric):
        a, b = pair[left][metric], pair[right][metric]
        if metric == "pass_rate":
            return 100 * (a - b)
        return 100 * (a / b - 1) if a is not None and b else None

    point = totals(range(n_tasks))
    rng = random.Random(seed)
    samples = [totals(rng.choices(range(n_tasks), k=n_tasks)) for _ in range(draws)]
    comparisons = {}
    for name, left, right, role in comparisons_spec:
        entry = dict(role=role, left=left, right=right)
        for metric in (*RATIO_METRICS, "pass_rate"):
            key = "difference_pp" if metric == "pass_rate" else "pct_change"
            values = [compare(sample, left, right, metric) for sample in samples]
            valid = [v for v in values if v is not None]
            estimate = compare(point, left, right, metric)
            entry[metric] = {
                key: estimate,
                key + "_ci95": _ci95(valid),
                "reason": "undefined denominator" if estimate is None else None,
                "bootstrap_undefined_draws": draws - len(valid),
            }
        comparisons[name] = entry
    return dict(
        seed=seed,
        draws=draws,
        tasks=n_tasks,
        reps=reps,
        raw_totals=point,
        comparisons=comparisons,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "csv", nargs="?", help="trial CSV path, or - for stdin (default: -)"
    )
    parser.add_argument("--csv", dest="csv_option", help="trial CSV path")
    parser.add_argument("--draws", type=int, default=DRAWS)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    if args.csv and args.csv_option:
        parser.error("give the CSV path either positionally or with --csv, not both")
    path = args.csv_option or args.csv or "-"
    try:
        rows = load(path)
        result = summarize(rows, draws=args.draws, seed=args.seed)
    except (OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
