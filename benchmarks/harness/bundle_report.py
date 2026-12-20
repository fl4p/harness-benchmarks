"""Reproduce the matched Bash grouping comparisons without private traces."""

import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import re
import statistics

from boundary_report import digest, read, require
import focus_report as prior
from focus_stats import compare
from repair_effort_stats import _percentile_ci
from repair_effort_report import validate_usage

ARMS = ("stock", "multi", "shell")
SEEDS = {"high": 184426, "low": 184427}
EXTRA_SHA = "3fac207970b4ee2f8908e25fd94383641058cbecc6668d0fe3a494415be9f5d7"
SYSTEM = "8ac6b86f7951a2584682d5e9f04642b28bb426cb79befda7e165ecf436bede5c"
COUNTS = ("single_turns", "multi_turns", "extra_calls", "grouped_calls", "unclassified")
EXTRA_METRICS = (
    "requests",
    "tool_bytes",
    "single_turns",
    "multi_turns",
    "grouped_calls",
    "opening_multi",
)


def validate(r):
    for k in (
        *COUNTS,
        "max_calls",
        "opening_calls",
        *(x for x in prior.INTEGERS if x != "files"),
    ):
        r[k] = int(r[k])
        require(r[k] >= 0, "negative count")
    for k in ("seconds", "estimated_usd", "model_s", "gap_s"):
        r[k] = float(r[k])
        require(math.isfinite(r[k]) and r[k] >= 0, "invalid time or cost")
    validate_usage(r)
    r["usd"] = r["estimated_usd"]
    r["uncached"] = r["input"] - r["cached"]
    r["passed"] = prior.boolean(r["passed"])
    r["test_edits"] = prior.boolean(r["test_edits"])
    require(
        not (
            r["passed"]
            and (r["test_edits"] or r["patch"] == hashlib.sha256(b"").hexdigest())
        )
        and 0 < r["first_input"] <= r["peak_input"] <= r["input"]
        and r["model_s"] + r["gap_s"] <= r["seconds"] + 1.001
        and not r["prefix_changes"]
        and max(r["first_three_bytes"], r["repeated_bytes"]) <= r["tool_bytes"]
        and r["large_results"] <= r["tools"],
        "invalid launch",
    )
    cold = json.loads(r["zero_reads"])
    require(
        isinstance(cold, list)
        and all(
            type(n) is int
            and type(size) is int
            and 1 < n <= r["requests"]
            and 0 < size <= r["peak_input"]
            for n, size in cold
        )
        and len({n for n, _ in cold}) == len(cold)
        and sum(s for _, s in cold) <= r["uncached"],
        "cache records",
    )
    r["zero_reads"] = cold
    r["opening_multi"] = int(r["opening_calls"] > 1)
    turns = r["requests"] - 1
    multi = r["multi_turns"]
    maximum = r["max_calls"]
    remaining = multi - r["opening_multi"]
    surplus = r["extra_calls"] - max(0, r["opening_calls"] - 1)
    # Each remaining multi-call turn needs at least one surplus call. If
    # the opener did not attain the maximum, a later turn must reach it.
    peak_extra = max(0, maximum - 2) if maximum > r["opening_calls"] else 0
    require(
        r["single_turns"] + multi == turns
        and turns + r["extra_calls"] == r["tools"]
        and (maximum > 1) == bool(multi)
        and bool(maximum) == bool(turns) == bool(r["opening_calls"])
        and r["opening_calls"] <= maximum <= r["tools"]
        and r["opening_multi"] <= multi
        and int(r["opening_calls"] == 1) <= r["single_turns"]
        and remaining + peak_extra <= surplus <= remaining * (maximum - 1)
        and r["grouped_calls"] + r["unclassified"] <= r["tools"],
        "inconsistent turns",
    )


