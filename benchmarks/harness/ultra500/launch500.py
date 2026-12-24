"""Run full matched blocks with controlled concurrency and persistent evidence."""

import argparse
import fcntl
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from schedule500 import (
    FIRST,
    ROOT,
    MODEL,
    ARMS,
    load,
    verified,
    inputs,
    rotate,
    check,
    json,
)
from trial500 import trial, rt, require_route, SPEC
from pool import four


def execute(keys, rows, jobs):
    def one(key):
        rep, t, a = key
        d = ROOT / "run" / str(rep) / t / a
        if d.exists():
            check(key, d)
            return
        if (ROOT / "HOLD").exists() or shutil.disk_usage(ROOT).free < 10_000_000_000:
            raise RuntimeError("paused")
        print("start", key, time.time(), flush=True)
        res = trial(key, rows[t], d)
        if res["status"] not in ("completed", "timeout"):
            raise RuntimeError(f"inspect {d}")
        check(key, d)

    with ThreadPoolExecutor(jobs) as pool:
        for i in range(0, len(keys), 25):
            block = keys[i : i + 25]
            pending = [
                k
                for k in block
                if not (ROOT / "run" / str(k[0]) / k[1] / k[2]).exists()
            ]
            if pending:
                print("block", i, len(pending), "pending", flush=True)
            for _ in pool.map(one, block, buffersize=jobs):
                pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--first", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    lock = (ROOT / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    a, b = load()
    rows = a | b
    require_route(
        *rt.resolve_worker_route(
            harness="pi-minimal", prompt_name=None, model_spec=SPEC, effort="high"
        )
    )
    for arm in ARMS:
        smoke = json.loads((ROOT / "smoke1" / arm / "result.json").read_text())
        if smoke["status"] != "completed" or smoke["stats"]["requested_model"] != MODEL:
            raise ValueError(arm)
    roster = FIRST if args.first else json.loads((ROOT / "roster.json").read_text())
    if not args.first and len(set(roster)) != 500:
        raise ValueError("missing issues")
    for t in roster:
        if not verified(rows[t]):
            raise ValueError(t)
    keys = [
        key for rep in ([1] if args.first else [1, 2, 3]) for key in rotate(roster, rep)
    ]
    if len(set(keys)) != (25 if args.first else 7500):
        raise ValueError("schedule")
    manifest = dict(
        model=MODEL, effort="high", hashes=inputs(), keys=[list(k) for k in keys]
    )
    path = ROOT / ("first.json" if args.first else "manifest.json")
    if not args.first:
        first = json.loads((ROOT / "first.json").read_text())
        if first != {**manifest, "keys": manifest["keys"][:25]}:
            raise ValueError("first block changed")
    if path.exists() and manifest != json.loads(path.read_text()):
        raise ValueError("manifest mismatch")
    print(len(keys), "planned", flush=True)
    if args.live:
        if not path.exists():
            four.write(path, manifest)
        execute(keys, rows, args.jobs)
        print("finished", len(keys), flush=True)


if __name__ == "__main__":
    main()
