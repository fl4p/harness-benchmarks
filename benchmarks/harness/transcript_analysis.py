"""Measure observable draft behavior without exporting commands, answers or reasoning text."""

import argparse
from collections import Counter
import csv
from decimal import Decimal
from pathlib import Path
import re
from statistics import median

import history_audit
import history_fixtures as h
import loop_report
from paired_export import check
from paired_stats import DATA, sign_test, write_csv
from price import price
import run


# A command can both edit and test. Match *attempts*, not filesystem changes.
WRITE = re.compile(
    r"\.write(?:_text|_bytes)?\s*\(|\bsed\s+-i|\bapply_patch\b|\bperl\s+-\w*i"
    r"|>+\s*src/|\b(?:cp|mv)\s+\S+\s+src/|\bpatch\s+-"
)
SOURCE = re.compile(r"(?:src/|datasheet_chart_digitizer/)")
SMOKE = re.compile(r"\./check\b")
FOOTER = re.compile(r"\[(?:exit (\d+), [0-9.]+s|killed after (\d+)s timeout)\]$")
PHASES = ("before", "first_edit", "later_edit", "after", "answer")


def turns(d):
    """Align tool results in their original call order. Pi may finish calls out of order."""
    calls = []
    results = {}
    freehand = False
    for e in run.lines(d / "log-1"):
        kind = e["type"]
        if kind == "model_call":
            freehand = True
            if calls:
                yield ordered(calls, results)
                calls, results = [], {}
        elif kind in ("tool_execution_start", "tool_start"):
            calls.append((e.get("toolCallId", len(calls)), e["args"]))
        elif kind == "tool_execution_end":
            x = e["result"]["structuredContent"]
            results[e["toolCallId"]] = (x["output"], x["exit_code"])
        elif kind == "tool_end":
            result = e["result"]
            match = FOOTER.search(result)
            check(match is not None, "missing exit marker")
            results[len(results)] = (
                result[: match.start()].rstrip("\n"),
                int(match[1]) if match[1] else -1,
            )
        elif kind == "turn_end":
            yield ordered(calls, results)
            calls, results = [], {}
    check(not calls and not results, "unfinished tool group")
    if freehand:
        yield []


def ordered(calls, results):
    check(len(calls) == len(results), "unmatched results")
    return [(args, *results[k]) for k, args in calls]


def phase(written, is_edit, terminal):
    if terminal:
        return "answer"
    if is_edit:
        return "later_edit" if written else "first_edit"
    return "after" if written else "before"


def classify(d):
    """Return stage metrics for one complete Pi or FreeHand draft at d/{log-1,wire-1}.

    Check first_edit_turns before using phases. Zero means no recognized source write.
    Responses interrupted before receiving usage are absent from stage totals.
    """
    requests = [r for r in run.lines(Path(d) / "wire-1") if "usage" in r]
    check(len(requests) > 0, "no recorded requests")
    totals = Counter()
    seen = set()
    lines = set()
    written = False
    for i, (tools, r) in enumerate(zip(turns(Path(d)), requests, strict=True)):
        check(
            r["finish"] == ("tool_calls" if tools else "stop")
            and bool(tools) == (i < len(requests) - 1),
            "turn type",
        )
        editing = False
        smoke = False
        for args, out, rc in tools:
            cmd = args["command"]
            edit = bool(WRITE.search(cmd) and SOURCE.search(cmd))
            editing |= edit
            smoke |= bool(SMOKE.search(cmd))
            totals["calls"] += 1
            totals["nonzero"] += rc != 0
            totals["killed"] += rc == -1
            totals["smoke_calls"] += bool(SMOKE.search(cmd))
            totals["edit_calls"] += edit
            totals["multi_write_calls"] += (
                edit and len(re.findall(r"\.write(?:_text|_bytes)?\s*\(", cmd)) > 1
            )
            totals["edit_smoke_calls"] += edit and bool(SMOKE.search(cmd))
            totals["failed_edit_calls"] += edit and rc != 0
            totals["described"] += bool(args.get("description"))
            totals["description_chars"] += len(args.get("description") or "")
            totals["command_chars"] += len(cmd)
            totals["repeated_command"] += cmd in seen
            seen.add(cmd)
            totals["result_chars"] += len(out)
            # Duplicate material across results. Ignore common short lines and duplicates within one result.
            selected = {s for s in out.splitlines() if len(s.strip()) >= 40}
            totals["long_chars"] += sum(map(len, selected))
            totals["seen_chars"] += sum(map(len, selected & lines))
            lines.update(selected)
        prefix = phase(written, editing, not tools)
        totals["first_edit_smoke"] += prefix == "first_edit" and smoke
        written |= editing
        usage = r["usage"]
        totals[prefix + "_turns"] += 1
        totals[prefix + "_tools"] += len(tools)
        totals[prefix + "_input"] += usage["prompt_tokens"]
        totals[prefix + "_fresh"] += (
            usage["prompt_tokens"] - usage["prompt_tokens_details"]["cached_tokens"]
        )
        totals[prefix + "_reasoning"] += usage["completion_tokens_details"][
            "reasoning_tokens"
        ]
        totals[prefix + "_output"] += usage["completion_tokens"]
        totals[prefix + "_s"] += r["duration_s"]
        if i == len(requests) - 1:
            totals["last_input"] = usage["prompt_tokens"]
    for p in PHASES:
        for k in ("turns", "tools", "input", "fresh", "reasoning", "output", "s"):
            totals[p + "_" + k] = round(totals[p + "_" + k], 5)
    return totals


