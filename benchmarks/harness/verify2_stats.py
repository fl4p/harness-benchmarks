"""Paired statistics for two policy arms with verified and public outcomes.

API
---
``summarize(rows, baseline, alternative, draws=10000, seed=191230)``

``rows`` is a nonempty list of dicts describing one task/policy outcome each.
The required keys are:

* ``task`` -- nonempty task identifier string;
* ``policy`` -- nonempty policy name string;
* ``verified`` -- bool, whether the final patch passed verification;
* ``accepted`` -- bool, whether the public checks accepted the patch;
* ``observed`` -- optional bool, false for a missing or inconclusive grade;
* ``usd`` -- finite nonnegative model cost;
* ``seconds`` -- finite nonnegative elapsed time;
* ``tools`` -- nonnegative integer tool-call count.

Rows for policies other than ``baseline`` and ``alternative`` are ignored.
For the two selected policies every task must have exactly one row per policy,
with no duplicate ``(task, policy)`` pairs. Missing pairs, duplicates, bad
types, and non-finite or negative metrics raise ``ValueError``. ``baseline``
and ``alternative`` must be distinct nonempty strings. ``draws`` must be a
positive integer and ``seed`` an integer.

The returned JSON-serializable dict contains:

* ``n`` -- number of paired tasks;
* ``arms`` -- per-policy totals keyed by policy name: verified ``passed``
  count and ``pass_rate``, public ``accepted`` count, ``false_accepts``
  (accepted but demonstrably wrong), ``unresolved_accepts`` and
  ``false_accept_fraction_among_accepted`` among resolved acceptances,
  total ``usd`` and ``usd_per_verified_repair`` (all attempts, including
  failures), total ``seconds`` and ``seconds_per_verified_repair``, and total
  and mean ``tools``. Ratios are ``None`` when there are no verified repairs;
* ``comparison.pass_rate`` -- paired verified rate ``baseline``,
  ``alternative``, ``difference`` and ``difference_pp`` (alternative minus
  baseline), ``discordant`` counts (``baseline_only``, ``alternative_only``,
  ``total``), and a two-sided exact sign test on the discordant pairs
  (``sign_test.p_value_two_sided``, 1.0 when there are no discordant pairs);
* ``comparison.usd_per_verified_repair`` and
  ``comparison.seconds_per_verified_repair`` -- each arm's ratio, ``ratio``
  (alternative / baseline), ``relative_change`` (ratio - 1),
  ``pct_change`` (100 * relative_change), 95% task-paired bootstrap
  percentile intervals for both scales, and ``bootstrap_valid_draws`` /
  ``bootstrap_undefined_draws``.

The bootstrap resamples whole tasks with replacement using ``random.Random``
seeded with ``seed``. A draw is undefined when either arm has no verified
repairs, a baseline ratio has zero cost/time per success, or a value is not
finite. Undefined point ratios and intervals are ``None``; undefined draws are
counted explicitly.
"""

from fractions import Fraction
import math
import random


def _fail(message):
    raise ValueError(message)


