"""Audit the request pairs, reproduce the graded comparison, and export aggregates."""

import argparse
import csv
import json
from pathlib import Path
from statistics import median

import cross_run as run
import cross_stats
from four_report import METRICS


def collect(root):
    plan = list(
        run.schedule([r["id"] for r in json.loads(run.hs.CATALOG.read_text())["tasks"]])
    )
    meta = json.loads((root / "manifest.json").read_text())
    if meta != run.manifest(plan):
        raise ValueError("Manifest drift")
    rows = []
    requests = {}
    tasks = {}
    for key in plan:
        rep, task, arm = key
        folder = root / str(rep) / task / arm
        if not (folder / "result.json").exists():
            continue
        row = run.verified(folder, key)
        w = row["wire"]
        prompt = arm.split("-")[1]
        if (
            tasks.setdefault(task, w["task"]) != w["task"]
            or requests.setdefault((task, prompt), w["first_request"])
            != w["first_request"]
        ):
            raise ValueError(f"Different initial request {key}")
        stats = row["stats"]
        rows.append(
            dict(
                rep=rep,
                task=task,
                arm=arm,
                status=row["status"],
                passed=row["passed"],
                worker_s=row["worker_s"],
                tests_modified=row["tests_modified"],
                patch_sha256=row["patch_sha256"],
                first_sha256=w["first_request"],
                system_sha256=w["system"],
                task_sha256=w["task"],
                **{k: stats[k] for k in METRICS},
            )
        )
    return meta, rows


def materialize_costs(root, rows):
    """Preserve unknown charges and expose separate scenarios from completed Pi calls."""
    low, high = [], []
    for row in rows:
        amount = row["estimated_usd"]
        missing = row["requests"] - row["metered"]
        if amount is None:
            if (
                row["status"] != "timeout"
                or not row["arm"].startswith("pi-")
                or missing <= 0
            ):
                raise ValueError("Unresolved usage")
            folder = root / str(row["rep"]) / row["task"] / row["arm"]
            stats = json.loads((folder / "worker.json").read_text())["stats"]
            events = (
                run.rt.telemetry.transcript_dir(stats["run_id"], create=False)
                / "events.jsonl"
            )
            with events.open() as stream:
                usage = [
                    e["message"]["usage"]
                    for e in map(json.loads, stream)
                    if e["type"] == "message_end"
                    and e["message"]["role"] == "assistant"
                ]
            if len(usage) != row["metered"] or any(u["cacheWrite"] for u in usage):
                raise ValueError("Transcript does not account for metered calls")
            for k in ("input", "output", "cacheRead", "reasoning"):
                row["partial_" + k] = sum(u[k] for u in usage)
            cached = row["partial_cacheRead"]
            amount = run.rt.telemetry.estimate(
                dict(provider="fireworks", model=run.MODEL),
                dict(
                    requests=len(usage),
                    metered=len(usage),
                    input=row["partial_input"] + cached,
                    cached=cached,
                    output=row["partial_output"],
                ),
            )
        row["observed_usd"] = amount
        low.append(dict(row, estimated_usd=amount))
        # Stress scenario: bill an entire uncached context plus maximum reply per lost call.
        high.append(
            dict(
                row,
                estimated_usd=amount + missing * (1048576 * 0.15 + 384000 * 0.60) / 1e6,
            )
        )
    return low, high


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--export", type=Path, help="New basename for CSV and JSON")
    args = parser.parse_args()
    meta, rows = collect(args.root)
    print(
        len(rows),
        "graded",
        sum(r["requests"] for r in rows),
        "requests",
        sum(r["metered"] for r in rows),
        "metered",
    )
    for a in run.ARMS:
        sub = [r for r in rows if r["arm"] == a]
        if sub:
            print(
                a,
                sum(x["passed"] for x in sub),
                len(sub),
                median(x["worker_s"] for x in sub),
            )
    if args.export:
        low, high = materialize_costs(args.root, rows)
        summary = {
            "observed": cross_stats.summarize(low),
            "stress": cross_stats.summarize(high),
        }
        path = args.export.with_suffix(".csv")
        with path.open("x", newline="") as out:
            writer = csv.DictWriter(
                out, fieldnames=list(dict.fromkeys(k for row in rows for k in row))
            )
            writer.writeheader()
            writer.writerows(rows)
        meta["summary"] = summary
        meta["hashes"].update(
            {
                p.name: run.hs.digest(p)
                for p in (path, Path(__file__), Path(cross_stats.__file__))
            }
        )
        with args.export.with_suffix(".json").open("x") as out:
            print(json.dumps(meta, allow_nan=False, indent=2), file=out)


if __name__ == "__main__":
    main()
