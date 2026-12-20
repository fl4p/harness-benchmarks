"""Illustrative replication sizes for the benefit policy, conditional on pilot effects.

This is not another evaluation or a way to change the decision thresholds.
"""

from functools import cache
import json
import math
from statistics import NormalDist, fmean, stdev

import preflight_data as data
from preflight_export import FRESH
from preflight_interruptions import LEDGER, check
from preflight_report import first_pass


def probability(n, p):
    """Successive binomial masses through the low-probability right tail."""
    mass = (1 - p) ** n
    data.require(mass > 0, "probability outside design range")
    yield mass
    for i in range(1, n + 1):
        mass *= (n + 1 - i) * p / (i * (1 - p))
        yield mass


@cache
def limit(k, n, upper):
    """Invert the binomial CDF near the observed rare discordance rates."""
    if not upper and k == 0:
        return 0.0
    left, right = 0.0, 0.5
    for _ in range(55):
        p = (left + right) / 2
        pmf = probability(n, p)
        cdf = math.fsum(next(pmf) for _ in range(k + int(upper)))
        if cdf > (0.025 if upper else 0.975):
            left = p
        else:
            right = p
    data.require(right < 0.5, "limit outside design range")
    return left if not upper else right


def quality(n, win, loss):
    """Chance of clearing the conservative quality gate under fixed assumed rates."""
    data.require(
        0 < win and 0 < loss and win + loss < 0.08 and 120 <= n <= 1000,
        "outside planning grid",
    )
    acc = covered = 0.0
    for total, mass in enumerate(probability(n, win + loss)):
        covered += mass
        q = win / (win + loss)
        acc += mass * math.fsum(
            x
            for k, x in enumerate(probability(total, q))
            if limit(k, n, False) - limit(total - k, n, True) > -0.03
        )
        if covered > 1 - 1e-12:
            break
    data.require(abs(covered - 1) < 1e-11, "incomplete discordance distribution")
    return acc


def cost(clean):
    """Paired delta method for log relative spend per verified repair."""
    values = []
    for r in clean:
        a = r["gain_arm"]
        values.append(
            [float(r[k + "_" + f]) for k in (a, "high") for f in ("usd", "passed")]
        )
    avg = list(map(fmean, zip(*values)))
    data.require(min(avg) > 0, "undefined cost ratio")
    relative = avg[0] * avg[3] / avg[1] / avg[2]
    sd = stdev(
        math.fsum(v * s / m for v, s, m in zip(x, (1, -1, -1, 1), avg)) for x in values
    )
    # Model independent task pairs with the pilot's paired log-ratio variance.
    z = NormalDist().inv_cdf(0.975) + NormalDist().inv_cdf(0.80)
    return dict(
        pilot_ratio=relative,
        sd=sd,
        required_pairs_for_80pct=[
            dict(
                price_ratio=r,
                n=math.ceil((sd * z / math.log(0.85 / r)) ** 2)
                if 0 < r < 0.85
                else None,
            )
            for r in (relative, 0.8, 0.75)
        ],
    )


def planning():
    incidents = data.read_csv(data.DATA / LEDGER)
    check(incidents)
    first, clean = first_pass(data.read_csv(data.DATA / FRESH), incidents)
    data.require(len(first) == 236 and len(clean) == 231, "unexpected pilot")
    effects = [int(x[x["gain_arm"] + "_passed"]) - int(x["high_passed"]) for x in first]
    rates = [effects.count(i) / len(effects) for i in (1, -1)]
    return dict(
        first_pass_rates=rates,
        quality_only={n: quality(n, *rates) for n in (236, 472, 708, 944)},
        cost_only=cost(clean),
    )


if __name__ == "__main__":
    print(json.dumps(planning(), indent=2, allow_nan=False))
