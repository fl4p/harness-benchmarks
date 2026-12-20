"""Exploratory four-prompt extension to the recovered pytest controls."""

import csv
from pathlib import Path
import sys

import rules_factor as factor
import rules_wide as wide
from rules_wide import exp, report

SCREEN = wide.SCREEN.with_name("rules-pytest-screen.csv")


def load(parquet):
    rows = wide.load_screen(parquet, SCREEN, {"pytest-dev/pytest"}, 4)
    for x in rows.values():
        x["test_command"] = exp.run.hs.command(x)
    return rows


def metadata(plan):
    data = wide.manifest(plan)
    for p in (SCREEN, Path(__file__), Path(factor.__file__)):
        data["hashes"][p.name] = exp.run.hs.digest(p)
    return data


def configure():
    factor.configure()
    exp.load = load
    exp.manifest = metadata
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
        print("Exported", len(rows))
    else:
        exp.run.main()
