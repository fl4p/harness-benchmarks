"""Paired statistics for focus benchmark comparisons.

Each row is one launch.  Arm ``b`` is compared with arm ``a`` on the tasks
present in both arms; launches for other arms are ignored.  Ratios are
``b / a`` totals, or ``b / a`` totals per pass for ``usd_per_pass`` and
``seconds_per_pass``.  Bootstrap resampling is paired over tasks.
"""

import random

from repair_effort_stats import (
    _finite_positive_float,
    _percentile_ci,
    _ratio_or_none,
    exact_p,
)

_INT_FIELDS = ("tools", "output", "reasoning", "uncached")


def _nonneg_int(value, label: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{label} must be an int")
    if value < 0:
        raise ValueError(f"{label} must be non-negative")
    return value


def _per_pass_ratio(total_a, passes_a, total_b, passes_b):
    if passes_a == 0 or passes_b == 0:
        return None
    per_a = _ratio_or_none(total_a, float(passes_a))
    per_b = _ratio_or_none(total_b, float(passes_b))
    if per_a is None or per_b is None or per_a == 0.0:
        return None
    return _ratio_or_none(per_b, per_a)


def _prepare(rows, a: str, b: str, counts):
    if not isinstance(a, str) or not isinstance(b, str):
        raise TypeError("a and b must be strings")
    if not a.strip() or not b.strip():
        raise ValueError("a and b must be nonempty")
    if a == b:
        raise ValueError("a and b must be distinct arms")
    if not isinstance(rows, list):
        raise TypeError("rows must be a list of dict records")

    arms = {a: {}, b: {}}
    required = ("task", "passed", "usd", "seconds") + counts
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TypeError(f"rows[{index}] must be a dict")
        if "arm" not in row:
            raise ValueError(f"rows[{index}] is missing 'arm'")
        arm = row["arm"]
        if not isinstance(arm, str):
            raise TypeError(f"rows[{index}][arm] must be a str")
        if arm not in arms:
            continue
        for field in required:
            if field not in row:
                raise ValueError(f"rows[{index}] is missing {field!r}")
        task = row["task"]
        if not isinstance(task, str):
            raise TypeError(f"rows[{index}][task] must be a str")
        if not task.strip():
            raise ValueError(f"rows[{index}][task] must be nonempty")
        passed = row["passed"]
        if type(passed) is not bool:
            raise TypeError(f"rows[{index}][passed] must be a bool")
        usd = _finite_positive_float(row["usd"], f"rows[{index}][usd]")
        seconds = _finite_positive_float(row["seconds"], f"rows[{index}][seconds]")
        amounts = tuple(
            _nonneg_int(row[field], f"rows[{index}][{field}]") for field in counts
        )
        by_task = arms[arm]
        if task in by_task:
            raise ValueError(f"{arm} contains duplicate task {task!r}")
        by_task[task] = (passed, usd, seconds) + amounts

    a_map, b_map = arms[a], arms[b]
    if set(a_map) != set(b_map):
        raise ValueError("a and b must contain the same paired tasks")
    if len(a_map) < 2:
        raise ValueError("at least two paired tasks are required")

    return [(a_map[task], b_map[task], task) for task in sorted(a_map)]


def _resample(pairs, counts, draws, seed, per_issue):
    """Resample issues, preserving all launches for the selected issue together."""
    if type(draws) is not int or type(seed) is not int:
        raise TypeError("draws and seed must be integers")
    if draws < 1:
        raise ValueError("draws must be at least 1")
    n = len(pairs)
    fields = ("usd", "seconds") + counts

    def metrics(sample):
        a, b = zip(*sample)
        pa, *ta = map(sum, zip(*a))
        pb, *tb = map(sum, zip(*b))
        out = {k: _ratio_or_none(y, x) for k, x, y in zip(fields, ta, tb)}
        for i, k in enumerate(("usd", "seconds")):
            out[k + "_per_pass"] = _per_pass_ratio(ta[i], pa, tb[i], pb)
        return (pb - pa) / (n * per_issue) * 100, out

    point, ratios = metrics(pairs)
    rng = random.Random(seed)
    values = {k: [] for k in ratios}
    delta = []
    for _ in range(draws):
        diff, draw = metrics([pairs[rng.randrange(n)] for _ in range(n)])
        delta.append(diff)
        for k, r in draw.items():
            if r is not None:
                values[k].append(r)
    return dict(
        n=n,
        delta_pp=point,
        delta_pp_ci=_percentile_ci(delta),
        ratios={
            k: dict(
                ratio=r, ci=_percentile_ci(values[k]), undefined=draws - len(values[k])
            )
            for k, r in ratios.items()
        },
    )


def compare(rows, a, b, draws=5000, seed=1218, extra=()):
    """Compare arm b with arm a on matched issues."""
    counts = _INT_FIELDS + extra
    pairs = [(x, y) for x, y, _ in _prepare(rows, a, b, counts)]
    wins = sum(y[0] and not x[0] for x, y in pairs)
    losses = sum(x[0] and not y[0] for x, y in pairs)
    return dict(
        wins=wins,
        losses=losses,
        p_exact=exact_p(wins, losses),
        **_resample(pairs, counts, draws, seed, 1),
    )


def factor(rows, instruction, draws=5000, seed=1218, extra=()):
    """Compare the two arms with the instruction against the two without it."""
    other = {"read": "decide", "decide": "read"}[instruction]
    counts = _INT_FIELDS + extra
    first = _prepare(rows, "stock", instruction, counts)
    second = _prepare(rows, other, "both", counts)
    if [r[2] for r in first] != [r[2] for r in second]:
        raise ValueError("different issues across instruction pairs")
    pairs = [
        (tuple(map(sum, zip(a, c))), tuple(map(sum, zip(b, d))))
        for (a, b, _), (c, d, _) in zip(first, second)
    ]
    return _resample(pairs, counts, draws, seed, 2)
