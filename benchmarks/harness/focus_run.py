"""Interleave FreeHand brief variants on 52 calibrated historical issues."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random

import boundary_grade as grade
import boundary_report as report
import boundary_route as route
import boundary_run as run
from boundary_report import digest, read, require, USAGE
from repair_effort import submit, write_json

SEED = 181541
READ = (
    "Locate the relevant symbols first. Read just the matching functions or short ranges. "
    "Filter long command output to the relevant lines and failures. Expand only if needed."
)
DECIDE = (
    "Once you have a likely fix, try it and use a focused check to resolve uncertainty. "
    "If the result matches the requirement and the relevant checks pass, finish. "
    "Reconsider alternatives only when you find conflicting evidence."
)
EXTRA = {"stock": "", "read": READ, "decide": DECIDE, "both": READ + "\n" + DECIDE}
PANELS = {
    "high": ("high", tuple(EXTRA)),
    "low": ("low", ("stock", "both")),
    "split": ("low", ("read", "decide")),
}
TRANSCRIPTS = Path.home() / ".local/state/delegate/transcripts"
RUNNER = digest(Path(__file__))


def schedule(tasks, panel):
    arms = PANELS[panel][1]
    rng = random.Random(SEED + list(PANELS).index(panel))
    ids = sorted(tasks)
    rng.shuffle(ids)
    n = len(arms)
    require(
        len(ids) == len(set(ids)) and len(ids) % n == 0 and ids, "unbalanced schedule"
    )
    # Randomized Latin squares. Every block contains every arm once per sweep.
    rounds = [[] for _ in arms]
    for i in range(0, len(ids), n):
        labels = list(arms)
        offsets = list(range(n))
        rng.shuffle(labels)
        rng.shuffle(offsets)
        for sweep, offset in zip(rounds, offsets):
            block = [[ids[i + j], labels[(j + offset) % n]] for j in range(n)]
            rng.shuffle(block)
            sweep.extend(block)
    return sum(rounds, [])


def inputs(previous, source, panel):
    rows = {}
    cohorts = {}
    controls = {}
    hashes = {}
    for cohort in ("original", "fresh"):
        root = previous / cohort
        cases, meta, _, _ = grade.audit(
            root, cohort, source if cohort == "original" else None
        )
        report.controls(root, cases)
        controls[cohort] = digest(root / "controls/calibration.csv")
        hashes.update(meta["hashes"])
        require(not rows.keys() & cases.keys(), "overlap")
        rows.update(cases)
        cohorts.update(dict.fromkeys(cases, cohort))
    require(len(rows) == 52 and digest(Path(__file__)) == RUNNER, "changed inputs")
    hashes.update(
        {
            p.name: digest(p)
            for p in (Path(grade.__file__), Path(route.__file__), Path(__file__))
        }
    )
    return rows, dict(
        schedule=schedule(rows, panel),
        panel=panel,
        effort=PANELS[panel][0],
        seed=SEED,
        cohorts=cohorts,
        controls=controls,
        hashes=hashes,
        model=run.repair.REPORTED,
        prompt=run.repair.PROMPT,
        extra=EXTRA,
        timeout=run.repair.TIMEOUT,
    )


def folder(root, task, arm, effort):
    return root / arm / task / effort


def collect(root, inst, arm, effort, live=False):
    task = inst["instance_id"]
    d = folder(root, task, arm, effort)
    add = EXTRA[arm]
    expected = route.prompt(inst) + ("\n" + add if add else "")
    if live and not d.exists():
        arg = dict(feedback=add, apply=False) if add else None
        status = submit(task, effort, inst, root / arm, arg)
        require(status == "completed", "inspect failed attempt")
    info, stats = route.submission(d, inst, effort, expected)
    require(
        stats["system_sha256"]
        == digest(run.launch.rt.routing.ASSETS / "compact-both.md"),
        "system changed",
    )
    tr = TRANSCRIPTS / stats["run_id"]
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
            for f in ("events.jsonl", "trace/requests.jsonl", "task.md", "prompt.md")
        },
        **{
            k: stats[k]
            for k in ("run_id", "seconds", "estimated_usd", "system_sha256", *USAGE)
        },
    )


def experiment(previous, source, root, panel, jobs=4, live=False):
    rows, plan = inputs(previous, source, panel)
    path = root / "experiment.json"
    if live and not path.exists():
        root.mkdir(exist_ok=True, parents=True)
        write_json(path, plan)
    require(read(path) == plan, "changed plan")

    def get(pair):
        t, a = pair
        return collect(root, rows[t], a, plan["effort"], live)

    with ThreadPoolExecutor(jobs) as pool:
        records = list(pool.map(get, plan["schedule"]))
    require(len({x["run_id"] for x in records}) == len(records), "reused launch")
    require(inputs(previous, source, panel)[1] == plan, "inputs changed")
    frozen = dict(plan=digest(path), records=records)
    stamp = root / "frozen.json"
    if live and not stamp.exists():
        write_json(stamp, frozen)
    require(read(stamp) == frozen, "changed attempts")
    return rows, plan, records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("panel", choices=PANELS)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    experiment(args.previous, args.source, args.root, args.panel, args.jobs, args.live)
