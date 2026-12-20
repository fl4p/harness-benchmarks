"""Summarize handoff benchmark rows without pricing missing meters as zero.

Input is an iterable of dicts (a list or ``csv.DictReader`` rows) with one row
per task and arm. Fields: ``task``, ``group``, ``client`` (codex, claude, pi),
``arm`` (solo, manual, auto), ``grade`` (pass, fail, invalid, unverified),
``parent_usd``, ``child_usd`` (numeric decimal string, or empty when missing),
``parent_tokens``, ``child_tokens`` (int or integer string, or empty),
``seconds`` (float or string, or empty), and ``parent_calls`` (int or empty).
Duplicate task/arm rows, malformed values, missing arms for a task, and a
task whose group or client differs between arms are rejected.

Only grades of ``pass`` count as passes; ``unverified`` and ``invalid`` are
reported separately and never treated as passes. A row is fully metered only
when every meter field (parent/child USD, parent/child tokens, seconds and
parent calls) is present and nonempty. All meter-dependent metrics, and the
paired comparisons, use the common fully metered subset: tasks where all three
arms are fully metered. Partial rows are never counted as free.

Result names (all JSON-serializable):
  tasks, common_metered_tasks
  excluded: {tasks, rows, incomplete_rows, missing_by_field}
  unverified: {total, by_arm, by_client, in_common_subset}
  by_arm[arm], by_client[client]:
    rows, tasks, passed, failed, invalid, unverified, pass_rate,
    parent_usd, child_usd, cost_usd, cost_per_pass_usd,
    parent_tokens, child_tokens, total_tokens, tokens_per_pass,
    parent_calls, parent_calls_per_pass, wall_seconds, seconds_per_pass
  comparisons[manual_vs_solo | auto_vs_solo | auto_vs_manual]:
    a, b, tasks, cost_a_usd, cost_b_usd, cost_difference_pct,
    ci95_pct, bootstrap {draws, seed, undefined_draws},
    wins, losses, ties, quality_tasks,
    quality_excluded_unverified, quality_excluded_invalid

Comparison names put the first arm (``a``) before the second (``b``).
``cost_difference_pct`` is 100 * (cost_a - cost_b) / cost_b over all common
fully metered tasks (attempts of every grade are included). Positive values
mean ``a`` costs more. The 95% interval is a deterministic percentile paired
bootstrap that resamples whole tasks with replacement, seeded with ``seed``
(default 20261220). Draws with zero baseline cost are undefined and counted.
Quality wins/losses/ties compare pass vs fail on common tasks where both arms
have a verified grade (pass or fail); win means ``a`` passed and ``b`` failed.
"""

from collections import Counter
import csv
from decimal import Decimal, InvalidOperation
import math
import random
import re

ARMS = ("solo", "manual", "auto")
CLIENTS = ("codex", "claude", "pi")
GRADES = ("pass", "fail", "invalid", "unverified")
VERIFIED_GRADES = ("pass", "fail")
METER_FIELDS = (
    "parent_usd",
    "child_usd",
    "parent_tokens",
    "child_tokens",
    "seconds",
    "parent_calls",
)
REQUIRED_FIELDS = ("task", "group", "client", "arm", "grade")
COMPARISONS = (
    ("manual_vs_solo", "manual", "solo"),
    ("auto_vs_solo", "auto", "solo"),
    ("auto_vs_manual", "auto", "manual"),
)
DEFAULT_DRAWS = 10000
DEFAULT_SEED = 20261220
_INT_RE = re.compile(r"[0-9]+")


def _text(value, label):
    if value is None or not isinstance(value, str):
        raise ValueError(f"{label} must be a nonempty string")
    value = value.strip()
    if not value:
        raise ValueError(f"{label} must be a nonempty string")
    return value


def _meter_present(row, field):
    if field not in row:
        return False
    value = row[field]
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def _usd(value, label):
    if not _meter_present({"v": value}, "v"):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a nonnegative decimal")
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, (int, float, str)):
        text = value.strip() if isinstance(value, str) else str(value)
        try:
            number = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError(f"{label} must be a nonnegative decimal") from exc
    else:
        raise ValueError(f"{label} must be a nonnegative decimal")
    if not number.is_finite() or number < 0:
        raise ValueError(f"{label} must be a nonnegative decimal")
    return number


