"""Fresh compact-both low versus high effort on independently calibrated issues."""

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import csv
from pathlib import Path

import bundle_grade as audit
from boundary_report import digest, read, require
import effort_controls as controls
import effort_order
import location_run as launch
from repair_effort import write_json

RUNNER = digest(Path(__file__))


def inputs(source, seed):
    issues = controls.verified(source)
    require(digest(Path(__file__)) == RUNNER, "changed runner")
    hashes = controls.hashes()
    for path in (
        Path(__file__),
        Path(effort_order.__file__),
        Path(launch.__file__),
        Path(launch.base.__file__),
        Path(launch.base.grade.__file__),
        Path(launch.base.route.__file__),
        Path(launch.prep.rt.DELEGATE_SCRIPTS / "freehand_client.py"),
        Path(launch.base.run.repair.__file__),
        Path(launch.prep.rt.delegate_runtime.__file__),
        Path(launch.prep.rt.telemetry.__file__),
        Path(launch.prep.rt.routing.__file__),
        Path(launch.prep.__file__),
    ):
        hashes[path.name] = digest(path)
    return issues, dict(
        panel="effort_pair",
        seed=seed,
        hashes=hashes,
        controls=digest(source / "calibration.csv"),
        schedule=effort_order.schedule(issues, seed),
        model=launch.base.run.repair.REPORTED,
        prompt=launch.base.run.repair.PROMPT,
        timeout=launch.base.run.repair.TIMEOUT,
        prompts={
            t: launch.prep.sha(launch.base.route.prompt(i))
            for t, i in sorted(issues.items())
        },
    )


def run(source, root, seed, jobs, live=False, smoke=False):
    issues, plan = inputs(source, seed)
    manifest = root / "experiment.json"
    if live and not manifest.exists():
        root.mkdir(exist_ok=True, parents=True)
        write_json(manifest, plan)
    require(read(manifest) == plan, "changed configuration")

    def get(row):
        t, e = row
        rec = launch.collect(root, issues[t], "stock", e, "", live)
        require(rec["prompt"] == plan["prompts"][t], "different prompt")
        print("checked", t, "stock", e, rec["run_id"], rec["seconds"], flush=True)
        return rec

    order = plan["schedule"][:1] if smoke else plan["schedule"]
    records = [None] * len(order)
    with ThreadPoolExecutor(jobs) as pool:
        pending = {}
        for i, row in enumerate(order):
            if len(pending) == jobs:
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                for q in done:
                    records[pending.pop(q)] = q.result()
            pending[pool.submit(get, row)] = i
        for q, i in pending.items():
            records[i] = q.result()
    require(inputs(source, seed)[1] == plan, "inputs changed")
    if smoke:
        audit.wire(
            launch.base.folder(root, records[0]["task"], "stock", records[0]["effort"]),
            records[0],
            plan | dict(effort=records[0]["effort"]),
        )
        return
    require(
        len({r["run_id"] for r in records}) == len(records) == 2 * len(issues),
        "incomplete panel",
    )
    path = root / "frozen.json"
    frozen = dict(plan=digest(manifest), records=records)
    if live and not path.exists():
        write_json(path, frozen)
    require(read(path) == frozen, "changed submissions")
    return issues, plan, records


def export(source, root, seed, jobs, out, grade=False):
    issues, plan, records = run(source, root, seed, jobs)
    binding = dict(
        frozen=digest(root / "frozen.json"),
        grader=RUNNER,
        wire=audit.GRADER,
        base_grader=audit.focus_grade.GRADER,
        trace=digest(Path(audit.focus_trace.__file__)),
        turns=digest(Path(audit.bundle_turns.__file__)),
    )

    def score(rec):
        task, e = rec["task"], rec["effort"]
        folder = launch.base.folder(root, task, "stock", e)
        info = read(folder / "result.json")
        modified = audit.focus_grade.check_paths(info, audit.focus_grade.paths(folder))
        metrics = audit.wire(folder, rec, plan | dict(effort=e))
        worker = read(folder / "worker.json")["stats"]
        require(
            worker["metered"] == rec["requests"] and not worker["web_calls"],
            "unmetered attempt or web call",
        )
        path = folder / "effort-grade.json"
        receipt = dict(binding, task=task, effort=e, run_id=rec["run_id"])
        if grade and not path.exists():
            g = launch.base.grade.grade(issues[task], folder)
            g["passed"] = g["passed"] and not modified
            audit.focus_grade.validate(g, rec, issues[task], modified)
            write_json(path, dict(binding=receipt, grade=g))
            print("graded", task, "stock", e, g["passed"], flush=True)
        data = read(path)
        require(data["binding"] == receipt, "stale grade")
        g = data["grade"]
        audit.focus_grade.validate(g, rec, issues[task], modified)
        return {k: v for k, v in rec.items() if k not in ("trace", "evidence")} | dict(
            grade=digest(path),
            passed=g["passed"],
            test_edits=modified,
            metered=worker["metered"],
            web_calls=worker["web_calls"],
            **metrics,
        )

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(score, records))
    require(
        len({(r["schema"], r["prefix"]) for r in rows}) == 1
        and len({(r["frame"], r["effort"]) for r in rows})
        == len({r["frame"] for r in rows})
        == 2
        and digest(Path(__file__)) == RUNNER
        and digest(root / "frozen.json") == binding["frozen"]
        and run(source, root, seed, jobs)[1:] == (plan, records),
        "evidence changed",
    )
    with out.open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    write_json(out.with_suffix(".json"), dict(plan=plan, csv=digest(out), **binding))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    p.add_argument("--seed", type=int, default=190321)
    p.add_argument("--smoke", action="store_true")
    action = p.add_mutually_exclusive_group()
    action.add_argument("--live", action="store_true")
    action.add_argument("--grade", action="store_true")
    a = p.parse_args()
    if a.out:
        if a.live or a.smoke:
            p.error("export cannot launch workers")
        export(a.source, a.root, a.seed, a.jobs, a.out, a.grade)
    elif a.grade:
        p.error("grading requires --out")
    else:
        run(a.source, a.root, a.seed, a.jobs, a.live, a.smoke)
