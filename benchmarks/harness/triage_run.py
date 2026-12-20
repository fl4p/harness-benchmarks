"""Freeze low signals, obtain every missing independent high attempt, then grade."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random

import boundary_grade as grade
import boundary_report as report
import boundary_route as route
import boundary_run as run
from boundary_report import digest, require, read, USAGE
from repair_effort import submit, write_json
import triage_rules as rules


def record(folder, inst, stage):
    info, s = route.submission(folder, inst, stage, route.prompt(inst))
    fields = ("run_id", "system_sha256", "estimated_usd", "seconds", *USAGE)
    result = dict(
        task=info["task"],
        patch=info["patch_sha256"],
        prompt=info["prompt_sha256"],
        files=len(info["files"]),
        answer=digest(folder / "answer.md"),
        **{k: s[k] for k in fields},
    )
    if stage == "low":
        result["signals"] = rules.signals(
            tools=s["tools"],
            output=s["output"],
            reasoning=s["reasoning"],
            uncached=s["input"] - s["cached"],
            files=result["files"],
        ) | dict(caveat=rules.caveat((folder / "answer.md").read_text()))
    return result


def inputs(prior):
    rows, _, _, _ = grade.audit(prior, "fresh", None)
    report.controls(prior, rows)
    order = sorted(rows)
    random.Random(181253).shuffle(order)
    previous = {
        r["task"]: r
        for r in report.load()
        if r["cohort"] == "fresh" and r["policy"] == "baseline"
    }
    low = [record(prior / t / "low", rows[t], "low") for t in order]
    require(
        set(previous) == set(order)
        and all(
            r["patch"] == previous[r["task"]]["patch"]
            and all(
                r[k] == previous[r["task"]]["repair_" + k]
                for k in ("run_id", "system_sha256", "estimated_usd", "seconds", *USAGE)
            )
            for r in low
        ),
        "changed low attempts",
    )
    sources = [
        Path(__file__),
        Path(rules.__file__),
        Path(grade.__file__),
        Path(route.__file__),
    ]
    hashes = run.manifest(rows, "fresh")["hashes"] | {
        p.name: digest(p) for p in sources
    }
    return rows, dict(
        order=order,
        low=low,
        hashes=hashes,
        baseline=digest(report.DATA),
        calibration=digest(prior / "controls/calibration.csv"),
    )


def execute(prior, root, live, jobs, export):
    rows, plan = inputs(prior)
    path = root / "plan.json"
    if live and not path.exists():
        root.mkdir(exist_ok=True, parents=True)
        write_json(path, plan)
    require(read(path) == plan, "changed plan")

    def get(task):
        folder = root / task / "high"
        if live and not folder.exists():
            require(
                submit(task, "high", rows[task], root) == "completed", "invalid attempt"
            )
        return record(folder, rows[task], "high")

    with ThreadPoolExecutor(jobs) as pool:
        high = list(pool.map(get, plan["order"]))
        require(
            len({x["run_id"] for x in plan["low"] + high}) == 2 * len(high)
            and len({x["system_sha256"] for x in plan["low"] + high}) == 1
            and all(
                a["prompt"] == b["prompt"]
                for a, b in zip(plan["low"], high, strict=True)
            ),
            "unmatched attempts",
        )
        frozen = dict(plan=digest(path), high=high)
        stamp = root / "frozen.json"
        if live and not stamp.exists():
            write_json(stamp, frozen)
        require(read(stamp) == frozen, "changed high arms")
        if not export:
            return

        def score(row):
            t = row["task"]
            folder = root / t / "high"
            g = grade.grade(rows[t], folder)
            raw = g["raw"]
            require(
                g["patch"] == row["patch"]
                and raw["f2p_total"] == len(rows[t]["fail_to_pass"])
                and raw["p2p_total"] == len(rows[t]["pass_to_pass"]),
                "grade mismatch",
            )
            write_json(folder / "grade.json", g)
            return dict(task=t, passed=g["passed"], grade=digest(folder / "grade.json"))

        scores = list(pool.map(score, high))
    require(
        inputs(prior)[1] == plan
        and high == [get(t) for t in plan["order"]]
        and read(stamp) == frozen,
        "changed during grading",
    )
    write_json(export, dict(plan=plan, frozen=digest(stamp), high=high, scores=scores))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prior", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    p.add_argument("--live", action="store_true")
    p.add_argument("--export", type=Path)
    args = p.parse_args()
    execute(args.prior, args.root, args.live, args.jobs, args.export)
