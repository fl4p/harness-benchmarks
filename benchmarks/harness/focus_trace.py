"""Measure request timing and tool observations from private FreeHand records."""

import hashlib
import json
import math
import re
from pathlib import Path

from boundary_report import digest, require

ARCHIVE = Path.home() / ".local/state/delegate/transcripts"


def timing(trace, record):
    requests = [r for r in trace if r["kind"] == "request"]
    responses = [r for r in trace if r["kind"] == "response"]
    require(
        len(requests) == len(responses) == record["requests"] > 0
        and [(r["kind"], r["n"]) for r in trace if r["kind"] != "summary"]
        == [
            (k, i) for i in range(1, len(requests) + 1) for k in ("request", "response")
        ]
        and all(r["ok"] and r["status"] == "completed" for r in responses),
        "missing or failed model request",
    )
    usage = [r["usage"] for r in responses]
    require(
        sum(u["input_tokens"] for u in usage) == record["input"]
        and sum(u["input_tokens_details"]["cached_tokens"] for u in usage)
        == record["cached"]
        and sum(u["output_tokens"] for u in usage) == record["output"]
        and sum(u["output_tokens_details"]["reasoning_tokens"] for u in usage)
        == record["reasoning"],
        "usage drift",
    )
    require(
        all(math.isfinite(r["ts"]) for r in requests + responses)
        and all(
            a["ts"] <= b["ts"]
            and math.isfinite(b["latency_s"])
            and b["latency_s"] >= 0
            and abs(b["ts"] - a["ts"] - b["latency_s"]) < 1
            for a, b in zip(requests, responses)
        ),
        "invalid timing",
    )
    gaps = [r["ts"] - p["ts"] for p, r in zip(responses, requests[1:])]
    require(all(g >= 0 for g in gaps), "overlapping turns")
    model = sum(r["latency_s"] for r in responses)
    require(
        max(responses[-1]["ts"] - requests[0]["ts"], model + sum(gaps))
        <= record["seconds"] + 1,
        "timing span",
    )
    return dict(
        model_s=round(model, 3),
        gap_s=round(sum(gaps), 3),
        first_input=usage[0]["input_tokens"],
    )


def cache(trace):
    """Report lost prefix continuity and noninitial zero cache reads separately."""
    requests = [r for r in trace if r["kind"] == "request"]
    usage = [r["usage"] for r in trace if r["kind"] == "response"]
    previous = 0
    changes = 0
    cold = []
    for r, u in zip(requests, usage):
        require(
            r["frame"]
            and r["key"]
            and 0 <= r["keep"] <= previous
            and r["items"] == r["keep"] + len(r["add"])
            and 0 <= u["input_tokens_details"]["cached_tokens"] <= u["input_tokens"],
            "invalid request history",
        )
        if r["keep"] != previous or any(
            r[k] != requests[0][k] for k in ("frame", "key")
        ):
            changes += 1
        if r["n"] > 1 and not u["input_tokens_details"]["cached_tokens"]:
            cold.append([r["n"], u["input_tokens"]])
        previous = r["items"]
    return dict(
        prefix_changes=changes,
        zero_reads=json.dumps(cold, separators=(",", ":")),
        peak_input=max(u["input_tokens"] for u in usage),
    )


def observations(events, record):
    starts = ends = calls = 0
    results = []
    for event in events:
        kind = event["type"]
        if kind == "tool_start":
            require(event["name"] == "bash", "non-shell call")
            starts += 1
        elif kind == "tool_end":
            ends += 1
            require(ends <= starts and event["name"] == "bash", "unmatched tool")
            results.append(event["result"].encode())
        elif kind == "model_call":
            calls += 1
    require(
        starts == ends == record["tools"] and calls == record["requests"],
        "incomplete event stream",
    )
    sizes = [len(x) for x in results]
    return dict(
        first_three_bytes=sum(sizes[:3]),
        tool_bytes=sum(sizes),
        large_results=sum(n >= 5000 for n in sizes),
        repeated_bytes=sum(sizes) - sum(len(x) for x in set(results)),
    )


def measure(folder, record, archive=ARCHIVE):
    tr = archive / record["run_id"]
    for name in ("events.jsonl", "trace/requests.jsonl", "task.md", "prompt.md"):
        require(digest(tr / name) == record["trace"][name], "trace file changed")
    prompt = (
        (tr / "prompt.md")
        .read_text()
        .replace("/testbed", "{benchmark_workdir}")
        .strip()
    )
    require(
        hashlib.sha256(prompt.encode()).hexdigest() == record["system_sha256"],
        "system prompt changed",
    )
    user = (tr / "task.md").read_text().rstrip()
    brief = (folder / "prompt.txt").read_text().rstrip()
    require(brief and user.endswith(brief), "wrong task")
    prefix = re.sub(
        r"(?m)^cwd: /private/tmp/swe-hostcwd-[\w-]+$",
        "cwd: <work>",
        user[: -len(brief)],
    )

    def stream(name):
        with (tr / name).open() as fp:
            for line in fp:
                yield json.loads(line)

    trace = list(stream("trace/requests.jsonl"))
    return dict(
        prefix=hashlib.sha256(prefix.encode()).hexdigest(),
        **timing(trace, record),
        **cache(trace),
        **observations(stream("events.jsonl"), record),
    )
