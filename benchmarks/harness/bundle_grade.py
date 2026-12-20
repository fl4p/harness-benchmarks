"""Audit model turns and grade each frozen Bash grouping panel in offline guests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import shlex

from boundary_report import digest, read, require
import bundle_run as trial
import bundle_turns
import focus_grade
import focus_trace

GRADER = digest(Path(__file__))
READS = frozenset(
    "rg grep egrep fgrep sed awk cat head tail nl ls find fd wc less more tree cut".split()
)


def grouped(command):
    """Proxy for multiple reads, excluding pipeline filters. Never execute commands."""
    if "<<" in command:
        return None
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    # Preserve newlines between commands. Quoted and unquoted comment markers
    # can be indistinguishable after tokenization, so leave those calls unclassified.
    lexer.commenters = ""
    start = True
    sed = False
    pipeline = False
    hits = 0
    try:
        for token in lexer:
            if token.startswith("#"):
                return None
            if token and all(c in ";&|\n" for c in token):
                if token.strip("\n") or not pipeline:
                    pipeline = token.rstrip("\n") in ("|", "|&")
                    start = not pipeline
                sed = False
            elif start:
                hits += token in READS
                sed = token == "sed"
                start = False
            elif pipeline:
                pipeline = False
            elif sed and (
                token.startswith("--in-place")
                or (token.startswith("-") and "i" in token)
            ):
                return None
    except ValueError:
        return None
    return hits >= 2


def observations(path, rec):
    with path.open() as fp:
        events = [
            e
            for e in map(json.loads, fp)
            if e["type"] in ("model_call", "tool_start", "tool_end")
        ]
    counts = bundle_turns.summarize(events, rec["requests"], rec["tools"])
    classified = [
        grouped(e["args"]["command"]) for e in events if e["type"] == "tool_start"
    ]
    return dict(
        **counts,
        grouped_calls=classified.count(True),
        unclassified=classified.count(None),
    )


def wire(folder, rec, plan):
    archive = trial.base.TRANSCRIPTS / rec["run_id"]
    blob = archive / "trace/blobs.jsonl"
    require(digest(blob) == rec["trace"]["trace/blobs.jsonl"], "changed request bodies")
    with blob.open() as fp:
        items = {e["h"]: e["v"] for e in map(json.loads, fp)}
    info = focus_trace.measure(folder, rec)
    require(not info["prefix_changes"], "changed request prefix")
    with (archive / "trace/requests.jsonl").open() as fp:
        requests = [e for e in map(json.loads, fp) if e["kind"] == "request"]
    first = requests[0]
    fields = items[first["frame"]]
    require(
        fields["model"] == plan["model"]
        and fields["reasoning_effort"] == plan["effort"],
        "wrong wire route",
    )
    require(
        len(first["add"]) == 2 and all(k in items for q in requests for k in q["add"]),
        "missing messages",
    )
    for key, role, name in zip(
        first["add"], ("system", "user"), ("prompt.md", "task.md")
    ):
        m = items[key]
        require(
            m["role"] == role
            and m["content"].strip() == (archive / name).read_text().strip(),
            "wrong recorded prompt",
        )
    turns = observations(archive / "events.jsonl", rec)
    schema = hashlib.sha256(
        json.dumps(fields["tools"], sort_keys=True).encode()
    ).hexdigest()
    return dict(**info, **turns, frame=first["frame"], schema=schema)


def export(previous, source, root, effort, jobs, out, execute):
    issues, plan, records = trial.experiment(previous, source, root, effort)
    binding = dict(
        frozen=digest(root / "frozen.json"),
        grader=GRADER,
        base_grader=focus_grade.GRADER,
    )

    def score(rec):
        task = rec["task"]
        d = trial.base.folder(root, task, rec["arm"], effort)
        info = read(d / "result.json")
        modified = focus_grade.check_paths(info, focus_grade.paths(d))
        metrics = wire(d, rec, plan)
        worker = read(d / "worker.json")["stats"]
        path = d / "bundle-grade.json"
        if execute and not path.exists():
            grade = trial.base.grade.grade(issues[task], d)
            grade["passed"] = grade["passed"] and not modified
            focus_grade.validate(grade, rec, issues[task], modified)
            trial.write_json(path, dict(binding=binding, grade=grade))
            print("graded", task, rec["arm"], flush=True)
        data = read(path)
        require(data["binding"] == binding, "stale grade")
        grade = data["grade"]
        focus_grade.validate(grade, rec, issues[task], modified)
        return {k: v for k, v in rec.items() if k not in ("trace", "evidence")} | dict(
            cohort=plan["cohorts"][task],
            effort=effort,
            grade=digest(path),
            passed=grade["passed"],
            test_edits=modified,
            metered=worker["metered"],
            web_calls=worker["web_calls"],
            **metrics,
        )

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(score, records))
    require(
        len({(r["prefix"], r["frame"], r["schema"]) for r in rows}) == 1,
        "request drift",
    )
    require(
        digest(Path(__file__)) == GRADER
        and digest(root / "frozen.json") == binding["frozen"]
        and trial.experiment(previous, source, root, effort)[1:] == (plan, records),
        "changed during grading",
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    trial.write_json(
        out.with_suffix(".json"),
        dict(
            plan=plan,
            csv=digest(out),
            **binding,
            turns=digest(Path(bundle_turns.__file__)),
            trace=digest(Path(focus_trace.__file__)),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("effort", choices=trial.SEEDS)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--grade", action="store_true")
    args = p.parse_args()
    export(
        args.previous,
        args.source,
        args.root,
        args.effort,
        args.jobs,
        args.csv,
        args.grade,
    )
