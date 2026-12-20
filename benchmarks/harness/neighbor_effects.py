#!/usr/bin/env python3
"""Offline paired analysis of ``both`` (control) versus ``neighbor`` trials.

Reads one or more trial CSVs in the ``rules-factor.csv`` schema and a roster
CSV listing the verified tasks, then writes one JSON report to stdout.  It
never runs experiments, calls services or writes files.

The primary endpoint is the paired whole-issue bootstrap (10,000 draws, via
``field_effects.summarize``) pass-rate difference in percentage points.
Secondary endpoints are model spend per pass, worker time per pass, requests
and tool counts.  A two-sided exact issue-level sign-flip p-value for the
paired pass-count difference is computed by integer dynamic programming, which
is polynomial for the bounded three-round differences.  The report also
contains paired win/loss/tie counts and a repository breakdown using the task
prefix before ``__``.
"""

import argparse
from collections import defaultdict
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys

import field_effects

ARMS = ("both", "neighbor")
CONTROL = "both"
TREATMENT = "neighbor"
ROUNDS = ("1", "2", "3")
DRAWS = 10000
SEED = field_effects.SEED
CONTRAST = "neighbor_vs_both"
COMPARISONS = ((CONTRAST, TREATMENT, CONTROL, "primary"),)
REQUIRED_COLUMNS = tuple(field_effects.REQUIRED_COLUMNS) + ("metered",)
ROSTER_COLUMNS = ("instance_id", "verified")
PRIMARY_METRIC = "pass_rate"
SECONDARY_METRICS = (
    ("model_spend_per_pass", "observed_usd_per_pass"),
    ("requests", "requests"),
    ("worker_time_per_pass", "worker_s_per_pass"),
    ("tool_counts", "tools"),
)


def _number(raw, label, *, integer=False):
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"{label} must be a finite nonnegative number")
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            raise ValueError(f"{label} must be a finite nonnegative number")
        try:
            number = float(text)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"{label} must be a finite nonnegative number") from exc
    elif isinstance(raw, (int, float)):
        try:
            number = float(raw)
        except (OverflowError, TypeError) as exc:
            raise ValueError(f"{label} must be a finite nonnegative number") from exc
    else:
        raise ValueError(f"{label} must be a finite nonnegative number")
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    if integer:
        if not number.is_integer():
            raise ValueError(f"{label} must be a nonnegative integer")
        return int(number)
    return number


def _passed(raw, label):
    if isinstance(raw, str):
        text = raw.strip()
        if text in ("0", "1"):
            return int(text)
    elif type(raw) is bool:
        return int(raw)
    elif type(raw) is int and raw in (0, 1):
        return raw
    raise ValueError(f"{label} must be 0 or 1")


def _rep(raw, label):
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"{label} must be a round in {ROUNDS}")
    if isinstance(raw, str):
        text = raw.strip()
        if text in ROUNDS:
            return text
    elif isinstance(raw, int) and raw in (1, 2, 3):
        return str(raw)
    raise ValueError(f"{label} must be a round in {ROUNDS}")


def _read_text(path):
    data = Path(path).read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: not valid UTF-8: {exc}") from exc
    return data, text


def load_roster(path):
    """Return the sorted verified task ids from a roster CSV."""
    data, text = _read_text(path)
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None:
        raise ValueError(f"{path}: roster CSV has no header")
    missing = [name for name in ROSTER_COLUMNS if name not in reader.fieldnames]
    if missing:
        raise ValueError(f"{path}: roster missing required columns: {missing}")
    expected = set()
    seen_ids = set()
    for index, row in enumerate(reader, 2):
        task = (row.get("instance_id") or "").strip()
        verified = (row.get("verified") or "").strip()
        if verified not in ("True", "False"):
            raise ValueError(
                f"{path}:{index}: verified must be True or False, got {verified!r}"
            )
        if task:
            if task in seen_ids:
                raise ValueError(f"{path}:{index}: duplicate instance_id {task!r}")
            seen_ids.add(task)
        if verified == "True":
            if not task:
                raise ValueError(f"{path}:{index}: verified task has empty instance_id")
            expected.add(task)
    if not expected:
        raise ValueError(f"{path}: roster has no verified=True tasks")
    provenance = {
        "path": str(path),
        "sha256": hashlib.sha256(data).hexdigest(),
        "verified_tasks": len(expected),
    }
    return sorted(expected), provenance


