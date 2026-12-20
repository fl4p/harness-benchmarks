"""Start paired attempts in frozen blocks as calibrated cases become available."""

import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import json
from pathlib import Path
import random
import subprocess
import time

import adaptive_run as ar
import adaptive_worker as worker
import verify2_cases as cases
from boundary_report import digest, read, require
from repair_effort import write_json

notes = ar.notes
EXTRA = {
    cases.SY: {
        "sympy-tests": (
            "Running SymPy tests",
            "Run a focused test file from the checkout using bin/test -C --verbose sympy/<package>/tests/test_<module>.py.",
        ),
        "sympy-source": (
            "Source and scratch files",
            "The sympy/ source is importable from the checkout. Put temporary reproductions under /tmp, outside the project.",
        ),
    },
    cases.SP: {
        "sphinx-tests": (
            "Running Sphinx tests",
            "Use pytest -q tests/test_<module>.py from the repository root for a focused check in this environment.",
        ),
        "sphinx-source": (
            "Sphinx checkout",
            "The library source lives under sphinx/. Put temporary reproductions under /tmp, outside the project.",
        ),
    },
}
ORIGINAL = notes.NOTES["django"].copy()
for project_notes in EXTRA.values():
    notes.NOTES["django"].update(project_notes)
    notes.ALLOWED["django"] += tuple(project_notes)


def once(path, data):
    if not path.exists():
        write_json(path, data)
    require(read(path) == data, f"changed {path.name}")


def select(home, t, i):
    root = home / "selection"
    folder = root / t
    if not (root / "memory.json").exists():
        project = home / "notes"
        subprocess.run(["git", "init", "-q", project], check=True)
        place = project / ".claude/memory"
        place.mkdir(parents=True, exist_ok=True)
        selected = EXTRA.get(i["repo"], ORIGINAL)
        for k, (title, body) in notes.NOTES["django"].items():
            if k in selected or k == "changelog":
                (place / (k + ".md")).write_text(
                    f"---\nname: {k}\ndescription: {title}\n---\n{body}\n"
                )
        # Use the project-specific collection for the actual CLI lookup.
        lang = i["repo"]
        notes.NOTES[lang] = {
            k: v
            for k, v in notes.NOTES["django"].items()
            if k in selected or k == "changelog"
        }
        notes.ALLOWED[lang] = notes.ALLOWED["django"]
        row = notes.lookup(project, folder, i | {"lang": lang, "brief": notes.brief(i)})
        require(row["ids"] and set(row["ids"]) <= set(selected), "check selected notes")
        write_json(
            root / "memory.json",
            dict(
                rows={t: row},
                code=digest(Path(notes.__file__)),
                ranker=digest(Path(worker.memory.__file__)),
            ),
        )
    worker.excerpt(home, t, i)


def fingerprint(home):
    return ar.inputs(home) | {
        p.name: digest(p) for p in (Path(__file__), Path(cases.__file__))
    }


def control(root, t, i):
    path = root / "control" / (t + ".json")
    x = read(path)
    require(
        x["commit"] == i["base_commit"] and x["image"] == i["image"] and x["task"] == t,
        "wrong task",
    )
    if i["group"] == "verified" and not isinstance(x["public"], list):
        name, _ = ar.calibration(root, t, i)
        return [name] if name else []
    require(
        x["inputs"]
        == cases.ac.fingerprint()
        | {Path(cases.__file__).name: digest(Path(cases.__file__))},
        "control sources changed",
    )
    g = x["grades"]
    names = cases.distinct(cases.select(i, g))
    allowed = (
        names[: min(2, len(names) - 1)]
        if len(names) > 1
        else (["existing"] if names else [])
    )
    checks = []
    for j, name in enumerate(allowed):
        suffix = "2" if j else ""
        if not cases.ac.verified_public(
            name,
            g["base"]["outcome"],
            g.get("probe" + suffix, {}).get("outcome"),
            g.get("reference" + suffix, {}).get("outcome"),
        ):
            break
        checks.append(name)
    require(checks == x["public"], "control mismatch")
    return checks


def ordered(root, pool, live=False):
    selected = 0
    other = 0
    for t, i in pool.items():
        if i["group"] == "other" and other >= 30:
            continue
        path = root / "control" / (t + ".json")
        while not path.exists():
            if not live:
                raise ValueError(f"missing control {t}")
            time.sleep(4)
        checks = control(root, t, i)
        if checks:
            yield t, i | {"checks": checks, "receipt": digest(path)}
            other += int(i["group"] == "other")
            selected += 1
        if selected == 100:
            return
    require(False, "exhausted candidates")


def attempt(home, t, i, stage, feedback="", patch=b"", live=True):
    path = home / stage
    if live and not path.exists():
        print("launch", t, stage, flush=True)
        worker.launch(home, path, t, i, stage, feedback, patch)
    w = read(path / "worker.json")
    e = "low" if stage == "low" else "high"
    worker.checked_stats(w["stats"], w["route"], e)
    require(
        w["task"] == t
        and w["stage"] == stage
        and w["effort"] == e
        and w["memory"] == worker.excerpt(home, t, i)[2]
        and w["patch"] == digest(path / "model.patch")
        and w["prompt"] == digest(path / "prompt.txt")
        and (path / "prompt.txt").read_text()
        == notes.brief(i) + ("\n\n" + feedback if feedback else ""),
        "inconsistent attempt",
    )
    return w


def run(root, pool, jobs, limit):
    tasks = {}
    pending = set()
    planned = []

    def launch(job):
        t, effort = job
        home = root / "jobs" / t
        require(fingerprint(home) == read(home / "inputs.json"), "input drift")
        w = attempt(home, t, tasks[t], effort)
        require(fingerprint(home) == read(home / "inputs.json"), "input drift")
        print("done", t, effort, w["stats"]["run_id"], flush=True)

    with ThreadPoolExecutor(jobs) as threads:
        for t, i in ordered(root, pool, True):
            tasks[t] = i
            home = root / "jobs" / t
            home.mkdir(parents=True, exist_ok=True)
            select(home, t, i)
            once(home / "inputs.json", fingerprint(home))
            once(
                home / "control.json",
                dict(
                    task=t,
                    receipt=i["receipt"],
                    checks=i["checks"],
                    inputs=digest(home / "inputs.json"),
                ),
            )
            if len(tasks) % 4:
                continue
            schedule = ar.design(list(tasks))[len(planned) :]
            once(
                root / f"block-{len(planned) // 8:02}.json",
                dict(
                    schedule=[list(j) for j in schedule],
                    controls={
                        n: digest(root / "jobs" / n / "control.json")
                        for n, e in schedule
                    },
                ),
            )
            planned.extend(schedule)
            for job in schedule:
                if len(pending) >= jobs:
                    done, pending = wait(pending, return_when=FIRST_COMPLETED)
                    for f in done:
                        f.result()
                pending.add(threads.submit(launch, job))
                if limit and len(pending) == limit:
                    break
            if limit:
                break
        for f in pending:
            f.result()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--smoke", action="store_true")
    args = p.parse_args()
    run(args.root, cases.candidates(args.root, args.full), args.jobs, int(args.smoke))