def measure(root, row, starters):
    parent = root / "relay-fix" if row["replay"] == "1" else root
    d = parent / f"pair-{int(row['pair']):03d}" / row["client"]
    totals = classify(d)
    initial = starters[row["task"]]
    submission = history_audit.collect(d / "initial", initial)
    check(
        submission is not None
        and h.fingerprint(submission) == run.read(d / "review.json")["initial"],
        "source drift",
    )
    totals["changed_files"] = sum(initial.get(k) != v for k, v in submission.items())
    check(
        sum(totals[p + "_turns"] for p in PHASES) == int(row["initial_requests"]),
        "missing requests",
    )
    check(totals["first_edit_turns"] == 1, "missing edit marker")
    check(totals["calls"] == int(row["initial_tools"]), "tool total")
    for metric, name in [
        ("reasoning", "reasoning"),
        ("input", "inputs"),
        ("output", "output"),
    ]:
        check(
            sum(totals[p + "_" + metric] for p in PHASES)
            == int(row["initial_" + name]),
            "usage mismatch",
        )
    check(
        abs(
            sum(totals[p + "_s"] for p in PHASES)
            + float(row["initial_interrupted_s"])
            - float(row["initial_api_s"])
        )
        < 0.001,
        "clock drift",
    )
    return dict(
        **{
            k: row[k]
            for k in (
                "pair",
                "task",
                "repeat",
                "client",
                "draft",
                "draft_s",
                "initial_usd",
                "initial_missing",
                "initial_interrupted_s",
            )
        },
        **totals,
    )


def stage_cost(row, p):
    inputs = int(row[p + "_input"])
    if not int(row[p + "_turns"]):
        check(not inputs and not int(row[p + "_output"]), "usage without a request")
        return Decimal(0)
    return Decimal(
        price(
            dict(
                model="direct",
                inputs=inputs,
                cached=inputs - int(row[p + "_fresh"]),
                output=int(row[p + "_output"]),
            )
        )["usd"]
    )


def summarize(rows):
    for r in rows:
        check(
            sum(stage_cost(r, p) for p in PHASES) == Decimal(r["initial_usd"]),
            "stage costs",
        )
    for p in PHASES:
        pi, fh = [
            sum(stage_cost(r, p) for r in rows if r["client"] == c)
            for c in ("pi", "freehand")
        ]
        print(p, "Pi USD", pi, "FreeHand USD", fh, "difference", fh - pi)
    for k in (
        "calls",
        "changed_files",
        "edit_calls",
        "multi_write_calls",
        "edit_smoke_calls",
        "first_edit_smoke",
        "smoke_calls",
        "nonzero",
        "repeated_command",
        "result_chars",
        "seen_chars",
        "last_input",
        *(p + "_turns" for p in PHASES),
        *(p + "_output" for p in PHASES),
    ):
        groups = [
            [int(r[k]) for r in rows if r["client"] == c] for c in ("pi", "freehand")
        ]
        diffs = [b - a for a, b in zip(*groups, strict=True)]
        grouped = Counter()
        for r in rows:
            grouped[r["task"]] += int(r[k]) if r["client"] == "freehand" else -int(r[k])
        wins = sum(d > 0 for d in grouped.values())
        losses = sum(d < 0 for d in grouped.values())
        print(
            k,
            *map(sum, groups),
            "median delta",
            median(diffs),
            "positive/negative issues",
            wins,
            losses,
            "p",
            sign_test(wins, losses),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, help="private loop directory, only required for extraction"
    )
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    file = args.data / "transcript-analysis.csv"
    workers = loop_report.load(args.data)
    if args.root:
        starters = {}
        for c in run.read(args.data / "loop-manifest.json")["calibration"]:
            src = h.snapshot(c["parent"])
            check(h.fingerprint(src) == c["bad"]["source"], "starter")
            starters[c["name"]] = src
        write_csv(file, [measure(args.root, w, starters) for w in workers])
    with file.open() as f:
        rows = list(csv.DictReader(f))
    for w, r in zip(workers, rows, strict=True):
        check(
            all(
                w[k] == r[k]
                for k in ("pair", "task", "client", "draft", "draft_s", "initial_usd")
            ),
            "assignment",
        )
    summarize(rows)