def load_trial_csv(path):
    """Read one trial CSV, returning raw rows and provenance."""
    data, text = _read_text(path)
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None:
        raise ValueError(f"{path}: trial CSV has no header")
    missing = [name for name in REQUIRED_COLUMNS if name not in reader.fieldnames]
    if missing:
        raise ValueError(f"{path}: trial CSV missing required columns: {missing}")
    rows = list(reader)
    if not rows:
        raise ValueError(f"{path}: trial CSV contains no rows")
    provenance = {
        "path": str(path),
        "sha256": hashlib.sha256(data).hexdigest(),
        "rows": len(rows),
    }
    return rows, provenance


def validate_rows(raw_rows, expected_tasks):
    """Validate trial rows against the roster and return normalized rows."""
    if not isinstance(raw_rows, list) or not raw_rows:
        raise ValueError("trial data contains no rows")
    expected = set(expected_tasks)
    if not expected:
        raise ValueError("roster has no expected tasks")

    prepared = []
    seen = set()
    for index, row in enumerate(raw_rows):
        if not isinstance(row, dict):
            raise TypeError(f"rows[{index}] must be a dict")
        missing = [column for column in REQUIRED_COLUMNS if column not in row]
        if missing:
            raise ValueError(f"rows[{index}] missing columns: {missing}")

        task = row["task"]
        if not isinstance(task, str) or not task.strip():
            raise ValueError(f"rows[{index}][task] must be a nonempty string")
        if task != task.strip():
            raise ValueError(f"rows[{index}][task] has surrounding whitespace")
        rep = _rep(row["rep"], f"rows[{index}][rep]")
        arm = row["arm"]
        if arm not in ARMS:
            raise ValueError(f"rows[{index}][arm] must be one of {ARMS}, got {arm!r}")
        status = row.get("status")
        if status not in ("completed", "timeout"):
            raise ValueError(
                f"incomplete trial: task={task!r}, rep={rep!r}, arm={arm!r}, "
                f"status={status!r}"
            )
        key = (task, rep, arm)
        if key in seen:
            raise ValueError(
                f"duplicate trial: task={task!r}, rep={rep!r}, arm={arm!r}"
            )
        seen.add(key)

        passed = _passed(row["passed"], f"rows[{index}][passed]")
        requests = _number(row["requests"], f"rows[{index}][requests]", integer=True)
        if requests <= 0:
            raise ValueError(
                f"bad meter for task={task!r}, rep={rep!r}, arm={arm!r}: "
                "requests must be positive"
            )
        metered = _number(row["metered"], f"rows[{index}][metered]", integer=True)
        if metered > requests or (metered != requests and status != "timeout"):
            raise ValueError(
                f"bad meter for task={task!r}, rep={rep!r}, arm={arm!r}: "
                f"metered={metered} != requests={requests}"
            )
        if status == "timeout" and passed:
            raise ValueError("A timeout cannot pass")
        tools = _number(row["tools"], f"rows[{index}][tools]", integer=True)
        worker_s = _number(row["worker_s"], f"rows[{index}][worker_s]")
        observed_usd = _number(row["observed_usd"], f"rows[{index}][observed_usd]")

        prepared.append(
            {
                "rep": rep,
                "task": task,
                "arm": arm,
                "passed": passed,
                "requests": requests,
                "tools": tools,
                "observed_usd": observed_usd,
                "worker_s": worker_s,
                "metered": metered,
                "status": status,
                "timeout": status == "timeout",
            }
        )

    tasks = {row["task"] for row in prepared}
    missing_tasks = sorted(expected - tasks)
    extra_tasks = sorted(tasks - expected)
    if missing_tasks:
        raise ValueError(f"roster discrepancy: missing trial tasks: {missing_tasks}")
    if extra_tasks:
        raise ValueError(f"roster discrepancy: unexpected trial tasks: {extra_tasks}")

    keyed = {(row["task"], row["rep"], row["arm"]) for row in prepared}
    wanted = {
        (task, rep, arm) for task in sorted(expected) for rep in ROUNDS for arm in ARMS
    }
    if keyed != wanted:
        missing = sorted(wanted - keyed)
        raise ValueError(f"incomplete trial design: missing {missing}")
    if len(prepared) != len(wanted):
        raise ValueError(
            f"incomplete trial design: expected {len(wanted)} rows, "
            f"found {len(prepared)}"
        )

    prepared.sort(key=lambda row: (row["task"], row["rep"], row["arm"]))
    return prepared


