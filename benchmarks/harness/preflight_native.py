"""Fresh first attempts on reconstructed worker briefs through the installed launcher."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import time

from boundary_report import digest, read, require
from preflight_controls import pinned
from preflight_data import DATA, read_csv, checked, write
from preflight_field import schedule, w, native
from verify2_launcher_report import trace_data


def command(root, key, effort, kind, note):
    cmd = [
        str(native.DELEGATE),
        "worker",
        "--benchmark",
        "--parent",
        "codex",
        "--web",
        "offline",
        "--worker-kind",
        kind,
        "--effort",
        effort,
        "--memory-mode",
        "hybrid",
        "--task",
        str(root / "prepare" / key / "brief.md"),
    ]
    if note:
        cmd.extend(["--memory", note["path"]])
    return cmd


def submit(root, f, arm, live):
    key = f.key
    out = root / "runs" / key / arm
    work = out / "work"
    note = native.memory_record(root, key)
    cmd = command(root, key, arm, f.kind, note)
    binding = dict(
        task=key,
        arm=arm,
        command=cmd,
        memory=note,
        manifest=digest(root / "manifest.json"),
    )
    if live and not out.exists():
        work.mkdir(parents=True)
        w.h.write(work, f.starter)
        native.git_init(work)
        require(native.tree(work) == f.starter, "different initial tree")
        w.save(out / "start.json", dict(binding=binding, started=time.time()))
        before = time.monotonic()
        cp = subprocess.run(cmd, cwd=work, capture_output=True)
        elapsed = time.monotonic() - before
        (out / "stdout").write_bytes(cp.stdout)
        (out / "stderr").write_bytes(cp.stderr)
        w.save(
            out / "process.json",
            dict(
                returncode=cp.returncode,
                elapsed=elapsed,
                stderr=digest(out / "stderr"),
                stdout=digest(out / "stdout"),
                start=digest(out / "start.json"),
            ),
        )
    # An interrupted or damaged launch is never silently repeated.
    start = read(out / "start.json")
    proc = read(out / "process.json")
    require(
        start["binding"] == binding
        and proc["start"] == digest(out / "start.json")
        and all(proc[k] == digest(out / k) for k in ("stderr", "stdout")),
        "invalid process records",
    )
    routes, raw, finals = native.parse_stream((out / "stderr").read_text())
    (route,) = routes
    native.validate_route(route, arm, False, work)
    attempts, _ = native.validate_receipts(raw, route, False)
    native.validate_final(finals, attempts, proc["returncode"], False)
    (stats,) = attempts
    timing, opening = trace_data(
        stats,
        dict(route=route),
        f.brief.strip(),
        Path(note["path"]).read_text().strip() if note else "",
    )
    require(proc["elapsed"] + 0.01 >= stats["seconds"], "invalid launcher duration")
    row = dict(
        run=stats["run_id"],
        started=start["started"],
        opening=opening,
        process=digest(out / "process.json"),
        model_s=timing["model_s"],
        gap_s=timing["gap_s"],
        elapsed=proc["elapsed"],
        **checked(stats),
    )
    return row


def assignment(root, k):
    folder = root / "prepare" / k
    info = read(folder / "inputs.json")
    require(
        info["task"] == k
        and info["shortlist"] == digest(folder / "shortlist.json")
        and info["checks"] == digest(root / (k + ".checks"))
        and info["brief"] == digest(folder / "brief.md"),
        "changed inputs",
    )
    return dict(
        inputs=digest(folder / "inputs.json"), memory=native.memory_record(root, k)
    )


def manifest(root):
    sources = [
        Path(__file__),
        Path(w.__file__),
        Path(w.cases.__file__),
        Path(w.h.__file__),
        Path(native.__file__),
        Path(__file__).with_name("worker_replay_more.py"),
        Path(__file__).with_name("preflight_field.py"),
        Path(__file__).with_name("verify2_launcher_report.py"),
        DATA / "preflight-prior.csv",
    ]
    return dict(
        schedule=[list(row) for row in schedule()],
        inputs={t: assignment(root, t) for t in w.TASKS},
        hashes={p.name: digest(p) for p in sources},
    )


def pair(root, job, live, regrade=False):
    key, *arms = job
    f = w.cases.fixture(key)
    checks = read(root / (key + ".checks"))
    w.validate(f, checks)
    folder = root / "prepare" / key
    info = read(folder / "inputs.json")
    require(
        f.brief == (folder / "brief.md").read_text()
        and f.kind == info["kind"]
        and f.family == info["family"]
        and assignment(root, key) == read(root / "manifest.json")["inputs"][key],
        "wrong task",
    )
    rows = {}
    for arm in arms:
        rows[arm] = submit(root, f, arm, live)
    require(
        rows["high"]["opening"] == rows["low"]["opening"]
        and rows["high"]["run"] != rows["low"]["run"],
        "different briefs",
    )
    home = root / "runs" / key
    if live:
        pinned(home / "pair.json", rows)
    require(read(home / "pair.json") == rows, "changed pair")
    result = dict(
        task=key,
        first=arms[0],
        selection_s=info["selection_s"],
        memory_bytes=(native.memory_record(root, key) or {}).get("bytes", 0),
    )
    for arm in arms:
        out = home / arm
        record = out / "grade.json"
        if regrade or (live and not record.exists()):
            grade = w.grade(f, out / "work", checks)
            measured = dict(pair=digest(home / "pair.json"), arm=arm, grade=grade)
            if live and not record.exists():
                w.save(record, measured)
            require(read(record) == measured, "inconsistent independent replay")
        saved = read(record)
        require(
            saved["pair"] == digest(home / "pair.json") and saved["arm"] == arm,
            "different grade",
        )
        grade = saved["grade"]
        require(grade["reason"] != "unverified", "unavailable evaluation")
        result.update(
            {
                arm + "_" + k: v
                for k, v in dict(
                    **rows[arm],
                    passed=int(grade["passed"]),
                    reason=grade["reason"],
                    grade=digest(record),
                ).items()
            }
        )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument("--regrade", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("-j", type=int, default=1)
    p.add_argument("--export", type=Path)
    a = p.parse_args()
    root = native.private_base(a.root)
    plan = manifest(root)
    if a.live:
        pinned(root / "manifest.json", plan)
    require(read(root / "manifest.json") == plan, "different schedule")
    prior = {x["task"]: x for x in read_csv(DATA / "preflight-prior.csv")}

    def job(row):
        result = pair(root, row, a.live, a.regrade)
        t = row[0]
        print("reconciled", t, flush=True)
        return {
            k: v for k, v in prior[t].items() if not k.startswith(("low_", "high_"))
        } | result

    with ThreadPoolExecutor(a.j) as pool:
        rows = list(pool.map(job, schedule()[: a.limit], buffersize=a.j))
    require(manifest(root) == plan, "changed during experiment")
    if a.export:
        require(len(rows) == len(prior), "partial panel")
        write(a.export, rows)


if __name__ == "__main__":
    main()
