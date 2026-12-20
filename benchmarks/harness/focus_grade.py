"""Grade frozen FreeHand attempts, then export audited rows for offline comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
from pathlib import Path
import subprocess

from boundary_report import digest, read, require
import focus_run as trial
import focus_trace

GRADER = digest(Path(__file__))
EMPTY = hashlib.sha256(b"").hexdigest()


def paths(folder):
    patch = (folder / "model.patch").read_bytes()
    if not patch:
        return set()
    # Git prefixes paths when run from a subdirectory of a checkout.
    lines = (
        subprocess.check_output(
            ["git", "apply", "-z", "--numstat"], input=patch, cwd="/"
        )
        .decode()
        .split("\0")
    )
    return {line.split("\t", 2)[-1] for line in lines if line}


def check_paths(info, changed):
    # The pinned extractor records the full status before excluding top-level
    # tests and untracked tests from the patch. Either kind still disqualifies it.
    reported = set(info["files"])
    test = trial.run.swe.is_test_path
    # Porcelain can collapse a new directory before the extractor runs add -N.
    directories = {p for p in reported if p.endswith("/")}
    files = reported - directories
    require(
        all(p.startswith(tuple(directories)) for p in changed - files)
        and all(test(d) or any(p.startswith(d) for p in changed) for d in directories)
        and all(map(test, files - changed))
        and info["tests_modified"] is any(map(test, reported)),
        "changed paths disagree with patch",
    )
    return any(map(test, reported | changed))


def validate(g, record, inst, test_edits):
    raw = g["raw"]
    require(
        not raw["infrastructure_error"]
        and g["patch"] == record["patch"]
        and raw["f2p_total"] == len(inst["fail_to_pass"]) > 0
        and raw["p2p_total"] == len(inst["pass_to_pass"]) > 0
        and 0 <= raw["f2p_passed"] <= raw["f2p_total"]
        and 0 <= raw["p2p_passed"] <= raw["p2p_total"]
        and raw["empty_patch"] is (record["patch"] == EMPTY)
        and raw["passed"]
        is bool(
            raw["apply_ok"]
            and not raw["empty_patch"]
            and raw["returncode"] == 0
            and raw["f2p_passed"] == raw["f2p_total"]
            and raw["p2p_passed"] == raw["p2p_total"]
        )
        and g["passed"] is (raw["passed"] and not test_edits),
        "inconsistent grade",
    )


def export(previous, source, root, panel, jobs, out, execute):
    rows, plan, records = trial.experiment(previous, source, root, panel)
    frozen = digest(root / "frozen.json")
    bind = dict(frozen=frozen, grader=GRADER)

    def score(rec):
        task, arm = rec["task"], rec["arm"]
        inst = rows[task]
        folder = trial.folder(root, task, arm, plan["effort"])
        changed = paths(folder)
        info = read(folder / "result.json")
        modified = check_paths(info, changed)
        worker = read(folder / "worker.json")
        path = folder / "focus-grade.json"
        if execute and not path.exists():
            g = trial.grade.grade(inst, folder)
            g["passed"] = g["passed"] and not modified
            validate(g, rec, inst, modified)
            trial.write_json(path, dict(binding=bind, grade=g))
            print("graded", task, arm, flush=True)
        data = read(path)
        require(data["binding"] == bind, "stale grade")
        g = data["grade"]
        validate(g, rec, inst, modified)
        return {k: v for k, v in rec.items() if k not in ("trace", "evidence")} | dict(
            cohort=plan["cohorts"][task],
            effort=plan["effort"],
            files=len(changed | {p for p in info["files"] if not p.endswith("/")}),
            metered=worker["stats"]["metered"],
            web_calls=worker["stats"]["web_calls"],
            passed=g["passed"],
            test_edits=modified,
            grade=digest(path),
            **focus_trace.measure(folder, rec),
        )

    with ThreadPoolExecutor(jobs) as pool:
        result = list(pool.map(score, records))
    require(len({r["prefix"] for r in result}) == 1, "task prefix drift")
    require(
        digest(Path(__file__)) == GRADER
        and digest(root / "frozen.json") == frozen
        and trial.experiment(previous, source, root, panel)[1:] == (plan, records),
        "changed during evaluation",
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=result[0], lineterminator="\n")
        w.writeheader()
        w.writerows(result)
    trial.write_json(
        out.with_suffix(".json"),
        dict(
            plan=plan,
            frozen=frozen,
            csv=digest(out),
            grader=GRADER,
            trace=digest(Path(focus_trace.__file__)),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("panel", choices=trial.PANELS)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--grade", action="store_true")
    args = p.parse_args()
    export(
        args.previous,
        args.source,
        args.root,
        args.panel,
        args.jobs,
        args.csv,
        args.grade,
    )
