"""Grade and report the exploratory second Stock/Shell run on 16 known issues."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import csv
import json
import re
import sys
from pathlib import Path

from boundary_report import digest, read, require
import bundle_report as report

DATA = report.prior.DATA / "bundle-repeat.csv"


def export(previous, source, root, out, execute, jobs):
    import bundle_grade as audit
    import bundle_repeat as repeat

    runner = audit.trial
    issues, plan, records = repeat.experiment(previous, source, root)
    binding = dict(
        frozen=digest(root / "frozen.json"),
        followup=digest(Path(__file__)),
        grader=audit.GRADER,
        base_grader=audit.focus_grade.GRADER,
    )

    def score(rec):
        task = rec["task"]
        d = runner.base.folder(root, task, rec["arm"], "low")
        info = read(d / "result.json")
        modified = audit.focus_grade.check_paths(info, audit.focus_grade.paths(d))
        metrics = audit.wire(d, rec, plan)
        worker = read(d / "worker.json")["stats"]
        path = d / "bundle-grade.json"
        if execute and not path.exists():
            grade = runner.base.grade.grade(issues[task], d)
            grade["passed"] = grade["passed"] and not modified
            audit.focus_grade.validate(grade, rec, issues[task], modified)
            runner.write_json(path, dict(binding=binding, grade=grade))
            print("graded", task, rec["arm"], file=sys.stderr, flush=True)
        data = read(path)
        require(data["binding"] == binding, "stale repeat grade")
        grade = data["grade"]
        audit.focus_grade.validate(grade, rec, issues[task], modified)
        return {k: v for k, v in rec.items() if k not in ("trace", "evidence")} | dict(
            cohort="fresh",
            effort="low",
            grade=digest(path),
            passed=grade["passed"],
            test_edits=modified,
            metered=worker["metered"],
            web_calls=worker["web_calls"],
            **metrics,
        )

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(score, records))
    require(
        repeat.experiment(previous, source, root)[1:] == (plan, records)
        and digest(root / "frozen.json") == binding["frozen"]
        and digest(Path(__file__)) == binding["followup"],
        "repeat changed",
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    runner.write_json(
        out.with_suffix(".json"),
        dict(
            plan=plan,
            csv=digest(out),
            **binding,
            trace=digest(Path(audit.focus_trace.__file__)),
            turns=digest(Path(audit.bundle_turns.__file__)),
        ),
    )


def analyze(path, low, draws=5000):
    prior, first = report.load(low)
    meta = read(path.with_suffix(".json"))
    plan = meta["plan"]
    require(
        prior["plan"]["panel"] == "low"
        and digest(path) == meta["csv"]
        and plan["panel"] == "repeat"
        and plan["seed"] == 212007
        and re.fullmatch("[0-9a-f]{64}", meta.get("frozen", ""))
        and meta["frozen"] != prior["frozen"]
        and meta.get("followup") == digest(Path(__file__))
        and plan["hashes"].get("bundle_repeat.py")
        == digest(Path(__file__).with_name("bundle_repeat.py"))
        and all(
            prior["plan"][k] == plan[k]
            for k in ("extra", "model", "prompt", "effort", "controls", "timeout")
        )
        and all(
            meta[k] == prior[k] for k in ("grader", "base_grader", "trace", "turns")
        )
        and {k: v for k, v in plan["hashes"].items() if k != "bundle_repeat.py"}
        == prior["plan"]["hashes"],
        "inconsistent repeat metadata",
    )
    seen = {r["run_id"] for r in first}
    arms = ("stock", "shell")
    old = {
        (r["task"], r["arm"]): r
        for r in first
        if r["cohort"] == "fresh" and r["arm"] in arms
    }
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    require(
        [(r["task"], r["arm"]) for r in rows] == list(map(tuple, plan["schedule"]))
        and Counter((r["task"], r["arm"]) for r in rows) == Counter(old.keys())
        and plan["cohorts"] == {t: "fresh" for t, _ in old}
        and all(
            len({r["task"] for r in sweep}) == 16
            and Counter(r["arm"] for r in sweep) == {"stock": 8, "shell": 8}
            for sweep in (rows[:16], rows[16:])
        ),
        "incomplete repeat pairs",
    )
    for r in rows:
        other = old[r["task"], r["arm"]]
        require(
            r["run_id"]
            and r["run_id"] not in seen
            and r["grade"]
            and r["patch"]
            and all(
                r[k] == other[k]
                for k in (
                    "effort",
                    "cohort",
                    "prompt",
                    "system_sha256",
                    "prefix",
                    "frame",
                    "schema",
                )
            ),
            "reused run or different treatment",
        )
        seen.add(r["run_id"])
        report.validate(r)

    def summary(group):
        return dict(
            totals={
                a: report.totals([r for r in group if r["arm"] == a]) for a in arms
            },
            shell_vs_stock=report.contrast(group, *arms, draws),
        )

    return dict(first=summary(list(old.values())), repeat=summary(rows))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--private", type=Path, nargs=3, metavar=("PREVIOUS", "REPAIRS", "ROOT")
    )
    p.add_argument("--csv", type=Path)
    p.add_argument("--low", type=Path, default=report.prior.DATA / "bundle-low.csv")
    p.add_argument("--grade", action="store_true")
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    args = p.parse_args()
    if args.private:
        if not args.csv:
            p.error("Supply --csv to export a run")
        export(*args.private, args.csv, args.grade, args.jobs)
    elif args.grade:
        p.error("--grade needs --private")
    print(json.dumps(analyze(args.csv or DATA, args.low), indent=2, allow_nan=False))
