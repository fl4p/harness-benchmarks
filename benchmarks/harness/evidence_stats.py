"""Paired analysis for a three-arm prompt pilot.

Input is a CSV with one row per task and arm. Required columns are ``task``,
``arm``, ``passed``, ``requests``, ``tools`` and ``usd``. Arms are ``both``,
``evidence`` and ``review``; ``passed`` must be 0 or 1. ``review`` totals
already include the baseline, so reported totals are just the sums of each
arm's rows and no baseline is added or subtracted again.

Every task must have exactly one row for each arm. Missing, duplicate,
malformed and nonfinite rows are rejected rather than skipped. Accuracy
differences are in percentage points relative to ``both``. Their 95% intervals
come from a paired issue bootstrap (resampling whole tasks with all arms kept
together) with seed 20261220 and 10000 draws. The paired test is the exact
two-sided McNemar test over discordant tasks. Requests, tools and cost per pass
use all rows, including failed tasks, in the numerator and passed tasks in the
denominator.
"""

import argparse
from decimal import Decimal, InvalidOperation
import csv
import json
import math
from pathlib import Path
import random
import sys

SEED = 20261220
DRAWS = 10000
ARMS = ("both", "evidence", "review")
BASELINE = "both"
COMPARED_ARMS = ("evidence", "review")
COLUMNS = ("task", "arm", "passed", "requests", "tools", "usd")
CI_LEVEL = 0.95


def _finite_nonneg(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite nonnegative number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or value < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    return float(value)


def _parse_csv_usd(text, label):
    if not isinstance(text, str) or not text or text != text.strip() or "_" in text:
        raise ValueError(f"{label} must be a finite nonnegative number")
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label} must be a finite nonnegative number") from exc
    if not number.is_finite() or number < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    value = float(number)
    if not math.isfinite(value):
        raise ValueError(f"{label} must be a finite nonnegative number")
    return value


def _parse_nonneg_int(text, label):
    if (
        not isinstance(text, str)
        or not text
        or not text.isascii()
        or not text.isdigit()
    ):
        raise ValueError(f"{label} must be a nonnegative integer")
    return int(text)


def _finite_total(values, label):
    try:
        total = math.fsum(values)
    except OverflowError as exc:
        raise ValueError(f"{label} total is not finite") from exc
    if not math.isfinite(total):
        raise ValueError(f"{label} total is not finite")
    return total


def _per_pass(total, passes, label):
    if passes == 0:
        return None
    try:
        value = total / passes
    except OverflowError as exc:
        raise ValueError(f"{label} per pass is not finite") from exc
    if not math.isfinite(value):
        raise ValueError(f"{label} per pass is not finite")
    return value


def load(path):
    """Read and validate a pilot CSV, returning typed row dictionaries."""
    try:
        with Path(path).open(newline="", encoding="utf-8") as source:
            reader = csv.reader(source, strict=True)
            try:
                header = next(reader)
            except StopIteration as exc:
                raise ValueError("CSV is empty") from exc
            if len(header) != len(set(header)):
                raise ValueError("CSV header contains duplicate columns")
            if set(header) != set(COLUMNS):
                raise ValueError(
                    f"CSV header must contain exactly columns {COLUMNS}"
                )
            positions = {name: header.index(name) for name in COLUMNS}
            rows = []
            for line, values in enumerate(reader, start=2):
                if len(values) != len(COLUMNS):
                    raise ValueError(
                        f"line {line}: expected {len(COLUMNS)} fields, "
                        f"found {len(values)}"
                    )
                row = {
                    name: values[positions[name]]
                    for name in COLUMNS
                }
                task = row["task"]
                if not task.strip():
                    raise ValueError(f"line {line}: task must be nonempty")
                arm = row["arm"]
                if arm not in ARMS:
                    raise ValueError(
                        f"line {line}: arm must be one of {ARMS}"
                    )
                passed_text = row["passed"]
                if passed_text not in ("0", "1"):
                    raise ValueError(f"line {line}: passed must be 0 or 1")
                rows.append(
                    {
                        "task": task,
                        "arm": arm,
                        "passed": int(passed_text),
                        "requests": _parse_nonneg_int(
                            row["requests"], f"line {line}: requests"
                        ),
                        "tools": _parse_nonneg_int(
                            row["tools"], f"line {line}: tools"
                        ),
                        "usd": _parse_csv_usd(row["usd"], f"line {line}: usd"),
                    }
                )
    except csv.Error as exc:
        raise ValueError(f"malformed CSV: {exc}") from exc
    if not rows:
        raise ValueError("CSV has no data rows")
    _prepare(rows)
    return rows


