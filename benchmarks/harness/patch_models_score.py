"""Audit FreeHand review traces, lock blinded reports and compare against archived Astra."""

import argparse
from collections import Counter
import csv
from decimal import Decimal
from hashlib import sha256
import json
import math
import os
import subprocess
from pathlib import Path
from statistics import median

from paired_export import check
import patch_cases
import patch_models as study
import patch_review
from patch_score import CODES, read, validate_grade
import price
import run


def validate_design(manifest):
    hashes, baseline = study.sources()
    check(
        manifest["sha256"] == hashes
        and manifest["fixtures"] == baseline["fixtures"]
        and manifest["astra_sha256"] == baseline["scores_sha256"]
        and manifest["models"] == {k: list(v) for k, v in study.MODELS.items()}
        and manifest["timeout"] == study.TIMEOUT
        and manifest["concurrency"] == 6
        and manifest["seed"] == study.SEED,
        "study drift",
    )


def schedule(manifest):
    for i, (job, planned) in enumerate(
        zip(manifest["jobs"], study.schedule(), strict=True), 1
    ):
        check(job == dict(planned, order=i, id=job["id"]), "wrong assignment")
        yield job


def partial_metrics(d, trace, requests, responses):
    """Price completed calls only when the deadline cut off the last request."""
    verified = subprocess.run(
        ["freehand", "trace", trace.name, "--verify"],
        env={**os.environ, "FREEHAND_HOME": str(d / "fh")},
        text=True,
        capture_output=True,
        check=True,
    )
    check(f"{len(requests)} of {len(requests)}" in verified.stdout, "trace rebuild")
    timings = Counter(e["event"] for e in run.lines(d / "fh/timing"))
    check(
        timings["send"] == len(requests)
        and timings["done"] == len(responses)
        and timings["tool"] == timings["endtool"] == timings["sandbox"],
        "incomplete timing",
    )
    usage = [r["usage"] for r in responses]
    details = [u["input_tokens_details"] for u in usage]
    return dict(
        tools=timings["tool"],
        inputs=sum(u["input_tokens"] for u in usage),
        output=sum(u["output_tokens"] for u in usage),
        cached=sum(i["cached_tokens"] for i in details),
        cache_write=sum(i["cache_write_tokens"] for i in details)
        if all("cache_write_tokens" in i for i in details)
        else None,
    )


def content_text(content):
    if isinstance(content, str):
        return [content]
    return [part["text"] for part in content if "text" in part]


def audit(d, job, expected):
    record = read(d / "record.json")
    rc, wall = read(d / "result")
    check(record == dict(job, result=[rc, wall], source=expected), "wrong record")
    timeout = rc == 124 and wall >= study.TIMEOUT
    check((rc == 0 or timeout) and math.isfinite(wall) and wall > 0, "client failed")
    check(patch_cases.fingerprint(d / "work") == expected, "source changed")
    name, effort = study.MODELS[job["model"]]
    log = list(run.lines(d / "log"))
    if not timeout:
        check(log[-1]["status"] == "done" and log[-1]["model"] == name, "unfinished")
    commands = [e["args"]["command"] for e in log if e["type"] == "tool_start"]
    check(any("change.diff" in cmd for cmd in commands), "missing diff inspection")
    (trace,) = (d / "fh/trace").iterdir()
    blobs = {e["h"]: e["v"] for e in run.lines(trace / "blobs.jsonl")}
    events = list(run.lines(trace / "requests.jsonl"))
    requests = [e for e in events if e["kind"] == "request"]
    responses = [e for e in events if e["kind"] == "response"]
    check(
        len(requests) == len(responses) + int(timeout) and responses, "incomplete trace"
    )
    if timeout:
        metrics = partial_metrics(d, trace, requests, responses)
    else:
        metrics = run.metrics(d, "freehand", job["model"])
    check(len(commands) == metrics["tools"], "tool count")
    for i, q in enumerate(requests):
        if i < len(responses):
            a = responses[i]
            check(q["n"] == a["n"] and a["ok"] is True, "failed response")
        frame = blobs[q["frame"]]
        check(frame["model"] == name, "model")
        if job["model"] == "luna":
            actual = frame["reasoning"]["effort"]
        elif job["model"] == "opus":
            actual = frame["output_config"]["effort"]
        else:
            actual = frame["reasoning_effort"]
        check(actual == effort, "effort")
        if job["model"] == "glm":
            check(frame["thinking"] == {"type": "enabled"}, "GLM thinking")
    first = [blobs[k] for k in requests[0]["add"]]
    check(
        any(
            e.get("role") == "user"
            and any(patch_review.PROMPT in text for text in content_text(e["content"]))
            for e in first
        ),
        "wrong review prompt",
    )
    text = None if timeout else patch_review.answer(d, "freehand")
    check(timeout or bool(text), "empty review")
    row = dict(
        job,
        status="timeout" if timeout else "done",
        wall_s=wall,
        **metrics,
        answer_sha256=sha256(text.encode()).hexdigest() if text else "",
    )
    row.update(price.price(row))
    return row, text


