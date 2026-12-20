"""Audit strategy trials, join blinded grades and report incremental coverage."""

import argparse
import ast
from collections import Counter
import csv
from decimal import Decimal
import json
import math
from pathlib import Path
import re
from statistics import median

from paired_export import check
import patch_cases
from patch_models_score import content_text, grade, load_csv, partial_metrics
import patch_review
from patch_score import read, validate_grade
import patch_strategies as study
import price
import run


def validate_design(m):
    base = study.baseline()
    check(
        m["fixtures"] == base["fixtures"]
        and m["astra_sha256"] == base["scores_sha256"]
        and m["timeout"] == study.TIMEOUT
        and m["concurrency"] == study.JOBS
        and m["seed"] == study.SEED,
        "design changed",
    )


def changed_functions(work):
    """Match calls to functions containing an added line of production code."""
    names = set()
    for part in (work / "change.diff").read_text().split("diff --git ")[1:]:
        lines = part.splitlines()
        path = lines[0].split()[1]
        if not path.endswith(".py") or not (work / path).is_file():
            continue
        additions = set()
        line = None
        for s in lines[1:]:
            if s.startswith("@@ "):
                line = int(s.split()[2].split(",")[0])
            elif line is not None and s.startswith((" ", "+")):
                if s.startswith("+"):
                    additions.add(line)
                line += 1
        for f in ast.walk(ast.parse((work / path).read_text())):
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                f.lineno <= i <= f.end_lineno for i in additions
            ):
                names.add(path.removeprefix("src/") + ":" + f.name)
    return names


def probe_stats(log, work):
    commands = [e["args"]["command"] for e in log if e["type"] == "tool_start"]
    results = [e["result"] for e in log if e["type"] == "tool_end"]
    changed = changed_functions(work)
    calls = passed = exercised = 0
    for cmd, out in zip(commands, results, strict=True):
        if ".tmp/probe" not in cmd:
            continue
        calls += 1
        matches = re.findall(r"^PROBE_OK(?: ([^\n]*))?$", out, re.MULTILINE)
        if matches and re.search(r"\[exit 0, [^\n]+\]\s*$", out):
            passed += 1
            exercised += bool(changed.intersection(" ".join(matches).split()))
    return dict(probe_calls=calls, probe_ok=passed, changed_calls=exercised)


def audit(d, job, expected):
    rc, wall = read(d / "result")
    check(
        read(d / "record.json") == dict(job, source=expected, result=[rc, wall]),
        "changed record",
    )
    key = job["strategy"]
    check(
        (d / "sandbox.sb").read_text() == study.policy(d, key), "sandbox policy changed"
    )
    if key == "executable":
        check((d / "work/.tmp/probe").read_text() == study.PROBE, "probe changed")
    log = list(run.lines(d / "log"))
    check(
        any(
            "change.diff" in e["args"]["command"]
            for e in log
            if e["type"] == "tool_start"
        ),
        "diff not inspected",
    )
    (trace,) = (d / "fh/trace").iterdir()
    events = list(run.lines(trace / "requests.jsonl"))
    requests = [e for e in events if e["kind"] == "request"]
    responses = [e for e in events if e["kind"] == "response"]
    check(
        len(requests) == len(responses) + int(rc == 124) and responses, "missing trace"
    )
    check(
        all(a["ok"] is True and a["n"] == q["n"] for q, a in zip(requests, responses)),
        "failed response",
    )
    blobs = {x["h"]: x["v"] for x in run.lines(trace / "blobs.jsonl")}
    first = [blobs[k] for k in requests[0]["add"]]
    check(
        any(
            e.get("role") == "user"
            and any(study.PROMPTS[key] in t for t in content_text(e["content"]))
            for e in first
        ),
        "wrong prompt",
    )
    if rc == 124:
        check(
            wall >= study.TIMEOUT and patch_cases.fingerprint(d / "work") == expected,
            "bad timeout",
        )
        metrics = partial_metrics(d, trace, requests, responses)
        row = dict(
            job,
            status="timeout",
            wall_s=wall,
            answer_sha256="",
            requests=len(requests),
            **metrics,
        )
        # No final session event exists at a hard timeout. Verify every request,
        # including the one with no corresponding response, against its wire frame.
        for request in requests:
            frame = blobs[request["frame"]]
            check(
                frame["model"] == run.ASTRA
                and frame["reasoning"]["effort"] == "medium",
                "unexpected route",
            )
        row.update(price.price(row))
        text = None
    else:
        row, text = patch_review.inspect(d, job, expected)
        row["status"] = "done"
    check(row["tools"] == sum(e["type"] == "tool_start" for e in log), "tool count")
    row.update(probe_stats(log, d / "work"))
    return row, text


def collect(root):
    m = read(root / "manifest.json")
    validate_design(m)
    check(m["sha256"] == study.hashes(), "source drift")
    rows = {}
    reports = {}
    for i, (job, planned) in enumerate(
        zip(m["jobs"], study.schedule(), strict=True), 1
    ):
        key = job["id"]
        check(
            job == dict(planned, id=key, order=i) and key not in rows,
            "invalid schedule",
        )
        rows[key], text = audit(root / key, job, m["fixtures"][job["patch"]]["sha256"])
        if text is not None:
            reports[key] = dict(patch=job["patch"].split("-")[0], text=text)
    return m, rows, reports


