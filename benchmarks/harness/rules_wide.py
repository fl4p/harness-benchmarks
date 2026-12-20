"""Follow-up on six additional pytest-based repositories. Single-process CLI."""

import csv
import json
from pathlib import Path
import re
import sys

import rules_run as exp
import rules_report as report

SCREEN = exp.SCREEN.with_name("rules-wide-screen.csv")
REPOS = {
    "pylint-dev/pylint",
    "scikit-learn/scikit-learn",
    "mwaskom/seaborn",
    "astropy/astropy",
    "pallets/flask",
    "pydata/xarray",
}
original_manifest = exp.manifest


def command(inst):
    paths = inst["test_files"]
    if not paths or any(
        not re.fullmatch(r"[a-zA-Z0-9_./+-]+", p)
        or ".." in Path(p).parts
        or p.startswith(("-", "/"))
        for p in paths
    ):
        raise ValueError("Unsupported test path")
    targets = [p for p in paths if p.endswith(".py") and Path(p).name != "conftest.py"]
    if not targets:
        raise ValueError("No test modules")
    return "OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest -rA " + " ".join(
        targets
    )


def load(parquet):
    return load_screen(parquet, SCREEN, REPOS, 20)


def load_screen(parquet, screen, repos, count):
    prior = set(exp.base_load(parquet)) | set(exp.run.swe.ALL_9)
    with screen.open() as stream:
        chosen = [r for r in csv.DictReader(stream) if r["verified"] == "True"]
    ids = [r["instance_id"] for r in chosen]
    if len(set(ids)) != count or len(ids) != count or prior.intersection(ids):
        raise ValueError("Changed replication sample")
    rows = exp.run.swe.load_instances(parquet, ids)
    for r in chosen:
        x = rows[r["instance_id"]]
        if (
            x["repo"] not in repos
            or x["repo"] != r["repo"]
            or not re.fullmatch("[0-9a-f]{64}", r["image"])
            or x["base_commit"] != r["base_commit"]
            or r["base_rc"] != "1"
            or r["gold_rc"] != "0"
            or not (
                str(len(x["fail_to_pass"]))
                == r["f2p"]
                == r["base_failed"]
                == r["gold_passed"]
            )
            or not (
                str(len(x["pass_to_pass"]))
                == r["p2p"]
                == r["base_preserved"]
                == r["gold_preserved"]
            )
        ):
            raise ValueError(f"Unverified controls {r['instance_id']}")
        x.update(
            image=r["image"],
            historical=True,
            image_reference=r["reference"],
            test_command=command(x),
        )
    return rows


def manifest(plan):
    data = original_manifest(plan)
    for p in (SCREEN, Path(__file__)):
        data["hashes"][p.name] = exp.run.hs.digest(p)
    return data


def configure():
    # Use the same exact node identifier parser as pytest and Sphinx.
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
