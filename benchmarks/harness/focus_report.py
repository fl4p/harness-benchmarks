"""Recompute the paired FreeHand prompt study from compact, local exports."""

import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics

from boundary_report import digest, read, require, USAGE
from repair_effort_report import validate_usage
from focus_stats import compare, factor

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"
# Freeze focus_run.EXTRA without importing the live worker dependencies.
EXTRA_SHA = "aa32fcccc2cd406c7c2f41b291da87b20664fb85a9fce8c9336673aa8dd57e37"
ARMS = {
    "high": ("stock", "read", "decide", "both"),
    "low": ("stock", "both"),
    "split": ("read", "decide"),
}
VOLUME = ("first_three_bytes", "tool_bytes", "requests", "large_results")
INTEGERS = (
    *USAGE,
    "files",
    "metered",
    "web_calls",
    "first_input",
    "prefix_changes",
    "peak_input",
    "first_three_bytes",
    "tool_bytes",
    "large_results",
    "repeated_bytes",
)
METRICS = (
    *USAGE,
    "uncached",
    "usd",
    "seconds",
    "model_s",
    "gap_s",
    "first_three_bytes",
    "tool_bytes",
    "large_results",
    "repeated_bytes",
)


def boolean(x):
    require(x in ("True", "False"), "missing or invalid label")
    return x == "True"


def load(path):
    meta = read(path.with_suffix(".json"))
    plan = meta["plan"]
    panel = plan["panel"]
    arms = ARMS[panel]
    require(
        plan["model"] == "accounts/fireworks/models/deepseek-v4p1-flash-1214"
        and plan["prompt"] == "compact-both"
        and hashlib.sha256(
            json.dumps(plan["extra"], sort_keys=True).encode()
        ).hexdigest()
        == EXTRA_SHA,
        "unexpected worker",
    )
    require(digest(path) == meta["csv"], "changed table")
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    require(
        Counter(plan["cohorts"].values()) == {"original": 36, "fresh": 16}
        and [[r["task"], r["arm"]] for r in rows] == plan["schedule"]
        and Counter((r["task"], r["arm"]) for r in rows)
        == Counter((t, a) for t in plan["cohorts"] for a in arms),
        "missing or duplicate pairs",
    )
    require(
        len({r["run_id"] for r in rows}) == len(rows)
        and len({r["prompt"] for r in rows}) == len(rows)
        and len({r["system_sha256"] for r in rows})
        == len({r["prefix"] for r in rows})
        == 1,
        "reused run or inconsistent prompt",
    )
    for r in rows:
        require(
            r["cohort"] == plan["cohorts"][r["task"]]
            and r["run_id"]
            and r["effort"] == plan["effort"] == ("high" if panel == "high" else "low")
            and all(
                r[k] for k in ("grade", "patch", "prompt", "system_sha256", "prefix")
            ),
            "launch mismatch",
        )
        for k in INTEGERS:
            r[k] = int(r[k])
            require(r[k] >= 0, "negative count")
        for k in ("seconds", "estimated_usd", "model_s", "gap_s"):
            r[k] = float(r[k])
            require(math.isfinite(r[k]) and r[k] >= 0, "invalid time or cost")
        r["passed"] = boolean(r["passed"])
        r["test_edits"] = boolean(r["test_edits"])
        require(
            not (r["passed"] and r["test_edits"])
            and 0 < r["first_input"] <= r["input"]
            and r["model_s"] + r["gap_s"] <= r["seconds"] + 1.001
            and max(r["repeated_bytes"], r["first_three_bytes"]) <= r["tool_bytes"]
            and r["large_results"] <= r["tools"],
            "invalid result",
        )
        r["uncached"] = r["input"] - r["cached"]
        r["usd"] = r["estimated_usd"]
        validate_usage(r)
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
            and sum(size for _, size in cold) <= r["uncached"]
            and r["first_input"] <= r["peak_input"] <= r["input"]
            and r["prefix_changes"] <= r["requests"],
            "inconsistent cache record",
        )
        r["zero_reads"] = cold
    return panel, rows


def totals(rows):
    x = {
        k: math.fsum(r[k] for r in rows)
        if k in ("seconds", "model_s", "gap_s", "usd")
        else sum(r[k] for r in rows)
        for k in METRICS
    }
    n = sum(r["passed"] for r in rows)
    return dict(
        n=len(rows),
        passed=n,
        **x,
        prefix_changes=sum(r["prefix_changes"] for r in rows),
        zero_reads=sum(len(r["zero_reads"]) for r in rows),
        zero_input=sum(size for r in rows for _, size in r["zero_reads"]),
        spend={
            "uncached": x["uncached"] * 0.15 / 1e6,
            "cached": x["cached"] * 0.003 / 1e6,
            "reasoning": x["reasoning"] * 0.60 / 1e6,
            "other_output": (x["output"] - x["reasoning"]) * 0.60 / 1e6,
        },
        usd_per_pass=x["usd"] / n if n else None,
        seconds_per_pass=x["seconds"] / n if n else None,
        median_seconds=statistics.median(r["seconds"] for r in rows),
        median_tool_bytes=statistics.median(r["tool_bytes"] for r in rows),
        cache_share=x["cached"] / x["input"] if x["input"] else None,
    )


