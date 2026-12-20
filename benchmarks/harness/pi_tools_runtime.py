"""Run native Pi with full built-in tools through the delegate Fireworks relay & sandbox.

Reuses skills/delegate/scripts/{routing,runtime,telemetry} so model routing,
sandboxed Bash, Fireworks metering, and USD cost calculation match `delegate`
byte-for-byte, while allowing multi-tool Pi arms (`read,grep,find,ls,bash` for
reviewers and `read,bash,edit,write` for workers) and recording per-tool counts.
"""

from __future__ import annotations

from contextlib import contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import shlex
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

DELEGATE_SCRIPTS = Path(__file__).resolve().parents[2] / "skills/delegate/scripts"
if str(DELEGATE_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(DELEGATE_SCRIPTS))

import delegate as delegate_cli
import routing
import runtime as delegate_runtime
import telemetry


class MultiToolRelay(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        srv = self.server
        if (
            self.path != "/v1/chat/completions"
            or self.headers.get("Authorization") != "Bearer " + srv.token
        ):
            self.send_error(403)
            return
        started = False
        conn = None
        try:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            data = json.loads(body)
            route = srv.route
            routing.require(
                data["model"] == route["model"]
                and data.get("reasoning_effort") == route["effort"]
                and data.get("stream") is True,
                "Unexpected model, effort or protocol",
            )
            sent_tools = sorted(t["function"]["name"] for t in data.get("tools", []))
            routing.require(
                sent_tools == sorted(srv.allowed_tools),
                f"Unexpected tool set: {sent_tools} != {sorted(srv.allowed_tools)}",
            )
            system = data["messages"][0]
            routing.require(system["role"] == "system", "Missing system prompt")
            srv.stats["system_sha256"] = routing.digest(
                system["content"].replace(str(srv.work), "{benchmark_workdir}")
            )
            url, key = srv.connection
            u = urlsplit(url)
            if u.scheme == "https":
                conn = http.client.HTTPSConnection(
                    u.hostname,
                    u.port,
                    context=ssl.create_default_context(cafile="/etc/ssl/cert.pem"),
                )
            else:
                conn = http.client.HTTPConnection(u.hostname, u.port)
            with srv.lock:
                srv.stats["requests"] += 1
            conn.request(
                "POST",
                u.path + "/chat/completions",
                body,
                {"Content-Type": "application/json", "Authorization": "Bearer " + key},
            )
            response = conn.getresponse()
            routing.require(response.status == 200, f"Provider HTTP {response.status}")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            started = True
            usage = None
            done = False
            reported = False
            for line in response:
                if line.startswith(b"data:"):
                    packet = line[5:].strip()
                    if packet == b"[DONE]":
                        done = True
                    elif packet:
                        obj = json.loads(packet)
                        routing.require(not obj.get("error"), "Provider stream error")
                        if obj.get("model"):
                            routing.require(
                                obj["model"] == route["model"],
                                "Provider returned a different model",
                            )
                            srv.stats["reported_model"] = obj["model"]
                            reported = True
                        if obj.get("usage"):
                            usage = obj["usage"]
                self.wfile.write(line)
                self.wfile.flush()
                if done:
                    break
            routing.require(done and reported, "Incomplete stream or missing model identity")
            if usage:
                with srv.lock:
                    srv.usages.append(usage)
        except Exception as exc:
            with srv.lock:
                if srv.error is None:
                    srv.error = (
                        str(exc) if type(exc) is ValueError else f"{type(exc).__name__}: {exc}"
                    )
            if not started:
                self.send_error(400)
        finally:
            if conn:
                conn.close()


@contextmanager
def gateway(route, connection, d, work, allowed_tools):
    with ThreadingHTTPServer(("127.0.0.1", 0), MultiToolRelay) as srv:
        srv.daemon_threads = False
        srv.route, srv.connection, srv.folder, srv.work = route, connection, d, work
        srv.allowed_tools = list(allowed_tools)
        srv.stats, srv.usages, srv.error = {"requests": 0}, [], None
        srv.lock = threading.Lock()
        srv.token = secrets.token_hex(32)
        thread = threading.Thread(target=srv.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield srv
        finally:
            srv.shutdown()
            thread.join()


def setup_pi(
    d: Path,
    root: Path,
    work: Path,
    route: dict,
    base: str,
    token: str,
    tools: list[str],
    append_system_prompt: str | None = None,
):
    tmp = d / "scratch"
    tmp.mkdir()
    (d / "home").mkdir()
    sb = d / "policy.sb"
    sb.write_text(delegate_runtime.profile(root, work, tmp, route["role"]))
    shell = {
        "HOME": str(tmp),
        "PATH": delegate_runtime.PATH,
        "SHELL": "/bin/bash",
        "TMPDIR": str(tmp) + "/",
        "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "LC_ALL": "en_US.UTF-8",
    }
    wrapper = d / "bash"
    execargs = [
        "/usr/bin/env",
        "-i",
        *[f"{k}={v}" for k, v in shell.items()],
        "/usr/bin/sandbox-exec",
        "-f",
        str(sb),
        "/bin/bash",
    ]
    wrapper.write_text(
        "#!/bin/bash\nset -e\necho launch >> "
        + shlex.quote(str(d / "launches"))
        + "\nexec "
        + shlex.join(execargs)
        + ' "$@"\n'
    )
    wrapper.chmod(0o700)
    env = dict(shell, HOME=str(d / "home"), PATH=str(d) + ":" + delegate_runtime.PATH)
    (d / "pi").mkdir()
    env.update(PI_CODING_AGENT_DIR=str(d / "pi"), PI_SKIP_VERSION_CHECK="1")
    provider = "bench-fireworks"
    model = route["model"]
    (d / "pi/settings.json").write_text(json.dumps(dict(shellPath=str(wrapper))))
    entry = dict(
        id=model,
        name="DeepSeek 1214 Standard",
        reasoning=True,
        input=["text"],
        contextWindow=1048576,
        maxTokens=384000,
        thinkingLevelMap={route["effort"]: route["effort"]},
        compat=dict(
            supportsReasoningEffort=True,
            supportsDeveloperRole=False,
            supportsStore=False,
            maxTokensField="max_tokens",
        ),
    )
    (d / "pi/models.json").write_text(
        json.dumps(
            {
                "providers": {
                    provider: dict(
                        baseUrl=base,
                        api="openai-completions",
                        apiKey=token,
                        models=[entry],
                    )
                }
            }
        )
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
        *(["--append-system-prompt", append_system_prompt] if append_system_prompt else []),
        "--tools",
        ",".join(tools),
        "-p",
    ]
    return cmd, env


def resolve_route(role: str, effort: str = "high", model_spec: str = "fireworks/deepseek-1214"):
    if model_spec in routing.IDS:
        provider, model = routing.IDS[model_spec]
    else:
        provider, model = model_spec.split("/", 1)
    route = dict(
        role=role,
        harness="pi-tools",
        prompt="native",
        provider=provider,
        model=model,
        effort=effort,
        matched=[],
        web="offline",
    )
    registry = json.loads((Path.home() / ".pi/agent/models.json").read_text())
    info = dict(parent_harness="codex", parent_provider="codex", parent_model=None)
    connection = routing.connection(route, info, registry)
    return route, connection


def format_task(role: str, brief: str) -> str:
    scope = delegate_cli.task_scope(role, "native")
    return (
        f"{scope} Use /bin/bash for shell commands. Work inside the repository. "
        f"Use $TMPDIR for scratch. No network, commits, delegation or access to secrets.\n\n{brief}"
    ).strip()


def run_pi_tools(
    *,
    role: str,
    root: Path,
    work: Path,
    brief: str,
    tools: list[str],
    effort: str = "high",
    model_spec: str = "fireworks/deepseek-1214",
    timeout: int = 720,
    connection_override: tuple[str, str] | None = None,
    append_system_prompt: str | None = None,
) -> tuple[str | None, dict, dict]:
    """Run native Pi with specified built-in tools; returns (answer, route, stats)."""
    if connection_override is not None:
        provider, model = (
            routing.IDS[model_spec]
            if model_spec in routing.IDS
            else model_spec.split("/", 1)
        )
        route = dict(
            role=role,
            harness="pi-tools",
            prompt="native",
            provider=provider,
            model=model,
            effort=effort,
            matched=[],
            web="offline",
            tools_enabled=list(tools),
        )
        connection = connection_override
    else:
        route, connection = resolve_route(role, effort=effort, model_spec=model_spec)
        route["tools_enabled"] = list(tools)

    task = format_task(role, brief)
    start = time.monotonic()
    stats: dict[str, object] = {}
    tool_counts: dict[str, int] = {}
    total_tools = 0
    answer = None
    error = None
    rc = None

    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="pi-tools-") as folder:
        d = Path(folder)
        server = None
        try:
            with gateway(route, connection, d, work, tools) as server:
                cmd, env = setup_pi(
                    d,
                    root,
                    work,
                    route,
                    f"http://127.0.0.1:{server.server_port}/v1",
                    server.token,
                    tools,
                    append_system_prompt=append_system_prompt,
                )
                with (
                    (d / "stderr").open("w") as err,
                    subprocess.Popen(
                        cmd,
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=err,
                        env=env,
                        cwd=work,
                        text=True,
                    ) as proc,
                ):
                    assert proc.stdin is not None and proc.stdout is not None
                    proc.stdin.write(task)
                    proc.stdin.close()
                    timed_out = False

                    def kill_on_timeout():
                        nonlocal timed_out
                        timed_out = True
                        try:
                            proc.kill()
                        except OSError:
                            pass

                    timer = threading.Timer(timeout, kill_on_timeout)
                    timer.start()
                    try:
                        for line in proc.stdout:
                            line = line.strip()
                            if not line.startswith("{"):
                                continue
                            try:
                                event = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            kind = event.get("type")
                            if kind == "tool_execution_start":
                                total_tools += 1
                                tname = str(event.get("toolName") or event.get("name") or "unknown")
                                tool_counts[tname] = tool_counts.get(tname, 0) + 1
                            elif (
                                kind == "message_end"
                                and isinstance(event.get("message"), dict)
                                and event["message"].get("role") == "assistant"
                            ):
                                msg = event["message"]
                                answer = (
                                    "".join(
                                        p["text"]
                                        for p in msg.get("content", [])
                                        if p.get("type") == "text"
                                    )
                                    if msg.get("stopReason") == "stop"
                                    else None
                                )
                        rc = proc.wait()
                    finally:
                        timer.cancel()
                    if timed_out:
                        error = f"timeout after {timeout}s"
            if error is None and server.error:
                error = server.error
            if error is None and (rc != 0 or not answer or not answer.strip() or server.stats["requests"] == 0):
                stderr_tail = (d / "stderr").read_text(errors="replace").strip()[-300:]
                error = f"Child exit {rc} or missing final answer" + (
                    f": {stderr_tail}" if stderr_tail else ""
                )
        finally:
            if server is not None:
                stats.update(server.stats)
                stats["seconds"] = round(time.monotonic() - start, 3)
                stats["tools"] = total_tools
                stats["tool_counts"] = tool_counts
                stats["metered"] = len(server.usages)
                for field, section, name in [
                    ("input", None, "prompt_tokens"),
                    ("output", None, "completion_tokens"),
                    ("cached", "prompt_tokens_details", "cached_tokens"),
                    ("reasoning", "completion_tokens_details", "reasoning_tokens"),
                ]:
                    vals = [
                        (u.get(section) or {}).get(name) if section else u.get(name)
                        for u in server.usages
                    ]
                    stats[field] = (
                        sum(vals)
                        if vals
                        and len(vals) == stats["requests"]
                        and all(type(v) is int and v >= 0 for v in vals)
                        else None
                    )
                stats["estimated_usd"] = telemetry.estimate(route, stats)
                stats["run_id"] = secrets.token_hex(12)
                stats["returncode"] = rc
                if error:
                    stats["error"] = error
    return answer, route, stats
