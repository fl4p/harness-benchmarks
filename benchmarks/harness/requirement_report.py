"""Price second looks at the same reproducible Pi findings using frozen revisions."""

import argparse
import csv
import json
from pathlib import Path
import re
import statistics

import boundary_pi_report as pi
import boundary_report as repairs
import requirement_stats
import repair_effort_stats
from boundary_report import digest, read, require
from repair_effort_report import USAGE, validate_usage
from requirement_stats import POLICIES, summarize

TABLE = pi.TABLE.with_name("repair-requirement.csv")


def export(path, source, prior, root):
    import requirement_run as runner

    plan, records = runner.experiment(source, prior, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = []
    for (task, arm), record in zip(plan["schedule"], records, strict=True):
        data.append(
            dict(
                task=task,
                arm=arm,
                decision=record["decision"],
                **record["files"],
                **record["stats"],
            )
        )
    with path.open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    meta = dict(
        plan=plan,
        csv=digest(path),
        frozen=digest(root / "frozen.json"),
        baseline=digest(repairs.DATA),
        report=digest(Path(__file__)),
        stats=digest(Path(requirement_stats.__file__)),
        paired=digest(Path(repair_effort_stats.__file__)),
    )
    path.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n")


def reviews(path, tasks, old):
    m = read(path.with_suffix(".json"))
    plan = m["plan"]
    require(
        m["csv"] == digest(path)
        and plan["previous"] == digest(pi.TABLE)
        and m["baseline"] == digest(repairs.DATA),
        "changed input",
    )
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    require(
        [[r["task"], r["arm"]] for r in rows] == plan["schedule"]
        and len(rows) == 2 * len(tasks)
        and {(r["task"], r["arm"]) for r in rows}
        == {(t, a) for t in tasks for a in POLICIES},
        "unpaired reviews",
    )
    ids = {x[k + "_run_id"] for x in old for k in ("review", "pi", "self")}
    ids.update(r["run_id"] for r in pi.prior.load_csv(pi.prior.DATA))
    ids.update(r["run_id"] for r in pi.previous.load())
    for r in rows:
        require(
            r["run_id"]
            and r["run_id"] not in ids
            and re.fullmatch(r"[a-f0-9]{64}", r["system_sha256"])
            and r["reported_model"] == plan["reviewer"]["model"],
            "invalid call",
        )
        ids.add(r["run_id"])
        for field in ("estimated_usd", "seconds"):
            r[field] = float(r[field])
        for field in (*USAGE, "web_calls", "metered"):
            r[field] = int(r[field])
        validate_usage(r)
    return {(r["task"], r["arm"]): r for r in rows}


def stability(path, plan, primary, issues, old):
    """Keep the repeated decisions separate from the independent issue count."""
    data = read(path)
    tasks = {r["task"] for r in issues if r["initial"] != r["revised"]}
    subset = [p for p in plan["schedule"] if p[0] in tasks]
    schedule = [
        [n, t, a] for n, order in ((2, subset[::-1]), (3, subset)) for t, a in order
    ]
    require(
        data["plan"]["parent"] == plan and data["plan"]["schedule"] == schedule,
        "wrong repeat schedule",
    )
    seen = {r["run_id"] for r in primary.values()}
    seen.update(r[k + "_run_id"] for r in old for k in ("review", "pi", "self"))
    seen.update(r["run_id"] for r in pi.prior.load_csv(pi.prior.DATA))
    seen.update(r["run_id"] for r in pi.previous.load())
    decisions = {
        t: {a: [primary[t, a]["decision"]] for a in POLICIES} for t in sorted(tasks)
    }
    usd = 0
    for (_, t, a), record in zip(schedule, data["records"], strict=True):
        s = record["stats"]
        validate_usage(s)
        require(
            s["run_id"]
            and s["run_id"] not in seen
            and s["reported_model"] == plan["reviewer"]["model"]
            and re.fullmatch(r"[a-f0-9]{64}", s["system_sha256"])
            and record["files"]["prompt.txt"] == primary[t, a]["prompt.txt"]
            and record["decision"] in requirement_stats.DECISIONS,
            "invalid repeat",
        )
        seen.add(s["run_id"])
        decisions[t][a].append(record["decision"])
        usd += s["estimated_usd"]
    return dict(decisions=decisions, repeat_usd=usd)


def analyze(path=TABLE, repeat=None):
    pi.analyze()
    with pi.TABLE.open(newline="") as fp:
        old = list(csv.DictReader(fp))
    initial = {
        r["task"]: r
        for r in repairs.load()
        if r["policy"] == "baseline" and r["cohort"] == "original"
    }
    require(
        {x["task"] for x in old} == set(initial)
        and all(x["patch"] == initial[x["task"]]["patch"] for x in old),
        "different initial patch",
    )
    alarms = {r["task"]: r for r in old if r["gate"] == "flag"}
    reviews_by_arm = reviews(path, alarms, old)
    rows = [
        dict(
            task=t,
            initial=initial[t]["passed"],
            revised=x["pi_passed"] == "True",
            **{a: reviews_by_arm[t, a]["decision"] for a in POLICIES},
        )
        for t, x in alarms.items()
    ]
    result = summarize(rows)
    result["issues"] = rows
    if repeat:
        result["stability"] = stability(
            repeat, read(path.with_suffix(".json"))["plan"], reviews_by_arm, rows, old
        )
    result["costs"] = {}
    for mode in ("initial", "all", *POLICIES):
        costs, seconds, passed, added = [], [], 0, []
        for r in old:
            t = r["task"]
            b = initial[t]
            usd = b["repair_estimated_usd"]
            elapsed = b["repair_seconds"]
            if mode != "initial":
                usd += float(r["review_estimated_usd"])
                elapsed += float(r["review_seconds"]) + float(r["replay_s"])
            revise = mode == "all" and t in alarms
            if mode in POLICIES and t in alarms:
                review = reviews_by_arm[t, mode]
                added.append(review)
                usd += review["estimated_usd"]
                elapsed += review["seconds"]
                revise = review["decision"] == "flag"
            if revise:
                usd += float(r["pi_estimated_usd"])
                elapsed += float(r["pi_seconds"])
            passed += r["pi_passed"] == "True" if revise else b["passed"]
            costs.append(usd)
            seconds.append(elapsed)
        result["costs"][mode] = dict(
            passed=passed,
            usd=sum(costs),
            usd_per_pass=sum(costs) / passed if passed else None,
            median_s=statistics.median(seconds),
            second_review={
                k: sum(r[k] for r in added)
                for k in ("estimated_usd", "seconds", *USAGE)
            },
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path, default=TABLE)
    p.add_argument("--repeat", type=Path)
    p.add_argument(
        "--export", type=Path, nargs=3, metavar=("REPAIRS", "PRIOR_PI", "RUN")
    )
    args = p.parse_args()
    if args.export:
        export(args.csv, *args.export)
    print(json.dumps(analyze(args.csv, args.repeat), indent=2, allow_nan=False))
