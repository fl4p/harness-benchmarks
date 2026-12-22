"""Preserve real 900-second interruptions as failed submissions. Never resample."""

from collections import Counter
import json
from pathlib import Path
import runpy
from unittest.mock import patch

import archive
from archive import open_text
import verify2_grade as grade
import verify2_run as run
from verify2_run import digest, read, require

# Audited manually against launcher stderr and per-run archives. Each timeout
# produced a usage receipt but no extracted source patch.
INTERRUPTED = {
    ("sympy__sympy-19007", "high"): "71910c729184260b46e4be6a",
    ("sphinx-doc__sphinx-8539", "low-rev-6f24d969df902a07"): "0923f26b025c441a3ceb4ce1",
}
normal_attempt = run.attempt
# The original two receipts were bound before low-effort timeouts occurred.
ORIGINAL = "5f81d7cdef4561792c9094c5c6a74fc03f0ffaa50aab84c5d365ec274933fe84"


def timeout_data(home, t, i, stage, note, run_id):
    effort = "low" if stage == "low" else "high"
    folder = home / stage
    prompt = folder / "prompt.txt"
    require(
        prompt.read_text() == run.notes.brief(i) + ("\n\n" + note if note else ""),
        "wrong timeout assignment",
    )
    usage = folder / "usage.json"
    u = read(usage)
    tr = grade.audit.focus_trace.ARCHIVE / run_id
    archive = read(tr / "meta.json")
    require(
        archive["status"] == "error"
        and archive["benchmark"]
        and archive["role"] == "worker"
        and archive["run_id"] == u["run_id"] == run_id
        and archive["seconds"] == u["seconds"]
        and 900 <= u["seconds"] < 930
        and not u["web_calls"]
        and archive["effort"] == effort
        and run.ar.repair.route_ok(archive, effort)
        and u["reported_model"] == run.ar.repair.REPORTED
        and u["system_sha256"] == digest(run.ar.rt.routing.ASSETS / "compact-both.md"),
        "wrong interruption",
    )
    selected, _, memory = run.worker.excerpt(home, t, i)
    raw = (tr / "task.md").read_text().strip()
    require(
        raw.endswith(prompt.read_text().strip())
        and selected
        and raw.count(selected) == 1,
        "wrong task or memory",
    )
    data = partial(tr, u, effort)
    # These times come from the original files, including container setup,
    # through meter flush. They omit teardown after the forced stop.
    start = prompt.stat().st_birthtime
    seconds = usage.stat().st_mtime - start
    require(
        seconds + 1 >= u["seconds"] and abs(start - data["first_ts"]) < 300,
        "timeout clock",
    )
    route = {
        k: archive[k]
        for k in ("model", "effort", "prompt", "provider", "harness", "web")
    }
    return dict(
        task=t,
        stage=stage,
        effort=effort,
        started=start,
        elapsed=seconds,
        stats=u,
        route=route,
        invalid=True,
        timeout=True,
        patch=grade.audit.sha(""),
        prompt=digest(prompt),
        memory=memory,
        wire=data,
        usage=digest(usage),
        recovery=ORIGINAL
        if INTERRUPTED.get((t, stage)) == run_id
        else digest(Path(__file__)),
    )


def partial(tr, u, effort):
    hashes = {name: archive.digest(tr / name) for name in (*grade.audit.FILES, "meta.json")}

    def lines(name):
        with open_text(tr / name) as stream:
            return list(map(json.loads, stream))

    events = lines("events.jsonl")
    cnt = Counter(e["type"] for e in events)
    trace = lines("trace/requests.jsonl")
    complete = [r for r in trace if r["kind"] == "response"]
    requests = [r for r in trace if r["kind"] == "request"]
    p = u["requests"] - u["metered"]
    require(
        p in (0, 1)
        and len(complete) == u["metered"]
        and len(requests) == cnt["model_call"] == u["requests"]
        and cnt["tool_start"] == u["tools"]
        and cnt["tool_start"] - cnt["tool_end"] == 1 - p
        and (
            trace[-1]["kind"] == "request" if p else events[-1]["type"] == "tool_start"
        ),
        "wrong pending request or tool",
    )
    if p:
        require(
            trace[-1]["n"] == len(requests) and trace[-1]["ts"] >= complete[-1]["ts"],
            "wrong pending turn",
        )
    usage = [r["usage"] for r in complete]
    counts = dict(
        input=sum(m["input_tokens"] for m in usage),
        output=sum(m["output_tokens"] for m in usage),
        cached=sum(m["input_tokens_details"]["cached_tokens"] for m in usage),
        reasoning=sum(m["output_tokens_details"]["reasoning_tokens"] for m in usage),
    )
    require(
        all(u[k] == (None if p else n) for k, n in counts.items()), "incomplete counts"
    )
    totals = u | counts | dict(requests=len(complete))
    timing = grade.audit.focus_trace.timing(trace[:-1] if p else trace, totals)
    cost = round(
        (
            (counts["input"] - counts["cached"]) * 0.15
            + counts["cached"] * 0.003
            + counts["output"] * 0.60
        )
        / 1e6,
        9,
    )
    require(u["estimated_usd"] == (None if p else cost), "wrong timeout price")
    blobs = {r["h"]: r["v"] for r in lines("trace/blobs.jsonl")}
    frame = blobs[requests[0]["frame"]]
    require(
        frame["model"] == run.ar.repair.REPORTED
        and frame["reasoning_effort"] == effort
        and blobs[requests[0]["add"][1]]["content"].strip()
        == (tr / "task.md").read_text().strip(),
        "wrong timeout trace",
    )
    return dict(
        first_ts=requests[0]["ts"],
        missing=p,
        counts=counts,
        known_usd=cost,
        trace=grade.audit.sha(json.dumps(hashes, sort_keys=True)),
        schema=grade.audit.sha(json.dumps(frame["tools"], sort_keys=True)),
        **{k: timing[k] for k in ("model_s", "gap_s", "first_input")},
    )


def attempt(home, t, i, stage, feedback="", patch=b"", live=True):
    folder = home / stage
    path = folder / "worker.json"
    if not folder.exists() or (path.exists() and not read(path).get("timeout")):
        try:
            return normal_attempt(home, t, i, stage, feedback, patch, live)
        except TimeoutError:
            if not live:
                raise
    run_id = read(folder / "usage.json")["run_id"]
    receipt = timeout_data(home, t, i, stage, feedback, run_id)
    if live and not path.exists():
        require(not (folder / "model.patch").exists(), "existing patch on interruption")
        (folder / "model.patch").touch(exist_ok=False)
        run.once(path, receipt)
    require(
        read(path) == receipt and digest(folder / "model.patch") == receipt["patch"],
        "interruption changed",
    )
    return receipt


def main():
    with patch.object(run, "attempt", attempt), patch.object(grade, "attempt", attempt):
        runpy.run_module("verify2_study", run_name="__main__")


if __name__ == "__main__":
    main()
