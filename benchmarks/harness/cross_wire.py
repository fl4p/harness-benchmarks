"""Benchmark-only outbound normalization. The delegate relay meters the response."""

from contextlib import contextmanager
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import ssl
import threading
from urllib.parse import urlsplit

from four_run import MODEL, rt

PROMPTS = {
    "pi": Path(__file__).with_name("cross_pi.txt").read_text(),
    "compact": (rt.routing.ASSETS / "compact-both.md")
    .read_text()
    .replace("{benchmark_workdir}", "/testbed"),
}
TOOLS = [
    dict(
        type="function",
        function=dict(
            name="bash",
            description="Execute a Bash command in /testbed and return its output.",
            parameters=dict(
                type="object",
                properties={"command": dict(type="string")},
                required=["command"],
                additionalProperties=False,
            ),
        ),
    )
]
OPTIONS = dict(
    model=MODEL,
    stream=True,
    stream_options=dict(include_usage=True),
    max_tokens=384000,
    reasoning_effort="high",
)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def transform(frame, arm, task):
    runtime, prompt = arm.split("-")
    messages = frame["messages"]
    first, user = messages[:2]
    if (
        first["role"] != "system"
        or any(m["role"] == "system" for m in messages[1:])
        or user["role"] != "user"
    ):
        raise ValueError("unexpected conversation header")
    original = first["content"]
    if runtime == "pi":
        original = re.sub(r"/private/tmp/swe-hostcwd-[^\n]+", "/testbed", original)
        expected = PROMPTS["pi"]
        valid = user["content"] == [dict(type="text", text=task)]
    else:
        expected = PROMPTS["compact"]
        valid = user["content"].partition("</context>\n\n")[2].rstrip() == task.rstrip()
    if original != expected or not valid:
        raise ValueError("native prompt or task drift")
    if [t["function"]["name"] for t in frame["tools"]] != ["bash"] or any(
        frame.get(k) != OPTIONS[k] for k in ("model", "stream", "reasoning_effort")
    ):
        raise ValueError("tool or route drift")
    header = [
        dict(role="system", content=PROMPTS[prompt]),
        dict(role="user", content=task),
    ]
    return dict(**OPTIONS, tools=TOOLS, messages=header + messages[2:])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        srv = self.server
        if (
            self.path != "/v1/chat/completions"
            or self.headers.get("Authorization") != "Bearer " + srv.token
        ):
            return self.send_error(403)
        url, key = srv.connection
        u = urlsplit(url)
        api = http.client.HTTPSConnection(
            u.hostname, u.port, timeout=180, context=srv.context
        )
        started = False
        try:
            frame = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            data = transform(frame, srv.arm, srv.task)
            body = encode(data)
            row = dict(
                system=digest(data["messages"][0]["content"]),
                task=digest(data["messages"][1]["content"]),
                tools=digest(encode(data["tools"])),
                request=digest(body),
                messages=len(data["messages"]),
            )
            with (srv.folder / "wire.jsonl").open("a") as out:
                print(encode(row), file=out)
            api.request(
                "POST",
                u.path + "/chat/completions",
                body.encode(),
                {"Content-Type": "application/json", "Authorization": "Bearer " + key},
            )
            response = api.getresponse()
            self.send_response(response.status)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            started = True
            for line in response:
                self.wfile.write(line)
                if line.strip() == b"data: [DONE]":
                    break
        except Exception as exc:
            srv.errors.append(str(exc))
            if not started:
                self.send_error(502)
        finally:
            api.close()


@contextmanager
def relay(arm, task, folder, connection):
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.arm, server.task, server.folder, server.connection = (
            arm,
            task,
            folder,
            connection,
        )
        server.errors = []
        server.token = secrets.token_hex(32)
        server.context = ssl.create_default_context(cafile="/etc/ssl/cert.pem")
        thread = threading.Thread(
            target=server.serve_forever, args=(0.05,), daemon=True
        )
        thread.start()
        try:
            yield (
                (f"http://127.0.0.1:{server.server_port}/v1", server.token),
                server.errors,
            )
        finally:
            server.shutdown()
            thread.join()
