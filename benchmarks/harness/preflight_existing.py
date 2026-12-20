"""Run unmodified repository tests on the original patches with privileged file selection."""

import argparse
from pathlib import Path
import time

from boundary_report import digest, read, require
import historical_suite as hs
from preflight_controls import config, control, pinned
import preflight_data as data
from preflight_interruptions import LEDGER, check
from preflight_report import first_pass

FRESH = "preflight-fresh.csv"


def evaluate(repo, record, baseline=None):
    """Distinguish observed failures from missing commands or missing test identities."""
    rc = record["returncode"]
    before, ready, after = record["output"].partition(hs.READY + "\n")
    _, marker, tests = after.partition(hs.MARKER + "\n")
    results = hs.historical_results.parse(repo, tests)
    passed = {k for k, v in results.items() if v == "pass"}
    failed = {k for k, v in results.items() if v in ("fail", "error")}
    if not ready or not marker:
        state = "unavailable"
    elif rc == 1 and failed:
        state = "red"
    elif rc != 0 or failed or not passed or "ambiguous" in results.values():
        state = "unavailable"
    elif baseline is not None and not baseline <= passed:
        state = "missing"
    else:
        state = "green"
    return state, passed, len(failed)


def exercise(folder, item, patch, link, run, stop):
    target = folder / f"{link['task']}-{link['arm']}.json"
    if run and not target.exists():
        start = time.monotonic()
        require(stop is None or time.time() < stop, "stop starting new tests")
        # No regression diff or new fixtures. Keep only the test command.
        code, output = hs.execute(item | dict(test_patch=""), patch, 300)
        pinned(
            target,
            dict(
                link=link,
                returncode=code,
                output=output,
                seconds=round(time.monotonic() - start, 3),
            ),
        )
    record = read(target)
    require(
        record["link"] == link and 0 < record["seconds"] < float("inf"),
        "stale test receipt",
    )
    return record, digest(target)


def original():
    incidents = data.read_csv(data.DATA / LEDGER)
    check(incidents)
    _, clean = first_pass(data.read_csv(data.DATA / FRESH), incidents)
    require(len(clean) == len({x["task"] for x in clean}) == 231, "wrong task panel")
    return clean


def trial(a, item, row, arms, plan):
    t = row["task"]
    baseline = None
    for arm in ("base", *arms):
        link = dict(plan=plan, task=t, arm=arm)
        patch = ""
        if arm != "base":
            folder = a.root / "workers" / t / arm
            link.update(
                run=row[arm + "_run"],
                patch=row[arm + "_patch"],
                grade=row[arm + "_grade"],
            )
            require(
                digest(folder / "grade.json") == link["grade"]
                and digest(folder / "model.patch") == link["patch"],
                "changed patch or grade",
            )
            patch = (folder / "model.patch").read_bytes().decode()
            if row[arm + "_state"] == "invalid":
                yield dict(task=t, arm=arm, status="invalid")
                continue
            if baseline is None:
                yield dict(task=t, arm=arm, status="no_base")
                continue
            require(patch.strip(), "empty patch")
        record, receipt = exercise(a.folder, item, patch, link, a.run, a.stop_starting)
        state, passed, failed = evaluate(item["repo"], record, baseline)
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
        if arm == "base" and state == "green":
            baseline = passed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--run", action="store_true")
    p.add_argument("--stop-starting", type=float)
    a = p.parse_args()
    items, order = config(a.root, a.full)
    panel = original()
    plan = dict(
        control=digest(a.root / "plan.json"),
        auditor=digest(Path(__file__)),
        pairs=digest(data.DATA / FRESH),
        incidents=digest(data.DATA / LEDGER),
    )
    if a.run:
        a.folder.mkdir(parents=True, exist_ok=True)
    schedule = {t: arms for t, *arms in order}
    out = []
    for j, row in enumerate(panel, 1):
        t = row["task"]
        arms = schedule[t]
        require(arms[0] == row["first"] and control(a.root, t, items[t]), "wrong base")
        group = list(trial(a, items[t], row, arms, plan))
        out.extend(group)
        print(j, t, *(r["arm"] + "=" + r["status"] for r in group), flush=True)
    require(len(out) == 693, "incomplete panel")
    data.write(a.out, out)


if __name__ == "__main__":
    main()
