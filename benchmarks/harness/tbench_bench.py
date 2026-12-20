#!/usr/bin/env python3
"""Paired Pi-minimal vs FreeHand benchmark on Terminal-Bench 2.1 (native ARM64 Podman).

Runs workers with Bash executing inside fresh per-trial native ARM64 containers built
from official `harbor-framework/terminal-bench-2-1` task Dockerfiles, reusing
`skills/delegate/scripts/{routing,runtime,telemetry}` for identical Fireworks loopback
relay routing, prompt-digest checks, timeout process-group cleanup, and USD metering.

Verification follows Harbor's exact contract: `tests/` is NEVER present during the
agent run; only after the agent finishes is `tests/` copied into `/tests`, `/tests/test.sh`
executed in `/app`, and `/logs/verifier/reward.txt` parsed (`1` = pass, `0` = fail).
"""

from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import secrets
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import tomllib

DELEGATE_SCRIPTS = Path(__file__).resolve().parents[2] / "skills/delegate/scripts"
if str(DELEGATE_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(DELEGATE_SCRIPTS))

import price as bench_price  # noqa: E402
import routing  # noqa: E402
import runtime as delegate_runtime  # noqa: E402
import telemetry  # noqa: E402

DEFAULT_TB_REPO = Path.home() / ".cache/terminal-bench-2-1"
SEED = 20261222
ASTRA_MODEL = "gpt-6.3-astra"
TB_FREEHAND_CLIENT = Path(__file__).with_name("tbench_freehand_client.py")

SLICE_8 = (
    "configure-git-webserver",
    "nginx-request-logging",
    "sqlite-with-gcov",
    "sqlite-db-truncate",
    "db-wal-recovery",
    "git-leak-recovery",
    "fix-code-vulnerability",
    "write-compressor",
)

HARD_6 = (
    "circuit-fibsqrt",
    "feal-differential-cryptanalysis",
    "password-recovery",
    "regex-chess",
    "sparql-university",
    "llm-inference-batching-scheduler",
)

BATCH_BASH_RULE = (
    "- Combine independent shell checks, file reads, or edit-and-test steps "
    "into one Bash command instead of one small command per turn."
)

ARMS: dict[str, dict[str, object]] = {
    "pi-minimal": {
        "harness": "pi-minimal",
        "prompt": None,
        "expected_prompt": "native",
        "compaction": False,
        "extra_rule": None,
    },
    "freehand-compact-both": {
        "harness": "freehand",
        "prompt": "compact-both",
        "expected_prompt": "compact-both",
        "compaction": False,
        "extra_rule": None,
    },
    "freehand-compact-rolling": {
        "harness": "freehand",
        "prompt": "compact-both",
        "expected_prompt": "compact-both",
        "compaction": True,
        "extra_rule": None,
    },
    "freehand-compact-batched": {
        "harness": "freehand",
        "prompt": "compact-both",
        "expected_prompt": "compact-both",
        "compaction": True,
        "extra_rule": BATCH_BASH_RULE,
    },
    "freehand-stock": {
        "harness": "freehand",
        "prompt": "stock",
        "expected_prompt": "stock+compact",
        "compaction": True,
        "extra_rule": None,
    },
}

CSV_FIELDS = [
    "round",
    "task",
    "difficulty",
    "category",
    "model",
    "arm",
    "harness",
    "prompt_mode",
    "status",
    "passed",
    "reward",
    "verify_rc",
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
    "verify_seconds",
    "estimated_usd",
    "run_id",
    "reported_model",
    "system_sha256",
    "error",
]


def image_for_task(task_name: str) -> str:
    return f"localhost/tb21-{task_name}:latest"


def load_task(tb_repo: Path, task_name: str) -> dict[str, object]:
    """Load task metadata, instruction, Dockerfile dir, solution, and tests."""
    tdir = tb_repo / "tasks" / task_name
    toml_p = tdir / "task.toml"
    inst_p = tdir / "instruction.md"
    if not toml_p.is_file() or not inst_p.is_file():
        raise FileNotFoundError(f"Terminal-Bench task incomplete or missing: {tdir}")
    cfg = tomllib.loads(toml_p.read_text())
    meta = cfg.get("metadata", {})
    env = cfg.get("environment", {})
    agent_cfg = cfg.get("agent", {})
    ver_cfg = cfg.get("verifier", {})
    return {
        "name": task_name,
        "dir": tdir,
        "env_dir": tdir / "environment",
        "tests_dir": tdir / "tests",
        "solve_sh": tdir / "solution" / "solve.sh",
        "instruction": inst_p.read_text(),
        "difficulty": str(meta.get("difficulty", "unknown")),
        "category": str(meta.get("category", "unknown")),
        "cpus": str(max(1, int(env.get("cpus", 1)))),
        "memory_mb": int(env.get("memory_mb", 2048)),
        "agent_timeout_sec": int(agent_cfg.get("timeout_sec", 600)),
        "verifier_timeout_sec": int(ver_cfg.get("timeout_sec", 600)),
        "image": image_for_task(task_name),
    }


def ensure_image_built(task: dict[str, object], *, build_missing: bool = False) -> None:
    image = str(task["image"])
    chk = subprocess.run(["podman", "image", "exists", image], capture_output=True)
    if chk.returncode == 0:
        arch = subprocess.check_output(
            ["podman", "image", "inspect", image, "--format", "{{.Architecture}}"],
            text=True,
        ).strip()
        if arch == "arm64":
            return
        if not build_missing:
            raise RuntimeError(f"Image {image} is {arch}, expected arm64 (pass --build to rebuild)")
    elif not build_missing:
        raise RuntimeError(f"Image not built locally: {image} (pass --build)")
    subprocess.run(
        [
            "podman",
            "build",
            "--platform",
            "linux/arm64",
            "--pull=newer",
            "-q",
            "-t",
            image,
            str(task["env_dir"]),
        ],
        check=True,
    )


