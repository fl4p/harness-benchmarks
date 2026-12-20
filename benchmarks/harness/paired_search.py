"""Supplement the 450-run suite with 180 FreeHand trials using search.md."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import hashlib
import os
from pathlib import Path
import tempfile
import time

import paired
import paired_export
import run


def manifest(args):
    m = paired.manifest(args)
    # Retain exactly the same randomized order within the subset.
    subset = [j for j in m["plan"] if j["client"] == "freehand"]
    m["plan"] = [
        dict(j, client="freehand-rules", order=i) for i, j in enumerate(subset, 451)
    ]
    for name in ("search.md", "paired_search.py"):
        m["hashes"][name] = hashlib.sha256((run.HERE / name).read_bytes()).hexdigest()
    if len(subset) != 180 or not (run.HERE / "search.md").read_text().strip():
        raise ValueError("Unexpected subset or missing search text")
    return m


def audit(root, expected):
    if run.read(root / "manifest.json") != expected:
        raise ValueError("Manifest mismatch")
    text = (run.HERE / "search.md").read_text().strip()

    def replay(job):
        d = root / f"trial-{job['order']:03d}"
        result = paired_export.audit(d, job)
        if not result.get("error"):
            (task,) = (d / "fh/sessions").glob("*/task.md")
            if task.read_text().count(text) != 1:
                raise ValueError(f"Expected one search instruction in {d.name}")
        return result

    start = time.monotonic()
    with ThreadPoolExecutor(4) as pool:
        records = list(pool.map(replay, expected["plan"]))
    paired_export.domain_sensitivity(root, records)
    print(
        "Replayed",
        Counter(r["grade"] for r in records),
        "in",
        round(time.monotonic() - start, 2),
        "seconds",
    )
    # FreeHand usage needs no adjustment on export.
    paired.export(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--jobs", type=int, default=12)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--audit", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    expected = manifest(args)
    if args.audit:
        return audit(args.audit.resolve(), expected)
    paired.preflight()
    if not args.live:
        return
    run.credentials()
    if not os.environ.get("FIREWORKS_API_KEY"):
        raise RuntimeError("FIREWORKS_API_KEY missing")
    root = Path(tempfile.mkdtemp(prefix="paired-search.", dir="/tmp")).resolve()
    print(root, flush=True)
    paired.save(root / "manifest.json", expected)
    with (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        counts = Counter()
        with ThreadPoolExecutor(args.jobs) as pool:
            jobs = [pool.submit(paired.dispatch, root, j) for j in expected["plan"]]
            for i, future in enumerate(as_completed(jobs), 1):
                counts[future.result()["grade"]] += 1
                if i % 15 == 0:
                    print(i, dict(counts), flush=True)
        audit(root, expected)
        if counts["pass"] != 180:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
