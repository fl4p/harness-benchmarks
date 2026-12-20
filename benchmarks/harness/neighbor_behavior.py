"""Descriptive command counts only. No command bodies or response text exported."""

import argparse
import csv
import json
from pathlib import Path
import re
import sys

from four_run import rt
from rules_behavior import WRITE

RELATED = re.compile(
    r"\b(?:neighbor(?:ing)?|neighbour(?:ing)?|adjacent|closely related|related case|edge case|boundary case|contrasting case)\b",
    re.I,
)
RUNNER = re.compile(
    r"(?:^|[;&|\n(])\s*(?:(?:\w+=\S+|timeout\s+\d+s?)\s+)*(?:(?:python[\d.]*\s+-m\s+)?(?:pytest|unittest)\b|(?:python[\d.]*\s+)?(?:\./)?bin/test\b)"
)
INLINE = re.compile(r"\bpython[\d.]*\s+(?:-c\b|(?:-\s*)?<<)")


def count(events):
    calls = turns = labeled = runner = inline = with_assert = after = 0
    first = None
    for event in events:
        if event["type"] == "model_call":
            turns += 1
        if event["type"] != "tool_start":
            continue
        calls += 1
        args = event["args"]
        cmd = args["command"]
        labeled += int(bool(RELATED.search(args.get("description") or "")))
        if first is None and WRITE.search(cmd):
            first = turns
        run = bool(RUNNER.search(cmd))
        snippet = bool(INLINE.search(cmd))
        runner += run
        inline += snippet
        with_assert += bool(snippet and re.search(r"\bassert\s", cmd))
        after += bool((snippet or run) and first and turns > first)
    return dict(
        tool_calls=calls,
        requests=turns,
        case_labels=labeled,
        test_runner=runner,
        inline_python=inline,
        inline_assert=with_assert,
        first_write_turn=first,
        after_write=after,
    )


def collect(roots):
    for root in roots:
        for path in sorted(root.glob("*/*/*/result.json")):
            r = json.loads(path.read_text())
            folder = rt.telemetry.transcript_dir(r["stats"]["run_id"], create=False)
            with (folder / "events.jsonl").open() as stream:
                totals = count(map(json.loads, stream))
            yield dict(task=r["task"], rep=r["rep"], arm=r["arm"], **totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path)
    rows = list(collect(parser.parse_args().roots))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
