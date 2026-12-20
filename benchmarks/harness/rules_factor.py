"""Fresh factorial replication of compact FreeHand's two decision paragraphs."""

import csv
import json
from pathlib import Path
import random
import sys

from rules_nondjango import exp, load, manifest, report

ARMS = ("plain", "edit", "group", "both")


def schedule(ids):
    rng = random.Random(2026121901)
    for rep in range(1, 4):
        order = sorted(ids)
        rng.shuffle(order)
        for i in range(0, len(order), 4):
            arms = list(ARMS)
            rng.shuffle(arms)
            for shift in range(4):
                for j, task in enumerate(order[i : i + 4]):
                    yield [rep, task, arms[(shift + j) % 4]]


def metadata(plan):
    data = manifest(plan)
    data["hashes"][Path(__file__).name] = exp.run.hs.digest(Path(__file__))
    return data


def configure():
    plain = exp.PROMPTS["plain"]
    edit, group = exp.PROMPTS["both"].removeprefix(plain + "\n\n").split("\n\n")
    exp.PROMPTS.update(edit=plain + "\n\n" + edit, group=plain + "\n\n" + group)
    exp.ARMS = ARMS
    exp.schedule = schedule
    exp.manifest = metadata
    exp.load = load
    exp.configure()


if __name__ == "__main__":
    configure()
    if sys.argv[1:2] == ["--report"]:
        rows = report.collect(Path(sys.argv[2]))
        with Path(sys.argv[3]).open("x", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(rows[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
        print(json.dumps({"exported": len(rows)}))
    else:
        exp.run.main()
