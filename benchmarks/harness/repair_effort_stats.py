"""Offline paired statistics for repair-effort benchmark comparisons.

The module is pure Python stdlib and compares two arms of the same benchmark
tasks, ``b`` versus ``a``.  All random resampling is paired: each bootstrap
draw chooses one set of task indices and evaluates both arms on that set.
"""

from fractions import Fraction
import math
import random
import statistics


def exact_p(wins: int, losses: int) -> float:
    """Return the two-sided exact McNemar sign-test p-value.

    ``wins`` and ``losses`` are the discordant pair counts.  With
    ``n = wins + losses``, the two-sided exact binomial p-value is
    ``min(1, 2 * P[X <= min(wins, losses)])`` for ``X ~ Binomial(n, 0.5)``.
    """
    if type(wins) is not int or type(losses) is not int:
        raise TypeError("wins and losses must be integers")
    if wins < 0 or losses < 0:
        raise ValueError("wins and losses must be non-negative")
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(k + 1))
    # Fraction keeps the computation exact and avoids intermediate float
    # overflow for large discordant counts.
    p = float(Fraction(2 * tail, 1 << n))
    return min(1.0, p)


def _finite_positive_float(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{label} must be a positive finite number")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{label} must be a positive finite number") from exc
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{label} must be a positive finite number")
    return number


def _validate_arm(records, arm: str):
    if not isinstance(records, list):
        raise TypeError(f"{arm} must be a list of dict records")
    by_task = {}
    required = ("task", "passed", "estimated_usd", "seconds")
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise TypeError(f"{arm}[{index}] must be a dict")
        for key in required:
            if key not in record:
                raise ValueError(f"{arm}[{index}] is missing {key!r}")
        task = record["task"]
        if not isinstance(task, str):
            raise TypeError(f"{arm}[{index}][task] must be a str")
        if task in by_task:
            raise ValueError(f"{arm} contains duplicate task {task!r}")
        passed = record["passed"]
        if type(passed) is not bool:
            raise TypeError(f"{arm}[{index}][passed] must be a bool")
        cost = _finite_positive_float(
            record["estimated_usd"], f"{arm}[{index}][estimated_usd]"
        )
        seconds = _finite_positive_float(record["seconds"], f"{arm}[{index}][seconds]")
        by_task[task] = (passed, cost, seconds)
    return by_task


def _ratio_or_none(numerator: float, denominator: float):
    if denominator == 0.0:
        return None
    ratio = numerator / denominator
    return ratio if math.isfinite(ratio) else None


def _usd_per_pass_ratio(total_a, passes_a, total_b, passes_b):
    if passes_a == 0 or passes_b == 0:
        return None
    cost_a = _ratio_or_none(total_a, float(passes_a))
    cost_b = _ratio_or_none(total_b, float(passes_b))
    if cost_a is None or cost_b is None or cost_a == 0.0:
        return None
    return _ratio_or_none(cost_b, cost_a)


def _percentile(sorted_values, q: float) -> float:
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = (len(sorted_values) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(sorted_values[lower])
    weight = position - lower
    low_value = float(sorted_values[lower])
    high_value = float(sorted_values[upper])
    return low_value + (high_value - low_value) * weight


def _percentile_ci(values):
    if not values:
        return None
    ordered = sorted(values)
    return [
        _percentile(ordered, 0.025),
        _percentile(ordered, 0.975),
    ]


def compare(a, b, *, seed=20261218, draws=10000) -> dict:
    """Compare arm ``b`` against arm ``a`` on identical task sets.

    Point statistics include discordant wins/losses for ``b`` versus ``a``,
    the exact McNemar p-value, pass-rate delta in percentage points,
    total-cost-per-pass ratio, and median-seconds ratio.  The final three
    statistics also get 95% paired percentile bootstrap confidence intervals
    (keys ending in ``_ci``).  Resamples with no passing task in either arm
    have an undefined cost-per-pass ratio; these draws are excluded from that
    ratio interval and counted in ``undefined_draws``.
    """
    if type(seed) is not int:
        raise TypeError("seed must be an int")
    if type(draws) is not int:
        raise TypeError("draws must be an int")
    if draws < 1:
        raise ValueError("draws must be at least 1")

    a_map = _validate_arm(a, "a")
    b_map = _validate_arm(b, "b")
    if set(a_map) != set(b_map):
        raise ValueError("a and b must contain identical task sets")
    if len(a_map) < 2:
        raise ValueError("a and b must contain at least 2 tasks")

    tasks = sorted(a_map)
    n = len(tasks)

    a_passed = []
    b_passed = []
    a_usd = []
    b_usd = []
    a_seconds = []
    b_seconds = []
    for task in tasks:
        a_pass, a_cost, a_sec = a_map[task]
        b_pass, b_cost, b_sec = b_map[task]
        a_passed.append(a_pass)
        b_passed.append(b_pass)
        a_usd.append(a_cost)
        b_usd.append(b_cost)
        a_seconds.append(a_sec)
        b_seconds.append(b_sec)

    a_pass_count = sum(a_passed)
    b_pass_count = sum(b_passed)
    wins = sum(1 for ap, bp in zip(a_passed, b_passed) if bp and not ap)
    losses = sum(1 for ap, bp in zip(a_passed, b_passed) if ap and not bp)
    delta_pp = (b_pass_count - a_pass_count) / n * 100.0

    total_a_usd = math.fsum(a_usd)
    total_b_usd = math.fsum(b_usd)
    usd_ratio = _usd_per_pass_ratio(
        total_a_usd, a_pass_count, total_b_usd, b_pass_count
    )

    median_a = float(statistics.median(a_seconds))
    median_b = float(statistics.median(b_seconds))
    median_ratio = _ratio_or_none(median_b, median_a)

    rng = random.Random(seed)
    delta_draws = []
    usd_draws = []
    median_draws = []
    undefined_draws = 0

    for _ in range(draws):
        indices = [rng.randrange(n) for _ in range(n)]
        sample_a_passes = 0
        sample_b_passes = 0
        sample_a_usd = 0.0
        sample_b_usd = 0.0
        sample_a_seconds = []
        sample_b_seconds = []

        for index in indices:
            if a_passed[index]:
                sample_a_passes += 1
            if b_passed[index]:
                sample_b_passes += 1
            sample_a_usd += a_usd[index]
            sample_b_usd += b_usd[index]
            sample_a_seconds.append(a_seconds[index])
            sample_b_seconds.append(b_seconds[index])

        delta_draws.append((sample_b_passes - sample_a_passes) / n * 100.0)

        draw_usd_ratio = _usd_per_pass_ratio(
            sample_a_usd,
            sample_a_passes,
            sample_b_usd,
            sample_b_passes,
        )
        if draw_usd_ratio is None:
            undefined_draws += 1
        else:
            usd_draws.append(draw_usd_ratio)

        sample_median_a = float(statistics.median(sample_a_seconds))
        sample_median_b = float(statistics.median(sample_b_seconds))
        draw_median_ratio = _ratio_or_none(sample_median_b, sample_median_a)
        if draw_median_ratio is not None:
            median_draws.append(draw_median_ratio)

    return {
        "wins": wins,
        "losses": losses,
        "p_exact": exact_p(wins, losses),
        "delta_pp": delta_pp,
        "delta_pp_ci": _percentile_ci(delta_draws),
        "usd_per_pass_ratio": usd_ratio,
        "usd_per_pass_ratio_ci": _percentile_ci(usd_draws),
        "median_seconds_ratio": median_ratio,
        "median_seconds_ratio_ci": _percentile_ci(median_draws),
        "undefined_draws": undefined_draws,
    }
