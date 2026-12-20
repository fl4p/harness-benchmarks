"""Mac only. Count startup payloads locally, never save request bodies or headers.

Run from the target repository with uv run --no-project --with tiktoken==0.14.0 --with pyyaml.
"""

import argparse
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading

GUIDES = {
    "pi": ".pi/agent/AGENTS.md",
    "claude": ".claude/CLAUDE.md",
    "codex": ".codex/AGENTS.md",
}
MARKER = "STARTUP_PROBE_e732d107"
CLIENTS = [*GUIDES, "freehand", "worker", "reviewer"]


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def blocks(content):
    if content is None:
        return []
    if isinstance(content, dict):
        content = [content]
    if isinstance(content, str):
        return [content]
    return [
        b
        if isinstance(b, str)
        else b["text"]
        if isinstance(b, dict) and isinstance(b.get("text"), str)
        else compact(b)
        for b in content
    ]


def measure(client, request, count):
    # Text fragments plus compact schemas in client order. No chat template.
    parts = blocks(request.get("instructions", "")) + blocks(request.get("system", ""))
    messages = request.get("messages") or request.get("input") or []
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    for m in messages:
        parts.extend(blocks(m["content"]) if "content" in m else [compact(m)])
    if sum(s.count(MARKER) for s in parts) != 1:
        raise ValueError("expected exactly one user marker")
    i = next(i for i, s in enumerate(parts) if MARKER in s)
    left, right = parts[i].split(MARKER)
    before = "\n".join(filter(None, [*parts[:i], left]))
    after = "\n".join(filter(None, [right, *parts[i + 1 :]]))
    tools = request.get("tools") or []
    guide = (
        (Path.home() / GUIDES[client]).read_text().strip() if client in GUIDES else ""
    )
    alltext = before + after
    if guide and (not guide.strip() or guide.splitlines()[0] not in alltext):
        raise ValueError(f"{client} global guide heading missing from request")
    tool_tokens = count(compact(tools)) if tools else 0
    return dict(
        overhead=count(before) + tool_tokens + count(after),
        client=client,
        model=request.get("model"),
        text=count(before),
        tools=tool_tokens,
        prefix=count(before) + tool_tokens,
        after=count(after),
        tool_count=len(tools),
        guide_tokens=count(guide),
        guide_copies=alltext.count(guide) if guide else 0,
        inline_tools="functions.exec" in alltext and "apply_patch" in alltext,
        skills=any(
            k in alltext.lower()
            for k in (
                "available skills",
                "<skills",
                "<available_skills",
                "following skills",
            )
        ),
        memory_marker=any(
            k in alltext.lower()
            for k in ("memory.md", "memory_summary", "auto memory", "memory index")
        ),
        delegation="Delegated implementation and code review" in alltext,
    )


