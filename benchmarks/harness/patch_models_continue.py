"""Start the second round after the first round stopped with a client timeout."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time

from paired_export import check
import patch_models as study
from patch_models_score import schedule
from patch_score import read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    manifest = read(root / "manifest.json")
    hashes, baseline = study.sources()
    check(
        hashes == manifest["sha256"] and baseline["fixtures"] == manifest["fixtures"],
        "study drift",
    )
    jobs = list(schedule(manifest))
    first = [root / j["id"] / "record.json" for j in jobs if j["rep"] == 1]
    pending = [j for j in jobs if j["rep"] == 2]
    while not all(p.is_file() for p in first):
        if not args.live or any((root / j["id"]).exists() for j in pending):
            return
        time.sleep(5)
    results = [read(p)["result"][0] for p in first]
    if not any(results):
        return
    check(set(results) <= {0, 124}, "unexpected client failure")
    check(
        all(not (root / j["id"]).exists() for j in pending), "round two already started"
    )
    if args.live:
        with ThreadPoolExecutor(manifest["concurrency"]) as pool:
            list(
                pool.map(lambda j: study.launch(root, j, manifest["fixtures"]), pending)
            )


if __name__ == "__main__":
    main()
