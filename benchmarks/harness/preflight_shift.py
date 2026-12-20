"""Diagnostic perturbations of the frozen score. No inference and no changes to worker inputs."""

from collections import Counter
import json
from statistics import median
import textwrap

from preflight_data import DATA, PANEL, read_csv, extract, FEATURE_NAMES
from preflight_fit import fit, predict
from preflight_report import historical


def switches(rows, before, after):
    counts = Counter(
        (before[r["task"]]["gain_arm"], after[r["task"]]["gain_arm"]) for r in rows
    )
    return dict(
        n=len(rows),
        to_high=counts["low", "high"],
        to_low=counts["high", "low"],
        same=counts["high", "high"] + counts["low", "low"],
    )


def diagnostics(learn, rows, holdout=True):
    baseline = predict(learn, rows, holdout)
    result = {}
    for feature in FEATURE_NAMES:
        med = {}
        for repo in {r["repo"] for r in rows}:
            med[repo] = round(
                median([r[feature] for r in learn if not holdout or r["repo"] != repo])
            )
        replaced = [r | {feature: med[r["repo"]]} for r in rows]
        result[feature] = switches(rows, baseline, predict(learn, replaced, holdout))
    return result


def wrap(learn, prior):
    import worker_replay as runner

    bodies = {x["task"]: runner.cases.fixture(x["task"]).brief for x in prior}
    base = predict(learn, prior, False)
    out = {}
    for width in (50, 72, 100):
        altered = []
        for x in prior:
            b = bodies[x["task"]]
            after = textwrap.fill(
                b, width=width, break_long_words=False, break_on_hyphens=False
            )
            if b.split() != after.split():
                raise ValueError("changed text")
            altered.append(x | extract(after))
        out[width] = switches(prior, base, predict(learn, altered, False))
    return out


if __name__ == "__main__":
    _, learn = historical(DATA)
    field = read_csv(DATA / "preflight-prior.csv")
    panel = [x for x in read_csv(DATA / PANEL) if not x["exclude"]]
    result = dict(
        brief_wrap=wrap(learn, field),
        history=diagnostics(learn, learn),
        panel=diagnostics(learn, panel),
        field=diagnostics(learn, field, False),
        full_fit=dict(zip(FEATURE_NAMES, fit(learn, "gain").weights)),
    )
    print(json.dumps(result, indent=2))