def start_container(task: dict[str, object], name: str) -> str:
    """Start a fresh detached container for one Terminal-Bench trial."""
    cpus = str(max(2, int(task["cpus"])))
    mem_mb = max(2048, int(task["memory_mb"]))
    subprocess.run(
        [
            "podman",
            "run",
            "-d",
            "--rm",
            "--cpus",
            cpus,
            "--memory",
            f"{mem_mb}m",
            "--name",
            name,
            str(task["image"]),
            "sleep",
            "infinity",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return name


def stop_container(name: str) -> None:
    try:
        subprocess.run(["podman", "rm", "-f", "-t", "0", name], capture_output=True, text=True, timeout=60)
    except (subprocess.TimeoutExpired, OSError):
        try:
            subprocess.run(["podman", "kill", name], capture_output=True, text=True, timeout=20)
            subprocess.run(["podman", "rm", "-f", "-t", "0", name], capture_output=True, text=True, timeout=30)
        except (subprocess.TimeoutExpired, OSError):
            pass


def parse_reward(text: str) -> float | None:
    s = text.strip()
    if not s:
        return None
    try:
        return float(s.splitlines()[-1].strip())
    except ValueError:
        return None


def verify_container(task: dict[str, object], name: str, *, timeout: int | None = None) -> dict[str, object]:
    """Copy tests/ into /tests after agent completion, run /tests/test.sh, and read reward.txt."""
    t0 = time.monotonic()
    vtimeout = timeout if timeout is not None else int(task["verifier_timeout_sec"])
    subprocess.run(
        ["podman", "exec", name, "/bin/bash", "-c", "mkdir -p /tests /logs/verifier && rm -f /logs/verifier/reward.txt"],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["podman", "cp", f"{task['tests_dir']}/.", f"{name}:/tests/"],
        check=True,
        capture_output=True,
        text=True,
    )
    try:
        proc = subprocess.run(
            [
                "podman",
                "exec",
                "-w",
                "/app",
                "-e",
                "HOME=/root",
                "-e",
                "DEBIAN_FRONTEND=noninteractive",
                name,
                "/bin/bash",
                "/tests/test.sh",
            ],
            capture_output=True,
            text=True,
            timeout=vtimeout,
        )
        out = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
        rc = proc.returncode
    except subprocess.TimeoutExpired as exc:
        so = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        se = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        out = so + "\n" + se + f"\nVERIFY TIMEOUT after {vtimeout}s"
        rc = 124

    rew_proc = subprocess.run(
        ["podman", "exec", name, "/bin/bash", "-c", "cat /logs/verifier/reward.txt 2>/dev/null || true"],
        capture_output=True,
        text=True,
    )
    reward = parse_reward(rew_proc.stdout)
    passed = reward is not None and reward >= 1.0
    return {
        "passed": passed,
        "reward": reward,
        "verify_rc": rc,
        "verify_seconds": round(time.monotonic() - t0, 2),
        "output_tail": out[-4000:],
    }


def codex_credentials() -> tuple[dict, int]:
    tokens = json.loads((Path.home() / ".codex/auth.json").read_text())["tokens"]
    access = tokens["access_token"]
    exp = json.loads(base64.urlsafe_b64decode(access.split(".")[1] + "===="))["exp"]
    if exp < time.time() + 900:
        raise RuntimeError("Codex login needs refreshing")
    return tokens, int(exp)


def estimate_direct_usd(model_spec: str, inp: int | None, cached: int | None, output: int | None) -> float | None:
    if any(not isinstance(v, int) or v < 0 for v in (inp, cached, output)):
        return None
    if inp == 0:
        return None
    key = "astra" if model_spec == "astra" else "direct"
    priced = bench_price.price({"model": key, "inputs": inp, "cached": cached, "output": output})
    return round(float(priced["usd"]), 9) if "usd" in priced else None


def resolve_worker_route(
    *,
    harness: str,
    prompt_name: str | None,
    model_spec: str,
    effort: str,
) -> tuple[dict, tuple[str, str]]:
    if model_spec == "astra":
        codex_credentials()
        eff = effort or "medium"
        if harness == "pi-minimal":
            route = {
                "role": "worker",
                "harness": "pi-minimal",
                "prompt": "native",
                "provider": "openai-codex",
                "model": ASTRA_MODEL,
                "effort": eff,
                "web": "offline",
            }
            return route, ("https://chatgpt.com/backend-api/codex", "oauth")
        route = {
            "role": "worker",
            "harness": "freehand",
            "prompt": "stock+compact" if prompt_name == "stock" else (prompt_name or "stock+compact"),
            "provider": "openai-responses",
            "model": ASTRA_MODEL,
            "effort": eff,
            "web": "offline",
        }
        return route, ("https://chatgpt.com/backend-api/codex", "oauth")

    if prompt_name == "stock":
        # Resolve Fireworks connection using compact-both then label route stock+compact.
        base_route, conn = resolve_worker_route(
            harness="freehand",
            prompt_name="compact-both",
            model_spec=model_spec,
            effort=effort,
        )
        route = dict(base_route, prompt="stock+compact")
        return route, conn

    policies = [
        (str(routing.ASSETS / "defaults.yaml"), routing.load(routing.ASSETS / "defaults.yaml")),
    ]
    user_policy = Path.home() / ".config/delegate/delegation.yaml"
    if user_policy.is_file():
        policies.append((str(user_policy), routing.load(user_policy)))
    info = {"parent_harness": "agy", "parent_provider": "agy", "parent_model": None}
    overrides = {
        "model": model_spec,
        "harness": harness,
        "effort": effort,
        "prompt": prompt_name,
        "web": "offline",
    }
    route = routing.resolve("worker", info, policies, overrides)
    registry = json.loads((Path.home() / ".pi/agent/models.json").read_text())
    conn = routing.connection(route, info, registry)
    return route, conn


def _write_container_bash_wrapper(d: Path, container_name: str) -> Path:
    podman_bin = "/opt/homebrew/bin/podman"
    real_home = str(Path.home())
    real_tmpdir = os.environ.get("TMPDIR", "/tmp")
    wrapper = d / "bash"
    exec_args = [
        "/usr/bin/env",
        f"HOME={real_home}",
        f"TMPDIR={real_tmpdir}",
        podman_bin,
        "exec",
        "-i",
        "-w",
        "/app",
        "-e",
        "HOME=/root",
        "-e",
        "TMPDIR=/tmp",
        "-e",
        "DEBIAN_FRONTEND=noninteractive",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        container_name,
        "/bin/bash",
    ]
    wrapper.write_text(
        "#!/bin/bash\nset -e\necho launch >> "
        + shlex.quote(str(d / "launches"))
        + "\nexec "
        + shlex.join(exec_args)
        + ' "$@"\n'
    )
    wrapper.chmod(0o700)
    return wrapper


def count_compactions_from_events(event_lines: list[str]) -> int:
    """Count completed FreeHand/Pi compaction events from a JSONL stdout stream."""
    count = 0
    for line in event_lines:
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        ev_type = ev.get("type")
        if ev_type == "compaction" and not ev.get("error"):
            count += 1
        elif (
            ev_type in ("compaction_end", "auto_compaction_end")
            and ev.get("result") is not None
            and not ev.get("aborted")
            and not ev.get("errorMessage")
        ):
            count += 1
    return count


def _drain_stdout(stream, event_lines: list[str]) -> None:
    """Non-blocking drain of buffered stdout lines after timeout reap."""
    if stream is None:
        return
    try:
        os.set_blocking(stream.fileno(), False)
    except (OSError, ValueError):
        return
    while True:
        try:
            line = stream.readline()
        except (BlockingIOError, OSError, UnicodeDecodeError):
            break
        if not line:
            break
        event_lines.append(line)


def _save_trial_transcript(dest: Path, temp_dir: Path, event_lines: list[str]) -> None:
    """Copy full JSON event stream, stderr, and FreeHand session/trace into dest."""
    try:
        if dest.is_symlink() or dest.is_file():
            dest.unlink()
        elif dest.is_dir():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        os.chmod(dest, 0o700)
        if event_lines:
            raw = "".join(ln if ln.endswith("\n") else ln + "\n" for ln in event_lines)
            out_ev = dest / "events.jsonl"
            out_ev.write_text(raw, encoding="utf-8", errors="replace")
            os.chmod(out_ev, 0o600)
        stderr_p = temp_dir / "stderr"
        if stderr_p.is_file() and stderr_p.stat().st_size > 0:
            out_err = dest / "child-stderr.txt"
            out_err.write_bytes(stderr_p.read_bytes())
            os.chmod(out_err, 0o600)
        fh_sessions = temp_dir / "fh" / "sessions"
        if fh_sessions.is_dir():
            sessions = sorted(p for p in fh_sessions.iterdir() if p.is_dir())
            if sessions:
                sdir = sessions[-1]
                for name in ("transcript.json", "prompt.md", "task.md", "session.json"):
                    src = sdir / name
                    if src.is_file():
                        dst = dest / name
                        dst.write_bytes(src.read_bytes())
                        os.chmod(dst, 0o600)
        fh_trace = temp_dir / "fh" / "trace"
        if fh_trace.is_dir():
            traces = sorted(p for p in fh_trace.iterdir() if p.is_dir())
            if traces:
                tdir = traces[-1]
                tdst = dest / "trace"
                tdst.mkdir(exist_ok=True)
                os.chmod(tdst, 0o700)
                for name in ("requests.jsonl", "blobs.jsonl"):
                    src = tdir / name
                    if src.is_file():
                        dst = tdst / name
                        dst.write_bytes(src.read_bytes())
                        os.chmod(dst, 0o600)
    except OSError:
        pass


def _run_direct_in_container(
    *,
    container_name: str,
    harness: str,
    prompt_name: str | None,
    instruction: str,
    model_spec: str,
    effort: str,
    timeout: int,
    transcript_dest: Path | None = None,
) -> tuple[str | None, dict, dict, int, str | None]:
    """Run Astra 6.3 (Codex Responses) or FreeHand stock+compaction directly in container."""
    route, conn = resolve_worker_route(
        harness=harness,
        prompt_name=prompt_name,
        model_spec=model_spec,
        effort=effort,
    )
    brief = (
        "Your Bash tool executes inside a Linux container whose working directory is `/app`. "
        "Complete the task below autonomously and verify your work before finishing.\n\n"
        f"{instruction}"
    )
    start = time.monotonic()
    with (
        tempfile.TemporaryDirectory(dir="/private/tmp", prefix="tb-hostcwd-") as td,
        tempfile.TemporaryDirectory(dir="/private/tmp", prefix="tb-direct-") as folder,
    ):
        host_cwd = Path(td)
        d = Path(folder)
        (d / "home").mkdir()
        wrapper = _write_container_bash_wrapper(d, container_name)
        env = {
            "HOME": str(d / "home"),
            "PATH": str(d) + ":" + delegate_runtime.PATH,
            "SHELL": "/bin/bash",
            "TMPDIR": str(d) + "/",
            "PYTHONDONTWRITEBYTECODE": "1",
            "LC_ALL": "en_US.UTF-8",
        }

        if harness == "pi-minimal":
            tokens, exp = codex_credentials()
            (d / "pi").mkdir()
            env.update(PI_CODING_AGENT_DIR=str(d / "pi"), PI_SKIP_VERSION_CHECK="1")
            (d / "pi/settings.json").write_text(json.dumps({"shellPath": str(wrapper)}))
            (d / "pi/auth.json").write_text(
                json.dumps(
                    {
                        "openai-codex": {
                            "type": "oauth",
                            "access": tokens["access_token"],
                            "expires": exp * 1000,
                            "accountId": tokens["account_id"],
                            "refresh": "",
                        }
                    }
                )
            )
            cmd = [
                delegate_runtime.PI,
                "--provider",
                "openai-codex",
                "--model",
                ASTRA_MODEL,
                "--thinking",
                route["effort"],
                "--mode",
                "json",
                "--no-session",
                "--no-approve",
                "-ne",
                "-ns",
                "-nc",
                "-np",
                "--no-mcp",
                "--no-themes",
                "--tools",
                "bash",
                "-p",
            ]
        else:
            fh = d / "fh"
            fh.mkdir()
            env["FREEHAND_HOME"] = str(fh)
            cfg: dict[str, object] = {
                "status_line": False,
                "shell_environment_policy": {"inherit": "core"},
            }
            if prompt_name == "stock":
                cfg["context_window"] = 272000 if model_spec == "astra" else 131072
                cfg["compaction"] = {
                    "enabled": True,
                    "threshold_tokens": 96000,
                    "reserve_tokens": 16384,
                    "keep_recent_tokens": 20000,
                }
            else:
                template = (routing.ASSETS / (str(prompt_name) + ".md")).read_text()
                routing.require(
                    routing.digest(template) == delegate_runtime.PROMPTS[str(prompt_name)],
                    "Compact system prompt drift",
                )
                pf = d / "system"
                pf.write_text(template.replace("{benchmark_workdir}", "/app"))
                env["FREEHAND_PROMPT_FILE"] = str(pf)

            (fh / "config.json").write_text(json.dumps(cfg))
            if model_spec == "astra":
                tokens, _ = codex_credentials()
                env["FH_ACCT"] = tokens["account_id"]
                env["FH_KEY"] = tokens["access_token"]
                provider_arg = "openai-responses"
                api_base = "https://chatgpt.com/backend-api/codex"
                model_arg = ASTRA_MODEL
            else:
                env["FH_KEY"] = conn[1]
                provider_arg = "openai-chat"
                api_base = conn[0]
                model_arg = route["model"]

            cmd = [
                str(delegate_runtime.FH),
                "-I",
                "-B",
                str(TB_FREEHAND_CLIENT),
                "--provider",
                provider_arg,
                "--api-base",
                api_base,
                "--api-key-env",
                "FH_KEY",
                "--model",
                model_arg,
                "--effort",
                route["effort"],
                "--json",
                "-p",
                "-",
            ]

        timed_out = threading.Event()
        tools = 0
        answer: str | None = None
        pi_msgs: list[dict] = []
        event_lines: list[str] = []
        fh_status: str | None = None

        with (
            (d / "stderr").open("w") as err_fh,
            subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=err_fh,
                env=env,
                cwd=host_cwd,
                text=True,
                start_new_session=True,
            ) as proc,
        ):
            proc_lock = threading.Lock()
            reaped = False
            timer = None
            if timeout is not None:

                def on_timeout():
                    with proc_lock:
                        if reaped:
                            return
                        timed_out.set()
                        delegate_runtime._kill_group(proc)

                timer = threading.Timer(timeout, on_timeout)
                timer.daemon = True
                timer.start()
            try:
                try:
                    assert proc.stdin is not None
                    proc.stdin.write(brief)
                    proc.stdin.close()
                except BrokenPipeError:
                    pass
                assert proc.stdout is not None
                for line in proc.stdout:
                    event_lines.append(line)
                    if timed_out.is_set():
                        break
                    try:
                        ev = json.loads(line)
                    except json.JSONDecodeError:
                        if timed_out.is_set():
                            break
                        continue
                    kind = ev.get("type")
                    if kind in ("tool_execution_start", "tool_start"):
                        tools += 1
                    elif kind == "result":
                        fh_status = ev.get("status")
                        if fh_status == "done":
                            answer = ev.get("summary")
                    elif kind == "message_end" and (ev.get("message") or {}).get("role") == "assistant":
                        msg = ev["message"]
                        pi_msgs.append(msg)
                        if msg.get("stopReason") == "stop":
                            answer = "".join(
                                p.get("text", "") for p in msg.get("content", []) if p.get("type") == "text"
                            )
                with proc_lock:
                    rc = proc.wait()
                    reaped = True
                if timed_out.is_set():
                    _drain_stdout(proc.stdout, event_lines)
            except BaseException:
                with proc_lock:
                    if not reaped:
                        delegate_runtime._kill_group(proc)
                        proc.wait()
                        reaped = True
                raise
            finally:
                if timer is not None:
                    timer.cancel()
                    if timer.is_alive():
                        timer.join()
                err_fh.flush()
                if transcript_dest is not None:
                    _save_trial_transcript(transcript_dest, d, event_lines)

        elapsed = round(time.monotonic() - start, 3)
        stderr_tail = (d / "stderr").read_text()[-600:].strip()
        stats: dict[str, object] = {
            "seconds": elapsed,
            "tools": tools,
            "requests": 0,
            "metered": 0,
            "compactions": count_compactions_from_events(event_lines),
            "input": None,
            "cached": None,
            "output": None,
            "reasoning": None,
            "estimated_usd": None,
            "reported_model": route["model"],
            "system_sha256": None,
        }

        if harness == "pi-minimal":
            stats["requests"] = len(pi_msgs)
            usages = [m.get("usage") for m in pi_msgs if isinstance(m.get("usage"), dict)]
            stats["metered"] = len(usages)
            if pi_msgs:
                stats["reported_model"] = pi_msgs[-1].get("model") or route["model"]
            if usages and len(usages) == len(pi_msgs):
                inp = sum(
                    int(u.get("input", 0)) + int(u.get("cacheRead", 0)) + int(u.get("cacheWrite", 0))
                    for u in usages
                )
                cached = sum(int(u.get("cacheRead", 0)) for u in usages)
                output = sum(int(u.get("output", 0)) for u in usages)
                reasoning = sum(int(u.get("reasoning", 0)) for u in usages)
                stats.update(
                    input=inp,
                    cached=cached,
                    output=output,
                    reasoning=reasoning,
                    estimated_usd=estimate_direct_usd(model_spec, inp, cached, output),
                )
        else:
            trace_dir = d / "fh" / "trace"
            req_files = list(trace_dir.glob("*/requests.jsonl")) if trace_dir.is_dir() else []
            if req_files:
                recs = [json.loads(ln) for ln in req_files[0].read_text().splitlines() if ln.strip()]
                req_recs = [r for r in recs if r.get("kind") == "request"]
                resp_recs = [r for r in recs if r.get("kind") == "response"]
                edit_compactions = sum(
                    1 for r in recs if r.get("kind") == "edit" and r.get("when") == "compaction"
                )
                stats["requests"] = len(req_recs) or len(resp_recs)
                stats["compactions"] = max(int(stats["compactions"] or 0), edit_compactions)
                usages = [r.get("usage") for r in resp_recs if isinstance(r.get("usage"), dict)]
                stats["metered"] = len(usages)
                if usages and len(usages) == stats["requests"]:
                    inp = sum(int(u.get("input_tokens", 0)) for u in usages)
                    cached = sum(
                        int((u.get("input_tokens_details") or {}).get("cached_tokens", 0))
                        for u in usages
                    )
                    output = sum(int(u.get("output_tokens", 0)) for u in usages)
                    reasoning = sum(
                        int((u.get("output_tokens_details") or {}).get("reasoning_tokens", 0))
                        for u in usages
                    )
                    stats.update(
                        input=inp,
                        cached=cached,
                        output=output,
                        reasoning=reasoning,
                        estimated_usd=estimate_direct_usd(model_spec, inp, cached, output),
                    )
                if req_recs and req_recs[0].get("prompt"):
                    stats["system_sha256"] = routing.digest(str(req_recs[0]["prompt"]))

        if timed_out.is_set():
            return None, route, stats, 124, f"timeout after {timeout}s"
        if rc != 0 or not (answer and answer.strip()) or (stats["requests"] or 0) <= 0:
            err_msg = f"Child exit {rc} or missing final answer"
            if stderr_tail:
                err_msg += f": {stderr_tail[-200:]}"
            return answer, route, stats, rc or 1, err_msg
        return answer, route, stats, 0, None


def _make_container_setup(
    container_name: str,
    *,
    compaction: bool = False,
    extra_rule: str | None = None,
):
    """Build setup() drop-in routing Bash into container_name at /app preserving container PATH."""
    podman_bin = "/opt/homebrew/bin/podman"
    real_home = str(Path.home())
    real_tmpdir = os.environ.get("TMPDIR", "/tmp")

    def container_setup(d: Path, root: Path, work: Path, route: dict, base: str, token: str, python=None):
        (d / "home").mkdir(exist_ok=True)
        wrapper = d / "bash"
        exec_args = [
            "/usr/bin/env",
            f"HOME={real_home}",
            f"TMPDIR={real_tmpdir}",
            podman_bin,
            "exec",
            "-i",
            "-w",
            "/app",
            "-e",
            "HOME=/root",
            "-e",
            "TMPDIR=/tmp",
            "-e",
            "DEBIAN_FRONTEND=noninteractive",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            container_name,
            "/bin/bash",
        ]
        wrapper.write_text(
            "#!/bin/bash\nset -e\necho launch >> "
            + shlex.quote(str(d / "launches"))
            + "\nexec "
            + shlex.join(exec_args)
            + ' "$@"\n'
        )
        wrapper.chmod(0o700)

        env = {
            "HOME": str(d / "home"),
            "PATH": str(d) + ":" + delegate_runtime.PATH,
            "SHELL": "/bin/bash",
            "TMPDIR": str(d) + "/",
            "PYTHONDONTWRITEBYTECODE": "1",
            "LC_ALL": "en_US.UTF-8",
        }
        model = route["model"]

        def save(name: str, data: object) -> None:
            (d / name).write_text(json.dumps(data))

        if route["harness"] == "freehand":
            template = (routing.ASSETS / (route["prompt"] + ".md")).read_text()
            routing.require(
                routing.digest(template) == delegate_runtime.PROMPTS[route["prompt"]],
                "Compact system prompt drift",
            )
            if extra_rule:
                routing.require("</rules>" in template, "Missing </rules> anchor in template")
                template = template.replace("</rules>", f"{extra_rule}\n</rules>", 1)
            (d / "system").write_text(template.replace("{benchmark_workdir}", "/app"))
            env.update(FREEHAND_HOME=str(d / "fh"), DELEGATE_TOKEN=token)
            (d / "fh").mkdir(exist_ok=True)
            fh_cfg: dict[str, object] = {
                "provider": "openai-chat",
                "status_line": False,
                "shell_environment_policy": {"inherit": "core"},
            }
            if compaction:
                fh_cfg["context_window"] = 131072 if route["provider"] == routing.PGX else 1048576
                fh_cfg["compaction"] = dict(delegate_runtime.FREEHAND_COMPACTION_CONFIG)
            save("fh/config.json", fh_cfg)
            cmd = [
                str(delegate_runtime.FH),
                "-I",
                "-B",
                str(DELEGATE_SCRIPTS / "freehand_client.py"),
                "--provider",
                "openai-chat",
                "--api-base",
                base,
                "--api-key-env",
                "DELEGATE_TOKEN",
                "--model",
                model,
                "--effort",
                route["effort"],
                "--json",
                "-p",
                "-",
            ]
        else:
            (d / "pi").mkdir(exist_ok=True)
            env.update(PI_CODING_AGENT_DIR=str(d / "pi"), PI_SKIP_VERSION_CHECK="1")
            local = route["provider"] == routing.PGX
            provider = "gb10-deepseek" if local else "bench-fireworks"
            save("pi/settings.json", dict(shellPath=str(wrapper)))
            entry = dict(
                id=model,
                name=model if local else "DeepSeek 1214 Standard",
                reasoning=True,
                input=["text"],
                contextWindow=1048576,
                maxTokens=131072 if local else 384000,
                thinkingLevelMap={route["effort"]: route["effort"]},
                compat=dict(
                    supportsReasoningEffort=True,
                    supportsDeveloperRole=False,
                    supportsStore=False,
                    maxTokensField="max_tokens",
                ),
            )
            save(
                "pi/models.json",
                {
                    "providers": {
                        provider: dict(
                            baseUrl=base,
                            api="openai-completions",
                            apiKey=token,
                            models=[entry],
                        )
                    }
                },
            )
            cmd = [
                delegate_runtime.PI,
                "--provider",
                provider,
                "--model",
                model,
                "--thinking",
                route["effort"],
                "--mode",
                "json",
                "--no-session",
                "--no-approve",
                "-ne",
                "-ns",
                "-nc",
                "-np",
                "--no-mcp",
                "--no-themes",
                "--tools",
                "bash",
                "-p",
            ]
        return cmd, env

    return container_setup


def run_worker_in_container(
    *,
    container_name: str,
    harness: str,
    prompt_name: str | None,
    instruction: str,
    model_spec: str,
    effort: str,
    timeout: int,
    connection_override: tuple[str, str] | None = None,
    transcript_dest: Path | None = None,
    compaction: bool = False,
    extra_rule: str | None = None,
) -> tuple[str | None, dict, dict, int, str | None]:
    if connection_override is None and (model_spec == "astra" or prompt_name == "stock"):
        return _run_direct_in_container(
            container_name=container_name,
            harness=harness,
            prompt_name=prompt_name,
            instruction=instruction,
            model_spec=model_spec,
            effort=effort,
            timeout=timeout,
            transcript_dest=transcript_dest,
        )
    route, conn = resolve_worker_route(
        harness=harness,
        prompt_name=prompt_name,
        model_spec=model_spec,
        effort=effort,
    )
    if connection_override is not None:
        conn = connection_override

    brief = (
        "Your Bash tool executes inside a Linux container whose working directory is `/app`. "
        "Complete the task below autonomously and verify your work before finishing.\n\n"
        f"{instruction}"
    )

    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="tb-hostcwd-") as td:
        host_cwd = Path(td)
        metrics: dict = {}
        setup_fn = _make_container_setup(container_name, compaction=compaction, extra_rule=extra_rule)

        def invoke():
            start = time.monotonic()
            with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="delegate-tb-") as folder:
                d = Path(folder)
                server = None
                tools = 0
                timed_out = threading.Event()
                event_lines: list[str] = []
                try:
                    with delegate_runtime.gateway(route, conn, d, Path("/app")) as server:
                        cmd, env = setup_fn(
                            d,
                            host_cwd,
                            Path("/app"),
                            route,
                            f"http://127.0.0.1:{server.server_port}/v1",
                            server.token,
                            None,
                        )
                        with (
                            (d / "stderr").open("w") as err,
                            subprocess.Popen(
                                cmd,
                                stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE,
                                stderr=err,
                                env=env,
                                cwd=host_cwd,
                                text=True,
                                start_new_session=True,
                            ) as proc,
                        ):
                            proc_lock = threading.Lock()
                            reaped = False
                            timer = None
                            if timeout is not None:

                                def on_timeout():
                                    with proc_lock:
                                        if reaped:
                                            return
                                        timed_out.set()
                                        delegate_runtime._kill_group(proc)
                                    server.abort_upstream()

                                timer = threading.Timer(timeout, on_timeout)
                                timer.daemon = True
                                timer.start()
                            try:
                                try:
                                    assert proc.stdin is not None
                                    proc.stdin.write(brief)
                                    proc.stdin.close()
                                except BrokenPipeError:
                                    pass
                                answer = None
                                assert proc.stdout is not None
                                for line in proc.stdout:
                                    event_lines.append(line)
                                    if timed_out.is_set():
                                        break
                                    try:
                                        event = json.loads(line)
                                    except json.JSONDecodeError:
                                        if timed_out.is_set():
                                            break
                                        raise
                                    kind = event["type"]
                                    if kind in ("tool_execution_start", "tool_start"):
                                        tools += 1
                                    if kind == "result" and event["status"] == "done":
                                        answer = event["summary"]
                                    if (
                                        kind == "message_end"
                                        and event["message"].get("role") == "assistant"
                                    ):
                                        msg = event["message"]
                                        answer = (
                                            "".join(
                                                p["text"]
                                                for p in msg["content"]
                                                if p["type"] == "text"
                                            )
                                            if msg.get("stopReason") == "stop"
                                            else None
                                        )
                                with proc_lock:
                                    rc_inner = proc.wait()
                                    reaped = True
                                if timed_out.is_set():
                                    _drain_stdout(proc.stdout, event_lines)
                            except BaseException:
                                with proc_lock:
                                    if not reaped:
                                        delegate_runtime._kill_group(proc)
                                        proc.wait()
                                        reaped = True
                                server.abort_upstream()
                                try:
                                    if proc.stdin:
                                        proc.stdin.close()
                                except OSError:
                                    pass
                                raise
                            finally:
                                if timer is not None:
                                    timer.cancel()
                                    if timer.is_alive():
                                        timer.join()
                                if timed_out.is_set():
                                    server.abort_upstream()
                    if timed_out.is_set():
                        raise TimeoutError(f"timeout after {timeout}s")
                    routing.require(not server.error, server.error)
                    routing.require(
                        rc_inner == 0 and answer and answer.strip() and server.stats["requests"] > 0,
                        f"Child exit {rc_inner} or missing final answer",
                    )
                    launches = (
                        (d / "launches").read_text().splitlines()
                        if (d / "launches").exists()
                        else []
                    )
                    routing.require(
                        len(launches) + server.web.calls == tools, "Tool launch count mismatch"
                    )
                finally:
                    if server is not None:
                        metrics.update(server.stats)
                        delegate_runtime.summarize(metrics, server, tools, start)
                    metrics["compactions"] = count_compactions_from_events(event_lines)
                    if transcript_dest is not None:
                        _save_trial_transcript(transcript_dest, d, event_lines)
                    if metrics.get("run_id"):
                        telemetry.archive_transcript(metrics["run_id"], d, event_lines)
                return answer, metrics

        try:
            answer, stats = telemetry.execute(
                invoke,
                route,
                "agy",
                benchmark=True,
                metrics=metrics,
                memory_mode="hybrid",
                memory_bytes=0,
            )
            return answer, route, stats, 0, None
        except TimeoutError as exc:
            return None, route, metrics, 124, str(exc)
        except Exception as exc:  # noqa: BLE001
            return None, route, metrics, 1, str(exc)


