"""Audit and grade all six frozen submissions per issue, then publish compact rows."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import subprocess

from boundary_report import digest, read, require
import bundle_grade as audit
import location_run as study
from repair_effort import write_json

GRADER = digest(Path(__file__))


def references(inst):
    """Evaluation labels only. This file is never imported by the launcher."""
    data = subprocess.check_output(
        ["git", "apply", "-z", "--numstat"], input=inst["patch"].encode(), cwd="/"
    )
    files = sorted({s.split("\t", 2)[-1] for s in data.decode().split("\0") if s})
    require(files and all(files), "missing upstream paths")
    return files


def mentions(archive, paths, ranked):
    with (archive / "events.jsonl").open() as fp:
        commands = [
            e["args"]["command"]
            for e in map(json.loads, fp)
            if e["type"] == "tool_start"
        ]

    def first(names):
        return next(
            (
                i
                for i, cmd in enumerate(commands, 1)
                if any(name in cmd for name in names)
            ),
            0,
        )

    return dict(first_target=first(paths), first_suggestion=first(ranked))


def export(previous, source, search, root, out, jobs=2, grade=False):
    issues, plan, records = study.experiment(previous, source, search, root, jobs)
    binding = dict(
        frozen=digest(root / "frozen.json"),
        grader=GRADER,
        wire=audit.GRADER,
        base_grader=audit.focus_grade.GRADER,
        trace=digest(Path(audit.focus_trace.__file__)),
        turns=digest(Path(audit.bundle_turns.__file__)),
    )
    targets = {t: references(i) for t, i in sorted(issues.items())}

    def one(rec):
        task, arm, e = rec["task"], rec["arm"], rec["effort"]
        folder = study.base.folder(root, task, arm, e)
        info = read(folder / "result.json")
        paths = audit.focus_grade.paths(folder)
        modified = audit.focus_grade.check_paths(info, paths)
        metrics = audit.wire(folder, rec, plan | dict(effort=e))
        worker = read(folder / "worker.json")["stats"]
        require(
            worker["metered"] == rec["requests"] and not worker["web_calls"],
            "unmetered attempt or web call",
        )
        ranked = plan["locations"][task]["ranked"]
        metrics.update(
            mentions(study.base.TRANSCRIPTS / rec["run_id"], targets[task], ranked)
        )
        path = folder / "location-grade.json"
        if grade and not path.exists():
            g = study.base.grade.grade(issues[task], folder)
            g["passed"] = g["passed"] and not modified
            audit.focus_grade.validate(g, rec, issues[task], modified)
            write_json(path, dict(binding=binding, grade=g))
            print("graded", task, arm, e, g["passed"], flush=True)
        data = read(path)
        require(data["binding"] == binding, "stale grade")
        g = data["grade"]
        audit.focus_grade.validate(g, rec, issues[task], modified)
        return {k: v for k, v in rec.items() if k not in ("trace", "evidence")} | dict(
            cohort=plan["cohorts"][task],
            grade=digest(path),
            passed=g["passed"],
            test_edits=modified,
            edited_target=bool(paths.intersection(targets[task])),
            edited_suggestion=bool(paths.intersection(ranked)),
            metered=worker["metered"],
            web_calls=worker["web_calls"],
            **metrics,
        )

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(one, records))
    require(
        len({(r["schema"], r["prefix"]) for r in rows}) == 1
        and len({(r["frame"], r["effort"]) for r in rows})
        == len({r["frame"] for r in rows})
        == 2
        and digest(Path(__file__)) == GRADER
        and digest(root / "frozen.json") == binding["frozen"]
        and study.experiment(previous, source, search, root, jobs)[1:]
        == (plan, records),
        "evidence changed",
    )
    with out.open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    write_json(
        out.with_suffix(".json"),
        dict(plan=plan, targets=targets, csv=digest(out), **binding),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("previous", "source", "search", "root", "out"):
        p.add_argument(key, type=Path)
    p.add_argument("--grade", action="store_true")
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    export(**vars(p.parse_args()))
