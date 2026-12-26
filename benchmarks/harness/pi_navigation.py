"""Measure repeated inspection results in saved Pi runs. Never execute commands."""

import csv
import json
import re
import sys
from itertools import groupby
from pathlib import Path

from archive import exists as archive_exists, open_text
from pi_phases import SAMPLES, phase


def turns(events):
    results = {}
    calls = []
    with open_text(events) as stream:
        for line in stream:
            if '"message_end"' not in line:
                continue
            event = json.loads(line)
            if event["type"] != "message_end":
                continue
            m = event["message"]
            if m["role"] == "toolResult":
                results[m["toolCallId"]] = (
                    "\n".join(i["text"] for i in m["content"]),
                    m["isError"],
                )
            if m["role"] == "assistant":
                calls.append(
                    [
                        (i["id"], i["arguments"]["command"])
                        for i in m["content"]
                        if i["type"] == "toolCall"
                    ]
                )
    for batch in calls:
        yield [(cmd, results.get(key)) for key, cmd in batch]


def lines(text):
    # Ignore tiny lines, and remove common grep -n and path prefixes.
    for line in text.splitlines():
        s = re.sub(r"^(?:[^:\s]+:)?\d+:", "", line.strip()).strip()
        if len(s) >= 12:
            yield s


def features(rows, batches):
    previous_lines = set()
    previous_paths = set()
    seen = set()
    outputs = set()
    pairs = set()
    streak = quiet = 0
    prev_hits = set()
    for row, batch in zip(rows, batches, strict=True):
        if row["phase"] != "inspect":
            streak = quiet = 0
            prev_hits = set()
            seen.clear()
            outputs.clear()
            pairs.clear()
            continue
        streak += 1
        commands = "\n".join(c for c, _ in batch)
        texts = [v[0].strip() for _, v in batch if v]
        outside = bool(
            re.search(
                r"(?:\bfind\s+/(?:\s|$)|(?:^|\s)/(?:opt|root|usr|home|var/cache)(?:/|\s|$)|\bgit fsck\b)",
                commands,
            )
        )
        blank = all(
            re.fullmatch(r"(?:\(no output\))?(?:\s*Command exited with code \d+)?", t)
            for t in texts
        )
        missing = len(batch) - len(texts)
        errors = sum(v[1] for _, v in batch if v)
        search = bool(re.search(r"\b(?:grep|rg|git grep|find)\s", commands))
        read = bool(
            re.search(
                r"\b(?:sed|cat|head|tail|less|awk)\s",
                re.sub(r"\|\s*(?:head|tail)\b", "", commands),
            )
        )
        nonempty = not blank
        exact = nonempty and not missing and all(t in outputs for t in texts)
        same = not missing and all((c, t) in pairs for (c, _), t in zip(batch, texts))
        content = list(lines("\n".join(texts)))
        total = sum(map(len, content))
        repeated = sum(len(s) for s in content if s in seen)
        overlap = total >= 120 and repeated >= 0.8 * total
        quiet = quiet + 1 if not missing and (not nonempty or exact or overlap) else 0
        paths = set(re.findall(r"[\w./-]+\.py\b", commands))
        readpaths = set(
            re.findall(
                r"(?:^|[;&|]\s*)\s*(?:sed|cat|head|tail|less|awk)\s+[^;&|\n]*?([\w./-]+\.py)\b",
                commands,
            )
        )
        follow = bool(readpaths & prev_hits)
        reread = bool(readpaths & previous_paths)
        previous_paths.update(readpaths)
        across = sum(len(s) for s in content if s in previous_lines)
        previous_lines.update(content)
        prev_hits = (
            set(re.findall(r"(?:^|\s)([\w./-]+\.py)[:\s]", "\n".join(texts) + "\n"))
            if search
            else set()
        )
        if search and not read and nonempty:
            prev_hits.update(paths)
        yield [
            row["task"],
            row["effort"],
            row["turn"],
            len(batch),
            missing,
            errors,
            int(search),
            int(read),
            int(nonempty),
            int(exact),
            int(same),
            total,
            repeated,
            streak,
            quiet,
            int(follow),
            int(outside),
            int(bool(readpaths)),
            int(reread),
            across,
        ]
        seen.update(content)
        outputs.update(texts)
        pairs.update((c, v[0].strip()) for c, v in batch if v)


FIELDS = "task effort turn tools missing errors search read nonempty exact same chars repeated streak quiet follow outside pyread reread across".split()


