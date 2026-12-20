"""Balanced repeats of reconstructed assignments using the same parent selection."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import shutil
import time
from unittest.mock import patch

import preflight_compaction as compaction
from preflight_field import SEED, schedule
from preflight_native import native
from preflight_compaction import runner
from boundary_report import digest, read, require


def order(n):
    if n not in (1, 2, 3):
        raise ValueError("unexpected repetition")
    jobs = schedule()
    if n != 1:
        random.Random(SEED + n - 1).shuffle(jobs)
    return jobs if n != 2 else [(k, b, a) for k, a, b in jobs]


def prepare(base, n, live):
    original = read(base / "manifest.json")
    require(original == runner.manifest(base), "changed original preparation")
    if n == 1:
        return base
    root = base / ("round-" + str(n))
    if live and not root.exists():
        root.mkdir()
        for folder in ("prepare", "memory"):
            shutil.copytree(base / folder, root / folder)
        for k in runner.w.TASKS:
            shutil.copyfile(base / (k + ".checks"), root / (k + ".checks"))
    for t, rec in original["inputs"].items():
        copy = runner.assignment(root, t)
        require(
            copy["inputs"] == rec["inputs"]
            and (copy["memory"] or {}).get("sha256")
            == (rec["memory"] or {}).get("sha256"),
            "different selection",
        )
    return root


def details(root, key, arm):
    path = root / "runs" / key / arm
    (a,) = native.parse_stream((path / "stderr").read_text())[1]
    return a["compactions"]


def run(base, n, jobs, live, regrade, deadline):
    root = prepare(base, n, live)
    prior = {x["task"]: x for x in runner.read_csv(runner.DATA / "preflight-prior.csv")}

    def job(args):
        t, first, second = args
        if deadline and time.time() >= deadline:
            raise TimeoutError("no new pairs after cutoff")
        result = runner.pair(root, args, live, regrade)
        result["round"] = n
        for arm in (first, second):
            result[arm + "_compactions"] = details(root, t, arm)
        print("reconciled", n, t, flush=True)
        return {
            k: v for k, v in prior[t].items() if not k.startswith(("low_", "high_"))
        } | result

    with (
        patch.object(runner, "schedule", lambda: order(n)),
        patch.object(runner, "submit", compaction.submit),
        patch.object(runner, "trace_data", compaction.audit),
    ):
        manifest = runner.manifest(root)
        if live:
            runner.pinned(root / "manifest.json", manifest)
        require(read(root / "manifest.json") == manifest, "changed field plan")
        with ThreadPoolExecutor(jobs) as pool:
            rows = list(pool.map(job, order(n), buffersize=jobs))
        require(runner.manifest(root) == manifest, "plan drift")
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("--round", type=int, choices=(1, 2, 3), action="append")
    p.add_argument("--live", action="store_true")
    p.add_argument("--regrade", action="store_true")
    p.add_argument("-j", type=int, default=1)
    p.add_argument("--export", type=Path)
    p.add_argument("--stop-starting", type=float)
    a = p.parse_args()
    base = native.private_base(a.base)
    rounds = a.round or [1, 2, 3]
    require(len(set(rounds)) == len(rounds), "duplicate rounds")
    record = dict(code=digest(Path(__file__)), manifest=digest(base / "manifest.json"))
    if a.live:
        runner.pinned(base / "repetitions.json", record)
    if a.live or any(n != 1 for n in rounds):
        require(read(base / "repetitions.json") == record, "different round plan")
    all_rows = []
    for n in rounds:
        all_rows.extend(run(base, n, a.j, a.live, a.regrade, a.stop_starting))
    if a.export:
        runner.write(a.export, all_rows)
