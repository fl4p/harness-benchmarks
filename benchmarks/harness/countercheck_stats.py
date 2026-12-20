#!/usr/bin/env python3
"""Offline paired statistics for the countercheck review benchmark.

The CLI reads exactly one CSV path and writes a JSON report to stdout.  The
CSV must contain the columns ``task``, ``arm``, ``initial``, ``flag``,
``confirmed``, ``direct``, ``final``, ``requests``, ``tools``, ``usd`` and
``unmetered``.  Arms are ``ordinary`` and ``probe``.  Every task has one fixed
patch and must have exactly one row for each arm.

``initial`` and ``final`` are 1 for a full pass.  ``flag`` is 1 when the
reviewer identified a defect, ``confirmed`` is 1 when that check was
independently validated on candidate and reference and was relevant, and
``direct`` is 1 when all prespecified direct symptom targets pass on final.
All five boolean fields are strictly 0 or 1.  Failing patches are those whose
paired ``initial`` is 0; passing patches are those whose paired ``initial`` is
1.  Missing, duplicate, malformed, nonfinite, negative or inconsistent rows
are rejected rather than skipped.

Per arm the report aggregates flags on failing patches, false alarms on
passing patches, confirmed checks on failing and passing patches separately,
improvements and regressions relative to ``initial``, final and direct passes,
spend, cost per final pass over all rows including failures, traffic and
whether unmetered requests make recorded spend a lower bound.  Paired
comparisons report gains and losses plus an exact two-sided paired sign-test
p-value computed with ``math.comb``.  Rates and ratios with empty denominators
are ``None``.  The module uses only the Python standard library and performs
no I/O beyond reading the source CSV and writing JSON to stdout.
"""

import argparse
import csv
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import io
import json
import math
from pathlib import Path
import sys

ARMS = ("ordinary", "probe")
CONTROL = "ordinary"
TREATMENT = "probe"
COLUMNS = (
    "task",
    "arm",
    "initial",
    "flag",
    "confirmed",
    "direct",
    "final",
    "requests",
    "tools",
    "usd",
    "unmetered",
)
BOOL_FIELDS = ("initial", "flag", "confirmed", "direct", "final")
SIGN_TEST_METHOD = "exact two-sided paired sign test"


def _parse_bool01(text, label):
    if not isinstance(text, str) or text not in ("0", "1"):
        raise ValueError(f"{label} must be 0 or 1")
    return int(text)


def _parse_nonneg_int(text, label):
    if (
        not isinstance(text, str)
        or not text
        or not text.isascii()
        or not text.isdigit()
    ):
        raise ValueError(f"{label} must be a nonnegative integer")
    return int(text)


def _parse_usd(text, label):
    if not isinstance(text, str) or not text or text != text.strip() or "_" in text:
        raise ValueError(f"{label} must be a finite nonnegative number")
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label} must be a finite nonnegative number") from exc
    if not number.is_finite() or number < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    try:
        value = float(number)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{label} must be a finite nonnegative number") from exc
    if not math.isfinite(value):
        raise ValueError(f"{label} must be a finite nonnegative number")
    if value == 0:
        value = 0.0
    return value


def _coerce_bool(value, label):
    if type(value) is bool:
        return int(value)
    if type(value) is int and value in (0, 1):
        return value
    raise ValueError(f"{label} must be 0 or 1")


def _coerce_int(value, label):
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def _coerce_usd(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite nonnegative number")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{label} must be a finite nonnegative number") from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    if number == 0:
        number = 0.0
    return number


def _read_text(path):
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: not valid UTF-8: {exc}") from exc


