"""Reconstruct the blinded reviews, replay held-out tests and extract stage usage."""

from concurrent.futures import ThreadPoolExecutor
import json
import math
import time

import history_audit as audit
import history_fixtures as h
import loop_run as loop
import loop_cases as cases
import loop_launch as launch
import loop_wire as wire
import loop_retry as retry
import paired
from paired_export import check
from paired_stats import write_csv
from price import price
import run


def fixtures(m, mem):
    check(
        m["hashes"] == loop.hashes() and m["runtime"] == loop.version(),
        "runner changed",
    )
    check(
        m["model"] == wire.MODEL
        and m["effort"] == "high"
        and m["plan"] == loop.schedule(m["seed"]),
        "design",
    )
    check(
        m["review"] == loop.REVIEW
        and m["revision"] == loop.REVISION
        and m["issues"] == cases.ISSUES
        and m["memory_hash"] == h.digest(mem.encode()),
        "instructions",
    )
    check(
        m["prompts"]
        == {
            k: h.digest(launch.prompt(v, mem).encode()) for k, v in cases.ISSUES.items()
        },
        "prompts",
    )
    cal = m["calibration"]
    bundle = audit.bundle_for({"calibration": cal[:20]})
    for c, (name, rev, sel) in zip(cal[20:], cases.EXTRA, strict=True):
        check(c["name"] == name and c["fix"].startswith(rev), "fixture")
        src = h.snapshot(c["parent"])
        tests = cases.regression(c["fix"], sel)
        check(
            h.fingerprint(src) == c["bad"]["source"]
            and h.fingerprint(tests[0]) == c["tests"],
            "content",
        )
        bundle[name] = (src, tests, c["fixed"])
    for c in cal:
        check(
            "failed" in c["bad"]["hidden"].values()
            and set(c["fixed"]["hidden"].values()) == {"passed"}
            and c["bad"]["hidden"].keys() == c["fixed"]["hidden"].keys(),
            "calibration",
        )
    return bundle


def metered(usages):
    counts = dict(inputs=0, cached=0, output=0, reasoning=0)
    for u in usages:
        i, o = u["prompt_tokens"], u["completion_tokens"]
        c = u["prompt_tokens_details"]["cached_tokens"]
        r = u["completion_tokens_details"]["reasoning_tokens"]
        check(
            i > 0
            and o > 0
            and 0 <= c <= i
            and 0 <= r <= o
            and i + o == u["total_tokens"],
            "usage",
        )
        for key, v in zip(counts, (i, c, o, r)):
            counts[key] += v
    return dict(
        counts, requests=len(usages), usd=price(dict(model="direct", **counts))["usd"]
    )


def streams(req, prompts):
    complete = []
    for r in req:
        check(
            r["model"] == r.get("returned_model", wire.MODEL) == wire.MODEL
            and r["effort"] == "high"
            and r["prompts"] == prompts,
            "model or prompt",
        )
        check(0 <= r.get("first_s", 0) <= r["duration_s"], "stream clock")
        if "error" in r or not r.get("done") or not r.get("finish"):
            check("usage" not in r and r is not req[-1], "unresolved partial stream")
            continue
        check("returned_model" in r and r["first_s"] > 0, "missing stream evidence")
        complete.append(r)
    check(complete and complete[-1]["finish"] == "stop", "incomplete answer")
    return complete


def worker(d, i, prompts):
    result = run.read(d / f"result-{i}")
    check(result["rc"] == 0 and result["prompt_hash"] == prompts[-1], "turn failed")
    req = list(run.lines(d / f"wire-{i}"))
    complete = streams(req, prompts)
    log = list(run.lines(d / f"log-{i}"))
    check(log[0]["id"] == next(run.lines(d / "log-1"))["id"], "session continuity")
    if d.name == "pi":
        ends = [e for e in log if e["type"] == "tool_execution_end"]
        tools = sum(e["type"] == "tool_execution_start" for e in log)
        check(len(ends) == tools, "tool completion")
        tool_s = sum(e["durationMs"] for e in ends) / 1000
    else:
        events = list(run.lines(d / "fh/timing"))
        init = [n for n, e in enumerate(events) if e["event"] == "init"] + [len(events)]
        turns = events[init[i - 1] : init[i]]
        tools = sum(e["type"] == "tool_start" for e in log)
        starts = [e["t"] for e in turns if e["event"] == "tool"]
        stops = [e["t"] for e in turns if e["event"] == "endtool"]
        check(len(starts) == tools, "tool timing")
        tool_s = sum(b - a for a, b in zip(starts, stops, strict=True))
    seconds = result["wall_s"]
    api = sum(r["duration_s"] for r in req)
    check(math.isfinite(seconds) and 0 < api <= seconds + 0.02 and tool_s >= 0, "clock")
    return dict(
        metered([r["usage"] for r in complete]),
        missing=len(req) - len(complete),
        interrupted_s=round(sum(r["duration_s"] for r in req if "usage" not in r), 4),
        tools=tools,
        worker_s=seconds,
        api_s=round(api, 4),
        first_s=round(sum(r.get("first_s", 0) for r in req), 4),
        tool_s=round(tool_s, 4),
        first_input=complete[0]["usage"]["prompt_tokens"],
    )


