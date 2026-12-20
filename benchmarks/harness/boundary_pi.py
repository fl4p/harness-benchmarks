"""Supplementary different-caller reviews of the 36 prior low repairs by minimal Pi."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import subprocess

import boundary_run as run
import historical_suite as hs
from repair_effort import write_json
from repair_effort_report import read, require, validate_usage
import verification_replay as replay
import verification_run as launch

OLD = "Check the relevant caller or boundary."
NEW = """Trace the behavior to a shared operation. Also test a DIFFERENT supported caller or API boundary than the issue example, with an independent observable assertion that would catch a fix limited to the reported call site. If no second caller exists, test the nearest distinct public path or compatibility case. Name both paths and what you checked."""
RULE = "Count Pi verdicts as given. Only a FLAG with a witness that fails twice on the candidate can trigger one targeted revision. Never route with reference or hidden results."


def prompt(inst):
    require(launch.REVIEW.count(OLD) == 1, "old instruction changed")
    return launch.brief(inst, False).replace(OLD, NEW, 1)


def experiment(source, root, create=False):
    rows, patches = launch.material(source)
    meta = launch.manifest(rows)
    order = sorted(rows)
    random.Random(run.SEED + 2).shuffle(order)
    meta.update(
        schedule=order,
        seed=run.SEED + 2,
        rules=RULE,
        reviewer=hs.digest(Path(__file__)),
    )
    path = root / "experiment.json"
    if create and not path.exists():
        root.mkdir(exist_ok=True, parents=True)
        write_json(path, meta)
    require(read(path) == meta, "changed Pi experiment")
    return rows, {t: patches[t, "low"] for t in rows}, meta


def review(folder, inst, patch):
    folder.mkdir()
    text = prompt(inst)
    (folder / "prompt.txt").write_bytes(text.encode())
    route, conn = launch.select(False)
    rt = launch.rt
    name = rt.make_container_name("caller-pi")
    rt.start_trial_container(inst["image"], name, base_commit=inst["base_commit"])
    try:

        def command(*args, data=None):
            return subprocess.check_output(
                ["podman", "exec", "-i", "-w", "/testbed", name, *args],
                input=data,
                timeout=45,
            )

        command("git", "apply", "--index", "--whitespace=nowarn", "-", data=patch)
        before = command("git", "diff", "--binary", "HEAD")
        require(before, "missing patch")
        answer, stats, error = launch.agent(name, route, conn, text)
        write_json(folder / "worker.json", dict(stats=stats, route=route, error=error))
        (folder / "answer.md").write_text(answer)
        unchanged = before == command("git", "diff", "--binary", "HEAD")
        script = command(
            "/bin/bash",
            "-ec",
            "if [[ -f /tmp/check.py && ! -L /tmp/check.py ]]; then head -c 100001 /tmp/check.py; fi",
        )
        (folder / "check.py").write_bytes(script)
    finally:
        rt.stop_trial_container(name)
    require(not error, "incomplete review")
    decision = launch.decision(answer) if unchanged else "unknown"
    write_json(
        folder / "result.json",
        dict(
            task=inst["instance_id"],
            patch=replay.digest(patch),
            unchanged=unchanged,
            decision=decision,
            files={p.name: hs.digest(p) for p in sorted(folder.iterdir())},
        ),
    )
    print(inst["instance_id"], decision, stats["seconds"], len(script), flush=True)


def check(folder, inst, patch, meta):
    r = read(folder / "result.json")
    worker = read(folder / "worker.json")
    stats = worker["stats"]
    require(
        not worker["error"]
        and worker["route"] == meta["routes"][1]
        and stats["reported_model"] == launch.REPORTED,
        "review route",
    )
    validate_usage(stats)
    require(
        r["task"] == inst["instance_id"]
        and r["patch"] == replay.digest(patch)
        and type(r["unchanged"]) is bool
        and (folder / "prompt.txt").read_bytes() == prompt(inst).encode()
        and r["files"]
        == {
            k: hs.digest(folder / k)
            for k in ("worker.json", "check.py", "prompt.txt", "answer.md")
        },
        "changed reviewer inputs",
    )
    d = (
        launch.decision((folder / "answer.md").read_text())
        if r["unchanged"]
        else "unknown"
    )
    require(r["decision"] == d, "changed Pi verdict")
    return d, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    rows, patches, meta = experiment(args.source, args.root, True)
    pending = []
    for t in meta["schedule"]:
        folder = args.root / t
        if folder.exists():
            check(folder, rows[t], patches[t], meta)
        else:
            pending.append(t)
    print(len(pending), "pending", flush=True)

    def job(t):
        folder = args.root / t
        review(folder, rows[t], patches[t])
        check(folder, rows[t], patches[t], meta)

    if args.live:
        with ThreadPoolExecutor(args.jobs) as pool:
            list(pool.map(job, pending[: args.limit]))


if __name__ == "__main__":
    main()
