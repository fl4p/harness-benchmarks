"""Export the native delegate trials without prompts or source, or replay their CSV."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics

from archive import open_text
from boundary_report import digest, require
from verify2_report import COUNT, DATA, write

NAME = "verification-launcher.csv"
ARMS = ("low-repair", "high-repair", "high-control")
FLAGS = ("public_pass", "replay_pass", "hidden_pass", "revision")
TIMES = ("selection_s", "process_s", "worker_s", "model_s", "gap_s", "usd")


def trace_data(attempt, row, assigned, memory):
    import focus_trace as ft

    home = ft.ARCHIVE / attempt["run_id"]
    meta = json.loads((home / "meta.json").read_text())
    effort = attempt["attempt_effort"]
    require(
        meta["status"] == "completed"
        and meta["benchmark"]
        and not meta["web_calls"]
        and meta["effort"] == effort
        and all(
            meta[k] == row["route"][k]
            for k in ("role", "prompt", "model", "provider", "web", "harness")
        )
        and all(
            meta[k] == attempt[k]
            for k in (*COUNT, "seconds", "estimated_usd", "run_id")
        ),
        "wrong launcher archive",
    )

    def records(name):
        with open_text(home / name) as stream:
            return list(map(json.loads, stream))

    trace = list(records("trace/requests.jsonl"))
    timing = ft.timing(trace, attempt)
    ft.observations(records("events.jsonl"), attempt)
    blobs = {x["h"]: x["v"] for x in records("trace/blobs.jsonl")}
    first = next(x for x in trace if x["kind"] == "request")
    frame = blobs[first["frame"]]
    system, user = (blobs[k] for k in first["add"])
    task = (home / "task.md").read_text().strip()
    require(
        frame["reasoning_effort"] == effort
        and frame["model"] == meta["model"]
        and not ft.cache(trace)["prefix_changes"]
        and system["content"].strip() == (home / "prompt.md").read_text().strip()
        and user["content"].strip() == task
        and (not memory or task.count(memory) == 1)
        and (assigned in task if attempt["retry_of"] else task.endswith(assigned)),
        "different memory, assignment or model request",
    )
    # Each fresh tree is named for the assigned arm. Only replace the two
    # absolute paths in FreeHand's generated environment header.
    for field in ("cwd", "git repository"):
        line = f"{field}: {row['route']['root']}\n"
        require(task.count(line) == 1, "unexpected checkout header")
        task = task.replace(line, f"{field}: {{checkout}}\n")
    return timing, hashlib.sha256(task.encode()).hexdigest()


def export(base):
    import verify2_native as native

    data, incomplete = native.collect(base, native.TASKS, ARMS)
    require(not incomplete, "missing launcher trial")
    rows = []
    for r in data:
        key, arm = r["task"], r["arm"]
        require(not r["unresolved"], "unresolved launcher trial")
        prep = base / "prepare" / key
        p = native.load(prep / "prepare.json")
        assigned = (prep / "assigned.md").read_text().strip()
        require(
            p["assigned_sha256"] == digest(prep / "assigned.md")
            and p["calibration_sha256"] == digest(base / (key + ".fresh"))
            and p["candidates"]
            == len(native.load(prep / "shortlist.json")["candidates"]),
            "changed preparation",
        )
        note = native.memory_path(base, key).read_text().strip() if r["memory"] else ""
        traces = [trace_data(a, r, assigned, note) for a in r["attempts"]]
        rows.append(
            dict(
                task=key,
                arm=arm,
                **{k: int(r[k]) for k in FLAGS},
                **{k: r["totals"][k] for k in COUNT},
                usd=r["estimated_usd"],
                selection_s=p["selection_s"],
                process_s=r["process_seconds"],
                worker_s=r["worker_seconds"],
                model_s=round(sum(x["model_s"] for x, _ in traces), 3),
                gap_s=round(sum(x["gap_s"] for x, _ in traces), 3),
                candidates=p["candidates"],
                memory=(r["memory"] or {}).get("sha256", ""),
                initial=traces[0][1],
                starter=p["starter"],
                runs=" ".join(a["run_id"] for a in r["attempts"]),
                receipt=digest(base / "runs" / key / arm / "result.json"),
            )
        )
    return rows


def replay(rows):
    tasks, ids = {}, set()
    grouped = {arm: [] for arm in ARMS}
    for row in rows:
        x = dict(row)
        task, arm = x["task"], x["arm"]
        for k in FLAGS + COUNT:
            x[k] = int(x[k])
        for k in TIMES:
            x[k] = float(x[k])
        runs = x["runs"].split()
        require(
            arm in grouped
            and task
            and all(x[k] in (0, 1) for k in FLAGS)
            and len(set(runs)) == len(runs) == 1 + x["revision"]
            and not ids.intersection(runs)
            and (
                arm != "high-control"
                or (not x["revision"] and x["public_pass"] == x["replay_pass"])
            )
            and all(math.isfinite(x[k]) and x[k] >= 0 for k in TIMES + COUNT)
            and x["requests"] >= len(runs)
            and x["input"] >= x["cached"]
            and x["output"] >= x["reasoning"]
            and x["worker_s"] <= x["process_s"] + 0.01
            and x["model_s"] + x["gap_s"] <= x["worker_s"] + 1,
            "inconsistent launcher row",
        )
        cost = (
            (x["input"] - x["cached"]) * 0.15 + x["cached"] * 0.003 + x["output"] * 0.60
        ) / 1e6
        require(round(cost, 9) == x["usd"] > 0, "mispriced launcher row")
        ids.update(runs)
        pair = tuple(
            x[k] for k in ("initial", "memory", "starter", "selection_s", "candidates")
        )
        require(tasks.setdefault(task, pair) == pair, "unmatched tasks")
        x["verified"] = all(x[k] for k in FLAGS[:3])
        x["elapsed"] = x["process_s"] + x["selection_s"]
        x["overhead"] = x["process_s"] - x["worker_s"]
        grouped[arm].append(x)

    result = {}
    for arm, trials in grouped.items():
        require(
            len(trials) == len(tasks) == 8
            and {t["task"] for t in trials} == set(tasks),
            "incomplete launcher panel",
        )
        totals = {
            k: round(sum(x[k] for x in trials), 9)
            for k in (*COUNT, *TIMES, *FLAGS, "verified", "elapsed", "overhead")
        }
        passed = totals["verified"]
        result[arm] = dict(
            **totals,
            n=len(trials),
            false_accepts=totals["public_pass"] - passed,
            disagreements=sum(x["public_pass"] != x["replay_pass"] for x in trials),
            usd_per_verified=totals["usd"] / passed if passed else None,
            seconds_per_verified=totals["elapsed"] / passed if passed else None,
            median_s=statistics.median(x["elapsed"] for x in trials),
            median_overhead_s=statistics.median(x["overhead"] for x in trials),
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--export", type=Path, metavar="BASE")
    args = p.parse_args()
    path = args.data / NAME
    if args.export:
        rows = export(args.export)
        result = replay(rows)
        write(path, rows)
    else:
        with path.open() as f:
            result = replay(csv.DictReader(f))
    print(json.dumps(result, indent=2, allow_nan=False))