def load(path):
    """Read and validate one countercheck CSV from its source path."""
    text = _read_text(path)
    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValueError("CSV is empty") from exc
        if len(header) != len(set(header)):
            raise ValueError("CSV header contains duplicate columns")
        if set(header) != set(COLUMNS):
            raise ValueError(f"CSV header must contain exactly columns {COLUMNS}")
        positions = {name: header.index(name) for name in COLUMNS}
        rows = []
        for line, values in enumerate(reader, start=2):
            if len(values) != len(COLUMNS):
                raise ValueError(
                    f"line {line}: expected {len(COLUMNS)} fields, found {len(values)}"
                )
            raw = {name: values[positions[name]] for name in COLUMNS}
            task = raw["task"]
            if not task or task != task.strip():
                raise ValueError(f"line {line}: task must be nonempty")
            arm = raw["arm"]
            if arm not in ARMS:
                raise ValueError(f"line {line}: arm must be one of {ARMS}")
            item = {"task": task, "arm": arm}
            for field in BOOL_FIELDS:
                item[field] = _parse_bool01(raw[field], f"line {line}: {field}")
            item["requests"] = _parse_nonneg_int(
                raw["requests"], f"line {line}: requests"
            )
            item["tools"] = _parse_nonneg_int(raw["tools"], f"line {line}: tools")
            item["usd"] = _parse_usd(raw["usd"], f"line {line}: usd")
            item["unmetered"] = _parse_nonneg_int(
                raw["unmetered"], f"line {line}: unmetered"
            )
            rows.append(item)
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
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{index}] must be a dict")
        missing = [column for column in COLUMNS if column not in row]
        if missing:
            raise ValueError(f"rows[{index}] missing keys: {missing}")
        task = row["task"]
        if not isinstance(task, str) or not task.strip():
            raise ValueError(f"rows[{index}][task] must be a nonempty string")
        if task != task.strip():
            raise ValueError(
                f"rows[{index}][task] must not have surrounding whitespace"
            )
        arm = row["arm"]
        if not isinstance(arm, str) or arm not in ARMS:
            raise ValueError(f"rows[{index}][arm] must be one of {ARMS}, got {arm!r}")
        key = (task, arm)
        if key in cells:
            raise ValueError(f"duplicate row: task={task!r}, arm={arm!r}")
        item = {"task": task, "arm": arm}
        for field in BOOL_FIELDS:
            item[field] = _coerce_bool(row[field], f"rows[{index}][{field}]")
        item["requests"] = _coerce_int(row["requests"], f"rows[{index}][requests]")
        item["tools"] = _coerce_int(row["tools"], f"rows[{index}][tools]")
        item["usd"] = _coerce_usd(row["usd"], f"rows[{index}][usd]")
        item["unmetered"] = _coerce_int(row["unmetered"], f"rows[{index}][unmetered]")
        if item["unmetered"] > item["requests"]:
            unmetered_count = item["unmetered"]
            request_count = item["requests"]
            raise ValueError(
                f"impossible counts: task={task!r}, arm={arm!r}: "
                f"unmetered={unmetered_count} exceeds "
                f"requests={request_count}"
            )
        if item["final"] and not item["direct"]:
            raise ValueError("Full pass requires direct pass")
        if item["confirmed"] and not item["flag"]:
            raise ValueError(
                f"impossible counts: task={task!r}, arm={arm!r}: "
                "confirmed check requires flag"
            )
        cells[key] = item

    tasks = sorted({task for task, _ in cells})
    if not tasks:
        raise ValueError("no tasks found")
    for task in tasks:
        for arm in ARMS:
            if (task, arm) not in cells:
                raise ValueError(f"incomplete pair: missing task={task!r}, arm={arm!r}")
        ordinary_initial = cells[(task, CONTROL)]["initial"]
        probe_initial = cells[(task, TREATMENT)]["initial"]
        if ordinary_initial != probe_initial:
            raise ValueError(
                f"inconsistent initials: task={task!r}: "
                f"ordinary={ordinary_initial} probe={probe_initial}"
            )
    return tasks, cells


def sign_test_p(gains, losses):
    """Exact two-sided paired sign-test p-value from discordant gains/losses."""
    if type(gains) is not int or type(losses) is not int:
        raise ValueError("gains and losses must be integers")
    if gains < 0 or losses < 0:
        raise ValueError("gains and losses must be nonnegative")
    discordant = gains + losses
    if discordant == 0:
        return 1.0
    tail = sum(math.comb(discordant, k) for k in range(min(gains, losses) + 1))
    numerator = min(2 * tail, 1 << discordant)
    return float(Fraction(numerator, 1 << discordant))


def _finite_total(values, label):
    try:
        total = math.fsum(values)
    except OverflowError as exc:
        raise ValueError(f"{label} total is not finite") from exc
    if not math.isfinite(total):
        raise ValueError(f"{label} total is not finite")
    return total


def _ratio(numerator, denominator, label):
    if denominator == 0:
        return None
    try:
        value = numerator / denominator
    except OverflowError as exc:
        raise ValueError(f"{label} is not finite") from exc
    if not math.isfinite(value):
        raise ValueError(f"{label} is not finite")
    return value


