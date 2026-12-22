"""Audit cache credit in the two frozen FreeHand repair studies."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

import archive
from archive import open_text
from boundary_report import digest, read, require
from cache_exposure import exposure
import focus_trace

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"
PANELS = ("focus-high", "focus-low", "bundle-high", "bundle-low", "bundle-repeat")
RELAY = "fb42f45a56ca2056d44992f3533795c42ed80af97740a07b172516528bb6773d"


def profile(turns):
    """Compare credit with preceding input. Labels describe counts, not internals."""
    counts = Counter()
    older = set()
    for previous, cached, gap in turns:
        require(
            previous >= 130 and 0 <= cached <= previous and gap >= 0, "unexpected turn"
        )
        delta = max(0, previous - 130 - cached)
        if not cached:
            label = "zero"
        elif not delta:
            label = "near"
            counts[f"short_by_{previous - cached}"] += 1
        elif (cached + 128) % 2048 == 0:
            label = "step"
        elif cached == 670:
            label = "fixed"
        elif cached in older:
            label = "older"
        else:
            label = "other"
        counts[label] += 1
        counts[label + "_delta"] += delta
        if gap >= 2:
            counts["long"] += 1
            counts["long_zero"] += not cached
        older.update((previous - 129, previous - 130))
    return counts


def audit(row, record):
    root = focus_trace.ARCHIVE / row["run_id"] / "trace"
    path = root / "requests.jsonl"
    require(archive.digest(path) == record["trace"]["trace/requests.jsonl"], "altered trace")
    with open_text(path) as stream:
        events = list(map(json.loads, stream))
    focus_trace.timing(events, record)
    state = focus_trace.cache(events)
    require(
        not state["prefix_changes"] and state["zero_reads"] == row["zero_reads"],
        "prefix or zero-credit mismatch",
    )
    req = [e for e in events if e["kind"] == "request"]
    res = [e for e in events if e["kind"] == "response"]
    require(req[0]["key"] == "messages", "unexpected message format")
    with open_text(root / "blobs.jsonl") as fp:
        frame = next(e["v"] for e in map(json.loads, fp) if e["h"] == req[0]["frame"])
    encoded = json.dumps(frame, ensure_ascii=False, separators=(",", ":")).encode()
    require(hashlib.sha256(encoded).hexdigest() == req[0]["frame"], "altered frame")
    require(
        set(frame)
        == {
            "messages",
            "model",
            "reasoning_effort",
            "stream",
            "stream_options",
            "thinking",
            "tools",
        }
        and frame["reasoning_effort"] == row["effort"]
        and frame["model"] == "accounts/fireworks/models/deepseek-v4p1-flash-1214",
        "unexpected body fields",
    )
    return profile(
        (
            prev["usage"]["input_tokens"],
            cur["usage"]["input_tokens_details"]["cached_tokens"],
            q["ts"] - prev["ts"],
        )
        for prev, cur, q in zip(res, res[1:], req[1:])
    )


def report(private=None):
    seen = set()
    tables = {}
    rows = []
    for panel in PANELS:
        path = DATA / (panel + ".csv")
        manifest = read(path.with_suffix(".json"))
        require(
            digest(path) == manifest["csv"]
            and manifest["plan"]["hashes"]["runtime.py"] == RELAY,
            "changed inputs",
        )
        with path.open() as fp:
            group = list(csv.DictReader(fp))
        ids = {r["run_id"] for r in group}
        require(
            len(ids) == len(group) and not seen.intersection(ids), "repeated attempt"
        )
        seen.update(ids)
        rows.extend(group)
        tables[panel] = exposure(group)
        if private:
            study, effort = panel.split("-")
            frozen = private[study] / effort / "frozen.json"
            require(digest(frozen) == manifest["frozen"], "changed archive")
            records = read(frozen)["records"]
            require(
                [r["run_id"] for r in records] == [r["run_id"] for r in group],
                "different runs",
            )
            counts = Counter()
            for row, rec in zip(group, records):
                counts.update(audit(row, rec))
            tables[panel]["patterns"] = dict(counts)
    result = exposure(rows)
    result["estimated_usd"] = round(sum(float(r["estimated_usd"]) for r in rows), 9)
    result["panels"] = tables
    if private:
        totals = Counter()
        for table in tables.values():
            totals.update(table["patterns"])
        result["patterns"] = dict(totals)
        result["sensitivity_usd"] = (
            sum(n for k, n in totals.items() if k.endswith("_delta")) * 0.147 / 1e6
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", type=Path, nargs=2, metavar=("FOCUS", "BUNDLE"))
    args = parser.parse_args()
    roots = dict(zip(("focus", "bundle"), args.private)) if args.private else None
    print(json.dumps(report(roots), indent=2, sort_keys=True))
