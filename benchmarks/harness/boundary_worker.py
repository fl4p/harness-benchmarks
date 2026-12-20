"""Paired worker-only contrast on the same 28 issues sampled for the test review."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import random

import boundary_grade as grade
import boundary_route as route
import boundary_run as run
from repair_effort import submit, write_json
from repair_effort_report import USAGE, read, require
import repair_effort_stats as stats

TABLE = run.launch.DATA.with_name("repair-boundary-worker.csv")
EXTRA = """Additional verification instruction
Before finishing, trace the behavior to a shared operation. Test the reported behavior and a DIFFERENT supported caller or API boundary that could expose a fix limited to the reported call site. If no second caller exists, check the nearest distinct public path or compatibility case. Keep checks focused and report what you verified."""


def sample(rows, name):
    tasks = sorted(rows)
    random.Random(31416).shuffle(tasks)
    return tasks[: 12 if name == "original" else 16]


def experiment():
    rows = {}
    cohorts = {}
    hashes = {}
    for name in ("original", "fresh"):
        all_rows = run.cohort(name)
        hashes.update(run.manifest(all_rows, name)["hashes"])
        for task in sample(all_rows, name):
            rows[task] = all_rows[task]
            cohorts[task] = name
    for p in (
        Path(__file__),
        Path(grade.__file__),
        Path(route.__file__),
        Path(stats.__file__),
    ):
        hashes[p.name] = run.hs.digest(p)
    plan = run.schedule(rows, False)
    require(len(plan) == 56, "incomplete paired sample")
    return rows, dict(
        schedule=plan,
        cohorts=cohorts,
        hashes=hashes,
        extra=EXTRA,
        model=run.repair.REPORTED,
    )


def attempt(root, inst, arm, live=False):
    task = inst["instance_id"]
    d = root / arm / task / "low"
    extra = arm == "boundary"
    text = route.prompt(inst) + ("\n" + EXTRA if extra else "")
    if live and not d.exists():
        arg = dict(feedback=EXTRA, apply=False) if extra else None
        require(
            submit(task, "low", inst, root / arm, arg) == "completed", "inspect worker"
        )
    info, usage = route.submission(d, inst, "low", text)
    return d, dict(
        task=task,
        arm=arm,
        patch=info["patch_sha256"],
        prompt=info["prompt_sha256"],
        **{
            k: usage[k]
            for k in ("run_id", "system_sha256", "seconds", "estimated_usd", *USAGE)
        },
    )


def run_experiment(root, jobs, live, export):
    rows, meta = experiment()
    path = root / "experiment.json"
    if not path.exists():
        require(live, "launch before grading")
        root.mkdir(exist_ok=True, parents=True)
        write_json(path, meta)
    require(read(path) == meta, "worker manifest drift")

    def collect(pair):
        t, a = pair
        return attempt(root, rows[t], a, live)

    with ThreadPoolExecutor(jobs) as pool:
        results = list(pool.map(collect, meta["schedule"]))
        frozen = dict(manifest=run.hs.digest(path), records=[r for d, r in results])
        stamp = root / "frozen.json"
        if live and not stamp.exists():
            write_json(stamp, frozen)
        require(read(stamp) == frozen, "changed paired attempts")
        if not export:
            return

        def score(item):
            d, r = item
            g = grade.grade(rows[r["task"]], d)
            write_json(d / "grade.json", g)
            return r | dict(
                cohort=meta["cohorts"][r["task"]],
                passed=g["passed"],
                grade=run.hs.digest(d / "grade.json"),
            )

        scored = list(pool.map(score, results))
    require(
        experiment()[1] == meta
        and [attempt(root, rows[t], a)[1] for t, a in meta["schedule"]]
        == frozen["records"],
        "workers changed during grading",
    )
    require(
        len({r["run_id"] for r in scored}) == 56
        and len({r["system_sha256"] for r in scored}) == 1,
        "reused worker or prompt drift",
    )
    with export.open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=scored[0], lineterminator="\n")
        w.writeheader()
        w.writerows(scored)
    write_json(
        export.with_suffix(".json"),
        meta | dict(csv=run.hs.digest(export), frozen=run.hs.digest(stamp)),
    )


def analyze(path):
    meta = read(path.with_suffix(".json"))
    require(run.hs.digest(path) == meta["csv"], "changed worker table")
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    require(
        len(rows) == 56 and [[r["task"], r["arm"]] for r in rows] == meta["schedule"],
        "unmatched sample",
    )
    for r in rows:
        require(r["passed"] in ("True", "False"), "missing score")
        r["passed"] = r["passed"] == "True"
        for k in ("seconds", "estimated_usd", *USAGE):
            r[k] = (int if k in USAGE else float)(r[k])
    return {
        name: stats.compare(
            *[
                [
                    r
                    for r in rows
                    if r["arm"] == arm and (name == "pooled" or name == r["cohort"])
                ]
                for arm in run.ARMS
            ]
        )
        for name in ("original", "fresh", "pooled")
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
    p.add_argument("--live", action="store_true")
    p.add_argument("--export", type=Path)
    p.add_argument("--csv", type=Path, default=TABLE)
    args = p.parse_args()
    if args.live or args.export:
        if not args.root:
            p.error("provide a private run directory")
        run_experiment(args.root, args.jobs, args.live, args.export)
    if not args.live or args.export:
        print(json.dumps(analyze(args.export or args.csv), indent=2, allow_nan=False))