def _integer(value, label):
    if not _meter_present({"v": value}, "v"):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a nonnegative integer")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str):
        text = value.strip()
        if not _INT_RE.fullmatch(text):
            raise ValueError(f"{label} must be a nonnegative integer")
        number = int(text)
    else:
        raise ValueError(f"{label} must be a nonnegative integer")
    if number < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return number


def _seconds(value, label):
    if not _meter_present({"v": value}, "v"):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{label} must be nonnegative seconds")
    if isinstance(value, (int, float, str)):
        text = value.strip() if isinstance(value, str) else str(value)
        try:
            number = float(text)
        except ValueError as exc:
            raise ValueError(f"{label} must be nonnegative seconds") from exc
    else:
        raise ValueError(f"{label} must be nonnegative seconds")
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{label} must be nonnegative seconds")
    return number


def _prepare(rows):
    if isinstance(rows, dict) or rows is None:
        raise ValueError("rows must be a nonempty iterable of dicts")
    if isinstance(rows, (str, bytes)):
        raise ValueError("rows must be a nonempty iterable of dicts")
    try:
        rows = list(rows)
    except TypeError as exc:
        raise ValueError("rows must be a nonempty iterable of dicts") from exc
    if not rows:
        raise ValueError("rows must be a nonempty iterable of dicts")

    cells = {}
    task_meta = {}
    missing_by_field = Counter()
    incomplete_rows = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{index}] must be a dict")
        missing_keys = [key for key in REQUIRED_FIELDS if key not in row]
        if missing_keys:
            raise ValueError(f"rows[{index}] missing keys: {missing_keys}")
        task = _text(row["task"], f"rows[{index}][task]")
        group = _text(row["group"], f"rows[{index}][group]")
        client = _text(row["client"], f"rows[{index}][client]")
        if client not in CLIENTS:
            raise ValueError(f"rows[{index}][client] must be one of {CLIENTS}")
        arm = _text(row["arm"], f"rows[{index}][arm]")
        if arm not in ARMS:
            raise ValueError(f"rows[{index}][arm] must be one of {ARMS}")
        grade = _text(row["grade"], f"rows[{index}][grade]")
        if grade not in GRADES:
            raise ValueError(f"rows[{index}][grade] must be one of {GRADES}")

        key = (task, arm)
        if key in cells:
            raise ValueError(f"duplicate row: task={task!r}, arm={arm!r}")
        meta = (group, client)
        if task in task_meta and task_meta[task] != meta:
            raise ValueError(
                f"inconsistent group/client for task={task!r}: "
                f"{task_meta[task]} vs {meta}"
            )
        task_meta[task] = meta

        meters = {
            "parent_usd": _usd(row.get("parent_usd"), f"rows[{index}][parent_usd]"),
            "child_usd": _usd(row.get("child_usd"), f"rows[{index}][child_usd]"),
            "parent_tokens": _integer(
                row.get("parent_tokens"), f"rows[{index}][parent_tokens]"
            ),
            "child_tokens": _integer(
                row.get("child_tokens"), f"rows[{index}][child_tokens]"
            ),
            "seconds": _seconds(row.get("seconds"), f"rows[{index}][seconds]"),
            "parent_calls": _integer(
                row.get("parent_calls"), f"rows[{index}][parent_calls]"
            ),
        }
        missing = [field for field in METER_FIELDS if meters[field] is None]
        if missing:
            incomplete_rows += 1
            for field in missing:
                missing_by_field[field] += 1
        cells[key] = {
            "task": task,
            "group": group,
            "client": client,
            "arm": arm,
            "grade": grade,
            "full_metered": not missing,
            **meters,
        }

    tasks = sorted(task_meta)
    for task in tasks:
        for arm in ARMS:
            if (task, arm) not in cells:
                raise ValueError(
                    f"incomplete design: task={task!r} missing arm={arm!r}"
                )
    missing_by_field = {field: missing_by_field[field] for field in METER_FIELDS}
    return rows, tasks, task_meta, cells, incomplete_rows, missing_by_field


def _round(value, places=8):
    return round(float(value), places)


