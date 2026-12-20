"""Recheck a Luna/Astra review batch from private FreeHand traces. Export only scores."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess

from paired_export import check
import price
import review
import run
from tune_audit import check_tools


def audit(root, job):
    order, name, fixed, model, rep = job
    case = next(c for c in review.CASES if c.name == name)
    d = root / f"trial-{order:04}"
    score = run.read(d / "score.json")
    identity = {key: score[key] for key in ("order", "case", "fixed", "model", "rep")}
    check(list(identity.values()) == job, "wrong trial")
    check(math.isfinite(score["wall_s"]) and score["wall_s"] > 0, "missing duration")
    for filename, text in review.files(case, fixed).items():
        check((d / "work" / filename).read_text() == text, "fixture mismatch")
    check((d / "sandbox.sb").read_text() == review.profile(d), "sandbox profile")
    fh = d / "fh"
    (trace,) = (fh / "trace").iterdir()
    log = list(run.lines(d / "log"))
    result = log[-1]
    expected = {"luna": run.LUNA, "astra": run.ASTRA}[model]
    check(
        log[0]["resumed"] is False
        and result["status"] == "done"
        and result["model"] == expected,
        "session",
    )
    events = list(run.lines(trace / "requests.jsonl"))
    requests = [e for e in events if e["kind"] == "request"]
    responses = [e for e in events if e["kind"] == "response"]
    timings = list(run.lines(fh / "timing"))

    def count(event):
        return sum(e["event"] == event for e in timings)

    check(
        len(requests) == len(responses) == count("send") == count("done") > 0,
        "missing response",
    )
    verify = subprocess.run(
        ["freehand", "trace", trace.name, "--verify"],
        env={**os.environ, "FREEHAND_HOME": str(fh)},
        text=True,
        capture_output=True,
        check=True,
    )
    check(f"{len(requests)} of {len(requests)}" in verify.stdout, "trace verification")
    blobs = {x["h"]: x["v"] for x in run.lines(trace / "blobs.jsonl")}
    history = []
    for q, a in zip(requests, responses, strict=True):
        check(
            q["n"] == a["n"] and q["keep"] == len(history) and a["ok"] is True,
            "incomplete trace",
        )
        history.extend(blobs[k] for k in q["add"])
        frame = blobs[q["frame"]]
        check(
            frame["model"] == expected and frame["reasoning"]["effort"] == "medium",
            "wire settings",
        )
    prompt = next(m for m in history if m.get("role") == "user")["content"][0]["text"]
    check(
        review.RULES in prompt and review.QUESTION.format(spec=case.spec) in prompt,
        "wrong instructions",
    )
    rejected = check_tools(timings, history)
    check(
        count("tool") == count("endtool") == result["usage"]["tool_calls"], "tool count"
    )
    usage = [a["usage"] for a in responses]
    writes = [u["input_tokens_details"].get("cache_write_tokens") for u in usage]
    tokens = dict(
        inputs=sum(u["input_tokens"] for u in usage),
        cached=sum(u["input_tokens_details"]["cached_tokens"] for u in usage),
        cache_write=sum(writes) if None not in writes else None,
        output=sum(u["output_tokens"] for u in usage),
    )
    for key, source in (
        ("inputs", "input_tokens"),
        ("cached", "cached_tokens"),
        ("output", "output_tokens"),
    ):
        check(tokens[key] == result["usage"][source], "token accounting")
    check(
        tokens["output"] > 0 and result["usage"]["model_calls"] == len(usage),
        "missing usage",
    )
    grade, severity_ok = review.grade(case, fixed, result["summary"])
    usd = price.price(dict(model=model, **tokens))["usd"]
    if score["grade"] == "unverified":
        check(score["error"] == "RuntimeError" and rejected > 0, "unresolved trial")
    else:
        check(
            score["grade"] == grade
            and score["severity_ok"] == severity_ok
            and score["usd"] == usd,
            "score drift",
        )
    index = None
    if grade in ("tp", "unsupported"):
        index = json.loads(result["summary"])["index"]
    return dict(
        **identity,
        index=index,
        grade=grade,
        severity_ok=severity_ok,
        wall_s=score["wall_s"],
        rejected_tools=rejected,
        tools=count("tool"),
        requests=len(usage),
        **tokens,
        usd=usd,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    root = parser.parse_args().root.resolve()
    target = root / "audited.jsonl"
    manifest = run.read(root / "manifest.json")
    for filename in ("review.py", "review_cases.py", "price.py", "run.py", "meter.py"):
        check(
            sha256((run.HERE / filename).read_bytes()).hexdigest()
            == manifest["sha256"][filename],
            filename,
        )
    review.calibrate()
    opts = manifest["options"]
    cases = [c for c in review.CASES if not opts["cases"] or c.name in opts["cases"]]
    schedule = review.plan(cases, opts["models"], opts["repeat"], opts["seed"])
    jobs = [[i, c.name, f, m, r] for i, (c, f, m, r) in enumerate(schedule, 1)]
    check(jobs and jobs == manifest["plan"], "schedule mismatch")
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda job: audit(root, job), jobs))
    with target.open("x") as out:
        for row in rows:
            print(json.dumps(row, allow_nan=False), file=out)
    review.report(rows)
    print("Pre-launch tool rejections:", sum(r["rejected_tools"] for r in rows))


if __name__ == "__main__":
    main()
