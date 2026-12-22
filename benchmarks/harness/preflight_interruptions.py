"""Audit terminal relay failures separately from the completed-pair sensitivity.

All times here use the first request to the terminal response, excluding cleanup.
One client left only a raw journal. A second relay archived on termination.
"""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re

import archive
from archive import open_text
from boundary_report import digest, require, read
from focus_trace import ARCHIVE
import preflight_data as data

# Locked before repeating the interrupted assignments. Pin the original wire
# records, including failed requests. Never select by test or response content.
CASES = (
    (
        "sympy__sympy-23560",
        "low",
        "f6bfba70560529fe868bbf27",
        "5149602177b175dd3d830dd5390d86febb4337891a0d4dd6131db2268fb113f0",
    ),
    (
        "pytest-dev__pytest-8463",
        "high",
        "b34b0cac96fa8c0d1f57e6fb",
        "ee0ee9ac13a05ff37d08935289a1a472a595282846b00b8e67a438538633a0d0",
    ),
    (
        "matplotlib__matplotlib-24265",
        "high",
        "",
        "23d5ec50c4c88f320a57887ee25a84c857cbfd44e20afe06922b06dd4f2e38d7",
    ),
    (
        "sphinx-doc__sphinx-9128",
        "low",
        "94b0646e9e95596e39751494",
        "7bd645df68997dcfc204220fc21e7bc39b3a70851452db763894fd0be9fa594d",
    ),
    (
        "sympy__sympy-14038",
        "high",
        "88b35c8623c18159de31db38",
        "eb8470496949fd665b9356c8d0279c001078f94b131160b9cc94e147ea4261df",
    ),
    (
        "units",
        "low",
        "8d2edde3c9029f73a6bc6df0",
        "c03b44e0717e03ed0ea2d6fbabbb4911dc8917c3110387aa200d4baf161c0e98",
    ),
)
LEDGER = "preflight-interruptions.csv"


def price(x):
    return round(
        ((x["input"] - x["cached"]) * 0.15 + x["cached"] * 0.003 + x["output"] * 0.60)
        / 1e6,
        9,
    )


def partial(trace):
    require(
        all(x["kind"] in ("request", "response", "summary") for x in trace),
        "unexpected event",
    )
    req = [x for x in trace if x["kind"] == "request"]
    res = [x for x in trace if x["kind"] == "response"]
    require(
        req
        and [(x["kind"], x["n"]) for x in trace if x["kind"] != "summary"]
        == [(k, i) for i in range(1, len(req) + 1) for k in ("request", "response")],
        "request inventory",
    )
    require(
        len({x["frame"] for x in req}) == 1
        and all(
            a["ts"] <= b["ts"]
            and abs(b["latency_s"] - (b["ts"] - a["ts"])) < 1
            and b["latency_s"] >= 0
            for a, b in zip(req, res)
        )
        and all(a["ts"] <= b["ts"] for a, b in zip(res, req[1:])),
        "bad request timing",
    )
    n = sum(r["ok"] is True for r in res)
    require(
        all(r["ok"] is True and r["status"] == "completed" for r in res[:n])
        and all(r["ok"] is False and not r.get("usage") for r in res[n:])
        and [r["error_type"] for r in res[n:]]
        in (["HTTPStatusError"], ["TimeoutError", "HTTPStatusError"])
        and res[-1]["status"] == 400,
        "unexpected interruption",
    )
    usage = [x["usage"] for x in res[:n]]
    fields = dict(
        input=sum(x["input_tokens"] for x in usage),
        cached=sum(x["input_tokens_details"]["cached_tokens"] for x in usage),
        output=sum(x["output_tokens"] for x in usage),
        reasoning=sum(x["output_tokens_details"]["reasoning_tokens"] for x in usage),
    )
    return dict(
        started=req[0]["ts"],
        s=round(res[-1]["ts"] - req[0]["ts"], 3),
        requests=len(req),
        metered=n,
        missing=len(req) - n,
        **fields,
        known_usd=price(fields),
    )


