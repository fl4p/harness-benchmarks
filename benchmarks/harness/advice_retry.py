"""Align relay completions with FreeHand sends when a stalled stream finishes late."""

from contextlib import contextmanager
from math import isfinite
from unittest.mock import patch

from paired_export import check
import prompt_report
import run


def attempts(events):
    intervals = []
    start = first = None
    last = 0
    for event in events:
        t = event["t"]
        check(isfinite(t) and t >= last, "worker clock")
        last = t
        if event["event"] == "send":
            check(start is None, "overlapping worker calls")
            start = t
            first = None
        elif event["event"] == "first":
            check(start is not None and first is None, "orphan first event")
            first = t
        elif event["event"] == "done":
            check(start is not None and t > start, "unmatched worker completion")
            intervals.append((start, t, first))
            start = None
    check(start is None and intervals, "unfinished worker call")
    return intervals


def retry_indices(log):
    retries = {}
    n = 0
    for entry in log:
        if entry["type"] == "model_call":
            n += 1
        if entry["type"] == "retry":
            check(n and entry["layer"] in ("request", "stream"), "unknown retry")
            retries[n - 1] = entry["layer"]
            n += 1
    return n, retries


def align(raw, stamps, times, log):
    """Use client elapsed time on interrupted attempts only. Keep the original usage."""
    records = sorted(raw, key=lambda r: r["t"])
    intervals = attempts(times)
    n, retries = retry_indices(log)
    check(
        n == len(stamps) == len(intervals) == len(records),
        "incomplete request evidence",
    )
    extra = 0
    wire = []
    for i, (r, stamp, (start, end, first)) in enumerate(
        zip(records, stamps, intervals, strict=True)
    ):
        if i in retries:
            check(i + 1 < n and stamp == stamps[i + 1], "retry changed request")
        else:
            check(first is not None, "missing client first event")
        check(
            start <= r["t"] <= end and r["request_hash"] == stamp["request"],
            "unmatched send",
        )
        check(
            isfinite(r["duration_s"]) and 0 <= r.get("first_s", 0) <= r["duration_s"],
            "relay timing",
        )
        if i not in retries:
            check(
                r.get("done")
                and r.get("finish")
                and r.get("usage")
                and "error" not in r,
                "missing client retry",
            )
        else:
            check("usage" not in r and not r.get("finish"), "ambiguous retry usage")
            extra += max(0, r["t"] + r["duration_s"] - end)
            r = dict(r, duration_s=end - start)
        wire.append(r)
    return wire, dict(client_retries=len(retries), late_relay_s=round(extra, 4))


@contextmanager
def worker_view(root, plan):
    """Present relay rows in request order to the existing grader. Never edit the raw logs."""
    lines = run.lines
    inspect = prompt_report.inspect
    views = {}
    metadata = {}
    for job in plan:
        for arm in job["clients"]:
            d = root / f"pair-{job['pair']:03d}" / arm
            path = d / "wire-1"
            views[path], metadata[d] = align(
                list(lines(path)),
                list(lines(d / "tools.jsonl")),
                lines(d / "fh/timing"),
                lines(d / "log-1"),
            )

    def read(path):
        return iter(views[path]) if path in views else lines(path)

    def augmented(d, *args):
        row = inspect(d, *args)
        check(row["missing"] == metadata[d]["client_retries"], "unaccounted usage")
        return dict(row, **metadata[d])

    with (
        patch.object(run, "lines", read),
        patch.object(prompt_report, "inspect", augmented),
    ):
        yield
