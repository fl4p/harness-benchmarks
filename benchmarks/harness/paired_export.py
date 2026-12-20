"""Audit a completed private run and export its redacted per-attempt table."""

import argparse
from collections import Counter
import csv
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import tempfile
import time

import paired
import run


def check(ok, message):
    if not ok:
        raise ValueError(message)


def validate_route(d, record):
    client = record["client"]
    model = record["model"]
    expected, effort = (run.ASTRA, "medium") if model == "astra" else (run.ULTRA, "max")
    if client in ("freehand", "freehand-rules"):
        log = list(run.lines(d / "log"))
        check(log[-1]["model"] == expected, "unexpected FreeHand model")
        trace = next((d / "fh/trace").iterdir())
        frames = {e["h"]: e["v"] for e in run.lines(trace / "blobs.jsonl")}
        requests = [
            frames[e["frame"]]
            for e in run.lines(trace / "requests.jsonl")
            if e["kind"] == "request"
        ]
        check(len(requests) == record["requests"], "missing FreeHand request")
        for req in requests:
            level = (
                req.get("reasoning_effort")
                if model == "ultra"
                else req["reasoning"]["effort"]
            )
            check(
                req["model"] == expected and level == effort,
                "unexpected request target",
            )
    elif client == "pi":
        ev = list(run.lines(next((d / "logs").glob("*.jsonl"))))
        check(
            [e["thinkingLevel"] for e in ev if e["type"] == "thinking_level_change"]
            == [effort],
            "Pi effort",
        )
        target = "openai-codex-responses" if model == "astra" else "openai-completions"
        check(
            all(
                m["api"] == target and m["model"] == expected
                for e in ev
                if (m := e.get("message", {})).get("role") == "assistant"
            ),
            "Pi model",
        )
    elif client == "codex":
        check(model == "astra", "unexpected Codex route")
        # This CLI's aggregate usage names cache writes differently from the API.
        usage = list(run.lines(d / "log"))[-1]["usage"]
        record["cache_write"] = usage.get(
            "cache_write_input_tokens", record.get("cache_write")
        )
    else:
        raise ValueError(client)


def audit(d, job):
    record = run.read(d / "record.json")
    check(all(record[k] == v for k, v in job.items()), f"wrong job {d.name}")
    check(not (d / "pi/auth.json").exists(), f"temporary auth exists {d.name}")
    if record.get("error"):
        check(
            record["grade"] in ("timeout", "unverified"),
            "client error marked successful",
        )
        return record
    rc, wall = run.read(d / "result")
    check(rc == 0 and round(wall, 3) == record["wall_s"], "client timing changed")
    for group in [
        run.metrics(d, job["client"], job["model"]),
        paired.assess(paired.CASES[job["task"]], paired.submission(d / "work")),
    ]:
        check(
            all(record[k] == v for k, v in group.items()), f"replay mismatch {d.name}"
        )
    validate_route(d, record)
    check(
        record["inputs"] >= record["cached"] >= 0 and record["output"] > 0,
        "invalid usage",
    )
    if record.get("cache_write") is not None:
        check(
            0 <= record["cache_write"] <= record["inputs"] - record["cached"],
            "invalid cache write",
        )
    return record


def verify(root):
    m = run.read(root / "manifest.json")
    check(
        m == paired.manifest(argparse.Namespace(seed=m["seed"], jobs=m["jobs"])),
        "manifest or source changed",
    )
    actual = set(root.glob("trial-*"))
    want = {root / f"trial-{job['order']:03d}" for job in m["plan"]}
    check(len(actual) == 450 and actual == want, "expected all 450 attempts")

    def replay(job):
        return audit(root / f"trial-{job['order']:03d}", job)

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(replay, m["plan"]))


def domain_sensitivity(root, records):
    """Post hoc check of one ambiguous edge case, kept outside the main table."""
    variant = dict(paired.CASES["domain-errors"])
    old = "('0xF', '', None)"
    check(variant["hidden"].count(old) == 1, "domain-errors check changed")
    variant["hidden"] = variant["hidden"].replace(old, "('0xF', '')")
    paired.calibrate(variant)
    effects = Counter()
    for r in records:
        if r["task"] == "domain-errors" and not r.get("error"):
            work = root / f"trial-{r['order']:03d}" / "work"
            score = paired.assess(variant, paired.submission(work))
            effects[r["grade"], score["grade"]] += 1
    print("domain-errors (original, strings only)", dict(effects))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--sensitivity",
        action="store_true",
        help="also check domain-errors on string inputs only",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    start = time.monotonic()
    records = verify(root)
    with tempfile.NamedTemporaryFile(mode="w", dir=root, delete=False) as f:
        writer = csv.DictWriter(f, fieldnames=paired.COLS)
        writer.writeheader()
        writer.writerows(records)
    out = root / "audited.csv"
    Path(f.name).replace(out)
    print(out)
    print(Counter(r["grade"] for r in records))
    print(f"Audit took {time.monotonic() - start:.3f}s")
    print("Exporter SHA-256", hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    print("CSV SHA-256", hashlib.sha256(out.read_bytes()).hexdigest())
    if args.sensitivity:
        domain_sensitivity(root, records)


if __name__ == "__main__":
    main()
