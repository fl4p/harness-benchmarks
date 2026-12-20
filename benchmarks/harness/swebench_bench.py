#!/usr/bin/env python3
"""Paired Pi vs FreeHand benchmark on native-ARM64 SWE-bench Verified instances.

Runs workers locally in clean single-commit Git worktrees extracted from the official
SWE-bench ARM64 Podman images (zero git-history leakage) using the installed `delegate`
launcher (and `pi_tools_runtime` for multi-tool Pi), then grades every produced patch
inside a fresh `--network=none` official SWE-bench ARM64 Podman container against the
official `test_patch`, `FAIL_TO_PASS`, and `PASS_TO_PASS` suites.

Arms:
  - pi-minimal            (delegate worker --harness pi-minimal, bash-only, native prompt)
  - freehand-compact-both (delegate worker default: freehand + compact-both)
  - pi-4tool              (native Pi with read,bash,edit,write via loopback Fireworks relay)
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import hashlib
import json
from pathlib import Path
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

import dsdig_review_bench as rb
import historical_suite
import pi_tools_runtime
import swebench_container_runtime as ctr_rt

DELEGATE = Path.home() / ".local/bin/delegate"
SEED = 20261221
DEFAULT_PARQUET = Path(
    "/Users/fab/.cache/huggingface/hub/datasets--princeton-nlp--SWE-bench_Verified/"
    "blobs/a45b1fe4e2f0c8390b2b2938ac83e92ed5979000856808f3679c07812e9e6dcd"
)

STARTER_6 = (
    "django__django-16263",
    "sympy__sympy-13091",
    "pytest-dev__pytest-5787",
    "sphinx-doc__sphinx-9461",
    "pylint-dev__pylint-4551",
    "sphinx-doc__sphinx-7590",
)

ALL_9 = STARTER_6 + (
    "django__django-11885",
    "sympy__sympy-16597",
    "pytest-dev__pytest-10356",
)

# Clean 8-instance ARM64 suite: drops pylint-dev__pylint-4551 whose test_patch
# imports an undocumented internal helper name (`get_annotation`).
CLEAN_8 = (
    "django__django-16263",
    "django__django-11885",
    "sympy__sympy-13091",
    "sympy__sympy-16597",
    "pytest-dev__pytest-5787",
    "pytest-dev__pytest-10356",
    "sphinx-doc__sphinx-9461",
    "sphinx-doc__sphinx-7590",
)

ARMS: dict[str, dict[str, object]] = {
    "pi-minimal": {
        "harness": "pi-minimal",
        "prompt": None,
        "expected_prompt": "native",
    },
    "freehand-compact-both": {
        "harness": "freehand",
        "prompt": "compact-both",
        "expected_prompt": "compact-both",
        "compaction": False,
    },
    "freehand-compact-rolling": {
        "harness": "freehand",
        "prompt": "compact-both",
        "expected_prompt": "compact-both",
        "compaction": True,
    },
    "pi-4tool": {
        "harness": "pi-tools",
        "prompt": None,
        "expected_prompt": "native",
        "tools": ["read", "bash", "edit", "write"],
    },
}

CSV_FIELDS = [
    "round",
    "task",
    "repo",
    "difficulty",
    "arm",
    "harness",
    "prompt_mode",
    "status",
    "passed",
    "empty_patch",
    "apply_ok",
    "f2p_passed",
    "f2p_total",
    "p2p_passed",
    "p2p_total",
    "tests_modified",
    "changed_files",
    "returncode",
    "tools",
    "requests",
    "metered",
    "compactions",
    "input",
    "cached",
    "uncached_input",
    "output",
    "reasoning",
    "seconds",
    "wall_seconds",
    "grade_seconds",
    "estimated_usd",
    "run_id",
    "reported_model",
    "system_sha256",
    "tool_counts",
    "error",
]

PROMPT_TMPL = (
    "You are working inside a checked-out copy of the `{repo}` repository at a "
    "specific commit. There is a bug or missing feature described below. Fix it "
    "by editing the repository's SOURCE files so the described behavior is "
    "correct.\n\n"
    "Rules:\n"
    "- Do NOT modify, add, or delete any test files (anything under a tests/, "
    "testing/, or test/ directory, or files matching test_*.py / *_test.py). "
    "Hidden grading tests will be applied separately.\n"
    "- Make the smallest complete change that resolves the issue cleanly without "
    "breaking existing behavior.\n"
    "- You may inspect any files in the repository to understand the codebase. "
    "Note that the full repository test dependencies may not be installed in this "
    "offline sandbox; use syntax/AST checks or targeted scripts if helpful, and "
    "rely on careful source inspection.\n"
    "- Work autonomously to completion: once you understand the root cause, you "
    "MUST edit the source file(s) in place before finishing.\n\n"
    "=== ISSUE ({instance_id}) ===\n"
    "{problem_statement}\n"
)


PROMPT_CONTAINER_TMPL = (
    "You are working inside a checked-out copy of the `{repo}` repository at "
    "`/testbed` in an offline Linux container. The repository's Python environment "
    "(`testbed`) is already active on `PATH`. There is a bug or missing feature "
    "described below. Fix it by editing the repository's SOURCE files in `/testbed` "
    "so the described behavior is correct.\n\n"
    "Rules:\n"
    "- Do NOT modify, add, or delete any test files (anything under a tests/, "
    "testing/, or test/ directory, or files matching test_*.py / *_test.py). "
    "Hidden grading tests will be applied separately.\n"
    "- Make the smallest complete change that resolves the issue cleanly without "
    "breaking existing behavior.\n"
    "- You can inspect files and run existing repository tests or targeted "
    "reproduction scripts directly via Bash inside `/testbed` (leave no stray "
    "untracked test files in `/testbed`; put scratch scripts in `/tmp`).\n"
    "- Work autonomously to completion: once you understand the root cause, you "
    "MUST edit the source file(s) in place and verify before finishing.\n\n"
    "=== ISSUE ({instance_id}) ===\n"
    "{problem_statement}\n"
)


def _as_text(val: str | bytes | None) -> str:
    """Decode subprocess stdout/stderr (TimeoutExpired can yield bytes even with text=True)."""
    if val is None:
        return ""
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return val


def image_for_instance(instance_id: str, arch: str = "arm64") -> str:
    """Return official Docker Hub SWE-bench eval image name for an instance."""
    slug = instance_id.lower().replace("__", "_1776_")
    return f"docker.io/swebench/sweb.eval.{arch}.{slug}:latest"


def test_files_from_patch(test_patch: str) -> list[str]:
    """Extract sorted relative file paths modified by a unified git diff."""
    return sorted(set(re.findall(r"^diff --git a/(\S+) b/\S+", test_patch, re.M)))


def is_test_path(rel_path: str) -> bool:
    """Return True if a repo-relative path looks like a test file."""
    parts = Path(rel_path).parts
    name = Path(rel_path).name
    if any(p in ("tests", "testing", "test") for p in parts[:-1]):
        return True
    return name.startswith("test_") or name.endswith("_test.py")


def build_test_command(repo: str, test_files: list[str]) -> str:
    """Build the official SWE-bench test runner command inside /testbed."""
    py_tests = [p for p in test_files if p.endswith(".py") and Path(p).name != "conftest.py"]
    if repo == "django/django":
        mods = []
        for p in py_tests:
            rel = p.removeprefix("tests/").removesuffix(".py").replace("/", ".")
            if rel.endswith(".__init__"):
                rel = rel.removesuffix(".__init__")
            mods.append(rel)
        target = " ".join(mods)
        return (
            "./tests/runtests.py --verbosity 2 --settings=test_sqlite "
            f"--parallel 1 {target}"
        )
    if repo == "sympy/sympy":
        target = " ".join(py_tests)
        return (
            "PYTHONWARNINGS='ignore::UserWarning,ignore::SyntaxWarning' "
            f"bin/test -C --verbose {target}"
        )
    if repo in ("pytest-dev/pytest", "pylint-dev/pylint", "sphinx-doc/sphinx"):
        # Exclude non-test fixture files under tests/roots/ for Sphinx.
        run_files = [p for p in py_tests if "/roots/" not in p]
        target = " ".join(run_files)
        return f"pytest -rA {target}"
    raise ValueError(f"Unsupported repo for SWE-bench test command: {repo}")


def count_test_passes(repo: str, output: str, test_names: list[str]) -> tuple[int, list[str]]:
    """Verify how many expected SWE-bench tests explicitly passed in runner output."""
    if not test_names:
        return 0, []
    missing: list[str] = []
    if repo == "django/django":
        # Django unittest verbosity=2 prints lines like:
        #   test_foo (app.tests.ClassName) ... ok
        # or multiline docstring before `... ok`.
        for name in test_names:
            escaped = re.escape(name)
            if not re.search(rf"^{escaped}(?:\s*\n[^\n]*)?\s+\.\.\.\s+ok\s*$", output, re.M):
                missing.append(name)
        return len(test_names) - len(missing), missing

    if repo == "sympy/sympy":
        # SymPy bin/test --verbose prints lines like: `test_equality ok`
        for name in test_names:
            escaped = re.escape(name)
            if not re.search(rf"^{escaped}\s+ok\b", output, re.M):
                missing.append(name)
        return len(test_names) - len(missing), missing

    # pytest -rA prints summary lines: `PASSED path/to/test.py::test_name`
    passed_lines = [
        ln[len("PASSED ") :].strip()
        for ln in output.splitlines()
        if ln.startswith("PASSED ")
    ]
    for name in test_names:
        # Some SWE-bench pylint entries are truncated at spaces in parametrized IDs
        # (e.g., `tests/unittest_pyreverse_writer.py::test_get_annotation_annassign[a:`).
        if not any(pl == name or pl.startswith(name) for pl in passed_lines):
            missing.append(name)
    return len(test_names) - len(missing), missing


def load_instances(parquet_path: Path, instance_ids: list[str]) -> dict[str, dict[str, object]]:
    """Load selected SWE-bench Verified rows from the local Parquet file via duckdb."""
    if not parquet_path.is_file():
        raise FileNotFoundError(f"SWE-bench parquet not found: {parquet_path}")
    id_sql = ", ".join("'" + i.replace("'", "''") + "'" for i in instance_ids)
    sql = (
        "SELECT instance_id, repo, base_commit, version, difficulty, "
        "problem_statement, patch, test_patch, FAIL_TO_PASS, PASS_TO_PASS "
        f"FROM read_parquet('{parquet_path}') "
        f"WHERE instance_id IN ({id_sql});"
    )
    out = subprocess.check_output(["duckdb", "-json", "-c", sql], text=True)
    rows = json.loads(out)
    by_id: dict[str, dict[str, object]] = {}
    for r in rows:
        r["fail_to_pass"] = json.loads(r["FAIL_TO_PASS"])
        r["pass_to_pass"] = json.loads(r["PASS_TO_PASS"])
        r["test_files"] = test_files_from_patch(r["test_patch"])
        r["image"] = image_for_instance(r["instance_id"])
        by_id[r["instance_id"]] = r
    missing = [i for i in instance_ids if i not in by_id]
    if missing:
        raise ValueError(f"Instances not found in parquet: {missing}")
    return by_id


def ensure_image_present(
    image: str, *, pull_missing: bool = False, pinned_reference: str | None = None,
) -> None:
    """Verify a Podman image exists locally (or pull it if allowed)."""
    chk = subprocess.run(["podman", "image", "exists", image], capture_output=True)
    if chk.returncode == 0:
        return
    if pinned_reference:
        raise RuntimeError(f"Missing local image {image}. Provision {pinned_reference} before offline replay.")
    if not pull_missing:
        raise RuntimeError(f"Podman image not cached locally: {image} (pass --pull to download)")
    subprocess.run(["podman", "pull", "--quiet", image], check=True)


def extract_clean_snapshot(image: str, snap_dir: Path) -> None:
    """Extract /testbed from the SWE-bench image into a fresh single-commit Git repo."""
    if (snap_dir / ".git").is_dir():
        return
    if snap_dir.exists():
        shutil.rmtree(snap_dir)
    snap_dir.mkdir(parents=True, exist_ok=True)
    # Stream /testbed excluding .git so zero future commits or reflogs exist in the worktree.
    p_tar = subprocess.Popen(
        [
            "podman",
            "run",
            "--rm",
            "--network=none",
            image,
            "tar",
            "--exclude=./.git",
            "--exclude=.git",
            "-C",
            "/testbed",
            "-cf",
            "-",
            ".",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    p_ext = subprocess.Popen(
        ["tar", "-C", str(snap_dir), "-xf", "-"],
        stdin=p_tar.stdout,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert p_tar.stdout is not None
    p_tar.stdout.close()
    _, ext_err = p_ext.communicate()
    _, tar_err = p_tar.communicate()
    if p_tar.returncode != 0 or p_ext.returncode != 0:
        raise RuntimeError(
            f"Snapshot extract failed ({image}): tar={p_tar.returncode} ({tar_err.decode(errors='replace')[:200]}), "
            f"extract={p_ext.returncode} ({ext_err.decode(errors='replace')[:200]})"
        )
    env = {"PATH": "/usr/bin:/bin:/opt/homebrew/bin", "HOME": str(snap_dir)}
    subprocess.run(["git", "init", "-q"], cwd=snap_dir, env=env, check=True)
    subprocess.run(["git", "config", "user.email", "bench@local"], cwd=snap_dir, env=env, check=True)
    subprocess.run(["git", "config", "user.name", "bench"], cwd=snap_dir, env=env, check=True)
    subprocess.run(["git", "add", "-A"], cwd=snap_dir, env=env, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=snap_dir, env=env, check=True)


def extract_model_patch(work_dir: Path, forbidden_test_files: list[str]) -> tuple[str, list[str], bool]:
    """Extract unified git diff from work_dir, excluding grading test files."""
    env = {"PATH": "/usr/bin:/bin:/opt/homebrew/bin", "HOME": str(work_dir)}
    status = subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=work_dir, env=env, text=True
    )
    changed: list[str] = []
    untracked_src: list[str] = []
    for line in status.splitlines():
        if not line.strip():
            continue
        code = line[:2]
        path = line[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        changed.append(path)
        if code == "??" and not is_test_path(path):
            untracked_src.append(path)
    # Stage untracked non-test files with intent-to-add so they appear in `git diff HEAD`.
    if untracked_src:
        subprocess.run(["git", "add", "-N", "--", *untracked_src], cwd=work_dir, env=env, check=True)

    tests_modified = any(
        p in forbidden_test_files or is_test_path(p) for p in changed
    )
    exclude_specs = [f":(exclude){p}" for p in forbidden_test_files]
    exclude_specs.extend([":(exclude)tests/*", ":(exclude)testing/*", ":(exclude)test/*"])
    patch = subprocess.check_output(
        ["git", "diff", "HEAD", "--", ".", *exclude_specs],
        cwd=work_dir,
        env=env,
        text=True,
    )
    return patch, sorted(set(changed)), tests_modified


def grade_patch(
    inst: dict[str, object],
    model_patch: str,
    *,
    timeout: int = 300,
    allow_empty: bool = False,
) -> dict[str, object]:
    """Grade a model_patch inside a fresh offline official SWE-bench ARM64 Podman container."""
    if inst.get("historical") and (model_patch.strip() or allow_empty):
        return historical_suite.grade(inst, model_patch, timeout)
    t0 = time.monotonic()
    image = str(inst["image"])
    repo = str(inst["repo"])
    test_patch = str(inst["test_patch"])
    test_files = list(inst["test_files"])
    f2p_names = list(inst["fail_to_pass"])
    p2p_names = list(inst["pass_to_pass"])
    empty_patch = not model_patch.strip()

    if empty_patch and not allow_empty:
        return {
            "passed": False,
            "empty_patch": True,
            "apply_ok": False,
            "f2p_passed": 0,
            "f2p_total": len(f2p_names),
            "p2p_passed": 0,
            "p2p_total": len(p2p_names),
            "missing_f2p": f2p_names,
            "missing_p2p": p2p_names[:10],
            "returncode": None,
            "grade_seconds": round(time.monotonic() - t0, 2),
            "output_tail": "empty model patch",
        }

    test_cmd = build_test_command(repo, test_files)
    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="swe-grade-") as td:
        pdir = Path(td)
        (pdir / "model.patch").write_text(model_patch)
        (pdir / "test.patch").write_text(test_patch)
        inner = (
            "set -e\n"
            "cd /testbed\n"
            "if [ -s /patches/model.patch ]; then\n"
            "  git apply --whitespace=nowarn /patches/model.patch\n"
            "fi\n"
            "echo __APPLY_OK__\n"
            "git apply --whitespace=nowarn /patches/test.patch\n"
            f"{test_cmd}\n"
        )
        try:
            proc = subprocess.run(
                [
                    "podman",
                    "run",
                    "--rm",
                    "--network=none",
                    "-v",
                    f"{pdir}:/patches:ro",
                    image,
                    "bash",
                    "-lc",
                    inner,
                ],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            combined = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
            rc = proc.returncode
        except subprocess.TimeoutExpired as exc:
            combined = _as_text(exc.stdout) + "\n" + _as_text(exc.stderr) + f"\nTIMEOUT after {timeout}s"
            rc = 124

    apply_ok = "__APPLY_OK__" in combined
    f2p_passed, missing_f2p = count_test_passes(repo, combined, f2p_names)
    p2p_passed, missing_p2p = count_test_passes(repo, combined, p2p_names)
    # Match official SWE-bench Verified grading: patch applies cleanly, every FAIL_TO_PASS
    # and PASS_TO_PASS test explicitly passes (and if PASS_TO_PASS is empty, require rc == 0).
    passed = (
        apply_ok
        and len(f2p_names) > 0
        and f2p_passed == len(f2p_names)
        and p2p_passed == len(p2p_names)
        and (len(p2p_names) > 0 or rc == 0)
    )
    return {
        "passed": passed,
        "empty_patch": empty_patch,
        "apply_ok": apply_ok,
        "f2p_passed": f2p_passed,
        "f2p_total": len(f2p_names),
        "p2p_passed": p2p_passed,
        "p2p_total": len(p2p_names),
        "missing_f2p": missing_f2p,
        "missing_p2p": missing_p2p[:10],
        "returncode": rc,
        "grade_seconds": round(time.monotonic() - t0, 2),
        "output_tail": combined[-4000:],
    }


def make_schedule(tasks: list[str], arms: list[str], repeat: int, seed: int) -> list[tuple[int, str, str]]:
    """Build deterministic interleaved schedule across rounds, tasks, and arms."""
    rng = random.Random(seed)
    plan: list[tuple[int, str, str]] = []
    for r in range(1, repeat + 1):
        round_tasks = list(tasks)
        rng.shuffle(round_tasks)
        for t in round_tasks:
            round_arms = list(arms)
            rng.shuffle(round_arms)
            for a in round_arms:
                plan.append((r, t, a))
    return plan


def copy_worktree(snap_dir: Path, work_dir: Path) -> None:
    """Copy a clean git snapshot into a fresh per-trial worktree (APFS clone when available)."""
    if work_dir.exists():
        shutil.rmtree(work_dir)
    if sys.platform == "darwin":
        r = subprocess.run(["/bin/cp", "-cR", str(snap_dir), str(work_dir)], capture_output=True)
        if r.returncode == 0:
            return
    shutil.copytree(snap_dir, work_dir, symlinks=True)


def run_trial(
    inst: dict[str, object],
    snap_dir: Path | None,
    trial_dir: Path,
    round_num: int,
    arm_name: str,
    *,
    timeout: int,
    grade_timeout: int,
    dry_run: bool,
    effort: str,
    model: str,
    in_container: bool = False,
) -> dict[str, object]:
    """Run one worker trial and grade its patch inside the official ARM64 Podman image."""
    task_name = str(inst["instance_id"])
    trial_dir.mkdir(parents=True, exist_ok=True)
    arm = ARMS[arm_name]

    if in_container and arm["harness"] == "pi-tools":
        raise ValueError("--in-container supports Bash-only arms (pi-minimal, freehand-compact-both)")

    work_dir = trial_dir / "work"
    if not in_container:
        assert snap_dir is not None
        copy_worktree(snap_dir, work_dir)

    tmpl = PROMPT_CONTAINER_TMPL if in_container else PROMPT_TMPL
    prompt = tmpl.format(
        repo=inst["repo"],
        instance_id=task_name,
        problem_statement=inst["problem_statement"],
    )
    prompt_file = trial_dir / "prompt.txt"
    prompt_file.write_text(prompt)

    t0 = time.monotonic()
    error: str | None = None
    route: dict[str, object] | None = None
    stats: dict[str, object] | None = None
    stdout_text = ""
    stderr_text = ""
    rc = 0
    tool_counts_str = ""
    container_name: str | None = None
    model_patch = ""
    changed_files: list[str] = []
    tests_modified = False

    if in_container:
        if dry_run:
            try:
                route, conn = ctr_rt.resolve_worker_route(
                    harness=str(arm["harness"]),
                    prompt_name=str(arm["prompt"]) if arm["prompt"] else None,
                    model_spec=model,
                    effort=effort,
                )
                route["endpoint"] = conn[0]
                route["execution"] = "in-container"
                stdout_text = json.dumps(route, indent=2) + "\n"
                rc = 0
            except Exception as exc:  # noqa: BLE001
                rc = 1
                error = str(exc)
        else:
            container_name = ctr_rt.make_container_name("swe")
            try:
                ctr_rt.start_trial_container(
                    str(inst["image"]), container_name,
                    base_commit=str(inst["base_commit"]) if inst.get("historical") else None,
                )
                answer, route, stats, rc, error = ctr_rt.run_container_worker(
                    container_name=container_name,
                    harness=str(arm["harness"]),
                    prompt_name=str(arm["prompt"]) if arm["prompt"] else None,
                    brief=prompt,
                    model_spec=model,
                    effort=effort,
                    timeout=timeout,
                    compaction=bool(arm.get("compaction")),
                )
                stdout_text = answer or ""
                model_patch, changed_files, tests_modified = ctr_rt.extract_container_patch(
                    container_name, list(inst["test_files"]), is_test_path
                )
            except Exception as exc:  # noqa: BLE001
                rc = 1
                error = str(exc)
            finally:
                ctr_rt.stop_trial_container(container_name)
    elif arm["harness"] == "pi-tools":
        tools_list = list(arm["tools"])
        if dry_run:
            try:
                route, conn = pi_tools_runtime.resolve_route(
                    "worker", effort=effort, model_spec=model
                )
                route["tools_enabled"] = tools_list
                route["endpoint"] = conn[0]
                route["harness"] = "pi-tools"
                route["prompt"] = "native"
                stdout_text = json.dumps(route, indent=2) + "\n"
                rc = 0
            except Exception as exc:  # noqa: BLE001
                rc = 1
                error = str(exc)
        else:
            try:
                answer, route, stats = pi_tools_runtime.run_pi_tools(
                    role="worker",
                    root=work_dir,
                    work=work_dir,
                    brief=prompt,
                    tools=tools_list,
                    effort=effort,
                    model_spec=model,
                    timeout=timeout,
                )
                stdout_text = answer or ""
                rc = int(stats.get("returncode", 1)) if isinstance(stats, dict) else 1
                if rc == 124 or (isinstance(stats, dict) and stats.get("timeout")):
                    error = f"timeout after {timeout}s"
                elif isinstance(stats, dict) and stats.get("error"):
                    error = str(stats["error"])
                elif rc != 0:
                    error = f"exit {rc}"
                tc = stats.get("tool_counts") if isinstance(stats, dict) else None
                if isinstance(tc, dict):
                    tool_counts_str = ",".join(f"{k}:{v}" for k, v in sorted(tc.items()))
            except subprocess.TimeoutExpired:
                rc = 124
                error = f"timeout after {timeout}s"
            except Exception as exc:  # noqa: BLE001
                rc = 1
                error = str(exc)
    else:
        cmd = [
            str(DELEGATE),
            "--benchmark",
            "worker",
            "--parent",
            "agy",
            "--web",
            "offline",
            "--harness",
            str(arm["harness"]),
            "--model",
            model,
            "--effort",
            effort,
            "--memory-mode",
            "hybrid",
            "--timeout",
            str(timeout),
            "--task",
            str(prompt_file),
        ]
        if arm["prompt"]:
            cmd.extend(["--prompt", str(arm["prompt"])])
        if dry_run:
            cmd.append("--dry-run")
        try:
            proc = subprocess.run(
                cmd,
                cwd=work_dir,
                capture_output=True,
                text=True,
                timeout=timeout + 30,
            )
            stdout_text = proc.stdout
            stderr_text = proc.stderr
            rc = proc.returncode
            if rc == 124:
                error = f"timeout after {timeout}s"
        except subprocess.TimeoutExpired as exc:
            stdout_text = _as_text(exc.stdout)
            stderr_text = _as_text(exc.stderr)
            rc = 124
            error = f"timeout after {timeout}s"

    wall = round(time.monotonic() - t0, 2)
    (trial_dir / "stdout.txt").write_text(stdout_text)
    (trial_dir / "stderr.txt").write_text(stderr_text)

    if dry_run:
        if not in_container and arm["harness"] != "pi-tools":
            try:
                route = json.loads(stdout_text)
            except json.JSONDecodeError:
                route = None
        ok = rc == 0 and route is not None
        if ok and route.get("prompt") != arm["expected_prompt"]:
            ok = False
            error = f"prompt mismatch: {route.get('prompt')} != {arm['expected_prompt']}"
        row = {
            "round": round_num,
            "task": task_name,
            "repo": inst["repo"],
            "difficulty": inst["difficulty"],
            "arm": arm_name,
            "harness": route.get("harness") if route else arm["harness"],
            "prompt_mode": route.get("prompt") if route else arm["expected_prompt"],
            "status": "dry_run_ok" if ok else "dry_run_error",
            "passed": None,
            "empty_patch": None,
            "apply_ok": None,
            "f2p_passed": None,
            "f2p_total": len(inst["fail_to_pass"]),
            "p2p_passed": None,
            "p2p_total": len(inst["pass_to_pass"]),
            "tests_modified": None,
            "changed_files": "",
            "returncode": rc,
            "tools": None,
            "requests": None,
            "metered": None,
            "compactions": None,
            "input": None,
            "cached": None,
            "uncached_input": None,
            "output": None,
            "reasoning": None,
            "seconds": None,
            "wall_seconds": wall,
            "grade_seconds": None,
            "estimated_usd": None,
            "run_id": None,
            "reported_model": route.get("model") if route else None,
            "system_sha256": None,
            "tool_counts": "",
            "error": error,
        }
        (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
        if work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)
        return row

    if not in_container and arm["harness"] != "pi-tools":
        route, stats = rb.parse_delegate_stderr(stderr_text)
    if route:
        (trial_dir / "route.json").write_text(json.dumps(route, indent=2) + "\n")
    if stats:
        (trial_dir / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    (trial_dir / "answer.md").write_text(stdout_text)

    if not in_container:
        model_patch, changed_files, tests_modified = extract_model_patch(
            work_dir, list(inst["test_files"])
        )
    (trial_dir / "model.patch").write_text(model_patch)
    grade = grade_patch(inst, model_patch, timeout=grade_timeout)
    if inst.get("historical"):
        if grade.get("infrastructure_error") and error is None:
            error = f"Historical grader unavailable (exit {grade['returncode']})"
        if tests_modified:
            grade.update(passed=False, tests_modified=True)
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

    inp = stats.get("input") if isinstance(stats, dict) else None
    cached = stats.get("cached") if isinstance(stats, dict) else None
    unc = inp - cached if isinstance(inp, int) and isinstance(cached, int) else None
    row = {
        "round": round_num,
        "task": task_name,
        "repo": inst["repo"],
        "difficulty": inst["difficulty"],
        "arm": arm_name,
        "harness": route.get("harness") if route else arm["harness"],
        "prompt_mode": route.get("prompt") if route else arm["expected_prompt"],
        "status": status,
        "passed": bool(grade["passed"]) if status == "completed" else False,
        "empty_patch": bool(grade["empty_patch"]),
        "apply_ok": bool(grade["apply_ok"]),
        "f2p_passed": grade["f2p_passed"],
        "f2p_total": grade["f2p_total"],
        "p2p_passed": grade["p2p_passed"],
        "p2p_total": grade["p2p_total"],
        "tests_modified": tests_modified,
        "changed_files": ";".join(changed_files),
        "returncode": rc,
        "tools": stats.get("tools") if isinstance(stats, dict) else None,
        "requests": stats.get("requests") if isinstance(stats, dict) else None,
        "metered": stats.get("metered") if isinstance(stats, dict) else None,
        "compactions": stats.get("compactions") if isinstance(stats, dict) else None,
        "input": inp,
        "cached": cached,
        "uncached_input": unc,
        "output": stats.get("output") if isinstance(stats, dict) else None,
        "reasoning": stats.get("reasoning") if isinstance(stats, dict) else None,
        "seconds": stats.get("seconds") if isinstance(stats, dict) else None,
        "wall_seconds": wall,
        "grade_seconds": grade["grade_seconds"],
        "estimated_usd": stats.get("estimated_usd") if isinstance(stats, dict) else None,
        "run_id": stats.get("run_id") if isinstance(stats, dict) else None,
        "reported_model": stats.get("reported_model") if isinstance(stats, dict) else None,
        "system_sha256": stats.get("system_sha256") if isinstance(stats, dict) else None,
        "tool_counts": tool_counts_str,
        "error": error,
    }
    (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
    return row


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in CSV_FIELDS})


def format_summary(rows: list[dict[str, object]], arms: list[str]) -> str:
    lines = ["\n=== SWE-bench Verified Benchmark Summary ==="]
    hdr = (
        f"{'Arm':23s} {'Pass':>7s} {'Tools(sum/med)':>14s} {'Reqs':>6s} "
        f"{'Input(sum)':>11s} {'Output(sum)':>11s} {'Sec(med)':>9s} "
        f"{'USD(sum)':>9s} {'USD/Pass':>9s}"
    )
    lines.append(hdr)
    lines.append("-" * len(hdr))
    for a in arms:
        sub = [r for r in rows if r["arm"] == a]
        passed = sum(1 for r in sub if r["passed"] is True)
        tools = [r["tools"] for r in sub if isinstance(r["tools"], int)]
        reqs = [r["requests"] for r in sub if isinstance(r["requests"], int)]
        inps = [r["input"] for r in sub if isinstance(r["input"], int)]
        outs = [r["output"] for r in sub if isinstance(r["output"], int)]
        secs = [r["seconds"] for r in sub if isinstance(r["seconds"], (int, float))]
        usds = [r["estimated_usd"] for r in sub if isinstance(r["estimated_usd"], (int, float))]
        t_str = f"{sum(tools)}/{statistics.median(tools):.1f}" if tools else "-"
        usd_sum = sum(usds)
        usd_per_pass = f"${usd_sum / passed:8.4f}" if passed > 0 and usds else "        -"
        lines.append(
            f"{a:23s} {passed:2d}/{len(sub):<4d} {t_str:>14s} {sum(reqs):6d} "
            f"{sum(inps):11,d} {sum(outs):11,d} {(statistics.median(secs) if secs else 0):9.1f} "
            f"${usd_sum:8.4f} {usd_per_pass:>9s}"
        )
    return "\n".join(lines)


def calibrate(instances: dict[str, dict[str, object]], *, timeout: int = 300) -> int:
    """Verify every instance FAILS with empty patch and PASSES with gold patch."""
    print(f"Calibrating {len(instances)} SWE-bench Verified instances in Podman ARM64...", flush=True)
    ok_all = True
    for iid, inst in instances.items():
        base = grade_patch(inst, "", timeout=timeout, allow_empty=True)
        gold = grade_patch(inst, str(inst["patch"]), timeout=timeout)
        base_ok = (base["passed"] is False) and (base["f2p_passed"] < base["f2p_total"])
        gold_ok = gold["passed"] is True
        tag = "OK" if (base_ok and gold_ok) else "FAIL"
        if tag != "OK":
            ok_all = False
        print(
            f"  [{tag:4s}] {iid:26s} "
            f"base=f2p:{base['f2p_passed']}/{base['f2p_total']} p2p:{base['p2p_passed']}/{base['p2p_total']} ({base['grade_seconds']}s) | "
            f"gold=f2p:{gold['f2p_passed']}/{gold['f2p_total']} p2p:{gold['p2p_passed']}/{gold['p2p_total']} ({gold['grade_seconds']}s)",
            flush=True,
        )
        if not gold_ok:
            print(f"         missing_f2p={gold['missing_f2p']} missing_p2p={gold['missing_p2p']}", flush=True)
            print("         tail:", gold["output_tail"][-400:].replace("\n", " | "), flush=True)
    return 0 if ok_all else 1


def resolve_tasks(task_args: list[str]) -> list[str]:
    out: list[str] = []
    for item in task_args:
        if item == "starter6":
            out.extend(STARTER_6)
        elif item == "clean8":
            out.extend(CLEAN_8)
        elif item == "all9":
            out.extend(ALL_9)
        else:
            out.append(item)
    seen: set[str] = set()
    return [x for x in out if not (x in seen or seen.add(x))]


def rebuild_run(run_dir: Path, *, grade_timeout: int = 300) -> int:
    """Deterministically rebuild results.{csv,json} from archived trial artifacts."""
    manifest = json.loads((run_dir / "manifest.json").read_text())
    task_ids = list(manifest["tasks"])
    arms = list(manifest["arms"])
    repeat = int(manifest["repeat"])
    seed = int(manifest["seed"])
    if "historical" in manifest:
        raise ValueError("Historical trials require --resume with the original settings instead of --rebuild")
    instances = load_instances(Path(manifest["parquet"]), task_ids)
    plan = make_schedule(task_ids, arms, repeat, seed)
    trials_dir = run_dir / "trials"
    results: list[dict[str, object]] = []

    for r, t, a in plan:
        inst = instances[t]
        arm = ARMS[a]
        tdir = trials_dir / f"r{r}-{t}-{a}"
        route = json.loads((tdir / "route.json").read_text()) if (tdir / "route.json").is_file() else None
        stats = json.loads((tdir / "stats.json").read_text()) if (tdir / "stats.json").is_file() else None
        grade = json.loads((tdir / "grade.json").read_text()) if (tdir / "grade.json").is_file() else None
        prev = json.loads((tdir / "result.json").read_text()) if (tdir / "result.json").is_file() else {}

        work_dir = tdir / "work"
        changed_files: list[str] = []
        tests_modified = bool(prev.get("tests_modified", False))
        if prev.get("changed_files"):
            changed_files = [x for x in str(prev["changed_files"]).split(";") if x]
        if grade is None and work_dir.is_dir():
            patch, changed_files, tests_modified = extract_model_patch(work_dir, list(inst["test_files"]))
            (tdir / "model.patch").write_text(patch)
            grade = grade_patch(inst, patch, timeout=grade_timeout)
            (tdir / "grade.json").write_text(json.dumps(grade, indent=2) + "\n")
            shutil.rmtree(work_dir, ignore_errors=True)

        error: str | None = None
        if stats is None:
            rc = 124
            error = f"timeout after {manifest['timeout']}s"
            status = "timeout"
        else:
            rc = int(stats.get("returncode", 0))
            if rc == 124 or stats.get("timeout"):
                error = f"timeout after {manifest['timeout']}s"
                status = "timeout"
            elif stats.get("error"):
                error = str(stats["error"])
                status = "error"
            elif rc != 0:
                error = f"exit {rc}"
                status = "error"
            else:
                status = "completed"

        tc = stats.get("tool_counts") if isinstance(stats, dict) else None
        tc_str = ",".join(f"{k}:{v}" for k, v in sorted(tc.items())) if isinstance(tc, dict) else str(prev.get("tool_counts") or "")
        inp = stats.get("input") if isinstance(stats, dict) else None
        cached = stats.get("cached") if isinstance(stats, dict) else None
        unc = inp - cached if isinstance(inp, int) and isinstance(cached, int) else None
        row = {
            "round": r,
            "task": t,
            "repo": inst["repo"],
            "difficulty": inst["difficulty"],
            "arm": a,
            "harness": (route.get("harness") if isinstance(route, dict) else None) or arm["harness"],
            "prompt_mode": (route.get("prompt") if isinstance(route, dict) else None) or arm["expected_prompt"],
            "status": status,
            "passed": bool(grade["passed"]) if (status == "completed" and grade) else False,
            "empty_patch": bool(grade["empty_patch"]) if grade else True,
            "apply_ok": bool(grade["apply_ok"]) if grade else False,
            "f2p_passed": grade["f2p_passed"] if grade else 0,
            "f2p_total": grade["f2p_total"] if grade else len(inst["fail_to_pass"]),
            "p2p_passed": grade["p2p_passed"] if grade else 0,
            "p2p_total": grade["p2p_total"] if grade else len(inst["pass_to_pass"]),
            "tests_modified": tests_modified,
            "changed_files": ";".join(changed_files),
            "returncode": rc,
            "tools": stats.get("tools") if isinstance(stats, dict) else None,
            "requests": stats.get("requests") if isinstance(stats, dict) else None,
            "metered": stats.get("metered") if isinstance(stats, dict) else None,
            "compactions": stats.get("compactions") if isinstance(stats, dict) else None,
            "input": inp,
            "cached": cached,
            "uncached_input": unc,
            "output": stats.get("output") if isinstance(stats, dict) else None,
            "reasoning": stats.get("reasoning") if isinstance(stats, dict) else None,
            "seconds": stats.get("seconds") if isinstance(stats, dict) else None,
            "wall_seconds": prev.get("wall_seconds") if prev.get("wall_seconds") is not None else (float(manifest["timeout"]) if status == "timeout" else None),
            "grade_seconds": grade["grade_seconds"] if grade else None,
            "estimated_usd": stats.get("estimated_usd") if isinstance(stats, dict) else None,
            "run_id": stats.get("run_id") if isinstance(stats, dict) else None,
            "reported_model": stats.get("reported_model") if isinstance(stats, dict) else None,
            "system_sha256": stats.get("system_sha256") if isinstance(stats, dict) else None,
            "tool_counts": tc_str,
            "error": error,
        }
        (tdir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
        results.append(row)

    results.sort(key=lambda x: (x["round"], task_ids.index(str(x["task"])), arms.index(str(x["arm"]))))
    write_csv(run_dir / "results.csv", results)
    (run_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(format_summary(results, arms), flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--parquet", type=Path, default=DEFAULT_PARQUET)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--resume", type=Path)
    ap.add_argument("--rebuild", type=Path, help="Rebuild results.{csv,json} from archived trial artifacts")
    ap.add_argument("--tasks", nargs="+", default=["starter6"],
                    help="starter6, clean8, all9, historical (offline ARM64) or instance IDs")
    ap.add_argument("--arms", nargs="+", choices=list(ARMS), default=["pi-minimal", "freehand-compact-both"])
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--grade-timeout", type=int, default=300)
    ap.add_argument("--effort", default="high")
    ap.add_argument("--model", default="fireworks/deepseek-1214")
    ap.add_argument("--pull", action="store_true", help="Pull missing ARM64 images from Docker Hub")
    ap.add_argument("--in-container", action="store_true", help="Execute worker Bash inside per-trial offline ARM64 Podman containers")
    ap.add_argument("--calibrate", action="store_true", help="Run base-FAIL + gold-PASS grader checks only")
    ap.add_argument("--live", action="store_true", help="Execute live LLM trials (default is dry-run)")
    args = ap.parse_args(argv)

    if args.rebuild:
        return rebuild_run(args.rebuild.resolve(), grade_timeout=args.grade_timeout)

    if args.jobs < 1 or args.jobs > 4:
        ap.error("--jobs must be between 1 and 4 on Mac")
    if args.in_container and "pi-4tool" in args.arms:
        ap.error("--in-container supports Bash-only arms (pi-minimal, freehand-compact-both)")

    historical = "historical" in args.tasks
    if historical:
        if args.tasks != ["historical"] or args.pull or not (args.calibrate or args.in_container):
            ap.error("Use --tasks historical alone with --in-container or --calibrate and local images")
        if args.repeat < 1 or len(args.arms) != len(set(args.arms)):
            ap.error("Historical runs need positive repeats and distinct arms")
        instances = historical_suite.load(args.parquet)
        task_ids = list(instances)
    else:
        task_ids = resolve_tasks(args.tasks)
        instances = load_instances(args.parquet, task_ids)
    images = {str(inst["image"]): inst.get("image_reference") for inst in instances.values()}
    for image, reference in images.items():
        ensure_image_present(image, pull_missing=args.pull, pinned_reference=reference)

    if historical and args.calibrate:
        if not args.out or args.resume or args.live:
            ap.error("Historical calibration requires a fresh --out directory without --resume or --live")
        return historical_suite.calibrate(instances, args.out, args.jobs, args.grade_timeout)

    if args.calibrate:
        return calibrate(instances, timeout=args.grade_timeout)

    if args.resume:
        run_dir = args.resume.resolve()
    else:
        run_dir = (
            args.out.resolve()
            if args.out
            else Path(tempfile.mkdtemp(dir="/private/tmp", prefix="swebench-harness-"))
        )
        run_dir.mkdir(parents=True, exist_ok=True)

    snap_dirs: dict[str, Path | None] = {}
    if args.in_container:
        for iid in instances:
            snap_dirs[iid] = None
    else:
        snap_root = run_dir / "snapshots"
        snap_root.mkdir(exist_ok=True)
        for iid, inst in instances.items():
            sd = snap_root / iid
            extract_clean_snapshot(str(inst["image"]), sd)
            snap_dirs[iid] = sd

    manifest_path = run_dir / "manifest.json"
    manifest = {
        "parquet": str(args.parquet),
        "tasks": task_ids,
        "arms": args.arms,
        "repeat": args.repeat,
        "seed": args.seed,
        "model": args.model,
        "effort": args.effort,
        "timeout": args.timeout,
        "in_container": args.in_container,
        "images": {iid: inst["image"] for iid, inst in instances.items()},
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16],
    }
    if historical:
        manifest.update(historical=historical_suite.fingerprints(), live=args.live,
                        grade_timeout=args.grade_timeout)
    if args.resume and manifest_path.is_file():
        prior = json.loads(manifest_path.read_text())
        if (historical or "historical" in prior) and prior != manifest:
            ap.error("Cannot mix historical runs with different inputs or settings")
    elif historical and (args.resume or any(run_dir.iterdir())):
        ap.error("Historical trials need a fresh output directory or matching --resume manifest")
    else:
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    plan = make_schedule(task_ids, args.arms, args.repeat, args.seed)
    print(f"RUN_DIR={run_dir}", flush=True)
    print(
        f"Schedule: {len(plan)} trials ({len(task_ids)} tasks x {len(args.arms)} arms x {args.repeat} rounds), "
        f"jobs={args.jobs}, exec={'in-container' if args.in_container else 'host'}, mode={'live' if args.live else 'dry-run'}",
        flush=True,
    )

    trials_dir = run_dir / "trials"
    trials_dir.mkdir(exist_ok=True)
    results: list[dict[str, object]] = []
    pending: list[tuple[int, str, str, Path]] = []
    for r, t, a in plan:
        tdir = trials_dir / f"r{r}-{t}-{a}"
        rf = tdir / "result.json"
        if args.resume and rf.is_file():
            prev = json.loads(rf.read_text())
            if prev.get("status") in ("completed", "timeout", "dry_run_ok"):
                results.append(prev)
                continue
        pending.append((r, t, a, tdir))

    lock = threading.Lock()
    done = len(results)
    total = len(plan)

    def worker(item):
        r, t, a, tdir = item
        return run_trial(
            instances[t],
            snap_dirs[t],
            tdir,
            r,
            a,
            timeout=args.timeout,
            grade_timeout=args.grade_timeout,
            dry_run=not args.live,
            effort=args.effort,
            model=args.model,
            in_container=args.in_container,
        )

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = {pool.submit(worker, item): item for item in pending}
        for fut in as_completed(futs):
            row = fut.result()
            with lock:
                results.append(row)
                done += 1
                results.sort(
                    key=lambda x: (
                        x["round"],
                        task_ids.index(str(x["task"])),
                        args.arms.index(str(x["arm"])),
                    )
                )
                write_csv(run_dir / "results.csv", results)
                (run_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n")
            print(
                f"[{done:2d}/{total}] r{row['round']} {row['task']:26s} {row['arm']:22s} "
                f"status={row['status']:10s} pass={str(row['passed']):5s} "
                f"f2p={row['f2p_passed']}/{row['f2p_total']} "
                f"tools={str(row['tools']):>3s} req={str(row['requests']):>2s} "
                f"in={str(row['input']):>8s} out={str(row['output']):>6s} "
                f"sec={str(row['seconds'] or row['wall_seconds']):>6s} "
                f"usd={row['estimated_usd'] if row['estimated_usd'] is not None else '-'}",
                flush=True,
            )

    if historical and any(row["status"] == "error" for row in results):
        print("Incomplete historical trials. Check errors and use --resume before comparing scores.")
        return 1
    if args.live:
        print(format_summary(results, args.arms), flush=True)
    return 1 if any(r["status"] not in ("completed", "dry_run_ok") for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
