"""Standard high throughput across five queue widths in forward and reverse order."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import secrets
import tempfile
import time

import effort_run as exp
import focused
import paired
import run
import tune_tasks

CASES = {c["name"]: c for c in paired.SUITE + tune_tasks.CASES}
WIDTHS = (1, 4, 8, 16, 32)
PROFILE = exp.settings()["high"]


def schedule(seed):
    rng = random.Random(seed)
    levels = list(WIDTHS)
    rng.shuffle(levels)
    plan = []
    for rep, widths in enumerate((levels, levels[::-1]), 1):
        tasks = list(CASES)
        rng.shuffle(tasks)
        for width in widths:
            for task in tasks:
                plan.append(
                    dict(
                        order=len(plan) + 1,
                        model="direct",
                        client="freehand",
                        task=task,
                        group=CASES[task]["group"],
                        variant="base",
                        repeat=rep,
                        width=width,
                    )
                )
    return plan


def manifest(seed):
    files = [
        "fleet_run.py",
        "paired_tasks.py",
        "paired_tests.py",
        "paired_extra.py",
        "tune_tasks.py",
    ]
    return dict(
        plan=schedule(seed),
        seed=seed,
        models=exp.history.STANDARD,
        profile=PROFILE,
        timeout=paired.TIMEOUT,
        runtime=exp.history.runtime(),
        fixtures=exp.h.digest(json.dumps(CASES, sort_keys=True).encode()),
        hashes={
            **exp.hashes(),
            **{f: exp.h.digest((run.HERE / f).read_bytes()) for f in files},
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--seed", type=int, default=9106)
    args = parser.parse_args()
    os.umask(0o077)
    focused.check_policy()
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(paired.calibrate, CASES.values()))
    m = manifest(args.seed)
    print("Validated", len(CASES), "tasks", len(m["plan"]), "attempts", flush=True)
    if not args.live:
        return
    if not os.environ.get("FIREWORKS_API_KEY"):
        raise RuntimeError("Fireworks key required")
    root = Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-fleet.")).resolve()
    print(root, flush=True)
    m["project"] = "fhbench-" + secrets.token_hex(6)
    paired.save(root / "manifest.json", m)
    paired.CASES.update(CASES)
    normal = run.freehand
    run.policy = focused.policy

    def launcher(d, client, env, *rest):
        cmd = normal(d, client, env, *rest, effort_override="high")
        cmd[1] = str(run.HERE / "tune_meter.py")
        cfg = d / "fh/config.json"
        paired.save(cfg, dict(run.read(cfg), status_line=True))
        paired.save(
            d / "fh/worker-prompts.json", {m["models"]["direct"]: PROFILE["text"]}
        )
        env["FH_BENCH_PROJECT"] = m["project"]
        return cmd

    run.freehand = launcher
    windows = []
    for i in range(0, len(m["plan"]), len(CASES)):
        block = m["plan"][i : i + len(CASES)]
        width = block[0]["width"]
        print("starting", i + 1, width, flush=True)
        start = time.monotonic()
        with ThreadPoolExecutor(width) as pool:
            rows = list(pool.map(lambda j: paired.dispatch(root, j), block))
        elapsed = time.monotonic() - start
        windows.append(dict(width=width, repeat=block[0]["repeat"], elapsed=elapsed))
        paired.save(root / "windows.json", windows)
        print(
            "finished",
            i + 1,
            width,
            round(elapsed, 2),
            sum(r["grade"] == "pass" for r in rows),
            [r["order"] for r in rows if r.get("error")],
            flush=True,
        )


if __name__ == "__main__":
    main()