def launch(client, d, addr):
    env = {**os.environ, "NO_PROXY": "127.0.0.1,localhost"}
    if client in GUIDES:
        path = Path.home() / GUIDES[client]
        if not path.read_text().strip():
            raise ValueError(f"empty guide: {path}")
        for variable in ("CODEX_HOME", "PI_CODING_AGENT_DIR"):
            env.pop(variable, None)
    if client == "codex":
        cfg = dict(
            name="Probe",
            base_url=addr + "/v1",
            wire_api="responses",
            requires_openai_auth=False,
            supports_websockets=False,
        )
        return [
            "codex",
            "exec",
            "--ephemeral",
            "-c",
            'model_provider="probe"',
            *[
                v
                for k, x in cfg.items()
                for v in ("-c", "model_providers.probe." + k + "=" + json.dumps(x))
            ],
            MARKER,
        ], env
    if client == "pi":
        ext = d / "probe.ts"
        ext.write_text(
            'export default (pi:any)=>{ pi.on("before_provider_request", async (e:any)=>{'
            'await fetch("'
            + addr
            + '/pi",{method:"POST",body:JSON.stringify(e.payload)});process.exit(0)})}'
        )
        settings = json.loads((Path.home() / ".pi/agent/settings.json").read_text())
        return [
            "pi",
            "--provider",
            settings["defaultProvider"],
            "--model",
            settings["defaultModel"],
            "--no-session",
            "-e",
            str(ext),
            "--api-key",
            "dummy",
            "-p",
            MARKER,
        ], env
    if client == "claude":
        # sandbox-exec blocks ps, so cc-inbox watch cannot recognize -p.
        # Keep this synthetic session out of the real messaging inbox.
        (d / "closed-inbox").touch()
        env.update(
            CC_INBOX_DIR=str(d / "closed-inbox"),
            ANTHROPIC_BASE_URL=addr,
            ANTHROPIC_API_KEY="dummy",
            ANTHROPIC_AUTH_TOKEN="dummy",
            CLAUDE_PROFILES_ROUTE="off",
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        )
        env.pop("CLAUDE_CONFIG_DIR", None)
        return [
            "claude",
            "-p",
            MARKER,
            "--settings",
            json.dumps(
                {
                    "env": {
                        "ANTHROPIC_BASE_URL": addr,
                        "ANTHROPIC_AUTH_TOKEN": "dummy",
                        "CLAUDE_CODE_MAX_RETRIES": "0",
                    }
                }
            ),
            "--no-session-persistence",
            "--max-turns",
            "1",
        ], env
    if client == "freehand":
        # Stock prompt. Isolate session storage, keep installed model selection.
        model = json.loads((Path.home() / ".freehand/config.json").read_text())["model"]
        env.update(FREEHAND_HOME=str(d / "fh"), PROBE_TOKEN="dummy")
        return [
            "freehand",
            "--provider",
            "anthropic",
            "--api-base",
            addr,
            "--api-key-env",
            "PROBE_TOKEN",
            "--model",
            model,
            "-p",
            MARKER,
        ], env
    sys.path.insert(
        0, str(Path(__file__).resolve().parents[2] / "skills/delegate/scripts")
    )
    import runtime
    from routing import STANDARD

    route = dict(
        role=client,
        harness="pi" if client == "reviewer" else "freehand",
        prompt="compact-both",
        web="offline" if client == "reviewer" else "docs",
        model=STANDARD,
        provider="fireworks",
        effort="high",
    )
    cwd = Path.cwd()
    return runtime.setup(d, cwd, cwd, route, addr + "/v1", "dummy")


def capture(client, count):
    result = []
    errors = []
    ready = threading.Event()

    class Sink(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if client == "codex" and "/models" in self.path:
                models = json.loads(
                    (Path.home() / ".codex/models_cache.json").read_text()
                )["models"]
                body = compact({"models": models}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404)

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            if MARKER.encode() not in raw or "count_tokens" in self.path:
                self.send_error(404)
                return
            req = json.loads(raw)
            if not any(k in req for k in ("messages", "input")):
                self.send_error(400)
                return
            try:
                result.append(measure(client, req, count))
            except Exception as exc:
                errors.append(exc)
            ready.set()
            self.send_error(400)

    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Sink) as server,
        tempfile.TemporaryDirectory(dir="/private/tmp") as tmp,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_port
        cmd, env = launch(client, Path(tmp), f"http://127.0.0.1:{port}")
        profile = f'(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:{port}"))'
        try:
            with subprocess.Popen(
                ["/usr/bin/sandbox-exec", "-p", profile, *cmd],
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            ) as proc:
                try:
                    if client in ("worker", "reviewer"):
                        proc.stdin.write(MARKER.encode())
                    proc.stdin.close()
                    for _ in range(600):
                        if ready.wait(0.1) or proc.poll() is not None:
                            break
                finally:
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                        proc.wait(3)
                    except ProcessLookupError:
                        pass
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
        finally:
            server.shutdown()
    if errors:
        raise RuntimeError(f"Unable to measure {client} request") from errors[0]
    if not result:
        raise RuntimeError(f"No {client} request reached the local probe")
    return result[0]


if __name__ == "__main__":
    import tiktoken

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clients", nargs="*", default=CLIENTS)
    args = parser.parse_args()
    enc = tiktoken.get_encoding("o200k_base")
    for name in args.clients:
        if name not in CLIENTS:
            parser.error("unknown client")
        print(
            json.dumps(capture(name, lambda s: len(enc.encode_ordinary(s)))), flush=True
        )