def calibrate(tasks: dict[str, dict[str, object]], *, verify_timeout: int | None = None) -> int:
    """Verify each task FAILS untouched (reward=0) and PASSES with solution/solve.sh (reward=1)."""
    print(f"Calibrating {len(tasks)} Terminal-Bench 2.1 tasks in Podman ARM64...", flush=True)
    ok_all = True
    for name, task in tasks.items():
        # Base check (no solution)
        c_base = f"tb-cal-base-{secrets.token_hex(4)}"
        try:
            start_container(task, c_base)
            base_v = verify_container(task, c_base, timeout=verify_timeout)
        finally:
            stop_container(c_base)

        # Gold check (copy & execute solution/solve.sh, then verify)
        c_gold = f"tb-cal-gold-{secrets.token_hex(4)}"
        solve_rc = None
        solve_sec = 0.0
        try:
            start_container(task, c_gold)
            t0 = time.monotonic()
            subprocess.run(
                ["podman", "cp", str(task["solve_sh"]), f"{c_gold}:/tmp/solve.sh"],
                check=True,
                capture_output=True,
            )
            sp = subprocess.run(
                [
                    "podman",
                    "exec",
                    "-w",
                    "/app",
                    "-e",
                    "HOME=/root",
                    "-e",
                    "DEBIAN_FRONTEND=noninteractive",
                    c_gold,
                    "/bin/bash",
                    "/tmp/solve.sh",
                ],
                capture_output=True,
                text=True,
                timeout=max(300, int(task["agent_timeout_sec"])),
            )
            solve_rc = sp.returncode
            solve_sec = round(time.monotonic() - t0, 1)
            subprocess.run(
                ["podman", "exec", c_gold, "rm", "-f", "/tmp/solve.sh"],
                capture_output=True,
            )
            gold_v = verify_container(task, c_gold, timeout=verify_timeout)
        finally:
            stop_container(c_gold)

        ok = (base_v["passed"] is False) and (gold_v["passed"] is True)
        if not ok:
            ok_all = False
        tag = "OK" if ok else "FAIL"
        print(
            f"  [{tag:4s}] {name:26s} "
            f"base=rew:{base_v['reward']} ({base_v['verify_seconds']}s) | "
            f"gold=solve_rc:{solve_rc} ({solve_sec}s) rew:{gold_v['reward']} ({gold_v['verify_seconds']}s)",
            flush=True,
        )
        if not ok:
            print("         gold tail:", str(gold_v["output_tail"])[-400:].replace("\n", " | "), flush=True)
    return 0 if ok_all else 1


