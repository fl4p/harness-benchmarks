"""Price two selective tool-output filters without launching paid workers."""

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
import trim_diagnostics as filters


def measure(row, path, encode):
    counts = Counter(attempts=1)
    pending = []
    remaining = int(row["requests"])
    seen = set()
    with open_text(path) as fp:
        for event in map(json.loads, fp):
            if event["type"] == "model_call":
                require(not pending, "unfinished call")
                remaining -= 1
            if event["type"] == "tool_start":
                pending.append(event)
            if event["type"] != "tool_end":
                continue
            require(len(pending) == 1 and remaining > 0, "unpaired command")
            command = pending.pop()["args"]["command"]
            body = body_text(event["result"])
            progress = filters.trim(command, body)
            filtered = filters.repeats(command, progress, seen)
            counts["tools"] += 1
            counts["bytes"] += len(event["result"].encode())
            counts["body_bytes"] += len(body.encode())
            counts["progress_calls"] += progress != body
            counts["warning_calls"] += filtered != progress
            counts["changed_calls"] += filtered != body
            counts["changed_attempts"] |= int(filtered != body)
            counts["removed_bytes"] += len(body.encode()) - len(filtered.encode())
            n = len(encode(body))
            counts["tokens"] += n
            counts["with_replays"] += n * remaining
            if filters._direct_test_command(command):
                counts["direct_calls"] += 1
                counts["direct_tokens"] += n
                counts["direct_with_replays"] += n * remaining
            if filtered != body:
                delta = n - len(encode(filtered))
                counts["progress_saved"] += n - len(encode(progress))
                counts["saved"] += delta
                counts["saved_with_replays"] += delta * remaining
    require(
        not pending
        and remaining == 0
        and int(row["prefix_changes"]) == 0
        and counts["tools"] == int(row["tools"])
        and counts["bytes"] == int(row["tool_bytes"]),
        "incomplete run",
    )
    return counts


def replay(roots, encode):
    all_runs = set()
    total = Counter()
    panels = {}
    for panel in PANELS:
        study, effort = panel.split("-")
        path = DATA / (panel + ".csv")
        manifest = read(path.with_suffix(".json"))
        frozen = roots[study] / effort / "frozen.json"
        require(
            digest(path) == manifest["csv"] and digest(frozen) == manifest["frozen"],
            "changed cohort",
        )
        counts = Counter()
        with path.open() as fp:
            for row, rec in zip(
                csv.DictReader(fp), read(frozen)["records"], strict=True
            ):
                ident = row["run_id"]
                events = ARCHIVE / ident / "events.jsonl"
                require(
                    ident not in all_runs
                    and ident == rec["run_id"]
                    and archive.digest(events) == rec["trace"]["events.jsonl"],
                    "changed run",
                )
                all_runs.add(ident)
                counts.update(measure(row, events, encode))
        panels[panel] = dict(counts)
        total.update(counts)
    return dict(
        panels=panels,
        total=dict(total),
        hashes={
            f.name: digest(f)
            for f in map(
                Path,
                (__file__, filters.__file__, sys.modules["output_volume"].__file__),
            )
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
