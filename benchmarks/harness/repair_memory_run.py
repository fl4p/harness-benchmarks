"""Run compact FreeHand on the same dsdig snapshots with three memory strategies."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import threading
import time

import history_fixtures as h
import loop_cases
from repair_memory_select import (
    CASES,
    HERE,
    ISSUES,
    MODEL,
    NOTES,
    SEED,
    SELECT,
    candidates,
    check,
    excerpt,
    launch,
    memory,
    read,
    sources,
    store,
)

ARMS = ("none", "parent", "hybrid")
RULES = """Fix the issue in production Python code under src. Keep existing APIs and unrelated behavior. Do not edit the tests or runner.
Use ./check to run the public axis smoke tests. They do not reproduce the bug. Make your own focused checks as needed.
Use PYTHONPATH=src .venv/bin/python -B for Python with the project dependencies. Use .tmp/ for scratch files.
When source and test paths are known, read the relevant parts together. Skip the directory listing. If paths are unknown, start with one scoped file listing.
Do not access external files or session history. Summarize the fix and tests briefly."""
PREREG = """24 issues x 3 memory arms x 3 repetitions. Same compact-both FreeHand on DeepSeek 1214 Standard high.
One blinded Pi selection per issue per selection arm, frozen over repeats. Count the entire selector cost per draft.
Primary: total estimated selector + worker cost per verified first draft including failed drafts, three paired contrasts, Holm adjusted. No revisions.
Secondary: pass rates, worker-only cost, requests, calls, latency, memory disagreements. Analyze by issue.
Do not substitute missing prices. Show matched complete-meter sensitivity. Infrastructure exceptions stay visible."""
COPY = threading.Semaphore(2)
SCRIPTS = HERE.parents[1] / "skills/delegate"
DEPS = [
    "history_cases.py",
    "loop_cases.py",
    "history_fixtures.py",
    "focused.py",
    "run.py",
    "repair_memory_run.py",
    "repair_memory_select.py",
    "repair_memory_notes.json",
]


def plan():
    rng = random.Random(SEED)
    tasks = list(ISSUES)
    rng.shuffle(tasks)
    orders = {}
    for i in range(0, len(tasks), 3):
        order = list(ARMS)
        rng.shuffle(order)
        for j, t in enumerate(tasks[i : i + 3]):
            orders[t] = order[j:] + order[:j]
    result = []
    for rep in range(3):
        rng.shuffle(tasks)
        for t in tasks:
            order = orders[t]
            for arm in order[rep:] + order[:rep]:
                result.append(
                    dict(order=len(result) + 1, task=t, repeat=rep + 1, arm=arm)
                )
    return result


def selection(root):
    folder = root / "select"
    m = read(folder / "manifest.json")
    check(
        m["issues"] == ISSUES
        and m["notes"] == NOTES
        and m["model"] == MODEL
        and m["prompt"] == SELECT
        and m["sources"] == sources()
        and m["ranker"] == h.digest(Path(memory.__file__).read_bytes()),
        "selection inputs drift",
    )
    rows = {}
    for task in ISSUES:
        for arm in ARMS[1:]:
            key = f"{task}-{arm}"
            row = read(folder / (key + ".json"))
            ids = row["selected"]
            expected = candidates(task, arm, m["sources"])
            check(
                row["task"] == task
                and row["arm"] == arm
                and row["available"] == expected
                and set(ids) <= set(expected)
                and row["memory_hash"] == h.digest(excerpt(ids).encode())
                and row["stats"]["reported_model"] == MODEL,
                "selection mismatch",
            )
            rows[key] = row
    check(
        len({x["stats"]["run_id"] for x in rows.values()}) == len(rows),
        "duplicate selector",
    )
    return rows


def calibration(root, jobs):
    path = root / "calibration.json"
    if not path.exists():
        with ThreadPoolExecutor(min(jobs, 5)) as pool:
            store(path, list(pool.map(loop_cases.calibrate, CASES)))
    data = read(path)
    check(len(data) == len(CASES), "missing fixtures")
    for row, (task, rev, sel) in zip(data, CASES, strict=True):
        check(
            row["name"] == task
            and row["fix"] == h.git("rev-parse", rev).decode().strip()
            and row["parent"] == h.git("rev-parse", rev + "^").decode().strip()
            and row["tests"] == h.fingerprint(loop_cases.regression(rev, sel)[0])
            and "failed" in row["bad"]["hidden"].values()
            and set(row["fixed"]["hidden"].values()) == {"passed"},
            "calibration mismatch",
        )
    return {x["name"]: x for x in data}


def starter(cal):
    files = h.snapshot(cal["parent"])
    check(h.fingerprint(files) == cal["bad"]["source"], "source drift")
    files["check"] = files["check"].replace(str(h.PY).encode(), b"./.venv/bin/python")
    check(b"./.venv/bin/python" in files["check"], "wrong Python")
    return files


def snapshot(work, files):
    changes = {}
    for name, value in files.items():
        p = work / name
        if (
            not p.is_file()
            or p.resolve() != p
            or (not name.startswith("src/") and p.read_bytes() != value)
        ):
            return None
    for p in (work / "src").rglob("*"):
        if p.is_symlink() or not (p.is_dir() or p.is_file()):
            return None
        if p.is_file() and p.suffix == ".py":
            if p.stat().st_size > 2000000:
                return None
            name = p.relative_to(work).as_posix()
            data = p.read_bytes()
            if data != files.get(name):
                changes[name] = data
    return changes


def prepare(work, files):
    subprocess.run(["/usr/bin/git", "init", "-q"], cwd=work, check=True)
    (work / ".tmp").mkdir()
    with COPY:
        subprocess.run(["/bin/cp", "-cR", h.VENV, work / ".venv"], check=True)
        for p in (work / ".venv").glob(
            "lib/python*/site-packages/__editable__*digitizer*.pth"
        ):
            p.unlink()
    h.write(work, files)


def signature(folder):
    return {
        str(p.relative_to(folder)): h.digest(p.read_bytes())
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def design(root, jobs):
    frozen = root / "launcher"
    if not frozen.exists():
        for directory in ("scripts", "assets"):
            shutil.copytree(
                SCRIPTS / directory,
                frozen / directory,
                ignore=shutil.ignore_patterns("test_*", "__pycache__"),
            )
    return dict(
        plan=plan(),
        preregistration=PREREG,
        seed=SEED,
        model=MODEL,
        jobs=jobs,
        rules=RULES,
        issues=ISSUES,
        launcher=signature(frozen),
        code={f: h.digest((HERE / f).read_bytes()) for f in DEPS},
        python=subprocess.check_output(
            [
                h.PY,
                "-I",
                "-B",
                "-c",
                "import sys,pytest,numpy,scipy,cv2,pymupdf,PIL;print(sys.version,*[m.__version__ for m in (pytest,numpy,scipy,cv2,pymupdf,PIL)])",
            ],
            text=True,
        ),
        calibration=calibration(root, jobs),
        selectors=selection(root),
    )


def trial(root, m, job):
    path = root / f"trial-{job['order']:03d}"
    if (path / "record.json").exists():
        check(read(path / "record.json")["job"] == job, "wrong job")
        return
    path.mkdir()
    t, a = job["task"], job["arm"]
    flags = []
    ids = []
    if a != "none":
        flags.extend(["--memory-mode", a])
        ids = m["selectors"][t + "-" + a]["selected"]
    text = excerpt(ids)
    if text:
        (path / "selected").write_text(text)
        flags.extend(["--memory", str(path / "selected")])
    src = starter(m["calibration"][t])
    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="repair-") as temp:
        work = Path(temp)
        prepare(work, src)
        start = time.time()
        store(path / "start.json", dict(job=job, at=start))
        answer, stats = launch(
            "worker",
            work,
            RULES + "\n\n" + ISSUES[t],
            flags,
            root / "launcher/scripts/delegate",
        )
        end = time.time()
        (path / "answer").write_text(answer)
        changes = snapshot(work, src)
        if changes:
            h.write(path / "draft", changes)
        record = dict(
            job=job,
            stats=stats,
            started=start,
            finished=end,
            memory_hash=h.digest(text.encode()),
            starter=h.fingerprint(src),
            patch=None if changes is None else h.fingerprint(changes),
        )
        store(path / "record.json", record)
        print(
            job["order"],
            t,
            a,
            round(stats["seconds"], 1),
            stats["tools"],
            stats["estimated_usd"],
            flush=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--jobs", type=int, default=21)
    parser.add_argument("--live", action="store_true", help="Run 216 paid repairs")
    parser.add_argument(
        "--through",
        type=int,
        default=216,
        help="Last dispatch position, for staged launches",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    m = design(root, args.jobs)
    path = root / "manifest.json"
    if path.exists():
        check(read(path) == m, "design drift")
    else:
        store(path, m)
    print(
        "Validated",
        len(CASES),
        "issues",
        len(m["selectors"]),
        "selections",
        len(m["plan"]),
        "drafts",
        flush=True,
    )
    if args.live:
        errors = []
        with ThreadPoolExecutor(args.jobs) as pool:
            jobs = {
                pool.submit(trial, root, m, j): j for j in m["plan"][: args.through]
            }
            for f in as_completed(jobs):
                try:
                    f.result()
                except Exception as exc:
                    errors.append(jobs[f])
                    print(
                        "ERROR", jobs[f], type(exc).__name__, str(exc)[:500], flush=True
                    )
        check(
            not errors,
            f"{len(errors)} failed launches. Inspect trial directories before resuming.",
        )


if __name__ == "__main__":
    main()