def contrast(rows, a, b, draws, include_pairs=False):
    stats = compare(rows, a, b, draws=draws, extra=VOLUME)
    left = {r["task"]: r for r in rows if r["arm"] == a}
    right = {r["task"]: r for r in rows if r["arm"] == b}
    stats["changed"] = {
        t: ("win" if right[t]["passed"] else "loss")
        for t in sorted(left)
        if left[t]["passed"] != right[t]["passed"]
    }
    stats["cheaper"] = sum(right[t]["usd"] < left[t]["usd"] for t in left)
    stats["faster"] = sum(right[t]["seconds"] < left[t]["seconds"] for t in left)
    if include_pairs:
        stats["pairs"] = {
            t: dict(
                cost_ratio=right[t]["usd"] / left[t]["usd"],
                time_ratio=right[t]["seconds"] / left[t]["seconds"],
                stock_pass=left[t]["passed"],
                both_pass=right[t]["passed"],
            )
            for t in sorted(left)
        }
    stats["median_paired_ratio"] = {
        k: statistics.median(right[t][k] / left[t][k] for t in left)
        for k in ("usd", "seconds")
    }
    stats["same_patch"] = sum(right[t]["patch"] == left[t]["patch"] for t in left)
    # Post-hoc sensitivity to the largest uncached attempt on either side.
    peak = max(
        sorted(left), key=lambda t: max(left[t]["uncached"], right[t]["uncached"])
    )
    stats["omit_peak"] = dict(
        task=peak,
        **{
            k: sum(right[t][k] for t in right if t != peak)
            / sum(left[t][k] for t in left if t != peak)
            for k in ("uncached", "usd")
            if sum(left[t][k] for t in left if t != peak)
        },
    )
    return stats


def analyze(rows, draws=5000):
    arms = list(dict.fromkeys(r["arm"] for r in rows))
    result = dict(
        totals={a: totals([r for r in rows if r["arm"] == a]) for a in sorted(arms)}
    )
    if {"stock", "both"} <= set(arms):
        result["vs_stock"] = {
            b: contrast(rows, "stock", b, draws, include_pairs=b == "both")
            for b in sorted(arms)
            if b != "stock"
        }
        subsets = {
            k: [r for r in rows if r["cohort"] == k] for k in ("original", "fresh")
        }
        for repo in sorted({r["task"].split("__")[0] for r in rows}):
            subsets["omit_" + repo] = [
                r for r in rows if r["task"].split("__")[0] != repo
            ]
        result["sensitivity"] = {
            s: contrast(part, "stock", "both", 1) for s, part in subsets.items()
        }
        for s in result["sensitivity"].values():
            # These are descriptive estimates, without resampling intervals.
            s.pop("delta_pp_ci")
            s["ratios"] = {k: v["ratio"] for k, v in s["ratios"].items()}
    if set(arms) == set(ARMS["high"]):
        result["incremental"] = {
            a: contrast(rows, a, "both", draws) for a in ("read", "decide")
        }
        result["factors"] = {
            a: factor(rows, a, draws=draws, extra=VOLUME) for a in ("read", "decide")
        }
    return result


def report(paths, draws=5000):
    runs = set()
    panels = {}
    prompts = {}
    shared = None
    for path in paths:
        panel, rows = load(path)
        meta = read(path.with_suffix(".json"))
        common = {
            k: v
            for k, v in meta["plan"].items()
            if k not in ("panel", "effort", "schedule")
        }
        common.update({k: meta[k] for k in ("grader", "trace")})
        if shared is None:
            shared = common
        require(shared == common, "different experiment inputs")
        for r in rows:
            key = (r["task"], r["arm"])
            require(
                prompts.setdefault(key, r["prompt"]) == r["prompt"],
                "different issue prompts",
            )
        require(
            panel not in panels and not runs.intersection(r["run_id"] for r in rows),
            "duplicate panel or reused attempt",
        )
        panels[panel] = rows
        runs.update(r["run_id"] for r in rows)
    all_rows = [r for rows in panels.values() for r in rows]
    require(
        len({r["system_sha256"] for r in all_rows}) == 1
        and len({r["prefix"] for r in all_rows}) == 1
        and len(set(prompts.values())) == len(prompts),
        "prompt drift across panels",
    )
    if len(panels) > 1:
        tasks = [{r["task"]: r["cohort"] for r in rows} for rows in panels.values()]
        require(all(t == tasks[0] for t in tasks), "different issues")
    if "split" in panels and "low" in panels:
        panels["low"] += panels.pop("split")
    return {p: analyze(rows, draws) for p, rows in panels.items()}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tables", nargs="*", type=Path)
    args = p.parse_args()
    default = [DATA / f"focus-{panel}.csv" for panel in ARMS]
    paths = args.tables or [f for f in default if f.exists()]
    require(bool(paths), "supply at least one panel")
    print(json.dumps(report(paths), indent=2, allow_nan=False))
