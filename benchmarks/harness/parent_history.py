"""Local discovery and accounting of real parent handoffs. Never export raw transcripts."""

import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
MODELS = {
    "codex": ("openai", "gpt-6.3-astra", "astra-6.3"),
    "claude": ("anthropic", "claude-opus-5-5", "opus-5.5"),
    "pi": (
        "fireworks",
        "accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast",
        "deepseek-ultrafast",
    ),
}


def telemetry():
    sys.path.insert(0, str(ROOT / "skills/delegate/scripts"))
    try:
        from telemetry import access

        return access(strict=True)
    finally:
        sys.path.pop(0)


def records(path, stop=None):
    with Path(path).open() as f:
        for index, line in enumerate(f):
            if index == stop:
                break
            yield json.loads(line)


def nearby(client, path, result):
    """Suggest native message boundaries without putting content in the sample list."""
    from collections import deque

    recent = deque(maxlen=256)
    with Path(path).open("rb") as f:
        for i, line in enumerate(f):
            if i >= result:
                break
            recent.append((i, line))
    hits = []
    first = {}
    for i, line in recent:
        if client == "codex":
            if b"response_item" not in line:
                continue
            call = json.loads(line)["payload"]
            if call.get("type") not in ("custom_tool_call", "function_call"):
                continue
            pos = i
        else:
            if b"assistant" not in line:
                continue
            r = json.loads(line)
            if r["type"] != ("message" if client == "pi" else "assistant"):
                continue
            call = r["message"]
            if call.get("role") != "assistant":
                continue
            pos = first.setdefault(call["id"], i) if client == "claude" else i
        if re.search(rb"\bdelegate(?:\s|/|\.py)", line):
            hits.append(pos)
    return sorted(set(hits))[-8:]


def discover(runs, since, seed, limit, roots=None):
    """Sample one result per conversation before inspecting outcomes."""
    roots = roots or {
        "codex": ".codex/sessions",
        "claude": ".claude/projects",
        "pi": ".pi/agent/sessions",
    }
    pool = {k: v for k, v in runs.items() if not v["benchmark"] and v["at"] >= since}

    def rank(value):
        return hashlib.sha256(f"{seed}/{value}".encode()).hexdigest()

    for client, folder in roots.items():
        candidates = {}
        for file in (Path.home() / folder).resolve().rglob("*.jsonl"):
            if file.stat().st_mtime < since or "subagents" in file.parts:
                continue
            with file.open("rb") as stream:
                for i, line in enumerate(stream):
                    if b"run_id" not in line:
                        continue
                    ids = [x.decode() for x in re.findall(rb"\b[a-f0-9]{24}\b", line)]
                    hits = {k for k in ids if k in pool and pool[k]["parent"] == client}
                    if not hits:
                        continue
                    r = json.loads(line)
                    m = r.get("message", {})
                    if not isinstance(m, dict):
                        continue
                    if client == "claude" and r["type"] != "user":
                        continue
                    if client == "pi" and m.get("role") != "toolResult":
                        continue
                    if client == "codex" and r.get("payload", {}).get("type") not in {
                        "item_completed",
                        "custom_tool_call_output",
                        "function_call_output",
                    }:
                        continue
                    for k in hits:
                        candidates.setdefault(k, {}).setdefault(str(file), i)
        seen = set()
        for k in sorted(candidates, key=rank):
            if len(candidates[k]) != 1:
                continue
            path, index = next(iter(candidates[k].items()))
            if path in seen:
                continue
            if len(seen) >= limit:
                break
            seen.add(path)
            yield dict(
                client=client,
                transcript=path,
                result=index,
                handoff_records=nearby(client, path, index),
                run_id=k,
                role=pool[k]["role"],
                status=pool[k]["status"],
            )


