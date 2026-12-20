"""Recompute the repair comparison from graded drafts, without inference."""

import argparse
import csv
import json
import math
from pathlib import Path

from repair_memory_grade import check_meter, write_csv
from repair_memory_run import ARMS, CASES, HERE, ISSUES, MODEL, NOTES, PREREG, plan
from repair_memory_select import candidates, check, excerpt, h, read, store
from repair_memory_stats import summarize
import telemetry

DATA = HERE.parents[1] / "docs/harness-samples"
CSV = "repair-memory.csv"
META = "repair-memory-manifest.json"
ARM_KEYS = (
    "estimated_usd",
    "seconds",
    "tools",
    "requests",
    "input",
    "output",
    "reasoning",
    "cached",
)
INTEGERS = (
    "order",
    "repeat",
    "tools",
    "input",
    "output",
    "requests",
    "metered",
    "cached",
    "reasoning",
    "memory_bytes",
    "changed",
    "hidden",
    "failed_tests",
)
COST_FIELDS = (
    "usd",
    "worker_usd",
    "selector_usd",
    "seconds",
    "worker_seconds",
    "selector_seconds",
)


def export(root, dest, checkpoint=None):
    """Omit source, worker answers, system prompts, full notes and machine paths."""
    m = read(root / "manifest.json")
    dataset = root / ("partial.csv" if checkpoint else "repairs.csv")
    meta = {
        k: m[k]
        for k in (
            "seed",
            "model",
            "jobs",
            "rules",
            "python",
            "issues",
            "launcher",
            "code",
            "plan",
            "selectors",
            "preregistration",
        )
    }
    selection = read(root / "select/manifest.json")
    meta["notes"] = selection["sources"]
    meta["selection_design"] = {k: selection[k] for k in ("ranker", "prompt", "jobs")}
    meta["fixtures"] = {
        t: dict(
            parent=c["parent"],
            fix=c["fix"],
            source=c["bad"]["source"],
            tests=c["tests"],
            count=len(c["fixed"]["hidden"]),
        )
        for t, c in m["calibration"].items()
    }
    meta["audit_code"] = {
        p.name: h.digest(p.read_bytes())
        for p in (
            HERE / "repair_memory_grade.py",
            HERE / "repair_memory_stats.py",
            HERE / "repair_memory_report.py",
            Path(telemetry.__file__),
        )
    }
    rows = load_rows(dataset)
    if checkpoint:
        check(checkpoint in (1, 2), "checkpoint requires one or two complete rounds")
        meta["checkpoint_rounds"] = checkpoint
        rows = [r for r in rows if r["repeat"] <= checkpoint]
    validate(rows, meta)
    dest.mkdir(exist_ok=True, parents=True)
    write_csv(dest / CSV, rows)
    meta["csv_sha256"] = h.digest((dest / CSV).read_bytes())
    store(dest / META, meta)


def load_rows(path):
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        check(row["passed"] in ("True", "False"), "invalid pass flag")
        row["passed"] = row["passed"] == "True"
        for k in (*INTEGERS, *COST_FIELDS):
            value = row[k]
            if value == "":
                row[k] = None
            else:
                number = (int if k in INTEGERS else float)(value)
                check(number >= 0 and math.isfinite(number), "bad measurement")
                row[k] = number
    return rows


def validate(rows, m):
    checkpoint = m.get("checkpoint_rounds")
    check(
        checkpoint is None or type(checkpoint) is int and checkpoint in (1, 2),
        "invalid checkpoint",
    )
    expected = [j for j in plan() if j["repeat"] <= (checkpoint or 3)]
    check(
        m["plan"] == plan()
        and m["issues"] == ISSUES
        and m["preregistration"] == PREREG
        and m["model"] == MODEL
        and len(rows) == len(expected),
        "expected all registered trials for the declared rounds",
    )
    check(
        set(m["fixtures"]) == set(ISSUES)
        and sum(f["count"] for f in m["fixtures"].values()) == 101,
        "unexpected regression coverage",
    )
    for task, rev, _ in CASES:
        check(m["fixtures"][task]["fix"].startswith(rev), "unexpected revision")
    check(
        m["notes"].keys() == NOTES.keys()
        and all(v["oid"][:8] == k for k, v in m["notes"].items()),
        "missing source",
    )
    check(
        set(m["selectors"]) == {f"{task}-{arm}" for task in ISSUES for arm in ARMS[1:]},
        "incomplete selectors",
    )
    ids = set()
    for key, choice in m["selectors"].items():
        task, arm = choice["task"], choice["arm"]
        stats = choice["stats"]
        check_meter(stats, "reviewer")
        shortlist = candidates(task, arm, m["notes"])
        check(
            key == f"{task}-{arm}"
            and shortlist == choice["available"]
            and set(choice["selected"]) <= set(shortlist)
            and h.digest(excerpt(choice["selected"]).encode()) == choice["memory_hash"],
            "selector mismatch",
        )
        ids.add(stats["run_id"])
    check(len(ids) == len(m["selectors"]), "duplicate selection")
    for row, job in zip(rows, expected, strict=True):
        check(all(row[k] == v for k, v in job.items()), "wrong trial identity")
        check(row["run_id"] and row["run_id"] not in ids, "duplicate or missing run")
        ids.add(row["run_id"])
        choice = m["selectors"].get(f"{job['task']}-{job['arm']}", {})
        selector = choice.get("stats", {})
        notes = choice.get("selected", [])
        check(
            row["notes"].split() == notes
            and row["memory_bytes"] == len(excerpt(notes).encode())
            and row["selector_id"] == selector.get("run_id", ""),
            "memory handoff mismatch",
        )
        check(
            row["grade"] in ("pass", "failed", "invalid")
            and row["passed"] == (row["grade"] == "pass")
            and row["hidden"] == m["fixtures"][job["task"]]["count"],
            "grade mismatch",
        )
        if row["passed"]:
            check(
                row["changed"] > 0 and row["failed_tests"] == 0 and row["patch"],
                "unverified success",
            )
        worker = telemetry.estimate({"provider": "fireworks", "model": MODEL}, row)
        fee = selector.get("estimated_usd", 0)
        price = None if None in (worker, fee) else round(worker + fee, 9)
        check(
            row["worker_usd"] == worker
            and row["selector_usd"] == fee
            and row["usd"] == price,
            "usage and price disagree",
        )
        check(
            row["selector_seconds"] == selector.get("seconds", 0)
            and row["seconds"]
            == round(row["selector_seconds"] + row["worker_seconds"], 3),
            "elapsed mismatch",
        )


