"""Interleaved four-harness comparison on the calibrated historical repairs."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import random
import subprocess as sp
import time

import four_native as native
import historical_suite as hs
import swebench_bench as swe
import swebench_container_runtime as rt

ARMS = ("pi-minimal", "freehand-compact-both", "dsh", "openhands")
MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1214"
PREFIX = (
    "Implement the scoped change and run a focused check. Report changed paths and verification. "
    "Use /bin/bash. Work inside /testbed. Use /tmp for scratch. "
    "No network, commits, delegation or access to secrets.\n\n"
)


def schedule(tasks):
    rng = random.Random(20261218)
    for rep in range(1, 4):
        order = sorted(tasks)
        rng.shuffle(order)
        for i in range(0, len(order), 4):
            arms = list(ARMS)
            rng.shuffle(arms)
            for shift in range(4):
                for j, task in enumerate(order[i : i + 4]):
                    yield rep, task, arms[(j + shift) % 4]


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def start(name, inst, volume):
    sp.run(
        [
            "podman",
            "run",
            "-d",
            "--rm",
            "--network=none",
            "--pull=never",
            "--cpus=2",
            "--memory=4g",
            "--name",
            name,
            "-v",
            volume + ":/opt/arms:ro",
            inst["image"],
            "sleep",
            "infinity",
        ],
        check=True,
        capture_output=True,
    )
    sp.run(
        [
            "podman",
            "exec",
            name,
            "/bin/bash",
            "-ec",
            rt.historical_checkout(inst["base_commit"])
            + "git config status.showUntrackedFiles all\ngit config status.renames false\n",
        ],
        check=True,
        capture_output=True,
    )


def grade(inst, patch, tests, status):
    if tests or not patch.strip() or status != "completed":
        return {
            "passed": False,
            "reason": "test edit"
            if tests
            else "empty patch"
            if not patch.strip()
            else status,
        }
    return hs.grade(inst, patch, 300)


def trial(key, inst, root, volume, smoke):
    rep, task, arm = key
    folder = root / str(rep) / task / arm
    folder.mkdir(parents=True, exist_ok=False)
    brief = swe.PROMPT_CONTAINER_TMPL.format(
        repo=inst["repo"], instance_id=task, problem_statement=inst["problem_statement"]
    )
    if smoke:
        brief = "Run exactly one Bash tool call: pwd && python -V && git status --porcelain. Answer with the path and Python version. Make no changes."
    (folder / "task.txt").write_text(PREFIX + brief)
    name = rt.make_container_name("four")
    print("start", key, name, flush=True)
    t0 = time.monotonic()
    try:
        start(name, inst, volume)
        if arm in ("dsh", "openhands"):
            stats, rc, errors = native.native(
                name, arm, PREFIX + brief, folder, 120 if smoke else 900
            )
        else:
            conf = swe.ARMS[arm]
            answer, route, stats, rc, error = rt.run_container_worker(
                container_name=name,
                harness=conf["harness"],
                prompt_name=conf["prompt"],
                brief=brief,
                timeout=120 if smoke else 900,
            )
            errors = [error] if error else []
            (folder / "answer.md").write_text(answer or "")
        write(folder / "worker.json", dict(stats=stats, rc=rc, errors=errors))
        patch, files, tests = rt.extract_container_patch(
            name, list(inst["test_files"]), swe.is_test_path
        )
        (folder / "model.patch").write_text(patch)
    finally:
        rt.stop_trial_container(name)
    status = (
        "timeout"
        if rc == 124
        else "error"
        if (
            rc
            or (smoke and (not stats.get("tools") or files))
            or errors
            or stats.get("reported_model") != MODEL
            or stats.get("estimated_usd") is None
        )
        else "completed"
    )
    result = dict(
        rep=rep,
        task=task,
        arm=arm,
        status=status,
        tests_modified=tests,
        files=files,
        worker_s=round(time.monotonic() - t0, 3),
        patch_sha256=hs.digest(folder / "model.patch"),
        stats=stats,
    )
    if not smoke:
        outcome = grade(inst, patch, tests, status)
        write(folder / "grade.json", outcome)
        if outcome.get("infrastructure_error"):
            result["status"] = "grade_error"
        result["passed"] = outcome["passed"]
    write(folder / "result.json", result)
    print(
        "finish",
        key,
        result["status"],
        result.get("passed"),
        stats.get("estimated_usd"),
        errors,
        flush=True,
    )
    return result["status"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--volume", default="four1218")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=ARMS)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    rows = hs.load(swe.DEFAULT_PARQUET)
    plan = list(schedule(rows))
    if args.smoke:
        plan = [(0, sorted(rows)[0], arm) for arm in ARMS]
    manifest = dict(
        plan=plan,
        model=MODEL,
        effort="high",
        volume=args.volume,
        hashes=hs.fingerprints()
        | {
            p.name: hs.digest(p)
            for p in [
                Path(swe.__file__),
                Path(rt.telemetry.__file__),
                Path(rt.delegate_runtime.__file__),
                *(
                    Path(__file__).with_name(f"four_{n}.py")
                    for n in ("run", "bridge", "native", "deepseek", "openhands")
                ),
            ]
        },
    )
    root = args.root.resolve()
    pending = []
    for rep, t, a in plan:
        if a not in args.arms:
            continue
        folder = root / str(rep) / t / a
        if folder.exists():
            if json.loads((folder / "result.json").read_text())["status"] not in (
                "completed",
                "timeout",
            ):
                raise ValueError(f"Inspect failed attempt {folder}")
        else:
            pending.append((rep, t, a))
    print(len(pending), "pending of", len(plan), flush=True)
    if not args.live:
        return
    root.mkdir(parents=True, exist_ok=True)
    path = root / "manifest.json"
    if path.exists():
        if json.loads(path.read_text()) != json.loads(json.dumps(manifest)):
            raise ValueError("Changed benchmark")
    else:
        write(path, manifest)
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = [
            pool.submit(trial, k, rows[k[1]], root, args.volume, args.smoke)
            for k in pending[: args.limit]
        ]
        try:
            for f in as_completed(futures):
                if f.result() in ("error", "grade_error"):
                    raise RuntimeError("Inspect trial failure")
        finally:
            for f in futures:
                f.cancel()


if __name__ == "__main__":
    main()
