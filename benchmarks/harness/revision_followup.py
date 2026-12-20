"""Secondary experiment: release one more test, keep the others withheld."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import os
from pathlib import Path
import subprocess
import time

import revision_cases as cases
from revision_cases import r, repair, split
from revision_run import jobs, tree

SECOND = "tests/test_followup.py"


def select(base, key):
    spec = cases.TASKS[key]
    if len(spec["hidden"]) < 2:
        return None
    bad = r.load(base / (key + ".fresh"))["bad"]
    failing = {n.split("::")[-1].split("[")[0] for n, p in bad.items() if not p}
    # Choose from the starter only, without looking at worker grades.
    name = next(t for t in spec["hidden"] if t in failing)
    mod = spec["module"]
    tests = r.h.tests(spec["revision"], mod)[0]["tests/test_" + mod + ".py"]
    return name, split(tests, {name}, set(spec["hidden"]) - {name})


def context(base, key, effort):
    f = cases.fixture(key)
    parent = base / "fresh" / key / effort
    original = r.load(parent / "first" / "stats")
    files = tree(parent / "first" / "submission")
    if r.load(parent / "done")["failure"] or (parent / "retry").exists():
        raise ValueError("Expected a single public pass")
    name, data = select(base, key)
    files[SECOND] = data
    prompt = repair.assignment(r.prompt(f), SECOND)
    return f, original, files, name, prompt


def trial(base, key, effort, live):
    f, original, files, name, prompt = context(base, key, effort)
    out = base / "followup" / key / effort
    work = out / "work"
    if (out / "done").exists():
        return
    if not work.exists():
        r.h.write(work, files)
        subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    if tree(work) != files:
        raise ValueError(f"Unexpected worktree {work}")
    cfg = r.route("fh-high")
    check = repair.Check(work, work, cfg, cases.python(base), SECOND)
    before = check.run()
    r.save(out / "before", asdict(before))
    if not before.failure:
        r.save(out / "done", asdict(before))
        print(key, effort, "pass", flush=True)
        return
    print(key, effort, "trigger", flush=True)
    if not live:
        return

    def launch(task, previous):
        # The first attempt already ran. Replay the frozen handoff and link
        # only a real additional launch to its original telemetry event.
        if not previous:
            return "", original
        if (out / "launch").exists():
            raise ValueError("Inspect partial launch")
        con = r.routing.connection(
            cfg, {}, r.load(Path.home() / ".pi/agent/models.json")
        )
        r.save(
            out / "launch",
            dict(
                task=r.h.digest(task.encode()),
                initial=r.h.fingerprint(files),
                previous=previous,
                route=cfg,
                start=time.time(),
            ),
        )
        stats = {}
        try:
            answer, stats = r.telemetry.execute(
                lambda: r.runtime.run(
                    cfg, con, work, work, task, stats, cases.python(base)
                ),
                cfg,
                "codex",
                True,
                stats,
                retry_of=previous,
            )
            (out / "answer").write_text(answer)
        finally:
            r.save(out / "stats", stats)
        return answer, stats

    _, _, result = repair.loop(prompt, check, launch, before)
    r.save(out / "done", asdict(result))
    print(key, effort, result.failure or "repaired", flush=True)


def eligible():
    return [(k, e) for k, e in jobs() if len(cases.TASKS[k]["hidden"]) > 1]


if __name__ == "__main__":
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base", type=Path)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("-j", type=int, default=5)
    args = ap.parse_args()
    with ThreadPoolExecutor(args.j) as pool:
        list(
            pool.map(
                lambda job: trial(args.base.resolve(), *job, args.live), eligible()
            )
        )
