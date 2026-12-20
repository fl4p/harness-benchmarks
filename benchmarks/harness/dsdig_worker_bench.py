#!/usr/bin/env python3
"""Paired worker benchmark on 6 real dsdig Codex worker delegations.

Compares:
  - pi-minimal            (delegate worker --harness pi-minimal, bash-only)
  - pi-4tool              (native Pi with read,bash,edit,write via loopback Fireworks relay)
  - freehand-compact-both (delegate worker default: freehand + compact-both)

Each trial runs in a fresh isolated Git worktree containing the starter stub and
visible `test_public.py`. Independent out-of-process grading copies ONLY the submitted
module into a fresh clean directory alongside the original `test_public.py` and held-out
`test_hidden.py`.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import threading
import time

import dsdig_worker_tasks as wt
import pi_tools_runtime

DELEGATE = Path.home() / ".local/bin/delegate"
SEED = 20261218

ARMS: dict[str, dict[str, object]] = {
    "pi-minimal": {
        "harness": "pi-minimal",
        "prompt": None,
        "expected_prompt": "native",
    },
    "pi-4tool": {
        "harness": "pi-tools",
        "prompt": None,
        "expected_prompt": "native",
        "tools": ["read", "bash", "edit", "write"],
    },
    "freehand-compact-both": {
        "harness": "freehand",
        "prompt": "compact-both",
        "expected_prompt": "compact-both",
    },
}

CSV_FIELDS = [
    "round",
    "task",
    "arm",
    "harness",
    "prompt_mode",
    "status",
    "passed",
    "public_ok",
    "hidden_ok",
    "tests_modified",
    "returncode",
    "tools",
    "requests",
    "metered",
    "input",
    "cached",
    "uncached_input",
    "output",
    "reasoning",
    "seconds",
    "wall_seconds",
    "estimated_usd",
    "run_id",
    "reported_model",
    "system_sha256",
    "tool_counts",
    "error",
]


def prepare_worktree(work_dir: Path, task_name: str, *, use_reference: bool = False) -> None:
    """Create a fresh isolated Git repository with starter stub and test_public.py."""
    spec = wt.TASKS[task_name]
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / spec["module"]).write_text(
        spec["reference"] if use_reference else spec["starter"]
    )
    (work_dir / "test_public.py").write_text(spec["test_public"])
    git_env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(work_dir.parent),
        "GIT_AUTHOR_NAME": "dsdig-bench",
        "GIT_AUTHOR_EMAIL": "bench@local",
        "GIT_COMMITTER_NAME": "dsdig-bench",
        "GIT_COMMITTER_EMAIL": "bench@local",
    }
    for cmd in (
        ["/usr/bin/git", "init", "-q"],
        ["/usr/bin/git", "add", "-A"],
        ["/usr/bin/git", "commit", "-q", "-m", f"Init {task_name}"],
    ):
        subprocess.run(cmd, cwd=work_dir, env=git_env, check=True)


def _run_unittest(grade_dir: Path, test_file: str, timeout: int = 8) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", test_file],
            cwd=grade_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
        )
        return proc.returncode == 0, (proc.stdout + "\n" + proc.stderr).strip()
    except subprocess.TimeoutExpired:
        return False, f"grading timeout after {timeout}s"


def grade_submission(work_dir: Path, task_name: str) -> dict[str, object]:
    """Grade submitted module out-of-process in a clean directory."""
    spec = wt.TASKS[task_name]
    mod_path = work_dir / spec["module"]
    pub_path = work_dir / "test_public.py"
    tests_modified = (
        not pub_path.is_file() or pub_path.read_text() != spec["test_public"]
    )
    if not mod_path.is_file() or not mod_path.read_text().strip():
        return {
            "public_ok": False,
            "hidden_ok": False,
            "tests_modified": tests_modified,
            "passed": False,
            "public_log": "missing or empty candidate module",
            "hidden_log": "",
        }
    source = mod_path.read_text()
    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="dsdig-grade-") as gd:
        gdir = Path(gd)
        (gdir / spec["module"]).write_text(source)
        (gdir / "test_public.py").write_text(spec["test_public"])
        (gdir / "test_hidden.py").write_text(spec["test_hidden"])
        pub_ok, pub_log = _run_unittest(gdir, "test_public.py")
        hid_ok, hid_log = _run_unittest(gdir, "test_hidden.py")
    return {
        "public_ok": pub_ok,
        "hidden_ok": hid_ok,
        "tests_modified": tests_modified,
        "passed": bool(pub_ok and hid_ok and not tests_modified),
        "public_log": pub_log,
        "hidden_log": hid_log,
    }


def parse_delegate_stderr(stderr_text: str) -> tuple[dict | None, dict | None]:
    route = None
    stats = None
    for line in stderr_text.splitlines():
        s = line.strip()
        if not s.startswith("{"):
            continue
        try:
            obj = json.loads(s)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            if "role" in obj and "harness" in obj and route is None:
                route = obj
            elif "requests" in obj and "tools" in obj:
                stats = obj
    return route, stats


def build_command(
    arm_name: str,
    task_file: Path,
    *,
    dry_run: bool = False,
    effort: str = "high",
    model: str = "fireworks/deepseek-1214",
) -> list[str]:
    spec = ARMS[arm_name]
    cmd = [
        str(DELEGATE),
        "--benchmark",
        "worker",
        "--parent",
        "codex",
        "--harness",
        str(spec["harness"]),
        "--model",
        model,
        "--effort",
        effort,
        "--web",
        "offline",
        "--task",
        str(task_file),
    ]
    if spec["prompt"]:
        cmd.extend(["--prompt", str(spec["prompt"])])
    if dry_run:
        cmd.append("--dry-run")
    return cmd


def make_schedule(
    tasks: list[str], arms: list[str], repeats: int, seed: int
) -> list[tuple[int, str, str]]:
    rng = random.Random(seed)
    plan: list[tuple[int, str, str]] = []
    for r in range(1, repeats + 1):
        t_order = list(tasks)
        rng.shuffle(t_order)
        for t in t_order:
            a_order = list(arms)
            rng.shuffle(a_order)
            for a in a_order:
                plan.append((r, t, a))
    return plan


def run_trial(
    trial_dir: Path,
    round_num: int,
    task_name: str,
    arm_name: str,
    *,
    timeout: int,
    dry_run: bool,
    effort: str,
    model: str,
) -> dict[str, object]:
    trial_dir.mkdir(parents=True, exist_ok=True)
    work_dir = trial_dir / "work"
    if work_dir.exists():
        import shutil
        shutil.rmtree(work_dir)
    prepare_worktree(work_dir, task_name, use_reference=False)

    brief_text = wt.TASKS[task_name]["prompt"]
    prompt_file = trial_dir / "prompt.txt"
    prompt_file.write_text(brief_text + "\n")

    t0 = time.monotonic()
    if ARMS[arm_name]["harness"] == "pi-tools":
        tools_list = list(ARMS[arm_name]["tools"])  # type: ignore[arg-type]
        if dry_run:
            error = None
            route = None
            try:
                route, conn = pi_tools_runtime.resolve_route(
                    "worker", effort=effort, model_spec=model
                )
                route["tools_enabled"] = tools_list
                route["endpoint"] = conn[0]
                (trial_dir / "route.json").write_text(json.dumps(route, indent=2) + "\n")
            except Exception as exc:
                error = str(exc)
            row = {
                "round": round_num,
                "task": task_name,
                "arm": arm_name,
                "harness": "pi-tools",
                "prompt_mode": "native",
                "status": "dry_run_ok" if (route and not error) else "error",
                "passed": None,
                "public_ok": None,
                "hidden_ok": None,
                "tests_modified": False,
                "returncode": 0 if (route and not error) else 1,
                "tools": None,
                "requests": None,
                "metered": None,
                "input": None,
                "cached": None,
                "uncached_input": None,
                "output": None,
                "reasoning": None,
                "seconds": None,
                "wall_seconds": round(time.monotonic() - t0, 3),
                "estimated_usd": None,
                "run_id": None,
                "reported_model": route.get("model") if route else None,
                "system_sha256": None,
                "tool_counts": None,
                "error": error,
            }
            (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
            return row

        answer, route, stats = pi_tools_runtime.run_pi_tools(
            role="worker",
            root=work_dir,
            work=work_dir,
            brief=brief_text,
            tools=tools_list,
            effort=effort,
            model_spec=model,
            timeout=timeout,
        )
        wall = round(time.monotonic() - t0, 3)
        (trial_dir / "route.json").write_text(json.dumps(route, indent=2) + "\n")
        (trial_dir / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
        (trial_dir / "answer.md").write_text(answer or "")
        grade = grade_submission(work_dir, task_name)
        (trial_dir / "grade.json").write_text(json.dumps(grade, indent=2) + "\n")
        error = stats.get("error")
        status = (
            "completed"
            if error is None
            else ("timeout" if "timeout" in str(error) else "error")
        )
        inp, cached = stats.get("input"), stats.get("cached")
        unc = inp - cached if isinstance(inp, int) and isinstance(cached, int) else None
        row = {
            "round": round_num,
            "task": task_name,
            "arm": arm_name,
            "harness": "pi-tools",
            "prompt_mode": "native",
            "status": status,
            "passed": grade["passed"] if status == "completed" else False,
            "public_ok": grade["public_ok"],
            "hidden_ok": grade["hidden_ok"],
            "tests_modified": grade["tests_modified"],
            "returncode": stats.get("returncode"),
            "tools": stats.get("tools"),
            "requests": stats.get("requests"),
            "metered": stats.get("metered"),
            "input": inp,
            "cached": cached,
            "uncached_input": unc,
            "output": stats.get("output"),
            "reasoning": stats.get("reasoning"),
            "seconds": stats.get("seconds"),
            "wall_seconds": wall,
            "estimated_usd": stats.get("estimated_usd"),
            "run_id": stats.get("run_id"),
            "reported_model": stats.get("reported_model"),
            "system_sha256": stats.get("system_sha256"),
            "tool_counts": json.dumps(stats.get("tool_counts") or {}, sort_keys=True),
            "error": error,
        }
        (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
        return row

    cmd = build_command(arm_name, prompt_file, dry_run=dry_run, effort=effort, model=model)
    error = None
    rc = None
    stdout_text = ""
    stderr_text = ""
    try:
        proc = subprocess.run(
            cmd, cwd=work_dir, capture_output=True, text=True, timeout=timeout
        )
        rc = proc.returncode
        stdout_text = proc.stdout
        stderr_text = proc.stderr
    except subprocess.TimeoutExpired as exc:
        error = f"timeout after {timeout}s"
        stdout_text = (
            exc.stdout.decode("utf-8", errors="replace")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or "")
        )
        stderr_text = (
            exc.stderr.decode("utf-8", errors="replace")
            if isinstance(exc.stderr, bytes)
            else (exc.stderr or "")
        )
    wall = round(time.monotonic() - t0, 3)
    (trial_dir / "stdout.txt").write_text(stdout_text)
    (trial_dir / "stderr.log").write_text(stderr_text)

    if dry_run:
        route = None
        if rc == 0:
            try:
                route = json.loads(stdout_text.strip())
            except json.JSONDecodeError:
                error = "invalid dry-run route json"
        else:
            error = stderr_text.strip() or f"exit {rc}"
        if route:
            (trial_dir / "route.json").write_text(json.dumps(route, indent=2) + "\n")
        row = {
            "round": round_num,
            "task": task_name,
            "arm": arm_name,
            "harness": route.get("harness") if route else ARMS[arm_name]["harness"],
            "prompt_mode": route.get("prompt") if route else ARMS[arm_name]["expected_prompt"],
            "status": "dry_run_ok" if (rc == 0 and route and not error) else "error",
            "passed": None,
            "public_ok": None,
            "hidden_ok": None,
            "tests_modified": False,
            "returncode": rc,
            "tools": None,
            "requests": None,
            "metered": None,
            "input": None,
            "cached": None,
            "uncached_input": None,
            "output": None,
            "reasoning": None,
            "seconds": None,
            "wall_seconds": wall,
            "estimated_usd": None,
            "run_id": None,
            "reported_model": route.get("model") if route else None,
            "system_sha256": None,
            "tool_counts": None,
            "error": error,
        }
        (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
        return row

    route, stats = parse_delegate_stderr(stderr_text)
    if route:
        (trial_dir / "route.json").write_text(json.dumps(route, indent=2) + "\n")
    if stats:
        (trial_dir / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    (trial_dir / "answer.md").write_text(stdout_text)
    grade = grade_submission(work_dir, task_name)
    (trial_dir / "grade.json").write_text(json.dumps(grade, indent=2) + "\n")

    if error is None and rc != 0:
        err_lines = [
            ln.strip()
            for ln in stderr_text.splitlines()
            if ln.strip() and not ln.strip().startswith("{")
        ]
        error = err_lines[-1] if err_lines else f"exit {rc}"
    if error is None and not stats:
        error = "missing delegate stats json"
    status = "completed" if error is None else ("timeout" if "timeout" in error else "error")
    inp = stats.get("input") if stats else None
    cached = stats.get("cached") if stats else None
    unc = inp - cached if isinstance(inp, int) and isinstance(cached, int) else None
    row = {
        "round": round_num,
        "task": task_name,
        "arm": arm_name,
        "harness": route.get("harness") if route else ARMS[arm_name]["harness"],
        "prompt_mode": route.get("prompt") if route else ARMS[arm_name]["expected_prompt"],
        "status": status,
        "passed": grade["passed"] if status == "completed" else False,
        "public_ok": grade["public_ok"],
        "hidden_ok": grade["hidden_ok"],
        "tests_modified": grade["tests_modified"],
        "returncode": rc,
        "tools": stats.get("tools") if stats else None,
        "requests": stats.get("requests") if stats else None,
        "metered": stats.get("metered") if stats else None,
        "input": inp,
        "cached": cached,
        "uncached_input": unc,
        "output": stats.get("output") if stats else None,
        "reasoning": stats.get("reasoning") if stats else None,
        "seconds": stats.get("seconds") if stats else None,
        "wall_seconds": wall,
        "estimated_usd": stats.get("estimated_usd") if stats else None,
        "run_id": stats.get("run_id") if stats else None,
        "reported_model": stats.get("reported_model") if stats else None,
        "system_sha256": stats.get("system_sha256") if stats else None,
        "tool_counts": json.dumps({"bash": stats["tools"]}) if stats and isinstance(stats.get("tools"), int) else None,
        "error": error,
    }
    (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
    return row


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in CSV_FIELDS})


def format_summary(rows: list[dict[str, object]], arms: list[str]) -> str:
    lines = ["\n=== Worker Benchmark Summary by Arm ==="]
    hdr = (
        f"{'Arm':23s} {'Pass':>7s} {'Pub':>6s} {'Tools(sum/med)':>14s} "
        f"{'Reqs':>6s} {'Input(sum)':>11s} {'Output(sum)':>11s} {'Sec(med)':>9s} {'USD(sum)':>9s}"
    )
    lines.append(hdr)
    lines.append("-" * len(hdr))
    for a in arms:
        sub = [r for r in rows if r["arm"] == a]
        passed = sum(1 for r in sub if r["passed"] is True)
        pub = sum(1 for r in sub if r["public_ok"] is True)
        tools = [r["tools"] for r in sub if isinstance(r["tools"], int)]
        reqs = [r["requests"] for r in sub if isinstance(r["requests"], int)]
        inps = [r["input"] for r in sub if isinstance(r["input"], int)]
        outs = [r["output"] for r in sub if isinstance(r["output"], int)]
        secs = [r["seconds"] for r in sub if isinstance(r["seconds"], (int, float))]
        usds = [r["estimated_usd"] for r in sub if isinstance(r["estimated_usd"], (int, float))]
        t_str = f"{sum(tools)}/{statistics.median(tools):.1f}" if tools else "-"
        lines.append(
            f"{a:23s} {passed:2d}/{len(sub):<4d} {pub:2d}/{len(sub):<3d} {t_str:>14s} "
            f"{sum(reqs) if reqs else 0:6d} {sum(inps):11,d} {sum(outs):11,d} "
            f"{(statistics.median(secs) if secs else 0):9.1f} ${sum(usds):8.4f}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--tasks", nargs="+", choices=list(wt.TASKS), default=list(wt.TASKS))
    parser.add_argument("--arms", nargs="+", choices=list(ARMS), default=list(ARMS))
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--effort", default="high")
    parser.add_argument("--model", default="fireworks/deepseek-1214")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(argv)

    if args.jobs < 1 or args.jobs > 12:
        parser.error("--jobs must be between 1 and 12")
    if args.resume and args.out:
        parser.error("Use either --resume or --out")

    if args.resume:
        run_dir = args.resume.resolve()
    elif args.out:
        run_dir = args.out.resolve()
        run_dir.mkdir(parents=True, exist_ok=True)
    else:
        run_dir = Path(tempfile.mkdtemp(dir="/private/tmp", prefix="dsdig-worker-bench-"))

    plan = make_schedule(args.tasks, args.arms, args.repeat, args.seed)
    meta = {
        "mode": "live" if args.live else "dry-run",
        "tasks": args.tasks,
        "arms": args.arms,
        "repeat": args.repeat,
        "jobs": args.jobs,
        "seed": args.seed,
        "timeout": args.timeout,
        "effort": args.effort,
        "model": args.model,
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"RUN_DIR={run_dir}", flush=True)
    print(
        f"Schedule: {len(plan)} trials ({len(args.tasks)} tasks x {len(args.arms)} arms "
        f"x {args.repeat} rounds), jobs={args.jobs}, mode={meta['mode']}",
        flush=True,
    )

    trials_dir = run_dir / "trials"
    trials_dir.mkdir(exist_ok=True)
    results: list[dict[str, object]] = []
    pending: list[tuple[int, str, str, Path]] = []
    for r, task, arm in plan:
        tdir = trials_dir / f"r{r}-{task}-{arm}"
        res_file = tdir / "result.json"
        if args.resume and res_file.is_file():
            prev = json.loads(res_file.read_text())
            if prev.get("status") in ("completed", "dry_run_ok"):
                results.append(prev)
                continue
        pending.append((r, task, arm, tdir))

    if results:
        print(f"Resumed {len(results)} completed trials, {len(pending)} remaining.", flush=True)

    lock = threading.Lock()
    done_count = len(results)
    total_count = len(plan)

    def worker(item: tuple[int, str, str, Path]) -> dict[str, object]:
        r, task, arm, tdir = item
        return run_trial(
            tdir,
            r,
            task,
            arm,
            timeout=args.timeout,
            dry_run=not args.live,
            effort=args.effort,
            model=args.model,
        )

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = {pool.submit(worker, item): item for item in pending}
        for fut in as_completed(futs):
            row = fut.result()
            with lock:
                results.append(row)
                done_count += 1
                results.sort(
                    key=lambda x: (
                        x["round"],
                        args.tasks.index(str(x["task"])),
                        args.arms.index(str(x["arm"])),
                    )
                )
                write_csv(run_dir / "results.csv", results)
                (run_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n")
            print(
                f"[{done_count:2d}/{total_count}] r{row['round']} {row['task']:14s} "
                f"{row['arm']:22s} status={row['status']:10s} pass={str(row['passed']):5s} "
                f"tools={str(row['tools']):>3s} req={str(row['requests']):>2s} "
                f"in={str(row['input']):>7s} out={str(row['output']):>5s} "
                f"sec={str(row['seconds'] or row['wall_seconds']):>6s} "
                f"usd={row['estimated_usd'] if row['estimated_usd'] is not None else '-'}",
                flush=True,
            )

    if args.live:
        print(format_summary(results, args.arms), flush=True)
    failed = [r for r in results if r["status"] not in ("completed", "dry_run_ok")]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