def _validate_nonneg_number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(f"{label} must be a finite nonnegative number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or value < 0:
        _fail(f"{label} must be a finite nonnegative number")
    return float(value)


def _validate_nonneg_int(value, label):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        _fail(f"{label} must be a nonnegative integer")
    return value


def _validate_bool(value, label):
    if type(value) is not bool:
        _fail(f"{label} must be a bool")
    return value


def _prepare(rows, baseline, alternative):
    if not isinstance(rows, list) or not rows:
        _fail("rows must be a nonempty list of dicts")
    if not isinstance(baseline, str) or not baseline:
        _fail("baseline must be a nonempty string")
    if not isinstance(alternative, str) or not alternative:
        _fail("alternative must be a nonempty string")
    if baseline == alternative:
        _fail("baseline and alternative must be distinct policies")

    selected = {baseline: {}, alternative: {}}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            _fail(f"rows[{index}] must be a dict")
        policy = row.get("policy")
        if not isinstance(policy, str) or not policy:
            _fail(f"rows[{index}][policy] must be a nonempty string")
        if policy not in selected:
            continue
        missing = [
            key
            for key in (
                "task",
                "policy",
                "verified",
                "accepted",
                "usd",
                "seconds",
                "tools",
            )
            if key not in row
        ]
        if missing:
            _fail(f"rows[{index}] missing keys: {missing}")
        task = row["task"]
        if not isinstance(task, str) or not task:
            _fail(f"rows[{index}][task] must be a nonempty string")
        if task in selected[policy]:
            _fail(f"duplicate outcome: policy={policy!r}, task={task!r}")
        observed = _validate_bool(row.get("observed", True), "observed")
        if row["verified"] and not observed:
            _fail("verified without an observed grade")
        selected[policy][task] = {
            "observed": observed,
            "verified": _validate_bool(
                row["verified"], f"rows[{index}][verified]"
            ),
            "accepted": _validate_bool(
                row["accepted"], f"rows[{index}][accepted]"
            ),
            "usd": _validate_nonneg_number(row["usd"], f"rows[{index}][usd]"),
            "seconds": _validate_nonneg_number(
                row["seconds"], f"rows[{index}][seconds]"
            ),
            "tools": _validate_nonneg_int(
                row["tools"], f"rows[{index}][tools]"
            ),
        }

    base_tasks = set(selected[baseline])
    alt_tasks = set(selected[alternative])
    if not base_tasks or not alt_tasks:
        _fail("both policies must have at least one outcome")
    missing_alt = sorted(base_tasks - alt_tasks)
    missing_base = sorted(alt_tasks - base_tasks)
    if missing_alt or missing_base:
        details = []
        if missing_alt:
            details.append(f"missing alternative for {missing_alt[:5]}")
        if missing_base:
            details.append(f"missing baseline for {missing_base[:5]}")
        _fail("incomplete policy pairs: " + "; ".join(details))

    tasks = sorted(base_tasks)
    pairs = [
        (selected[baseline][task], selected[alternative][task])
        for task in tasks
    ]
    return tasks, pairs


def _fsum(values, label):
    try:
        total = math.fsum(values)
    except OverflowError:
        total = math.inf
    if not math.isfinite(total):
        _fail(f"{label} total is not finite")
    return total


def _endpoint(total, passes):
    if passes <= 0:
        return None, "no_verified_repairs"
    value = total / passes
    if not math.isfinite(value):
        return None, "nonfinite_per_verified_repair"
    return value, None


def _relative_change(base, alt):
    if base is None or alt is None:
        return None, None, "undefined_per_verified_repair"
    if base == 0:
        return None, None, "zero_baseline_per_verified_repair"
    ratio = alt / base
    if not math.isfinite(ratio):
        return None, None, "nonfinite_ratio"
    relative = ratio - 1.0
    if not math.isfinite(relative):
        return None, None, "nonfinite_relative_change"
    return ratio, relative, None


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


def _sign_test_p_value(baseline_only, alternative_only):
    discordant = baseline_only + alternative_only
    if discordant == 0:
        return 1.0
    tail = sum(
        math.comb(discordant, i)
        for i in range(min(baseline_only, alternative_only) + 1)
    )
    numerator = min(2 * tail, 1 << discordant)
    return float(Fraction(numerator, 1 << discordant))


def _arm_summary(pairs, side):
    n = len(pairs)
    outcomes = [pair[side] for pair in pairs]
    passed = sum(int(row["verified"]) for row in outcomes)
    accepted = sum(int(row["accepted"]) for row in outcomes)
    unresolved = sum(row["accepted"] and not row["observed"] for row in outcomes)
    false_accepts = sum(
        int(row["accepted"] and row["observed"] and not row["verified"]) for row in outcomes
    )
    usd = _fsum((row["usd"] for row in outcomes), "usd")
    seconds = _fsum((row["seconds"] for row in outcomes), "seconds")
    tools = sum(row["tools"] for row in outcomes)
    usd_per, usd_reason = _endpoint(usd, passed)
    seconds_per, seconds_reason = _endpoint(seconds, passed)
    return {
        "n": n,
        "passed": passed,
        "pass_rate": passed / n,
        "accepted": accepted,
        "unresolved_accepts": unresolved,
        "false_accepts": false_accepts,
        "false_accept_fraction_among_accepted": (
            false_accepts / (accepted - unresolved) if accepted > unresolved else None
        ),
        "usd": usd,
        "usd_per_verified_repair": usd_per,
        "usd_per_verified_repair_reason": usd_reason,
        "seconds": seconds,
        "seconds_per_verified_repair": seconds_per,
        "seconds_per_verified_repair_reason": seconds_reason,
        "tools": tools,
        "mean_tools": tools / n,
    }


def _bootstrap(pairs, draws, seed):
    rng = random.Random(seed)
    task_data = [
        (
            int(base["verified"]),
            base["usd"],
            base["seconds"],
            int(alt["verified"]),
            alt["usd"],
            alt["seconds"],
        )
        for base, alt in pairs
    ]
    n = len(task_data)
    indices = range(n)
    usd_changes = []
    seconds_changes = []
    for _ in range(draws):
        base_passes = 0
        alt_passes = 0
        base_usd = 0.0
        alt_usd = 0.0
        base_seconds = 0.0
        alt_seconds = 0.0
        for index in rng.choices(indices, k=n):
            (
                base_pass,
                base_cost,
                base_time,
                alt_pass,
                alt_cost,
                alt_time,
            ) = task_data[index]
            base_passes += base_pass
            alt_passes += alt_pass
            base_usd += base_cost
            alt_usd += alt_cost
            base_seconds += base_time
            alt_seconds += alt_time

        base_usd_per, _ = _endpoint(base_usd, base_passes)
        alt_usd_per, _ = _endpoint(alt_usd, alt_passes)
        _, change, _ = _relative_change(base_usd_per, alt_usd_per)
        if change is not None:
            usd_changes.append(change)

        base_seconds_per, _ = _endpoint(base_seconds, base_passes)
        alt_seconds_per, _ = _endpoint(alt_seconds, alt_passes)
        _, change, _ = _relative_change(base_seconds_per, alt_seconds_per)
        if change is not None:
            seconds_changes.append(change)

    return usd_changes, seconds_changes


def _ratio_comparison(
    base_endpoint, alt_endpoint, base_reason, alt_reason, changes, draws
):
    ratio, relative, reason = _relative_change(base_endpoint, alt_endpoint)
    if reason is not None:
        if base_reason is not None:
            reason = f"baseline_{base_reason}"
        elif alt_reason is not None:
            reason = f"alternative_{alt_reason}"
    ci = _ci95(changes)
    return {
        "baseline": base_endpoint,
        "alternative": alt_endpoint,
        "ratio": ratio,
        "relative_change": relative,
        "relative_change_ci95": ci,
        "pct_change": 100.0 * relative if relative is not None else None,
        "pct_change_ci95": (
            [100.0 * ci[0], 100.0 * ci[1]] if ci is not None else None
        ),
        "reason": reason,
        "bootstrap_valid_draws": len(changes),
        "bootstrap_undefined_draws": draws - len(changes),
    }


def summarize(rows, baseline, alternative, draws=10000, seed=191230):
    """Summarize matched policy outcomes; see the module docstring for schema."""
    if isinstance(draws, bool) or not isinstance(draws, int) or draws < 1:
        _fail("draws must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        _fail("seed must be an integer")
    tasks, pairs = _prepare(rows, baseline, alternative)

    arms = {
        baseline: _arm_summary(pairs, 0),
        alternative: _arm_summary(pairs, 1),
    }
    n = len(tasks)

    baseline_only = sum(
        int(base["verified"] and not alt["verified"]) for base, alt in pairs
    )
    alternative_only = sum(
        int(alt["verified"] and not base["verified"]) for base, alt in pairs
    )
    discordant = baseline_only + alternative_only
    baseline_rate = arms[baseline]["pass_rate"]
    alternative_rate = arms[alternative]["pass_rate"]

    usd_changes, seconds_changes = _bootstrap(pairs, draws, seed)
    comparison = {
        "pass_rate": {
            "baseline": baseline_rate,
            "alternative": alternative_rate,
            "difference": alternative_rate - baseline_rate,
            "difference_pp": 100.0 * (alternative_rate - baseline_rate),
            "discordant": {
                "baseline_only": baseline_only,
                "alternative_only": alternative_only,
                "total": discordant,
            },
            "sign_test": {
                "alternative_only": alternative_only,
                "baseline_only": baseline_only,
                "discordant": discordant,
                "p_value_two_sided": _sign_test_p_value(
                    baseline_only, alternative_only
                ),
            },
        },
        "usd_per_verified_repair": _ratio_comparison(
            arms[baseline]["usd_per_verified_repair"],
            arms[alternative]["usd_per_verified_repair"],
            arms[baseline]["usd_per_verified_repair_reason"],
            arms[alternative]["usd_per_verified_repair_reason"],
            usd_changes,
            draws,
        ),
        "seconds_per_verified_repair": _ratio_comparison(
            arms[baseline]["seconds_per_verified_repair"],
            arms[alternative]["seconds_per_verified_repair"],
            arms[baseline]["seconds_per_verified_repair_reason"],
            arms[alternative]["seconds_per_verified_repair_reason"],
            seconds_changes,
            draws,
        ),
    }

    return {
        "baseline": baseline,
        "alternative": alternative,
        "n": n,
        "draws": draws,
        "seed": seed,
        "arms": arms,
        "comparison": comparison,
    }
