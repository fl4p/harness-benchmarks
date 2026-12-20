"""Companion screen for newly calibrated repair environments."""

import csv
import json
from pathlib import Path
import sys

import rules_wide as wide
from rules_wide import exp, report

SCREEN = wide.SCREEN.with_name("rules-extra-screen.csv")
COUNT = 9
REPOS = {"matplotlib/matplotlib", "pydata/xarray", "pylint-dev/pylint"}


def load(parquet):
    with wide.SCREEN.open() as stream:
        prior = {
            r["instance_id"] for r in csv.DictReader(stream) if r["verified"] == "True"
        }
    rows = wide.load_screen(parquet, SCREEN, REPOS, COUNT)
    if prior.intersection(rows):
        raise ValueError("Repeated issue")
    return rows


def manifest(plan):
    data = wide.manifest(plan)
    for p in (SCREEN, Path(__file__)):
        data["hashes"][p.name] = exp.run.hs.digest(p)
    return data


def configure():
    exp.run.hs.historical_results._SUPPORTED_REPOS.update(REPOS)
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
