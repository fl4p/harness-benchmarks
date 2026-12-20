"""Paired issue-level statistics for repair-memory experiments.

The design must be a complete grid of tasks x repeats 1..R x arms.  An issue is
one task (cluster), containing all of its repeats.  Bootstrap resampling draws
whole issues with replacement; permutation tests swap the two contrasted arms
for whole issues.  Bootstrap draws that make a contrast undefined (no passes or
zero left cost) are omitted from that interval and counted in
``bootstrap_valid_draws``.  Percentile intervals are 95%.  Permutation p-values are
two-sided, use |cost_R*passes_L - cost_L*passes_R| (a symmetric cross-product
statistic), and include the add-one correction (count + 1) / (draws + 1).
Holm adjustment uses the prespecified family of three contrasts; an untestable
contrast contributes no p-value and is treated as p=1 for ordering.

Cost per verified fix is total arm cost (including failed trials) divided by
the number of passes.  The primary contrast is
    (right cost per pass / left cost per pass) - 1.
Pass-rate difference is right minus left.  Missing prices make cost metrics
null; no passes make pass-denominated metrics null.  Strings in ``reason``
fields are semicolon-separated machine-readable codes.
"""

from __future__ import annotations

import math
import random

ARMS = ("none", "parent", "hybrid")
CONTRASTS = (("none", "parent"), ("none", "hybrid"), ("parent", "hybrid"))
REQUIRED_KEYS = frozenset(
    {
        "task",
        "repeat",
        "arm",
        "passed",
        "usd",
        "worker_usd",
        "seconds",
        "tools",
        "input",
        "output",
    }
)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _nonneg_int(value, field):
    if not _is_int(value) or value < 0:
        raise ValueError(f"{field} must be a nonnegative integer")
    return value


def _nonneg_float(value, field, nullable=False):
    if value is None:
        if nullable:
            return None
        raise ValueError(f"{field} must be a finite nonnegative number")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite nonnegative number")
    try:
        number = float(value)
    except (OverflowError, ValueError):
        raise ValueError(f"{field} must be a finite nonnegative number") from None
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{field} must be a finite nonnegative number")
    return number


def _blank_aggregate():
    return {
        "n": 0,
        "successes": 0,
        "cost": 0.0,
        "cost_known": True,
        "worker_cost": 0.0,
        "worker_cost_known": True,
        "seconds": 0.0,
        "tools": 0,
        "input": 0,
        "output": 0,
    }


def _accumulate(aggregate, trial):
    aggregate["n"] += 1
    aggregate["successes"] += int(trial["passed"])
    aggregate["seconds"] += trial["seconds"]
    for field in ("tools", "input", "output"):
        aggregate[field] = (
            None
            if aggregate[field] is None or trial[field] is None
            else aggregate[field] + trial[field]
        )
    if trial["usd"] is None:
        aggregate["cost_known"] = False
    else:
        aggregate["cost"] += trial["usd"]
    if trial["worker_usd"] is None:
        aggregate["worker_cost_known"] = False
    else:
        aggregate["worker_cost"] += trial["worker_usd"]


def _merge_aggregate(target, source):
    for field in (
        "n",
        "successes",
        "cost",
        "worker_cost",
        "seconds",
        "tools",
        "input",
        "output",
    ):
        target[field] = (
            None
            if target[field] is None or source[field] is None
            else target[field] + source[field]
        )
    target["cost_known"] = target["cost_known"] and source["cost_known"]
    target["worker_cost_known"] = (
        target["worker_cost_known"] and source["worker_cost_known"]
    )


def _per_pass(total, successes, known=True):
    reasons = []
    if not known:
        reasons.append("missing_price")
    if successes == 0:
        reasons.append("no_passes")
    if reasons:
        return None, ";".join(reasons)
    return total / successes, None


def _arm_summary(aggregate):
    n = aggregate["n"]
    successes = aggregate["successes"]
    cost, cost_reason = _per_pass(aggregate["cost"], successes, aggregate["cost_known"])
    worker_cost, worker_reason = _per_pass(
        aggregate["worker_cost"], successes, aggregate["worker_cost_known"]
    )
    seconds, seconds_reason = _per_pass(aggregate["seconds"], successes)
    return {
        "n": n,
        "successes": successes,
        "pass_rate": successes / n,
        "cost_per_verified_fix": cost,
        "cost_per_verified_fix_reason": cost_reason,
        "worker_cost_per_verified_fix": worker_cost,
        "worker_cost_per_verified_fix_reason": worker_reason,
        "seconds_per_fix": seconds,
        "seconds_per_fix_reason": seconds_reason,
        "mean_input": aggregate["input"] / n
        if aggregate["input"] is not None
        else None,
        "mean_output": aggregate["output"] / n
        if aggregate["output"] is not None
        else None,
        "mean_tools": aggregate["tools"] / n,
    }


def _quantile(sorted_values, probability):
    position = (len(sorted_values) - 1) * probability
    low = math.floor(position)
    high = math.ceil(position)
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (
        position - low
    )