def _aggregate(rows):
    counts = Counter(row["grade"] for row in rows)
    passed = counts["pass"]
    parent_usd = sum((row["parent_usd"] for row in rows), Decimal("0"))
    child_usd = sum((row["child_usd"] for row in rows), Decimal("0"))
    cost_usd = parent_usd + child_usd
    parent_tokens = sum(row["parent_tokens"] for row in rows)
    child_tokens = sum(row["child_tokens"] for row in rows)
    total_tokens = parent_tokens + child_tokens
    parent_calls = sum(row["parent_calls"] for row in rows)
    wall_seconds = sum(row["seconds"] for row in rows)
    row_count = len(rows)
    tasks = len({row["task"] for row in rows})
    return {
        "rows": row_count,
        "tasks": tasks,
        "passed": passed,
        "failed": counts["fail"],
        "invalid": counts["invalid"],
        "unverified": counts["unverified"],
        "pass_rate": _round(passed / row_count, 6) if row_count else None,
        "parent_usd": _round(parent_usd),
        "child_usd": _round(child_usd),
        "cost_usd": _round(cost_usd),
        "cost_per_pass_usd": (_round(cost_usd / passed) if passed else None),
        "parent_tokens": parent_tokens,
        "child_tokens": child_tokens,
        "total_tokens": total_tokens,
        "tokens_per_pass": (_round(total_tokens / passed, 2) if passed else None),
        "parent_calls": parent_calls,
        "parent_calls_per_pass": (_round(parent_calls / passed, 4) if passed else None),
        "wall_seconds": _round(wall_seconds, 6),
        "seconds_per_pass": (_round(wall_seconds / passed, 6) if passed else None),
    }


def _percentile(sorted_values, probability):
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = (len(sorted_values) - 1) * probability
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return sorted_values[low]
    fraction = position - low
    return sorted_values[low] * (1 - fraction) + sorted_values[high] * fraction


def _bootstrap_pct(cost_a, cost_b, draws, seed):
    if not cost_a:
        return {"draws": draws, "seed": seed, "undefined_draws": 0}, None
    rng = random.Random(seed)
    values = []
    undefined = 0
    size = len(cost_a)
    for _ in range(draws):
        total_a = 0.0
        total_b = 0.0
        for _ in range(size):
            index = rng.randrange(size)
            total_a += cost_a[index]
            total_b += cost_b[index]
        if total_b == 0:
            undefined += 1
        else:
            values.append((total_a - total_b) / total_b * 100)
    interval = None
    if values:
        values.sort()
        interval = [
            _round(_percentile(values, 0.025), 6),
            _round(_percentile(values, 0.975), 6),
        ]
    return {
        "draws": draws,
        "seed": seed,
        "undefined_draws": undefined,
    }, interval


