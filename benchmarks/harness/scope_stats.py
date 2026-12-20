#!/usr/bin/env python3
"""Offline paired statistics for the ``both`` versus ``scope`` experiment.

The CLI reads one positional CSV with the required columns ``task``, ``rep``,
``arm``, ``passed``, ``requests``, ``tools``, ``observed_usd`` and ``metered``.
Extra columns are ignored.  Arm ``both`` is the control and arm ``scope`` is
the treatment.  Every issue must have the same nonempty set of rounds and both
arms for every round; missing, duplicate, malformed or unbalanced rows are
rejected rather than skipped.

The report contains per-arm counts, the pass-rate change in percentage points
and relative request change with 95% percentile intervals from a paired
bootstrap that resamples whole issues (10,000 draws, seed 20261220), the exact
two-sided issue-level sign-flip p-value from ``neighbor_effects.sign_flip_p``,
issue gains/losses, and observed spend per pass over all attempts including
failures.  Whenever ``metered`` is less than ``requests`` the recorded spend
is explicitly flagged as a lower bound.  The module uses only the Python
standard library and performs no I/O beyond reading the input CSV and writing
JSON to stdout.
"""

import argparse
from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation
import io
import json
import math
from pathlib import Path
import random
import sys

from neighbor_effects import sign_flip_p

ARMS = ("both", "scope")
CONTROL = "both"
TREATMENT = "scope"
COLUMNS = (
    "task",
    "rep",
    "arm",
    "passed",
    "requests",
    "tools",
    "observed_usd",
    "metered",
)
DRAWS = 10000
SEED = 20261220
CI_LEVEL = 0.95
COMPARISON = "scope_vs_both"


def _parse_passed(raw, label):
    if isinstance(raw, str):
        text = raw.strip()
        if text in ("0", "1"):
            return int(text)
    elif type(raw) is bool:
        return int(raw)
    elif type(raw) is int and raw in (0, 1):
        return raw
    raise ValueError(f"{label} must be 0 or 1")


def _parse_rep(raw, label):
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"{label} must be a nonempty round identifier")
    if isinstance(raw, int):
        if raw <= 0:
            raise ValueError(f"{label} must be a nonempty round identifier")
        return str(raw)
    if not isinstance(raw, str):
        raise ValueError(f"{label} must be a nonempty round identifier")
    text = raw.strip()
    if not text or text != raw:
        raise ValueError(f"{label} must be a nonempty round identifier")
    try:
        numeric = Decimal(text)
    except (InvalidOperation, ValueError):
        # Non-numeric identifiers such as ``round-a`` are valid round labels.
        if "_" in text:
            raise ValueError(f"{label} must be a nonempty round identifier")
        return text
    if (
        not numeric.is_finite()
        or numeric <= 0
        or numeric != numeric.to_integral_value()
    ):
        raise ValueError(f"{label} must be a positive integer or label")
    return str(int(numeric))


def _parse_int(raw, label):
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"{label} must be a nonnegative integer")
    if isinstance(raw, int):
        number = raw
    elif isinstance(raw, float):
        try:
            finite = math.isfinite(raw)
        except OverflowError:
            finite = False
        if not finite or not raw.is_integer():
            raise ValueError(f"{label} must be a nonnegative integer")
        number = int(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        if not text or "_" in text:
            raise ValueError(f"{label} must be a nonnegative integer")
        try:
            value = Decimal(text)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"{label} must be a nonnegative integer") from exc
        if not value.is_finite() or value != value.to_integral_value():
            raise ValueError(f"{label} must be a nonnegative integer")
        number = int(value)
    else:
        raise ValueError(f"{label} must be a nonnegative integer")
    if number < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return number


def _parse_usd(raw, label):
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"{label} must be a finite nonnegative number")
    if isinstance(raw, str):
        text = raw.strip()
        if not text or "_" in text:
            raise ValueError(f"{label} must be a finite nonnegative number")
        try:
            value = Decimal(text)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"{label} must be a finite nonnegative number") from exc
        if not value.is_finite() or value < 0:
            raise ValueError(f"{label} must be a finite nonnegative number")
        try:
            number = float(value)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"{label} must be a finite nonnegative number") from exc
    elif isinstance(raw, (int, float)):
        try:
            number = float(raw)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"{label} must be a finite nonnegative number") from exc
    else:
        raise ValueError(f"{label} must be a finite nonnegative number")
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    return number


