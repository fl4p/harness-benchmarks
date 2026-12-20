"""Paired 2x2 statistics for the cross runtime/prompt repair experiment.

Arms encode runtime first and prompt second: ``pi-pi``, ``pi-compact``,
``fh-pi`` and ``fh-compact``. Input rows follow ``four_report.read``: 36 tasks,
repeats 1..3, and one row per task/repeat/arm. Missing, duplicate, malformed
or unpriced rows raise instead of being silently dropped.

The primary endpoint is estimated USD per verified repair: total estimated_usd
over all attempts (including failures) divided by the number of passed
attempts. Comparisons are compact -> pi prompt at each runtime, fh -> pi
runtime at each prompt, and their interaction as a ratio of ratios. Pass-rate
contrasts are secondary differences in percentage points, with a
difference-in-differences for the interaction. Confidence intervals are 95%
percentile intervals from one paired bootstrap that resamples whole tasks,
keeping all arms and all three repeats together, seeded with 20261218.
Bootstrap draws with an undefined ratio are excluded from that ratio interval
and counted explicitly.
"""

import math
import random

SEED = 20261218
TASK_COUNT = 36
REPS = (1, 2, 3)
ARMS = ("pi-pi", "pi-compact", "fh-pi", "fh-compact")
REQUIRED = (
    "task",
    "arm",
    "rep",
    "passed",
    "estimated_usd",
    "seconds",
    "requests",
    "tools",
)
COMPARISONS = (
    ("prompt_effect_runtime_pi", "pi-compact", "pi-pi"),
    ("prompt_effect_runtime_fh", "fh-compact", "fh-pi"),
    ("runtime_effect_prompt_pi", "fh-pi", "pi-pi"),
    ("runtime_effect_prompt_compact", "fh-compact", "pi-compact"),
)


