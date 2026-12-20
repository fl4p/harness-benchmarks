"""One neighboring case versus compact-both. Run one wave per process."""

import csv
import json
from pathlib import Path
import sys

import rules_run as exp
import rules_report
import rules_wide
import rules_baseline

ADDITION = (
    "Before declaring success, pick one closely related case where the expected "
    "behavior could differ. State the expected result, run a focused check for "
    "that case as well as the reported one, and fix any discrepancy you find."
)
FRESH = "fd57a01c2d2e7cbff6710644483de45899e342b989b14af277009ca5d075a630"
DUPLICATES = {
    "pytest-dev__pytest-5281": "pytest-dev__pytest-5262",
    "sphinx-doc__sphinx-7501": "sphinx-doc__sphinx-7440",
    "astropy__astropy-13745": "astropy__astropy-13803",
    "pytest-dev__pytest-5808": "pytest-dev__pytest-5809",
    "pytest-dev__pytest-7283": "pytest-dev__pytest-7236",
    "matplotlib__matplotlib-22926": "matplotlib__matplotlib-22711",
    "sphinx-doc__sphinx-8284": "sphinx-doc__sphinx-8273",
    "sphinx-doc__sphinx-8633": "sphinx-doc__sphinx-8611",
    "pytest-dev__pytest-8447": "pytest-dev__pytest-9279",
}
ORIGINAL_MANIFEST = exp.manifest
NATIVE = {"sympy/sympy", "sphinx-doc/sphinx", "pytest-dev/pytest"}
hs = exp.run.hs
swe = exp.run.swe


def candidates(wave):
    meta = json.loads((wave / "subset.json").read_text())
    parquet = wave.parent / "fresh.parquet"
    if hs.digest(parquet) != FRESH:
        raise ValueError("Unexpected source dataset")
    rows = swe.load_instances(parquet, list(meta))
    for task, x in rows.items():
        m = meta[task]
        command = hs.command(x) if x["repo"] in NATIVE else rules_wide.command(x)
        if (
            x["repo"] == "django/django"
            or x["repo"] != m["repo"]
            or x["base_commit"] != m["base_commit"]
            or command != m["test_command"]
        ):
            raise ValueError(f"Different historical source or test command {task}")
        x.update(
            image=m["image"],
            image_reference=m["reference"],
            historical=True,
            test_command=command,
        )
        hs.historical_results._SUPPORTED_REPOS.add(x["repo"])
    return rows, meta


def prepare(wave):
    controls = wave / "controls/calibration.csv"
    log = json.loads(controls.with_suffix(".json").read_text())
    if log["sha256"] != hs.fingerprints() or log["csv_sha256"] != hs.digest(controls):
        raise ValueError("Changed controls")
    rows, meta = candidates(wave)
    with controls.open() as stream:
        tested = list(csv.DictReader(stream))
    if len(tested) != len(rows) or set(rows) != {r["instance_id"] for r in tested}:
        raise ValueError("Controls do not cover the sample")
    base = wave / "baseline"
    base.mkdir()
    for r in tested:
        t = r["instance_id"]
        r.update(meta[t], control_ok=r["verified"], untouched_sha256="")
        r["duplicate_of"] = DUPLICATES.get(t, "")
        if t in DUPLICATES:
            r["verified"] = "False"
        if r["verified"] == "True":
            info = rules_baseline.capture(rows[t], base)
            r["untouched_sha256"] = info["sha256"]
            r["verified"] = str(
                not info["files"] and (base / (t + ".patch")).stat().st_size == 0
            )
            print(t, r["verified"], flush=True)
    with (wave / "roster.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(tested[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(tested)


def configure(wave):
    wave = wave.resolve()
    roster = wave / "roster.csv"
    parquet = wave.parent / "fresh.parquet"
    exp.PROMPTS["neighbor"] = exp.PROMPTS["both"] + "\n\n" + ADDITION
    exp.ARMS = ("both", "neighbor")

    def load(_):
        rows, meta = candidates(wave)
        with roster.open() as stream:
            chosen = [r for r in csv.DictReader(stream) if r["verified"] == "True"]
        selected = {}
        for r in chosen:
            t = r["instance_id"]
            x = rows[t]
            f, p = str(len(x["fail_to_pass"])), str(len(x["pass_to_pass"]))
            patch = wave / "baseline" / (t + ".patch")
            if (
                t in DUPLICATES
                or t in selected
                or any(r[k] != v for k, v in meta[t].items())
                or r["control_ok"] != "True"
                or r["base_rc"] != "1"
                or r["gold_rc"] != "0"
                or not (f == r["f2p"] == r["base_failed"] == r["gold_passed"])
                or not (p == r["p2p"] == r["base_preserved"] == r["gold_preserved"])
                or hs.digest(patch) != r["untouched_sha256"]
                or patch.stat().st_size != 0
            ):
                raise ValueError(f"Invalid control evidence {t}")
            selected[t] = x
        if not selected:
            raise ValueError("No verified issues")
        return selected

    def manifest(plan):
        data = ORIGINAL_MANIFEST(plan)
        for path in (
            Path(__file__),
            Path(rules_wide.__file__),
            Path(rules_baseline.__file__),
            roster,
            parquet,
            wave / "subset.json",
            wave / "controls/calibration.csv",
            wave / "controls/calibration.json",
        ):
            data["hashes"][path.name] = hs.digest(path)
        return data

    exp.load = load
    exp.manifest = manifest
    exp.configure()
    return load


if __name__ == "__main__":
    if sys.argv[1] == "--prepare":
        prepare(Path(sys.argv[2]).resolve())
    elif sys.argv[1] == "--report":
        root = Path(sys.argv[2]).resolve()
        configure(root.parent)
        rows = rules_report.collect(root)
        with Path(sys.argv[3]).open("x", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(rows[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
        print("Exported", len(rows))
    else:
        configure(Path(sys.argv[1]).resolve().parent)
        exp.run.main()
