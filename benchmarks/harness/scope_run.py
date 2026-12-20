"""Fresh compact-both vs scope discovery, using frozen non-Django controls."""

import csv
from pathlib import Path
import random
import sys

import neighbor_run as nr

ADDITION = (
    "Before editing, trace the reported behavior to its implementation. Look for "
    "other entry points or parallel implementations that share the same contract. "
    "Use project evidence to decide which are affected. Check each affected path "
    "and keep unrelated behavior unchanged. If one shared fix covers them, prefer it."
)
SEED = 20261220
ARMS = ("both", "scope")


def schedule(ids):
    order = sorted(ids)
    random.Random(SEED).shuffle(order)
    for i, t in enumerate(order):
        for a in ARMS[::-1] if i % 2 else ARMS:
            yield [1, t, a]


def setup(wave):
    nr.configure(wave)
    exp = nr.exp
    exp.ARMS = ARMS
    exp.PROMPTS["scope"] = exp.PROMPTS["both"] + "\n\n" + ADDITION
    exp.schedule = schedule
    base = exp.manifest

    def manifest(plan):
        result = base(plan)
        result["hashes"][Path(__file__).name] = nr.hs.digest(Path(__file__))
        return result

    exp.manifest = manifest
    exp.configure()


if __name__ == "__main__":
    report = sys.argv[1] == "--report"
    root = Path(sys.argv[2 if report else 1]).resolve()
    setup(root.parent)
    if report:
        rows = nr.rules_report.collect(root)
        writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    else:
        nr.exp.run.main()