def _nonneg(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite nonnegative number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or value < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    return value


def _total(values, label):
    try:
        total = math.fsum(values)
    except OverflowError:
        total = math.inf
    if not math.isfinite(total):
        raise ValueError(f"{label} total is not finite")
    return total


def _prepare(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a nonempty list of dicts")
    cells = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{index}] must be a dict")
        missing = [key for key in REQUIRED if key not in row]
        if missing:
            raise ValueError(f"rows[{index}] missing keys: {missing}")
        task = row["task"]
        if not isinstance(task, str) or not task:
            raise ValueError(f"rows[{index}][task] must be a nonempty string")
        arm = row["arm"]
        if arm not in ARMS:
            raise ValueError(f"rows[{index}][arm] must be one of {ARMS}")
        rep = row["rep"]
        if isinstance(rep, bool) or not isinstance(rep, int) or rep not in REPS:
            raise ValueError(f"rows[{index}][rep] must be one of {REPS}")
        if type(row["passed"]) is not bool:
            raise ValueError(f"rows[{index}][passed] must be a bool")
        key = (task, arm, rep)
        if key in cells:
            raise ValueError(
                f"duplicate trial: task={task!r}, arm={arm!r}, rep={rep}"
            )
        cells[key] = {
            "passed": row["passed"],
            "estimated_usd": _nonneg(
                row["estimated_usd"], f"rows[{index}][estimated_usd]"
            ),
            "seconds": _nonneg(row["seconds"], f"rows[{index}][seconds]"),
            "requests": _nonneg(row["requests"], f"rows[{index}][requests]"),
            "tools": _nonneg(row["tools"], f"rows[{index}][tools]"),
        }

    tasks = sorted({task for task, _, _ in cells})
    if len(tasks) != TASK_COUNT:
        raise ValueError(
            f"incomplete design: expected {TASK_COUNT} tasks, found {len(tasks)}"
        )
    for task in tasks:
        for arm in ARMS:
            for rep in REPS:
                if (task, arm, rep) not in cells:
                    raise ValueError(
                        f"incomplete design: missing task={task!r}, "
                        f"arm={arm!r}, rep={rep}"
                    )
    return tasks, cells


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


def _endpoint(total_cost, passes):
    if passes <= 0:
        return None, "no_passes"
    value = total_cost / passes
    if not math.isfinite(value):
        return None, "nonfinite_endpoint"
    return value, None


def _ratio_change(left, right):
    if left is None or right is None:
        return None, None, "undefined_usd_per_verified_repair"
    if left == 0:
        return None, None, "zero_left_usd_per_verified_repair"
    ratio = right / left
    if not math.isfinite(ratio):
        return None, None, "nonfinite_ratio"
    return ratio, 100.0 * (ratio - 1.0), None


def _ratio(numerator, denominator):
    if numerator is None or denominator is None or denominator == 0:
        return None
    value = numerator / denominator
    return value if math.isfinite(value) else None


def _interaction_ratios(e_pp, e_pc, e_fp, e_fc):
    if any(value is None for value in (e_pp, e_pc, e_fp, e_fc)):
        return None, None, "undefined_usd_per_verified_repair"
    denominator = e_pc * e_fp
    if not math.isfinite(denominator):
        return None, None, "nonfinite_ratio"
    if denominator == 0:
        return None, None, "zero_denominator"
    ratio = (e_pp * e_fc) / denominator
    if not math.isfinite(ratio):
        return None, None, "nonfinite_ratio"
    return ratio, 100.0 * (ratio - 1.0), None


def summarize(rows, draws=20000):
    """Summarize a complete 36-task, 3-repeat, 2x2 experiment."""
    if isinstance(draws, bool) or not isinstance(draws, int) or draws < 1:
        raise ValueError("draws must be a positive integer")
    tasks, cells = _prepare(rows)

    totals = {}
    for arm in ARMS:
        arm_rows = [cells[(task, arm, rep)] for task in tasks for rep in REPS]
        n = len(arm_rows)
        passes = sum(int(row["passed"]) for row in arm_rows)
        cost = _total(
            (row["estimated_usd"] for row in arm_rows), f"{arm} estimated_usd"
        )
        seconds = _total((row["seconds"] for row in arm_rows), f"{arm} seconds")
        requests = _total((row["requests"] for row in arm_rows), f"{arm} requests")
        tools = _total((row["tools"] for row in arm_rows), f"{arm} tools")
        endpoint, reason = _endpoint(cost, passes)
        totals[arm] = {
            "n": n,
            "passes": passes,
            "pass_rate": passes / n,
            "estimated_usd": cost,
            "usd_per_verified_repair": endpoint,
            "usd_per_verified_repair_reason": reason,
            "seconds": seconds,
            "mean_seconds": seconds / n,
            "requests": requests,
            "mean_requests": requests / n,
            "tools": tools,
            "mean_tools": tools / n,
        }

    task_cells = []
    for task in tasks:
        passes = []
        costs = []
        for arm in ARMS:
            arm_rows = [cells[(task, arm, rep)] for rep in REPS]
            passes.append(sum(int(row["passed"]) for row in arm_rows))
            costs.append(
                math.fsum(row["estimated_usd"] for row in arm_rows)
            )
        task_cells.append((tuple(passes), tuple(costs)))

    rng = random.Random(SEED)
    arm_index = {arm: index for index, arm in enumerate(ARMS)}
    boot_pct = {name: [] for name, _, _ in COMPARISONS}
    boot_pp = {name: [] for name, _, _ in COMPARISONS}
    boot_interaction_pct = []
    boot_interaction_pp = []
    trials_per_draw = len(tasks) * len(REPS)

    for _ in range(draws):
        sample = rng.choices(range(len(tasks)), k=len(tasks))
        sample_passes = [0, 0, 0, 0]
        sample_costs = [0.0, 0.0, 0.0, 0.0]
        for index in sample:
            task_passes, task_costs = task_cells[index]
            for j in range(4):
                sample_passes[j] += task_passes[j]
                sample_costs[j] += task_costs[j]
        endpoints = [
            sample_costs[j] / sample_passes[j] if sample_passes[j] else None
            for j in range(4)
        ]
        for name, left_arm, right_arm in COMPARISONS:
            left = arm_index[left_arm]
            right = arm_index[right_arm]
            _, pct, _ = _ratio_change(endpoints[left], endpoints[right])
            if pct is not None:
                boot_pct[name].append(pct)
            boot_pp[name].append(
                100.0
                * (sample_passes[right] - sample_passes[left])
                / trials_per_draw
            )
        e_pp, e_pc, e_fp, e_fc = endpoints
        _, pct, _ = _interaction_ratios(e_pp, e_pc, e_fp, e_fc)
        if pct is not None:
            boot_interaction_pct.append(pct)
        boot_interaction_pp.append(
            100.0
            * (
                (sample_passes[0] - sample_passes[1])
                - (sample_passes[2] - sample_passes[3])
            )
            / trials_per_draw
        )

    endpoints = {
        arm: totals[arm]["usd_per_verified_repair"] for arm in ARMS
    }
    pass_rates = {arm: totals[arm]["pass_rate"] for arm in ARMS}
    comparisons = {}
    for name, left_arm, right_arm in COMPARISONS:
        ratio, pct, reason = _ratio_change(
            endpoints[left_arm], endpoints[right_arm]
        )
        valid = boot_pct[name]
        comparisons[name] = {
            "left": left_arm,
            "right": right_arm,
            "usd_per_verified_repair": {
                "left": endpoints[left_arm],
                "right": endpoints[right_arm],
                "ratio": ratio,
                "pct_change": pct,
                "pct_change_ci95": _ci95(valid),
                "reason": reason,
                "bootstrap_valid_draws": len(valid),
                "bootstrap_undefined_draws": draws - len(valid),
            },
            "pass_rate": {
                "left": pass_rates[left_arm],
                "right": pass_rates[right_arm],
                "difference_pp": 100.0
                * (pass_rates[right_arm] - pass_rates[left_arm]),
                "difference_pp_ci95": _ci95(boot_pp[name]),
                "bootstrap_valid_draws": len(boot_pp[name]),
                "bootstrap_undefined_draws": draws - len(boot_pp[name]),
            },
        }

    e_pp = endpoints["pi-pi"]
    e_pc = endpoints["pi-compact"]
    e_fp = endpoints["fh-pi"]
    e_fc = endpoints["fh-compact"]
    ratio, pct, reason = _interaction_ratios(e_pp, e_pc, e_fp, e_fc)
    prompt_pi_pp = 100.0 * (pass_rates["pi-pi"] - pass_rates["pi-compact"])
    prompt_fh_pp = 100.0 * (pass_rates["fh-pi"] - pass_rates["fh-compact"])
    runtime_pi_pp = 100.0 * (pass_rates["pi-pi"] - pass_rates["fh-pi"])
    runtime_compact_pp = 100.0 * (
        pass_rates["pi-compact"] - pass_rates["fh-compact"]
    )
    comparisons["interaction"] = {
        "usd_per_verified_repair": {
            "ratio_of_ratios": ratio,
            "pct_change": pct,
            "pct_change_ci95": _ci95(boot_interaction_pct),
            "prompt_ratio_runtime_pi": _ratio(e_pp, e_pc),
            "prompt_ratio_runtime_fh": _ratio(e_fp, e_fc),
            "runtime_ratio_prompt_pi": _ratio(e_pp, e_fp),
            "runtime_ratio_prompt_compact": _ratio(e_pc, e_fc),
            "reason": reason,
            "bootstrap_valid_draws": len(boot_interaction_pct),
            "bootstrap_undefined_draws": draws - len(boot_interaction_pct),
        },
        "pass_rate": {
            "difference_in_differences_pp": prompt_pi_pp - prompt_fh_pp,
            "difference_in_differences_pp_ci95": _ci95(boot_interaction_pp),
            "prompt_difference_pp_runtime_pi": prompt_pi_pp,
            "prompt_difference_pp_runtime_fh": prompt_fh_pp,
            "runtime_difference_pp_prompt_pi": runtime_pi_pp,
            "runtime_difference_pp_prompt_compact": runtime_compact_pp,
            "bootstrap_valid_draws": len(boot_interaction_pp),
            "bootstrap_undefined_draws": draws - len(boot_interaction_pp),
        },
    }

    return {
        "seed": SEED,
        "draws": draws,
        "design": {
            "arms": list(ARMS),
            "tasks": len(tasks),
            "reps": list(REPS),
            "trials_per_arm": trials_per_draw,
            "total_trials": trials_per_draw * len(ARMS),
        },
        "arms": totals,
        "comparisons": comparisons,
    }
