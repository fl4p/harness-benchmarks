"""Separate stability panel selected exclusively by pre-pilot patch replays."""

import csv
import json
from pathlib import Path
import random
import sys

import scope_run as scope


def schedule(ids):
    order = sorted(ids)
    rng = random.Random(scope.SEED + 1)
    rng.shuffle(order)
    first = {t: i % 2 for i, t in enumerate(order)}
    for rep in range(1, 4):
        rng.shuffle(order)
        for t in order:
            for a in scope.ARMS if (rep + first[t]) % 2 else scope.ARMS[::-1]:
                yield [rep, t, a]


def setup(wave):
    scope.setup(wave)
    exp = scope.nr.exp
    instances = exp.load(None)
    selected = json.loads((wave / "tasks.json").read_text())
    if not selected or len(selected) != len(set(selected)):
        raise ValueError("Invalid repeat roster")
    rows = {t: instances[t] for t in selected}
    base = exp.manifest

    def manifest(plan):
        data = base(plan)
        for path in (Path(__file__), wave / "tasks.json"):
            data["hashes"][path.name] = scope.nr.hs.digest(path)
        return data

    exp.manifest = manifest
    exp.load = lambda _: rows
    exp.schedule = schedule
    exp.configure()


if __name__ == "__main__":
    report = sys.argv[1] == "--report"
    root = Path(sys.argv[2 if report else 1]).resolve()
    setup(root.parent)
    if report:
        rows = scope.nr.rules_report.collect(root)
        writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    else:
        scope.nr.exp.run.main()
