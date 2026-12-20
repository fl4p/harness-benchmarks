"""DeepSeek Harness headless 0.2.2-rc.1 using HFDeepSeekHarness profile settings."""

import json
import os
from pathlib import Path
import subprocess
import sys


def main(cfg):
    model = dict(
        id=cfg["model"],
        contextWindow=1048576,
        maxTokens=393216,
        reasoningEfforts={e: e for e in ("low", "medium", "high", "xhigh", "max")},
        input=["text"],
    )
    provider = dict(
        apiKeyEnv="FOUR_KEY",
        api="openai-completions",
        baseURL=cfg["base_url"],
        reasoning=cfg["effort"],
        compat={"supportsDeveloperRole": False},
        models=[model],
    )
    config = [
        dict(id="llm-pi-ai", config=dict(providers=dict(hlb=provider))),
        dict(id="agent-default-model", config=dict(provider="hlb", model=cfg["model"])),
        dict(
            id="tool-web", config=dict(search=False, fetch=True, searchTimeoutMs=60000)
        ),
    ]
    path = Path("/tmp/four-patch.yml")
    path.write_text(json.dumps(config))
    proc = subprocess.run(
        [
            "/opt/arms/node/bin/node",
            "/opt/arms/dsh/node_modules/@deepseek-ai/dsh/lib/bin.js",
            "headless",
            "--patch",
            str(path),
            "--json",
            "--permission-mode",
            "danger-full-access",
            "--",
            cfg["task"],
        ],
        env=dict(os.environ, DSH_HOME="/tmp/dsh-home", FOUR_KEY=cfg["api_key"]),
        stdout=subprocess.PIPE,
        text=True,
    )
    events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    final = events[-1] if events else {}
    if (
        proc.returncode
        or final.get("type") != "final"
        or (final.get("reason") or {}).get("kind") != "completed"
    ):
        print(str(final)[:600], file=sys.stderr)
        raise SystemExit(1)
    tools = sum(e["type"] == "tool_result" for e in events)
    print("FOUR_RESULT=" + json.dumps(dict(answer=final["text"], tools=tools)))


if __name__ == "__main__":
    main(json.load(sys.stdin))