def replication(folder):
    """Export counts per trial, excluding previous issues before reading results."""
    with (SAMPLES / "pi-effort.csv").open() as stream:
        exclude = {r["task"] for r in csv.DictReader(stream)}
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        "suite task rep requests observed inspect missing reread familiar quiet consecutive follow outside".split()
    )
    for suite in ("harness-four-1218", "ultra500-1221"):
        root = folder / suite
        workers = sorted((root / "run").glob("*/*/pi-minimal/worker.json"))
        for worker in workers:
            rep, task = worker.parts[-4:-2]
            if task in exclude:
                continue
            stats = json.loads(worker.read_text())["stats"]
            path = (
                Path(".local/state/delegate/transcripts")
                / stats["run_id"]
                / "events.jsonl"
            )
            events = root / "worker-home" / path
            if not archive_exists(events):
                events = Path.home() / path
            batches = list(turns(events))
            rows = [
                dict(
                    task=task, effort=suite, turn=i, phase=phase([c for c, _ in batch])
                )
                for i, batch in enumerate(batches, 1)
            ]
            data = [dict(zip(FIELDS, r, strict=True)) for r in features(rows, batches)]
            writer.writerow(
                [
                    suite,
                    task,
                    rep,
                    stats["requests"],
                    len(batches),
                    len(data),
                    sum(r["missing"] for r in data),
                    sum(r["reread"] for r in data),
                    sum(
                        r["reread"]
                        and r["chars"] >= 120
                        and r["across"] >= 0.8 * r["chars"]
                        for r in data
                    ),
                    sum(r["quiet"] > 0 for r in data),
                    sum(r["quiet"] >= 2 for r in data),
                    sum(r["follow"] for r in data),
                    sum(r["outside"] for r in data),
                ]
            )
        exclude.update(w.parts[-3] for w in workers)


def export(root):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(FIELDS)
    with (SAMPLES / "pi-phases.csv").open() as stream:
        for (task, effort), rows in groupby(
            csv.DictReader(stream), lambda r: (r["task"], r["effort"])
        ):
            worker = root / "1" / task / effort / "worker.json"
            key = json.loads(worker.read_text())["stats"]["run_id"]
            events = (
                Path.home() / ".local/state/delegate/transcripts" / key / "events.jsonl"
            )
            writer.writerows(features(rows, turns(events)))


def summarize():
    def key(r):
        return r["task"], r["effort"], r["turn"]

    with (SAMPLES / "pi-phases.csv").open() as stream:
        costs = {
            key(r): sum(
                int(r[k]) * p
                for k, p in [("uncached", 150), ("cached", 3), ("output", 600)]
            )
            for r in csv.DictReader(stream)
        }
    with (SAMPLES / "pi-navigation.csv").open() as stream:
        rows = [
            dict(
                r,
                **{
                    k: int(v)
                    for k, v in r.items()
                    if k not in ("task", "effort", "turn")
                },
            )
            for r in csv.DictReader(stream)
        ]
    for effort in ("high", "low"):
        total = sum(v for (_, e, _), v in costs.items() if e == effort)
        calls = [r for r in rows if r["effort"] == effort]
        print(effort, total, "missing", sum(r["missing"] for r in calls))
        for name, group in {
            "inspection": calls,
            "commands and results": [r for r in calls if r["same"]],
            "identical nonempty": [r for r in calls if r["exact"]],
            "empty": [r for r in calls if not r["nonempty"] and not r["missing"]],
            "error": [r for r in calls if r["errors"]],
            "overlap": [
                r
                for r in calls
                if r["chars"] >= 120 and r["repeated"] >= 0.8 * r["chars"]
            ],
            "broad": [r for r in calls if r["quiet"]],
            "consecutive": [r for r in calls if r["quiet"] >= 2],
            "follow": [r for r in calls if r["follow"]],
            "single follow": [
                r for r in calls if r["follow"] and r["tools"] == 1 and not r["search"]
            ],
            "follow or broad": [r for r in calls if r["follow"] or r["quiet"]],
            "familiar reread": [
                r
                for r in calls
                if r["reread"] and r["chars"] >= 120 and r["across"] >= 0.8 * r["chars"]
            ],
            "pyread": [r for r in calls if r["pyread"]],
            "reread": [r for r in calls if r["reread"]],
            "search": [r for r in calls if r["search"]],
            "repeat search": [
                r
                for r in calls
                if r["search"] and r["chars"] >= 120 and r["across"] >= 0.8 * r["chars"]
            ],
            "across": [
                r
                for r in calls
                if r["chars"] >= 120 and r["across"] >= 0.8 * r["chars"]
            ],
            "outside": [r for r in calls if r["outside"]],
            "outside late": [r for r in calls if r["outside"] and r["streak"] >= 6],
            "late": [r for r in calls if r["streak"] >= 6],
        }.items():
            spend = sum(costs[key(r)] for r in group)
            print(
                name,
                len(group),
                len({r["task"] for r in group}),
                round(100 * spend / total, 2),
            )


if __name__ == "__main__":
    if sys.argv[1:2] == ["replicate"]:
        replication(Path(sys.argv[2]))
    elif len(sys.argv) > 1:
        export(Path(sys.argv[1]))
    else:
        summarize()