def summarize(rows, *, draws=DEFAULT_DRAWS, seed=DEFAULT_SEED):
    if isinstance(draws, bool) or not isinstance(draws, int) or draws < 1:
        raise ValueError("draws must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    all_rows, tasks, task_meta, cells, incomplete_rows, missing_by_field = _prepare(
        rows
    )

    common_tasks = [
        task
        for task in tasks
        if all(cells[(task, arm)]["full_metered"] for arm in ARMS)
    ]
    common_set = set(common_tasks)
    excluded_tasks = [task for task in tasks if task not in common_set]
    excluded_rows = 3 * len(excluded_tasks)

    unverified_by_arm = {arm: 0 for arm in ARMS}
    unverified_by_client = {client: 0 for client in CLIENTS}
    unverified_common = 0
    for row in all_rows:
        if row["grade"] != "unverified":
            continue
        arm = row["arm"]
        client = row["client"]
        task = row["task"]
        if arm in unverified_by_arm:
            unverified_by_arm[arm] += 1
        if client in unverified_by_client:
            unverified_by_client[client] += 1
        if task in common_set:
            unverified_common += 1
    unverified_total = sum(unverified_by_arm.values())

    by_arm = {
        arm: _aggregate([cells[(task, arm)] for task in common_tasks]) for arm in ARMS
    }
    all_outcomes = {
        arm: dict(Counter(cells[(task, arm)]["grade"] for task in tasks))
        for arm in ARMS
    }
    by_client_arm = {}
    by_client = {}
    for client in CLIENTS:
        client_rows = [
            cells[(task, arm)]
            for task in common_tasks
            if task_meta[task][1] == client
            for arm in ARMS
        ]
        by_client[client] = _aggregate(client_rows)
        by_client_arm[client] = {
            arm: _aggregate([r for r in client_rows if r["arm"] == arm]) for arm in ARMS
        }

    comparisons = {}
    for name, arm_a, arm_b in COMPARISONS:
        wins = losses = ties = 0
        excluded_unverified = excluded_invalid = 0
        for task in common_tasks:
            grade_a = cells[(task, arm_a)]["grade"]
            grade_b = cells[(task, arm_b)]["grade"]
            if grade_a in VERIFIED_GRADES and grade_b in VERIFIED_GRADES:
                if grade_a == "pass" and grade_b == "fail":
                    wins += 1
                elif grade_a == "fail" and grade_b == "pass":
                    losses += 1
                else:
                    ties += 1
            else:
                if grade_a == "invalid" or grade_b == "invalid":
                    excluded_invalid += 1
                if grade_a == "unverified" or grade_b == "unverified":
                    excluded_unverified += 1

        cost_a = sum(
            (
                cells[(task, arm_a)]["parent_usd"] + cells[(task, arm_a)]["child_usd"]
                for task in common_tasks
            ),
            Decimal("0"),
        )
        cost_b = sum(
            (
                cells[(task, arm_b)]["parent_usd"] + cells[(task, arm_b)]["child_usd"]
                for task in common_tasks
            ),
            Decimal("0"),
        )
        if cost_b > 0:
            pct = _round((cost_a - cost_b) / cost_b * 100, 6)
        else:
            pct = None
        bootstrap, interval = _bootstrap_pct(
            [
                float(
                    cells[(task, arm_a)]["parent_usd"]
                    + cells[(task, arm_a)]["child_usd"]
                )
                for task in common_tasks
            ],
            [
                float(
                    cells[(task, arm_b)]["parent_usd"]
                    + cells[(task, arm_b)]["child_usd"]
                )
                for task in common_tasks
            ],
            draws,
            seed,
        )
        # Include malformed outputs and broken jobs as nonpasses in the full-roster sensitivity.
        all_pairs = Counter(
            (
                cells[(task, arm_a)]["grade"] == "pass",
                cells[(task, arm_b)]["grade"] == "pass",
            )
            for task in tasks
        )
        comparisons[name] = {
            "all_task_pass_comparison": dict(
                wins=all_pairs[True, False],
                losses=all_pairs[False, True],
                ties=all_pairs[True, True] + all_pairs[False, False],
            ),
            "a": arm_a,
            "b": arm_b,
            "tasks": len(common_tasks),
            "cost_a_usd": _round(cost_a),
            "cost_b_usd": _round(cost_b),
            "cost_difference_pct": pct,
            "ci95_pct": interval,
            "bootstrap": bootstrap,
            "wins": wins,
            "losses": losses,
            "ties": ties,
            "quality_tasks": wins + losses + ties,
            "quality_excluded_unverified": excluded_unverified,
            "quality_excluded_invalid": excluded_invalid,
        }

    return {
        "tasks": len(tasks),
        "common_metered_tasks": len(common_tasks),
        "excluded": {
            "tasks": len(excluded_tasks),
            "rows": excluded_rows,
            "incomplete_rows": incomplete_rows,
            "missing_by_field": missing_by_field,
        },
        "unverified": {
            "total": unverified_total,
            "by_arm": unverified_by_arm,
            "by_client": unverified_by_client,
            "in_common_subset": unverified_common,
        },
        "by_arm": by_arm,
        "all_outcomes": all_outcomes,
        "by_client_arm": by_client_arm,
        "by_client": by_client,
        "comparisons": comparisons,
    }


def load(path):
    """Read a CSV path with ``csv.DictReader`` and summarize it."""
    with open(path, newline="") as source:
        return summarize(csv.DictReader(source))


if __name__ == "__main__":
    import argparse
    import json

    cli = argparse.ArgumentParser(description="Recompute handoff trial statistics.")
    cli.add_argument("csv")
    print(json.dumps(load(cli.parse_args().csv), indent=2))