def _arm_counts(pairs, arm):
    side = 0 if arm == CONTROL else 1
    rows = [pair[side] for pair in pairs]
    total_tasks = len(rows)
    failing = sum(1 for row in rows if row["initial"] == 0)
    passing = total_tasks - failing
    flags_failing = sum(1 for row in rows if row["initial"] == 0 and row["flag"])
    false_alarms = sum(1 for row in rows if row["initial"] == 1 and row["flag"])
    confirmed_failing = sum(
        1 for row in rows if row["initial"] == 0 and row["confirmed"]
    )
    confirmed_passing = sum(
        1 for row in rows if row["initial"] == 1 and row["confirmed"]
    )
    improvements = sum(1 for row in rows if row["initial"] == 0 and row["final"] == 1)
    regressions = sum(1 for row in rows if row["initial"] == 1 and row["final"] == 0)
    final_pass = sum(row["final"] for row in rows)
    direct_pass = sum(row["direct"] for row in rows)
    spend = _finite_total((row["usd"] for row in rows), f"{arm} usd")
    requests = sum(row["requests"] for row in rows)
    tools = sum(row["tools"] for row in rows)
    unmetered = sum(row["unmetered"] for row in rows)
    cost_per_final_pass = _ratio(spend, final_pass, f"{arm} cost per final pass")
    lower_bound = unmetered > 0
    reason = (
        "Unmetered requests: recorded spend and cost per final pass are lower bounds."
        if lower_bound
        else None
    )
    return {
        "tasks": total_tasks,
        "failing_patches": failing,
        "passing_patches": passing,
        "flags_on_failing_patches": flags_failing,
        "flag_rate_on_failing_patches": _ratio(
            flags_failing, failing, f"{arm} flag rate on failing patches"
        ),
        "false_alarms_on_passing_patches": false_alarms,
        "false_alarm_rate_on_passing_patches": _ratio(
            false_alarms, passing, f"{arm} false alarm rate on passing patches"
        ),
        "confirmed_on_failing_patches": confirmed_failing,
        "confirmed_rate_on_failing_patches": _ratio(
            confirmed_failing, failing, f"{arm} confirmed rate on failing patches"
        ),
        "confirmed_on_passing_patches": confirmed_passing,
        "confirmed_rate_on_passing_patches": _ratio(
            confirmed_passing, passing, f"{arm} confirmed rate on passing patches"
        ),
        "improvements": improvements,
        "regressions": regressions,
        "final_pass": final_pass,
        "final_pass_rate": _ratio(final_pass, total_tasks, f"{arm} final pass rate"),
        "direct_pass": direct_pass,
        "direct_pass_rate": _ratio(direct_pass, total_tasks, f"{arm} direct pass rate"),
        "spend_usd": spend,
        "cost_per_final_pass_usd": cost_per_final_pass,
        "cost_per_final_pass_includes_failures": True,
        "traffic": {
            "requests": requests,
            "tools": tools,
            "unmetered": unmetered,
            "requests_per_final_pass": _ratio(
                requests, final_pass, f"{arm} requests per final pass"
            ),
            "tools_per_final_pass": _ratio(
                tools, final_pass, f"{arm} tools per final pass"
            ),
        },
        "lower_bound": lower_bound,
        "spend_lower_bound": lower_bound,
        "cost_per_final_pass_lower_bound": lower_bound,
        "lower_bound_reason": reason,
    }


def _comparison(pairs, eligible, field, higher_is_better=True):
    gains = losses = ties = eligible_count = 0
    for ordinary, probe in pairs:
        if not eligible(ordinary):
            continue
        eligible_count += 1
        baseline = ordinary[field]
        treatment = probe[field]
        if baseline == treatment:
            ties += 1
        elif (treatment > baseline) == higher_is_better:
            gains += 1
        else:
            losses += 1
    return {
        "field": field,
        "direction": "higher_is_better" if higher_is_better else "lower_is_better",
        "eligible": eligible_count,
        "gains": gains,
        "losses": losses,
        "ties": ties,
        "discordant": gains + losses,
        "p_value": sign_test_p(gains, losses),
        "method": SIGN_TEST_METHOD,
    }


def summarize(rows):
    """Return the paired statistical JSON report for validated rows."""
    tasks, cells = _prepare(rows)
    pairs = [(cells[(task, CONTROL)], cells[(task, TREATMENT)]) for task in tasks]
    counts = {arm: _arm_counts(pairs, arm) for arm in ARMS}
    comparisons = {
        "flag_on_failures": _comparison(
            pairs, lambda item: item["initial"] == 0, "flag"
        ),
        "flag_on_passes": _comparison(
            pairs,
            lambda item: item["initial"] == 1,
            "flag",
            higher_is_better=False,
        ),
        "confirmed_on_failures": _comparison(
            pairs, lambda item: item["initial"] == 0, "confirmed"
        ),
        "final": _comparison(pairs, lambda item: True, "final"),
        "direct": _comparison(pairs, lambda item: True, "direct"),
    }
    unmetered = {arm: counts[arm]["traffic"]["unmetered"] for arm in ARMS}
    lower_bound_arms = [arm for arm in ARMS if unmetered[arm] > 0]
    lower_bound = bool(lower_bound_arms)
    reason = (
        "Unmetered requests: recorded spend and cost per final pass are lower bounds."
        if lower_bound
        else None
    )
    return {
        "tasks": len(tasks),
        "rows": 2 * len(tasks),
        "arms": list(ARMS),
        "control": CONTROL,
        "treatment": TREATMENT,
        "counts": counts,
        "comparisons": comparisons,
        "lower_bounds": {
            "any": lower_bound,
            "arms": lower_bound_arms,
            "unmetered_requests": unmetered,
            "spend": lower_bound,
            "cost_per_final_pass": lower_bound,
            "reason": reason,
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="countercheck CSV path")
    args = parser.parse_args(argv)
    try:
        result = summarize(load(args.csv))
    except (
        OSError,
        UnicodeError,
        csv.Error,
        TypeError,
        ValueError,
        OverflowError,
    ) as exc:
        print(f"countercheck_stats: {exc}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, indent=2, allow_nan=False, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