def report(rows):
    study.baseline()
    for i, (r, plan) in enumerate(zip(rows, study.schedule(), strict=True), 1):
        check(
            (
                int(r["order"]),
                r["strategy"],
                r["model"],
                int(r["rep"]),
                r["case"] + "-" + str(r["fixed"]),
            )
            == (i, plan["strategy"], "astra", plan["rep"], plan["patch"]),
            "invalid trial",
        )
        check(
            0
            <= int(r["changed_calls"])
            <= int(r["probe_ok"])
            <= int(r["probe_calls"])
            <= int(r["calls"]),
            "inconsistent probes",
        )
    baseline = [
        dict(r, model="astra", strategy="general", status="done")
        for r in load_csv(study.BASE)
        if r["client"] == "freehand"
    ]
    check(len(baseline) == 24, "incomplete baseline")
    for r in baseline + rows:
        if r["status"] == "timeout":
            check(
                r["matches"] == r["findings"] == r["answer_sha256"] == ""
                and float(r["wall_s"]) >= study.TIMEOUT,
                "invalid timeout",
            )
        else:
            check(
                r["status"] == "done"
                and re.fullmatch("[0-9a-f]{64}", r["answer_sha256"]),
                "missing answer",
            )
            validate_grade(r["case"], [r["matches"].split(), int(r["findings"])])
        check(
            math.isfinite(float(r["wall_s"]))
            and float(r["wall_s"]) > 0
            and int(r["calls"]) > 0
            and int(r["output"]) > 0,
            "invalid metrics",
        )
        check(Decimal(price.price(r)["usd"]) == Decimal(r["usd"]), "price mismatch")
    stats = {}
    for strategy in ["general", *study.PROMPTS]:
        group = [r for r in baseline + rows if r["strategy"] == strategy]

        def matched(fixed):
            return {
                (int(r["rep"]), c)
                for r in group
                if int(r["fixed"]) == fixed
                for c in r["matches"].split()
            }

        hits = matched(0)
        distinct = {c for _, c in hits}
        stats[strategy] = dict(
            hits=sorted(hits),
            alarms=sorted(matched(1)),
            distinct=sorted(distinct),
            added=sorted(
                distinct - set(stats.get("general", {}).get("distinct", distinct))
            ),
            extra=sorted(hits - set(stats.get("general", {}).get("hits", hits))),
            patches=sum(not int(r["fixed"]) and bool(r["matches"]) for r in group),
            findings=sum(int(r["findings"]) for r in group if r["status"] == "done"),
            control_findings=sum(
                int(r["findings"])
                for r in group
                if r["status"] == "done" and int(r["fixed"])
            ),
            timeouts=sum(r["status"] == "timeout" for r in group),
            median_s=median(float(r["wall_s"]) for r in group),
            usd=str(sum(Decimal(r["usd"]) for r in group)),
            over12=sum(int(r["calls"]) > 12 for r in group),
            with_changed_call=sum(int(r.get("changed_calls", 0)) > 0 for r in group),
        )
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for k in ("blind", "score", "report"):
        mode.add_argument("--" + k, type=Path)
    args = parser.parse_args()
    if args.report:
        m = read(args.report.with_name(args.report.stem + "-manifest.json"))
        validate_design(m)
        check(
            study.digest(args.report) == m["scores_sha256"]
            and study.digest(Path(__file__)) == m["scorer_sha256"],
            "archive changed",
        )
        for f, h in m["sha256"].items():
            if study.digest(run.HERE / f) != h:
                print("Archived scores only. Changed source:", f)
        rows = load_csv(args.report)
    else:
        root = (args.blind or args.score).resolve()
        m, records, reports = collect(root)
        blind = root / "blind.json"
        if args.blind:
            with blind.open("x") as f:
                print(json.dumps(reports, sort_keys=True, indent=2), file=f)
            return
        check(reports == read(blind), "changed answer")
        rows = []
        for r, record in zip(
            grade(records, reports, read(root / "grades.json")),
            records.values(),
            strict=True,
        ):
            rows.append(
                dict(
                    r,
                    **{
                        k: record[k]
                        for k in (
                            "strategy",
                            "probe_calls",
                            "probe_ok",
                            "changed_calls",
                        )
                    },
                )
            )
        report(rows)
        target = root / "patch-strategies.csv"
        with target.open("x", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        m.pop("jobs")
        m.update(
            scores_sha256=study.digest(target),
            scorer_sha256=study.digest(Path(__file__)),
        )
        with (root / "patch-strategies-manifest.json").open("x") as f:
            print(json.dumps(m, indent=2), file=f)
    for name, stats in report(rows).items():
        print(name, Counter(c for _, c in stats["hits"]), stats)


if __name__ == "__main__":
    main()
