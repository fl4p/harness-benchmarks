"""Regrade every submitted repair and reconcile both harnesses with the shared relay."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import time
from unittest.mock import patch

import advice_retry
import compact_run as exp
import history_audit
import history_fixtures as h
import loop_audit
import paired
from paired_export import check
from paired_stats import write_csv
import prompt_report
import run
import schema_report
import transcript_analysis as transcript


def hashes():
    return {
        f: h.digest((run.HERE / f).read_bytes())
        for f in (
            "compact_run.py",
            "compact_audit.py",
            "compact_report.py",
            "transcript_analysis.py",
            "loop_audit.py",
            "advice_retry.py",
            "prompt_report.py",
            "schema_report.py",
            "history_audit.py",
            "price.py",
            "trial_consistency.py",
            "decision_report.py",
            "paired_stats.py",
            "paired_export.py",
        )
    }


def design(m, experiment):
    # The common single-harness loader requires one schema. Here each harness
    # retains its own, and the fresh probe also checks both against the wire.
    check(experiment is exp, "unexpected experiment")
    exp.verify(m)
    check(
        set(m["system"]) == set(exp.ARMS)
        and len(set(m["system"].values())) == len(exp.ARMS)
        and m["hashes"]["compact_run.py"] == h.digest(Path(exp.__file__).read_bytes()),
        "runner or message drift",
    )


def schedule(root, m):
    return [
        (exp.location(root, j) / a, j, i)
        for j in m["plan"]
        for i, a in enumerate(j["clients"], 1)
    ]


def pi_retries(log, ordered):
    """Only omit a tool-free error turn from action counts after proving a retry."""
    failed = []
    starts = attempts = successes = turns = calls = 0
    for event in log:
        kind = event["type"]
        if kind == "turn_start":
            starts += 1
        elif kind == "tool_execution_start":
            calls += 1
        elif kind == "turn_end":
            if event["message"]["stopReason"] == "error":
                check(not calls and event["toolResults"] == [], "tools in failed turn")
                failed.append(turns)
            calls = 0
            turns += 1
        elif kind == "auto_retry_start":
            attempts += 1
        elif kind == "auto_retry_end":
            check(event["success"] is True, "Pi retry failed")
            successes += 1
    missing = [i for i, r in enumerate(ordered) if "usage" not in r]
    check(
        starts == turns == len(ordered)
        and not calls
        and failed == missing
        and attempts == len(missing)
        and successes == sum(i + 1 not in missing for i in missing),
        "Pi retry coverage",
    )
    for i in missing:
        check(
            i + 1 < len(ordered)
            and ordered[i + 1]["request_hash"] == ordered[i]["request_hash"],
            "Pi retry changed request",
        )
    return len(missing)


def pi_events(events, retried):
    """Translate Pi's text-only Bash timeout to the classifier's killed sentinel."""
    for event in events:
        if (
            retried
            and event["type"] == "turn_end"
            and event["message"]["stopReason"] == "error"
        ):
            continue
        if (
            event["type"] == "tool_execution_end"
            and "structuredContent" not in event["result"]
        ):
            text = "Command timed out after 120 seconds"
            check(
                event["toolName"] == "bash"
                and event["isError"] is True
                and event["durationMs"] >= 120000
                and event["result"].get("content") == [dict(type="text", text=text)],
                "unknown Pi tool failure",
            )
            result = dict(
                event["result"], structuredContent=dict(output=text, exit_code=-1)
            )
            yield dict(event, result=result)
        else:
            yield event


@contextmanager
def streams(jobs):
    """Align FreeHand idle retries with worker time, keep all raw attempts."""
    lines = run.lines
    views = {}
    metadata = {}
    retried = set()
    for d, _, _ in jobs:
        path = d / "wire-1"
        wire = list(lines(path))
        stamps = list(lines(d / "tools.jsonl"))
        if d.name == "pi":
            ordered = sorted(wire, key=lambda r: r["t"])
            retries = pi_retries(lines(d / "log-1"), ordered)
            if retries:
                retried.add(d / "log-1")
            views[path] = ordered
            metadata[d] = dict(client_retries=retries, late_relay_s=0.0)
        else:
            views[path], metadata[d] = advice_retry.align(
                wire, stamps, lines(d / "fh/timing"), lines(d / "log-1")
            )

    def read(path):
        if path.name == "log-1" and path.parent.name == "pi":
            return pi_events(lines(path), path in retried)
        return iter(views[path]) if path in views else lines(path)

    with patch.object(run, "lines", read):
        yield metadata


def inspect(job, m, templates, bundle, info):
    d, j, i = job
    task = j["task"]
    pi = d.name == "pi"
    template = exp.render(templates, d)
    check(
        (d / "system").read_text() == template
        and (d / "sandbox.sb").read_text() == h.policy(d),
        "launch files",
    )
    if pi:
        system = template
        launches = (
            (d / "launches").read_text().splitlines()
            if (d / "launches").exists()
            else []
        )
        check(all(line == "launch" for line in launches), "Pi Bash logs")
    else:
        (cfg,) = (d / "fh/sessions").glob("*/config.json")
        check(
            run.read(cfg)["status_line"] is False
            and cfg.with_name("prompt.md").read_text() == template,
            "FreeHand prompt",
        )
        system = exp.expanded(templates, d)
        launches = [
            row for row in run.lines(d / "fh/timing") if row["event"] == "sandbox"
        ]
    stamps = list(run.lines(d / "tools.jsonl"))
    wire = list(run.lines(d / "wire-1"))
    schema_report.verified_requests(wire, stamps, m["schema"][d.name])
    digest = h.digest(system.encode())
    check(all(s["system"] == digest for s in stamps), "wire system mismatch")
    metrics = loop_audit.worker(d, 1, [m["prompts"][task]])
    check(metrics["missing"] == info["client_retries"], "unmatched retry")
    counts = transcript.classify(d)
    check(counts["calls"] == metrics["tools"] == len(launches), "tool accounting")
    for k, out in [
        ("turns", "requests"),
        ("output", "output"),
        ("input", "inputs"),
        ("reasoning", "reasoning"),
    ]:
        check(
            sum(counts[p + "_" + k] for p in transcript.PHASES) == metrics[out],
            "phase accounting",
        )
    groups = [len(calls) for calls in transcript.turns(d)]
    check(
        len(groups) == metrics["requests"] and groups[-1] == 0 and all(groups[:-1]),
        "unexpected turn structure",
    )
    rec = run.read(d / "complete.json")
    fixture = bundle[task]
    grade = history_audit.grade(d / "draft", fixture)
    check(
        grade["submission"]
        == rec["submission"]
        == h.fingerprint(history_audit.collect(d / "work", fixture[0])),
        "submission drift",
    )
    check(
        rec["public"]
        == (
            "unchanged"
            if grade["public"] == "pass" and not grade["changed"]
            else grade["public"]
        ),
        "smoke mismatch",
    )
    check(rec["draft_s"] >= metrics["worker_s"] > 0, "draft time")
    return dict(
        pair=j["pair"],
        task=task,
        repeat=j["repeat"],
        arm=d.name,
        position=i,
        **grade,
        **metrics,
        **info,
        wall_s=round(rec["draft_s"], 4),
        turns=len(groups) - 1,
        batched=sum(n > 1 for n in groups),
        opening=groups[0],
        **{
            k: counts[k]
            for k in (
                "edit_calls",
                "failed_edit_calls",
                "first_edit_smoke",
                "repeated_command",
                "nonzero",
                "killed",
                "result_chars",
            )
        },
        **{
            p + "_" + k: counts[p + "_" + k]
            for p in transcript.PHASES
            for k in ("turns", "tools", "output", "reasoning")
        },
        http_errors=sum("status" in r for r in wire),
        cutoffs=sum(r.get("finish") == "length" for r in wire),
    )


def export(root):
    start = time.monotonic()
    m = run.read(root / "manifest.json")
    with patch.object(prompt_report, "design", design):
        templates, bundle = prompt_report.fixtures(root, m, exp)
    jobs = schedule(root, m)
    with streams(jobs) as metadata:

        def grade(job):
            d = job[0]
            try:
                return inspect(job, m, templates, bundle, metadata[d])
            except Exception as e:
                raise ValueError(f"{d.parent.name}/{d.name}") from e

        with ThreadPoolExecutor(5) as pool:
            rows = list(pool.map(grade, jobs))
    write_csv(root / "compact.csv", rows)
    paired.save(
        root / "compact-manifest.json",
        dict(
            m,
            data_hash=h.digest((root / "compact.csv").read_bytes()),
            audit_hashes=hashes(),
            interrupted=sorted(p.name for p in root.glob("interrupted-pair-*")),
        ),
    )
    print(
        "Replayed",
        len(rows),
        "drafts in",
        round(time.monotonic() - start, 1),
        "seconds",
        flush=True,
    )