def _coerce_rows(rows):
    if not isinstance(rows, list):
        raise TypeError("rows must be a list of dict records")
    if not rows:
        raise ValueError("CSV contains no rows")
    prepared = []
    seen = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{index}] must be a dict")
        missing = [column for column in COLUMNS if column not in row]
        if missing:
            raise ValueError(f"rows[{index}] missing required columns: {missing}")
        task = row["task"]
        if not isinstance(task, str) or not task.strip():
            raise ValueError(f"rows[{index}][task] must be a nonempty string")
        if task != task.strip():
            raise ValueError(
                f"rows[{index}][task] must not have surrounding whitespace"
            )
        rep = _parse_rep(row["rep"], f"rows[{index}][rep]")
        arm = row["arm"]
        if not isinstance(arm, str) or arm not in ARMS:
            raise ValueError(f"rows[{index}][arm] must be one of {ARMS}, got {arm!r}")
        key = (task, rep, arm)
        if key in seen:
            raise ValueError(
                f"duplicate trial: task={task!r}, rep={rep!r}, arm={arm!r}"
            )
        seen.add(key)
        passed = _parse_passed(row["passed"], f"rows[{index}][passed]")
        requests = _parse_int(row["requests"], f"rows[{index}][requests]")
        tools = _parse_int(row["tools"], f"rows[{index}][tools]")
        observed_usd = _parse_usd(row["observed_usd"], f"rows[{index}][observed_usd]")
        metered = _parse_int(row["metered"], f"rows[{index}][metered]")
        if metered > requests:
            raise ValueError(
                f"bad meter: task={task!r}, rep={rep!r}, arm={arm!r}: "
                f"metered={metered} exceeds requests={requests}"
            )
        prepared.append(
            {
                "task": task,
                "rep": rep,
                "arm": arm,
                "passed": passed,
                "requests": requests,
                "tools": tools,
                "observed_usd": observed_usd,
                "metered": metered,
            }
        )
    prepared.sort(key=lambda row: (row["task"], row["rep"], row["arm"]))
    return prepared


def _prepare_design(prepared):
    by_task = defaultdict(lambda: {arm: [] for arm in ARMS})
    all_reps = set()
    for row in prepared:
        by_task[row["task"]][row["arm"]].append(row)
        all_reps.add(row["rep"])
    tasks = sorted(by_task)
    reps = sorted(all_reps)
    if not tasks or not reps:
        raise ValueError("incomplete paired design: no tasks or rounds")
    for task in tasks:
        for arm in ARMS:
            part = by_task[task][arm]
            found = {row["rep"] for row in part}
            missing = [rep for rep in reps if rep not in found]
            if missing:
                raise ValueError(
                    f"incomplete paired design: task={task!r}, "
                    f"arm={arm!r}, missing reps={missing}"
                )
            part.sort(key=lambda row: row["rep"])
    return tasks, reps, by_task


def _read_text(path):
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: not valid UTF-8: {exc}") from exc


def load(path):
    """Read, validate and normalize a CSV path."""
    text = _read_text(path)
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("CSV header contains duplicate columns")
        missing = [column for column in COLUMNS if column not in reader.fieldnames]
        if missing:
            raise ValueError(f"CSV missing required columns: {missing}")
        raw_rows = []
        for line, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"line {line}: row has extra fields")
            raw_rows.append(row)
    except csv.Error as exc:
        raise ValueError(f"malformed CSV: {exc}") from exc
    prepared = _coerce_rows(raw_rows)
    _prepare_design(prepared)
    return prepared


def _finite_total(values, label):
    try:
        total = math.fsum(values)
    except OverflowError as exc:
        raise ValueError(f"{label} total is not finite") from exc
    if not math.isfinite(total):
        raise ValueError(f"{label} total is not finite")
    return total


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
    alpha = (1.0 - CI_LEVEL) / 2.0
    return [_quantile(ordered, alpha), _quantile(ordered, 1.0 - alpha)]


def _pct_change(left, right):
    if right == 0:
        return None
    try:
        value = 100.0 * (left / right - 1.0)
    except (OverflowError, ZeroDivisionError):
        return None
    if not math.isfinite(value):
        return None
    return value


def _arm_counts(arm_rows, tasks, reps):
    n = len(arm_rows)
    passes = sum(row["passed"] for row in arm_rows)
    requests = sum(row["requests"] for row in arm_rows)
    tools = sum(row["tools"] for row in arm_rows)
    metered = sum(row["metered"] for row in arm_rows)
    unmetered = requests - metered
    usd = _finite_total((row["observed_usd"] for row in arm_rows), "observed_usd")
    if passes:
        try:
            usd_per_pass = usd / passes
        except OverflowError:
            usd_per_pass = None
        if usd_per_pass is not None and not math.isfinite(usd_per_pass):
            usd_per_pass = None
        reason = None if usd_per_pass is not None else "nonfinite_per_pass"
    else:
        usd_per_pass = None
        reason = "no_passes"
    lower_bound = unmetered > 0
    return {
        "tasks": len(tasks),
        "rounds": len(reps),
        "trials": n,
        "passes": passes,
        "failures": n - passes,
        "pass_rate": passes / n,
        "pass_rate_pct": 100.0 * passes / n,
        "requests": requests,
        "tools": tools,
        "metered_requests": metered,
        "unmetered_requests": unmetered,
        "observed_usd": usd,
        "observed_usd_per_pass": usd_per_pass,
        "observed_usd_per_pass_reason": reason,
        "observed_usd_per_pass_includes_failures": True,
        "observed_usd_lower_bound": lower_bound,
        "observed_usd_per_pass_lower_bound": lower_bound,
    }


