"""Fresh low-effort Stock/Shell confirmation on the 16 additional issues."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random

from boundary_report import digest, read, require
import bundle_run as trial

SEED = 212007
RUNNER = digest(Path(__file__))


def inputs(previous, source):
    rows, plan = trial.inputs(previous, source, "low")
    ids = sorted(t for t, c in plan["cohorts"].items() if c == "fresh")
    require(
        len(ids) == 16 and RUNNER == digest(Path(__file__)), "changed repeat inputs"
    )
    rng = random.Random(SEED)
    rng.shuffle(ids)
    arms = ["stock", "shell"] * 8
    rng.shuffle(arms)
    first = [[t, a] for t, a in zip(ids, arms)]
    second = [[t, "stock" if a == "shell" else "shell"] for t, a in first]
    plan.update(
        panel="repeat",
        seed=SEED,
        cohorts=dict.fromkeys(ids, "fresh"),
        schedule=first + second,
    )
    plan["hashes"][Path(__file__).name] = RUNNER
    return {t: rows[t] for t in ids}, plan


def experiment(previous, source, root, jobs=4, live=False):
    issues, plan = inputs(previous, source)
    path = root / "experiment.json"
    if live and not path.exists():
        root.mkdir(exist_ok=True, parents=True)
        trial.write_json(path, plan)
    require(read(path) == plan, "changed repeat plan")

    def get(pair):
        t, a = pair
        return trial.collect(root, issues[t], a, "low", live)

    with ThreadPoolExecutor(jobs) as pool:
        records = list(pool.map(get, plan["schedule"]))
    require(
        len({x["run_id"] for x in records}) == 32
        and inputs(previous, source)[1] == plan,
        "invalid repeat",
    )
    frozen = dict(plan=digest(path), records=records)
    stamp = root / "frozen.json"
    if live and not stamp.exists():
        trial.write_json(stamp, frozen)
    require(read(stamp) == frozen, "changed repeat attempts")
    return issues, plan, records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    experiment(args.previous, args.source, args.root, args.jobs, args.live)
