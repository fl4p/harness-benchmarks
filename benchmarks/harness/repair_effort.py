"""Paired historical repair attempts. No hidden grading in the launch process."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import random
import subprocess
import time

import historical_suite as hs
import swebench_bench as swe
import swebench_container_runtime as rt

SEED = 20261218
MODEL = "fireworks/deepseek-1214"
REPORTED = "accounts/fireworks/models/deepseek-v4p1-flash-1214"
PROMPT = "compact-both"
TIMEOUT = 900
RULE = (
    "One independent high revision on a missing/invalid patch, test edits or a "
    "failed public issue reproduction. Use the existing source patch and visible feedback. "
    "No routing by held-out outcomes. Score the last attempt. Setup failures are unverified."
)


def schedule(ids):
    """Shuffle tasks and counterbalance first effort, in randomized blocks of four."""
    rng = random.Random(SEED)
    ids = sorted(ids)
    rng.shuffle(ids)
    first, second = [], []
    for j in range(0, len(ids), 4):
        efforts = ["low", "high"] * 2
        rng.shuffle(efforts)
        for task, effort in zip(ids[j : j + 4], efforts):
            first.append([task, effort])
            second.append([task, "low" if effort == "high" else "high"])
    return first + second


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def route_ok(route, effort):
    return all(
        route.get(k) == v
        for k, v in dict(
            harness="freehand",
            prompt=PROMPT,
            effort=effort,
            model=REPORTED,
            provider="fireworks",
            web="offline",
        ).items()
    )


def submit(task, stage, inst, root, revision=None):
    folder = root / task / stage
    folder.mkdir(parents=True, exist_ok=False)
    effort = "low" if stage == "low" else "high"
    brief = swe.PROMPT_CONTAINER_TMPL.format(
        repo=inst["repo"], instance_id=task, problem_statement=inst["problem_statement"]
    )
    if revision is not None:
        brief += "\n" + revision["feedback"]
    (folder / "prompt.txt").write_text(brief)
    name = rt.make_container_name("eff36")
    print("start", task, stage, name, flush=True)
    t0 = time.monotonic()
    rt.start_trial_container(inst["image"], name, base_commit=inst["base_commit"])
    try:
        if revision is not None and revision["apply"]:
            subprocess.run(
                [
                    "podman",
                    "exec",
                    "-i",
                    "-w",
                    "/testbed",
                    name,
                    "git",
                    "apply",
                    "--whitespace=nowarn",
                    "-",
                ],
                input=(folder.parent / "low/model.patch").read_bytes(),
                check=True,
            )
        started = time.time()
        answer, route, stats, rc, error = rt.run_container_worker(
            container_name=name,
            harness="freehand",
            prompt_name=PROMPT,
            brief=brief,
            model_spec=MODEL,
            effort=effort,
            timeout=TIMEOUT,
        )
        elapsed = time.time() - started
        write_json(
            folder / "worker.json",
            dict(
                stats=stats,
                route=route,
                returncode=rc,
                error=error,
                started=started,
                elapsed=elapsed,
            ),
        )
        (folder / "answer.md").write_text(answer or "")
        patch, files, tests = rt.extract_container_patch(name, [], swe.is_test_path)
        (folder / "model.patch").write_text(patch)
    finally:
        rt.stop_trial_container(name)
    if not route_ok(route, effort):
        raise RuntimeError(f"Unexpected route for {task} {stage}")
    status = (
        "timeout"
        if rc == 124
        else ("error" if rc or error or not stats else "completed")
    )
    row = dict(
        task=task,
        stage=stage,
        effort=effort,
        status=status,
        files=files,
        tests_modified=tests,
        patch_sha256=hs.digest(folder / "model.patch"),
        prompt_sha256=hs.digest(folder / "prompt.txt"),
        total_s=round(time.monotonic() - t0, 3),
    )
    write_json(folder / "result.json", row)
    print(
        "end",
        task,
        stage,
        status,
        round(elapsed, 1),
        stats.get("tools"),
        stats.get("estimated_usd"),
        flush=True,
    )
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--revisions", action="store_true")
    args = parser.parse_args()
    root = args.out
    rows = hs.load(swe.DEFAULT_PARQUET)
    for effort in ["low", "high"]:
        route, _ = rt.resolve_worker_route(
            harness="freehand", prompt_name=PROMPT, model_spec=MODEL, effort=effort
        )
        if not route_ok(route, effort):
            raise RuntimeError("Unexpected route")
    for image in {r["image"] for r in rows.values()}:
        swe.ensure_image_present(image)
    plan = schedule(rows)
    manifest = dict(
        schedule=plan,
        model=MODEL,
        reported=REPORTED,
        prompt=PROMPT,
        seed=SEED,
        timeout=TIMEOUT,
        rule=RULE,
        hashes=hs.fingerprints() | {Path(__file__).name: hs.digest(Path(__file__))},
    )
    path = root / "experiment.json"
    if path.exists():
        if json.loads(path.read_text()) != manifest:
            raise ValueError("Inputs changed since the first launch")
    elif not args.revisions:
        root.mkdir(exist_ok=True, parents=True)
        write_json(path, manifest)
    else:
        raise ValueError("Missing baseline")
    decisions = {}
    if args.revisions:
        decisions = json.loads((root / "decisions.json").read_text())
        if set(decisions) != set(rows):
            raise ValueError("Incomplete decision record")
        plan = [
            [t, "revision"] for t, e in plan if e == "low" and decisions[t]["escalate"]
        ]
        for task in decisions:
            if decisions[task]["patch_sha256"] != hs.digest(
                root / task / "low/model.patch"
            ):
                raise ValueError("Low patch changed after routing")
    pending = []
    for t, e in plan:
        folder = root / t / e
        result = folder / "result.json"
        if result.exists():
            if json.loads(result.read_text())["status"] == "error":
                raise ValueError(
                    f"Inspect and archive failed attempt before retrying {folder}"
                )
        elif folder.exists():
            raise ValueError(f"Check incomplete attempt {folder}")
        else:
            pending.append((t, e))
    print(len(pending), "pending of", len(plan), "jobs", args.jobs, flush=True)
    if not args.live:
        return
    errors = []
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = {
            pool.submit(submit, t, e, rows[t], root, decisions.get(t)): (t, e)
            for t, e in pending
        }
        for fut in as_completed(futures):
            try:
                if fut.result() == "error":
                    errors.append(futures[fut])
            except Exception as exc:
                print(futures[fut], str(exc)[:240], flush=True)
                errors.append(futures[fut])
            if len(errors) >= 3:
                for other in futures:
                    other.cancel()
                break
    if errors:
        raise SystemExit(f"Inspect {errors}")


if __name__ == "__main__":
    main()
