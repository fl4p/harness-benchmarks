#!/usr/bin/env python3
"""Paired pi-minimal vs FreeHand review benchmark using real dsdig Codex delegations.

Extracts 7 real code-review delegations from the dsdig-chart-geometry Codex transcript
(3 verbatim multi-turn reviews + 4 uncapped versions of single-call reviews), builds a
frozen Git snapshot containing only the relevant code/plan files (no held-out data,
no docs, no .claude memory, no prior review outputs), and runs the installed delegate
launcher across:
  - pi-minimal           (bash-only, native prompt)
  - pi-bounded           (bash-only, native prompt + read-batching/stopping rule)
  - pi-tools             (native Pi built-in read/grep/find/ls/bash, native prompt)
  - freehand-compact     (bash-only, compact reviewer prompt)
  - freehand-investigate (bash-only, compact-investigate prompt)
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import hashlib
import json
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

import pi_tools_runtime

DELEGATE = Path.home() / ".local/bin/delegate"
DEFAULT_SOURCE = Path("/Users/fab/dev/pv/ee/dsdig-chart-geometry")
SEED = 20261217

STUDY_DIRS = (
    "registered-dec17",
    "missing-hour-dec16",
    "hard-sign-dec16",
    "trace-sign-dec16",
    "frame-hour-dec16",
    "support-hour-dec16",
    "diode-path-dec16",
    "cross-support-dec16",
    "select-native-hour-dec16",
    "strip-native-dec16",
    "weak-native-dec16",
)

BOUNDED_REVIEW_APPEND = (
    "Review efficiency rules:\n"
    "- Batch independent file reads into one bash command (e.g. `nl -ba file1.py file2.py ...`) instead of reading one file per call.\n"
    "- Inspect only the named files and directly referenced helper definitions needed to verify a concrete defect.\n"
    "- Once you have verified the concrete findings (or confirmed none exist), stop reading and write your concise review immediately."
)

ARMS: dict[str, dict[str, object]] = {
    "pi-minimal": {
        "harness": "pi-minimal",
        "prompt": None,
        "expected_prompt": "native",
    },
    "pi-bounded": {
        "harness": "pi-tools",
        "prompt": None,
        "expected_prompt": "native+bounded",
        "tools": ["bash"],
        "append_system_prompt": BOUNDED_REVIEW_APPEND,
    },
    "pi-tools": {
        "harness": "pi-tools",
        "prompt": None,
        "expected_prompt": "native",
        "tools": ["read", "grep", "find", "ls", "bash"],
    },
    "freehand-compact": {
        "harness": "freehand",
        "prompt": "compact",
        "expected_prompt": "compact",
    },
    "freehand-investigate": {
        "harness": "freehand",
        "prompt": "compact-investigate",
        "expected_prompt": "compact-investigate",
    },
}

_MISSING_HOUR_PREFIX = (
    "Use /bin/bash exclusively for every shell action. Trusted dsdig study in "
    "out/missing-hour-dec16. Independent code review only, no edits, network or "
    "other delegation. Inspect only the named code files, no held-out data or "
    "predictions. Project guidance: dsdig produces all crops, only normalized "
    "heights and unverified machine labels. No physical values. The "
    "transfer-temp-assignment-check project memory notes temperature inversions "
    "around crossover are possible even when all labels are recognized. Retain "
    "uncertainty. Do not review or expose any secrets. "
)

# Real tasks from ~/.codex/sessions/2026/11/28/rollout-2026-11-28T10-40-57-01a221be-6cee-7b32-b54e-c4beaeb08aa7.jsonl
TASKS: dict[str, dict[str, object]] = {
    "audit_support": {
        "origin": "verbatim (out/registered-dec17/audit_support.txt, L94235)",
        "files": [
            "out/registered-dec17/study.py",
            "out/registered-dec17/read_base.py",
            "out/registered-dec17/decision_data.py",
            "out/registered-dec17/refine.py",
            "out/registered-dec17/presence_trial.py",
            "out/registered-dec17/score_queue.sh",
        ],
        "prompt": (
            "Read-only code review in the dsdig chart research worktree. Bash only, "
            "offline. Inspect out/registered-dec17/{study.py,read_base.py,"
            "decision_data.py,refine.py,presence_trial.py,score_queue.sh} and "
            "relevant dependency signatures. Goal: evaluate fairly a frozen new "
            "support policy vs the previous quick reader on all 480+240 fresh "
            "synthetic charts. Look for wrong denominators, silent field bypass, "
            "ordering, impossible estimates, train/test leaks, code that can accept "
            "false clean or misbound predictions, and nonrepresentative baseline. "
            "Inference is still running. No need for final data, do not access any "
            "fresh held labels or scores, change files, invoke models or run real "
            "data extraction. Use minimal synthetic examples if useful in temporary "
            "space. Never treat model readings as verified. Report actionable "
            "findings only with source line/function and reproduction. Stop after "
            "the focused review."
        ),
    },
    "paircheck": {
        "origin": "verbatim (Codex rollout L91601+L92268, out/missing-hour-dec16)",
        "files": [
            "out/missing-hour-dec16/curve_rule.py",
            "out/missing-hour-dec16/curve_probe.py",
            "out/missing-hour-dec16/curve_trial.py",
            "out/missing-hour-dec16/compare_trial.py",
            "out/missing-hour-dec16/final_policy.py",
            "out/missing-hour-dec16/label_trial.py",
        ],
        "prompt": _MISSING_HOUR_PREFIX
        + (
            "Review only curve_rule.py, curve_probe.py, curve_trial.py, "
            "compare_trial.py, final_policy.py and label_trial.py. Look specifically "
            "for a result-changing flaw in denominator, query coverage, rerunning, "
            "label leakage, or paired comparison. Limit to 3 concrete actionable "
            "findings, up to 175 words. Avoid speculative risks. No editing."
        ),
    },
    "verdict": {
        "origin": "verbatim (Codex rollout L91601, out/missing-hour-dec16)",
        "files": [
            "out/missing-hour-dec16/resolve_labels.py",
            "out/missing-hour-dec16/inventory.py",
            "out/missing-hour-dec16/regions.py",
            "out/missing-hour-dec16/recognize.py",
        ],
        "prompt": _MISSING_HOUR_PREFIX
        + (
            "Inspect resolve_labels.py, inventory.py, regions.py and recognize.py "
            "in that study for concrete false acceptance paths in the missing-label "
            "proposal, especially malformed evidence and decreasing confidence. "
            "Propose tiny reproducible counterexamples or state what checks hold. "
            "Stop after the inspection. Limit to 220 words."
        ),
    },
    "audit_roles": {
        "origin": "uncapped (out/registered-dec17/audit_roles.txt, L94851)",
        "files": [
            "out/registered-dec17/make_roles.py",
            "out/registered-dec17/limit_field.py",
            "out/registered-dec17/limit_trial.py",
        ],
        "prompt": (
            "Focused ML review only, no modifications. Offline, Bash only. Inspect "
            "out/registered-dec17/{make_roles.py,limit_field.py,limit_trial.py} and "
            "any directly relevant dependency signatures if needed. Do not execute "
            "models or access held-out data. Context: chart digitization research, "
            "curves unverified and normalized only. In this experiment a supplied "
            "panel, frame, scale and four legend identities are allowed. The old "
            "field predicts two curves and the new specialist predicts two at each "
            "temperature. Inspect whether numeric curve indices, roles and "
            "temperature alignment are correct and whether the changed line style "
            "experiment can test learned style binding. Give only actual problems "
            "or limitations and the smallest correction if needed. Respond concisely "
            "in up to 200 words."
        ),
    },
    "audit_fusion": {
        "origin": "uncapped (out/registered-dec17/audit_fusion.txt, L95318)",
        "files": [
            "out/registered-dec17/contact.py",
            "out/registered-dec17/fusion.py",
            "out/registered-dec17/contact_trial.py",
        ],
        "prompt": (
            "Focused ML audit on local chart reading research. Offline, Bash only, "
            "no edits, no web, no access to results or data. Inspect "
            "out/registered-dec17/{contact.py,fusion.py,contact_trial.py} and any "
            "directly relevant dependency signatures if needed. Check semantic slot "
            "alignment in training when labels are missing, whether deployment "
            "inference uses unavailable truth or measured results, and whether the "
            "paired trial can support claims of improvement. Base model produces "
            "four position maps sorted by ascending requested temperature, with "
            "name flags at 6..9 and temperatures divided by 150 at 10..13. Treat "
            "all estimates as unverified. Report at most three actionable problems "
            "or limitations within 180 words."
        ),
    },
    "audit_edge": {
        "origin": "uncapped (out/registered-dec17/audit_edge.txt, L95777)",
        "files": [
            "out/registered-dec17/edge_trial.py",
            "out/registered-dec17/validation_run.py",
        ],
        "prompt": (
            "Focused offline review. Bash only, no edits, no network, no subagents, "
            "no model execution. Inspect out/registered-dec17/edge_trial.py and "
            "out/registered-dec17/validation_run.py (and relevant helper signatures "
            "if needed). Assess whether the second 240-PDF draw can evaluate "
            "vote_offset compared to general quick on dsdig automatic PDF geometry; "
            "first batch development only. Consider reference bias, missingness and "
            "design errors. Respond in at most 180 words. No speculation presented "
            "as fact."
        ),
    },
    "audit_rank": {
        "origin": "uncapped (out/registered-dec17/audit_rank.txt, L96338)",
        "files": [
            "out/registered-dec17/rank_model.py",
            "out/registered-dec17/rank_trial.py",
            "out/registered-dec17/risk_features.py",
        ],
        "prompt": (
            "Focused independent review. Offline, no writes, Bash only, no network, "
            "agents or experiments. Inspect out/registered-dec17/{rank_model.py,"
            "rank_trial.py,risk_features.py} and any directly relevant helper "
            "signatures if needed. Does the final 480 evaluation overstate "
            "evidence, leak truth, lose uncovered charts, or mishandle the "
            "selective rule? Identify realistic risks concretely in <=160 words. "
            "No speculation as fact. Training is 840 prior development, cutoff "
            "tuned on 780 additional, fresh 480 saved in blocks without scoring. "
            "Numeric output always unverified."
        ),
    },
}

CSV_FIELDS = [
    "round",
    "task",
    "arm",
    "harness",
    "prompt_mode",
    "status",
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
    "answer_chars",
    "answer_words",
    "run_id",
    "reported_model",
    "system_sha256",
    "tool_counts",
    "error",
]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_snapshot(source_repo: Path, dest_repo: Path) -> dict[str, object]:
    """Create a frozen, clean Git repository containing only dsdig code and plan files."""
    if not source_repo.is_dir():
        raise FileNotFoundError(f"Source repo not found: {source_repo}")
    dest_repo.mkdir(parents=True, exist_ok=True)
    copied: list[tuple[str, str, int]] = []

    def copy_file(rel: Path) -> None:
        src = source_repo / rel
        if not src.is_file():
            return
        dst = dest_repo / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        data = src.read_bytes()
        dst.write_bytes(data)
        copied.append((rel.as_posix(), _sha256_bytes(data), len(data)))

    for top in ("pyproject.toml", "AGENTS.md"):
        copy_file(Path(top))

    for tree in ("tools", "src"):
        root = source_repo / tree
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            copy_file(p.relative_to(source_repo))

    for study in STUDY_DIRS:
        sdir = source_repo / "out" / study
        if not sdir.is_dir():
            continue
        for p in sorted(sdir.iterdir()):
            if not p.is_file():
                continue
            if p.suffix in (".py", ".sh") or p.name.endswith("_plan.json"):
                copy_file(p.relative_to(source_repo))

    # Verify every benchmark target file exists in the frozen snapshot.
    missing = [
        f
        for spec in TASKS.values()
        for f in spec["files"]
        if not (dest_repo / f).is_file()
    ]
    if missing:
        raise FileNotFoundError(f"Snapshot missing target files: {missing}")

    # Initialize a clean local Git repo so `delegate` resolves root to dest_repo.
    git_env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(dest_repo.parent),
        "GIT_AUTHOR_NAME": "dsdig-bench",
        "GIT_AUTHOR_EMAIL": "bench@local",
        "GIT_COMMITTER_NAME": "dsdig-bench",
        "GIT_COMMITTER_EMAIL": "bench@local",
    }
    for cmd in (
        ["/usr/bin/git", "init", "-q"],
        ["/usr/bin/git", "add", "-A"],
        ["/usr/bin/git", "commit", "-q", "-m", "Frozen dsdig code snapshot"],
    ):
        subprocess.run(cmd, cwd=dest_repo, env=git_env, check=True)

    source_head = subprocess.check_output(
        ["/usr/bin/git", "rev-parse", "HEAD"],
        cwd=source_repo,
        text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home())},
    ).strip()

    copied.sort()
    combined = hashlib.sha256(
        "\n".join(f"{rel} {h} {sz}" for rel, h, sz in copied).encode()
    ).hexdigest()
    manifest = {
        "source_repo": str(source_repo),
        "source_head": source_head,
        "file_count": len(copied),
        "total_bytes": sum(sz for _, _, sz in copied),
        "snapshot_sha256": combined,
        "files": [{"path": rel, "sha256": h, "bytes": sz} for rel, h, sz in copied],
    }
    return manifest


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
        "reviewer",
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


def parse_delegate_stderr(stderr_text: str) -> tuple[dict | None, dict | None]:
    """Extract route JSON and stats JSON from delegate stderr lines."""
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


def make_schedule(
    tasks: list[str], arms: list[str], repeats: int, seed: int
) -> list[tuple[int, str, str]]:
    """Build a paired, randomized schedule rotating arm order per task."""
    rng = random.Random(seed)
    plan: list[tuple[int, str, str]] = []
    for r in range(1, repeats + 1):
        order_tasks = list(tasks)
        rng.shuffle(order_tasks)
        for task in order_tasks:
            order_arms = list(arms)
            rng.shuffle(order_arms)
            for arm in order_arms:
                plan.append((r, task, arm))
    return plan


def run_trial(
    repo_dir: Path,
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
    prompt_file = trial_dir / "prompt.txt"
    brief_text = str(TASKS[task_name]["prompt"])
    prompt_file.write_text(brief_text + "\n")

    if ARMS[arm_name]["harness"] == "pi-tools":
        tools_list = list(ARMS[arm_name]["tools"])  # type: ignore[arg-type]
        append_sys = ARMS[arm_name].get("append_system_prompt")
        expected_prompt = str(ARMS[arm_name]["expected_prompt"])
        t0 = time.monotonic()
        if dry_run:
            error = None
            route = None
            try:
                route, connection = pi_tools_runtime.resolve_route(
                    "reviewer", effort=effort, model_spec=model
                )
                route["tools_enabled"] = tools_list
                route["prompt"] = expected_prompt
                route["endpoint"] = connection[0]
                route["root"] = str(repo_dir)
                (trial_dir / "route.json").write_text(json.dumps(route, indent=2) + "\n")
            except Exception as exc:
                error = str(exc)
            wall = round(time.monotonic() - t0, 3)
            row = {
                "round": round_num,
                "task": task_name,
                "arm": arm_name,
                "harness": "pi-tools",
                "prompt_mode": expected_prompt,
                "status": "dry_run_ok" if (route and not error) else "error",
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
                "wall_seconds": wall,
                "estimated_usd": None,
                "answer_chars": 0,
                "answer_words": 0,
                "run_id": None,
                "reported_model": route.get("model") if route else None,
                "system_sha256": None,
                "tool_counts": None,
                "error": error,
            }
            (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
            return row

        answer, route, stats = pi_tools_runtime.run_pi_tools(
            role="reviewer",
            root=repo_dir,
            work=repo_dir,
            brief=brief_text,
            tools=tools_list,
            effort=effort,
            model_spec=model,
            timeout=timeout,
            append_system_prompt=str(append_sys) if append_sys else None,
        )
        route["prompt"] = expected_prompt
        wall = round(time.monotonic() - t0, 3)
        (trial_dir / "route.json").write_text(json.dumps(route, indent=2) + "\n")
        (trial_dir / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
        stdout_text = answer or ""
        (trial_dir / "answer.md").write_text(stdout_text)
        error = stats.get("error")
        if error is None and not stdout_text.strip():
            error = "empty answer"
        status = (
            "completed"
            if error is None
            else ("timeout" if "timeout" in str(error) else "error")
        )
        inp = stats.get("input")
        cached = stats.get("cached")
        uncached = (
            inp - cached
            if isinstance(inp, int) and isinstance(cached, int)
            else None
        )
        row = {
            "round": round_num,
            "task": task_name,
            "arm": arm_name,
            "harness": "pi-tools",
            "prompt_mode": expected_prompt,
            "status": status,
            "returncode": stats.get("returncode"),
            "tools": stats.get("tools"),
            "requests": stats.get("requests"),
            "metered": stats.get("metered"),
            "input": inp,
            "cached": cached,
            "uncached_input": uncached,
            "output": stats.get("output"),
            "reasoning": stats.get("reasoning"),
            "seconds": stats.get("seconds"),
            "wall_seconds": wall,
            "estimated_usd": stats.get("estimated_usd"),
            "answer_chars": len(stdout_text.strip()),
            "answer_words": len(stdout_text.split()),
            "run_id": stats.get("run_id"),
            "reported_model": stats.get("reported_model"),
            "system_sha256": stats.get("system_sha256"),
            "tool_counts": json.dumps(stats.get("tool_counts") or {}, sort_keys=True),
            "error": error,
        }
        (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
        return row

    cmd = build_command(
        arm_name, prompt_file, dry_run=dry_run, effort=effort, model=model
    )
    t0 = time.monotonic()
    error = None
    rc = None
    stdout_text = ""
    stderr_text = ""
    try:
        proc = subprocess.run(
            cmd,
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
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
            "prompt_mode": route.get("prompt")
            if route
            else ARMS[arm_name]["expected_prompt"],
            "status": "dry_run_ok" if (rc == 0 and route and not error) else "error",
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
            "answer_chars": 0,
            "answer_words": 0,
            "run_id": None,
            "reported_model": route.get("model") if route else None,
            "system_sha256": None,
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

    if error is None and rc != 0:
        err_lines = [
            ln.strip()
            for ln in stderr_text.splitlines()
            if ln.strip() and not ln.strip().startswith("{")
        ]
        error = err_lines[-1] if err_lines else f"exit {rc}"
    if error is None and not stats:
        error = "missing delegate stats json"
    if error is None and not stdout_text.strip():
        error = "empty answer"

    status = "completed" if error is None else ("timeout" if "timeout" in error else "error")
    inp = stats.get("input") if stats else None
    cached = stats.get("cached") if stats else None
    uncached = (
        inp - cached
        if isinstance(inp, int) and isinstance(cached, int)
        else None
    )

    row = {
        "round": round_num,
        "task": task_name,
        "arm": arm_name,
        "harness": route.get("harness") if route else ARMS[arm_name]["harness"],
        "prompt_mode": route.get("prompt")
        if route
        else ARMS[arm_name]["expected_prompt"],
        "status": status,
        "returncode": rc,
        "tools": stats.get("tools") if stats else None,
        "requests": stats.get("requests") if stats else None,
        "metered": stats.get("metered") if stats else None,
        "input": inp,
        "cached": cached,
        "uncached_input": uncached,
        "output": stats.get("output") if stats else None,
        "reasoning": stats.get("reasoning") if stats else None,
        "seconds": stats.get("seconds") if stats else None,
        "wall_seconds": wall,
        "estimated_usd": stats.get("estimated_usd") if stats else None,
        "answer_chars": len(stdout_text.strip()),
        "answer_words": len(stdout_text.split()),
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
    lines: list[str] = []
    lines.append("\n=== Summary by Arm ===")
    header = (
        f"{'Arm':22s} {'OK':>5s} {'Tools(sum/med)':>14s} {'Reqs(sum)':>9s} "
        f"{'Input(sum)':>11s} {'Uncached':>10s} {'Output(sum)':>11s} "
        f"{'Sec(sum/med)':>13s} {'USD(sum)':>9s}"
    )
    lines.append(header)
    lines.append("-" * len(header))
    for arm in arms:
        sub = [r for r in rows if r["arm"] == arm]
        ok = [r for r in sub if r["status"] == "completed"]
        tools = [r["tools"] for r in ok if isinstance(r["tools"], int)]
        reqs = [r["requests"] for r in ok if isinstance(r["requests"], int)]
        inps = [r["input"] for r in ok if isinstance(r["input"], int)]
        unc = [r["uncached_input"] for r in ok if isinstance(r["uncached_input"], int)]
        outs = [r["output"] for r in ok if isinstance(r["output"], int)]
        secs = [r["seconds"] for r in ok if isinstance(r["seconds"], (int, float))]
        usds = [
            r["estimated_usd"]
            for r in ok
            if isinstance(r["estimated_usd"], (int, float))
        ]
        t_str = f"{sum(tools)}/{statistics.median(tools):.1f}" if tools else "-"
        r_str = f"{sum(reqs)}" if reqs else "-"
        i_str = f"{sum(inps):,}" if inps else "-"
        u_str = f"{sum(unc):,}" if unc else "-"
        o_str = f"{sum(outs):,}" if outs else "-"
        s_str = f"{sum(secs):.0f}/{statistics.median(secs):.0f}" if secs else "-"
        c_str = f"${sum(usds):.4f}" if usds else "-"
        lines.append(
            f"{arm:22s} {len(ok):2d}/{len(sub):<2d} {t_str:>14s} {r_str:>9s} "
            f"{i_str:>11s} {u_str:>10s} {o_str:>11s} {s_str:>13s} {c_str:>9s}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, help="Output directory (default: temp dir)")
    parser.add_argument("--resume", type=Path, help="Resume an existing benchmark dir")
    parser.add_argument("--tasks", nargs="+", choices=list(TASKS), default=list(TASKS))
    parser.add_argument("--arms", nargs="+", choices=list(ARMS), default=list(ARMS))
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--timeout", type=int, default=720)
    parser.add_argument("--effort", default="high")
    parser.add_argument("--model", default="fireworks/deepseek-1214")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Execute live Fireworks API runs (default is dry-run calibration)",
    )
    args = parser.parse_args(argv)

    if args.jobs < 1 or args.jobs > 12:
        parser.error("--jobs must be between 1 and 12")
    if args.resume and args.out:
        parser.error("Use either --resume or --out, not both")

    if args.resume:
        run_dir = args.resume.resolve()
        repo_dir = run_dir / "snapshot"
        if not (repo_dir / ".git").exists():
            raise SystemExit(f"Invalid resume directory (missing snapshot): {run_dir}")
        manifest = json.loads((run_dir / "snapshot_manifest.json").read_text())
    else:
        if args.out:
            run_dir = args.out.resolve()
            run_dir.mkdir(parents=True, exist_ok=True)
        else:
            run_dir = Path(
                tempfile.mkdtemp(dir="/private/tmp", prefix="dsdig-review-bench-")
            )
        repo_dir = run_dir / "snapshot"
        manifest = build_snapshot(args.source, repo_dir)
        (run_dir / "snapshot_manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n"
        )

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
        "snapshot_sha256": manifest["snapshot_sha256"],
        "snapshot_files": manifest["file_count"],
        "source_head": manifest["source_head"],
        "task_origins": {t: TASKS[t]["origin"] for t in args.tasks},
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")

    print(f"RUN_DIR={run_dir}", flush=True)
    print(
        f"Snapshot: {manifest['file_count']} files, {manifest['total_bytes']/1024:.1f} KB, "
        f"sha256={manifest['snapshot_sha256'][:12]} (head={manifest['source_head'][:10]})",
        flush=True,
    )
    print(
        f"Schedule: {len(plan)} trials ({len(args.tasks)} tasks x {len(args.arms)} arms "
        f"x {args.repeat} round), jobs={args.jobs}, mode={meta['mode']}",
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
    csv_path = run_dir / "results.csv"

    def worker(item: tuple[int, str, str, Path]) -> dict[str, object]:
        r, task, arm, tdir = item
        return run_trial(
            repo_dir,
            tdir,
            r,
            task,
            arm,
            timeout=args.timeout,
            dry_run=not args.live,
            effort=args.effort,
            model=args.model,
        )

    done_count = len(results)
    total_count = len(plan)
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
                write_csv(csv_path, results)
                (run_dir / "results.json").write_text(
                    json.dumps(results, indent=2) + "\n"
                )
            print(
                f"[{done_count:2d}/{total_count}] r{row['round']} {row['task']:14s} "
                f"{row['arm']:21s} status={row['status']:10s} "
                f"tools={str(row['tools']):>4s} req={str(row['requests']):>3s} "
                f"in={str(row['input']):>8s} out={str(row['output']):>6s} "
                f"sec={str(row['seconds'] or row['wall_seconds']):>6s} "
                f"usd={row['estimated_usd'] if row['estimated_usd'] is not None else '-'}",
                flush=True,
            )

    if args.live:
        print(format_summary(results, args.arms), flush=True)

    failed = [
        r for r in results if r["status"] not in ("completed", "dry_run_ok")
    ]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
