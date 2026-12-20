"""Reconstruct submitted patches and regrade in clean macOS sandboxes, without inference."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import subprocess
import time

import history_fixtures as h
import loop_cases
from repair_memory_run import (
    ARMS,
    CASES,
    DEPS,
    HERE,
    MODEL,
    RULES,
    plan,
    selection,
    signature,
    starter,
)
from repair_memory_select import check, excerpt, memory, read, store
import telemetry

WORKER_HASH = "8ac6b86f7951a2584682d5e9f04642b28bb426cb79befda7e165ecf436bede5c"
SELECTOR_HASH = "c0d3e8dada2cf3ba59c53cb22be882fd4ae749678c2516dbd4a81693a44e8e4e"


def check_meter(stats, role, log=None):
    check(
        stats["reported_model"] == MODEL
        and stats["web_calls"] == 0
        and stats["system_sha256"]
        == (WORKER_HASH if role == "worker" else SELECTOR_HASH),
        "Unexpected worker or selector",
    )
    check(
        stats["estimated_usd"]
        == telemetry.estimate({"provider": "fireworks", "model": MODEL}, stats),
        "Price drift",
    )
    if log is not None:
        entry = log[stats["run_id"]]
        check(
            entry["role"] == role
            and entry["model"] == MODEL
            and entry["benchmark"] is True
            and entry["status"] == "completed"
            and entry["effort"] == "high"
            and entry["web"] == "offline"
            and entry["provider"] == "fireworks"
            and all(
                entry.get(k) == stats.get(k)
                for k in (*telemetry.FIELDS, "estimated_usd")
            ),
            "Telemetry conflict",
        )


def preflight(root, log):
    m = read(root / "manifest.json")
    check(
        m["plan"] == plan() and m["model"] == MODEL and m["rules"] == RULES,
        "Plan or worker changed",
    )
    check(
        m["code"] == {f: h.digest((HERE / f).read_bytes()) for f in DEPS}
        and m["launcher"] == signature(root / "launcher")
        and m["selectors"] == selection(root),
        "Benchmark inputs changed",
    )
    for choice in m["selectors"].values():
        check_meter(choice["stats"], "reviewer", log)
    bundles = {}
    for task, rev, sel in CASES:
        cal = m["calibration"][task]
        check(
            cal["fix"] == h.git("rev-parse", rev).decode().strip()
            and cal["parent"] == h.git("rev-parse", rev + "^").decode().strip(),
            "wrong fixture",
        )
        src = h.snapshot(cal["parent"])
        tests = loop_cases.regression(cal["fix"], sel)
        check(
            h.fingerprint(src) == cal["bad"]["source"]
            and h.fingerprint(tests[0]) == cal["tests"]
            and set(cal["bad"]["hidden"]) == set(cal["fixed"]["hidden"])
            and set(cal["fixed"]["hidden"].values()) == {"passed"}
            and "failed" in cal["bad"]["hidden"].values(),
            "invalid test calibration",
        )
        bundles[task] = (src, tests, cal)
    return m, bundles


def submission(folder, record):
    delta = {}
    draft = folder / "draft"
    check(not draft.is_symlink(), "linked draft")
    for path in draft.rglob("*"):
        check(not path.is_symlink(), "linked patch")
        if path.is_dir():
            continue
        name = path.relative_to(draft).as_posix()
        check(
            name.startswith("src/")
            and path.suffix == ".py"
            and path.is_file()
            and path.stat().st_size <= 2000000,
            "unexpected patch path",
        )
        delta[name] = path.read_bytes()
    if record["patch"] is None:
        check(not delta, "invalid draft has files")
        return None
    check(h.fingerprint(delta) == record["patch"], "draft changed")
    return delta


def evaluate(files, tests, cal):
    public = h.outcomes(h.execute(files))
    hidden = h.outcomes(h.execute(files, tests))
    check(
        public.keys() == cal["fixed"]["public"].keys()
        and hidden.keys() == cal["fixed"]["hidden"].keys(),
        "changed test set",
    )
    return public, hidden


def grade(fixture, delta):
    src, tests, cal = fixture
    if delta is None:
        return "invalid", None, None
    files = {**src, **delta}
    try:
        public, hidden = evaluate(files, tests, cal)
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        # A broken import can prevent test collection. Rebuild the unmodified
        # starter first and demand the calibrated result before blaming a patch.
        control = evaluate(src, tests, cal)
        check(control == (cal["bad"]["public"], cal["bad"]["hidden"]), "control drift")
        try:
            public, hidden = evaluate(files, tests, cal)
        except type(error):
            return "invalid", None, None
        raise RuntimeError("Intermittent evaluation error, recheck draft") from error
    passed = public == cal["fixed"]["public"] and hidden == cal["fixed"]["hidden"]
    return ("pass" if passed else "failed"), public, hidden


def inspect(root, m, bundles, job, log):
    folder = root / f"trial-{job['order']:03d}"
    record = read(folder / "record.json")
    task, arm = job["task"], job["arm"]
    fixture = bundles[task]
    check(
        record["job"] == job
        and record["starter"] == h.fingerprint(starter(fixture[2])),
        "wrong assignment or source",
    )
    choice = m["selectors"].get(f"{task}-{arm}", {})
    ids = choice.get("selected", [])
    text = excerpt(ids)
    selected = folder / "selected"
    check(
        record["memory_hash"] == h.digest(text.encode())
        and (selected.read_text() == text if text else not selected.exists()),
        "wrong memory",
    )
    s = record["stats"]
    check_meter(s, "worker", log)
    if log is not None:
        run = log[s["run_id"]]
        check(
            run["memory_mode"] == arm
            and run["memory_bytes"]
            == (len(memory.reviewed(selected).encode()) if text else 0)
            and record["started"] <= run["at"] <= record["finished"],
            "wrong memory or completion",
        )
    delta = submission(folder, record)
    verdict, public, hidden = grade(fixture, delta)
    store(
        folder / "grade.json",
        dict(verdict=verdict, public=public, hidden=hidden, patch=record["patch"]),
    )
    selector = choice.get("stats", {})
    worker_usd = s["estimated_usd"]
    selection_usd = selector.get("estimated_usd", 0)
    cost = (
        None
        if None in (worker_usd, selection_usd)
        else round(worker_usd + selection_usd, 9)
    )
    return dict(
        **job,
        grade=verdict,
        passed=verdict == "pass",
        usd=cost,
        worker_usd=worker_usd,
        selector_usd=selection_usd,
        seconds=round(s["seconds"] + selector.get("seconds", 0), 3),
        worker_seconds=s["seconds"],
        selector_seconds=selector.get("seconds", 0),
        notes=" ".join(ids),
        memory_bytes=len(text.encode()),
        run_id=s["run_id"],
        selector_id=selector.get("run_id", ""),
        patch=record["patch"],
        changed=len(delta or {}),
        hidden=len(fixture[2]["fixed"]["hidden"]),
        failed_tests=sum(v != "passed" for v in hidden.values()) if hidden else None,
        **{
            k: s[k]
            for k in (
                "requests",
                "metered",
                "tools",
                "input",
                "output",
                "cached",
                "reasoning",
            )
        },
    )


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--partial", action="store_true", help="Regrade submitted drafts only"
    )
    parser.add_argument(
        "--telemetry",
        action="store_true",
        help="Reconcile with this Mac's local records",
    )
    parser.add_argument(
        "--record",
        action="store_true",
        help="Record independently checked worker outcomes",
    )
    parser.add_argument("--jobs", type=int, default=5)
    args = parser.parse_args()
    root = args.root.resolve()
    start = time.monotonic()
    # Freeze the set of submitted drafts before reading the event log. A job
    # may finish during preflight when grading a live run with --partial.
    jobs = [
        j for j in plan() if (root / f"trial-{j['order']:03d}/record.json").exists()
    ]
    log = telemetry.access(strict=True) if args.telemetry or args.record else None
    m, bundles = preflight(root, log)
    check(jobs and (args.partial or len(jobs) == len(m["plan"])), "incomplete repairs")
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda j: inspect(root, m, bundles, j, log), jobs))
    check(len({r["run_id"] for r in rows}) == len(rows), "duplicate worker")
    if args.record:
        for r in rows:
            expected = "passed" if r["passed"] else "failed"
            if log[r["run_id"]]["outcome"] != expected:
                telemetry.command(["outcome", r["run_id"], expected])
    write_csv(root / ("partial.csv" if args.partial else "repairs.csv"), rows)
    for arm in ARMS:
        group = [r for r in rows if r["arm"] == arm]
        print(
            arm,
            sum(r["passed"] for r in group),
            len(group),
            "missing prices",
            sum(r["usd"] is None for r in group),
        )
    print("seconds", round(time.monotonic() - start, 2))


if __name__ == "__main__":
    main()
