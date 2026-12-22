"""Audit launcher runs including multi-request automatic compactions.

The original launcher fingerprint and command receipts are unchanged. Register
the extra audit for this run separately, without mutating archived telemetry.
"""

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from archive import open_text
from boundary_report import digest, require, read
import focus_trace as ft
import preflight_native as runner
from verify2_launcher_report import trace_data, COUNT


def classify(trace, events, blobs, attempt):
    """Match every summary request group to an edit and a worker compaction."""
    from runtime import FREEHAND_COMPACTION_SYSTEM

    changes = [e for e in events if e["type"] == "compaction"]
    starts = [e for e in events if e["type"] == "compaction_start"]
    require(
        len(changes) == attempt["compactions"] == len(starts) > 0, "missing compaction"
    )
    main = None
    previous = []
    summary_turn = None
    edits = main_count = 0
    for x in trace:
        if x["kind"] == "edit":
            require(
                x["when"] == "compaction"
                and x["turn"] == summary_turn
                and edits < len(changes),
                "unexpected context edit",
            )
            event = changes[edits]
            require(
                not event.get("error")
                and event["tokens_before"] == starts[edits]["tokens_before"]
                and event["new_items"]
                == len(x["after"])
                == event["old_items"] - len(x["removed"]) + len(x["added"]),
                "inconsistent compaction",
            )
            edits += 1
            summary_turn = None
            previous = []
            continue
        if x["kind"] != "request":
            continue
        f = blobs[x["frame"]]
        require(
            f["model"] == attempt["reported_model"]
            and f["reasoning_effort"] == attempt["attempt_effort"]
            and 0 <= x["keep"] <= len(previous),
            "wrong model or history",
        )
        items = previous[: x["keep"]] + x["add"]
        require(
            len(items) == x["items"] and all(k in blobs for k in items),
            "incomplete history",
        )
        system = blobs[items[0]]
        if not f["tools"]:
            require(
                main
                and len(items) == 2
                and system == dict(role="system", content=FREEHAND_COMPACTION_SYSTEM)
                and blobs[items[1]]["role"] == "user"
                and summary_turn in (None, x["turn"]),
                "unexpected summary",
            )
            summary_turn = x["turn"]
        else:
            if main is None:
                require(
                    len(items) == 2
                    and system["role"] == "system"
                    and blobs[items[1]]["role"] == "user",
                    "wrong opening",
                )
                main = x["frame"], items[0], items[1]
            require(
                summary_turn is None
                and (x["frame"], items[0]) == main[:2]
                and x["keep"] == len(previous),
                "worker prefix drift",
            )
            main_count += 1
        previous = items
    require(
        summary_turn is None
        and edits == len(changes)
        and main_count
        and main_count < attempt["requests"],
        "missing summary or edit",
    )
    ft.observations(events, attempt | dict(requests=main_count))
    return main, main_count


def audit(attempt, row, assigned, memory):
    if not attempt.get("compactions"):
        return trace_data(attempt, row, assigned, memory)
    home = ft.ARCHIVE / attempt["run_id"]
    meta = read(home / "meta.json")
    route = row["route"]
    require(
        meta["status"] == "completed"
        and meta["benchmark"]
        and not meta["web_calls"]
        and meta["effort"] == attempt["attempt_effort"]
        and all(
            meta[k] == route[k]
            for k in ("role", "prompt", "model", "provider", "web", "harness")
        )
        and all(
            meta[k] == attempt[k]
            for k in (*COUNT, "seconds", "estimated_usd", "run_id", "compactions")
        ),
        "different metering",
    )

    def records(name):
        with open_text(home / name) as stream:
            return list(map(json.loads, stream))

    tr = records("trace/requests.jsonl")
    events = records("events.jsonl")
    blobs = {x["h"]: x["v"] for x in records("trace/blobs.jsonl")}
    timing = ft.timing([x for x in tr if x["kind"] != "edit"], attempt)
    (_, system, user), _ = classify(tr, events, blobs, attempt)
    task = (home / "task.md").read_text().strip()
    require(
        blobs[system]["content"].strip() == (home / "prompt.md").read_text().strip()
        and blobs[user]["content"].strip() == task
        and task.endswith(assigned)
        and (not memory or task.count(memory) == 1),
        "unexpected task",
    )
    for field in ("cwd", "git repository"):
        line = f"{field}: {route['root']}\n"
        require(task.count(line) == 1, "wrong checkout")
        task = task.replace(line, f"{field}: {{checkout}}\n")
    return timing, hashlib.sha256(task.encode()).hexdigest()


def submit(root, f, arm, live):
    marker = root / "compaction-audit.json"
    rec = dict(
        code=digest(Path(__file__)),
        trace=digest(Path(ft.__file__)),
        original=digest(root / "manifest.json"),
    )
    if live:
        runner.pinned(marker, rec)
    require(read(marker) == rec, "changed compaction auditor")
    return original(root, f, arm, live)


original = runner.submit
if __name__ == "__main__":
    with (
        patch.object(runner, "trace_data", audit),
        patch.object(runner, "submit", submit),
    ):
        runner.main()
