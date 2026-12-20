"""Reconcile frozen submissions against private wire archives and controls."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import math
import re

import adaptive_run as run
from boundary_report import read, digest, require
import focus_trace

FILES = (
    "events.jsonl",
    "trace/requests.jsonl",
    "trace/blobs.jsonl",
    "task.md",
    "prompt.md",
)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def wire(root, folder, i, w):
    stats = w["stats"]
    tr = focus_trace.ARCHIVE / stats["run_id"]
    hashes = {name: digest(tr / name) for name in FILES}
    with (tr / "trace/blobs.jsonl").open() as fp:
        items = {r["h"]: r["v"] for r in map(json.loads, fp)}
    with (tr / "trace/requests.jsonl").open() as fp:
        trace = list(map(json.loads, fp))
    timing = focus_trace.timing(trace, stats)
    with (tr / "events.jsonl").open() as fp:
        focus_trace.observations(map(json.loads, fp), stats)
    requests = [r for r in trace if r["kind"] == "request"]
    first = requests[0]
    fields = items[first["frame"]]
    require(
        fields["model"] == run.repair.REPORTED
        and fields["reasoning_effort"] == w["effort"]
        and not focus_trace.cache(trace)["prefix_changes"]
        and not stats["compactions"]
        and all(k in items for r in requests for k in r["add"]),
        "wrong provider request",
    )
    require(len(first["add"]) == 2, "wrong opening")
    system, user = [items[k] for k in first["add"]]
    require(
        system["role"] == "system"
        and user["role"] == "user"
        and system["content"].strip() == (tr / "prompt.md").read_text().strip()
        and user["content"].strip() == (tr / "task.md").read_text().strip(),
        "wrong messages",
    )
    normalized = re.sub(
        r"/private/tmp/adaptive-work-[\w-]+/project|/testbed",
        "{benchmark_workdir}",
        system["content"].strip(),
    )
    require(sha(normalized) == stats["system_sha256"], "unexpected system prompt")
    selected, _, row = run.worker.excerpt(root, w["task"], i)
    body = user["content"].strip()
    require(
        body.endswith((folder / "prompt.txt").read_text().strip())
        and selected
        and body.count(selected) == 1
        and len(selected.encode()) == row["bytes"],
        "unexpected memory or assignment",
    )
    require(
        hashes == {name: digest(tr / name) for name in FILES},
        "trace changed during audit",
    )
    return dict(
        model_s=timing["model_s"],
        gap_s=timing["gap_s"],
        first_input=timing["first_input"],
        trace=sha(json.dumps(hashes, sort_keys=True)),
        schema=sha(json.dumps(fields["tools"], sort_keys=True)),
    )


def check_outcome(outcome):
    for k in ("passed", "failed", "skipped"):
        require(
            isinstance(outcome[k], list)
            and all(isinstance(t, str) and t for t in outcome[k]),
            "test names",
        )
    flat = outcome["passed"] + outcome["failed"] + outcome["skipped"]
    require(flat and len(flat) == len(set(flat)), "empty or overlapping identities")


def result_ok(result, expected):
    require(
        math.isfinite(result["seconds"]) and result["seconds"] >= 0,
        "invalid check time",
    )
    if expected is None:
        require(
            result["rc"] in (0, 1, 2) and result["passed"] is (result["rc"] == 0),
            "feature verdict",
        )
    else:
        require(result["rc"] not in (124, 125, 126, 127, 137), "unavailable grader")
        check_outcome(expected)
        got = result["outcome"]
        if got is not None:
            check_outcome(got)
            require(result["rc"] == int(bool(got["failed"])), "contradictory status")
        passed = bool(
            got
            and not got["failed"]
            and result["rc"] == 0
            and set(expected["passed"]) <= set(got["passed"])
        )
        observed = bool(
            got and (passed or set(expected["passed"]) & set(got["failed"]))
        )
        require(
            result["passed"] is passed and result["observed"] is observed,
            "test disagreement",
        )
    return result["passed"]


def audit_row(root, folder, t, i, rec):
    w = read(folder / "worker.json")
    x = read(folder / "public.json")
    g = read(folder / "grade.json")
    stats = w["stats"]
    invalid = x["invalid"]
    require(
        g["binding"]
        == dict(
            frozen=digest(folder.parents[1] / "frozen.json"),
            record=rec,
            patch=w["patch"],
        ),
        "unbound grade",
    )
    checks = {}
    if "lang" not in i:
        checks = read(root / "control" / (t + ".json"))["grades"]

    def expected(k):
        return checks[k]["outcome"] if checks else None

    if invalid:
        require(
            x["result"] is None and g["result"] is None and g["passed"] is False,
            "invalid submission",
        )
    else:
        result_ok(x["result"], expected("reference"))
        require(g["passed"] is result_ok(g["result"], expected("gold")), "wrong grade")
    numeric = (
        "requests",
        "tools",
        "input",
        "output",
        "reasoning",
        "cached",
        "estimated_usd",
        "seconds",
    )
    row = dict(
        task=t,
        stage=w["stage"],
        gate=i.get("lang") or ("existing" if i["check"] == "existing" else "targeted"),
        public="invalid" if invalid else x["state"],
        full="invalid" if invalid else run.verdict(g["result"]),
        passed=g["passed"],
        invalid=invalid,
        run_id=rec["run_id"],
        started=w["started"],
        elapsed=round(w["elapsed"], 3),
        selection_s=w["memory"]["seconds"],
        memory_bytes=w["memory"]["bytes"],
        check_s=x["result"]["seconds"] if not invalid else 0,
        grade_s=g["result"]["seconds"] if not invalid else 0,
        patch=w["patch"],
        prompt=w["prompt"],
        memory=w["memory"]["excerpt"],
        worker=rec["worker"],
        check=rec["public"],
        grade=digest(folder / "grade.json"),
        **{k: stats[k] for k in numeric},
    )
    return row | wire(root, folder, i, w)


def export(root, panel, out):
    folder = root / panel
    tasks, plan = run.panel(root, panel)
    records = run.freeze(root, folder, tasks, plan, 2, False, False)
    rows = [
        audit_row(root, folder / r["task"] / r["stage"], r["task"], tasks[r["task"]], r)
        for r in records
    ]
    require(plan == run.panel(root, panel)[1], "changed experiment")
    out.parent.mkdir(exist_ok=True, parents=True)
    with out.open("w") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    run.write(
        out.with_suffix(".json"),
        dict(
            plan=plan,
            table=digest(out),
            frozen=digest(folder / "frozen.json"),
            export=digest(Path(__file__)),
            trace=digest(Path(focus_trace.__file__)),
        ),
    )
    print(panel, "exported", len(rows))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("panel", choices=["repairs", "features"])
    p.add_argument("out", type=Path)
    a = p.parse_args()
    export(a.root, a.panel, a.out)
