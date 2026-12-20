"""Run delegate's Pi-minimal or FreeHand worker with Bash executing inside an offline Podman container.

Reuses skills/delegate/scripts/{routing,runtime,telemetry} so model routing, Fireworks
loopback relay, system-prompt digest checks, timeout process-group teardown, and USD
metering match `delegate` byte-for-byte, while redirecting Bash tool invocations via
`podman exec -i -w /testbed` into a per-trial `--network=none` SWE-bench ARM64 container.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import tempfile
import threading
import time

DELEGATE_SCRIPTS = Path(__file__).resolve().parents[2] / "skills/delegate/scripts"
if str(DELEGATE_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(DELEGATE_SCRIPTS))

import routing  # noqa: E402
import runtime as delegate_runtime  # noqa: E402
import telemetry  # noqa: E402

CONTAINER_PATH = (
    "/opt/miniconda3/envs/testbed/bin:"
    "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
)


def historical_checkout(commit: str) -> str:
    """Rebuild the exact tracked tree without retaining the donor's Git objects."""
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Expected full base commit")
    return f"""cd /testbed
git checkout -q -f --detach {commit}
test "$(git rev-parse HEAD)" = {commit}
git diff --exit-code --quiet HEAD
find . -type f -name '*.pyc' -delete
expected=$(git rev-parse 'HEAD^{{tree}}')
tracked=$(mktemp)
git ls-files -z > "$tracked"
rm -rf .git
git init -q
git update-index --add -z --stdin < "$tracked"
rm "$tracked"
test "$(git write-tree)" = "$expected"
git -c user.email=bench@local -c user.name=bench commit -q -m base
"""


