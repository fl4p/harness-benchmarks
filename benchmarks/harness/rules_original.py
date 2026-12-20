"""Fresh plain versus both replication on the original non-Django suite."""

import csv
import json
from pathlib import Path
import sys

import rules_run as exp
import rules_report as report

original_manifest = exp.manifest


def load(parquet):
    return {
        task: x
        for task, x in exp.base_load(parquet).items()
        if x["repo"] != "django/django"
    }


def manifest(plan):
    data = original_manifest(plan)
    data["hashes"][Path(__file__).name] = exp.run.hs.digest(Path(__file__))
    return data


def configure():
    exp.load = load
    exp.manifest = manifest
    exp.configure()


if __name__ == "__main__":
    configure()
    if sys.argv[1:2] == ["--report"]:
        rows = report.collect(Path(sys.argv[2]))
        result = report.summarize(rows)
        with Path(sys.argv[3]).open("x", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(rows[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        exp.run.main()