def sign_flip_p(differences):
    """Exact two-sided sign-flip p using integer dynamic programming.

    ``differences`` are paired integer issue-level differences.  The DP state
    is the signed sum of flipped differences; for three-round pass-count
    differences the state count grows linearly with the number of issues.
    """
    values = []
    for value in differences:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("sign-flip differences must be integers")
        if value:
            values.append(value)
    if not values:
        return 1.0
    counts = {0: 1}
    for value in values:
        nxt = defaultdict(int)
        for total, count in counts.items():
            nxt[total + value] += count
            nxt[total - value] += count
        counts = nxt
    observed = abs(sum(values))
    tail = sum(count for total, count in counts.items() if abs(total) >= observed)
    return tail / (2 ** len(values))


def _paired_pass_counts(rows):
    passes = defaultdict(lambda: {CONTROL: 0, TREATMENT: 0})
    for row in rows:
        passes[row["task"]][row["arm"]] += row["passed"]
    differences = [
        passes[task][TREATMENT] - passes[task][CONTROL] for task in sorted(passes)
    ]
    wins = sum(diff > 0 for diff in differences)
    losses = sum(diff < 0 for diff in differences)
    ties = sum(diff == 0 for diff in differences)
    return {
        "tasks": len(differences),
        "neighbor_wins": wins,
        "both_wins": losses,
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "sum_difference": sum(differences),
        "p_sign_flip": sign_flip_p(differences),
        "method": "exact two-sided issue-level sign-flip via integer DP",
    }


def _repo_of(task):
    repo = task.split("__", 1)[0]
    if not repo:
        raise ValueError(f"task {task!r} has an empty repository prefix")
    return repo


def accounting(rows):
    return {
        arm: {
            "timeouts": sum(r["timeout"] for r in rows if r["arm"] == arm),
            "unmetered": sum(
                r["requests"] - r["metered"] for r in rows if r["arm"] == arm
            ),
        }
        for arm in ARMS
    }


def _repo_breakdown(rows):
    by_repo = defaultdict(list)
    for row in rows:
        by_repo[_repo_of(row["task"])].append(row)
    result = {}
    for repo in sorted(by_repo):
        subset = by_repo[repo]
        point = field_effects.summarize(
            subset,
            draws=1,
            seed=SEED,
            arms=ARMS,
            comparisons_spec=COMPARISONS,
        )
        comparison = point["comparisons"][CONTRAST]
        result[repo] = {
            "tasks": len({row["task"] for row in subset}),
            "trials": len(subset),
            "raw_totals": point["raw_totals"],
            "accounting": accounting(subset),
            "pass_rate_difference_pp": comparison[PRIMARY_METRIC]["difference_pp"],
            "observed_usd_per_pass_pct_change": comparison["observed_usd_per_pass"][
                "pct_change"
            ],
            "worker_s_per_pass_pct_change": comparison["worker_s_per_pass"][
                "pct_change"
            ],
            "requests_pct_change": comparison["requests"]["pct_change"],
            "tools_pct_change": comparison["tools"]["pct_change"],
            "paired_pass_counts": _paired_pass_counts(subset),
        }
    return result


