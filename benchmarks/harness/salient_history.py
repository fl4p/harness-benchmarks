"""Price head, tail and error-line compaction on archived Bash results, offline.

Replays the same five frozen FreeHand panels as trim_history.py. Each policy
rewrites results above its limit and keeps the worker's command sequence fixed,
so the counts show what the model would have been sent, not how it would react.
"""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

import archive
from archive import open_text
from boundary_report import digest, read, require
from limit_history import ARCHIVE, DATA, PANELS
from output_volume import body_text
import salient_trim as st

# name: (limit, salient budget, command kinds affected)
POLICIES = {
    "plain-6k-all": (6000, 0, None),
    "salient-6k-all": (6000, st.SALIENT, None),
    "plain-6k-run": (6000, 0, {"run"}),
    "salient-6k-run": (6000, st.SALIENT, {"run"}),
    "salient-12k-run": (12000, st.SALIENT, {"run"}),
}


def results(roots):
    """Yield (panel, run_id, command, body, later_requests) in event order."""
    seen = set()
    for panel in PANELS:
        study, effort = panel.split("-")
        path = DATA / (panel + ".csv")
        manifest = read(path.with_suffix(".json"))
        frozen = roots[study] / effort / "frozen.json"
        require(
            digest(path) == manifest["csv"] and digest(frozen) == manifest["frozen"],
            "changed cohort",
        )
        with path.open() as fp:
            rows = list(csv.DictReader(fp))
        for row, rec in zip(rows, read(frozen)["records"], strict=True):
            ident = row["run_id"]
            events = ARCHIVE / ident / "events.jsonl"
            require(
                ident not in seen
                and ident == rec["run_id"]
                and archive.digest(events) == rec["trace"]["events.jsonl"],
                "changed run",
            )
            seen.add(ident)
            pending, remaining, tools = [], int(row["requests"]), 0
            with open_text(events) as fp:
                for event in map(json.loads, fp):
                    if event["type"] == "model_call":
                        require(not pending, "unfinished call")
                        remaining -= 1
                    elif event["type"] == "tool_start":
                        pending.append(event)
                    elif event["type"] == "tool_end":
                        require(len(pending) == 1 and remaining > 0, "unpaired command")
                        command = pending.pop()["args"]["command"]
                        tools += 1
                        yield panel, ident, command, body_text(event["result"]), remaining
            require(not pending and remaining == 0, "incomplete run")
            require(tools == int(row["tools"]), "tool count")


def replay(roots, encode):
    totals = Counter()
    policies = {name: Counter() for name in POLICIES}
    touched = {name: set() for name in POLICIES}
    for _, ident, command, body, later in results(roots):
        kind = st.command_kind(command)
        n = len(encode(body))
        totals["tools"] += 1
        totals["tokens"] += n
        totals["with_replays"] += n * later
        totals[f"tools_{kind}"] += 1
        totals[f"tokens_{kind}"] += n
        totals[f"with_replays_{kind}"] += n * later
        lines = st.split_lines(body)
        errors = [i for i, line in enumerate(lines) if st.is_error_line(line)]
        if len(body) > 6000:
            totals[f"over_6k_{kind}"] += 1
            totals[f"over_6k_chars_{kind}"] += len(body) - 6000
            totals[f"over_6k_errors_{kind}"] += len(errors)
        for name, (limit, salient, kinds) in POLICIES.items():
            if len(body) <= limit or (kinds is not None and kind not in kinds):
                continue
            text, kept = st.compact(body, limit, salient)
            c = policies[name]
            m = len(encode(text))
            c["changed"] += 1
            c[f"changed_{kind}"] += 1
            c["saved"] += n - m
            c["saved_with_replays"] += (n - m) * later
            c["errors_before"] += len(errors)
            c["errors_kept"] += sum(i in kept for i in errors)
            c["error_calls"] += bool(errors)
            c["error_calls_all_kept"] += bool(errors) and all(i in kept for i in errors)
            touched[name].add(ident)
    for name in POLICIES:
        policies[name]["attempts"] = len(touched[name])
    return dict(
        total=dict(totals),
        policies={k: dict(v) for k, v in policies.items()},
        hashes={
            Path(f).name: digest(Path(f))
            for f in (__file__, st.__file__, sys.modules["preflight_features"].__file__)
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("focus", type=Path)
    p.add_argument("bundle", type=Path)
    roots = vars(p.parse_args())
    sys.path.insert(
        0, str(Path(__file__).resolve().parents[2] / "skills/delegate/scripts")
    )
    import memory_tokens
    import tiktoken
    import tiktoken.load

    tiktoken.load.read_file_cached = memory_tokens.cached_only
    print(
        json.dumps(
            replay(roots, tiktoken.get_encoding("o200k_base").encode_ordinary),
            sort_keys=True,
            indent=2,
        )
    )
