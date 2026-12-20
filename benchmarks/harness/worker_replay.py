"""One independent retry from the original tree after a failed external evaluation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
import traceback

import history_fixtures as h
import worker_replay_cases as cases
import worker_selection as previous
from worker_replay_more import PROTOCOLS, PAGES, VIBE

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/delegate/scripts"))
import delegate
import routing
import runtime
import telemetry

ARMS = ("pi-high", "fh-low", "fh-medium", "fh-high")


BATCHES = [
    list(cases.DS),
    ["split", *("bms-" + k for k in PROTOCOLS), *("page-" + k for k in PAGES)],
    list(VIBE),
]
TASKS = sum(BATCHES, [])


def route(arm):
    pi = arm == "pi-high"
    return dict(
        model=previous.MODEL,
        provider=routing.FIRE,
        role="worker",
        web="offline",
        effort=arm.split("-")[1],
        harness="pi-minimal" if pi else "freehand",
        prompt="native" if pi else "compact-both",
    )


def prompt(f):
    return (
        delegate.task_scope("worker", "native")
        + " Use /bin/bash. Work offline in the current repository. No commits. "
        + f.brief
    )


def save(path, data):
    temp = path.with_suffix(".writing")
    temp.write_text(json.dumps(data, sort_keys=True))
    temp.replace(path)


def load(path):
    return json.loads(path.read_text())


def validate(f, meta):
    if (
        meta["starter"] != h.fingerprint(f.starter)
        or meta["tests"] != f.tests
        or meta["brief"] != f.brief
        or not meta["good"]
        or meta["bad"].keys() != meta["good"].keys()
        or any(
            type(v) is not bool
            for label in ("good", "bad")
            for v in meta[label].values()
        )
        or not all(meta["good"].values())
        or all(meta["bad"].values())
    ):
        raise ValueError(f.key)


def grade(f, work, meta):
    files = {}
    for p in work.rglob("*"):
        n = p.relative_to(work).as_posix()
        if n.startswith(".git/") or n == ".git":
            continue
        if p.is_symlink() or not (p.is_dir() or p.is_file()):
            return dict(passed=False, reason="special file")
        if p.is_dir():
            continue
        if p.stat().st_size > 5_000_000:
            return dict(passed=False, reason="oversized")
        files[n] = p.read_bytes()
    changed = [
        n for n in files.keys() | f.starter.keys() if files.get(n) != f.starter.get(n)
    ]
    res = dict(passed=False, source=h.fingerprint(files), changed=sorted(changed))
    if not changed or not all(f.allowed(n) for n in changed):
        return dict(res, reason="scope" if changed else "unchanged")
    try:
        results = f.evaluate(files)
    except (
        RuntimeError,
        KeyError,
        ValueError,
        SyntaxError,
        subprocess.TimeoutExpired,
    ) as e:
        return dict(res, reason="unverified", detail=str(e)[-800:])
    return dict(res, passed=results == meta["good"], reason="tested", results=results)


def trial(base, key, arm):
    f = cases.fixture(key)
    meta = load(base / (key + ".checks"))
    validate(f, meta)
    cfg = route(arm)
    con = routing.connection(cfg, {}, load(Path.home() / ".pi/agent/models.json"))
    previous_id = None
    for attempt in (1, 2):
        out = base / "runs" / f"{key}-{arm}-{attempt}"
        work = out / "work"
        if not (out / "stats").exists():
            out.mkdir(parents=True)
            work.mkdir()
            h.write(work, f.starter)
            subprocess.run(["/usr/bin/git", "init", "-q"], cwd=work, check=True)
            stats = {}
            save(
                out / "launch",
                dict(start=time.time(), task=h.digest(prompt(f).encode()), route=cfg),
            )
            try:
                answer, stats = telemetry.execute(
                    lambda: runtime.run(cfg, con, work, work, prompt(f), stats),
                    cfg,
                    "codex",
                    True,
                    stats,
                    retry_of=previous_id,
                )
                (out / "answer").write_text(answer)
            finally:
                save(out / "stats", stats)
        stats = load(out / "stats")
        if (
            not (out / "answer").exists()
            or stats.get("estimated_usd") is None
            or stats.get("system_sha256")
            != previous.SYSTEM[previous.PI if arm == "pi-high" else previous.FH]
            or stats.get("reported_model") != previous.MODEL
        ):
            raise ValueError(f"unverified launch {out.name}")
        previous_id = stats["run_id"]
        if not (out / "verdict").exists():
            res = grade(f, work, meta)
            save(out / "verdict", res)
            print(out.name, stats["seconds"], res["reason"], res["passed"], flush=True)
        if load(out / "verdict")["passed"]:
            break


def schedule(keys):
    rng = random.Random(121417)
    keys = list(keys)
    rng.shuffle(keys)
    jobs = []
    for i, k in enumerate(keys):
        if i % 4 == 0:
            order = rng.sample(ARMS, 4)
        jobs.extend((k, a) for a in order)
        order = order[1:] + order[:1]
    return jobs


def calibrate(base, k):
    f = cases.fixture(k)
    meta = dict(
        good=f.evaluate(f.reference),
        bad=f.evaluate(f.starter),
        starter=h.fingerprint(f.starter),
        tests=f.tests,
        brief=f.brief,
    )
    validate(f, meta)
    save(base / (k + ".checks"), meta)


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("tasks", nargs="*")
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--batch", type=int, choices=(1, 2, 3))
    args = ap.parse_args()
    base = args.base.resolve()
    base.mkdir(exist_ok=True, parents=True)
    if args.batch:
        if args.tasks:
            ap.error("Select tasks or a batch")
        args.tasks = BATCHES[args.batch - 1]
    tasks = args.tasks or TASKS
    if len(set(tasks)) != len(tasks) or not set(tasks) <= set(TASKS):
        ap.error("Unknown or duplicate assignment")
    with ThreadPoolExecutor(args.j) as pool:
        if not args.live:
            list(pool.map(lambda k: calibrate(base, k), tasks))
            return
        jobs = (
            schedule(tasks)
            if args.tasks
            else [job for batch in BATCHES for job in schedule(batch)]
        )
        futures = [pool.submit(trial, base, k, a) for k, a in jobs]
        errors = 0
        for future in futures:
            if future.exception():
                errors += 1
                traceback.print_exception(future.exception())
        if errors:
            raise SystemExit(f"{errors} failed launches")


if __name__ == "__main__":
    main()