def inspect(d, task, prompt, fixture):
    rec = run.read(d / "review.json")
    end = run.read(d / "complete.json")
    check((d / "sandbox.sb").read_text() == h.policy(d), "sandbox")
    files = audit.collect(d / "initial", fixture[0])
    check(files and h.fingerprint(files) == rec["initial"], "draft")
    body = loop.review_body(
        cases.ISSUES[task], cases.diff(fixture[0], files), rec["public"]
    )
    check(h.digest(json.dumps(body).encode()) == rec["request_hash"], "review input")
    verdict = loop.parse(rec["content"]) if rec["finish"] == "stop" else "unverified"
    check(rec["verdict"] == verdict, "verdict")
    if rec.get("error"):
        check(
            verdict == "unverified" and rec["model"] is None and rec["usage"] is None,
            "failed review",
        )
        review = dict(missing=1, error=rec["error"], requests=0)
    else:
        check(rec["model"] == wire.MODEL, "review route")
        review = dict(metered([rec["usage"]]), missing=0)
    msg = loop.feedback(rec)
    check(bool(msg) == end["revised"] == (d / "result-2").exists(), "routing")
    a = worker(d, 1, [prompt])
    b = worker(d, 2, [prompt, h.digest(msg.encode())]) if msg else {}
    first = audit.grade(d / "initial", fixture)
    last = audit.grade(d / "final", fixture) if msg else first
    check(
        last["submission"] == end["final"]
        and last["submission"] == h.fingerprint(audit.collect(d / "work", fixture[0])),
        "final",
    )
    for grade, public in [(first, rec["public"]), (last, end["final_public"])]:
        check(
            public
            == (
                "unchanged"
                if grade["public"] == "pass" and grade["changed"] == 0
                else grade["public"]
            ),
            "smoke mismatch",
        )
    launches = (
        sum(x["event"] == "sandbox" for x in run.lines(d / "fh/timing"))
        if d.name == "freehand"
        else len((d / "launches").read_text().splitlines())
        if (d / "launches").exists()
        else 0
    )
    check(launches <= a["tools"] + b.get("tools", 0), "extra Bash launch")
    row = dict(
        draft=first["grade"],
        final=last["grade"],
        draft_hidden=first["hidden"],
        final_hidden=last["hidden"],
        draft_failed=first["failed_tests"],
        final_failed=last["failed_tests"],
        verdict=verdict,
        revised=int(bool(msg)),
        changed=int(end["final"] != rec["initial"]),
        launches=launches,
        public=rec["public"],
        final_public=end["final_public"],
        draft_s=rec["first_s"],
        review_s=rec["wall_s"],
        total_s=end["total_s"],
    )
    for prefix, metrics in [
        ("initial", a),
        ("review", review),
        ("revision", b),
    ]:
        row.update({prefix + "_" + k: v for k, v in metrics.items()})
    return row


def export(root):
    start = time.monotonic()
    m = run.read(root / "manifest.json")
    replays = {}
    if (root / "relay-fix").exists():
        retry.original(root, m)
        for j in m["plan"]:
            name = f"pair-{j['pair']:03d}"
            if retry.affected(root / name):
                record = run.read(root / "relay-fix" / name / "replay.json")
                check(
                    record["assignment"] == j
                    and record["hashes"] == loop.hashes()
                    and record["replay"]
                    == h.digest((run.HERE / "loop_retry.py").read_bytes()),
                    "replay",
                )
                replays[name] = record
        check(replays, "missing replay")
    active = dict(m, hashes=loop.hashes()) if replays else m
    bundle = fixtures(active, (root / "memory").read_text())
    controls = run.read(root / "controls.json")
    check([c["verdict"] for c in controls] == ["revise", "approve"], "review controls")

    def pair(j):
        rows = []
        ends = []
        for client in j["clients"]:
            name = f"pair-{j['pair']:03d}"
            d = (root / "relay-fix" if name in replays else root) / name / client
            task = j["task"]
            try:
                result = inspect(d, task, m["prompts"][task], bundle[task])
            except Exception as exc:
                raise ValueError(f"{d.name} pair {j['pair']}") from exc
            t = run.read(d / "complete.json")["start_s"]
            check(not ends or t >= ends[-1] - 0.001, "overlapping pair")
            ends.append(t + result["total_s"])
            rows.append(
                dict(
                    pair=j["pair"],
                    task=task,
                    repeat=j["repeat"],
                    client=client,
                    position=len(ends),
                    replay=int(name in replays),
                    **result,
                )
            )
        return rows

    with ThreadPoolExecutor(5) as pool:
        rows = [r for group in pool.map(pair, m["plan"]) for r in group]
    write_csv(root / "loop.csv", rows)
    paired.save(
        root / "loop-manifest.json",
        dict(
            m,
            replays=replays,
            controls=[c["verdict"] for c in controls],
            audit_hash=h.digest((run.HERE / "loop_audit.py").read_bytes()),
            data_hash=h.digest((root / "loop.csv").read_bytes()),
        ),
    )
    print(
        "Replayed",
        len(rows),
        "workers in",
        round(time.monotonic() - start, 1),
        "seconds",
    )
