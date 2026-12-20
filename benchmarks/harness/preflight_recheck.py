"""One offline hidden-test repeat per sealed submission. Never change the primary verdict."""

import argparse
from collections import Counter
from pathlib import Path
import time

from boundary_report import read, digest, require
import preflight_data as data
import preflight_grade as grade

TESTS = (
    "f2p_total",
    "p2p_total",
    "f2p_passed",
    "f2p_failed",
    "p2p_passed",
    "missing_f2p",
    "missing_p2p",
    "returncode",
    "apply_ok",
)


def classify(item, invalid, original, repeat):
    a, b = (grade.verdict(item, invalid, x) for x in (original, repeat))
    if invalid:
        return "invalid"
    if "unavailable" in (a, b):
        return "unavailable"
    if a != b:
        return "changed_verdict"
    return "same" if all(original[k] == repeat[k] for k in TESTS) else "changed_details"


def inspect(root, item, trial, folder, run):
    task, *arms = trial
    previous = grade.grade(root, item, trial, False)
    require(previous is not None, "no original grade")
    path = root / "workers" / task
    for arm in reversed(arms):
        work = path / arm
        record = read(work / "grade.json")
        old = record["result"]
        invalid = record["state"] == "invalid"
        binding = dict(
            link=record["link"],
            original=digest(work / "grade.json"),
            auditor=digest(Path(__file__)),
        )
        target = folder / f"{task}-{arm}.json"
        if run and not target.exists():
            patch = (work / "model.patch").read_bytes()
            require(
                data.sha(patch.decode()) == binding["link"]["patch"], "changed patch"
            )
            result = None if invalid else grade.hs.grade(item, patch.decode(), 300)
            grade.pinned(target, dict(binding=binding, result=result))
        receipt = read(target)
        require(receipt["binding"] == binding, "stale repeat")
        result = receipt["result"]
        label = classify(item, invalid, old, result)
        yield dict(
            task=task,
            effort=arm,
            run=previous[arm + "_run"],
            grade=binding["original"],
            patch=binding["link"]["patch"],
            original=record["state"],
            repeated=grade.verdict(item, invalid, result),
            comparison=label,
            seconds=result["grade_seconds"] if result else 0,
            receipt=digest(target),
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--run-tests", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--stop-starting", type=float)
    a = p.parse_args()
    grade.launch.register()
    items, order = grade.config(a.root, a.full)
    if a.run_tests:
        a.folder.mkdir(exist_ok=True, parents=True)
    rows = []
    for j, trial in enumerate(order, 1):
        t = trial[0]
        if not grade.control(a.root, t, items[t], wait=False):
            continue
        if a.stop_starting and time.time() >= a.stop_starting:
            break
        rows.extend(inspect(a.root, items[t], trial, a.folder, a.run_tests))
        print(j, t, *(r["comparison"] for r in rows[-2:]), flush=True)
    require(len(rows) == len({r["run"] for r in rows}) == 472, "incomplete second pass")
    data.write(a.out, rows)
    print(Counter(r["comparison"] for r in rows), sum(r["seconds"] for r in rows))


if __name__ == "__main__":
    from preflight_empty import installed

    with installed():
        main()
