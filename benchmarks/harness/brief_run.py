"""One low-effort FreeHand launch per trial, paired in randomized repository blocks."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import random
import subprocess
import time

import brief_cases as cases
from brief_cases import r, repair
from worker_recovery import tree
import worker_replay_audit as meter

ARMS = ("stock", "brief")
REPOS = ("dsdig", "layout", "caps")
EXTRA = "Check how existing callers use the changed code, preserve return types and backward compatibility, and verify a boundary case beyond the examples."


def jobs(repo):
    rng = random.Random("brief-121422-" + repo)
    keys = sorted(cases.specs(repo))
    if len(keys) != 10:
        raise ValueError("Expected ten repairs")
    for rnd in range(1, 4):
        rng.shuffle(keys)
        for i, key in enumerate(keys):
            for arm in ARMS[:: 1 if i % 2 else -1]:
                yield (key, rnd, arm)


def prompt(f, arm):
    task = (
        r.delegate.task_scope("worker", "native")
        + " Use /bin/bash. Work offline. No commits. "
        + f.issue
        + f" Edit only .py source under {f.prefix} Keep existing behavior outside this fix."
    )
    if arm == "brief":
        task += " " + EXTRA
    return repair.assignment(task, cases.PUBLIC)


def trial(base, repo, key, rnd, arm):
    root = base / repo / key
    f = cases.fixture(repo, key)
    meta = r.load(root / "calibration")
    if not cases.identity(f).items() <= meta.items():
        raise ValueError(f"Fixture changed {root}")
    out = root / str(rnd) / arm
    if (out / "finished").exists():
        return
    work = out / "work"
    task = prompt(f, arm)
    route = r.route("fh-low")
    con = r.routing.connection(route, {}, r.load(Path.home() / ".pi/agent/models.json"))
    out.mkdir(parents=True)
    r.h.write(work, f.starter)
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    r.save(
        out / "launch",
        dict(
            route=route,
            initial=meta["starter"],
            task=r.h.digest(task.encode()),
            trial=[repo, key, rnd, arm],
            start=time.time(),
            calibration=r.h.digest((root / "calibration").read_bytes()),
        ),
    )
    stats = {}
    try:
        answer, stats = r.telemetry.execute(
            lambda: r.runtime.run(
                route, con, work, work, task, stats, cases.python(base)
            ),
            route,
            "codex",
            True,
            stats,
        )
        (out / "answer").write_text(answer)
    finally:
        r.save(out / "stats", stats)
    if any(p.is_symlink() for p in work.rglob("*")):
        raise ValueError("Unexpected symlink")
    files = tree(work)
    r.h.write(out / "submission", files)
    meter.verify(
        stats, r.telemetry.access(strict=True)[stats["run_id"]], "fh-low", None
    )
    r.save(
        out / "finished",
        dict(
            submission=r.h.fingerprint(files),
            run=stats["run_id"],
            launch=r.h.digest((out / "launch").read_bytes()),
        ),
    )
    print(repo, key, rnd, arm, stats["seconds"], stats["tools"], flush=True)


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base", type=Path)
    ap.add_argument("repo", choices=REPOS)
    ap.add_argument("-j", type=int, default=10)
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    base = args.base.resolve()
    schedule = list(jobs(args.repo))
    if not args.live:
        for j in schedule:
            print(*j)
        return
    for k in cases.specs(args.repo):
        if not (base / args.repo / k / "calibration").is_file():
            raise ValueError(f"Missing calibration {k}")
    with ThreadPoolExecutor(args.j) as pool:
        futures = {pool.submit(trial, base, args.repo, *j): j for j in schedule}
        for fut in as_completed(futures):
            if fut.exception():
                print("ERROR", futures[fut], str(fut.exception())[-250:], flush=True)
        if any(f.exception() for f in futures):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
