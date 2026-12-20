"""Local-only adapter for Claude Code text and tool requests in this benchmark."""

import http.server
import json
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "claude-openai-proxy/src/proxy")
)
import translate as tr


def start(d, auth, model):
    t0 = time.monotonic()
    key = secrets.token_hex(24)
    cache = str(uuid.uuid4())

    def log(**fields):
        with (d / "measure").open("a") as f:
            print(json.dumps(dict(t=time.monotonic() - t0, **fields)), file=f)

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body, ct="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if (
                self.headers.get("Authorization") != "Bearer " + key
                and self.headers.get("x-api-key") != key
            ):
                return self.send_error(401)
            q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if "count_tokens" in self.path:
                return self.send_error(404)
            if not self.path.startswith("/v1/messages"):
                return self.send_error(404)
            sy = tr._convert_system(q.get("system"))
            items = []
            for m in q["messages"]:
                for b in tr._blocks(m["content"]):
                    typ = b["type"]
                    if typ not in (
                        "text",
                        "tool_use",
                        "tool_result",
                        "thinking",
                        "redacted_thinking",
                    ):
                        return self.send_error(400)
                    if typ == "text" and b["text"]:
                        items.append(dict(role=m["role"], content=b["text"]))
                    if typ == "tool_use":
                        items.append(
                            dict(
                                type="function_call",
                                name=b["name"],
                                call_id=b["id"],
                                arguments=json.dumps(b["input"]),
                            )
                        )
                    if typ == "tool_result":
                        items.append(
                            dict(
                                type="function_call_output",
                                call_id=b["tool_use_id"],
                                output=tr._tool_result_text(b["content"]),
                            )
                        )
            tools = [
                dict(type="function", **x["function"])
                for x in tr.convert_tools(q.get("tools"))
                if x["function"]["name"]
            ]
            body = dict(
                model=model,
                instructions=sy,
                input=items,
                tools=tools,
                stream=True,
                store=False,
                reasoning={"effort": "medium"},
                prompt_cache_key=cache,
            )
            log(
                event="send",
                inmodel=q["model"],
                tools=len(tools),
                system=len(sy),
                schema=len(json.dumps(tools, separators=(",", ":"))),
                inputs=len(items),
            )
            req = urllib.request.Request(
                "https://chatgpt.com/backend-api/codex/responses",
                json.dumps(body).encode(),
                {
                    "Authorization": "Bearer " + auth["access_token"],
                    "ChatGPT-Account-Id": auth["account_id"],
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                    "session_id": cache,
                },
            )
            try:
                r = None
                first = False
                with urllib.request.urlopen(req, timeout=140) as response:
                    for line in response:
                        if not line.startswith(b"data:") or b"[DONE]" in line[:16]:
                            continue
                        z = json.loads(line[5:])
                        if not first and (
                            z["type"].endswith(".delta")
                            or z.get("item", {}).get("type") == "function_call"
                        ):
                            first = True
                            log(event="first")
                        if z["type"] == "response.completed":
                            r = z["response"]
                            break
                        if z["type"] in ("response.failed", "error"):
                            raise ValueError(z["type"])
                if not r or r.get("model") != model:
                    raise ValueError("model missing or unexpected")
            except Exception as e:
                log(event="error", code=getattr(e, "code", 0), reason=type(e).__name__)

                return self.reply(
                    400,
                    b'{"type":"error","error":{"type":"invalid_request_error","message":"Upstream request failed"}}',
                )
            u = r["usage"]
            i = u["input_tokens"]
            o = u["output_tokens"]
            cc = u["input_tokens_details"]["cached_tokens"]
            content = []
            for it in r["output"]:
                if it["type"] == "function_call":
                    content.append(
                        dict(
                            type="tool_use",
                            id=it["call_id"],
                            name=it["name"],
                            input=json.loads(it["arguments"]),
                        )
                    )
                if it["type"] == "message":
                    content.extend(
                        dict(type="text", text=p["text"])
                        for p in it["content"]
                        if p.get("text")
                    )
            stop = (
                "tool_use"
                if any(x["type"] == "tool_use" for x in content)
                else "end_turn"
            )
            log(
                event="done",
                model=r["model"],
                inp=i,
                out=o,
                cache=cc,
                reason=u["output_tokens_details"]["reasoning_tokens"],
                stop=stop,
                tools=[x["name"] for x in content if x["type"] == "tool_use"],
            )
            ans = dict(
                type="message",
                role="assistant",
                model=q["model"],
                id="msg_" + uuid.uuid4().hex,
                content=content,
                stop_reason=stop,
                stop_sequence=None,
                usage=dict(
                    input_tokens=i - cc,
                    cache_read_input_tokens=cc,
                    cache_creation_input_tokens=0,
                    output_tokens=o,
                ),
            )
            if not q.get("stream"):
                return self.reply(200, json.dumps(ans).encode())
            out = tr._sse(
                "message_start",
                dict(
                    type="message_start",
                    message={**ans, "content": [], "stop_reason": None},
                ),
            )
            for idx, x in enumerate(content):
                if x["type"] == "text":
                    block = dict(type="text", text="")
                    delta = dict(type="text_delta", text=x["text"])
                else:
                    block = {**x, "input": {}}
                    delta = dict(
                        type="input_json_delta", partial_json=json.dumps(x["input"])
                    )
                out += tr._sse(
                    "content_block_start",
                    dict(type="content_block_start", index=idx, content_block=block),
                )
                out += tr._sse(
                    "content_block_delta",
                    dict(type="content_block_delta", index=idx, delta=delta),
                )
                out += tr._sse(
                    "content_block_stop", dict(type="content_block_stop", index=idx)
                )
            out += tr._sse(
                "message_delta",
                dict(
                    type="message_delta",
                    delta=dict(stop_reason=stop, stop_sequence=None),
                    usage=dict(output_tokens=o),
                ),
            )
            out += tr._sse("message_stop", dict(type="message_stop"))
            self.reply(200, out.encode(), "text/event-stream")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, {
        "ANTHROPIC_AUTH_TOKEN": key,
        "ANTHROPIC_BASE_URL": "http://127.0.0.1:" + str(server.server_port),
    }
