"""Post hoc second checks of fixed public passes. No worker or revision calls."""

import argparse
import csv
from pathlib import Path
from collections import Counter

from verify2_report import ATTEMPTS, DATA, write, require

NAME = "verification-recheck.csv"


def supplement(root, full, selected):
    import verify2_study as study
    import verify2_grade as grade
    from verify2_run import digest, read

    pool = study.roster(root, full)
    dest = root / "recheck"
    dest.mkdir(exist_ok=True)
    rows = []
    with study.stages.parser(root):
        for x in selected:
            if x["p2"]:
                continue
            t, stage = x["task"], x["stage"]
            home, checks, controls = grade.verified_controls(root, t, pool[t])
            folder = home / stage
            require(
                checks == [x["first"], x["second"]]
                and digest(folder / "model.patch") == x["patch"]
                and digest(home / "submitted.json") == x["submitted"]
                and digest(folder / "grade.json") == x["grade"],
                "changed submission",
            )
            binding = read(home / "submitted.json")["rows"][stage]["binding"]
            result = grade.check(
                dest / (x["run_id"] + ".json"),
                pool[t],
                (folder / "model.patch").read_bytes(),
                checks[1],
                controls["reference2"]["outcome"],
                dict(binding, submitted=x["submitted"], recheck=digest(Path(__file__))),
                True,
            )
            rows.append(dict(task=t, run_id=x["run_id"], patch=x["patch"], **result))
    return rows


def tally(selected, extra):
    by_id = {x["run_id"]: x for x in extra}
    require(
        len(by_id) == len(extra)
        and set(by_id) == {x["run_id"] for x in selected if not x["p2"]},
        "missing or duplicate check",
    )
    counts = Counter()
    for x in selected:
        state = x["p2"]
        if not state:
            r = by_id[x["run_id"]]
            require((r["patch"], r["task"]) == (x["patch"], x["task"]), "wrong recheck")
            state = r["state"]
        policy = "high1" if "high1" in x["final_for"].split() else "low1"
        counts[policy, state, x["full"]] += 1
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--export", type=Path, nargs=2, metavar=("ROOT", "FULL_PARQUET"))
    args = p.parse_args()
    with (args.data / ATTEMPTS).open() as f:
        selected = [
            x
            for x in csv.DictReader(f)
            if x["second"]
            and x["p1"] == "pass"
            and {"low1", "high1"}.intersection(x["final_for"].split())
        ]
    if args.export:
        extra = supplement(*args.export, selected)
        if extra:
            write(args.data / NAME, extra)
    else:
        with (args.data / NAME).open() as f:
            extra = list(csv.DictReader(f))
    for k, n in sorted(tally(selected, extra).items()):
        print(*k, n)
