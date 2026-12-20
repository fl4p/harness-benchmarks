"""Issue-paired marginal effects and complete-issue sensitivity from exported data."""

import csv
from pathlib import Path
import random
from statistics import quantiles
import sys


def effects(rows, drop_incomplete=False):
    skip = (
        {r["task"] for r in rows if not r["estimated_usd"]}
        if drop_incomplete
        else set()
    )
    for factor, positions in (("prompt", (1, "compact")), ("runtime", (0, "fh"))):
        tasks = {}
        for row in rows:
            if row["task"] in skip:
                continue
            k = int(row["arm"].split("-")[positions[0]] == positions[1])
            group = tasks.setdefault(row["task"], [[0] * 4, [0] * 4])[k]
            for i, v in enumerate(
                [
                    float(row["observed_usd"]),
                    int(row["passed"] == "True"),
                    int(row["requests"]),
                    int(row["tools"]),
                ]
            ):
                group[i] += v

        def contrasts(sample):
            a, b = [
                [sum(tasks[t][k][i] for t in sample) for i in range(4)] for k in (0, 1)
            ]
            return (
                100 * (a[0] * b[1] / (a[1] * b[0]) - 1),
                100 * (a[1] - b[1]) / (6 * len(sample)),
                100 * (a[2] / b[2] - 1),
                100 * (a[3] / b[3] - 1),
            )

        rng = random.Random(20261218)
        ids = sorted(tasks)
        boot = list(
            zip(*(contrasts(rng.choices(ids, k=len(ids))) for _ in range(20000)))
        )
        print(len(ids), factor)
        for label, point, draws in zip(
            ("USD/pass %", "passes pp", "requests %", "tools %"), contrasts(ids), boot
        ):
            q = quantiles(draws, n=40, method="inclusive")
            print(label, round(point, 3), round(q[0], 3), round(q[-1], 3))


if __name__ == "__main__":
    with Path(sys.argv[1]).open() as source:
        rows = list(csv.DictReader(source))
    effects(rows)
    effects(rows, True)
