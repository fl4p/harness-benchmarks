"""Recalibrate the additional low/high effort issues with two real controls."""

import argparse
import csv
import json
from pathlib import Path
import re

import historical_suite as hs
import swebench_bench as swe
from boundary_report import digest, read, require

CATALOG = Path(__file__).with_name("effort_catalog.json")
EXTRA = {
    "pylint-dev/pylint",
    "scikit-learn/scikit-learn",
    "mwaskom/seaborn",
    "astropy/astropy",
    "pallets/flask",
    "pydata/xarray",
    "matplotlib/matplotlib",
}


def command(inst):
    if inst["repo"] not in EXTRA:
        return hs.command(inst)
    paths = inst["test_files"]
    require(
        paths
        and all(
            re.fullmatch(r"[a-zA-Z0-9_./+-]+", p)
            and ".." not in Path(p).parts
            and not p.startswith(("-", "/"))
            for p in paths
        ),
        "unsupported test path",
    )
    modules = [p for p in paths if p.endswith(".py") and Path(p).name != "conftest.py"]
    require(modules, "missing test modules")
    return "OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest -rA " + " ".join(
        modules
    )


def cases():
    catalog = read(CATALOG)
    entries = catalog["tasks"]
    prior = {
        r["id"]
        for r in read(hs.CATALOG)["tasks"]
        + read(Path(__file__).with_name("boundary_cases.json"))["tasks"]
    }
    require(
        len(entries) == 102
        and len(prior) == 52
        and not entries.keys() & (prior | set(swe.ALL_9))
        and digest(swe.DEFAULT_PARQUET)
        == catalog["dataset"]
        == read(hs.CATALOG)["parquet_sha256"],
        "changed effort sample",
    )
    rows = swe.load_instances(swe.DEFAULT_PARQUET, sorted(entries))
    require(rows.keys() == entries.keys(), "missing tasks")
    hs.historical_results._SUPPORTED_REPOS.update(EXTRA)
    for task, rec in entries.items():
        i = rows[task]
        f, p = i["fail_to_pass"], i["pass_to_pass"]
        require(
            i["base_commit"] == rec["commit"]
            and re.fullmatch("[a-f0-9]{64}", rec["image"])
            and i["repo"] in hs.historical_results._SUPPORTED_REPOS
            and f
            and p
            and len(set(f + p)) == len(f + p)
            and i["patch"]
            and i["test_patch"],
            "wrong issue or test groups",
        )
        i.update(image=rec["image"], historical=True, test_command=command(i))
    return rows


def hashes():
    return hs.fingerprints() | {p.name: digest(p) for p in (CATALOG, Path(__file__))}


def calibrate(root, jobs):
    before = hashes()
    result = hs.calibrate(cases(), root, jobs, 300)
    require(before == hashes(), "control code changed")
    (root / "inputs.json").write_text(json.dumps(before, sort_keys=True) + "\n")
    return result


def verified(root):
    issues = cases()
    path = root / "calibration.csv"
    meta = read(path.with_suffix(".json"))
    require(
        meta["sha256"] == hs.fingerprints()
        and read(root / "inputs.json") == hashes()
        and digest(path) == meta["csv_sha256"],
        "control evidence changed",
    )
    with path.open() as fp:
        rows = list(csv.DictReader(fp))
    require(
        len(rows) == len(issues) and {r["instance_id"] for r in rows} == issues.keys(),
        "incomplete controls",
    )
    passed = {}
    for r in rows:
        t = r["instance_id"]
        i = issues[t]
        ok = (
            r["base_rc"] == "1"
            and r["gold_rc"] == "0"
            and r["f2p"]
            == r["base_failed"]
            == r["gold_passed"]
            == str(len(i["fail_to_pass"]))
            and r["p2p"]
            == r["base_preserved"]
            == r["gold_preserved"]
            == str(len(i["pass_to_pass"]))
        )
        require(r["verified"] == str(ok), "inconsistent control")
        if ok:
            passed[t] = i
    require(len(passed) == meta["verified"] > 0, "control count")
    return passed


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    args = p.parse_args()
    raise SystemExit(calibrate(args.root, args.jobs))