def load(path):
    meta = read(path.with_suffix(".json"))
    plan = meta["plan"]
    e = plan["effort"]
    require(meta["csv"] == digest(path), "stale CSV")
    require(
        re.fullmatch("[0-9a-f]{64}", meta.get("frozen", ""))
        and plan["hashes"].get("bundle_run.py")
        == digest(Path(__file__).with_name("bundle_run.py"))
        and all(
            meta.get(k) == digest(Path(__file__).with_name(name))
            for k, name in (
                ("grader", "bundle_grade.py"),
                ("base_grader", "focus_grade.py"),
                ("trace", "focus_trace.py"),
                ("turns", "bundle_turns.py"),
            )
        ),
        "missing freeze or changed measurement code",
    )
    require(
        plan["panel"] == e
        and plan["seed"] == SEEDS[e]
        and plan["model"] == "accounts/fireworks/models/deepseek-v4p1-flash-1214"
        and plan["prompt"] == "compact-both"
        and hashlib.sha256(
            json.dumps(plan["extra"], sort_keys=True).encode()
        ).hexdigest()
        == EXTRA_SHA,
        "changed treatments",
    )
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    require(
        Counter(plan["cohorts"].values()) == {"original": 36, "fresh": 16}
        and [[r["task"], r["arm"]] for r in rows] == plan["schedule"]
        and Counter((r["task"], r["arm"]) for r in rows)
        == Counter((t, a) for t in plan["cohorts"] for a in ARMS),
        "incomplete panel",
    )
    for i in range(0, len(rows), 52):
        sweep = rows[i : i + 52]
        require(
            len({r["task"] for r in sweep}) == 52
            and all(
                {r["arm"] for r in sweep[j : j + 3]} == set(ARMS)
                for j in range(0, 51, 3)
            ),
            "unbalanced sweep",
        )
    require(
        len({r["prompt"] for r in rows})
        == len(rows)
        == len({r["run_id"] for r in rows})
        and len({(r["schema"], r["frame"], r["prefix"]) for r in rows}) == 1,
        "reused launch or changed headers",
    )
    for r in rows:
        require(
            r["effort"] == e
            and r["system_sha256"] == SYSTEM
            and r["cohort"] == plan["cohorts"][r["task"]]
            and all(
                r[k]
                for k in (
                    "run_id",
                    "prompt",
                    "schema",
                    "frame",
                    "prefix",
                    "patch",
                    "grade",
                )
            ),
            "wrong worker",
        )
        validate(r)
    return meta, rows


def totals(rows):
    x = prior.totals(rows)
    x.update(
        {
            k: sum(r[k] for r in rows)
            for k in (*COUNTS, "opening_multi", "opening_calls")
        }
    )
    turns = x["multi_turns"] + x["single_turns"]
    later = turns - sum(bool(r["opening_calls"]) for r in rows)
    x.update(
        calls_per_turn=x["tools"] / turns if turns else None,
        multi_share=x["multi_turns"] / turns if turns else None,
        later_multi_share=(x["multi_turns"] - x["opening_multi"]) / later
        if later
        else None,
        output_per_request=x["output"] / x["requests"],
        requests_per_pass=x["requests"] / x["passed"] if x["passed"] else None,
        grouped_share=x["grouped_calls"] / x["tools"] if x["tools"] else None,
    )
    return x


def rates(x, y, draws):
    """Secondary contrasts using the same paired draws as focus_stats.compare."""
    pairs = [
        tuple(r[k] for r in (x[t], y[t]) for k in ("requests", "multi_turns", "passed"))
        for t in sorted(x)
    ]

    def measures(sample):
        ar, am, ap, br, bm, bp = map(sum, zip(*sample))
        n = len(sample)
        share = 100 * (bm / (br - n) - am / (ar - n)) if min(ar, br) > n else None
        per_pass = (br * ap) / (ar * bp) if ap and bp else None
        return share, per_pass

    rng = random.Random(1218)
    n = len(pairs)
    simulations = [
        measures([pairs[rng.randrange(n)] for _ in pairs]) for _ in range(draws)
    ]
    result = {}
    for key, point, values in zip(
        ("multi_share_delta_pp", "requests_per_pass_ratio"),
        measures(pairs),
        zip(*simulations),
    ):
        valid = [v for v in values if v is not None]
        result[key] = dict(
            estimate=point, ci=_percentile_ci(valid), undefined=draws - len(valid)
        )
    return result