def meter(client, u):
    if client == "pi":
        read, write = u["cacheRead"], u["cacheWrite"]
        inputs, output = u["input"] + read + write, u["output"]
        if inputs + output != u["totalTokens"]:
            raise ValueError("Pi token count mismatch")
    elif client == "claude":
        read, write = u["cache_read_input_tokens"], u["cache_creation_input_tokens"]
        if u.get("cache_creation", {}).get("ephemeral_1h_input_tokens"):
            raise ValueError("Unsupported long write rate")
        inputs, output = u["input_tokens"] + read + write, u["output_tokens"]
    else:
        inputs, read, write, output = (
            u["input_tokens"],
            u["cached_input_tokens"],
            u.get("cache_write_input_tokens", 0),
            u["output_tokens"],
        )
    return dict(
        model=MODELS[client][2],
        requests=1,
        inputs=inputs,
        cached=read,
        cache_write=write,
        output=output,
    )


def requests(client, rows):
    """First occurrence index, final meter per response. Never sum repeated Claude blocks."""
    unique = {}
    for i, r in enumerate(rows):
        if client == "codex":
            if r["type"] != "token_usage_record":
                continue
            m = r["payload"]
            key = m["response_id"]
        else:
            if r["type"] != ("assistant" if client == "claude" else "message"):
                continue
            m = r["message"]
            if m.get("role") != "assistant":
                continue
            key = m["id"] if client == "claude" else m.get("responseId") or i
        if key is None or key == "":
            raise ValueError("Missing response identity")
        first = unique[key][0] if key in unique else i
        unique[key] = (first, m)
    return list(unique.values())


def checked_meter(client, m):
    provider, model, _ = MODELS[client]
    if m["model"] != model or (client == "pi" and m["provider"] != provider):
        raise ValueError("Unexpected parent model or provider")
    return meter(client, m["usage"])


def historical(case, rows, runs):
    """Charge every response in [cut,end) and every linked attempt, including retries."""
    name, client = case["case"], case["client"]
    start, end = case["cut"], case["end"]
    if not 0 < start < end <= len(rows):
        raise ValueError("Invalid history window")
    phases = {int(i): p for i, p in case["phases"].items()}
    result = []
    for i, m in requests(client, rows[:end]):
        if i < start:
            continue
        phase = phases.pop(i, "mixed")
        result.append(
            dict(
                case=name,
                arm="extra" if phase == "mixed" else "parent",
                phase=phase,
                source=i,
                **checked_meter(client, m),
            )
        )
    if phases or not any(r["arm"] == "parent" for r in result):
        raise ValueError("Check phase indices against first response records")
    ids = set(case["runs"])
    if not ids:
        raise ValueError("Missing attempt list")
    while True:
        linked = (
            ids
            | {k for k, r in runs.items() if r.get("retry_of") in ids}
            | {runs[k]["retry_of"] for k in ids if runs[k].get("retry_of")}
        )
        if ids == linked:
            break
        ids = linked
    incomplete = []
    for j, k in enumerate(sorted(ids, key=lambda x: (runs[x]["at"], x))):
        r = runs[k]
        if r["parent"] != client or r["benchmark"]:
            raise ValueError("Wrong launch")
        if (
            r["provider"] != "fireworks"
            or r["model"] != "accounts/fireworks/models/deepseek-v4p1-flash-1214"
        ):
            raise ValueError("Unsupported child rate")
        if r.get("estimated_usd") is not None and r.get("metered") == r.get("requests"):
            u, arm = r, "child"
        else:
            incomplete.append(j)
            if not r.get("partial_usage"):
                continue
            u, arm = r["partial_usage"], "partial"
        result.append(
            dict(
                case=name,
                source=f"attempt-{j}",
                phase="child-retry"
                if "retry_of" in r or k in case.get("retries", [])
                else "child",
                arm=arm,
                model="deepseek-standard",
                requests=u["requests"],
                inputs=u["input"],
                output=u["output"],
                cached=u["cached"],
                cache_write=0,
            )
        )
    return result, incomplete
