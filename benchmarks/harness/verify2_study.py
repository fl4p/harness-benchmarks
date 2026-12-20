"""Reproducible entry point, including archived prior screens and text normalization."""

import argparse
from pathlib import Path
from unittest.mock import patch

import verify2_panel as panel
import verify2_stages as stages
from verify2_run import cases, digest, once, read, require

HERE = Path(__file__).parent
PRIOR = HERE / "verify2_prior.json"


def roster(root, full):
    original = cases.csv_rows
    excluded = read(PRIOR)

    def archived(name):
        if name in excluded:
            return [dict(instance_id=t) for t in excluded[name]]
        return original(name)

    with patch.object(cases, "csv_rows", archived):
        pool = panel.pool(root, full)
    # Use the same universal-newline convention as the memory CLI and prompt reader.
    for i in pool.values():
        i["problem_statement"] = (
            i["problem_statement"].replace("\r\n", "\n").replace("\r", "\n")
        )
    return pool


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument(
        "mode", choices=("verified", "extra", "other", "launch", "public", "full")
    )
    p.add_argument("--jobs", type=int, default=2)
    a = p.parse_args()
    a.root.mkdir(parents=True, exist_ok=True)
    pool = roster(a.root, a.full)
    once(
        a.root / "candidate-ids.json",
        dict(code=digest(Path(panel.__file__)), ids=list(pool)),
    )
    once(a.root / "entry.json", dict(code=digest(Path(__file__)), prior=digest(PRIOR)))
    if a.mode == "verified":
        verified = {t: i for t, i in pool.items() if i["group"] == "verified"}
        with patch.object(cases.ac, "candidates", return_value=verified):
            cases.ac.calibrate(a.root / "control", a.jobs)
    elif a.mode == "extra":
        panel.extra(a.root, pool, a.jobs)
    elif a.mode == "launch":
        panel.run.run(a.root, pool, a.jobs, 0)
    else:
        with stages.parser(a.root):
            if a.mode == "other":
                stages.other(a.root, pool, a.jobs)
            else:
                stages.grade.stream(a.root, pool, a.mode, a.jobs, 100)


if __name__ == "__main__":
    main()