def start_trial_container(
    image: str, name: str, *, cpus: str = "2", memory: str = "4g",
    base_commit: str | None = None,
) -> str:
    """Start a detached offline container and squash /testbed/.git to a single base commit."""
    # Keep ignored fixtures that were committed in the original repository.
    if base_commit is not None:
        init_script = "set -e\n" + historical_checkout(base_commit)
    else:
        init_script = (
            "set -e\n"
            "cd /testbed\n"
            "rm -rf .git\n"
            "git init -q\n"
            "git config user.email bench@local\n"
            "git config user.name bench\n"
            "git add -A\n"
            "git commit -q -m base\n"
        )
    subprocess.run(
        [
            "podman",
            "run",
            "-d",
            "--rm",
            "--network=none",
            *(["--pull=never"] if base_commit is not None else []),
            "--cpus",
            cpus,
            "--memory",
            memory,
            "--name",
            name,
            image,
            "sleep",
            "infinity",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    try:
        subprocess.run(
            ["podman", "exec", "-i", name, "/bin/bash", "-c", init_script],
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception:
        stop_trial_container(name)
        raise
    return name


def stop_trial_container(name: str) -> None:
    """Force-remove a trial container (idempotent, never raises on timeout)."""
    try:
        subprocess.run(
            ["podman", "rm", "-f", "-t", "0", name],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (subprocess.TimeoutExpired, OSError):
        try:
            subprocess.run(["podman", "kill", name], capture_output=True, text=True, timeout=20)
            subprocess.run(["podman", "rm", "-f", "-t", "0", name], capture_output=True, text=True, timeout=30)
        except (subprocess.TimeoutExpired, OSError):
            pass


def extract_container_patch(
    name: str, forbidden_test_files: list[str], is_test_path_fn
) -> tuple[str, list[str], bool]:
    """Extract unified git diff from /testbed inside a running trial container."""
    status = subprocess.check_output(
        ["podman", "exec", "-w", "/testbed", name, "git", "status", "--porcelain"],
        text=True,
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
        if code == "??" and not is_test_path_fn(path):
            untracked_src.append(path)
    if untracked_src:
        subprocess.run(
            ["podman", "exec", "-w", "/testbed", name, "git", "add", "-N", "--", *untracked_src],
            check=True,
            capture_output=True,
            text=True,
        )
    tests_modified = any(p in forbidden_test_files or is_test_path_fn(p) for p in changed)
    exclude_specs = [f":(exclude){p}" for p in forbidden_test_files]
    exclude_specs.extend([":(exclude)tests/*", ":(exclude)testing/*", ":(exclude)test/*"])
    patch_text = subprocess.check_output(
        ["podman", "exec", "-w", "/testbed", name, "git", "diff", "HEAD", "--", ".", *exclude_specs],
        text=True,
    )
    return patch_text, sorted(set(changed)), tests_modified


def resolve_worker_route(
    *,
    harness: str,
    prompt_name: str | None,
    model_spec: str,
    effort: str,
) -> tuple[dict, tuple[str, str]]:
    """Resolve delegate route and provider connection identically to `delegate worker`."""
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


def _make_container_setup(container_name: str, host_cwd: Path, *, compaction: bool = False):
    """Build a setup() drop-in that routes Bash into container_name at /testbed."""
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
            "/testbed",
            container_name,
            "/usr/bin/env",
            "HOME=/root",
            "TMPDIR=/tmp",
            f"PATH={CONTAINER_PATH}",
            "CONDA_DEFAULT_ENV=testbed",
            "PYTHONDONTWRITEBYTECODE=1",
            "GIT_OPTIONAL_LOCKS=0",
            "LC_ALL=C.UTF-8",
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
            (d / "system").write_text(template.replace("{benchmark_workdir}", "/testbed"))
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


def run_container_worker(
    *,
    container_name: str,
    harness: str,
    prompt_name: str | None,
    brief: str,
    model_spec: str = "fireworks/deepseek-1214",
    effort: str = "high",
    timeout: int = 900,
    connection_override: tuple[str, str] | None = None,
    compaction: bool = False,
) -> tuple[str | None, dict, dict, int, str | None]:
    """Run Pi-minimal or FreeHand with Bash executing inside container_name at /testbed."""
    route, conn = resolve_worker_route(
        harness=harness,
        prompt_name=prompt_name,
        model_spec=model_spec,
        effort=effort,
    )
    if connection_override is not None:
        conn = connection_override

    scope = "Implement the scoped change and run a focused check. Report changed paths and verification."
    task = (
        f"{scope} Use /bin/bash. Work inside /testbed. Use /tmp for scratch. "
        f"No network, commits, delegation or access to secrets.\n\n{brief}"
    )

    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="swe-hostcwd-") as td:
        host_cwd = Path(td)
        metrics: dict = {}
        setup_fn = _make_container_setup(container_name, host_cwd, compaction=compaction)

        def invoke():
            return _run_with_container_setup(
                route=route,
                connection=conn,
                host_cwd=host_cwd,
                setup_fn=setup_fn,
                task=task,
                metrics=metrics,
                timeout=timeout,
            )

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


def _run_with_container_setup(
    *,
    route: dict,
    connection: tuple[str, str],
    host_cwd: Path,
    setup_fn,
    task: str,
    metrics: dict,
    timeout: int,
):
    """Thread-safe container runner mirroring delegate_runtime.run without global monkeypatching."""
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="delegate-ctr-") as folder:
        d = Path(folder)
        server = None
        tools = 0
        timed_out = threading.Event()
        event_lines: list[str] = []
        try:
            with delegate_runtime.gateway(route, connection, d, Path("/testbed")) as server:
                cmd, env = setup_fn(
                    d,
                    host_cwd,
                    Path("/testbed"),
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
                            proc.stdin.write(task)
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
                rc == 0 and answer and answer.strip() and server.stats["requests"] > 0,
                f"Child exit {rc} or missing final answer",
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
                delegate_runtime.summarize(
                    metrics,
                    server,
                    tools,
                    start,
                    compactions=delegate_runtime.count_compactions(event_lines),
                )
            if metrics.get("run_id"):
                telemetry.archive_transcript(metrics["run_id"], d, event_lines)
        return answer, metrics


def make_container_name(prefix: str = "swe-trial") -> str:
    return f"{prefix}-{secrets.token_hex(6)}"
