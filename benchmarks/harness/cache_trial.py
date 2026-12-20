"""Interleave original and fixed FreeHand Responses adapters on 30 Astra tasks."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
import argparse
import hashlib
import os
from pathlib import Path
import tempfile
import random

import focused
import paired
import paired_export
import run
from paired_stats import write_csv
from price import price


def verify_layout(d, variant):
    (trace,) = (d / "fh/trace").iterdir()
    blobs = {e["h"]: e["v"] for e in run.lines(trace / "blobs.jsonl")}
    count = 0
    hits = []
    first = None
    for event in run.lines(trace / "requests.jsonl"):
        if event["kind"] == "request":
            frame = blobs[event["frame"]]
            if count == 0:
                first = blobs[event["add"][0]]
            if event["keep"] != count:
                raise RuntimeError("Unexpected prefix change")
            count = event["items"]
            moved = first["role"] == "developer" and "instructions" not in frame
            if (variant == "candidate") != moved or (
                not moved and not frame.get("instructions")
            ):
                raise RuntimeError(f"Unexpected instruction placement in {d.name}")
        elif event["kind"] == "response":
            hits.append(event["usage"]["input_tokens_details"]["cached_tokens"])
    return dict(
        first_hit=next((n for n, h in enumerate(hits, 1) if h), None),
        read_requests=sum(bool(x) for x in hits),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "copies", type=Path, help="Parent of control/freehand and candidate/freehand"
    )
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--jobs", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    variants = ["control", "candidate"]
    dirs = {v: args.copies.resolve() / v for v in variants}

    def hashes(path):
        return {
            str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (path / "freehand").rglob("*.py")
        }

    control, candidate = [hashes(dirs[v]) for v in variants]
    if control.keys() != candidate.keys() or {
        k for k in control if control[k] != candidate[k]
    } != {"freehand/runtime/providers.py"}:
        raise ValueError("Expected only the provider implementation to change")
    focused.check_policy()
    run.policy = focused.policy
    cases = [c for c in paired.SUITE if not args.smoke or c["name"] == "csv-comments"]
    plan = [
        dict(
            task=c["name"],
            group=c["group"],
            client="freehand",
            model="astra",
            variant=v,
            repeat=1,
        )
        for c in cases
        for v in variants
    ]
    random.Random(args.seed).shuffle(plan)
    plan = [dict(j, order=i) for i, j in enumerate(plan, 1)]
    if not args.live:
        return
    root = Path(tempfile.mkdtemp(prefix="fh-cache.", dir="/tmp")).resolve()
    print(root, flush=True)
    m = paired.manifest(args)
    m["plan"] = plan
    for name in ("focused.py", "cache_trial.py", "paired_export.py", "price.py"):
        m["hashes"][name] = hashlib.sha256((run.HERE / name).read_bytes()).hexdigest()
    m["adapters"] = {
        v: hashes(dirs[v])["freehand/runtime/providers.py"] for v in variants
    }
    paired.save(root / "manifest.json", m)
    normal = run.freehand

    def launcher(d, client, env, *rest):
        cmd = normal(d, client, env, *rest)
        variant = plan[int(d.name.split("-")[-1]) - 1]["variant"]
        # The model's shell retains the ordinary sandbox settings.
        env["PYTHONPATH"] = str(dirs[variant])
        return cmd

    run.freehand = launcher

    def trial(job):
        d = root / f"trial-{job['order']:03d}"
        paired.dispatch(root, job)
        record = paired_export.audit(d, job)
        if not record.get("error"):
            record.update(verify_layout(d, job["variant"]))
        return {**record, **price(record)}

    with ThreadPoolExecutor(args.jobs) as pool:
        rows = []
        for future in as_completed([pool.submit(trial, j) for j in plan]):
            rows.append(future.result())
            if len(rows) % 10 == 0 or rows[-1].get("error"):
                print(len(rows), Counter(r["grade"] for r in rows), flush=True)
    write_csv(root / "cache-results.csv", sorted(rows, key=lambda r: r["order"]))
    print(Counter((r["variant"], r["grade"], bool(r.get("cached"))) for r in rows))


if __name__ == "__main__":
    main()
