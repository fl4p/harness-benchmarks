"""Offline, stdlib-only summaries for FreeHand effort-routing preflight data.

Public endpoint
---------------
``summarize(rows, draws=10000, seed=201230) -> dict``

Each row is a mapping with these required fields:

* ``task`` (non-empty str), ``repo`` (non-empty str)
* ``round`` (int or non-empty str; ``(task, round)`` must be unique)
* ``high_pass``, ``chosen_pass`` (bool)
* ``high_usd``, ``chosen_usd``, ``high_s``, ``chosen_s``,
  ``high_tools``, ``chosen_tools`` (finite, non-negative int/float)
* ``low`` (bool): ``True`` means the assigned policy chose low effort;
  ``False`` means it was forced to high effort.

``high_*`` is the always-high policy.  The assigned policy uses ``chosen_*``.
Rows sharing a task must have the same ``repo`` and the same ``low`` assignment.
A forced-high row (``low`` is ``False``) must match the always-high row on pass
and every numeric metric exactly.  Missing fields/values, empty input,
non-finite or negative metrics, invalid types, duplicate task-round rows,
conflicting task metadata, and unmatched forced-high assignments raise
``ValueError``; they never contribute a silent success.

Returned JSON-serializable schema
---------------------------------
::

    {
      "schema": "freehand.preflight_stats.v1",
      "inputs": {"rows", "tasks", "repos", "draws", "seed"},
      "policies": {
        "assigned": {
          "total_pass", "pass_pct",
          "total_usd", "total_seconds", "total_tools",
          "verified_successes",
          "usd_per_verified",                 # null when denominator is 0
          "seconds_per_verified",             # null when denominator is 0
          "usd_per_verified_denominator",     # == verified_successes
          "seconds_per_verified_denominator", # == verified_successes
          "median_task_seconds"
        },
        "always_high": { ... same fields ... }
      },
      "comparison": {
        "pass_diff_pp",                       # assigned - always-high
        "usd_per_verified_change_pct",        # signed, relative to always-high
        "seconds_per_verified_change_pct",    # signed, relative to always-high
        "usd_per_verified_change_denominator": {
          "defined", "reason",
          "assigned_verified_successes",
          "always_high_verified_successes"
        },
        "seconds_per_verified_change_denominator": { ... same shape ... },
        "alternative_only_wins", "high_only_wins",
        "both_pass", "both_fail"
      },
      "intervals": {
        "method": "paired_percentile_cluster_bootstrap",
        "confidence": 0.95,
        "draws",
        "task_cluster": {
          "seed", "clusters",
          "metrics": {
            "pass_diff_pp": {
              "interval_95": [low, high] | [null, null],
              "defined_draws", "undefined_draws"
            },
            "usd_per_verified_change_pct": { ... same shape ... },
            "seconds_per_verified_change_pct": { ... same shape ... }
          }
        },
        "repo_cluster_sensitivity": { ... same shape as task_cluster ... }
      }
    }

Definitions
-----------
* Pass counts and pass percentages are over task-round rows.  ``total_pass`` is
  the number of passing rows.  ``pass_diff_pp`` is the difference in row pass
  percentage points (assigned minus always-high).
* Verified-success denominators are the policy's ``total_pass`` values.  A
  per-success metric is ``null`` when its denominator is zero.  A signed
  percent change is ``null`` with an explicit reason when either policy has no
  verified successes or the always-high per-success value is zero.
* Alternative-only wins are rows where the assigned policy passes and
  always-high fails; high-only wins are the reverse.
* ``median_task_seconds`` is the median across tasks of each task's summed
  seconds over all its rounds.
* Bootstrap intervals are paired: rows contain both policies, and the same
  resampled clusters are used for both.  Task clusters resample tasks and carry
  all rounds of each sampled task together.  Repo-cluster sensitivity resamples
  repositories and carries all tasks/rows in each sampled repo together.
  Intervals are 2.5th/97.5th percentiles with linear interpolation over defined
  replicate values.  Undefined replicates are counted separately and never
  treated as zero.  Task resampling uses ``seed``; repo sensitivity uses
  ``seed + 1``.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Mapping
from typing import Any


__all__ = ["summarize"]

_REQUIRED_FIELDS = (
    "task",
    "repo",
    "round",
    "high_pass",
    "chosen_pass",
    "high_usd",
    "chosen_usd",
    "high_s",
    "chosen_s",
    "high_tools",
    "chosen_tools",
    "low",
)

_BOOTSTRAP_METRICS = (
    "pass_diff_pp",
    "usd_per_verified_change_pct",
    "seconds_per_verified_change_pct",
)


def _nonempty_string(row: Mapping[str, Any], field: str, index: int) -> str:
    value = row[field]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"row {index}: {field} must be a non-empty string")
    return value


def _round_value(value: Any, index: int) -> int | str:
    if isinstance(value, bool):
        raise ValueError(f"row {index}: round must be an int or non-empty str")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip():
        return value
    raise ValueError(f"row {index}: round must be an int or non-empty str")


def _bool_value(value: Any, field: str, index: int) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"row {index}: {field} must be a bool")
    return value


def _metric_value(value: Any, field: str, index: int) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"row {index}: {field} must be a finite non-negative number")
    try:
        finite = math.isfinite(value)
    except (OverflowError, ValueError):
        finite = False
    if not finite or value < 0:
        raise ValueError(f"row {index}: {field} must be a finite non-negative number")
    return float(value)


def _percentile_sorted(values: list[float], probability: float) -> float:
    """Linear-interpolated percentile of an already sorted non-empty list."""
    count = len(values)
    if count == 1:
        return float(values[0])
    position = (count - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(values[lower])
    weight = position - lower
    return float(values[lower] + (values[upper] - values[lower]) * weight)


def _change_denominator(
    assigned_passes: int, high_passes: int, reason: str, defined: bool
) -> dict[str, Any]:
    return {
        "defined": defined,
        "reason": reason,
        "assigned_verified_successes": assigned_passes,
        "always_high_verified_successes": high_passes,
    }


def _percent_change(
    assigned_total: float,
    assigned_passes: int,
    high_total: float,
    high_passes: int,
    metric_name: str,
) -> tuple[float | None, dict[str, Any]]:
    if assigned_passes == 0 and high_passes == 0:
        return None, _change_denominator(
            assigned_passes,
            high_passes,
            "zero_verified_successes_both",
            False,
        )
    if assigned_passes == 0:
        return None, _change_denominator(
            assigned_passes,
            high_passes,
            "zero_assigned_verified_successes",
            False,
        )
    if high_passes == 0:
        return None, _change_denominator(
            assigned_passes,
            high_passes,
            "zero_always_high_verified_successes",
            False,
        )

    assigned_per = assigned_total / assigned_passes
    high_per = high_total / high_passes
    if high_per == 0.0:
        return None, _change_denominator(
            assigned_passes,
            high_passes,
            f"zero_always_high_{metric_name}_per_verified",
            False,
        )
    change = (assigned_per - high_per) / high_per * 100.0
    return change, _change_denominator(
        assigned_passes,
        high_passes,
        "defined",
        True,
    )


def _policy_section(
    passes: int,
    rows: int,
    total_usd: float,
    total_seconds: float,
    total_tools: float,
    median_task_seconds: float,
) -> dict[str, Any]:
    return {
        "total_pass": passes,
        "pass_pct": passes / rows * 100.0,
        "total_usd": total_usd,
        "total_seconds": total_seconds,
        "total_tools": total_tools,
        "verified_successes": passes,
        "usd_per_verified": total_usd / passes if passes else None,
        "seconds_per_verified": total_seconds / passes if passes else None,
        "usd_per_verified_denominator": passes,
        "seconds_per_verified_denominator": passes,
        "median_task_seconds": median_task_seconds,
    }


def _bootstrap_metrics(
    clusters: list[tuple[int, int, int, float, float, float, float]],
    draws: int,
    seed: int,
) -> dict[str, dict[str, Any]]:
    """Paired cluster bootstrap for comparison metrics.

    Cluster tuples are:
    (rows, assigned_passes, high_passes, assigned_usd, high_usd,
     assigned_seconds, high_seconds).
    """
    rng = random.Random(seed)
    cluster_count = len(clusters)
    collected: dict[str, list[float]] = {name: [] for name in _BOOTSTRAP_METRICS}
    undefined: dict[str, int] = {name: 0 for name in _BOOTSTRAP_METRICS}

    for _ in range(draws):
        row_count = 0
        assigned_passes = 0
        high_passes = 0
        assigned_usd = 0.0
        high_usd = 0.0
        assigned_seconds = 0.0
        high_seconds = 0.0

        for cluster in rng.choices(clusters, k=cluster_count):
            row_count += cluster[0]
            assigned_passes += cluster[1]
            high_passes += cluster[2]
            assigned_usd += cluster[3]
            high_usd += cluster[4]
            assigned_seconds += cluster[5]
            high_seconds += cluster[6]

        if not (
            math.isfinite(assigned_usd)
            and math.isfinite(high_usd)
            and math.isfinite(assigned_seconds)
            and math.isfinite(high_seconds)
        ):
            raise ValueError("non-finite aggregate during bootstrap resampling")

        collected["pass_diff_pp"].append(
            (assigned_passes - high_passes) / row_count * 100.0
        )

        if assigned_passes == 0 or high_passes == 0:
            undefined["usd_per_verified_change_pct"] += 1
            undefined["seconds_per_verified_change_pct"] += 1
            continue

        high_usd_per = high_usd / high_passes
        if high_usd_per == 0.0:
            undefined["usd_per_verified_change_pct"] += 1
        else:
            assigned_usd_per = assigned_usd / assigned_passes
            collected["usd_per_verified_change_pct"].append(
                (assigned_usd_per - high_usd_per) / high_usd_per * 100.0
            )

        high_seconds_per = high_seconds / high_passes
        if high_seconds_per == 0.0:
            undefined["seconds_per_verified_change_pct"] += 1
        else:
            assigned_seconds_per = assigned_seconds / assigned_passes
            collected["seconds_per_verified_change_pct"].append(
                (assigned_seconds_per - high_seconds_per)
                / high_seconds_per
                * 100.0
            )

    results: dict[str, dict[str, Any]] = {}
    for metric_name in _BOOTSTRAP_METRICS:
        values = collected[metric_name]
        values.sort()
        if values:
            interval = [
                _percentile_sorted(values, 0.025),
                _percentile_sorted(values, 0.975),
            ]
        else:
            interval = [None, None]
        results[metric_name] = {
            "interval_95": interval,
            "defined_draws": len(values),
            "undefined_draws": undefined[metric_name],
        }
    return results


def summarize(
    rows: Any, draws: int = 10000, seed: int = 201230
) -> dict[str, Any]:
    """Summarize assigned-effort rows against always-high with clustered CIs.

    See the module docstring for the accepted row schema, validation rules,
    metric definitions, and returned JSON-serializable schema.
    """
    if isinstance(draws, bool) or not isinstance(draws, int) or draws < 1:
        raise ValueError("draws must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    try:
        row_list = list(rows)
    except TypeError as exc:
        raise ValueError("rows must be an iterable of mappings") from exc
    if not row_list:
        raise ValueError("rows must not be empty")

    task_states: dict[str, dict[str, Any]] = {}
    seen_task_rounds: set[tuple[str, int | str]] = set()
    alternative_only_wins = 0
    high_only_wins = 0
    both_pass = 0
    both_fail = 0

    for index, row in enumerate(row_list):
        if not isinstance(row, Mapping):
            raise ValueError(f"row {index}: expected a mapping")
        missing = [field for field in _REQUIRED_FIELDS if field not in row]
        if missing:
            raise ValueError(
                f"row {index}: missing required field(s): {', '.join(missing)}"
            )

        task = _nonempty_string(row, "task", index)
        repo = _nonempty_string(row, "repo", index)
        round_value = _round_value(row["round"], index)
        high_pass = _bool_value(row["high_pass"], "high_pass", index)
        chosen_pass = _bool_value(row["chosen_pass"], "chosen_pass", index)
        high_usd = _metric_value(row["high_usd"], "high_usd", index)
        chosen_usd = _metric_value(row["chosen_usd"], "chosen_usd", index)
        high_seconds = _metric_value(row["high_s"], "high_s", index)
        chosen_seconds = _metric_value(row["chosen_s"], "chosen_s", index)
        high_tools = _metric_value(row["high_tools"], "high_tools", index)
        chosen_tools = _metric_value(row["chosen_tools"], "chosen_tools", index)
        low = _bool_value(row["low"], "low", index)

        task_round = (task, round_value)
        if task_round in seen_task_rounds:
            raise ValueError(
                f"row {index}: duplicate task-round task={task!r}, "
                f"round={round_value!r}"
            )
        seen_task_rounds.add(task_round)

        state = task_states.get(task)
        if state is None:
            state = {
                "repo": repo,
                "low": low,
                "rows": 0,
                "assigned_passes": 0,
                "high_passes": 0,
                "assigned_usd": 0.0,
                "high_usd": 0.0,
                "assigned_seconds": 0.0,
                "high_seconds": 0.0,
                "assigned_tools": 0.0,
                "high_tools": 0.0,
            }
            task_states[task] = state
        else:
            if state["repo"] != repo:
                raise ValueError(
                    f"row {index}: conflicting repo for task {task!r}: "
                    f"{state['repo']!r} vs {repo!r}"
                )
            if state["low"] != low:
                raise ValueError(
                    f"row {index}: conflicting assigned effort for task "
                    f"{task!r}; all rounds must share the same low value"
                )

        if not low:
            forced_checks = (
                ("pass", high_pass, chosen_pass),
                ("usd", high_usd, chosen_usd),
                ("seconds", high_seconds, chosen_seconds),
                ("tools", high_tools, chosen_tools),
            )
            for metric_name, high_value, chosen_value in forced_checks:
                if high_value != chosen_value:
                    raise ValueError(
                        f"row {index}: unmatched forced-high assignment for "
                        f"task {task!r}, round {round_value!r}: {metric_name} "
                        f"differs between chosen and high"
                    )

        state["rows"] += 1
        state["assigned_passes"] += int(chosen_pass)
        state["high_passes"] += int(high_pass)
        state["assigned_usd"] += chosen_usd
        state["high_usd"] += high_usd
        state["assigned_seconds"] += chosen_seconds
        state["high_seconds"] += high_seconds
        state["assigned_tools"] += chosen_tools
        state["high_tools"] += high_tools

        if chosen_pass and not high_pass:
            alternative_only_wins += 1
        elif high_pass and not chosen_pass:
            high_only_wins += 1
        elif chosen_pass:
            both_pass += 1
        else:
            both_fail += 1

    for task, state in task_states.items():
        for field in (
            "assigned_usd",
            "high_usd",
            "assigned_seconds",
            "high_seconds",
            "assigned_tools",
            "high_tools",
        ):
            if not math.isfinite(state[field]):
                raise ValueError(
                    f"row aggregation overflowed to a non-finite value for "
                    f"task {task!r}: {field}"
                )

    tasks = sorted(task_states)
    repos = sorted({state["repo"] for state in task_states.values()})
    rows_count = len(row_list)

    assigned_passes = sum(state["assigned_passes"] for state in task_states.values())
    high_passes = sum(state["high_passes"] for state in task_states.values())
    assigned_usd = sum(state["assigned_usd"] for state in task_states.values())
    high_usd = sum(state["high_usd"] for state in task_states.values())
    assigned_seconds = sum(state["assigned_seconds"] for state in task_states.values())
    high_seconds = sum(state["high_seconds"] for state in task_states.values())
    assigned_tools = sum(state["assigned_tools"] for state in task_states.values())
    high_tools = sum(state["high_tools"] for state in task_states.values())

    for total in (
        assigned_usd,
        high_usd,
        assigned_seconds,
        high_seconds,
        assigned_tools,
        high_tools,
    ):
        if not math.isfinite(total):
            raise ValueError("aggregate total overflowed to a non-finite value")

    assigned_median_task_seconds = float(
        statistics.median(state["assigned_seconds"] for state in task_states.values())
    )
    high_median_task_seconds = float(
        statistics.median(state["high_seconds"] for state in task_states.values())
    )

    pass_diff_pp = (assigned_passes - high_passes) / rows_count * 100.0
    usd_change, usd_change_denominator = _percent_change(
        assigned_usd, assigned_passes, high_usd, high_passes, "usd"
    )
    seconds_change, seconds_change_denominator = _percent_change(
        assigned_seconds,
        assigned_passes,
        high_seconds,
        high_passes,
        "seconds",
    )

    task_clusters: list[tuple[int, int, int, float, float, float, float]] = []
    for task in tasks:
        state = task_states[task]
        task_clusters.append(
            (
                state["rows"],
                state["assigned_passes"],
                state["high_passes"],
                state["assigned_usd"],
                state["high_usd"],
                state["assigned_seconds"],
                state["high_seconds"],
            )
        )

    repo_accumulators: dict[str, list[Any]] = {}
    for state in task_states.values():
        repo = state["repo"]
        accumulator = repo_accumulators.get(repo)
        if accumulator is None:
            accumulator = [0, 0, 0, 0.0, 0.0, 0.0, 0.0]
            repo_accumulators[repo] = accumulator
        accumulator[0] += state["rows"]
        accumulator[1] += state["assigned_passes"]
        accumulator[2] += state["high_passes"]
        accumulator[3] += state["assigned_usd"]
        accumulator[4] += state["high_usd"]
        accumulator[5] += state["assigned_seconds"]
        accumulator[6] += state["high_seconds"]

    repo_clusters = [
        (
            accumulator[0],
            accumulator[1],
            accumulator[2],
            accumulator[3],
            accumulator[4],
            accumulator[5],
            accumulator[6],
        )
        for repo in sorted(repo_accumulators)
        for accumulator in (repo_accumulators[repo],)
    ]

    task_intervals = _bootstrap_metrics(task_clusters, draws, seed)
    repo_intervals = _bootstrap_metrics(repo_clusters, draws, seed + 1)

    return {
        "schema": "freehand.preflight_stats.v1",
        "inputs": {
            "rows": rows_count,
            "tasks": len(tasks),
            "repos": len(repos),
            "draws": draws,
            "seed": seed,
        },
        "policies": {
            "assigned": _policy_section(
                assigned_passes,
                rows_count,
                assigned_usd,
                assigned_seconds,
                assigned_tools,
                assigned_median_task_seconds,
            ),
            "always_high": _policy_section(
                high_passes,
                rows_count,
                high_usd,
                high_seconds,
                high_tools,
                high_median_task_seconds,
            ),
        },
        "comparison": {
            "pass_diff_pp": pass_diff_pp,
            "usd_per_verified_change_pct": usd_change,
            "seconds_per_verified_change_pct": seconds_change,
            "usd_per_verified_change_denominator": usd_change_denominator,
            "seconds_per_verified_change_denominator": seconds_change_denominator,
            "alternative_only_wins": alternative_only_wins,
            "high_only_wins": high_only_wins,
            "both_pass": both_pass,
            "both_fail": both_fail,
        },
        "intervals": {
            "method": "paired_percentile_cluster_bootstrap",
            "confidence": 0.95,
            "draws": draws,
            "task_cluster": {
                "seed": seed,
                "clusters": len(task_clusters),
                "metrics": task_intervals,
            },
            "repo_cluster_sensitivity": {
                "seed": seed + 1,
                "clusters": len(repo_clusters),
                "metrics": repo_intervals,
            },
        },
    }
