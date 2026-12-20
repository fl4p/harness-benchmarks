"""Measure whether a one-round effort advantage persisted on the same assignment."""

from collections import Counter, defaultdict
import json

import preflight_data as data
from preflight_interruptions import LEDGER, check
from preflight_report import historical, field, first_pass


def transitions(rows):
    by_task = defaultdict(dict)
    for r in rows:
        task = by_task[r["task"]]
        n = int(r["round"])
        data.require(n not in task, "duplicate round")
        lo, hi = (int(r[a + "_passed"]) for a in ("low", "high"))
        data.require(lo in (0, 1) and hi in (0, 1), "invalid outcome")
        task[n] = "tie" if hi == lo else "high" if hi else "low"
    data.require(
        by_task and all(set(t) == {1, 2, 3} for t in by_task.values()),
        "incomplete rounds",
    )
    result = {}
    for first in ("high", "low", "tie"):
        tasks = [t for t in by_task.values() if t[1] == first]
        counts = Counter(t[n] for t in tasks for n in (2, 3))
        result[first] = dict(
            tasks=len(tasks),
            later=dict(counts),
            same_all_three=sum(t[2] == t[3] == first for t in tasks),
        )
    return result


def main():
    rows, training = historical(data.DATA)
    earlier = [r for r in rows if r["source"] == "effort-transfer"]
    prior = data.read_csv(data.DATA / "preflight-prior.csv")
    raw = data.read_csv(data.DATA / "preflight-field.csv")
    field(raw, prior, training, 1, data.DATA)
    incidents = data.read_csv(data.DATA / LEDGER)
    check(incidents)
    first, _ = first_pass(raw, incidents, True)
    panels = dict(
        historical=earlier,
        code=[r for r in first if r["repo"] != "docs"],
        documentation=[r for r in first if r["repo"] == "docs"],
    )
    print(json.dumps({k: transitions(v) for k, v in panels.items()}, indent=2))


if __name__ == "__main__":
    main()
