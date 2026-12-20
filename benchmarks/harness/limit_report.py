"""Recompute the display-limit comparison from its compact exports."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re

from boundary_report import digest, read, require
import bundle_report as base
from focus_stats import compare

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples/limit.csv"
LIMITS = {"stock": 40000, "short": 6000}


def selected(plan):
    """Reconstruct eligibility from prior public control rows, ignoring grades."""
    volumes = Counter()
    prompts = {}
    for panel in ("focus-high", "focus-low", "bundle-high", "bundle-low"):
        path = DATA.with_name(panel + ".csv")
        require(
            digest(path)
            == plan["hashes"][path.name]
            == read(path.with_suffix(".json"))["csv"],
            "selection data changed",
        )
        with path.open() as fp:
            stock = [r for r in csv.DictReader(fp) if r["arm"] == "stock"]
        require(
            len(stock) == len({r["task"] for r in stock}) == 52, "incomplete controls"
        )
        for r in stock:
            t = r["task"]
            require(
                prompts.setdefault(t, r["prompt"]) == r["prompt"],
                "control prompt drift",
            )
            volumes[t] += int(r["first_three_bytes"])
    require(len(volumes) == 52, "different control tasks")
    keep = {}
    for repo in ("django", "pytest-dev", "sphinx-doc", "sympy"):
        ranked = sorted(
            (t for t in volumes if t.startswith(repo + "__")),
            key=lambda t: (-volumes[t], t),
        )
        keep.update((t, prompts[t]) for t in ranked[:3])
    return keep


def load(path):
    meta = read(path.with_suffix(".json"))
    plan = meta["plan"]
    require(
        digest(path) == meta["csv"]
        and plan["panel"] == "limit"
        and plan["model"] == "accounts/fireworks/models/deepseek-v4p1-flash-1214"
        and plan["effort"] == "low"
        and plan["prompt"] == "compact-both"
        and plan["limits"] == LIMITS
        and plan["extra"] == dict.fromkeys(LIMITS, "")
        and all(
            plan["hashes"][n] == digest(Path(__file__).with_name(n))
            for n in ("limit_run.py", "limit_client.py", "bundle_run.py")
        )
        and re.fullmatch("[0-9a-f]{64}", meta["frozen"])
        and all(
            meta[k] == digest(Path(__file__).with_name(n + ".py"))
            for k, n in {
                "grader": "limit_grade",
                "wire": "bundle_grade",
                "base_grader": "focus_grade",
                "trace": "focus_trace",
                "turns": "bundle_turns",
            }.items()
        ),
        "changed experiment",
    )
    with path.open() as fp:
        rows = list(csv.DictReader(fp))
    require(
        len(rows) == 24
        and len({r["run_id"] for r in rows}) == 24
        and len({(r["prefix"], r["frame"], r["schema"]) for r in rows}) == 1
        and [[r["task"], r["arm"]] for r in rows] == plan["schedule"],
        "incomplete launch set",
    )
    first = rows[:12]
    require(
        len({r["task"] for r in first}) == 12
        and {r["task"]: r["prompt"] for r in first} == selected(plan)
        and Counter(r["arm"] for r in first) == dict.fromkeys(LIMITS, 6)
        and all(
            a["task"] == b["task"]
            and {a["arm"], b["arm"]} == LIMITS.keys()
            and a["prompt"] == b["prompt"]
            for a, b in zip(first, rows[12:])
        ),
        "unpaired arms",
    )
    for r in rows:
        base.validate(r)
        r["clipped"] = int(r["clipped"])
        r["removed"] = int(r["removed"])
        r["overlap"] = int(r["overlap"])
        r["large_sed"] = int(r["large_sed"])
        r["cache_shortfall"] = int(r["cache_shortfall"])
        require(
            r["system_sha256"] == base.SYSTEM
            and r["effort"] == "low"
            and r["run_id"]
            and r["prompt"]
            and r["grade"]
            and r["patch"]
            and 0 <= r["clipped"] <= r["tools"]
            and 0 <= r["overlap"] <= r["large_sed"] <= r["tools"]
            and 0 <= r["cache_shortfall"] <= r["uncached"]
            and (r["arm"] != "short" or r["large_sed"] <= r["clipped"])
            and r["removed"] >= r["clipped"]
            and bool(r["removed"]) == bool(r["clipped"]),
            "invalid treatment",
        )
    return rows


def summary(rows):
    result = {}
    for arm in LIMITS:
        group = [r for r in rows if r["arm"] == arm]
        stats = base.totals(group)
        stats.update(
            {
                k: sum(r[k] for r in group)
                for k in (
                    "clipped",
                    "removed",
                    "large_sed",
                    "overlap",
                    "cache_shortfall",
                )
            }
        )
        stats["affected"] = sum(bool(r["clipped"]) for r in group)
        stats["reference_usd"] = stats["usd"] - stats["cache_shortfall"] * 0.147 / 1e6
        result[arm] = stats
    result["paired"] = compare(
        rows, "stock", "short", extra=("requests", "tool_bytes", "first_three_bytes")
    )
    a, b = ({r["task"]: r for r in rows if r["arm"] == arm} for arm in LIMITS)
    result["fewer"] = {
        k: sum(b[t][k] < a[t][k] for t in a)
        for k in ("requests", "tools", "tool_bytes", "uncached", "usd", "seconds")
    }

    def sensitivity(tasks):
        x, y = (base.totals([group[t] for t in tasks]) for group in (a, b))
        return {
            k: y[k] / x[k] if x[k] and y[k] is not None else None
            for k in ("tool_bytes", "usd", "usd_per_pass", "seconds_per_pass")
        }

    result["omit_issue"] = {t: sensitivity(sorted(a.keys() - {t})) for t in sorted(a)}
    result["omit_repo"] = {
        repo: sensitivity(sorted(t for t in a if not t.startswith(repo + "__")))
        for repo in sorted({t.split("__")[0] for t in a})
    }
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path, nargs="?", default=DATA)
    print(json.dumps(summary(load(p.parse_args().path)), indent=2, allow_nan=False))