def audit(base, task, arm, run, trace):
    home = ARCHIVE / run if run else base / task
    path = home / "trace/requests.jsonl"
    require(archive.digest(path) == trace, "wrong interrupted trace")

    def lines(name):
        with open_text(home / name) as stream:
            return list(map(json.loads, stream))

    wire = lines("trace/requests.jsonl")
    stats = partial(wire)
    first = wire[0]
    blobs = {x["h"]: x["v"] for x in lines("trace/blobs.jsonl")}
    frame = blobs[first["frame"]]
    prompt = (home / "prompt.md").read_text()
    text = (home / "task.md").read_text()
    system, user = (blobs[k] for k in first["add"])
    require(
        frame["model"] == "accounts/fireworks/models/deepseek-v4p1-flash-1214"
        and frame["reasoning_effort"] == arm
        and system["content"].strip() == prompt.strip()
        and user["content"].strip() == text.strip(),
        "wrong assignment or route",
    )
    events = lines("events.jsonl" if run else "journal.jsonl")
    kinds = Counter(e["type" if run else "kind"] for e in events)
    tools = kinds["tool_start" if run else "tool_call"]
    require(
        events[-1]["status"] == "error"
        and "127.0.0.1 answered HTTP 400" in events[-1]["summary"]
        and tools == kinds["tool_end" if run else "tool_result"],
        "no terminal failure",
    )
    if run:
        meta = read(home / "meta.json")
        require(
            meta["status"] == ("interrupted" if task == "units" else "error")
            and meta["benchmark"]
            and meta["run_id"] == run
            and meta["effort"] == arm
            and meta["prompt"] == "compact-both"
            and meta["estimated_usd"] is None
            and meta["tools"] == tools
            and all(meta[k] == stats[k] for k in ("requests", "metered")),
            "wrong receipt",
        )
    if task == "units":
        text = text.strip()
        for field in ("cwd", "git repository"):
            text, n = re.subn(
                rf"^{field}: /private/tmp/routing-field\.[\w-]+/runs/units/low/work$",
                f"{field}: {{checkout}}",
                text,
                flags=re.M,
            )
            require(n == 1, "wrong field header")
    else:
        text, n = re.subn(
            r"^cwd: /private/tmp/adaptive-client-[\w-]+$",
            "cwd: {client}",
            text,
            flags=re.M,
        )
        require(n == 1, "wrong benchmark header")
    return dict(
        task=task,
        round=1,
        arm=arm,
        run=run or "raw-" + trace[:24],
        trace=trace,
        opening=data.sha(text),
        system=digest(home / "prompt.md"),
        tools=tools,
        **stats,
    )


def check(rows):
    require(len(rows) == len(CASES), "missing interruption")
    for x, (task, arm, run, trace) in zip(rows, CASES):
        counts = {k: int(x[k]) for k in (*data.COUNTS, "metered", "missing")}
        require(
            (x["task"], int(x["round"]), x["arm"], x["trace"], x["run"])
            == (task, 1, arm, trace, run or "raw-" + trace[:24])
            and min(counts.values()) >= 0
            and counts["input"] >= counts["cached"]
            and counts["output"] >= counts["reasoning"]
            and counts["requests"] == counts["metered"] + counts["missing"]
            and counts["missing"] in (1, 2)
            and math.isfinite(float(x["started"]))
            and 0 < float(x["s"]) < 900
            and price(counts) == float(x["known_usd"])
            and (counts["metered"] > 0) == (price(counts) > 0),
            "invalid interruption",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    rows = [audit(a.raw, *c) for c in CASES]
    check(rows)
    data.write(a.out, rows)
    print(
        "known USD",
        sum(x["known_usd"] for x in rows),
        "unpriced requests",
        sum(x["missing"] for x in rows),
    )