def contrast(rows, a, b, draws):
    result = compare(rows, a, b, draws=draws, extra=EXTRA_METRICS)
    x, y = [{r["task"]: r for r in rows if r["arm"] == arm} for arm in (a, b)]
    result.update(rates(x, y, draws))
    # Descriptive checks on outlier influence. Always remove the whole pair.
    ordered = sorted(x, key=lambda t: (-(x[t]["usd"] + y[t]["usd"]), t))

    def reduced(kept):
        ax, bx = sum(x[t]["passed"] for t in kept), sum(y[t]["passed"] for t in kept)
        ratio = sum(y[t]["usd"] for t in kept) / sum(x[t]["usd"] for t in kept)
        return dict(
            spend=ratio,
            cost_per_pass=ratio * ax / bx if ax and bx else None,
            requests=sum(y[t]["requests"] for t in kept)
            / sum(x[t]["requests"] for t in kept),
        )

    leave_one = [reduced([t for t in ordered if t != skip]) for skip in ordered]
    result["leave_one_out"] = {}
    for k in leave_one[0]:
        values = [r[k] for r in leave_one]
        result["leave_one_out"][k] = (
            None if None in values else [min(values), max(values)]
        )
    result["omit_three_costliest"] = dict(omitted=ordered[:3], **reduced(ordered[3:]))
    result["changed"] = {
        t: ("win" if y[t]["passed"] else "loss")
        for t in sorted(x)
        if x[t]["passed"] != y[t]["passed"]
    }
    result["fewer_requests"] = sum(y[t]["requests"] < x[t]["requests"] for t in x)
    result["cheaper"] = sum(y[t]["usd"] < x[t]["usd"] for t in x)
    result["faster"] = sum(y[t]["seconds"] < x[t]["seconds"] for t in x)
    result["median_paired_request_delta"] = statistics.median(
        y[t]["requests"] - x[t]["requests"] for t in x
    )
    return result


def analyze(rows, draws):
    result = dict(
        totals={arm: totals([r for r in rows if r["arm"] == arm]) for arm in ARMS}
    )
    for a, b in (("stock", "multi"), ("stock", "shell"), ("multi", "shell")):
        result[f"{b}_vs_{a}"] = contrast(rows, a, b, draws)
    subsets = {k: [r for r in rows if r["cohort"] == k] for k in ("original", "fresh")}
    for repo in sorted({r["task"].split("__")[0] for r in rows}):
        subsets["omit_" + repo] = [r for r in rows if r["task"].split("__")[0] != repo]
    result["sensitivity"] = {
        s: {a: totals([r for r in subset if r["arm"] == a]) for a in ARMS}
        for s, subset in subsets.items()
    }
    return result


def effort_difference(panels, arm, draws):
    """Exploratory change in relative cost, pairing all four attempts by issue."""
    groups = [
        {r["task"]: r for r in panels[effort] if r["arm"] == a}
        for effort in ("high", "low")
        for a in ("stock", arm)
    ]
    require(all(g.keys() == groups[0].keys() for g in groups), "different effort pairs")
    values = [
        tuple(v for group in groups for v in (group[t]["usd"], group[t]["passed"]))
        for t in sorted(groups[0])
    ]

    def delta(sample):
        a, pa, b, pb, c, pc, d, pd = map(sum, zip(*sample))
        if not min(pa, pb, pc, pd):
            return None
        # Low minus high, each relative to its own stock cost per pass.
        return 100 * (d * pc / (c * pd) - b * pa / (a * pb))

    rng = random.Random(1218)
    simulations = [
        delta([values[rng.randrange(len(values))] for _ in values])
        for _ in range(draws)
    ]
    valid = [v for v in simulations if v is not None]
    return dict(
        estimate=delta(values), ci=_percentile_ci(valid), undefined=draws - len(valid)
    )


def report(paths, draws=5000):
    panels = {}
    seen = set()
    common = None
    for path in paths:
        meta, rows = load(path)
        plan = meta["plan"]
        e = plan["effort"]
        shared = (
            {k: plan[k] for k in ("cohorts", "hashes", "controls", "timeout")},
            {k: meta[k] for k in ("grader", "base_grader", "trace", "turns")},
            {
                (r["task"], r["arm"]): (r["prompt"], r["prefix"], r["schema"])
                for r in rows
            },
        )
        if common is None:
            common = shared
        require(
            shared == common
            and e not in panels
            and not seen.intersection(r["run_id"] for r in rows),
            "mismatched panels",
        )
        seen.update(r["run_id"] for r in rows)
        panels[e] = rows
    require(panels, "no input tables")
    result = {e: analyze(rows, draws) for e, rows in panels.items()}
    if "low" in panels and "high" in panels:
        result["low"]["cost_change_minus_high_pp"] = {
            arm: effort_difference(panels, arm, draws) for arm in ("multi", "shell")
        }
    return result


def tables():
    return [prior.DATA / f"bundle-{e}.csv" for e in SEEDS]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tables", nargs="*", type=Path)
    args = p.parse_args()
    print(json.dumps(report(args.tables or tables()), indent=2, allow_nan=False))
