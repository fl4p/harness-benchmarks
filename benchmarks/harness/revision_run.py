"""Fresh low/high worker pairs. Retry once on public failure only."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import os
from pathlib import Path
import random
import subprocess
import time
import revision_cases as cases
from revision_cases import r, repair
from worker_recovery import tree


def jobs():
    keys = list(cases.TASKS)
    random.Random(121420).shuffle(keys)
    return [
        (k, e)
        for i, k in enumerate(keys)
        for e in (("low", "high") if i % 2 else ("high", "low"))
    ]


def trial(base, key, effort):
    f = cases.fixture(key)
    meta = r.load(base / (key + ".fresh"))
    r.validate(f, meta)
    root = base / "fresh" / key / effort
    if (root / "done").exists():
        return
    work = root / "work"
    work.mkdir(parents=True)
    r.h.write(work, f.starter)
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    task = repair.assignment(r.prompt(f), cases.PUBLIC)
    check = cases.public(base, work)
    baseline = check.run()
    if not baseline.failure or baseline.suite != meta["suite"]:
        raise ValueError(f"Unverified public baseline {key}")

    def launch(prompt, previous):
        out = root / ("retry" if previous else "first")
        out.mkdir()
        route = r.route("fh-" + ("high" if previous else effort))
        con = r.routing.connection(
            route, {}, r.load(Path.home() / ".pi/agent/models.json")
        )
        r.save(
            out / "launch",
            dict(
                route=route,
                initial=r.h.fingerprint(tree(work)),
                task=r.h.digest(prompt.encode()),
                start=time.time(),
                previous=previous,
            ),
        )
        stats = {}
        try:
            answer, stats = r.telemetry.execute(
                lambda: r.runtime.run(
                    route, con, work, work, prompt, stats, cases.python(base)
                ),
                route,
                "codex",
                True,
                stats,
                retry_of=previous,
            )
            (out / "answer").write_text(answer)
        finally:
            r.save(out / "stats", stats)
        # Freeze the attempt before any revision. The independent grader only runs later.
        files = tree(work)
        if any(p.is_symlink() for p in work.rglob("*")):
            raise ValueError("Unexpected symlink")
        r.h.write(out / "submission", files)
        return answer, stats

    _, _, result = repair.loop(task, check, launch, baseline)
    r.save(root / "done", asdict(result))
    print(
        key,
        effort,
        "retry" if (root / "retry").exists() else "once",
        result.failure or "public pass",
        flush=True,
    )


if __name__ == "__main__":
    os.umask(0o077)
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("keys", nargs="*")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("-j", type=int, default=5)
    args = ap.parse_args()
    base = args.base.resolve()
    tasks = [j for j in jobs() if not args.keys or j[0] in args.keys]
    if set(args.keys) - cases.TASKS.keys():
        ap.error("Unknown task")
    if args.live:
        with ThreadPoolExecutor(args.j) as pool:
            list(pool.map(lambda job: trial(base, *job), tasks))
    else:
        with ThreadPoolExecutor(args.j) as pool:
            list(
                pool.map(
                    lambda key: cases.calibrate(base, key),
                    dict.fromkeys(k for k, _ in tasks),
                )
            )