def summarize(raw_rows, expected_tasks, draws=DRAWS, seed=SEED):
    """Analyze validated trial rows against expected verified tasks."""
    if isinstance(draws, bool) or not isinstance(draws, int) or draws < 1:
        raise ValueError("draws must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    rows = validate_rows(raw_rows, expected_tasks)
    full = field_effects.summarize(
        rows,
        draws=draws,
        seed=seed,
        arms=ARMS,
        comparisons_spec=COMPARISONS,
    )
    comparison = full["comparisons"][CONTRAST]
    paired = _paired_pass_counts(rows)
    primary = comparison[PRIMARY_METRIC]
    result = {
        "design": {
            "arms": list(ARMS),
            "control": CONTROL,
            "treatment": TREATMENT,
            "rounds": [int(rep) for rep in ROUNDS],
            "tasks": len(expected_tasks),
            "trials": len(rows),
            "draws": draws,
            "seed": seed,
            "repositories": sorted({_repo_of(row["task"]) for row in rows}),
        },
        "primary": {
            "contrast": CONTRAST,
            "metric": "pass_rate",
            "unit": "percentage_points",
            "difference_pp": primary["difference_pp"],
            "ci95": primary["difference_pp_ci95"],
            "bootstrap_undefined_draws": primary["bootstrap_undefined_draws"],
            "p_sign_flip": paired["p_sign_flip"],
        },
        "secondary": {
            name: {
                "metric": metric,
                "pct_change": comparison[metric]["pct_change"],
                "ci95": comparison[metric]["pct_change_ci95"],
                "bootstrap_undefined_draws": comparison[metric][
                    "bootstrap_undefined_draws"
                ],
            }
            for name, metric in SECONDARY_METRICS
        },
        "paired_pass_counts": paired,
        "repositories": _repo_breakdown(rows),
        "raw_totals": full["raw_totals"],
        "accounting": accounting(rows),
        "comparisons": full["comparisons"],
    }
    if any(v["unmetered"] for v in result["accounting"].values()):
        why = "Unmetered timeout calls. Recorded spend is a lower bound."
        result["secondary"]["model_spend_per_pass"] = {
            "pct_change": None,
            "ci95": None,
            "reason": why,
        }
        comparison["observed_usd_per_pass"] = {
            "pct_change": None,
            "pct_change_ci95": None,
            "reason": why,
        }
        for repo in result["repositories"].values():
            if any(v["unmetered"] for v in repo["accounting"].values()):
                repo["observed_usd_per_pass_pct_change"] = None
                repo["reason"] = why
    return result


def analyze(trial_paths, roster_path, draws=DRAWS, seed=SEED):
    """Load files without writing anything and return the JSON report."""
    expected, roster_provenance = load_roster(roster_path)
    rows = []
    trial_provenance = []
    for path in trial_paths:
        part, provenance = load_trial_csv(path)
        rows.extend(part)
        trial_provenance.append(provenance)
    result = summarize(rows, expected, draws=draws, seed=seed)
    result["provenance"] = {
        "offline": True,
        "roster": roster_provenance,
        "trials": trial_provenance,
        "bootstrap": "field_effects.summarize",
        "sign_flip": "exact two-sided issue-level integer DP",
        "measured_model_cost_usd": 0.0,
    }
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "trials", nargs="+", help="one or more trial CSVs in rules-factor schema"
    )
    parser.add_argument(
        "--roster", required=True, help="roster CSV with instance_id and verified"
    )
    parser.add_argument("--draws", type=int, default=DRAWS)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    try:
        result = analyze(args.trials, args.roster, draws=args.draws, seed=args.seed)
    except (
        OSError,
        UnicodeError,
        csv.Error,
        TypeError,
        ValueError,
        OverflowError,
    ) as exc:
        parser.error(str(exc))
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
