"""Pure paired statistics for triage benchmark comparisons.

Rows are attempt-level observations.  A task may have multiple observations
and different tasks may have different observation counts.  All metrics are
attempt-weighted totals, and the bootstrap resamples whole task clusters with
replacement so repeated observations stay together in every draw.
"""

import math
import random

from repair_effort_stats import (
    _finite_positive_float,
    _percentile_ci,
    _usd_per_pass_ratio,
)

_FIELDS = ("task", "low", "final", "low_usd", "final_usd")


def _prepare(rows):
    if not isinstance(rows, list):
        raise TypeError("rows must be a list of dict records")
    clusters = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TypeError(f"rows[{index}] must be a dict")
        for field in _FIELDS:
            if field not in row:
                raise ValueError(f"rows[{index}] is missing {field!r}")
        task = row["task"]
        if not isinstance(task, str):
            raise TypeError(f"rows[{index}][task] must be a str")
        if not task.strip():
            raise ValueError(f"rows[{index}][task] must be nonempty")
        low = row["low"]
        final = row["final"]
        if type(low) is not bool:
            raise TypeError(f"rows[{index}][low] must be a bool")
        if type(final) is not bool:
            raise TypeError(f"rows[{index}][final] must be a bool")
        low_usd = _finite_positive_float(row["low_usd"], f"rows[{index}][low_usd]")
        final_usd = _finite_positive_float(
            row["final_usd"], f"rows[{index}][final_usd]"
        )
        cluster = clusters.setdefault(task, [0, 0, 0, [], []])
        cluster[0] += 1
        cluster[1] += int(low)
        cluster[2] += int(final)
        cluster[3].append(low_usd)
        cluster[4].append(final_usd)
    if len(clusters) < 2:
        raise ValueError("at least two tasks are required")

    task_names = sorted(clusters)
    prepared = []
    for task in task_names:
        attempts, low_passes, final_passes, low_costs, final_costs = clusters[task]
        prepared.append(
            (
                attempts,
                low_passes,
                final_passes,
                math.fsum(low_costs),
                math.fsum(final_costs),
            )
        )
    return prepared


def paired(rows, draws=5000, seed=1214):
    """Compare low and final attempts with a paired task-cluster bootstrap.

    ``delta_pp`` is the final minus low pass rate in percentage points, where
    each rate is the total number of passes divided by total attempts.
    ``ratio`` is total final cost per pass divided by total low cost per pass.
    Intervals are 95% percentile intervals from resampling whole tasks with
    replacement; invalid ratio draws are excluded from ``ratio_ci`` and counted
    in ``undefined``.
    """
    if type(draws) is not int:
        raise TypeError("draws must be an int")
    if draws < 1:
        raise ValueError("draws must be at least 1")
    if type(seed) is not int:
        raise TypeError("seed must be an int")

    clusters = _prepare(rows)
    n = len(clusters)

    attempts = sum(cluster[0] for cluster in clusters)
    low_passes = sum(cluster[1] for cluster in clusters)
    final_passes = sum(cluster[2] for cluster in clusters)
    low_total = math.fsum(cluster[3] for cluster in clusters)
    final_total = math.fsum(cluster[4] for cluster in clusters)

    delta_pp = (final_passes - low_passes) / attempts * 100.0
    ratio = _usd_per_pass_ratio(low_total, low_passes, final_total, final_passes)

    rng = random.Random(seed)
    delta_draws = []
    ratio_draws = []
    undefined = 0

    for _ in range(draws):
        indices = [rng.randrange(n) for _ in range(n)]
        sample_attempts = 0
        sample_low_passes = 0
        sample_final_passes = 0
        sample_low_costs = []
        sample_final_costs = []
        for index in indices:
            a, lp, fp, lc, fc = clusters[index]
            sample_attempts += a
            sample_low_passes += lp
            sample_final_passes += fp
            sample_low_costs.append(lc)
            sample_final_costs.append(fc)

        delta_draws.append(
            (sample_final_passes - sample_low_passes) / sample_attempts * 100.0
        )
        draw_ratio = _usd_per_pass_ratio(
            math.fsum(sample_low_costs),
            sample_low_passes,
            math.fsum(sample_final_costs),
            sample_final_passes,
        )
        if draw_ratio is None:
            undefined += 1
        else:
            ratio_draws.append(draw_ratio)

    return {
        "delta_pp": delta_pp,
        "delta_pp_ci": _percentile_ci(delta_draws),
        "ratio": ratio,
        "ratio_ci": _percentile_ci(ratio_draws),
        "undefined": undefined,
    }
