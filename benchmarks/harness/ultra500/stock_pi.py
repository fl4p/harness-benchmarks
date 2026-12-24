"""Pi with its default tools in an ephemeral, offline container."""

import json
import os
from pathlib import Path
import subprocess
import sys

cfg = json.load(sys.stdin)
d = Path("/tmp/stock-pi")
d.mkdir()
entry = dict(
    id=cfg["model"],
    name=cfg["model"],
    reasoning=True,
    input=["text"],
    contextWindow=1048576,
    maxTokens=384000,
    thinkingLevelMap={"high": "high"},
    compat=dict(
        supportsReasoningEffort=True,
        supportsDeveloperRole=False,
        supportsStore=False,
        maxTokensField="max_tokens",
    ),
)
provider = dict(
    baseUrl=cfg["base_url"], api="openai-completions", apiKey="offline", models=[entry]
)
(d / "models.json").write_text(json.dumps({"providers": {"bench-fireworks": provider}}))
cmd = [
    "/opt/arms/node/bin/node",
    "/opt/stock/dist/bundle/cli.js",
    "--provider",
    "bench-fireworks",
    "--model",
    cfg["model"],
    "--thinking",
    "high",
    "--mode",
    "json",
    "--no-session",
    "--no-approve",
    "-p",
]
p = subprocess.run(
    cmd,
    input=cfg["task"],
    text=True,
    stdout=subprocess.PIPE,
    env=dict(
        os.environ,
        PI_CODING_AGENT_DIR=str(d),
        PI_SKIP_VERSION_CHECK="1",
        SHELL="/bin/bash",
    ),
)
events = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
tools = sum(e.get("type") == "tool_execution_end" for e in events)
msgs = [
    e["message"]
    for e in events
    if e.get("type") == "message_end" and e["message"].get("role") == "assistant"
]
if p.returncode or not msgs or msgs[-1].get("stopReason") != "stop":
    print(
        "Pi failed", p.returncode, str(msgs[-1:] or events[-1:])[:500], file=sys.stderr
    )
    sys.exit(1)
answer = "".join(c["text"] for c in msgs[-1]["content"] if c["type"] == "text")
print("FOUR_RESULT=" + json.dumps(dict(answer=answer, tools=tools)))
