"""Instrument the installed FreeHand 0.1.3 runner. Keep model credentials out of Bash."""

import json
import os
import subprocess
import sys
import time

from freehand.cli import main
from freehand.runtime import agent, providers

log = open(os.environ["FREEHAND_HOME"] + "/timing", "a", buffering=1)


def tick(event, **more):
    log.write(json.dumps(dict(t=time.monotonic(), event=event, **more)) + "\n")


tick("init")
orig = agent.Agent._send_once
otool = agent.Agent.tool_bash
sse = providers.iter_sse
relay = providers.Anthropic.relay
first = False


def delta(k):
    global first
    if not first:
        tick("first", kind=k)
        first = True


def send(self, *a, **kw):
    global first
    first = False
    tick("send")
    try:
        return orig(self, *a, **kw)
    finally:
        tick("done")


def tool(self, *a, **kw):
    tick("tool")
    try:
        return otool(self, *a, **kw)
    finally:
        tick("endtool")


def stream(*a, **kw):
    for e, data in sse(*a, **kw):
        if not first and data.strip() != "[DONE]":
            try:
                obj = json.loads(data)
                if obj.get("type") in (
                    "response.output_text.delta",
                    "response.reasoning_summary_text.delta",
                    "response.function_call_arguments.delta",
                ):
                    delta(obj["type"])
                if (
                    obj.get("type") == "response.output_item.added"
                    and obj["item"]["type"] == "function_call"
                ):
                    delta("function_call")
                for c in json.loads(data).get("choices", []):
                    for key, val in (c.get("delta") or {}).items():
                        if val and key in (
                            "reasoning",
                            "reasoning_details",
                            "reasoning_content",
                            "content",
                            "tool_calls",
                        ):
                            delta(key)
            except (ValueError, TypeError, AttributeError):
                pass
        yield e, data


def messages(a, e, k):
    if e.type == "content_block_delta" and e.delta.type in (
        "text_delta",
        "input_json_delta",
        "thinking_delta",
    ):
        delta(e.delta.type)
    if e.type == "content_block_start" and e.content_block.type == "tool_use":
        delta("tool_use")
    return relay(a, e, k)


agent.Agent._send_once = send
agent.Agent.tool_bash = tool
providers.iter_sse = stream
providers.Anthropic.relay = staticmethod(messages)
actual = subprocess.Popen


def run(argv, *args, **kwargs):
    if isinstance(argv, list) and argv[:2] == ["/bin/bash", "-c"]:
        profile = os.path.join(
            os.path.dirname(os.environ["FREEHAND_HOME"]), "sandbox.sb"
        )
        tick("sandbox")
        argv = ["/usr/bin/sandbox-exec", "-f", profile] + argv
    elif kwargs.get("start_new_session") and kwargs.get("cwd"):
        raise RuntimeError("unexpected command")
    return actual(argv, *args, **kwargs)


subprocess.Popen = run
post = providers._post
account = os.environ.pop("FH_ACCT", None)


def codex_post(agent, url, headers, body, read_stream):
    if url != "https://chatgpt.com/backend-api/codex/responses":
        raise RuntimeError("Unexpected Astra endpoint")
    headers["ChatGPT-Account-Id"] = account
    headers["Accept"] = "text/event-stream"
    return post(agent, url, headers, body, read_stream)


if account:
    providers._post = codex_post
try:
    sys.exit(main())
finally:
    tick("exit")