def _ci95(values):
    if not values:
        return None
    ordered = sorted(values)
    return [_quantile(ordered, 0.025), _quantile(ordered, 0.975)]


def _permutation_p(issue_stats, left, right, draws, rng):
    cost_left = [issue[left]["cost"] for issue in issue_stats]
    cost_right = [issue[right]["cost"] for issue in issue_stats]
    pass_left = [issue[left]["successes"] for issue in issue_stats]
    pass_right = [issue[right]["successes"] for issue in issue_stats]
    total_cost_left = sum(cost_left)
    total_cost_right = sum(cost_right)
    total_pass_left = sum(pass_left)
    total_pass_right = sum(pass_right)
    total_cost = total_cost_left + total_cost_right
    total_pass = total_pass_left + total_pass_right
    observed = abs(
        total_cost_right * total_pass_left - total_cost_left * total_pass_right
    )
    tolerance = 1e-12 * max(observed, total_cost * total_pass, 1e-300)
    extreme = 0
    bit = rng.getrandbits
    for _ in range(draws):
        sampled_cost_right = 0.0
        sampled_pass_right = 0
        for index in range(len(issue_stats)):
            if bit(1):  # swap arms for this whole issue
                sampled_cost_right += cost_left[index]
                sampled_pass_right += pass_left[index]
            else:
                sampled_cost_right += cost_right[index]
                sampled_pass_right += pass_right[index]
        sampled_cost_left = total_cost - sampled_cost_right
        sampled_pass_left = total_pass - sampled_pass_right
        statistic = abs(
            sampled_cost_right * sampled_pass_left
            - sampled_cost_left * sampled_pass_right
        )
        if statistic >= observed - tolerance:
            extreme += 1
    return (extreme + 1) / (draws + 1)


def _holm(raw_p_values):
    """Holm step-down over the three-contrast family, preserving nulls."""
    family_size = len(raw_p_values)
    ordered = sorted(
        ((index, p) for index, p in enumerate(raw_p_values) if p is not None),
        key=lambda item: (item[1], item[0]),
    )
    adjusted = [None] * family_size
    running = 0.0
    for rank, (index, raw) in enumerate(ordered):
        step = min(1.0, raw * (family_size - rank))
        running = max(running, step)
        adjusted[index] = running
    return adjusted