def make_schedule(tasks: list[str], arms: list[str], repeat: int, seed: int) -> list[tuple[int, str, str]]:
    rng = random.Random(seed)
    plan: list[tuple[int, str, str]] = []
    for r in range(1, repeat + 1):
        rt = list(tasks)
        rng.shuffle(rt)
        for t in rt:
            ra = list(arms)
            rng.shuffle(ra)
            for a in ra:
                plan.append((r, t, a))
    return plan


def run_trial(
    task: dict[str, object],
    trial_dir: Path,
    round_num: int,
    arm_name: str,
    *,
    timeout: int | None,
    verify_timeout: int | None,
    dry_run: bool,
    effort: str,
    model: str,
) -> dict[str, object]:
    task_name = str(task["name"])
    trial_dir.mkdir(parents=True, exist_ok=True)
    arm = ARMS[arm_name]
    eff_timeout = timeout if timeout is not None else int(task["agent_timeout_sec"])
    t0 = time.monotonic()

    if dry_run:
        error = None
        route = None
        try:
            route, conn = resolve_worker_route(
                harness=str(arm["harness"]),
                prompt_name=str(arm["prompt"]) if arm["prompt"] else None,
                model_spec=model,
                effort=effort,
            )
            route["endpoint"] = conn[0]
            rc = 0
        except Exception as exc:  # noqa: BLE001
            rc = 1
            error = str(exc)
        ok = rc == 0 and route is not None and route.get("prompt") == arm["expected_prompt"]
        row = {
            "round": round_num,
            "task": task_name,
            "difficulty": task["difficulty"],
            "category": task["category"],
            "model": model,
            "arm": arm_name,
            "harness": route.get("harness") if route else arm["harness"],
            "prompt_mode": route.get("prompt") if route else arm["expected_prompt"],
            "status": "dry_run_ok" if ok else "dry_run_error",
            "passed": None,
            "reward": None,
            "verify_rc": None,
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
            "wall_seconds": round(time.monotonic() - t0, 2),
            "verify_seconds": None,
            "estimated_usd": None,
            "run_id": None,
            "reported_model": route.get("model") if route else None,
            "system_sha256": None,
            "error": error,
        }
        (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
        return row

    cname = f"tb21-{secrets.token_hex(5)}"
    route: dict | None = None
    stats: dict | None = None
    answer: str | None = None
    rc = 0
    error: str | None = None
    ver: dict[str, object] = {"passed": False, "reward": None, "verify_rc": None, "verify_seconds": None, "output_tail": ""}

    try:
        start_container(task, cname)
        answer, route, stats, rc, error = run_worker_in_container(
            container_name=cname,
            harness=str(arm["harness"]),
            prompt_name=str(arm["prompt"]) if arm["prompt"] else None,
            instruction=str(task["instruction"]),
            model_spec=model,
            effort=effort,
            timeout=eff_timeout,
            transcript_dest=trial_dir / "transcript",
            compaction=bool(arm.get("compaction")),
            extra_rule=str(arm["extra_rule"]) if arm.get("extra_rule") else None,
        )
        ver = verify_container(task, cname, timeout=verify_timeout)
    except Exception as exc:  # noqa: BLE001
        rc = 1
        error = str(exc)
    finally:
        stop_container(cname)

    wall = round(time.monotonic() - t0, 2)
    if route:
        (trial_dir / "route.json").write_text(json.dumps(route, indent=2) + "\n")
    if stats:
        (trial_dir / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    (trial_dir / "answer.md").write_text(answer or "")
    (trial_dir / "verify.json").write_text(json.dumps(ver, indent=2) + "\n")

    status = "completed" if error is None else ("timeout" if "timeout" in error.lower() else "error")
    inp = stats.get("input") if isinstance(stats, dict) else None
    cached = stats.get("cached") if isinstance(stats, dict) else None
    unc = inp - cached if isinstance(inp, int) and isinstance(cached, int) else None
    row = {
        "round": round_num,
        "task": task_name,
        "difficulty": task["difficulty"],
        "category": task["category"],
        "model": model,
        "arm": arm_name,
        "harness": route.get("harness") if route else arm["harness"],
        "prompt_mode": route.get("prompt") if route else arm["expected_prompt"],
        "status": status,
        "passed": bool(ver["passed"]) if status == "completed" else False,
        "reward": ver["reward"],
        "verify_rc": ver["verify_rc"],
        "returncode": rc,
        "tools": stats.get("tools") if isinstance(stats, dict) else None,
        "requests": stats.get("requests") if isinstance(stats, dict) else None,
        "metered": stats.get("metered") if isinstance(stats, dict) else None,
        "compactions": stats.get("compactions", 0) if isinstance(stats, dict) else None,
        "input": inp,
        "cached": cached,
        "uncached_input": unc,
        "output": stats.get("output") if isinstance(stats, dict) else None,
        "reasoning": stats.get("reasoning") if isinstance(stats, dict) else None,
        "seconds": stats.get("seconds") if isinstance(stats, dict) else None,
        "wall_seconds": wall,
        "verify_seconds": ver["verify_seconds"],
        "estimated_usd": stats.get("estimated_usd") if isinstance(stats, dict) else None,
        "run_id": stats.get("run_id") if isinstance(stats, dict) else None,
        "reported_model": stats.get("reported_model") if isinstance(stats, dict) else None,
        "system_sha256": stats.get("system_sha256") if isinstance(stats, dict) else None,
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
    lines = ["\n=== Terminal-Bench 2.1 Benchmark Summary ==="]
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


def resolve_tasks(task_args: list[str]) -> list[str]:
    out: list[str] = []
    for item in task_args:
        if item == "slice8":
            out.extend(SLICE_8)
        elif item == "hard6":
            out.extend(HARD_6)
        else:
            out.append(item)
    seen: set[str] = set()
    return [x for x in out if not (x in seen or seen.add(x))]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tb-repo", type=Path, default=DEFAULT_TB_REPO)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--resume", type=Path)
    ap.add_argument("--tasks", nargs="+", default=["slice8"])
    ap.add_argument("--arms", nargs="+", choices=list(ARMS), default=["pi-minimal", "freehand-compact-both"])
    ap.add_argument("--repeat", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--timeout", type=int, default=900, help="Per-trial agent timeout in seconds")
    ap.add_argument("--verify-timeout", type=int, default=300)
    ap.add_argument("--effort", default="high")
    ap.add_argument("--model", default="fireworks/deepseek-1214")
    ap.add_argument("--build", action="store_true", help="Build missing native ARM64 task images")
    ap.add_argument("--calibrate", action="store_true", help="Run base-FAIL + gold-PASS calibration only")
    ap.add_argument("--live", action="store_true", help="Execute live LLM trials (default is dry-run)")
    args = ap.parse_args(argv)

    if args.jobs < 1 or args.jobs > 4:
        ap.error("--jobs must be between 1 and 4 on Mac")

    task_names = resolve_tasks(args.tasks)
    tasks = {name: load_task(args.tb_repo, name) for name in task_names}
    for task in tasks.values():
        ensure_image_built(task, build_missing=args.build)

    if args.calibrate:
        return calibrate(tasks, verify_timeout=args.verify_timeout)

    if args.resume:
        run_dir = args.resume.resolve()
    else:
        run_dir = (
            args.out.resolve()
            if args.out
            else Path(tempfile.mkdtemp(dir="/private/tmp", prefix="tbench-harness-"))
        )
        run_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = run_dir / "manifest.json"
    if not (args.resume and manifest_path.is_file()):
        tb_sha = subprocess.check_output(
            ["git", "-C", str(args.tb_repo), "rev-parse", "HEAD"], text=True
        ).strip()
        manifest = {
            "tb_repo": str(args.tb_repo),
            "tb_commit": tb_sha,
            "tasks": task_names,
            "arms": args.arms,
            "repeat": args.repeat,
            "seed": args.seed,
            "model": args.model,
            "effort": args.effort,
            "timeout": args.timeout,
            "verify_timeout": args.verify_timeout,
            "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16],
        }
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    plan = make_schedule(task_names, args.arms, args.repeat, args.seed)
    print(f"RUN_DIR={run_dir}", flush=True)
    print(
        f"Schedule: {len(plan)} trials ({len(task_names)} tasks x {len(args.arms)} arms x {args.repeat} rounds), "
        f"jobs={args.jobs}, mode={'live' if args.live else 'dry-run'}",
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
            tasks[t],
            tdir,
            r,
            a,
            timeout=args.timeout,
            verify_timeout=args.verify_timeout,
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
                done += 1
                results.sort(
                    key=lambda x: (
                        x["round"],
                        task_names.index(str(x["task"])),
                        args.arms.index(str(x["arm"])),
                    )
                )
                write_csv(run_dir / "results.csv", results)
                (run_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n")
            print(
                f"[{done:2d}/{total}] r{row['round']} {row['task']:26s} {row['arm']:22s} "
                f"status={row['status']:10s} pass={str(row['passed']):5s} rew={str(row['reward']):>4s} "
                f"tools={str(row['tools']):>3s} req={str(row['requests']):>2s} "
                f"in={str(row['input']):>8s} out={str(row['output']):>6s} "
                f"sec={str(row['seconds'] or row['wall_seconds']):>6s} "
                f"usd={row['estimated_usd'] if row['estimated_usd'] is not None else '-'}",
                flush=True,
            )

    if args.live:
        print(format_summary(results, args.arms), flush=True)
    return 1 if any(r["status"] not in ("completed", "dry_run_ok") for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
