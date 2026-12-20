"""Start complete seeded blocks while later controls are still running."""

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
import time
import adaptive_run as experiment
from boundary_report import require, read, digest


def dispatch(pool, jobs, launch, pending, schedule):
    """Keep the original submission order but refill on any completion."""
    for job in schedule:
        if len(pending) >= jobs:
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                future.result()
            pending.difference_update(done)
        pending.add(pool.submit(launch, job))


def stream(root, jobs, smoke):
    run = root / "repairs"
    run.mkdir(exist_ok=True, parents=True)
    inputs = experiment.inputs(root)
    controls = experiment.controls.candidates()
    tasks = {}
    hashes = {}
    launched = 0
    pending = set()

    def launch(job):
        require(experiment.inputs(root) == inputs, "input drift")
        return experiment.submit(root, run, tasks, job, True)

    with ThreadPoolExecutor(jobs) as pool:
        for t, i in controls.items():
            path = root / "control" / (t + ".json")
            while not path.exists():
                for future in pending:
                    if future.done():
                        future.result()
                time.sleep(5)
            name, hashes[t] = experiment.calibration(root, t, i)
            if name:
                tasks[t] = i | dict(check=name)
            if len(tasks) > launched and len(tasks) % 4 == 0:
                schedule = experiment.design(list(tasks))[2 * launched :]
                block = run / f"block-{launched // 4:02}.json"
                plan = dict(
                    inputs=inputs,
                    screened=hashes.copy(),
                    schedule=[list(e) for e in schedule],
                )
                if not block.exists():
                    experiment.write(block, plan)
                require(read(block) == plan, "changed block")
                if smoke:
                    print(launch(schedule[0]))
                    return
                dispatch(pool, jobs, launch, pending, schedule)
                launched = len(tasks)
                print("scheduled pairs", launched, flush=True)
            if len(tasks) == 100:
                break
        for future in pending:
            future.result()
    require(
        all(digest(root / "control" / (t + ".json")) == h for t, h in hashes.items()),
        "control changed",
    )
    cases, plan = experiment.panel(root, "repairs")
    require(plan["inputs"] == inputs and plan["screened"] == hashes, "screen changed")
    experiment.freeze(root, run, cases, plan, jobs, True, False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--jobs", type=int, choices=(1, 2, 3, 4), default=2)
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--live", required=True, action="store_true")
    a = p.parse_args()
    stream(a.root.resolve(), a.jobs, a.smoke)
