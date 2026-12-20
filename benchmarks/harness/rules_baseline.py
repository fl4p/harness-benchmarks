"""Reproduce the exact worker checkout and export untouched patch evidence."""

import argparse
import importlib
from pathlib import Path
import json

import four_run
from cross_resume import stop


def capture(inst, out):
    name = four_run.rt.make_container_name("empty")
    try:
        four_run.start(name, inst, "four1218")
        patch, files, tests = four_run.rt.extract_container_patch(
            name, list(inst["test_files"]), four_run.swe.is_test_path
        )
    finally:
        stop(name)
    if tests:
        raise ValueError(f"Existing test changes in {inst['instance_id']}")
    path = out / (inst["instance_id"] + ".patch")
    with path.open("x") as stream:
        stream.write(patch)
    return dict(
        image=inst["image"],
        commit=inst["base_commit"],
        files=files,
        sha256=four_run.hs.digest(path),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "module",
        choices=[
            "rules_nondjango",
            "rules_wide",
            "rules_extra",
            "rules_pytest",
            "rules_sklearn",
            "rules_factor_wide",
            "rules_original",
        ],
    )
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    m = importlib.import_module(args.module)
    m.configure()
    rows = m.load(four_run.swe.DEFAULT_PARQUET)
    evidence = {}
    for task, inst in sorted(
        rows.items(), key=lambda x: ("scikit-learn" not in x[0], x[0])
    ):
        evidence[task] = capture(inst, args.out)
        print(task, len(evidence[task]["files"]), flush=True)
    (args.out / "baseline.json").write_text(json.dumps(evidence, indent=2) + "\n")
