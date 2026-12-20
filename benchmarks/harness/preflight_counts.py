"""Publish paired hidden-test counts without raw console logs or assignment text."""

import argparse
from collections import Counter
import json
from pathlib import Path

from boundary_report import read, digest, require
import preflight_data as data

COUNTS = "preflight-counts.csv"
METRICS = (
    "returncode",
    "f2p_total",
    "f2p_passed",
    "f2p_failed",
    "p2p_total",
    "p2p_passed",
)


def extract(root, replay, ledger):
    rows = []
    for r in ledger:
        t, effort = r["task"], r["effort"]
        original = root / "workers" / t / effort / "grade.json"
        second = replay / f"{t}-{effort}.json"
        require(
            digest(original) == r["grade"] and digest(second) == r["receipt"],
            "grade digest mismatch",
        )
        first, repeat = read(original), read(second)
        require(
            first["link"] == repeat["binding"]["link"]
            and first["link"]["run"] == r["run"]
            and repeat["binding"]["original"] == r["grade"],
            "wrong grade binding",
        )
        if r["original"] == "invalid":
            require(
                first["result"] is repeat["result"] is None,
                "invalid submission was tested",
            )
            continue
        row = dict(task=t, effort=effort, run=r["run"])
        for name, result in (
            ("original", first["result"]),
            ("repeat", repeat["result"]),
        ):
            require(
                result["apply_ok"] and not result["infrastructure_error"],
                "unverified tests",
            )
            row.update({name + "_" + k: result[k] for k in METRICS})
        rows.append(row)
    return rows


def summarize(ledger, rows, controls):
    expected = {r["run"]: r for r in ledger if r["original"] != "invalid"}
    require(
        len(expected) == len(rows) == 468 and len(ledger) == 472, "incomplete counts"
    )
    counts = Counter()
    for r in rows:
        rec = expected.pop(r["run"])
        base = controls[r["task"]]
        values = tuple(int(r["original_" + k]) for k in METRICS)
        require(
            (r["task"], r["effort"]) == (rec["task"], rec["effort"])
            and values == tuple(int(r["repeat_" + k]) for k in METRICS),
            "replay differs",
        )
        code, targets, fixed, failed, preserved, kept = values
        require(
            targets == int(base["base_f2p_total"]) == fixed + failed > 0
            and preserved == int(base["base_p2p_total"]) > 0
            and 0 <= fixed <= targets
            and 0 <= kept <= preserved
            and code in (0, 1),
            "count drift",
        )
        success = code == 0 and failed == 0 and kept == preserved
        require(
            rec["original"] == rec["repeated"] == ("pass" if success else "fail"),
            "verdict drift",
        )
        if success:
            counts["pass"] += 1
        elif failed:
            counts[
                "target_and_preservation" if kept < preserved else "target_only"
            ] += 1
        else:
            counts["preservation_only" if kept < preserved else "other_test_exit"] += 1
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--extract", nargs=2, type=Path, metavar=("ROOT", "REPLAY"))
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if bool(a.extract) != bool(a.out):
        p.error("use --extract and --out together")
    ledger = data.read_csv(data.DATA / "preflight-recheck.csv")
    controls = {
        r["task"]: r
        for r in data.read_csv(data.DATA / "preflight-controls.csv")
        if r["eligible"] == "1"
    }
    rows = (
        extract(*a.extract, ledger) if a.extract else data.read_csv(data.DATA / COUNTS)
    )
    print(json.dumps(summarize(ledger, rows, controls), indent=2))
    if a.out:
        data.write(a.out, rows)
