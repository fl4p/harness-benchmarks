"""Loopback-only Chat Completions relay. Keep provider credentials outside both workers."""

from contextlib import contextmanager
import http.server
import json
import os
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.request

from history_fixtures import digest
from history_run import STANDARD
from paired_export import check

MODEL = STANDARD["direct"]
URL = "https://api.fireworks.ai/inference/v1/chat/completions"
TLS = ssl.create_default_context(cafile="/etc/ssl/cert.pem")
CUTOFF = '[harness] the model response was cut off: {"reason": "length"}'


def forward(raw, project):
    req = urllib.request.Request(
        URL,
        data=raw,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ["FIREWORKS_API_KEY"],
            "Fireworks-Annotations": "project=" + project,
        },
    )
    return urllib.request.urlopen(req, context=TLS)


def verify(body, prompts, notices=0):
    check(
        body["model"] == MODEL and body.get("reasoning_effort") == "high",
        "route or effort",
    )
    check(
        body.get("thinking", {}).get("type", "enabled") == "enabled",
        "thinking disabled",
    )
    check(body["stream"] is True, "streaming")
    check([t["function"]["name"] for t in body["tools"]] == ["bash"], "tool list")
    users = []
    for msg in body["messages"]:
        if msg["role"] == "user":
            content = msg["content"]
            users.append(
                content
                if isinstance(content, str)
                else "".join(x["text"] for x in content if x["type"] == "text")
            )
    if users and users[0].startswith("<context>\n<environment>\n"):
        prefix, sep, rest = users[0].partition("</environment>\n</context>\n\n")
        check(
            sep
            and all(
                line.startswith(("cwd:", "os:", "shell:", "date:"))
                for line in prefix.splitlines()[2:]
            ),
            "unexpected environment",
        )
        users[0] = rest.removesuffix("\n")
    # FreeHand inserts this exact internal notice after a truncated response.
    check(users.count(CUTOFF) <= notices, "unexpected continuation")
    users = [user for user in users if user != CUTOFF]
    check(users == prompts, "prompt mismatch")
    return [digest(t.encode()) for t in users]


def append(path, record):
    with path.open("a") as f:
        print(json.dumps(record), file=f)


class Relay(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        token = self.headers.get("Authorization", "").removeprefix("Bearer ")
        route = self.server.routes.get(token)
        if not route or self.path != "/v1/chat/completions":
            self.send_error(403)
            return
        dest, prompts = route
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        body = json.loads(raw)
        start = time.monotonic()
        entry = dict(
            t=start,
            model=body["model"],
            effort=body.get("reasoning_effort"),
            thinking=body.get("thinking"),
            request_hash=digest(raw),
        )
        try:
            entry["prompts"] = verify(body, prompts, self.server.cutoffs.get(token, 0))
        except Exception as exc:
            entry.update(
                error=str(exc),
                tools=[t["function"]["name"] for t in body.get("tools", [])],
            )
            append(dest, entry)
            self.send_error(400)
            return
        sent = False
        try:
            with self.server.send_request(raw, self.server.project) as resp:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                sent = True
                for line in resp:
                    if line.startswith(b"data:") and line[5:].strip() != b"[DONE]":
                        packet = json.loads(line[5:])
                        if packet.get("usage"):
                            entry["usage"] = packet["usage"]
                        if packet.get("model"):
                            entry["returned_model"] = packet["model"]
                        for choice in packet.get("choices") or []:
                            delta = choice.get("delta") or {}
                            if any(
                                delta.get(k)
                                for k in (
                                    "reasoning",
                                    "reasoning_content",
                                    "content",
                                    "tool_calls",
                                )
                            ):
                                entry.setdefault("first_s", time.monotonic() - start)
                            if choice.get("finish_reason"):
                                entry["finish"] = choice["finish_reason"]
                                if entry["finish"] == "length":
                                    counts = self.server.cutoffs
                                    counts[token] = counts.get(token, 0) + 1
                    if line.startswith(b"data:") and line[5:].strip() == b"[DONE]":
                        entry["done"] = True
                    self.wfile.write(line)
                    self.wfile.flush()
        except Exception as exc:
            entry.update(error=type(exc).__name__, status=getattr(exc, "code", 502))
            if not sent:
                self.send_error(entry["status"])
        finally:
            entry["duration_s"] = time.monotonic() - start
            append(dest, entry)


class Local(http.server.ThreadingHTTPServer):
    request_queue_size = 64
    daemon_threads = False


@contextmanager
def gateway(project, transport=forward):
    with Local(("127.0.0.1", 0), Relay) as server:
        server.send_request = transport
        server.project = project
        server.routes = {}
        server.cutoffs = {}
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def register(server):
    return "http://127.0.0.1:%s/v1" % server.server_port, secrets.token_hex(32)
