"""Interleave GPT-6 Luna at medium and xhigh, with and without `python`, on the historical dsdig suite.

The baseline study found `python: command not found` in 20 of 60 Luna runs. This runner
separates the effect of reasoning effort from the missing command. The `shim` arms put a
`python` wrapper for the project interpreter first on PATH. Everything else matches
history_run.py: rules, prompt profile, sandbox, timeout and grading.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import product
import os
from pathlib import Path
import random
import subprocess
import tempfile
import time

import history_fixtures as h
import history_run as history
import paired
import run

ROUTES = {"luna": run.LUNA}
EFFORTS = ("medium", "xhigh")
PYTHON = ("none", "shim")
SHIM = ".tmp/bin"


def schedule(seed):
    rng = random.Random(seed)
    plan = []
    for rep in range(1, 4):
        issues = list(history.ISSUES)
        rng.shuffle(issues)
        for task in issues:
            arms = list(product(EFFORTS, PYTHON))
            rng.shuffle(arms)
            for effort, python in arms:
                plan.append(
                    dict(
                        order=len(plan) + 1,
                        model="luna",
                        effort=effort,
                        python=python,
                        variant="base",
                        client="freehand",
                        task=task,
                        repeat=rep,
                    )
                )
    return plan


def hashes():
    return {**history.hashes(), "luna_run.py": h.digest(Path(__file__).read_bytes())}


def settings():
    return {e: dict(history.profile("luna"), effort=e) for e in EFFORTS}


def attempt(root, job, source, project):
    d = root / f"trial-{job['order']:03d}"
    work = d / "work"
    (work / ".tmp").mkdir(parents=True)
    h.write(work, source)
    cmd, env = history.command(d, job["model"], project, job["task"])
    cmd[cmd.index("--effort") + 1] = job["effort"]
    if job["python"] == "shim":
        shim = work / SHIM
        shim.mkdir(parents=True)
        # A symlink would lose the virtualenv, which Python finds beside argv[0].
        (shim / "python").write_text(f'#!/bin/bash\nexec "{h.PY}" "$@"\n')
        (shim / "python").chmod(0o755)
        env["PATH"] = f"{shim}:{env['PATH']}"
    with (d / "log").open("w") as log, (d / "errors").open("w") as err:
        record = dict(job, start_s=time.time())
        start = time.monotonic()
        try:
            rc = subprocess.run(
                cmd,
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=err,
                timeout=history.TIMEOUT,
            ).returncode
        except subprocess.TimeoutExpired:
            rc = 124
        elapsed = time.monotonic() - start
        record.update(wall_s=round(elapsed, 3), end_s=time.time(), rc=rc)
    paired.save(d / "result", [rc, elapsed])
    paired.save(d / "record.tmp", record)
    (d / "record.tmp").rename(d / "record.json")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=9105)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    start = time.monotonic()
    version = history.runtime()
    cal = history.preflight()
    plan = schedule(args.seed)
    print("Calibrated", len(cal), "issues for", len(plan), "trials in",
          round(time.monotonic() - start, 1), "s", flush=True)
    if not args.live:
        return
    run.credentials()
    root = Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-luna.")).resolve()
    print(root, flush=True)
    source = {c["name"]: h.snapshot(c["parent"]) for c in cal}
    for c in cal:
        if h.fingerprint(source[c["name"]]) != c["bad"]["source"]:
            raise ValueError(c["name"])
    paired.save(
        root / "manifest.json",
        dict(
            seed=args.seed,
            jobs=args.jobs,
            timeout=history.TIMEOUT,
            luna_arms=dict(efforts=list(EFFORTS), python=list(PYTHON), shim=SHIM),
            plan=plan,
            project=None,
            issues=history.ISSUES,
            rules=history.RULES,
            calibration=cal,
            hashes=hashes(),
            runtime=version,
            models=ROUTES,
            settings=settings(),
        ),
    )
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = [pool.submit(attempt, root, j, source[j["task"]], None) for j in plan]
        for i, future in enumerate(as_completed(futures), 1):
            r = future.result()
            if i % 10 == 0 or r["rc"]:
                print(i, r["order"], r["effort"], r["python"], r["rc"],
                      round(time.monotonic() - start, 1), flush=True)


if __name__ == "__main__":
    main()
