"""Pure paired analysis of baseline/standard/boundary repair policies."""

import math
import random
import statistics

POLICIES = ("baseline", "standard", "boundary")
COHORTS = ("original", "fresh")
FIELDS = ("task", "cohort", "policy", "passed", "initial", "decision", "usd", "seconds")
COMPARISONS = (
    ("standard_vs_baseline", "standard", "baseline"),
    ("boundary_vs_baseline", "boundary", "baseline"),
    ("boundary_vs_standard", "boundary", "standard"),
)


def _nonneg(value, label):
    if type(value) is bool or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite number >= 0")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or value < 0:
        raise ValueError(f"{label} must be a finite number >= 0")
    return value


def _total(values, label):
    try:
        total = math.fsum(values)
    except OverflowError:
        total = math.inf
    if not math.isfinite(total):
        raise ValueError(f"{label} total must be finite")
    return total


def _prepare(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a nonempty list")
    cells = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"row {i} must be a dict")
        missing = [field for field in FIELDS if field not in row]
        if missing:
            raise ValueError(f"row {i} missing fields {missing}")
        task, cohort, policy = row["task"], row["cohort"], row["policy"]
        if not isinstance(task, str) or not task:
            raise ValueError(f"row {i} task must be a nonempty string")
        if cohort not in COHORTS:
            raise ValueError(f"row {i} invalid cohort {cohort!r}")
        if policy not in POLICIES:
            raise ValueError(f"row {i} invalid policy {policy!r}")
        if type(row["passed"]) is not bool or type(row["initial"]) is not bool:
            raise ValueError(f"row {i} passed/initial must be bool")
        decision = row["decision"]
        if policy == "baseline":
            if decision != "none":
                raise ValueError(f"row {i} baseline decision must be 'none'")
        elif decision not in ("flag", "unknown", "clear"):
            raise ValueError(f"row {i} invalid decision {decision!r}")
        if row["passed"] != row["initial"] and decision != "flag":
            raise ValueError(f"row {i} revision without flag")
        key = (task, policy)
        if key in cells:
            raise ValueError(f"duplicate task/policy pair {key!r}")
        cells[key] = {
            "cohort": cohort,
            "passed": row["passed"],
            "initial": row["initial"],
            "decision": decision,
            "usd": _nonneg(row["usd"], f"row {i} usd"),
            "seconds": _nonneg(row["seconds"], f"row {i} seconds"),
        }
    tasks = sorted({task for task, _ in cells})
    for task in tasks:
        for policy in POLICIES:
            if (task, policy) not in cells:
                raise ValueError(f"missing policy {policy!r} for task {task!r}")
        base = cells[(task, "baseline")]
        for policy in POLICIES:
            row = cells[(task, policy)]
            if row["cohort"] != base["cohort"]:
                raise ValueError(f"mismatched cohort for task {task!r}")
            if row["initial"] != base["initial"]:
                raise ValueError(f"mismatched initial truth for task {task!r}")
    return tasks, cells


def _policy_totals(tasks, cells, policy):
    rows = [cells[(task, policy)] for task in tasks]
    passed = sum(row["passed"] for row in rows)
    usd = _total((row["usd"] for row in rows), f"{policy} usd")
    return {
        "n": len(rows),
        "initial_passed": sum(row["initial"] for row in rows),
        "passed": passed,
        "recovered": sum(not row["initial"] and row["passed"] for row in rows),
        "regressed": sum(row["initial"] and not row["passed"] for row in rows),
        "flags": sum(row["decision"] == "flag" for row in rows),
        "flagged_good": sum(
            row["decision"] == "flag" and row["initial"] for row in rows
        ),
        "flagged_bad": sum(
            row["decision"] == "flag" and not row["initial"] for row in rows
        ),
        "unknown": sum(row["decision"] == "unknown" for row in rows),
        "usd": usd,
        "usd_per_pass": usd / passed if passed else None,
        "median_s": statistics.median(row["seconds"] for row in rows),
    }


def _sign_test_p(wins, losses):
    trials = wins + losses
    if not trials:
        return 1.0
    tail = sum(math.comb(trials, k) for k in range(min(wins, losses) + 1))
    return min(1.0, 2 * tail / (1 << trials))


def _ci(values):
    if not values:
        return None
    ordered = sorted(values)

    def quantile(p):
        if len(ordered) == 1:
            return float(ordered[0])
        pos = (len(ordered) - 1) * p
        lo, hi = math.floor(pos), math.ceil(pos)
        return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)

    return [float(quantile(0.025)), float(quantile(0.975))]


def summarize(rows, draws=10000, seed=1812):
    """Validate paired rows; return per-policy totals and paired comparisons."""
    if type(draws) is not int or draws < 1:
        raise ValueError("draws must be a positive int")
    if type(seed) is not int:
        raise ValueError("seed must be an int")
    tasks, cells = _prepare(rows)
    totals = {policy: _policy_totals(tasks, cells, policy) for policy in POLICIES}
    index = {policy: i for i, policy in enumerate(POLICIES)}
    outcomes = [tuple(cells[(task, p)]["passed"] for p in POLICIES) for task in tasks]
    task_deltas = [
        tuple(o[index[c]] - o[index[r]] for _, c, r in COMPARISONS) for o in outcomes
    ]
    n, rng = len(tasks), random.Random(seed)
    boot = {name: [] for name, _, _ in COMPARISONS}
    for _ in range(draws):
        sums = [0, 0, 0]
        for picked in rng.choices(range(n), k=n):
            delta = task_deltas[picked]
            sums = [sums[j] + delta[j] for j in range(3)]
        for (name, _, _), total in zip(COMPARISONS, sums):
            boot[name].append(total / n)
    comparisons = {}
    for j, (name, candidate, reference) in enumerate(COMPARISONS):
        wins = sum(delta[j] > 0 for delta in task_deltas)
        losses = sum(delta[j] < 0 for delta in task_deltas)
        comparisons[name] = {
            "wins": wins,
            "losses": losses,
            "ties": n - wins - losses,
            "sign_test_p": _sign_test_p(wins, losses),
            "success_rate_diff": (
                totals[candidate]["passed"] - totals[reference]["passed"]
            )
            / n,
            "success_rate_diff_ci95": _ci(boot[name]),
        }
    return {"policies": totals, "comparisons": comparisons}
