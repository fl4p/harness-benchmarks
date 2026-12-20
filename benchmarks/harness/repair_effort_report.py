"""Regrade the frozen experiment or reproduce paired estimates from its attempt CSV."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import statistics

from repair_effort_stats import compare, exact_p

USAGE = ("tools", "requests", "input", "cached", "output", "reasoning")
ADDITIVE = (*USAGE, "seconds", "estimated_usd", "total_s")
ARMS = ("low", "high", "adaptive")
DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples/repair-effort.csv"


def read(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_usage(stats, timeout=False):
    if timeout and stats["metered"] < stats["requests"]:
        require(
            stats["estimated_usd"] is None
            and stats["web_calls"] == 0
            and stats["seconds"] > 0
            and all(
                stats[k] is None for k in ("input", "output", "reasoning", "cached")
            ),
            "partial timeout reported as complete",
        )
        return
    for field in USAGE:
        require(type(stats[field]) is int and stats[field] >= 0, field)
    require(
        stats["requests"] == stats["metered"] > 0 and stats["web_calls"] == 0,
        "missing metering or unexpected web call",
    )
    require(
        stats["input"] >= stats["cached"] and stats["output"] >= stats["reasoning"],
        "token accounting",
    )
    estimate = round(
        (
            (stats["input"] - stats["cached"]) * 0.15
            + stats["cached"] * 0.003
            + stats["output"] * 0.60
        )
        / 1e6,
        9,
    )
    require(
        stats["estimated_usd"] == estimate and estimate > 0 and stats["seconds"] > 0,
        "invalid cost or elapsed time",
    )


def evidence(root, rows):
    import historical_suite as hs
    import repair_effort as launch
    import repair_public as public
    import swebench_bench as swe

    meta = read(root / "experiment.json")
    hashes = hs.fingerprints() | {
        Path(launch.__file__).name: hs.digest(Path(launch.__file__))
    }
    require(
        meta["hashes"] == hashes and meta["schedule"] == launch.schedule(rows),
        "runner or cohort changed",
    )
    audit = read(root / "route-audit.json")
    require(
        audit["decisions"] == hs.digest(root / "decisions.json")
        and audit["controls"]
        == {t: hs.digest(root / "controls" / (t + ".json")) for t in rows}
        and audit["runner"] == hs.digest(Path(public.__file__))
        and audit["checks_per_valid_patch"] == 2,
        "changed routing evidence",
    )
    decisions = read(root / "decisions.json")
    require(set(decisions) == set(rows), "incomplete decisions")
    attempts = []
    for task, inst in rows.items():
        d = decisions[task]
        probe = public.probe_path(task)
        c = read(root / "controls" / (task + ".json"))
        require(
            c["runner"] == hs.digest(Path(public.__file__))
            and c["ok"]
            and not c["base"]["passed"]
            and c["gold"]["passed"]
            and d["probe"] == c["probe"] == hs.digest(probe),
            f"{task} controls",
        )
        require(
            d["patch_sha256"] == hs.digest(root / task / "low/model.patch"),
            f"{task} low patch",
        )
        stages = ["low", "high"] + (["revision"] if d["escalate"] else [])
        require(
            (root / task / "revision").exists() == d["escalate"]
            and d["escalate"] == (d["reason"] != "pass"),
            f"{task} revision",
        )
        for stage in stages:
            folder = root / task / stage
            r = read(folder / "result.json")
            worker = read(folder / "worker.json")
            s = worker["stats"]
            effort = "low" if stage == "low" else "high"
            require(
                launch.route_ok(worker["route"], effort)
                and s["reported_model"] == launch.REPORTED,
                f"{task} route",
            )
            require(
                (r["task"], r["stage"], r["effort"]) == (task, stage, effort),
                f"{task} identity",
            )
            require(
                (r["status"], worker["returncode"])
                in (("completed", 0), ("timeout", 124)),
                f"{task} status",
            )
            brief = swe.PROMPT_CONTAINER_TMPL.format(
                repo=inst["repo"],
                instance_id=task,
                problem_statement=inst["problem_statement"],
            )
            if stage == "revision":
                require(
                    probe.read_text() in d["feedback"]
                    and inst["test_patch"] not in d["feedback"]
                    and inst["patch"] not in d["feedback"],
                    "revision evidence",
                )
                brief += "\n" + d["feedback"]
            require(
                (folder / "prompt.txt").read_bytes() == brief.encode()
                and hs.digest(folder / "prompt.txt") == r["prompt_sha256"]
                and hs.digest(folder / "model.patch") == r["patch_sha256"],
                f"{task} changed submission",
            )
            if stage == "low":
                invalid = (
                    "timeout"
                    if r["status"] == "timeout"
                    else "test edit"
                    if r["tests_modified"]
                    else "empty"
                    if not (folder / "model.patch").read_bytes().strip()
                    else None
                )
                require(
                    d["apply"] == (invalid is None and d["reason"] != "rejected")
                    and (
                        d["reason"] == invalid
                        if invalid
                        else d["reason"] in ("pass", "issue", "rejected")
                        and d["seconds"] > 0
                    ),
                    f"{task} gate",
                )
            validate_usage(s, r["status"] == "timeout")
            attempts.append(
                dict(
                    task=task,
                    stage=stage,
                    run_id=s["run_id"],
                    started=worker["started"],
                    status=r["status"],
                    metered=s["metered"],
                    tests_modified=r["tests_modified"],
                    patch=r["patch_sha256"],
                    prompt=r["prompt_sha256"],
                    system=s["system_sha256"],
                    check=d["reason"] if stage == "low" else "",
                    check_s=d["seconds"] if stage == "low" else 0,
                    total_s=r["total_s"],
                    **{k: s[k] for k in (*USAGE, "seconds", "estimated_usd")},
                )
            )
    require(
        len({x["system"] for x in attempts}) == 1
        and len({x["run_id"] for x in attempts}) == len(attempts),
        "mixed prompt or repeated run",
    )
    return attempts


def grade(root, out, jobs):
    import historical_suite as hs
    import repair_effort as launch
    import repair_public as public
    import swebench_bench as swe

    rows = hs.load(swe.DEFAULT_PARQUET)
    attempts = evidence(root, rows)

    def score(a):
        t = a["task"]
        folder = root / t / a["stage"]
        inst = rows[t]
        patch = (folder / "model.patch").read_text()
        # Supplemental replay on other arms never informs routing or policy latency.
        if a["stage"] == "low":
            visible = a["check"] == "pass"
            visible_s = a["check_s"]
        elif patch.strip() and a["status"] == "completed" and not a["tests_modified"]:
            replay = public.run(inst, patch, public.probe_path(t).read_text())
            visible = replay["passed"]
            visible_s = replay["seconds"]
        else:
            visible = False
            visible_s = 0
        result = swe.grade_patch(inst, patch)
        launch.write_json(folder / "grade.json", result)
        require(not result.get("infrastructure_error"), f"{t} grader error")
        passed = (
            result["passed"] and a["status"] == "completed" and not a["tests_modified"]
        )
        return a | dict(
            passed=passed,
            visible_pass=visible,
            visible_s=visible_s,
            regression=result["f2p_passed"],
            preserved=result["p2p_passed"],
            f2p=result["f2p_total"],
            p2p=result["p2p_total"],
            grade_s=result["grade_seconds"],
        )

    with ThreadPoolExecutor(jobs) as pool:
        scored = list(pool.map(score, attempts))
    require(evidence(root, rows) == attempts, "attempts changed during grading")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=scored[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(scored)
    controls = {}
    for task in rows:
        c = read(root / "controls" / (task + ".json"))
        controls[task] = dict(
            sha256=c["probe"], base_s=c["base"]["seconds"], fixed_s=c["gold"]["seconds"]
        )
    meta = read(root / "experiment.json")
    for path in [
        Path(public.__file__),
        Path(__file__),
        Path(__file__).with_name("repair_effort_stats.py"),
    ]:
        meta["hashes"][path.name] = hs.digest(path)
    launch.write_json(
        out.with_suffix(".json"),
        meta
        | dict(
            csv=hs.digest(out),
            controls=controls,
            decisions=hs.digest(root / "decisions.json"),
            route_audit=read(root / "route-audit.json"),
        ),
    )


def complete_sum(records, field):
    values = [r[field] for r in records]
    return None if None in values else sum(values)


def policies(attempts):
    """Reuse a single observed low attempt. The revision always replaces it, even on regression."""
    grouped = {}
    for a in attempts:
        task = grouped.setdefault(a["task"], {})
        require(a["stage"] not in task, "duplicate stage")
        task[a["stage"]] = a
    arms = {arm: [] for arm in ARMS}
    for task, stages in grouped.items():
        low = stages["low"]
        require(
            low["check"]
            in ("pass", "issue", "timeout", "empty", "test edit", "rejected"),
            "unknown gate",
        )
        retry = low["check"] != "pass"
        require(
            set(stages) == ({"low", "high", "revision"} if retry else {"low", "high"}),
            "incomplete or unexpected revision",
        )
        for arm in ARMS:
            chosen = (
                [stages[arm]]
                if arm != "adaptive"
                else ([low, stages["revision"]] if retry else [low])
            )
            a = dict(task=task, passed=chosen[-1]["passed"])
            for field in ADDITIVE:
                a[field] = complete_sum(chosen, field)
            # Compare sequential client time and include the public check only where it is required.
            a["client_s"] = a["seconds"]
            if arm == "adaptive":
                a["seconds"] += low["check_s"]
                a["total_s"] += low["check_s"]
            arms[arm].append(a)
    return arms


def summarize(attempts):
    arms = policies(attempts)
    report = {}
    for arm, records in arms.items():
        n = sum(r["passed"] for r in records)
        totals = {k: complete_sum(records, k) for k in ADDITIVE}
        medians = {
            k: statistics.median(r[k] for r in records)
            for k in ("seconds", "tools", "client_s", "total_s")
        }
        report[arm] = dict(
            n=len(records),
            passed=n,
            usd_per_pass=totals["estimated_usd"] / n
            if n and totals["estimated_usd"] is not None
            else None,
            totals=totals,
            medians=medians,
        )
    for a, b in (("low", "high"), ("low", "adaptive"), ("high", "adaptive")):
        key = b + "_vs_" + a
        if any(report[k]["totals"]["estimated_usd"] is None for k in (a, b)):
            pairs = [
                (x["passed"], y["passed"])
                for x, y in zip(arms[a], arms[b], strict=True)
            ]
            wins, losses = pairs.count((False, True)), pairs.count((True, False))
            report[key] = dict(
                wins=wins,
                losses=losses,
                p_exact=exact_p(wins, losses),
                usd_per_pass_ratio=None,
                reason="incomplete metering",
            )
        else:
            report[key] = compare(arms[a], arms[b])
    return report


def load_csv(path):
    import hashlib

    require(
        hashlib.sha256(path.read_bytes()).hexdigest()
        == read(path.with_suffix(".json"))["csv"],
        "changed CSV",
    )
    with path.open(newline="") as fp:
        attempts = list(csv.DictReader(fp))
    for a in attempts:
        for field in ADDITIVE + ("check_s",):
            if a[field] == "" and a["status"] == "timeout":
                a[field] = None
            else:
                a[field] = int(a[field]) if field in USAGE else float(a[field])
        require(a["passed"] in ("True", "False"), "invalid verdict")
        a["passed"] = a["passed"] == "True"
    return attempts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--grade",
        type=Path,
        help="Private run directory with fixed decisions and all revisions",
    )
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--csv", type=Path, default=DATA)
    args = parser.parse_args()
    if args.grade:
        grade(args.grade, args.csv, args.jobs)
    print(json.dumps(summarize(load_csv(args.csv)), indent=2, allow_nan=False))
