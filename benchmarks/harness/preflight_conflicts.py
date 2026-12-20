"""Look for the same failing tests on the reference fixes of red worker cases."""

import argparse
from pathlib import Path
import re

from boundary_report import digest, read, require
import preflight_data as data
from preflight_existing import config, evaluate, exercise, hs, original
from preflight_existing_report import tally


def failures(repo, record):
    _, marker, text = record["output"].partition(hs.MARKER + "\n")
    require(marker and record["returncode"] == 1, "not a test failure")
    if repo != "sympy/sympy":
        sections = re.split(
            r"(?m)^=+ short test summary info =+\s*$",
            hs.historical_results._strip_ansi(text),
        )
        if len(sections) < 2:
            return None
        text = sections[-1]
    seen = hs.historical_results.parse(repo, text)
    return {k for k, v in seen.items() if v in ("fail", "error")} or None


def conflicts(a):
    items, _ = config(a.root, a.full)
    panel = original()
    rows = data.read_csv(a.existing)
    tally(panel, rows)
    by = {(r["task"], r["arm"]): r for r in rows}

    def load(t, arm):
        path = a.folder / f"{t}-{arm}.json"
        require(digest(path) == by[t, arm]["receipt"], "stale worker result")
        return read(path)

    for row in panel:
        t = row["task"]
        red = [arm for arm in ("low", "high") if by[t, arm]["status"] == "red"]
        if not red:
            continue
        item = items[t]
        repo = item["repo"]
        base, passed, _ = evaluate(repo, load(t, "base"))
        require(base == "green", "unverified baseline")
        link = dict(
            plan=digest(a.root / "plan.json"),
            auditor=digest(Path(__file__)),
            executor=digest(Path(__file__).with_name("preflight_existing.py")),
            task=t,
            arm="reference",
            patch=data.sha(item["patch"]),
        )
        ref, receipt = exercise(
            a.folder, item, item["patch"], link, a.run, a.stop_starting
        )
        state, _, count = evaluate(repo, ref, passed)
        reference = failures(repo, ref) if state == "red" else set()
        for arm in red:
            record = load(t, arm)
            require(evaluate(repo, record, passed)[0] == "red", "worker mismatch")
            worker = failures(repo, record)
            verified = (
                worker is not None
                and len(worker) == int(by[t, arm]["failed"])
                and reference is not None
                and len(reference) == count
                and state in ("green", "red")
            )
            yield dict(
                task=t,
                arm=arm,
                hidden=row[arm + "_state"],
                worker_failed=by[t, arm]["failed"],
                reference=state,
                reference_failed=count,
                shared=len(worker & reference) if verified else "",
                reference_s=ref["seconds"],
                receipt=receipt,
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "full", "folder", "existing"):
        p.add_argument(name, type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--run", action="store_true")
    p.add_argument("--stop-starting", type=float)
    a = p.parse_args()
    rows = list(conflicts(a))
    require(rows, "no conflicts to check")
    data.write(a.out, rows)
    print(len(rows), "red attempts on", len({x["task"] for x in rows}), "issues")
