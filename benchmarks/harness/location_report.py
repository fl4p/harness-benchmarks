"""Recompute the location study from public exports, without runtime clients."""

import argparse
import csv
import json
import math
from pathlib import Path
import re
import statistics

from boundary_report import digest, read, require
import bundle_report as base
from focus_stats import compare
from location_design import ARMS, EFFORTS, SEED, schedule
from location_stats import summarize

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples/location.csv"
PRIMARY = ["high", "stock", "paths", "usd_per_pass"]


def code(name):
    return digest(Path(__file__).with_name(name + ".py"))


def validated_plan(meta):
    plan = meta["plan"]
    loc = plan["locations"]
    require(
        plan["panel"] == "location"
        and plan["seed"] == SEED
        and plan["primary"] == PRIMARY
        and plan["model"] == "accounts/fireworks/models/deepseek-v4p1-flash-1214"
        and plan["prompt"] == "compact-both"
        and plan["schedule"] == schedule(loc)
        and set(loc) == set(plan["cohorts"]) == set(meta["targets"])
        and all(
            plan["hashes"][n + ".py"] == code(n)
            for n in (
                "location_search",
                "location_prepare",
                "location_design",
                "location_run",
                "bundle_run",
                "focus_run",
                "boundary_grade",
                "boundary_route",
                "repair_effort",
            )
        )
        and all(
            meta[k] == code(n)
            for k, n in dict(
                grader="location_grade",
                wire="bundle_grade",
                base_grader="focus_grade",
                trace="focus_trace",
                turns="bundle_turns",
            ).items()
        )
        and all(
            re.fullmatch("[0-9a-f]{64}", v) for v in (plan["index"], meta["frozen"])
        ),
        "study changed",
    )
    labels = []
    for t, p in loc.items():
        labels.append(dict(task=t, ranked=p["ranked"], target=meta["targets"][t]))
        require(
            len(p["anchors"]) == len(p["ranked"])
            and all(type(n) is int and n > 0 for n in p["anchors"])
            and all(type(p[k]) is int for k in ("search_ms", "cold_ms"))
            and 0 < p["search_ms"] <= p["cold_ms"]
            and set(p["prompts"]) == set(ARMS)
            and len(set(p["prompts"].values())) == (3 if p["ranked"] else 1)
            and re.fullmatch("[0-9a-f]{40}", p["base"])
            and all(
                re.fullmatch("[0-9a-f]{64}", v)
                for v in (p["query"], p["receipt"], *p["prompts"].values())
            ),
            "invalid location",
        )
    return summarize(labels)


def load(path):
    meta = read(path.with_suffix(".json"))
    require(meta["csv"] == digest(path), "damaged table")
    counts = validated_plan(meta)
    plan = meta["plan"]
    loc = plan["locations"]
    headers = {}
    for effort in EFFORTS:
        ref = DATA.with_name(f"bundle-{effort}.csv")
        require(
            digest(ref) == read(ref.with_suffix(".json"))["csv"],
            "changed stock reference",
        )
        with ref.open() as fp:
            baseline = [r for r in csv.DictReader(fp) if r["arm"] == "stock"]
        require(
            len(baseline) == 52
            and {r["task"]: r["prompt"] for r in baseline}
            == {t: p["prompts"]["stock"] for t, p in loc.items()},
            "stock prompt drift",
        )
        # The user wrapper carries the date. Require a common prefix within
        # this panel and compare the date-independent frame to the earlier one.
        headers[effort] = {(r["frame"], r["schema"]) for r in baseline}
        require(len(headers[effort]) == 1, "unstable baseline")
    with path.open() as fp:
        rows = list(csv.DictReader(fp))
    require(
        len({r["run_id"] for r in rows}) == len(rows) == 312
        and len({r["prefix"] for r in rows}) == 1
        and re.fullmatch("[0-9a-f]{64}", rows[0]["prefix"])
        and [[r["task"], r["arm"], r["effort"]] for r in rows] == plan["schedule"],
        "incomplete panel",
    )
    for r in rows:
        t, a, e = r["task"], r["arm"], r["effort"]
        p = loc[t]
        base.validate(r)
        r["started"] = float(r["started"])
        require(
            math.isfinite(r["started"])
            and r["started"] > 0
            and r["cohort"] == plan["cohorts"][t]
            and r["prompt"] == p["prompts"][a]
            and r["system_sha256"] == base.SYSTEM
            and (r["frame"], r["schema"]) in headers[e]
            and re.fullmatch("[a-f0-9]{24}", r["run_id"])
            and all(re.fullmatch("[0-9a-f]{64}", r[k]) for k in ("grade", "patch")),
            "wrong attempt",
        )
        for key in ("first_target", "first_suggestion"):
            r[key] = int(r[key])
            require(0 <= r[key] <= r["tools"], "command position")
        for key in ("edited_target", "edited_suggestion"):
            r[key] = base.prior.boolean(r[key])
        r["hit"] = bool(set(meta["targets"][t]).intersection(p["ranked"]))
        r["client"] = r["seconds"]
        r["cold"] = r["client"] + (p["cold_ms"] / 1000 if a != "stock" else 0)
        r["seconds"] += p["search_ms"] / 1000 if a != "stock" else 0
    return rows, counts