def _prepare(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a nonempty list of dicts")
    cells = {}
    required = set(COLUMNS)
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{index}] must be a dict")
        missing = sorted(required - set(row))
        if missing:
            raise ValueError(f"rows[{index}] missing keys: {missing}")
        task = row["task"]
        if not isinstance(task, str) or not task.strip():
            raise ValueError(f"rows[{index}][task] must be a nonempty string")
        arm = row["arm"]
        if arm not in ARMS:
            raise ValueError(f"rows[{index}][arm] must be one of {ARMS}")
        passed = row["passed"]
        if type(passed) is not int or passed not in (0, 1):
            raise ValueError(f"rows[{index}][passed] must be 0 or 1")
        requests = row["requests"]
        if type(requests) is not int or requests < 0:
            raise ValueError(
                f"rows[{index}][requests] must be a nonnegative integer"
            )
        tools = row["tools"]
        if type(tools) is not int or tools < 0:
            raise ValueError(f"rows[{index}][tools] must be a nonnegative integer")
        usd = _finite_nonneg(row["usd"], f"rows[{index}][usd]")
        key = (task, arm)
        if key in cells:
            raise ValueError(
                f"duplicate row: task={task!r}, arm={arm!r}"
            )
        cells[key] = {
            "passed": passed,
            "requests": requests,
            "tools": tools,
            "usd": usd,
        }

    tasks = sorted({task for task, _ in cells})
    if not tasks:
        raise ValueError("no tasks found")
    for task in tasks:
        for arm in ARMS:
            if (task, arm) not in cells:
                raise ValueError(
                    f"incomplete design: missing task={task!r}, arm={arm!r}"
                )
    return tasks, cells


def mcnemar_exact(gains, losses):
    """Exact two-sided paired McNemar p value (binomial over discordants)."""
    if type(gains) is not int or type(losses) is not int:
        raise ValueError("gains and losses must be integers")
    if gains < 0 or losses < 0:
        raise ValueError("gains and losses must be nonnegative")
    discordant = gains + losses
    if discordant == 0:
        return 1.0
    tail = sum(
        math.comb(discordant, k)
        for k in range(min(gains, losses) + 1)
    )
    return min(1.0, 2.0 * tail / (2**discordant))


def _quantile(ordered, probability):
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * probability
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return float(ordered[low])
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _percentile_ci(values):
    ordered = sorted(values)
    alpha = (1.0 - CI_LEVEL) / 2.0
    return [_quantile(ordered, alpha), _quantile(ordered, 1.0 - alpha)]


def summarize(rows, draws=DRAWS, seed=SEED):
    """Summarize a complete three-arm paired pilot."""
    if type(draws) is not int or draws < 1:
        raise ValueError("draws must be a positive integer")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    tasks, cells = _prepare(rows)
    task_count = len(tasks)

    totals = {}
    for arm in ARMS:
        arm_rows = [cells[(task, arm)] for task in tasks]
        passes = sum(row["passed"] for row in arm_rows)
        requests = sum(row["requests"] for row in arm_rows)
        tools = sum(row["tools"] for row in arm_rows)
        usd = _finite_total(
            (row["usd"] for row in arm_rows), f"{arm} usd"
        )
        totals[arm] = {
            "tasks": task_count,
            "passes": passes,
            "accuracy": passes / task_count,
            "accuracy_pct": 100.0 * passes / task_count,
            "requests": requests,
            "tools": tools,
            "usd": usd,
            "requests_per_pass": _per_pass(
                requests, passes, f"{arm} requests"
            ),
            "tools_per_pass": _per_pass(tools, passes, f"{arm} tools"),
            "cost_per_pass": _per_pass(usd, passes, f"{arm} usd"),
            "per_pass_reason": None if passes else "no_passes",
        }

    pairs = {
        arm: [
            (cells[(task, BASELINE)]["passed"], cells[(task, arm)]["passed"])
            for task in tasks
        ]
        for arm in COMPARED_ARMS
    }
    point_diffs = {}
    for arm in COMPARED_ARMS:
        paired = pairs[arm]
        base_passes = sum(base for base, _ in paired)
        arm_passes = sum(other for _, other in paired)
        point_diffs[arm] = 100.0 * (arm_passes - base_passes) / task_count

    rng = random.Random(seed)
    boot_diffs = {arm: [] for arm in COMPARED_ARMS}
    indices = range(task_count)
    for _ in range(draws):
        sample = rng.choices(indices, k=task_count)
        for arm in COMPARED_ARMS:
            paired = pairs[arm]
            base_passes = 0
            arm_passes = 0
            for index in sample:
                base_passed, arm_passed = paired[index]
                base_passes += base_passed
                arm_passes += arm_passed
            boot_diffs[arm].append(
                100.0 * (arm_passes - base_passes) / task_count
            )

    comparisons = {}
    for arm in COMPARED_ARMS:
        paired = pairs[arm]
        gains = sum(
            1 for base, other in paired if base == 0 and other == 1
        )
        losses = sum(
            1 for base, other in paired if base == 1 and other == 0
        )
        comparisons[f"{arm}_vs_{BASELINE}"] = {
            "arm": arm,
            "baseline": BASELINE,
            "accuracy_diff_pp": point_diffs[arm],
            "accuracy_diff_pp_ci95": _percentile_ci(boot_diffs[arm]),
            "mcnemar_p": mcnemar_exact(gains, losses),
            "gains": gains,
            "losses": losses,
            "discordant": gains + losses,
        }

    return {
        "seed": seed,
        "draws": draws,
        "ci_level": CI_LEVEL,
        "tasks": task_count,
        "totals": totals,
        "comparisons": comparisons,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="pilot CSV path")
    args = parser.parse_args(argv)
    try:
        result = summarize(load(args.input))
    except (OSError, ValueError) as exc:
        print(f"evidence_stats: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, allow_nan=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
