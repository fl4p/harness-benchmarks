"""Inventory sealed and outstanding starts independently of recovery or grading.

Use the control ledger, or the three planned field rounds, as the denominator.
This is a progress and cost audit. Only the full trace replays verify grades.
"""

import argparse
from collections import Counter
import json
from pathlib import Path

from boundary_report import read, require
import preflight_data as data
import preflight_interruptions as incidents


def schedule(base, field):
    if field:
        from preflight_rounds import order

        for n in (1, 2, 3):
            home = base if n == 1 else base / f"round-{n}"
            for task, a, b in order(n):
                yield n, task, (a, b), home / "runs" / task
    else:
        for x in data.read_csv(data.DATA / "preflight-controls.csv"):
            if x["eligible"] == "1":
                t = x["task"]
                a = x["first"]
                yield 1, t, (a, "high" if a == "low" else "low"), base / "workers" / t


def progress(folder, arm, field):
    pair = folder.parent / ("pair.json" if field else "submitted.json")
    status = "sealed" if pair.exists() else "started" if folder.exists() else "pending"
    if not folder.exists():
        require(status == "pending", "missing sealed attempt")
        return status, None
    if (folder / "grade.json").exists():
        require(status == "sealed", "unsealed grade")
        status = "grade_recorded"
    if field:
        if not (folder / "process.json").exists():
            return status, None
        from preflight_rounds import native

        _, receipts, _ = native.parse_stream((folder / "stderr").read_text())
        if len(receipts) != 1:
            return "check_receipts", None
        stats = receipts[0]
    else:
        if not (folder / "usage.json").exists():
            return status, None
        stats = read(folder / "usage.json")
    if stats.get("estimated_usd") is not None:
        checked = data.checked(stats)
        return status, (stats["run_id"], checked["usd"], 0)
    if not field and (folder / "worker.json").exists():
        record = read(folder / "worker.json")
        if record.get("timeout"):
            wire = record["wire"]
            return status, (stats["run_id"], wire["known_usd"], wire["missing"])
    return "check_unpriced", None


def inventory(base, field, ledger):
    incidents.check(ledger)
    original = {
        (int(x["round"]), x["task"], x["arm"]): x
        for x in ledger
        if (x["task"] == "units") == field
    }
    rows = []
    for n, t, arms, home in schedule(base, field):
        for a in arms:
            rec = original.pop((n, t, a), None)
            if rec:
                rows.append(
                    [
                        n,
                        t,
                        a,
                        "initial",
                        "transport",
                        rec["run"],
                        float(rec["known_usd"]),
                        int(rec["missing"]),
                    ]
                )
            status, meter = progress(home / a, a, field)
            rows.append(
                [
                    n,
                    t,
                    a,
                    "additional" if rec else "initial",
                    status,
                    *(meter or ("", None, None)),
                ]
            )
    require(not original, "unmapped incident")
    ids = [r[5] for r in rows if r[5]]
    require(len(ids) == len(set(ids)), "duplicate receipt")
    return dict(
        by_status=dict(Counter(r[4] for r in rows)),
        starts=sum(r[4] != "pending" for r in rows),
        known_usd=sum(r[6] or 0 for r in rows),
        unpriced_requests=sum(r[7] or 0 for r in rows),
        started_without_full_receipt=sum(
            r[4] != "pending" and r[6] is None for r in rows
        ),
        outstanding=[
            r[:5] for r in rows if r[4] not in ("grade_recorded", "transport")
        ],
        entries=rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("--field", action="store_true")
    args = p.parse_args()
    print(
        json.dumps(
            inventory(
                args.base, args.field, data.read_csv(data.DATA / incidents.LEDGER)
            ),
            allow_nan=False,
            indent=2,
        )
    )
