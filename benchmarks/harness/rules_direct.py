"""Fresh comparison of edit-only against compact-both on the original suite."""

import csv
import json
from pathlib import Path
import sys

import rules_original as original
from rules_original import exp, load, report


def manifest(plan):
    data = original.manifest(plan)
    data["hashes"][Path(__file__).name] = exp.run.hs.digest(Path(__file__))
    return data


def configure():
    exp.PROMPTS["edit"] = exp.PROMPTS["both"].rsplit("\n\n", 1)[0]
    exp.ARMS = ("both", "edit")
    exp.load = load
    exp.manifest = manifest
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
