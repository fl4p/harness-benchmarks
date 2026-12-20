"""Reproduce Pi alarms on the exact candidate, freeze, revise and grade offline."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random

import boundary_grade as grade
import boundary_pi as pi
import boundary_revise as revise
import historical_suite as hs
from repair_effort import write_json
from repair_effort_report import read, require
import verification_replay as replay


def witness(root, inst, patch, meta, execute=False):
    folder = root / inst["instance_id"]
    d, _ = pi.check(folder, inst, patch, meta)
    path = folder / "replay.json"
    bind = dict(
        result=hs.digest(folder / "result.json"),
        runner=hs.digest(Path(__file__)),
        executor=replay.RUNNER,
        public=hs.digest(Path(replay.public.__file__)),
    )
    if execute and not path.exists():
        result = (
            replay.repeat(inst, patch, (folder / "check.py").read_bytes())
            if d == "flag"
            else None
        )
        write_json(
            path, dict(binding=bind, candidate=result, decision=gated(d, result))
        )
    data = read(path)
    require(
        data["binding"] == bind and data["decision"] == gated(d, data["candidate"]),
        "stale reviewer decision",
    )
    return data["decision"]


def gated(d, result):
    if d != "flag":
        require(result is None, "unexpected witness")
        return d
    revise.route.validate_trial(result)
    return "flag" if result["state"] == "red" else "unknown"


def decisions(root, rows, patches, meta, create=False):
    calls = []
    files = {}
    for task, inst in sorted(rows.items()):
        if witness(root, inst, patches[task], meta) == "flag":
            calls.extend([[task, "pi"], [task, "self"]])
        files[task] = hs.digest(root / task / "replay.json")
    random.Random(pi.run.SEED + 3).shuffle(calls)
    record = dict(
        experiment=hs.digest(root / "experiment.json"), calls=calls, files=files
    )
    path = root / "decisions.json"
    if create and not path.exists():
        write_json(path, record)
    require(read(path) == record, "review decisions changed")
    return calls


def diagnostic(root, inst):
    task = inst["instance_id"]
    folder = root / task
    path = folder / "grade.json"
    bind = hs.digest(root / "frozen.json")
    if path.exists():
        require(read(path)["frozen"] == bind, "stale revision grades")
        return
    record = read(folder / "replay.json")
    tests = {}
    scores = {}
    if record["candidate"] is not None:
        script = (folder / "check.py").read_bytes()
        tests["reference"] = replay.repeat(inst, inst["patch"].encode(), script)
    if record["decision"] == "flag":
        for arm in ("pi", "self"):
            revised = root / "revisions" / arm / task / "revision"
            scores[arm] = grade.grade(inst, revised)
            if scores[arm]["raw"]["apply_ok"]:
                tests[arm] = replay.repeat(
                    inst, (revised / "model.patch").read_bytes(), script
                )
            else:
                tests[arm] = dict(state="invalid", seconds=0, tail="patch not applied")
    write_json(path, dict(frozen=bind, scores=scores, checks=tests))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("phase", choices=["replay", "revise", "grade"])
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    root = args.root
    rows, patches, meta = pi.experiment(args.source, root)
    with ThreadPoolExecutor(args.jobs) as pool:
        if args.phase == "replay":
            list(
                pool.map(
                    lambda t: witness(root, rows[t], patches[t], meta, True),
                    meta["schedule"],
                )
            )
        calls = decisions(root, rows, patches, meta, create=args.phase == "replay")
        print(len(calls), "selected", flush=True)
        if args.phase == "revise" and args.live:
            list(
                pool.map(
                    lambda pair: revise.revision(
                        root, args.source, rows[pair[0]], pair[1], live=True
                    ),
                    calls,
                )
            )
            decisions(root, rows, patches, meta)
            revise.frozen(root, args.source, rows, calls, create=True)
        if args.phase == "grade":
            revise.frozen(root, args.source, rows, calls)
            full = hs.load(pi.run.swe.DEFAULT_PARQUET)
            list(pool.map(lambda inst: diagnostic(root, inst), full.values()))
            revise.frozen(root, args.source, rows, calls)


if __name__ == "__main__":
    main()