def collect(root):
    manifest = read(root / "manifest.json")
    validate_design(manifest)
    reports = {}
    rows = {}
    for job in schedule(manifest):
        key = job["id"]
        check(key not in rows, "duplicate ID")
        rows[key], text = audit(
            root / key, job, manifest["fixtures"][job["patch"]]["sha256"]
        )
        if text is not None:
            reports[key] = dict(patch=job["patch"].split("-")[0], text=text)
    return manifest, rows, reports


def grade(rows, reports, grades):
    completed = {k for k, r in rows.items() if r.get("status") == "done"}
    check(completed == grades.keys() == reports.keys(), "incomplete scorecard")
    for key, r in rows.items():
        case, fixed = r["patch"].split("-")
        if r["status"] == "timeout":
            codes, n = [], ""
        else:
            codes, n = validate_grade(case, grades[key])
            check(
                (reports[key]["text"].strip().splitlines()[-1].strip() == "CLEAN")
                == (n == 0),
                "clean mismatch",
            )
        yield dict(
            order=r["order"],
            status=r["status"],
            model=r["model"],
            rep=r["rep"],
            case=case,
            fixed=fixed,
            matches=" ".join(codes),
            findings=n,
            calls=r["tools"],
            **{
                k: r[k]
                for k in (
                    "wall_s",
                    "inputs",
                    "cached",
                    "cache_write",
                    "output",
                    "usd",
                    "answer_sha256",
                )
            },
        )


def load_csv(path):
    with path.open(newline="") as src:
        return list(csv.DictReader(src))


