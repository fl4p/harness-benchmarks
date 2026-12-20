"""Repeat the three outcome-changing pairs. These cases are intentionally selected."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requirement_run as primary
from boundary_report import digest, read, require
from repair_effort import write_json

TASKS = {"django__django-12325", "pytest-dev__pytest-7205", "pytest-dev__pytest-10051"}


def repeat(source, prior, root, jobs, live, export):
    rows, patches, texts, plan = primary.inputs(source, prior)
    subset = [p for p in plan["schedule"] if p[0] in TASKS]
    require(len(subset) == 6, "wrong sample")
    schedule = [
        [n, t, a] for n, order in ((2, subset[::-1]), (3, subset)) for t, a in order
    ]
    meta = dict(parent=plan, schedule=schedule, runner=digest(Path(__file__)))
    stamp = root / "plan.json"
    if live and not stamp.exists():
        root.mkdir(exist_ok=True, parents=True)
        write_json(stamp, meta)
    require(read(stamp) == meta, "changed repeat plan")

    def get(row):
        n, t, a = row
        folder = root / str(n) / t / a
        text = texts[t, a]
        if live and not folder.exists():
            primary.run(folder, rows[t], patches[t], text)
            print("finished", *row, flush=True)
        return primary.collect(folder, text, plan["reviewer"])

    with ThreadPoolExecutor(jobs) as pool:
        records = list(pool.map(get, schedule))
    result = dict(plan=meta, records=records)
    require(primary.inputs(source, prior)[3] == plan, "changed study")
    frozen = root / "frozen.json"
    if live and not frozen.exists():
        write_json(frozen, result)
    require(read(frozen) == result, "changed repeat")
    if export:
        write_json(export, result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("prior", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    p.add_argument("--live", action="store_true")
    p.add_argument("--export", type=Path)
    args = p.parse_args()
    repeat(args.source, args.prior, args.root, args.jobs, args.live, args.export)
