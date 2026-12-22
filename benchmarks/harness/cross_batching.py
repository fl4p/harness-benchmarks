"""Count actual tool starts by model turn in the archived prompt crossover."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from archive import open_text


def measure(folder):
    result = json.loads((folder / "result.json").read_text())
    stats = result["stats"]
    log = (
        Path.home()
        / ".local/state/delegate/transcripts"
        / stats["run_id"]
        / "events.jsonl"
    )
    batches = Counter()
    turns = 0
    with open_text(log) as stream:
        for line in stream:
            if not any(
                k in line
                for k in (
                    '"turn_start"',
                    '"model_call"',
                    '"tool_execution_start"',
                    '"tool_start"',
                )
            ):
                continue
            e = json.loads(line)
            if e["type"] in ("turn_start", "model_call"):
                turns += 1
            if e["type"] in ("tool_execution_start", "tool_start"):
                batches[turns] += 1
    if (
        sum(batches.values()) != stats["tools"]
        or 0 in batches
        or turns != stats["requests"]
    ):
        raise ValueError(
            (folder, turns, stats["requests"], sum(batches.values()), stats["tools"])
        )
    return dict(
        rep=result["rep"],
        task=result["task"],
        arm=result["arm"],
        status=result["status"],
        requests=turns,
        tools=stats["tools"],
        tool_turns=len(batches),
        multi=sum(n > 1 for n in batches.values()),
        extra=sum(n - 1 for n in batches.values()),
        opening_calls=batches[1],
    )


def decompose(rows, draws=10000):
    """Report compact minus Pi request counts by source, with paired issue intervals."""
    from random import Random
    from statistics import quantiles

    keys = [(r["task"], int(r["rep"]), r["arm"]) for r in rows]
    ids = {t for t, _, _ in keys}
    arms = ("pi-pi", "pi-compact", "fh-pi", "fh-compact")
    if (
        len(ids) != 36
        or len(keys) != 432
        or set(keys) != {(t, i, a) for t in ids for i in (1, 2, 3) for a in arms}
    ):
        raise ValueError("Missing or repeated crossover trials")
    by_task = {}
    for r in rows:
        prompt = r["arm"].split("-")[1]
        cells = by_task.setdefault(r["task"], [Counter(), Counter()])
        cells[int(prompt == "compact")].update(
            {
                k: int(r[k])
                for k in ("requests", "tools", "extra", "multi", "tool_turns")
            }
        )

    def contrasts(sample):
        pi, compact = [
            sum((by_task[t][i] for t in sample), Counter()) for i in range(2)
        ]
        return dict(
            requests=compact["requests"] - pi["requests"],
            fewer_tools=compact["tools"] - pi["tools"],
            additional_batched_calls=pi["extra"] - compact["extra"],
            multi_rate_pp=100
            * (
                pi["multi"] / pi["tool_turns"]
                - compact["multi"] / compact["tool_turns"]
            ),
        )

    ids = sorted(by_task)
    rng = Random(20261218)
    sims = [contrasts(rng.choices(ids, k=len(ids))) for _ in range(draws)]
    result = {}
    for k, v in contrasts(ids).items():
        bounds = quantiles([s[k] for s in sims], n=40, method="inclusive")
        result[k] = dict(estimate=v, ci95=[bounds[0], bounds[-1]])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    plan = json.loads((args.root / "manifest.json").read_text())["plan"]
    rows = [measure(args.root / str(rep) / task / arm) for rep, task, arm in plan]
    summary = decompose(rows)
    with args.csv.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary, indent=2))
