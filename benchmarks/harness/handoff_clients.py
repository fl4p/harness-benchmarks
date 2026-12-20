"""One isolated parent decision on a supplied transcript. No workspace tools required."""

from pathlib import Path
import tempfile

from parent_fork import environment, execute
from parent_history import MODELS, meter
from price import price

CARD = {"codex": "astra", "claude": "opus", "pi": "ultra"}


def decision(client, prompt):
    provider, model, _ = MODELS[client]
    with tempfile.TemporaryDirectory(prefix="decision-") as tmp:
        base = Path(tmp).resolve()
        work = base / "work"
        work.mkdir()
        env = dict(environment(), SHELL="/bin/bash")
        if client == "codex":
            home = base / "home"
            home.mkdir()
            (home / "auth.json").symlink_to(Path.home() / ".codex/auth.json")
            env["CODEX_HOME"] = str(home)
            args = [
                "codex",
                "exec",
                "--ephemeral",
                "--ignore-user-config",
                "--skip-git-repo-check",
                "--disable",
                "plugins",
                "--disable",
                "multi_agent",
                "--disable",
                "memories",
                "-c",
                "project_doc_max_bytes=0",
                "-s",
                "read-only",
                "-m",
                model,
                "-c",
                'model_reasoning_effort="medium"',
                "--json",
            ]
        elif client == "claude":
            args = [
                "claude",
                "--safe-mode",
                "--restricted",
                "--strict-mcp-config",
                "--tools",
                "",
                "--permission-mode",
                "dontAsk",
                "--model",
                model,
                "--effort",
                "medium",
                "-p",
                "--no-session-persistence",
                "--output-format",
                "stream-json",
                "--verbose",
            ]
        else:
            args = [
                "pi",
                "-p",
                "--mode",
                "json",
                "--no-session",
                "--no-tools",
                "--no-skills",
                "--no-extensions",
                "--no-mcp",
                "--no-context-files",
                "--no-prompt-templates",
                "--provider",
                provider,
                "--model",
                model,
                "--thinking",
                "high",
            ]
        events = execute([*args, prompt], env, work, 180)
    return parse(client, events)


def parse(client, events):
    provider, model, _ = MODELS[client]
    if client == "codex":
        final = events[-1]
        if final["type"] != "turn.completed":
            raise ValueError("Codex incomplete")
        answers = [
            r["item"]["text"]
            for r in events
            if r["type"] == "item.completed" and r["item"]["type"] == "agent_message"
        ]
        if any(r.get("item", {}).get("type") == "command_execution" for r in events):
            raise ValueError("Unexpected shell")
        answer = answers[-1]
        counts = meter(client, final["usage"])
    elif client == "claude":
        final = events[-1]
        if (
            final["type"] != "result"
            or final["is_error"]
            or set(final["modelUsage"]) != {model}
        ):
            raise ValueError("Claude route mismatch or incomplete")
        answer = final["result"]
        counts = meter(client, final["usage"])
    else:
        turns = [e["message"] for e in events if e["type"] == "turn_end"]
        if (
            len(turns) != 1
            or turns[0]["stopReason"] != "stop"
            or (turns[0]["model"], turns[0]["provider"]) != (model, provider)
        ):
            raise ValueError("Pi route mismatch or incomplete")
        answer = "".join(b["text"] for b in turns[0]["content"] if b["type"] == "text")
        counts = meter(client, turns[0]["usage"])
    usd = price(dict(counts, model=CARD[client]))["usd"]
    return answer, dict(counts, usd=usd)
