"""Fresh four-way prompt comparison on the 20+9 additional repairs."""

import csv
import json
from pathlib import Path
import sys

import rules_factor as factor
import rules_extra as extra
from rules_extra import wide, exp, report


def load(parquet):
    a = wide.load(parquet)
    b = extra.load(parquet)
    if set(a) & set(b):
        raise ValueError("Repeated issue")
    return a | b


def metadata(plan):
    data = extra.manifest(plan)
    for p in (Path(__file__), Path(factor.__file__)):
        data["hashes"][p.name] = exp.run.hs.digest(p)
    data.update(prompts={k: exp.wire.digest(v) for k, v in exp.PROMPTS.items()})
    return data


def configure():
    factor.configure()
    exp.run.hs.historical_results._SUPPORTED_REPOS.update(wide.REPOS | extra.REPOS)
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
        print(json.dumps({"exported": len(rows)}))
    else:
        exp.run.main()
