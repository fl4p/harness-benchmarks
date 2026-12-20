"""Export request-level Astra cache counts for Pi and FreeHand, without prompts."""

import argparse
from collections import Counter
import csv
from pathlib import Path
import json

from paired_stats import DATA, SEARCH, load, write_csv


def requests(directory, client):
    if client.startswith("freehand"):
        (log,) = (directory / "fh/trace").glob("*/requests.jsonl")
        with log.with_name("blobs.jsonl").open() as f:
            blobs = {e["h"]: e["v"] for e in map(json.loads, f)}
        previous = Counter()
        frame = None
        count = 0
        with log.open() as f:
            for event in map(json.loads, f):
                if event["kind"] == "request":
                    if frame is None:
                        frame = event["frame"]
                    if frame != event["frame"] or event["keep"] != count:
                        raise ValueError(f"Unstable request prefix {directory.name}")
                    if count:
                        last = blobs[event["add"][-1]]
                        if last.get("role") != "developer" or not last["content"][0][
                            "text"
                        ].startswith("[harness]"):
                            raise ValueError("Unexpected final message")
                    count = event["items"]
                if event["kind"] == "response":
                    u = event["usage"]
                    if "attribution" not in u:
                        yield (
                            u["input_tokens"],
                            u["input_tokens_details"]["cached_tokens"],
                            u["output_tokens"],
                            None,
                            None,
                        )
                        previous = None
                        continue
                    a = u["attribution"]
                    instructions = a["request_fields"]["instructions"]["input_tokens"]
                    # The prior user and status messages are preserved. Attribution
                    # IDs change, so subtract the multiset of message lengths.
                    messages = Counter(
                        v["input_tokens"]
                        for k, v in a["items"].items()
                        if k.startswith("msg_")
                        and v["input_tokens"]
                        and not v["output_tokens"]
                    )
                    if previous is None:
                        status = None
                    elif (
                        previous - messages or sum((messages - previous).values()) != 1
                    ):
                        raise ValueError(
                            f"Ambiguous message attribution {directory.name}"
                        )
                    else:
                        status = next(iter(messages - previous)) if previous else 0
                    previous = messages
                    yield (
                        u["input_tokens"],
                        u["input_tokens_details"]["cached_tokens"],
                        u["output_tokens"],
                        instructions,
                        status,
                    )
    elif client == "pi":
        (log,) = (directory / "logs").glob("*.jsonl")
        with log.open() as f:
            for event in map(json.loads, f):
                m = event.get("message", {})
                if m.get("role") == "assistant":
                    u = m["usage"]
                    yield (
                        u["input"] + u["cacheRead"] + u["cacheWrite"],
                        u["cacheRead"],
                        u["output"],
                        None,
                        None,
                    )


def extract(root, rows):
    for row in rows:
        if (
            row["model"] != "astra"
            or row["client"] == "codex"
            or not row.get("requests")
        ):
            continue
        d = root / f"trial-{int(row['order']):03d}"
        actual = list(requests(d, row["client"]))
        if len(actual) != int(row["requests"]) or [
            sum(r[i] for r in actual) for i in range(3)
        ] != [int(row[k]) for k in ("inputs", "cached", "output")]:
            raise ValueError(f"Trace mismatch for {d.name}")
        previous = None
        for index, (total, read, out, instructions, status) in enumerate(actual, 1):
            yield dict(
                order=row["order"],
                task=row["task"],
                repeat=row["repeat"],
                client=row["client"],
                request=index,
                inputs=total,
                cached=read,
                output=out,
                instructions=instructions,
                status=status,
                previous_minus_read=previous - read if previous is not None else None,
            )
            previous = total


def report(rows):
    for client in ("pi", "freehand", "freehand-rules"):
        series = [r for r in rows if r["client"] == client]
        hits = {}
        for r in series:
            k = r["order"]
            if int(r["cached"]):
                hits.setdefault(k, int(r["request"]))

        print(
            client,
            "runs",
            len({r["order"] for r in series}),
            "requests",
            len(series),
            "first read",
            dict(Counter(hits.values())),
        )
        follow = [r for r in series if int(r["request"]) > 1]
        print(
            "follow-ups",
            len(follow),
            "gaps",
            Counter(int(r["previous_minus_read"]) for r in follow).most_common(8),
        )
        if client.startswith("freehand"):
            # Treat the three-token gap observed in Pi as a framing estimate.
            # Reuse must occur on a later call. A final request cannot help itself.
            runs = {r["order"] for r in series}
            for relocate in (False, True):
                eligible = []
                mismatches = 0
                missing = 0
                for key in runs:
                    case = sorted(
                        (r for r in series if r["order"] == key),
                        key=lambda r: int(r["request"]),
                    )
                    tokens = 0
                    for prev, current in zip(case, case[1:]):
                        if prev["status"] in (None, ""):
                            missing += 1
                            continue
                        prefix = int(prev["inputs"]) - int(prev["status"]) - 3
                        if not relocate:
                            prefix -= int(prev["instructions"])
                        expected = prefix if prefix >= 1024 else 0
                        tokens += expected
                        mismatches += expected != int(current["cached"])
                    eligible.append(tokens)
                print(
                    "relocated" if relocate else "original",
                    "eligible runs",
                    sum(v > 0 for v in eligible),
                    "estimated reads",
                    sum(eligible),
                    "observed reads",
                    sum(int(r["cached"]) for r in series),
                    "follow-ups differing from estimate",
                    mismatches,
                    "unavailable",
                    missing,
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, help="Re-extract from a private benchmark directory"
    )
    parser.add_argument("--results", type=Path, default=DATA / "paired-results.csv")
    parser.add_argument("--cache", type=Path, default=DATA / "paired-cache.csv")
    parser.add_argument(
        "--extra",
        type=Path,
        help="Private directory for the supplemental search trials",
    )
    args = parser.parse_args()
    if args.root:
        data = list(extract(args.root, load(args.results)))
        if args.extra:
            data.extend(extract(args.extra, load(DATA / "search-results.csv", SEARCH)))
        write_csv(args.cache, data)
    with args.cache.open() as f:
        report(list(csv.DictReader(f)))
