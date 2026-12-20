"""Exploratory timing of write attempts. Export counts only from local traces."""

import argparse
import csv
import json
from pathlib import Path
import re
import sys

from four_run import rt

# Adapt the write-attempt markers in transcript_analysis.py to Python repos.
WRITE = re.compile(
    r"\.write(?:_text|_bytes)?\s*\(|\bsed\s+-i|\bapply_patch\b|\bperl\s+-\w*i"
    r"|>+\s*['\"]?[\w./-]+\.py\b|\bpatch\s+-|\bgit\s+apply\b"
)


def measure(events):
    turns = calls = write_calls = 0
    write_turns = set()
    for event in events:
        if event["type"] == "model_call":
            turns += 1
        elif event["type"] == "tool_start":
            calls += 1
            if WRITE.search(event["args"]["command"]):
                write_turns.add(turns)
                write_calls += 1
    first = min(write_turns, default=None)
    return dict(
        requests=turns,
        tools=calls,
        before=first - 1 if first else None,
        after=turns - first if first else None,
        write_turns=len(write_turns),
        write_calls=write_calls,
    )


def collect(roots):
    for root in roots:
        for path in sorted(root.glob("*/*/*/result.json")):
            r = json.loads(path.read_text())
            folder = rt.telemetry.transcript_dir(r["stats"]["run_id"], create=False)
            with (folder / "events.jsonl").open() as stream:
                counts = measure(map(json.loads, stream))
            yield dict(rep=r["rep"], task=r["task"], arm=r["arm"], **counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    args = parser.parse_args()
    rows = list(collect(args.roots))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
