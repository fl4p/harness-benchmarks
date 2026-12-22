"""Measure previously displayed Bash output in the frozen FreeHand cohorts."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

from affinity_history import DATA, PANELS
import archive
from archive import open_text
from boundary_report import digest, read, require
from focus_trace import ARCHIVE
from output_volume import body_text, summarize


def token_scenario(bodies, uses, encode):
    """Fixed histories only. Assume every result stays in all later requests."""
    counts = Counter()
    for text, times in zip(bodies, uses, strict=True):
        require(times > 0, "missing follow-up")
        n = len(encode(text))
        counts["tokens"] += n
        counts["tokens_with_replays"] += n * times
        if len(text) > 6000:
            short = (
                text[:3000]
                + f"\n…[{len(text) - 6000} chars truncated]…\n"
                + text[-3000:]
            )
            delta = n - len(encode(short))
            counts["less_6000"] += delta
            counts["less_6000_with_replays"] += delta * times
    return counts


def replay(roots, encode=None):
    totals = Counter()
    seen = set()
    by_panel = {}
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
        counts = Counter()
        for row, rec in zip(rows, read(frozen)["records"], strict=True):
            ident = row["run_id"]
            require(rec["run_id"] == ident and ident not in seen, "unexpected attempt")
            seen.add(ident)
            events = ARCHIVE / ident / "events.jsonl"
            require(archive.digest(events) == rec["trace"]["events.jsonl"], "changed events")
            data, uses = [], []
            remaining = int(row["requests"])
            with open_text(events) as fp:
                for e in map(json.loads, fp):
                    if e["type"] == "model_call":
                        remaining -= 1
                    elif e["type"] == "tool_end":
                        data.append(e["result"])
                        uses.append(remaining)
            values = summarize(data)
            require(
                remaining == 0
                and not int(row["prefix_changes"])
                and values["tools"] == int(row["tools"])
                and values["bytes_total"] == int(row["tool_bytes"]),
                "unexpected results",
            )
            counts.update(values)
            counts["attempts"] += 1
            counts["affected_6000"] += bool(values["over_6000"])
            counts["early_excess_6000"] += summarize(data[:3])["excess_6000"]
            if encode:
                counts.update(token_scenario(map(body_text, data), uses, encode))
        by_panel[panel] = dict(counts)
        totals.update(counts)
    return dict(totals=dict(totals), panels=by_panel)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("focus", type=Path)
    p.add_argument("bundle", type=Path)
    p.add_argument("--tokens", action="store_true", help="Add local o200k proxy counts")
    roots = vars(p.parse_args())
    encode = None
    if roots.pop("tokens"):
        sys.path.insert(
            0, str(Path(__file__).resolve().parents[2] / "skills/delegate/scripts")
        )
        import memory_tokens
        import tiktoken
        import tiktoken.load

        tiktoken.load.read_file_cached = memory_tokens.cached_only
        encode = tiktoken.get_encoding("o200k_base").encode_ordinary
    print(json.dumps(replay(roots, encode), indent=2, sort_keys=True))
