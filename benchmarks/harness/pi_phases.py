"""Offline cost attribution for the Pi effort study. No command text in exports."""

import csv
import json
from pathlib import Path
import re
import sys

import numpy as np

from archive import open_text

SAMPLES = Path(__file__).resolve().parents[2] / "docs/harness-samples"


def phase(commands):
    """Approximate the action chosen at the end of one response, including mixed batches."""
    if not commands:
        return "finish"
    text = "\n".join(commands)
    if re.search(
        r"""write_(text|bytes)|\.write\(|open\([^\n]*?,\s*["'][wax]|\bsed\s+-\w*i|apply_patch|\bpatch\s+-|\btee\s|(?:cat|echo|printf)[^\n]*?\s>+\s*(?!/dev/)""",
        text,
    ):
        return "edit"
    if re.search(
        r"\bpytest\b\s+(?:-|\w+/)|\b(?:tox|unittest|runtests\.py|bin/test)\b|\bgit diff|\bassert ",
        text,
    ):
        return "verify"
    if re.search(r"\bpython[0-9.]*\b\s+(?:-|\S+\.py)|\b(?:rm|mv|cp|mkdir|pip)\s", text):
        return "probe"
    return "inspect"


def export(root):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow("task effort turn phase uncached cached output reasoning".split())
    with (SAMPLES / "pi-effort.csv").open() as stream:
        trials = list(csv.DictReader(stream))
    incomplete = {r["task"] for r in trials if not r["estimated_usd"]}
    for trial in trials:
        task, effort = trial["task"], trial["effort"]
        if task in incomplete:
            continue
        worker = root / "1" / task / effort / "worker.json"
        key = json.loads(worker.read_text())["stats"]["run_id"]
        events = (
            Path.home() / ".local/state/delegate/transcripts" / key / "events.jsonl"
        )
        turn = 0
        with open_text(events) as stream:
            for line in stream:
                if '"message_end"' not in line:
                    continue
                event = json.loads(line)
                if (
                    event["type"] != "message_end"
                    or event["message"]["role"] != "assistant"
                ):
                    continue
                message = event["message"]
                usage = message["usage"]
                commands = [
                    item["arguments"]["command"]
                    for item in message["content"]
                    if item["type"] == "toolCall"
                ]
                turn += 1
                writer.writerow(
                    [
                        task,
                        effort,
                        turn,
                        phase(commands),
                        usage["input"],
                        usage["cacheRead"],
                        usage["output"],
                        usage.get("reasoning", 0),
                    ]
                )


def summarize(path):
    groups = {}
    with path.open() as stream:
        for row in csv.DictReader(stream):
            groups.setdefault((row["task"], row["effort"]), []).append(row)
    tasks = sorted({task for task, _ in groups})
    draws = np.random.default_rng(20261221).integers(
        len(tasks), size=(20000, len(tasks))
    )
    for subset in (
        "all",
        "inspect",
        "probe",
        "edit",
        "verify",
        "finish",
        "opening",
        "through_edit",
        "first_5",
    ):
        values = []
        for task in tasks:
            pair = []
            for effort in ("high", "low"):
                calls = groups[task, effort]
                n = len(calls)
                if subset == "opening":
                    n = next(
                        (i + 1 for i, c in enumerate(calls) if c["phase"] != "inspect"),
                        n,
                    )
                elif subset == "through_edit":
                    n = next(
                        (i + 1 for i, c in enumerate(calls) if c["phase"] == "edit"), n
                    )
                elif subset == "first_5":
                    n = 5
                elif subset != "all":
                    calls = [c for c in calls if c["phase"] == subset]
                calls = calls[:n]
                cost = sum(
                    150 * int(c["uncached"])
                    + 3 * int(c["cached"])
                    + 600 * int(c["output"])
                    for c in calls
                )
                pair.append([len(calls), sum(int(c["reasoning"]) for c in calls), cost])
            values.append(pair)
        a = np.array(values)
        if subset == "all":
            baseline = a[:, 0, 2]
        delta = a[:, 0, 2] - a[:, 1, 2]
        boot = 100 * delta[draws].sum(axis=1) / baseline[draws].sum(axis=1)
        print(
            subset,
            a.sum(axis=0).tolist(),
            round(100 * delta.sum() / baseline.sum(), 2),
            np.percentile(boot, [2.5, 97.5]).round(2),
        )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        export(Path(sys.argv[1]))
    else:
        summarize(SAMPLES / "pi-phases.csv")
