"""Reproduce the two generators' checks without grading. Freeze who receives feedback."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import time

import boundary_run as run
import historical_suite as hs
import repair_effort as repair
import repair_effort_report as prior
from repair_effort_report import read, require, validate_usage
import verification_replay as replay

RUNNER = hs.digest(Path(__file__))


def prompt(inst):
    return run.swe.PROMPT_CONTAINER_TMPL.format(
        repo=inst["repo"],
        instance_id=inst["instance_id"],
        problem_statement=inst["problem_statement"],
    )


def submission(folder, inst, stage, expected):
    info = read(folder / "result.json")
    worker = read(folder / "worker.json")
    stats = worker["stats"]
    effort = "low" if stage == "low" else "high"
    require(
        info["task"] == inst["instance_id"]
        and info["stage"] == stage
        and info["status"] == "completed"
        and info["effort"] == effort
        and repair.route_ok(worker["route"], effort)
        and stats["reported_model"] == repair.REPORTED
        and worker["returncode"] == 0
        and not worker["error"],
        "invalid repair launch",
    )
    validate_usage(stats)
    require(
        (folder / "prompt.txt").read_bytes() == expected.encode()
        and info["prompt_sha256"] == hs.digest(folder / "prompt.txt")
        and info["patch_sha256"] == hs.digest(folder / "model.patch"),
        "repair changed",
    )
    return info, stats


def inputs(root, source, name):
    rows = run.cohort(name)
    meta = read(root / "experiment.json")
    require(meta == run.manifest(rows, name), "generation inputs changed")
    if name == "original":
        require(source is not None, "original repair directory required")
        # Use the old table only to authenticate the repair and its accounting.
        old = {
            r["task"]: {
                k: r[k]
                for k in ("patch", "run_id", "estimated_usd", "seconds", *prior.USAGE)
            }
            for r in prior.load_csv(prior.DATA)
            if r["stage"] == "low"
        }
        require(set(old) == set(rows), "missing saved low repairs")
    else:
        require(source is None, "fresh workers must come from this experiment")
        source, old = root, {}
    return rows, meta, source, old


def baseline(inst, source, old):
    t = inst["instance_id"]
    low = source / t / "low"
    info, stats = submission(low, inst, "low", prompt(inst))
    if old:
        require(
            old[t]
            == dict(
                patch=info["patch_sha256"],
                **{k: stats[k] for k in old[t] if k != "patch"},
            ),
            "wrong saved repair",
        )
    require(not info["tests_modified"], "initial repair edited tests")
    return (low / "model.patch").read_bytes(), stats


def validate_trial(r):
    require(
        r["state"] in ("red", "green", "unstable", "timeout", "invalid"),
        "unknown check state",
    )
    if r["state"] in ("red", "green"):
        require(
            r.get("repeated") == r["state"] and r["seconds"] > 0 and r["repeat_s"] > 0,
            "missing or inconsistent repeat",
        )


def inspect(root, inst, arm, meta, source, old, execute=False):
    task = inst["instance_id"]
    folder = root / task / arm
    script = run.check(folder, inst, arm, meta)
    patch, _ = baseline(inst, source, old)
    path = folder / "replay.json"
    bind = dict(
        generator=hs.digest(folder / "result.json"),
        patch=replay.digest(patch),
        script=replay.digest(script),
        runner=RUNNER,
        executor=replay.RUNNER,
        public=hs.digest(Path(replay.public.__file__)),
    )
    if not path.exists():
        require(execute, "missing replay")
        original = replay.repeat(inst, b"", script)
        candidate = replay.repeat(inst, patch, script)
        decision = replay.verdict(original["state"], candidate["state"])
        require(hs.digest(Path(__file__)) == RUNNER, "runner changed")
        repair.write_json(
            path,
            dict(
                binding=bind, original=original, candidate=candidate, decision=decision
            ),
        )
        print(task, arm, original["state"], candidate["state"], decision, flush=True)
    data = read(path)
    require(data["binding"] == bind, "replay inputs changed")
    for label in ("original", "candidate"):
        validate_trial(data[label])
    require(
        data["decision"]
        == replay.verdict(data["original"]["state"], data["candidate"]["state"]),
        "replay decision changed",
    )
    return data


def decisions(root, rows, meta, source, old, create=False):
    calls = []
    files = {}
    for task, inst in sorted(rows.items()):
        selected = []
        for arm in run.ARMS:
            r = inspect(root, inst, arm, meta, source, old)
            files[f"{task}/{arm}"] = hs.digest(root / task / arm / "replay.json")
            if r["decision"] == "flag":
                selected.append(arm)
        if selected:
            calls.extend([task, arm] for arm in selected + ["self"])
        files[task] = {
            f: hs.digest(source / task / "low" / f)
            for f in ("worker.json", "result.json")
        }
    random.Random(run.SEED + 1).shuffle(calls)
    record = dict(
        experiment=hs.digest(root / "experiment.json"),
        files=files,
        calls=calls,
        prior=hs.digest(prior.DATA) if old else None,
    )
    path = root / "decisions.json"
    if not path.exists() and create:
        repair.write_json(path, record)
    require(read(path) == record, "routing changed")
    return calls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("original", "fresh"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    root = args.root
    rows, meta, source, old = inputs(root, args.source, args.name)
    pending = [(t, a) for t, a in meta["schedule"] if a in run.ARMS]

    def job(pair):
        t, a = pair
        inspect(root, rows[t], a, meta, source, old, execute=True)

    with ThreadPoolExecutor(args.jobs) as pool:
        deadline = time.monotonic() + 2 * run.launch.TIMEOUT
        while pending:
            ready = [
                (t, a)
                for t, a in pending
                if (root / t / a / "result.json").exists()
                and (source / t / "low/result.json").exists()
            ]
            if not ready:
                require(
                    args.watch and time.monotonic() < deadline,
                    "missing launch " + str(pending[0]),
                )
                time.sleep(5)
                continue
            list(pool.map(job, ready))
            pending = [pair for pair in pending if pair not in ready]
            deadline = time.monotonic() + 2 * run.launch.TIMEOUT
    print(
        len(decisions(root, rows, meta, source, old, create=True)), "revision launches"
    )


if __name__ == "__main__":
    main()
