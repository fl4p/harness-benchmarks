"""Reconcile the complete FreeHand field matrix with grades, wire hashes and traces."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

import field_run as field
from archive import open_text
from field_run import run
from four_report import METRICS


def trace(stats):
    path = run.rt.telemetry.transcript_dir(stats["run_id"], create=False)
    with open_text(path / "trace/requests.jsonl") as stream:
        calls = [
            e
            for e in map(json.loads, stream)
            if e["kind"] == "response" and e.get("usage")
        ]
    usage = [e["usage"] for e in calls]
    if not usage or len(usage) != stats["metered"] or calls[0]["n"] != 1:
        raise ValueError(f"Incomplete meter trace {path}")
    totals = dict(
        input=sum(u["input_tokens"] for u in usage),
        cached=sum(u["input_tokens_details"]["cached_tokens"] for u in usage),
        output=sum(u["output_tokens"] for u in usage),
    )
    if stats["requests"] == stats["metered"] and any(
        stats[k] != v for k, v in totals.items()
    ):
        raise ValueError(f"Different token counts {path}")
    price = run.rt.telemetry.estimate(
        dict(provider="fireworks", model=run.MODEL),
        dict(**totals, requests=len(usage), metered=len(usage)),
    )
    if price is None or (
        stats["estimated_usd"] is not None and price != stats["estimated_usd"]
    ):
        raise ValueError(f"Different cost {path}")
    batches = Counter()
    turn = labels = label_words = 0
    with open_text(path / "events.jsonl") as stream:
        for event in map(json.loads, stream):
            if event["type"] == "model_call":
                turn += 1
            if event["type"] == "tool_start":
                batches[turn] += 1
                label = (event["args"].get("description") or "").strip()
                labels += bool(label)
                label_words += len(label.split())
    if turn != stats["requests"] or 0 in batches:
        raise ValueError(f"Missing or unexpected turn markers {path}")
    if sum(batches.values()) != stats["tools"]:
        raise ValueError(f"Tool count mismatch {path}")
    return dict(
        observed_usd=price,
        first_input=usage[0]["input_tokens"],
        labels=labels,
        label_words=label_words,
        tool_turns=len(batches),
        multi=sum(v > 1 for v in batches.values()),
        opening_calls=batches[1],
        observed_input=totals["input"],
        observed_cached=totals["cached"],
        observed_output=totals["output"],
    )


def collect(root):
    field.configure()
    instances = run.hs.load(run.swe.DEFAULT_PARQUET)
    plan = list(field.schedule(instances))
    if json.loads((root / "manifest.json").read_text()) != field.manifest(plan):
        raise ValueError("Manifest drift")
    rows = []
    for key in plan:
        rep, task, arm = key
        folder = root / str(rep) / task / arm
        row = run.verified(folder, key)
        inst = instances[task]
        brief = run.swe.PROMPT_CONTAINER_TMPL.format(
            repo=inst["repo"],
            instance_id=task,
            problem_statement=inst["problem_statement"],
        )
        if (folder / "task.txt").read_text() != run.PREFIX + brief.replace(
            "\r\n", "\n"
        ).rstrip():
            raise ValueError(f"Different task {key}")
        stats = row["stats"]
        rows.append(
            dict(
                rep=rep,
                task=task,
                arm=arm,
                passed=int(row["passed"]),
                status=row["status"],
                worker_s=row["worker_s"],
                tests_modified=row["tests_modified"],
                patch_sha256=row["patch_sha256"],
                first_sha256=row["wire"]["first_request"],
                **{k: stats[k] for k in METRICS},
                **trace(stats),
            )
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    rows = collect(args.root)
    with args.csv.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