def summarize(rows, draws=10000, seed=1214):
    """Summarize a complete paired design; return a JSON-serializable dict."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a nonempty list of dicts")
    if not _is_int(draws) or draws < 1:
        raise ValueError("draws must be a positive integer")
    if not _is_int(seed):
        raise ValueError("seed must be an integer")

    cells = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("each row must be a dict")
        missing_keys = REQUIRED_KEYS.difference(row)
        if missing_keys:
            raise ValueError(f"row missing keys: {sorted(missing_keys)}")
        task = row["task"]
        if not isinstance(task, str) or not task.strip():
            raise ValueError("task must be a nonempty string")
        repeat = row["repeat"]
        if not _is_int(repeat) or repeat < 1:
            raise ValueError("repeat must be an integer >= 1")
        arm = row["arm"]
        if arm not in ARMS:
            raise ValueError(f"arm must be one of {ARMS}")
        if not isinstance(row["passed"], bool):
            raise ValueError("passed must be a bool")
        usd = _nonneg_float(row["usd"], "usd", nullable=True)
        worker_usd = _nonneg_float(row["worker_usd"], "worker_usd", nullable=True)
        seconds = _nonneg_float(row["seconds"], "seconds")
        tools = _nonneg_int(row["tools"], "tools")
        input_tokens = (
            None
            if row["input"] is None and worker_usd is None
            else _nonneg_int(row["input"], "input")
        )
        output_tokens = (
            None
            if row["output"] is None and worker_usd is None
            else _nonneg_int(row["output"], "output")
        )

        bucket = cells.setdefault((task, repeat), {})
        if arm in bucket:
            raise ValueError(
                f"duplicate trial: task={task!r}, repeat={repeat}, arm={arm}"
            )
        bucket[arm] = {
            "passed": row["passed"],
            "usd": usd,
            "worker_usd": worker_usd,
            "seconds": seconds,
            "tools": tools,
            "input": input_tokens,
            "output": output_tokens,
        }

    tasks = sorted({task for task, _ in cells})
    repeats = max(repeat for _, repeat in cells)
    for task in tasks:
        for repeat in range(1, repeats + 1):
            bucket = cells.get((task, repeat))
            if bucket is None:
                raise ValueError(
                    f"incomplete design: missing task={task!r}, repeat={repeat}"
                )
            missing_arms = [arm for arm in ARMS if arm not in bucket]
            if missing_arms:
                raise ValueError(
                    f"incomplete design: task={task!r}, repeat={repeat}, "
                    f"missing arms={missing_arms}"
                )

    issue_stats = []
    for task in tasks:
        per_arm = {arm: _blank_aggregate() for arm in ARMS}
        for repeat in range(1, repeats + 1):
            bucket = cells[(task, repeat)]
            for arm in ARMS:
                _accumulate(per_arm[arm], bucket[arm])
        issue_stats.append(per_arm)

    arm_totals = {arm: _blank_aggregate() for arm in ARMS}
    for per_arm in issue_stats:
        for arm in ARMS:
            _merge_aggregate(arm_totals[arm], per_arm[arm])
    arms_output = {arm: _arm_summary(arm_totals[arm]) for arm in ARMS}

    contrast_meta = {}
    for left, right in CONTRASTS:
        name = f"{left}->{right}"
        left_total = arm_totals[left]
        right_total = arm_totals[right]
        reasons = []
        if not left_total["cost_known"] or not right_total["cost_known"]:
            reasons.append("missing_price")
        if left_total["successes"] == 0 or right_total["successes"] == 0:
            reasons.append("no_passes")
        if not reasons and left_total["cost"] == 0.0:
            reasons.append("zero_left_cost")
        reason = ";".join(reasons) or None
        estimate = None
        if reason is None:
            left_per_pass = left_total["cost"] / left_total["successes"]
            right_per_pass = right_total["cost"] / right_total["successes"]
            estimate = right_per_pass / left_per_pass - 1.0

        left_pass_right_fail = 0
        right_pass_left_fail = 0
        for task in tasks:
            for repeat in range(1, repeats + 1):
                bucket = cells[(task, repeat)]
                left_passed = bucket[left]["passed"]
                right_passed = bucket[right]["passed"]
                if left_passed and not right_passed:
                    left_pass_right_fail += 1
                elif right_passed and not left_passed:
                    right_pass_left_fail += 1

        contrast_meta[name] = {
            "left": left,
            "right": right,
            "cost_estimate": estimate,
            "cost_reason": reason,
            "pass_difference": (
                right_total["successes"] / right_total["n"]
                - left_total["successes"] / left_total["n"]
            ),
            "discordant": {
                "left_pass_right_fail": left_pass_right_fail,
                "right_pass_left_fail": right_pass_left_fail,
            },
        }

    bootstrap_rng = random.Random(f"{seed}:bootstrap")
    boot_cost = {
        name: [] for name, meta in contrast_meta.items() if meta["cost_reason"] is None
    }
    boot_pass = {name: [] for name in contrast_meta}
    trials_per_arm = len(issue_stats) * repeats
    for _ in range(draws):
        sampled = [
            bootstrap_rng.randrange(len(issue_stats)) for _ in range(len(issue_stats))
        ]
        sampled_cost = {arm: 0.0 for arm in ARMS}
        sampled_pass = {arm: 0 for arm in ARMS}
        for index in sampled:
            per_arm = issue_stats[index]
            for arm in ARMS:
                sampled_cost[arm] += per_arm[arm]["cost"]
                sampled_pass[arm] += per_arm[arm]["successes"]
        for name, meta in contrast_meta.items():
            left, right = meta["left"], meta["right"]
            left_passes = sampled_pass[left]
            right_passes = sampled_pass[right]
            boot_pass[name].append((right_passes - left_passes) / trials_per_arm)
            if name not in boot_cost:
                continue
            left_cost = sampled_cost[left]
            right_cost = sampled_cost[right]
            if left_passes > 0 and right_passes > 0 and left_cost > 0.0:
                ratio = (right_cost / right_passes) / (left_cost / left_passes) - 1.0
                if math.isfinite(ratio):
                    boot_cost[name].append(ratio)

    permutation_rng = random.Random(f"{seed}:permutation")
    contrast_names = list(contrast_meta)
    raw_p_values = []
    for name in contrast_names:
        meta = contrast_meta[name]
        if meta["cost_reason"] is None:
            raw_p_values.append(
                _permutation_p(
                    issue_stats,
                    meta["left"],
                    meta["right"],
                    draws,
                    permutation_rng,
                )
            )
        else:
            raw_p_values.append(None)
    adjusted_p_values = _holm(raw_p_values)

    contrasts_output = {}
    for index, name in enumerate(contrast_names):
        meta = contrast_meta[name]
        available = meta["cost_reason"] is None
        cost_values = boot_cost.get(name, [])
        if available:
            cost_ci = _ci95(cost_values)
            ci_reason = None if cost_ci is not None else "no_valid_bootstrap_draws"
        else:
            cost_ci = None
            ci_reason = meta["cost_reason"]
        contrasts_output[name] = {
            "left": meta["left"],
            "right": meta["right"],
            "cost_per_verified_fix": {
                "ratio_minus_1": meta["cost_estimate"],
                "ci95": cost_ci,
                "p_raw": raw_p_values[index],
                "p_holm": adjusted_p_values[index],
                "reason": meta["cost_reason"],
                "ci_reason": ci_reason,
                "bootstrap_valid_draws": len(cost_values),
            },
            "pass_rate": {
                "difference": meta["pass_difference"],
                "ci95": _ci95(boot_pass[name]),
                "discordant": meta["discordant"],
            },
        }

    return {
        "design": {
            "issues": len(issue_stats),
            "repeats": repeats,
            "trials_per_arm": trials_per_arm,
        },
        "draws": draws,
        "seed": seed,
        "arms": arms_output,
        "contrasts": contrasts_output,
    }
