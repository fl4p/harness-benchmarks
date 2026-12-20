"""Fixed ridge fit. Each issue contributes one row independent of its round count."""

from dataclasses import dataclass
import math
from statistics import fmean, pstdev

from preflight_features import FEATURE_NAMES


def vector(row):
    x = tuple(float(row[k]) for k in FEATURE_NAMES)
    if any(not math.isfinite(v) or v < 0 or not v.is_integer() for v in x):
        raise ValueError("invalid task counts")
    return tuple(map(math.log1p, x))


def solve(a, b):
    # Positive diagonal penalty ensures each pivot is positive even with
    # collinear or constant columns. Only eleven features.
    n = len(b)
    m = [row + [target] for row, target in zip(a, b, strict=True)]
    for j in range(n):
        pivot = m[j][j]
        if pivot <= 0:
            raise ValueError("singular ridge fit")
        m[j] = [x / pivot for x in m[j]]
        for k in range(n):
            if k != j:
                m[k] = [x - m[k][j] * u for x, u in zip(m[k], m[j])]
    return tuple(row[-1] for row in m)


@dataclass(frozen=True)
class Fit:
    center: tuple
    scale: tuple
    weights: tuple
    intercept: float
    threshold: float

    def score(self, row):
        return self.intercept + math.fsum(
            w * (x - mu) / sd
            for w, x, mu, sd in zip(
                self.weights, vector(row), self.center, self.scale, strict=True
            )
        )


def fit(rows, target):
    rows = sorted(rows, key=lambda x: x["task"])
    n = len(rows)
    if n < 2 or len({r["task"] for r in rows}) != n:
        raise ValueError("need unique training issues")
    y = [float(r[target]) for r in rows]
    if not all(-1 <= v <= 1 for v in y):
        raise ValueError("invalid learning target")
    intercept = fmean(y)
    cols = list(zip(*(vector(row) for row in rows)))
    center = tuple(map(fmean, cols))
    scale = tuple(pstdev(c) or 1.0 for c in cols)
    z = [tuple((x - m) / s for x in c) for c, m, s in zip(cols, center, scale)]
    covariance = [
        [
            fmean(x * u for x, u in zip(a, b)) + (0.1 if j == k else 0)
            for k, b in enumerate(z)
        ]
        for j, a in enumerate(z)
    ]
    rhs = [fmean(x * (t - intercept) for x, t in zip(c, y)) for c in z]
    w = solve(covariance, rhs)
    model = Fit(center, scale, w, intercept, 0)
    cutoff = sorted(model.score(row) for row in rows)[math.ceil(2 * n / 3) - 1]
    return Fit(center, scale, w, intercept, cutoff)


def predict(training, examples, holdout=True):
    """Leave a whole repository out of centering, fitting and threshold selection."""
    cache = {}
    out = {}
    for row in examples:
        repo = row["repo"] if holdout else None
        if repo not in cache:
            keep = [r for r in training if r["repo"] != repo]
            cache[repo] = {k: fit(keep, k) for k in ("gain", "difficulty")}
        preds = {}
        for k, model in cache[repo].items():
            score = model.score(row)
            preds.update(
                {
                    k + "_score": score,
                    k + "_cutoff": model.threshold,
                    k + "_arm": "low" if score <= model.threshold else "high",
                }
            )
        if row["task"] in out:
            raise ValueError("duplicate task")
        out[row["task"]] = preds
    return out
