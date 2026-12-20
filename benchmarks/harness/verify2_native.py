"""Native production-launcher replay for the first eight dsdig revisions.

Prepare calibrates visible and hidden controls, writes the assigned task files,
creates one clean git project per issue for memory lookup, and saves each
``delegate memory worker --task`` shortlist for parent review.  Before running
the live step, a parent may optionally place one reviewed excerpt per issue at
``BASE/memory/<key>.md``; otherwise no memory excerpt is passed.

Run creates a fresh git-initialized worktree for every case/arm attempt and
invokes the installed ``delegate worker`` CLI with an explicit project Python
outside the worktree.  The three arms are low and high with public repair
checking plus an identical high overhead control without ``--repair-check``.
All stdout/stderr, launch details, per-attempt metering (including a linked
revision), wall/worker overhead and independent visible/hidden grades are
saved under ``BASE/runs/<key>/<arm>``.  ``BASE/results.json`` is a concise
machine-readable view. A run is complete only when every expected attempt has a
complete, metered result and hidden grade. A partial launch blocks resampling.
Preserve and inspect its raw receipts. Sum distinct model runs, including high
revisions and any provider retries charged in their receipts. Count identical
receipt lines for one run ID only once.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
import traceback

import revision_cases as cases
from revision_cases import r, repair
from worker_replay import h

PUBLIC = cases.PUBLIC
TASKS = tuple(list(cases.TASKS)[:8])
SEED = 191230
DELEGATE = Path.home() / ".local/bin/delegate"
PRIVATE_ROOT = Path("/private/tmp")
ARMS = ("low-repair", "high-repair", "high-control")
ARM_CONFIG = {
    "low-repair": ("low", True),
    "high-repair": ("high", True),
    "high-control": ("high", False),
}
SYSTEM_SHA256 = h.digest((r.routing.ASSETS / "compact-both.md").read_bytes())
GIT = shutil.which("git") or "/usr/bin/git"
GIT_ENV = {
    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    "HOME": str(Path.home()),
    "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
}


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    r.save(path, data)


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def private_base(value):
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError("BASE must be an absolute path under /private/tmp")
    path = path.resolve()
    if not path.is_relative_to(PRIVATE_ROOT) or path == PRIVATE_ROOT:
        raise ValueError("Use a private scratch subdirectory under /private/tmp")
    if path.exists():
        if not path.is_dir():
            raise ValueError("BASE must be a directory")
        if path.stat().st_uid != os.getuid():
            raise ValueError("BASE must be owned by the current user")
        os.chmod(path, 0o700)
    else:
        path.mkdir(mode=0o700, parents=True)
        os.chmod(path, 0o700)
    return path


def tree(root):
    files = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        if p.is_symlink() or not (p.is_dir() or p.is_file()):
            raise ValueError(f"Special file in worktree: {rel}")
        if p.is_file():
            files[rel] = p.read_bytes()
    return files


def git_init(root, commit=True):
    subprocess.run([GIT, "init", "-q"], cwd=root, check=True, env=GIT_ENV)
    if not commit:
        return
    subprocess.run([GIT, "add", "-A"], cwd=root, check=True, env=GIT_ENV)
    subprocess.run(
        [
            GIT,
            "-c",
            "user.name=verify2-native",
            "-c",
            "user.email=verify2-native@example.invalid",
            "commit",
            "-q",
            "-m",
            "starter",
        ],
        cwd=root,
        check=True,
        env=GIT_ENV,
    )


def make_project(base, key, starter):
    root = base / "projects" / key
    if root.exists():
        if tree(root) != starter:
            raise ValueError(f"Unexpected prepared project tree for {key}")
        return root
    root.parent.mkdir(parents=True, exist_ok=True)
    root.mkdir(mode=0o700)
    h.write(root, starter)
    git_init(root, commit=True)
    if tree(root) != starter:
        raise ValueError(f"Prepared project differs from starter for {key}")
    return root


def select_tasks(values):
    if not values:
        return list(TASKS)
    if len(set(values)) != len(values):
        raise ValueError("Duplicate task assignment")
    if not set(values) <= set(TASKS):
        raise ValueError("Unknown task")
    return list(values)


def memory_path(base, key):
    return base / "memory" / (key + ".md")


def memory_record(base, key):
    path = memory_path(base, key)
    if not path.exists():
        return None
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Reviewed memory must be a regular file: {path}")
    data = path.read_bytes()
    if not data.strip() or b"\0" in data or len(data) > 40000:
        raise ValueError(
            f"Reviewed memory for {key} must be non-empty, text and at most 40,000 bytes"
        )
    return {
        "path": str(path),
        "bytes": len(data),
        "sha256": h.digest(data),
    }


def validate_python(value, work=None):
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError("--python must be an absolute path")
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError("--python must be an executable file")
    resolved = path.resolve()
    if work is not None and resolved.is_relative_to(work.resolve()):
        raise ValueError("--python must be outside the attempt worktree")
    return str(path)


def task_path(base, key, arm):
    _, use_repair = ARM_CONFIG[arm]
    return base / "prepare" / key / ("brief.md" if use_repair else "assigned.md")


def delegate_command(base, key, arm, python_path, memory=None, timeout=None):
    effort, use_repair = ARM_CONFIG[arm]
    cmd = [
        str(DELEGATE),
        "worker",
        "--parent",
        "codex",
        "--benchmark",
        "--web",
        "offline",
        "--worker-kind",
        "localized",
        "--memory-mode",
        "hybrid",
    ]
    if memory:
        cmd.extend(["--memory", memory["path"]])
    cmd.extend(
        [
            "--python",
            python_path,
            "--effort",
            effort,
            "--task",
            str(task_path(base, key, arm)),
        ]
    )
    if use_repair:
        cmd.extend(["--repair-check", PUBLIC, "--repair-effort", "high"])
    if timeout is not None:
        cmd.extend(["--timeout", str(timeout)])
    return cmd


def schedule(tasks, arms=ARMS, seed=SEED):
    jobs = [(key, arm) for key in tasks for arm in arms]
    random.Random(seed).shuffle(jobs)
    return jobs


def prepare_one(base, key, memory_root=None):
    f = cases.fixture(key)
    cases.calibrate(base, key)
    calibration = base / (key + ".fresh")
    meta = load(calibration)
    r.validate(f, meta)
    prep = base / "prepare" / key
    prep.mkdir(parents=True, exist_ok=True)
    brief = f.brief.strip()
    assigned = repair.assignment(brief, PUBLIC)
    write_text(prep / "brief.md", brief)
    write_text(prep / "assigned.md", assigned)
    project = make_project(base, key, f.starter)
    command = [str(DELEGATE), "memory", "worker", "--task", str(prep / "assigned.md")]
    start = time.monotonic()
    cp = subprocess.run(
        command, cwd=memory_root or project, capture_output=True, text=True
    )
    selection_s = time.monotonic() - start
    if cp.returncode != 0:
        raise ValueError(
            f"Memory shortlist failed for {key}: {cp.stderr[-400:].strip()}"
        )
    try:
        shortlist = json.loads(cp.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid memory shortlist JSON for {key}") from exc
    if not isinstance(shortlist, dict) or not isinstance(
        shortlist.get("candidates"), list
    ):
        raise ValueError(f"Unexpected memory shortlist for {key}")
    save(prep / "shortlist.json", shortlist)
    if cp.stderr:
        write_text(prep / "memory_stderr.txt", cp.stderr)
    record = {
        "task": key,
        "revision": f.revision,
        "starter": h.fingerprint(f.starter),
        "tests": f.tests,
        "brief_sha256": h.digest(brief.encode()),
        "assigned_sha256": h.digest(assigned.encode()),
        "calibration": str(calibration),
        "calibration_sha256": h.digest(calibration.read_bytes()),
        "project": str(project),
        "memory_command": command,
        "memory_root": str(memory_root or project),
        "selection_s": selection_s,
        "shortlist": str(prep / "shortlist.json"),
        "candidates": len(shortlist["candidates"]),
        "reviewed_memory": str(memory_path(base, key)),
    }
    save(prep / "prepare.json", record)
    return record


def prepare(base, tasks, memory_root=None):
    records = [prepare_one(base, key, memory_root) for key in tasks]
    manifest = {
        "schema": 1,
        "study": "verify2_native",
        "seed": SEED,
        "tasks": list(tasks),
        "public": PUBLIC,
        "arms": {
            arm: {
                "effort": ARM_CONFIG[arm][0],
                "repair_check": PUBLIC if ARM_CONFIG[arm][1] else None,
                "repair_effort": "high" if ARM_CONFIG[arm][1] else None,
            }
            for arm in ARMS
        },
        "python": cases.python(base),
        "prepared": records,
        "manual_step": "Review each shortlist and optionally write BASE/memory/<key>.md before run --live.",
    }
    save(base / "prepare" / "manifest.json", manifest)
    return manifest


def parse_stream(text):
    entries = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            entries.append(value)
    routes = [
        e
        for e in entries
        if "role" in e
        and "harness" in e
        and "run_id" not in e
        and "public_pass" not in e
    ]
    finals = [e for e in entries if "public_pass" in e or "public_tests" in e]
    receipts = [
        e
        for e in entries
        if isinstance(e.get("run_id"), str)
        and "public_pass" not in e
        and "public_tests" not in e
    ]
    return routes, receipts, finals


def validate_route(route, effort, use_repair, work):
    expected = {
        "harness": "freehand",
        "model": r.previous.MODEL,
        "role": "worker",
        "prompt": "compact-both",
        "web": "offline",
        "provider": r.routing.FIRE,
        "effort": effort,
    }
    for key, value in expected.items():
        if route.get(key) != value:
            raise ValueError(f"Unexpected route {key}: {route.get(key)!r}")
    if route.get("parent", {}).get("parent_harness") != "codex":
        raise ValueError("Unexpected parent route")
    if Path(route.get("root", "")).resolve() != work.resolve():
        raise ValueError("Unexpected repository root")
    if use_repair:
        if route.get("repair_check") != PUBLIC or route.get("repair_effort") != "high":
            raise ValueError("Unexpected repair check route")
    elif "repair_check" in route or "repair_effort" in route:
        raise ValueError("Control route unexpectedly includes repair check")


def validate_receipts(raw, route, use_repair):
    attempts = []
    seen = {}
    duplicate_lines = 0
    for obj in raw:
        run_id = obj.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            raise ValueError("Missing run id in receipt")
        if run_id in seen:
            if seen[run_id] != obj:
                raise ValueError("Conflicting duplicate run id receipts")
            duplicate_lines += 1
            continue
        seen[run_id] = obj
        attempts.append(obj)
    limit = (1, 2) if use_repair else (1,)
    if len(attempts) not in limit:
        raise ValueError(f"Expected {limit} model attempts, saw {len(attempts)}")
    enriched = []
    for i, stats in enumerate(attempts):
        price = r.telemetry.estimate(route, stats)
        if price is None or stats.get("estimated_usd") != price:
            raise ValueError("Missing, partial or mispriced metering")
        if stats.get("reported_model") != route["model"]:
            raise ValueError("Unexpected reported model")
        if stats.get("system_sha256") != SYSTEM_SHA256:
            raise ValueError("Unexpected system prompt fingerprint")
        for field in ("requests", "metered", "tools"):
            if type(stats.get(field)) is not int or stats[field] < 0:
                raise ValueError(f"Invalid metering field {field}")
        if stats["requests"] <= 0 or stats["metered"] != stats["requests"]:
            raise ValueError("Unmetered model request")
        seconds = stats.get("seconds")
        if (
            type(seconds) not in (int, float)
            or not math.isfinite(seconds)
            or seconds < 0
        ):
            raise ValueError("Invalid worker duration")
        reasoning = stats.get("reasoning")
        if reasoning is not None and (type(reasoning) is not int or reasoning < 0):
            raise ValueError("Invalid reasoning counter")
        if "web_calls" in stats and (
            type(stats["web_calls"]) is not int or stats["web_calls"] < 0
        ):
            raise ValueError("Invalid web counter")
        attempt_effort = "high" if use_repair and i == 1 else route["effort"]
        enriched.append(
            dict(
                stats,
                attempt=i + 1,
                attempt_effort=attempt_effort,
                retry_of=attempts[i - 1]["run_id"] if i else None,
            )
        )
    return enriched, duplicate_lines


def validate_final(finals, attempts, returncode, use_repair):
    if not use_repair:
        if finals:
            raise ValueError("Unexpected final repair result for control")
        if returncode != 0:
            raise ValueError(f"Delegate exit {returncode}")
        return None
    if len(finals) != 1:
        raise ValueError("Missing final public check result")
    final = finals[0]
    if type(final.get("public_tests")) is not int or final["public_tests"] <= 0:
        raise ValueError("Invalid public test count")
    if type(final.get("public_pass")) is not bool:
        raise ValueError("Invalid public pass flag")
    if final.get("run_id") != attempts[-1]["run_id"]:
        raise ValueError("Final result does not match last launch")
    expected_rc = 0 if final["public_pass"] else 1
    if returncode != expected_rc:
        raise ValueError(f"Unexpected delegate exit {returncode}")
    if len(attempts) == 1 and not final["public_pass"]:
        raise ValueError("Failed public check without a revision")
    return final


def freeze(work, dest):
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    special = []
    large = []
    for p in sorted(
        work.rglob("*"), key=lambda x: (len(x.relative_to(work).parts), x.name)
    ):
        rel = p.relative_to(work).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        target = dest / rel
        if p.is_symlink():
            target.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(os.readlink(p), target)
        elif p.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif p.is_file():
            if p.stat().st_size > 5_000_000:
                large.append(rel)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(p.read_bytes())
        else:
            special.append(rel)
    return special, large


def public_check(work, f, meta, python_path):
    path = work / PUBLIC
    if path.is_symlink() or not path.is_file():
        return {"passed": False, "error": "public test missing or special"}
    try:
        if path.stat().st_size != len(f.starter[PUBLIC]):
            return {"passed": False, "error": "public test changed"}
        data = path.read_bytes()
    except OSError as exc:
        return {"passed": False, "error": f"public test unreadable: {exc}"}
    if data != f.starter[PUBLIC]:
        return {"passed": False, "error": "public test changed"}
    try:
        result = repair.Check(
            work, work, r.route("fh-high"), str(python_path), PUBLIC
        ).run()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        return {"passed": False, "error": str(exc)[-400:]}
    out = {
        "passed": result.failure is None,
        "failure": result.failure,
        "count": result.count,
        "suite": result.suite,
    }
    if result.suite != meta.get("suite"):
        out["passed"] = False
        out["error"] = "public suite mismatch"
    return out


def attempt_totals(attempts):
    fields = (
        "estimated_usd",
        "seconds",
        "tools",
        "requests",
        "metered",
        "input",
        "cached",
        "output",
        "reasoning",
        "web_calls",
    )
    totals = {}
    for field in fields:
        values = [a.get(field) for a in attempts]
        if field in ("estimated_usd", "seconds"):
            totals[field] = round(sum(values), 9 if field == "estimated_usd" else 3)
        elif all(type(v) is int for v in values):
            totals[field] = sum(values)
        else:
            totals[field] = None
    return totals


def verdicts(public, grade, final):
    # A launcher decision and the independent post-run replay are separate evidence.
    rerun = None if public.get("error") else public["passed"]
    hidden = None if grade.get("reason") == "unverified" else grade["passed"]
    accepted = final["public_pass"] if final is not None else rerun
    known = rerun is not None and hidden is not None
    return dict(
        public_pass=accepted,
        replay_pass=rerun,
        hidden_pass=hidden,
        verified=bool(accepted and rerun and hidden),
        unresolved=not known,
        disagreement=known and accepted != rerun,
        false_accept=bool(accepted and known and not (rerun and hidden)),
    )


def replay_evidence(out, key, arm, row):
    base = out.parents[2]
    launch = load(out / "launch.json")
    process = load(out / "process.json")
    stderr = (out / "stderr.txt").read_text()
    stdout = (out / "stdout.txt").read_text()
    routes, raw, finals = parse_stream(stderr)
    (route,) = routes
    effort, check = ARM_CONFIG[arm]
    validate_route(route, effort, check, out / "work")
    attempts, duplicates = validate_receipts(raw, route, check)
    final = validate_final(finals, attempts, process["returncode"], check)
    memory = memory_record(base, key)
    task = task_path(base, key, arm)
    return (
        memory == launch["memory"] == row["memory"]
        and launch["command"]
        == delegate_command(base, key, arm, launch["python"], memory, launch["timeout"])
        and launch["task_file_sha256"] == h.digest(task.read_bytes())
        and process["launch"] == h.digest((out / "launch.json").read_bytes())
        and process["stdout"] == row["stdout_sha256"] == h.digest(stdout.encode())
        and process["stderr"] == row["stderr_sha256"] == h.digest(stderr.encode())
        and process["duration"] == row["duration_seconds"] == row["process_seconds"]
        and process["returncode"] == row["returncode"]
        and attempts == row["attempts"]
        and duplicates == row["duplicate_receipt_lines"]
        and route == row["route"]
        and final == row["final"]
        and load(out / "grade.json") == row["grade"]
        and load(out / "public.json") == row["public"]
        and row["totals"] == attempt_totals(attempts)
        and all(
            row[k] is v for k, v in verdicts(row["public"], row["grade"], final).items()
        )
    )


def complete_result(out, key, arm):
    result_path = out / "result.json"
    if not result_path.is_file():
        return None
    try:
        row = load(result_path)
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    if (
        not isinstance(row, dict)
        or row.get("schema") != 1
        or row.get("complete") is not True
        or row.get("status") != "completed"
        or row.get("task") != key
        or row.get("arm") != arm
    ):
        return None
    for name in (
        "launch.json",
        "grade.json",
        "public.json",
        "stdout.txt",
        "stderr.txt",
    ):
        if not (out / name).is_file():
            return None
    attempts = row.get("attempts")
    if not isinstance(attempts, list) or not attempts:
        return None
    if not all(
        isinstance(a, dict) and isinstance(a.get("run_id"), str) for a in attempts
    ):
        return None
    if attempts[0].get("retry_of") is not None:
        return None
    if len(attempts) > 2:
        return None
    if len(attempts) == 2 and attempts[1].get("retry_of") != attempts[0]["run_id"]:
        return None
    costs = []
    worker_seconds = []
    for attempt in attempts:
        for field in ("estimated_usd", "seconds"):
            value = attempt.get(field)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                return None
        costs.append(attempt["estimated_usd"])
        worker_seconds.append(attempt["seconds"])
    if row.get("receipt_count") != len(attempts):
        return None
    if row.get("revision") is not (len(attempts) == 2):
        return None
    if row.get("estimated_usd") != round(sum(costs), 9):
        return None
    if row.get("worker_seconds") != round(sum(worker_seconds), 3):
        return None
    grade = row.get("grade")
    public = row.get("public")
    if not isinstance(grade, dict) or not isinstance(public, dict):
        return None
    try:
        if not replay_evidence(out, key, arm, row):
            return None
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        return None
    for field in ("duration_seconds", "estimated_usd", "worker_seconds"):
        value = row.get(field)
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            return None
    return row


def trial(base, key, arm, python_path, timeout=None):
    out = base / "runs" / key / arm
    existing = complete_result(out, key, arm)
    if existing is not None:
        if load(out / "launch.json")["python"] != str(python_path):
            raise ValueError("Changed Python interpreter")
        return existing
    if out.exists():
        raise ValueError(
            f"Existing incomplete attempt at {out}. Preserve and inspect it. No relaunch."
        )
    f = cases.fixture(key)
    calibration = base / (key + ".fresh")
    if not calibration.is_file():
        raise ValueError(f"Missing calibration {calibration}; run prepare first")
    meta = load(calibration)
    r.validate(f, meta)
    prep = base / "prepare" / key
    brief_path = prep / "brief.md"
    assigned_path = prep / "assigned.md"
    brief = f.brief.strip()
    assigned = repair.assignment(brief, PUBLIC)
    if not brief_path.is_file() or not assigned_path.is_file():
        raise ValueError(f"Missing prepared task files for {key}; run prepare first")
    if brief_path.read_text() != brief or assigned_path.read_text() != assigned:
        raise ValueError(f"Prepared task drift for {key}")
    memory = memory_record(base, key)
    effort, use_repair = ARM_CONFIG[arm]
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    work.mkdir(mode=0o700)
    h.write(work, f.starter)
    git_init(work, commit=True)
    if tree(work) != f.starter:
        raise ValueError("Fresh worktree differs from starter")
    python_arg = validate_python(python_path, work)
    cmd = delegate_command(base, key, arm, python_arg, memory, timeout)
    launch = {
        "schema": 1,
        "task": key,
        "arm": arm,
        "effort": effort,
        "repair_check": PUBLIC if use_repair else None,
        "repair_effort": "high" if use_repair else None,
        "command": cmd,
        "task_file": str(task_path(base, key, arm)),
        "task_file_sha256": h.digest(task_path(base, key, arm).read_bytes()),
        "brief_sha256": h.digest(brief.encode()),
        "assigned_sha256": h.digest(assigned.encode()),
        "python": python_arg,
        "memory": memory,
        "starter": h.fingerprint(f.starter),
        "start_epoch": time.time(),
        "memory_mode": "hybrid",
        "timeout": timeout,
    }
    save(out / "launch.json", launch)
    start = time.monotonic()
    cp = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
    duration = round(time.monotonic() - start, 3)
    (out / "stdout.txt").write_text(cp.stdout)
    (out / "stderr.txt").write_text(cp.stderr)

    save(
        out / "process.json",
        dict(
            returncode=cp.returncode,
            duration=duration,
            launch=h.digest((out / "launch.json").read_bytes()),
            stdout=h.digest(cp.stdout.encode()),
            stderr=h.digest(cp.stderr.encode()),
        ),
    )
    route = None
    try:
        routes, raw_receipts, finals = parse_stream(cp.stderr)
        if len(routes) != 1:
            raise ValueError(f"Expected one route line, saw {len(routes)}")
        route = routes[0]
        validate_route(route, effort, use_repair, work)
        attempts, duplicates = validate_receipts(raw_receipts, route, use_repair)
        final = validate_final(finals, attempts, cp.returncode, use_repair)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        row = {
            "schema": 1,
            "task": key,
            "arm": arm,
            "effort": effort,
            "repair_check": PUBLIC if use_repair else None,
            "complete": False,
            "status": "incomplete",
            "error": str(exc)[-800:],
            "duration_seconds": duration,
            "returncode": cp.returncode,
            "route": route,
        }
        save(out / "result.json", row)
        print(f"{key} {arm} incomplete: {row['error']}", flush=True)
        return row

    try:
        special, large = freeze(work, out / "submission")
        grade_target = work if special or large else out / "submission"
        if grade_target == out / "submission":
            git_init(grade_target, commit=True)
        grade = r.grade(f, grade_target, meta)
        save(out / "grade.json", grade)
        public = public_check(grade_target, f, meta, python_arg)
        save(out / "public.json", public)
    except Exception as exc:
        row = {
            "schema": 1,
            "task": key,
            "arm": arm,
            "effort": effort,
            "repair_check": PUBLIC if use_repair else None,
            "complete": False,
            "status": "incomplete",
            "error": f"grading failed: {str(exc)[-700:]}",
            "duration_seconds": duration,
            "returncode": cp.returncode,
            "route": route,
            "attempts": attempts,
        }
        save(out / "result.json", row)
        print(f"{key} {arm} incomplete: {row['error']}", flush=True)
        return row

    totals = attempt_totals(attempts)
    outcomes = verdicts(public, grade, final)
    row = {
        "schema": 1,
        "task": key,
        "arm": arm,
        "effort": effort,
        "repair_check": PUBLIC if use_repair else None,
        "repair_effort": "high" if use_repair else None,
        "complete": True,
        "status": "completed",
        **outcomes,
        "grade_reason": grade.get("reason"),
        "grade": grade,
        "public": public,
        "changed": grade.get("changed", []),
        "submission": grade.get("source"),
        "duration_seconds": duration,
        "process_seconds": duration,
        "worker_seconds": totals["seconds"],
        "overhead_seconds": max(0.0, round(duration - totals["seconds"], 3)),
        "estimated_usd": totals["estimated_usd"],
        "totals": totals,
        "receipt_count": len(attempts),
        "revision": len(attempts) == 2,
        "duplicate_receipt_lines": duplicates,
        "attempts": attempts,
        "final": final,
        "route": route,
        "memory": memory,
        "returncode": cp.returncode,
        "worktree": str(work),
        "submission_path": str(out / "submission"),
        "stdout_sha256": h.digest(cp.stdout.encode()),
        "stderr_sha256": h.digest(cp.stderr.encode()),
    }
    save(out / "result.json", row)
    print(
        f"{key} {arm} complete {'verified' if outcomes['verified'] else 'unverified'} "
        f"public={outcomes['public_pass']} hidden={outcomes['hidden_pass']} ${totals['estimated_usd']:.6f}",
        flush=True,
    )
    return row


def compact_row(row):
    return {
        "task": row["task"],
        "arm": row["arm"],
        "effort": row["effort"],
        "repair_check": row.get("repair_check"),
        "repair_effort": row.get("repair_effort"),
        "verified": row["verified"],
        "public_pass": row["public_pass"],
        "replay_pass": row["replay_pass"],
        "unresolved": row["unresolved"],
        "disagreement": row["disagreement"],
        "hidden_pass": row["hidden_pass"],
        "false_accept": row["false_accept"],
        "grade_reason": row.get("grade_reason"),
        "public_error": (row.get("public") or {}).get("error"),
        "estimated_usd": row["estimated_usd"],
        "worker_seconds": row["worker_seconds"],
        "process_seconds": row["process_seconds"],
        "overhead_seconds": row["overhead_seconds"],
        "tools": row.get("totals", {}).get("tools"),
        "requests": row.get("totals", {}).get("requests"),
        "revision": row["revision"],
        "receipt_count": row["receipt_count"],
        "memory_bytes": (row.get("memory") or {}).get("bytes", 0),
        "changed": row.get("changed", []),
        "submission": row.get("submission"),
        "attempts": [
            {
                "run_id": a["run_id"],
                "effort": a.get("attempt_effort"),
                "retry_of": a.get("retry_of"),
                "estimated_usd": a.get("estimated_usd"),
                "seconds": a.get("seconds"),
                "tools": a.get("tools"),
                "requests": a.get("requests"),
            }
            for a in row["attempts"]
        ],
    }


def collect(base, tasks, arms):
    rows = []
    incomplete = []
    for key in tasks:
        for arm in arms:
            out = base / "runs" / key / arm
            row = complete_result(out, key, arm)
            if row is not None:
                rows.append(row)
                continue
            entry = {"task": key, "arm": arm, "status": "missing"}
            if out.exists():
                result_path = out / "result.json"
                entry["status"] = "incomplete"
                if result_path.is_file():
                    try:
                        partial = load(result_path)
                        entry["status"] = partial.get("status", "incomplete")
                        entry["complete"] = partial.get("complete", False)
                        if partial.get("error"):
                            entry["error"] = partial["error"]
                        if entry["status"] == "completed" or entry["complete"] is True:
                            entry["status"] = "incomplete"
                            entry["error"] = "incomplete or missing saved artifacts"
                    except (OSError, ValueError, json.JSONDecodeError):
                        entry["status"] = "incomplete"
                        entry["error"] = "unreadable result"
                else:
                    entry["error"] = "missing result receipt"
            incomplete.append(entry)
    return rows, incomplete


def summarize(rows, incomplete, expected):
    arms = {}
    for arm in ARMS:
        selected = [r for r in rows if r["arm"] == arm]
        verified = sum(1 for r in selected if r["verified"])
        usd = round(sum(r["estimated_usd"] for r in selected), 9)
        worker = round(sum(r["worker_seconds"] for r in selected), 3)
        process = round(sum(r["process_seconds"] for r in selected), 3)
        arms[arm] = {
            "effort": ARM_CONFIG[arm][0],
            "repair_check": PUBLIC if ARM_CONFIG[arm][1] else None,
            "repair_effort": "high" if ARM_CONFIG[arm][1] else None,
            "completed": len(selected),
            "verified": verified,
            "public_passes": sum(1 for r in selected if r["public_pass"]),
            "disagreements": sum(1 for r in selected if r["disagreement"]),
            "false_accepts": sum(1 for r in selected if r["false_accept"]),
            "revisions": sum(1 for r in selected if r["revision"]),
            "grade_unverified": sum(1 for r in selected if r["unresolved"]),
            "estimated_usd": usd,
            "usd_per_verified": round(usd / verified, 9) if verified else None,
            "worker_seconds": worker,
            "process_seconds": process,
            "overhead_seconds": round(process - worker, 3),
            "seconds_per_verified": round(worker / verified, 3) if verified else None,
            "tools": sum((r.get("totals") or {}).get("tools") or 0 for r in selected),
        }
    complete = len(rows)
    grade_unverified = sum(1 for r in rows if r["unresolved"])
    return {
        "study_complete": (
            complete == expected and not incomplete and grade_unverified == 0
        ),
        "expected_attempts": expected,
        "complete_attempts": complete,
        "incomplete_attempts": len(incomplete),
        "grade_unverified": grade_unverified,
        "missing_evidence": len(incomplete) + grade_unverified,
        "arms": arms,
    }


def build_results(base, tasks, arms):
    rows, incomplete = collect(base, tasks, arms)
    order_tasks = {k: i for i, k in enumerate(tasks)}
    order_arms = {a: i for i, a in enumerate(arms)}
    rows.sort(
        key=lambda r: (order_tasks.get(r["task"], 999), order_arms.get(r["arm"], 999))
    )
    incomplete.sort(
        key=lambda r: (order_tasks.get(r["task"], 999), order_arms.get(r["arm"], 999))
    )
    expected = len(tasks) * len(arms)
    summary = summarize(rows, incomplete, expected)
    return {
        "schema": 1,
        "study": "verify2_native",
        "description": "Production delegate --repair-check replay on earlier dsdig fixtures; separate from the blind benchmark.",
        "seed": SEED,
        "tasks": list(tasks),
        "arms": {
            arm: {
                "effort": ARM_CONFIG[arm][0],
                "repair_check": PUBLIC if ARM_CONFIG[arm][1] else None,
                "repair_effort": "high" if ARM_CONFIG[arm][1] else None,
            }
            for arm in arms
        },
        "study_complete": summary["study_complete"],
        "summary": summary,
        "rows": [compact_row(row) for row in rows],
        "incomplete": incomplete,
    }


def write_results(base, tasks=TASKS, arms=ARMS, out=None):
    data = build_results(base, list(tasks), list(arms))
    path = out or (base / "results.json")
    save(path, data)
    return data


def run_jobs(base, tasks, arms, python_path, live, jobs=1, seed=SEED, timeout=None):
    schedule_jobs = schedule(tasks, arms, seed)
    if not live:
        plan = []
        for key, arm in schedule_jobs:
            out = base / "runs" / key / arm
            memory = memory_record(base, key)
            plan.append(
                {
                    "task": key,
                    "arm": arm,
                    "state": "complete"
                    if complete_result(out, key, arm) is not None
                    else "pending",
                    "command": delegate_command(
                        base, key, arm, str(python_path), memory, timeout
                    ),
                }
            )
        return plan
    validate_python(python_path)
    errors = 0
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {
            pool.submit(trial, base, key, arm, str(python_path), timeout): (key, arm)
            for key, arm in schedule_jobs
        }
        for future in as_completed(futures):
            key, arm = futures[future]
            exc = future.exception()
            if exc is not None:
                errors += 1
                print(f"{key} {arm} failed:", file=sys.stderr)
                traceback.print_exception(exc, file=sys.stderr)
    data = write_results(base)
    incomplete_selected = sum(
        1
        for key, arm in schedule_jobs
        if complete_result(base / "runs" / key / arm, key, arm) is None
    )
    summary = {
        "results": str(base / "results.json"),
        "study_complete": data["study_complete"],
        "complete_attempts": data["summary"]["complete_attempts"],
        "incomplete_attempts": data["summary"]["incomplete_attempts"],
        "selected_incomplete": incomplete_selected,
        "errors": errors,
    }
    print(json.dumps(summary, sort_keys=True), flush=True)
    if errors or incomplete_selected:
        raise SystemExit(
            f"{errors} errors; {incomplete_selected} selected attempts incomplete"
        )


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser(
        "prepare", help="Calibrate fixtures, write task files and memory shortlists"
    )
    p.add_argument("base", type=Path)
    p.add_argument(
        "--memory-root", type=Path, help="Real project for shortlist lookup only"
    )
    p.add_argument(
        "--task",
        action="append",
        choices=TASKS,
        help="Task key to prepare; repeatable, default first eight tasks",
    )
    rpar = sub.add_parser(
        "run", help="Run native delegate attempts or print a dry plan"
    )
    rpar.add_argument("base", type=Path)
    rpar.add_argument(
        "--task",
        action="append",
        choices=TASKS,
        help="Restrict to one or more task keys for smoke/resume; default all eight",
    )
    rpar.add_argument(
        "--arm",
        choices=ARMS,
        help="Restrict to one arm for smoke/resume; default all three",
    )
    rpar.add_argument(
        "--python", help="Project Python interpreter (absolute path outside worktree)"
    )
    rpar.add_argument("--seed", type=int, default=SEED)
    rpar.add_argument(
        "--live", action="store_true", help="Actually launch delegate worker calls"
    )
    rpar.add_argument("-j", type=int, default=1)
    rpar.add_argument("--timeout", type=float, default=None)
    rep = sub.add_parser(
        "report", help="Recompute concise BASE/results.json from saved attempts"
    )
    rep.add_argument("base", type=Path)
    rep.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    base = private_base(args.base)
    if args.command == "prepare":
        tasks = select_tasks(args.task)
        manifest = prepare(base, tasks, args.memory_root)
        print(
            json.dumps(
                {
                    "manifest": str(base / "prepare/manifest.json"),
                    "tasks": len(manifest["prepared"]),
                },
                sort_keys=True,
            )
        )
        return
    if args.command == "report":
        data = write_results(base, out=args.out)
        print(
            json.dumps(
                {
                    "results": str(args.out or base / "results.json"),
                    "study_complete": data["study_complete"],
                    "summary": data["summary"],
                },
                sort_keys=True,
            )
        )
        return
    tasks = select_tasks(args.task)
    arms = (args.arm,) if args.arm else ARMS
    python_path = args.python or cases.python(base)
    if args.j < 1:
        parser.error("-j must be at least 1")
    if args.timeout is not None and (
        not math.isfinite(args.timeout) or args.timeout <= 0
    ):
        parser.error("--timeout must be a positive finite number of seconds")
    plan = run_jobs(
        base,
        tasks,
        arms,
        python_path,
        args.live,
        args.j,
        args.seed,
        args.timeout,
    )
    if not args.live:
        print(json.dumps({"seed": args.seed, "jobs": plan}, sort_keys=True))


if __name__ == "__main__":
    main()