def summarize(rows, draws=DRAWS, seed=SEED):
    """Return the paired statistical JSON report for validated rows."""
    if type(draws) is not int or draws < 1:
        raise ValueError("draws must be a positive integer")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")

    prepared = _coerce_rows(rows)
    tasks, reps, by_task = _prepare_design(prepared)
    n_tasks = len(tasks)

    counts = {
        arm: _arm_counts([row for row in prepared if row["arm"] == arm], tasks, reps)
        for arm in ARMS
    }

    clusters = []
    differences = []
    gains = losses = ties = 0
    for task in tasks:
        both_rows = by_task[task][CONTROL]
        scope_rows = by_task[task][TREATMENT]
        both_passes = sum(row["passed"] for row in both_rows)
        scope_passes = sum(row["passed"] for row in scope_rows)
        both_requests = sum(row["requests"] for row in both_rows)
        scope_requests = sum(row["requests"] for row in scope_rows)
        clusters.append(
            (
                both_passes,
                scope_passes,
                both_requests,
                scope_requests,
                len(both_rows),
                len(scope_rows),
            )
        )
        difference = scope_passes - both_passes
        differences.append(difference)
        if difference > 0:
            gains += 1
        elif difference < 0:
            losses += 1
        else:
            ties += 1

    def totals(indices):
        both_passes = scope_passes = 0
        both_requests = scope_requests = 0
        both_n = scope_n = 0
        for index in indices:
            bp, sp, br, sr, bn, sn = clusters[index]
            both_passes += bp
            scope_passes += sp
            both_requests += br
            scope_requests += sr
            both_n += bn
            scope_n += sn
        return (
            both_passes,
            scope_passes,
            both_requests,
            scope_requests,
            both_n,
            scope_n,
        )

    def pass_rate_change_pp(value):
        bp, sp, _, _, bn, sn = value
        if not bn or not sn:
            return None
        return 100.0 * (sp / sn - bp / bn)

    def request_change(value):
        _, _, br, sr, _, _ = value
        return _pct_change(sr, br)

    point = totals(range(n_tasks))
    point_pp = pass_rate_change_pp(point)
    point_request = request_change(point)

    rng = random.Random(seed)
    pass_draws = []
    request_draws = []
    undefined_pass_draws = 0
    undefined_request_draws = 0
    for _ in range(draws):
        sample = rng.choices(range(n_tasks), k=n_tasks)
        draw = totals(sample)
        pp = pass_rate_change_pp(draw)
        if pp is None:
            undefined_pass_draws += 1
        else:
            pass_draws.append(pp)
        req = request_change(draw)
        if req is None:
            undefined_request_draws += 1
        else:
            request_draws.append(req)

    p_sign_flip = sign_flip_p(differences)
    unmetered = {arm: counts[arm]["unmetered_requests"] for arm in ARMS}
    lower_bound_arms = [arm for arm in ARMS if unmetered[arm] > 0]
    lower_bound = bool(lower_bound_arms)
    lower_bound_reason = (
        "Unmetered requests: recorded spend and spend per pass are lower bounds."
        if lower_bound
        else None
    )

    return {
        "seed": seed,
        "draws": draws,
        "ci_level": CI_LEVEL,
        "tasks": n_tasks,
        "issues": n_tasks,
        "reps": reps,
        "rounds": len(reps),
        "trials": len(prepared),
        "arms": list(ARMS),
        "control": CONTROL,
        "treatment": TREATMENT,
        "counts": counts,
        "comparison": {
            "name": COMPARISON,
            "control": CONTROL,
            "treatment": TREATMENT,
            "issues": n_tasks,
            "pass_rate_change_pp": point_pp,
            "pass_rate_change_pp_ci95": _ci95(pass_draws),
            "pass_rate_bootstrap_undefined_draws": undefined_pass_draws,
            "relative_request_change_pct": point_request,
            "relative_request_change_pct_ci95": _ci95(request_draws),
            "relative_request_bootstrap_undefined_draws": undefined_request_draws,
            "gains": gains,
            "losses": losses,
            "ties": ties,
            "sum_pass_difference": sum(differences),
            "p_sign_flip": p_sign_flip,
            "sign_flip_method": "exact two-sided issue-level sign-flip via integer DP",
        },
        "observed_spend_per_pass": {
            "includes_failures": True,
            "both": counts[CONTROL]["observed_usd_per_pass"],
            "scope": counts[TREATMENT]["observed_usd_per_pass"],
            "lower_bound": lower_bound,
            "both_lower_bound": unmetered[CONTROL] > 0,
            "scope_lower_bound": unmetered[TREATMENT] > 0,
            "reason": lower_bound_reason,
        },
        "lower_bounds": {
            "any": lower_bound,
            "arms": lower_bound_arms,
            "unmetered_requests": unmetered,
            "observed_usd": lower_bound,
            "observed_spend_per_pass": lower_bound,
            "reason": lower_bound_reason,
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="paired trial CSV path")
    parser.add_argument("--draws", type=int, default=DRAWS)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    try:
        result = summarize(load(args.csv), draws=args.draws, seed=args.seed)
    except (
        OSError,
        UnicodeError,
        csv.Error,
        TypeError,
        ValueError,
        OverflowError,
    ) as exc:
        print(f"scope_stats: {exc}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, indent=2, allow_nan=False, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
