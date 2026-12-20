"""Re-use the frozen repair suite and wire audit on the output-limit comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import re

from boundary_report import digest, read, require
import bundle_grade as audit
import limit_run as study

GRADER = digest(Path(__file__))
SED = re.compile(r"""\bsed\s+-n\s+['"]?(\d+),(\d+)p['"]?\s+['"]?([\w./-]+\.py)\b""")


def overlaps(command, following):
    """Literal sed ranges only. Count overlapping requests, not presumed intent."""
    for start, end, path in SED.findall(command):
        for a, b, target in SED.findall(following):
            if path == target and max(int(start), int(a)) <= min(int(end), int(b)):
                return True
    return False


def followups(directory, folder):
    with (directory / "trace/blobs.jsonl").open() as fp:
        blobs = {b["h"]: b["v"] for b in map(json.loads, fp)}
    with (directory / "trace/requests.jsonl").open() as fp:
        trace = list(map(json.loads, fp))
    actual = [
        blobs[h]["content"]
        for q in trace
        if q["kind"] == "request"
        for h in q["add"]
        if blobs[h]["role"] == "tool"
    ]
    usage = [q["usage"] for q in trace if q["kind"] == "response"]
    # Same reference as the preceding session affinity study, for sensitivity only.
    shortfall = sum(
        max(0, a["input_tokens"] - 130 - b["input_tokens_details"]["cached_tokens"])
        for a, b in zip(usage, usage[1:])
    )
    with (directory / "events.jsonl").open() as fp:
        events = list(map(json.loads, fp))
    require(
        actual == [e["result"] for e in events if e["type"] == "tool_end"],
        "displayed results changed",
    )
    turns = []
    for e in events:
        if e["type"] == "model_call":
            turns.append([])
        elif e["type"] == "tool_start":
            turns[-1].append(e["args"]["command"])
    calls = [
        (cmd, "\n".join(nxt))
        for current, nxt in zip(turns, turns[1:])
        for cmd in current
    ]
    with (folder / "lengths.jsonl").open() as fp:
        large = [
            (cmd, nxt)
            for (cmd, nxt), rec in zip(calls, map(json.loads, fp), strict=True)
            if rec["chars"] > 6000 and SED.search(cmd)
        ]
    return dict(
        cache_shortfall=shortfall,
        large_sed=len(large),
        overlap=sum(overlaps(cmd, nxt) for cmd, nxt in large),
    )


def export(previous, source, root, out, grade=False, jobs=2):
    issues, plan, records = study.experiment(previous, source, root, jobs)
    binding = dict(
        frozen=digest(root / "frozen.json"),
        grader=GRADER,
        wire=audit.GRADER,
        base_grader=audit.focus_grade.GRADER,
        trace=digest(Path(audit.focus_trace.__file__)),
        turns=digest(Path(audit.bundle_turns.__file__)),
    )

    def score(rec):
        task, arm = rec["task"], rec["arm"]
        d = study.folder(root, task, arm)
        info = read(d / "result.json")
        modified = audit.focus_grade.check_paths(info, audit.focus_grade.paths(d))
        metrics = audit.wire(d, rec, plan)
        metrics.update(followups(study.trial.base.TRANSCRIPTS / rec["run_id"], d))
        worker = read(d / "worker.json")["stats"]
        path = d / "limit-grade.json"
        if grade and not path.exists():
            g = study.trial.base.grade.grade(issues[task], d)
            g["passed"] = g["passed"] and not modified
            audit.focus_grade.validate(g, rec, issues[task], modified)
            study.trial.write_json(path, dict(binding=binding, grade=g))
            print("graded", task, arm, g["passed"], flush=True)
        data = read(path)
        require(data["binding"] == binding, "stale grade")
        g = data["grade"]
        audit.focus_grade.validate(g, rec, issues[task], modified)
        return {k: v for k, v in rec.items() if k not in ("trace", "evidence")} | dict(
            cohort=plan["cohorts"][task],
            effort=plan["effort"],
            grade=digest(path),
            passed=g["passed"],
            test_edits=modified,
            metered=worker["metered"],
            web_calls=worker["web_calls"],
            **metrics,
        )

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(score, records))
    require(
        len({(r["prefix"], r["frame"], r["schema"]) for r in rows}) == 1
        and digest(Path(__file__)) == GRADER
        and digest(root / "frozen.json") == binding["frozen"]
        and study.experiment(previous, source, root, jobs)[1:] == (plan, records),
        "evidence changed",
    )
    with out.open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    study.trial.write_json(
        out.with_suffix(".json"), dict(plan=plan, csv=digest(out), **binding)
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "source", "root", "out"):
        p.add_argument(name, type=Path)
    p.add_argument("--grade", action="store_true")
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    export(**vars(p.parse_args()))
