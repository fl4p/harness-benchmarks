"""Regrade frozen patches in offline guests, then replay scripts as diagnostics only."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boundary_revise as revise
import boundary_route as route
import boundary_run as run
import historical_suite as hs
from repair_effort import write_json
from repair_effort_report import read, require
import verification_replay as replay


def audit(root, name, source):
    rows, meta, source, old = route.inputs(root, source, name)
    calls = route.decisions(root, rows, meta, source, old)
    revise.frozen(root, source, rows, calls)
    return rows, meta, source, calls


def grade(inst, folder):
    info = read(folder / "result.json")
    patch = (folder / "model.patch").read_bytes()
    require(replay.digest(patch) == info["patch_sha256"], "wrong grade input")
    raw = hs.grade(inst, patch.decode(), 300)
    require(not raw["infrastructure_error"], "grader infrastructure failure")
    require(raw["apply_ok"] or raw["returncode"] != 0, "unverified application")
    passed = bool(
        raw["passed"] and not info["tests_modified"] and info["status"] == "completed"
    )
    return dict(passed=passed, patch=info["patch_sha256"], raw=raw)


def grade_one(root, source, meta, inst, calls):
    task = inst["instance_id"]
    path = root / task / "grade.json"
    bind = dict(
        frozen=hs.digest(root / "frozen.json"), grader=hs.digest(Path(__file__))
    )
    if path.exists():
        require(read(path)["binding"] == bind, "stale grades")
        return
    folders = {"low": source / task / "low"}
    for t, arm in calls:
        if t == task:
            folders[arm] = root / "revisions" / arm / task / "revision"
    scores = {arm: grade(inst, folder) for arm, folder in folders.items()}
    checks = {}
    for arm in run.ARMS:
        script = run.check(root / task / arm, inst, arm, meta)
        checks[arm] = {"reference": replay.repeat(inst, inst["patch"].encode(), script)}
        if arm in folders:
            for a in (arm, "self"):
                if not scores[a]["raw"]["apply_ok"]:
                    checks[arm][a] = dict(
                        state="invalid", seconds=0, tail="patch not applied"
                    )
                    continue
                patch = (folders[a] / "model.patch").read_bytes()
                checks[arm][a] = replay.repeat(inst, patch, script)
    require(bind["grader"] == hs.digest(Path(__file__)), "grader changed")
    write_json(path, dict(binding=bind, scores=scores, checks=checks))
    print(task, "graded", len(scores), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("original", "fresh"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--calibrate", action="store_true")
    args = parser.parse_args()
    root = args.root
    if args.calibrate:
        raise SystemExit(
            hs.calibrate(run.cohort(args.name), root / "controls", args.jobs, 300)
        )
    rows, meta, source, calls = audit(root, args.name, args.source)
    with ThreadPoolExecutor(args.jobs) as pool:
        list(
            pool.map(
                lambda inst: grade_one(root, source, meta, inst, calls), rows.values()
            )
        )
    audit(root, args.name, args.source)


if __name__ == "__main__":
    main()
