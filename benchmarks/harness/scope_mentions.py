"""Measure explicit reference path mentions in the worker's shell calls and output."""

import csv
import json
from pathlib import Path
import sys

from four_run import rt
from rules_behavior import WRITE


def mentions(events, paths):
    """Count literal repository-relative paths. No inference about file reads."""
    turns = calls = 0
    write = None
    explicit, before, outputs = set(), set(), set()
    for event in events:
        kind = event["type"]
        if kind == "model_call":
            turns += 1
        if kind == "tool_start":
            calls += 1
            command = event["args"]["command"]
            if write is None and WRITE.search(command):
                write = turns
            found = {p for p in paths if p in command}
            explicit.update(found)
            if write is None:
                before.update(found)
        if kind == "tool_end":
            result = event["result"]
            outputs.update(p for p in paths if p in result)
    return turns, calls, write, explicit, before, outputs


def measure(folder, paths):
    row = json.loads((folder / "result.json").read_text())
    stats = row["stats"]
    trace = rt.telemetry.transcript_dir(stats["run_id"], create=False)
    with (trace / "events.jsonl").open() as stream:
        turns, calls, write, explicit, before, outputs = mentions(
            map(json.loads, stream), paths
        )
    if turns != stats["requests"] or calls != stats["tools"]:
        raise ValueError(f"Different command count {folder}")
    missing = paths - set(row["files"])
    return dict(
        task=row["task"],
        rep=row["rep"],
        arm=row["arm"],
        sha256=row["patch_sha256"],
        reference=len(paths),
        mentioned=len(explicit),
        first_write=write,
        mentioned_before=len(before) if write is not None else "",
        output_paths=len(outputs),
        missing=len(missing),
        missing_mentioned=len(missing & explicit),
        missing_seen=len(missing & (explicit | outputs)),
    )


def collect(root, records):
    for record in records:
        paths = set(filter(None, record["reference_python"].split("|")))
        folder = root / record["rep"] / record["task"] / record["arm"]
        row = measure(folder, paths)
        if row["sha256"] != record["sha256"]:
            raise ValueError(f"Patch mismatch {folder}")
        yield row


if __name__ == "__main__":
    with Path(sys.argv[2]).open() as stream:
        rows = list(collect(Path(sys.argv[1]), csv.DictReader(stream)))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