def report(rows):
    for i, (row, planned) in enumerate(zip(rows, study.schedule(), strict=True), 1):
        check(
            (
                int(row["order"]),
                row["model"],
                int(row["rep"]),
                row["case"] + "-" + str(row["fixed"]),
            )
            == (i, planned["model"], planned["rep"], planned["patch"]),
            "wrong trial",
        )
    _, baseline = study.sources()
    check(baseline["options"]["repeat"] == 2, "wrong repeats")
    astra = [
        dict(r, model="astra", status="done")
        for r in load_csv(study.BASE)
        if r["client"] == "freehand"
    ]
    totals = {}
    seen = set()
    for r in astra + rows:
        case = r["case"]
        if r["status"] == "timeout":
            check(
                r["findings"] == r["matches"] == r["answer_sha256"] == ""
                and float(r["wall_s"]) >= study.TIMEOUT,
                "invalid timeout",
            )
        else:
            check(
                r["status"] == "done" and len(r["answer_sha256"]) == 64,
                "missing answer",
            )
            validate_grade(case, [r["matches"].split(), int(r["findings"])])
        cell = (r["model"], int(r["rep"]), case, int(r["fixed"]))
        check(
            cell not in seen and cell[1] in (1, 2) and cell[3] in (0, 1),
            "duplicate or invalid trial",
        )
        seen.add(cell)
        check(
            math.isfinite(float(r["wall_s"]))
            and float(r["wall_s"]) > 0
            and int(r["calls"]) > 0
            and int(r["output"]) > 0,
            "missing metrics",
        )
        check(Decimal(price.price(r)["usd"]) == Decimal(r["usd"]), "price mismatch")
    check(len(seen) == 5 * len(CODES) * 4, "incomplete comparison")
    for model in ["astra", *study.MODELS]:
        group = [r for r in astra + rows if r["model"] == model]

        def matched(fixed):
            return {
                (int(r["rep"]), c)
                for r in group
                if int(r["fixed"]) == fixed
                for c in r["matches"].split()
            }

        hits, alarms = matched(0), matched(1)
        distinct = {c for _, c in hits}
        extra = hits - totals.get("astra", {}).get("hits", hits)
        new = distinct - totals.get("astra", {}).get("distinct", distinct)
        total = sum(Decimal(r["usd"]) for r in group)
        calls = [int(r["calls"]) for r in group]
        totals[model] = dict(
            hits=hits,
            distinct=distinct,
            alarms=alarms,
            extra=extra,
            new=new,
            answered_targets=sum(
                len(CODES[r["case"]])
                for r in group
                if not int(r["fixed"]) and r["status"] == "done"
            ),
            answered_controls=sum(
                len(CODES[r["case"]])
                for r in group
                if int(r["fixed"]) and r["status"] == "done"
            ),
            patches=sum(int(r["fixed"]) == 0 and bool(r["matches"]) for r in group),
            timeouts=[
                r["case"] + "-" + str(r["fixed"])
                for r in group
                if r["status"] == "timeout"
            ],
            findings=sum(int(r["findings"]) for r in group if r["status"] == "done"),
            controls=sum(
                int(r["findings"])
                for r in group
                if int(r["fixed"]) and r["status"] == "done"
            ),
            median=median(float(r["wall_s"]) for r in group),
            usd=total,
            per_extra=total / len(extra) if extra else None,
            per_new=total / len(new) if new else None,
            calls=(min(calls), max(calls)),
            over_12=sum(c > 12 for c in calls),
        )
    return totals


def display(totals):
    for model, t in totals.items():
        print(
            model,
            Counter(c for _, c in t["hits"]),
            {k: sorted(v) if isinstance(v, set) else v for k, v in t.items()},
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--blind", type=Path)
    mode.add_argument("--score", type=Path)
    mode.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report:
        archive = read(args.report.with_name(args.report.stem + "-manifest.json"))
        validate_design(archive)
        check(
            archive["scores_sha256"] == study.digest(args.report)
            and archive["continue_sha256"]
            == study.digest(run.HERE / "patch_models_continue.py")
            and archive["scorer_sha256"] == study.digest(Path(__file__)),
            "archive changed",
        )
        display(report(load_csv(args.report)))
        return
    root = (args.blind or args.score).resolve()
    manifest, rows, reports = collect(root)
    blind = root / "blind.json"
    if args.blind:
        with blind.open("x") as f:
            print(json.dumps(reports, sort_keys=True, indent=2), file=f)
        return
    check(read(blind) == reports, "review text changed")
    scores = list(grade(rows, reports, read(root / "grades.json")))
    display(report(scores))
    target = root / "patch-models.csv"
    with target.open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=scores[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(scores)
    manifest.pop("jobs")
    manifest.update(
        scores_sha256=study.digest(target),
        continue_sha256=study.digest(run.HERE / "patch_models_continue.py"),
        scorer_sha256=study.digest(Path(__file__)),
    )
    with (root / "patch-models-manifest.json").open("x") as f:
        print(json.dumps(manifest, indent=2), file=f)


if __name__ == "__main__":
    main()