def totals(rows):
    x = base.totals(rows)
    for k in ("client", "cold"):
        x[k] = sum(r[k] for r in rows)
        x[k + "_per_pass"] = x[k] / x["passed"] if x["passed"] else None
    x.update(
        first_input=sum(r["first_input"] for r in rows),
        median_first_input=statistics.median(r["first_input"] for r in rows),
        target_in_three=sum(0 < r["first_target"] <= 3 for r in rows),
        suggestion_in_three=sum(0 < r["first_suggestion"] <= 3 for r in rows),
        edited_target=sum(r["edited_target"] for r in rows),
        edited_suggestion=sum(r["edited_suggestion"] for r in rows),
    )
    return x


def contrast(rows, a, b, draws=5000):
    paired = compare(
        rows,
        a,
        b,
        draws=draws,
        extra=("requests", "tool_bytes", "first_three_bytes", "cached", "first_input"),
    )
    left, right = ({r["task"]: r for r in rows if r["arm"] == arm} for arm in (a, b))

    def sensitivity(tasks):
        x, y = (totals([g[t] for t in tasks]) for g in (left, right))
        return dict(
            n=len(tasks),
            passed=[x["passed"], y["passed"]],
            **{
                k: y[k] / x[k] if x[k] and y[k] is not None else None
                for k in ("usd", "usd_per_pass", "seconds_per_pass", "tools")
            },
        )

    cheaper = {t for t in left if right[t]["usd"] < left[t]["usd"]}
    faster = {t for t in left if right[t]["seconds"] < left[t]["seconds"]}
    paired.update(
        cheaper=len(cheaper),
        faster=len(faster),
        both=len(cheaper & faster),
        earlier=sum(right[t]["started"] < left[t]["started"] for t in left),
        discordant={
            t: "win" if right[t]["passed"] else "loss"
            for t in sorted(left)
            if left[t]["passed"] != right[t]["passed"]
        },
        omit_repo={
            repo: sensitivity(sorted(t for t in left if not t.startswith(repo + "__")))
            for repo in sorted({t.split("__")[0] for t in left})
        },
        omit_issue={t: sensitivity(sorted(left.keys() - {t})) for t in sorted(left)},
    )
    for hit, label in ((True, "hit"), (False, "miss")):
        tasks = sorted(t for t in left if left[t]["hit"] == hit)
        paired[label] = sensitivity(tasks) if tasks else None
    return paired


def summary(rows, counts, draws=5000):
    result = dict(locations=counts, spend=sum(r["usd"] for r in rows))
    for effort in EFFORTS:
        block = [r for r in rows if r["effort"] == effort]
        result[effort] = {a: totals([r for r in block if r["arm"] == a]) for a in ARMS}
        result[effort]["contrasts"] = {
            f"{a}_{b}": contrast(block, a, b, draws)
            for a, b in (("stock", "paths"), ("stock", "lines"), ("paths", "lines"))
        }
    return result


def retry_accounting(rows, receipts):
    """Reconcile the two partial-metering exclusions from the published panel."""
    excluded = {
        "644603cf2aaae480e5ca617e": ("sympy__sympy-21379", "high", 9),
        "5e496cb6580341dee19f3088": ("sympy__sympy-21930", "low", 13),
    }
    require(
        len(receipts) == 2
        and {r["run_id"] for r in receipts} == excluded.keys()
        and not set(excluded).intersection(r["run_id"] for r in rows),
        "wrong excluded runs",
    )
    result = dict(known_usd=sum(r["usd"] for r in rows), missing=0, metered=0)
    for r in receipts:
        task, e, index = excluded[r["run_id"]]
        selected = [x for x in rows if x["effort"] == e]
        paths = totals([x for x in selected if x["arm"] == "paths"])
        stock = totals([x for x in selected if x["arm"] == "stock"])
        (replacement,) = [
            x for x in selected if x["arm"] == "paths" and x["task"] == task
        ]
        i, c, o = (r["metered_" + key] for key in ("input", "cached", "output"))
        known = round(((i - c) * 0.15 + c * 0.003 + o * 0.60) / 1e6, 9)
        require(
            r["task"] == task
            and r["arm"] == "paths"
            and r["effort"] == e
            and r["prompt_sha256"] == replacement["prompt"]
            and r["patch_passed"] is replacement["passed"]
            and r["estimated_usd"] is None
            and 0 <= c <= i
            and o > 0
            and known == r["metered_usd"]
            and r["attempted"] == r["metered"] + 1 >= index
            and len(r["missing"]) == 1
            and r["missing"][0][:2] == [index, "TimeoutError"]
            and 0 < r["missing"][0][2] <= r["client_seconds"]
            and math.isfinite(r["client_seconds"]),
            "partial usage mismatch",
        )
        result["known_usd"] += known
        result["missing"] += 1
        result["metered"] += r["metered"]
        result[e] = dict(
            known_cost_ratio=(paths["usd"] + known)
            / paths["passed"]
            / stock["usd_per_pass"],
            time_ratio=(paths["seconds"] + r["client_seconds"])
            / paths["passed"]
            / stock["seconds_per_pass"],
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path, nargs="?", default=DATA)
    p.add_argument("--interruptions", type=Path)
    args = p.parse_args()
    rows, counts = load(args.path)
    results = summary(rows, counts)
    if args.interruptions or args.path.resolve() == DATA:
        results["with_retries"] = retry_accounting(
            rows,
            read(args.interruptions or DATA.with_name("location-interruptions.json")),
        )
    print(json.dumps(results, indent=2, allow_nan=False))
