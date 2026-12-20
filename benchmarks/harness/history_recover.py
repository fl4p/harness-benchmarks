"""Repeat only attempts interrupted by host sleep, retaining the original evidence."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import tempfile
import os

from history_audit import clock_gap, fixtures
import history_run
from paired import save
from run import read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    m = read(root / "manifest.json")
    bundle = fixtures(m)
    affected = []
    for j in m["plan"]:
        p = root / f"trial-{j['order']:03d}/record.json"
        if p.exists() and clock_gap(read(p)) > 1:
            affected.append(j)
    print("Interrupted", len(affected), [j["order"] for j in affected], flush=True)
    if not affected or not args.live:
        return
    os.umask(0o077)
    dest = Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-recovery.")).resolve()
    print(dest, flush=True)
    save(dest / "recovery.json", dict(jobs=args.jobs, plan=affected))
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = [
            pool.submit(
                history_run.attempt, dest, j, bundle[j["task"]][0], m["project"]
            )
            for j in affected
        ]
        for f in as_completed(futures):
            r = f.result()
            print(r["order"], r["rc"], r["wall_s"], flush=True)


if __name__ == "__main__":
    main()