def total(rows, k):
    values = [r[k] for r in rows]
    return None if None in values else round(sum(values), 9)


def describe(rows):
    result = {}
    for arm in ARMS:
        group = [r for r in rows if r["arm"] == arm]
        n = len(group)
        passes = sum(r["passed"] for r in group)
        cost = total(group, "usd")
        result[arm] = dict(
            n=n,
            passes=passes,
            unpriced=sum(r["usd"] is None for r in group),
            verified_issues=len({r["task"] for r in group if r["passed"]}),
            usd=cost,
            per_fix=cost / passes if passes and cost is not None else None,
            **{
                k: total(group, k)
                for k in (
                    "worker_usd",
                    "worker_seconds",
                    "selector_usd",
                    "selector_seconds",
                    "requests",
                    "tools",
                    "cached",
                    "input",
                    "output",
                    "reasoning",
                )
            },
        )
    return result


def selection_overlap(selectors):
    """Describe the two decisions. Neither selector supplies ground-truth labels."""
    counts = dict(shared=0, outside_shortlist=0, skipped=0, new=0)
    omissions = {}
    for task in ISSUES:
        parent = set(selectors[task + "-parent"]["selected"])
        hybrid = selectors[task + "-hybrid"]
        picked, offered = set(hybrid["selected"]), set(hybrid["available"])
        counts["shared"] += len(parent & picked)
        counts["skipped"] += len((parent & offered) - picked)
        counts["new"] += len(picked - parent)
        if parent - offered:
            omissions[task] = sorted(parent - offered)
            counts["outside_shortlist"] += len(omissions[task])
    return dict(**counts, omissions=omissions)


def analysis(rows, m):
    validate(rows, m)
    selectors = m["selectors"]
    results = summarize(rows)
    results["checkpoint_rounds"] = m.get("checkpoint_rounds")
    results["totals"] = describe(rows)
    results["rounds"] = {
        rep: describe([r for r in rows if r["repeat"] == rep])
        for rep in range(1, results["design"]["repeats"] + 1)
    }
    results["selection"] = {}
    results["overlap"] = selection_overlap(selectors)
    for a in ARMS[1:]:
        group = [v for v in selectors.values() if v["arm"] == a]
        results["selection"][a] = dict(
            notes=sum(len(v["selected"]) for v in group),
            empty=sum(not v["selected"] for v in group),
            **{k: total([v["stats"] for v in group], k) for k in ARM_KEYS},
        )
    same = {
        t
        for t in ISSUES
        if selectors[t + "-parent"]["selected"] == selectors[t + "-hybrid"]["selected"]
    }
    missing = {r["task"] for r in rows if r["usd"] is None}
    results["identical_notes"] = sorted(same)
    results["same"] = describe([r for r in rows if r["task"] in same])
    results["different"] = describe([r for r in rows if r["task"] not in same])
    results["unpriced_issues"] = sorted(missing)
    # Keep whole issue clusters, including every arm and repetition, for sensitivity.
    if missing and len(missing) < len(ISSUES):
        results["complete_meter"] = summarize(
            [r for r in rows if r["task"] not in missing]
        )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument(
        "--checkpoint-rounds",
        type=int,
        choices=(1, 2),
        help="Export only complete early rounds from partial.csv, marked interim",
    )
    parser.add_argument(
        "--export",
        type=Path,
        help="Local directory with a complete repairs.csv and manifest",
    )
    args = parser.parse_args()
    if args.checkpoint_rounds and not args.export:
        parser.error("--checkpoint-rounds requires --export")
    if args.export:
        export(args.export, args.data, args.checkpoint_rounds)
    m = read(args.data / META)
    check(
        m["csv_sha256"] == h.digest((args.data / CSV).read_bytes()),
        "CSV digest changed",
    )
    print(
        json.dumps(analysis(load_rows(args.data / CSV), m), indent=2, allow_nan=False)
    )


if __name__ == "__main__":
    main()
