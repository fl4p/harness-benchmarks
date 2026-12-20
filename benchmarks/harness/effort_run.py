"""Interleave six DeepSeek 1214 configurations on the historical dsdig suite."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import product
import os
from pathlib import Path
import random
import secrets
import subprocess
import tempfile
import time

import history_run as history
from history_run import h, paired, run

ROUTES = {**history.STANDARD, "ultra": run.ULTRA}
EFFORTS = ("low", "high", "max")
DEADLINES = (120, 240, 480, 900)


def schedule(seed):
    rng = random.Random(seed)
    plan = []
    for rep in range(1, 4):
        issues = list(history.ISSUES)
        rng.shuffle(issues)
        for task in issues:
            arms = list(product(ROUTES, EFFORTS))
            rng.shuffle(arms)
            for model, effort in arms:
                plan.append(
                    dict(
                        order=len(plan) + 1,
                        model=model,
                        effort=effort,
                        variant="base",
                        client="freehand",
                        task=task,
                        repeat=rep,
                    )
                )
    return plan


def hashes():
    return {**history.hashes(), "effort_run.py": h.digest(Path(__file__).read_bytes())}


def settings():
    return {effort: dict(history.profile("ultra"), effort=effort) for effort in EFFORTS}


def attempt(root, job, source, project):
    d = root / f"trial-{job['order']:03d}"
    work = d / "work"
    (work / ".tmp").mkdir(parents=True)
    h.write(work, source)
    cmd, env = history.command(d, job["model"], project, job["task"])
    cmd[cmd.index("--effort") + 1] = job["effort"]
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
                timeout=DEADLINES[-1],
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
    parser.add_argument("--seed", type=int, default=9104)
    parser.add_argument("--jobs", type=int, default=24)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    start = time.monotonic()
    version = history.runtime()
    cal = history.preflight()
    plan = schedule(args.seed)
    print(
        "Calibrated",
        len(cal),
        "issues for",
        len(plan),
        "trials in",
        round(time.monotonic() - start, 1),
        "s",
        flush=True,
    )
    if not args.live:
        return
    if not os.environ.get("FIREWORKS_API_KEY"):
        raise RuntimeError("Fireworks key required")
    root = Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-effort.")).resolve()
    print(root, flush=True)
    project = "fhbench-" + secrets.token_hex(6)
    source = {c["name"]: h.snapshot(c["parent"]) for c in cal}
    for c in cal:
        if h.fingerprint(source[c["name"]]) != c["bad"]["source"]:
            raise ValueError(c["name"])
    paired.save(
        root / "manifest.json",
        dict(
            seed=args.seed,
            jobs=args.jobs,
            timeout=DEADLINES[-1],
            deadlines=list(DEADLINES),
            plan=plan,
            project=project,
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
        futures = [
            pool.submit(attempt, root, j, source[j["task"]], project) for j in plan
        ]
        for i, future in enumerate(as_completed(futures), 1):
            r = future.result()
            if i % 10 == 0 or r["rc"]:
                print(
                    i,
                    r["order"],
                    r["model"],
                    r["effort"],
                    r["rc"],
                    round(time.monotonic() - start, 1),
                    flush=True,
                )


if __name__ == "__main__":
    main()
