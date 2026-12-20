"""Sensitivity check for nested output on 30 previously unavailable pytest bases."""

import argparse
import json
from pathlib import Path
import re

from boundary_report import digest, read, require
import preflight_data as data
from preflight_existing import config, evaluate, exercise, hs, original
from preflight_existing_report import EXISTING, tally

OUTER = "preflight-outer.csv"


def outer(record):
    prefix, marker, text = record["output"].partition(hs.MARKER + "\n")
    summaries = re.split(
        r"(?m)^=+ short test summary info =+\s*$",
        hs.historical_results._strip_ansi(text),
    )
    return record | dict(
        output=prefix + marker + (summaries[-1] if len(summaries) > 1 else "")
    )


def sample():
    rows = data.read_csv(data.DATA / EXISTING)
    panel = original()
    tally(panel, rows)
    bases = {
        r["task"]: r
        for r in rows
        if r["arm"] == "base" and r["status"] == "unavailable" and r["code"] == "0"
    }
    require(
        len(bases) == 30 and all(t.startswith("pytest-dev__pytest-") for t in bases),
        "unexpected exclusions",
    )
    return [r for r in panel if r["task"] in bases], bases


def run(a, panel, bases):
    items, _ = config(a.root, a.full)
    binding = dict(
        plan=digest(a.root / "plan.json"),
        auditor=digest(Path(__file__)),
        executor=digest(Path(__file__).with_name("preflight_existing.py")),
    )
    for row in panel:
        t = row["task"]
        item = items[t]
        baseline = None
        for arm in ("base", row["first"], "low" if row["first"] == "high" else "high"):
            if arm == "base":
                path = a.folder / f"{t}-base.json"
                receipt = digest(path)
                require(receipt == bases[t]["receipt"], "wrong baseline")
                record = read(path)
            else:
                folder = a.root / "workers" / t / arm
                patch = folder / "model.patch"
                require(
                    row[arm + "_state"] in ("pass", "fail", "invalid")
                    and digest(patch) == row[arm + "_patch"]
                    and digest(folder / "grade.json") == row[arm + "_grade"],
                    "invalid selection",
                )
                if row[arm + "_state"] == "invalid":
                    yield dict(
                        task=t,
                        arm=arm,
                        status="invalid",
                        passed="",
                        failed="",
                        missing="",
                        code="",
                        seconds="",
                        receipt="",
                    )
                    continue
                link = dict(
                    **binding,
                    task=t,
                    arm=arm,
                    patch=digest(patch),
                    run=row[arm + "_run"],
                    base=bases[t]["receipt"],
                )
                record, receipt = exercise(
                    a.folder,
                    item,
                    patch.read_bytes().decode(),
                    link,
                    a.run,
                    a.stop_starting,
                )
            state, passed, failed = evaluate(item["repo"], outer(record), baseline)
            yield dict(
                task=t,
                arm=arm,
                status=state,
                passed=len(passed),
                failed=failed,
                missing=len(baseline - passed) if baseline is not None else 0,
                code=record["returncode"],
                seconds=record["seconds"],
                receipt=receipt,
            )
            if arm == "base":
                require(state == "green", "no working outer summary")
                baseline = passed
        print(t, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "full", "folder"):
        p.add_argument(name, type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--run", action="store_true")
    p.add_argument("--stop-starting", type=float)
    a = p.parse_args()
    panel, bases = sample()
    results = list(run(a, panel, bases))
    print(json.dumps(tally(panel, results), indent=2))
    data.write(a.out, results)
