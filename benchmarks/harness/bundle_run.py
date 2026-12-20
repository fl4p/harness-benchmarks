"""Interleave three ways of scheduling Bash reads on calibrated repair issues."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random

import focus_run as base
from boundary_report import digest, read, require, USAGE
from repair_effort import submit, write_json

SEEDS = {"high": 184426, "low": 184427}
MULTI = (
    "When you already need several independent read-only checks, issue them as "
    "separate Bash calls in the same response. Wait for results before any dependent step. "
    "Do not add speculative checks."
)
SHELL = (
    "When you already need several independent read-only checks, combine them in "
    "one Bash call with clearly separated output. Wait for results before any dependent step. "
    "Do not add speculative checks."
)
EXTRA = {"stock": "", "multi": MULTI, "shell": SHELL}
RUNNER = digest(Path(__file__))


def schedule(tasks, effort):
    """Shuffle blocks and rotate treatments across three sweeps."""
    rng = random.Random(SEEDS[effort])
    ids = sorted(tasks)
    require(ids and len(ids) == len(set(ids)), "missing or repeated issues")
    rng.shuffle(ids)
    n = len(EXTRA)
    rounds = [[] for _ in EXTRA]
    for i in range(0, len(ids), n):
        block = ids[i : i + n]
        arms = list(EXTRA)
        rng.shuffle(arms)
        offsets = list(range(n))
        rng.shuffle(offsets)
        for sweep, offset in zip(rounds, offsets):
            pairs = [[t, arms[(j + offset) % n]] for j, t in enumerate(block)]
            rng.shuffle(pairs)
            sweep.extend(pairs)
    return sum(rounds, [])


def inputs(previous, source, effort):
    issues, plan = base.inputs(previous, source, effort)
    require(digest(Path(__file__)) == RUNNER, "runner changed")
    plan.update(
        panel=effort, seed=SEEDS[effort], extra=EXTRA, schedule=schedule(issues, effort)
    )
    plan["hashes"][Path(__file__).name] = RUNNER
    return issues, plan


def collect(root, inst, arm, effort, live):
    task = inst["instance_id"]
    d = base.folder(root, task, arm, effort)
    add = EXTRA[arm]
    expected = base.route.prompt(inst) + ("\n" + add if add else "")
    if live and not d.exists():
        arg = dict(feedback=add, apply=False) if add else None
        status = submit(task, effort, inst, root / arm, arg)
        require(status == "completed", "inspect failed attempt")
    info, stats = base.route.submission(d, inst, effort, expected)
    require(
        stats["system_sha256"]
        == digest(base.run.launch.rt.routing.ASSETS / "compact-both.md"),
        "system changed",
    )
    tr = base.TRANSCRIPTS / stats["run_id"]
    return dict(
        task=task,
        arm=arm,
        patch=info["patch_sha256"],
        prompt=info["prompt_sha256"],
        evidence={
            f: digest(d / f) for f in ("answer.md", "worker.json", "result.json")
        },
        trace={
            f: digest(tr / f)
            for f in (
                "events.jsonl",
                "trace/requests.jsonl",
                "trace/blobs.jsonl",
                "task.md",
                "prompt.md",
            )
        },
        **{
            k: stats[k]
            for k in ("run_id", "seconds", "estimated_usd", "system_sha256", *USAGE)
        },
    )


def experiment(previous, source, root, effort, jobs=4, live=False):
    issues, plan = inputs(previous, source, effort)
    path = root / "experiment.json"
    if live and not path.exists():
        root.mkdir(exist_ok=True, parents=True)
        write_json(path, plan)
    require(read(path) == plan, "changed plan")

    def get(pair):
        t, a = pair
        return collect(root, issues[t], a, effort, live)

    with ThreadPoolExecutor(jobs) as pool:
        records = list(pool.map(get, plan["schedule"]))
    require(len({x["run_id"] for x in records}) == len(records), "reused launch")
    require(inputs(previous, source, effort)[1] == plan, "inputs changed")
    frozen = dict(plan=digest(path), records=records)
    stamp = root / "frozen.json"
    if live and not stamp.exists():
        write_json(stamp, frozen)
    require(read(stamp) == frozen, "changed attempts")
    return issues, plan, records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("effort", choices=SEEDS)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    experiment(args.previous, args.source, args.root, args.effort, args.jobs, args.live)
