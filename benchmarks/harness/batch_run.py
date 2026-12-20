"""Paired system prompt experiment on the same dsdig repair fixtures."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import time

import history_fixtures as h
import history_run as history
import loop_run as loop
import loop_cases as cases
import loop_wire as wire
import loop_launch as launch
import paired
from paired_export import check
import run

SEED = 9121
RULE = "When several read-only checks are independent, issue them as separate Bash tool calls in the same response, waiting for results before any dependent step."
ARMS = ("base", "batch")


def schedule():
    return [
        dict(j, clients=[dict(zip(loop.CLIENTS, ARMS))[x] for x in j["clients"]])
        for j in loop.schedule(SEED)
    ]


def hashes():
    return dict(
        loop.hashes(),
        **{
            k: h.digest((run.HERE / k).read_bytes())
            for k in ("batch_meter.py", "batch_run.py")
        },
    )


def stock():
    py = Path(shutil.which("freehand")).resolve().parent / "python"
    return subprocess.check_output(
        [
            py,
            "-I",
            "-B",
            "-c",
            "from freehand import session;print(session.PROMPT.read_text(),end='')",
        ],
        text=True,
    )


def template(base, arm):
    check(arm in ARMS and RULE not in base, "prompt baseline")
    return base + ("\n" + RULE + "\n" if arm == "batch" else "")


def attempt(d, src, task, mem, server, system):
    (d / "work/.tmp").mkdir(parents=True)
    h.write(d / "work", src)
    (d / "system").write_text(system)
    session = launch.Session(d, "freehand", server)
    session.cmd[1] = str(run.HERE / "batch_meter.py")
    session.env["FH_BENCH_PROMPT"] = str(d / "system")
    try:
        start = time.monotonic()
        session.turn(launch.prompt(cases.ISSUES[task], mem))
        files, public = loop.capture(d, src, d / "draft")
        total = time.monotonic() - start
        (actual,) = (d / "fh/sessions").glob("*/prompt.md")
        check(actual.read_text() == system, "prompt mismatch")
        paired.save(
            d / "complete.json",
            dict(
                start_s=start,
                draft_s=total,
                public=public,
                submission=h.fingerprint(files),
            ),
        )
    finally:
        session.close()


def probe(root, base, mem):
    for arm in ARMS:

        def mock(raw, project):
            msg = json.loads(raw)["messages"][0]
            check(
                msg["role"] == "system"
                and (RULE in msg["content"]) == (arm == "batch"),
                "wire treatment",
            )
            return launch.simulated(raw, project)

        with wire.gateway("mock", mock) as server:
            d = root / "probe" / arm
            (d / "work/.tmp").mkdir(parents=True)
            (d / "system").write_text(template(base, arm))
            (d / "private").write_text("private")
            sess = launch.Session(d, "freehand", server)
            sess.cmd[1] = str(run.HERE / "batch_meter.py")
            sess.env["FH_BENCH_PROMPT"] = str(d / "system")
            try:
                sess.turn(launch.prompt("Exercise Bash once.", mem))
                check(
                    (d / "work/.tmp/executed").is_file()
                    and len(list(run.lines(d / "wire-1"))) == 2,
                    "probe",
                )
            finally:
                sess.close()
    print("Both system prompts and Bash isolation verified", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--jobs", type=int, default=24)
    args = parser.parse_args()
    os.umask(0o077)
    root = Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-batch.")).resolve()
    print(root, flush=True)
    base = stock()
    mem = launch.memory()
    probe(root, base, mem)
    plan = schedule()
    cal = history.preflight()
    with ThreadPoolExecutor(4) as pool:
        cal += list(pool.map(cases.calibrate, cases.EXTRA))
    src = {c["name"]: h.snapshot(c["parent"]) for c in cal}
    for c in cal:
        check(h.fingerprint(src[c["name"]]) == c["bad"]["source"], "starter")
    check(set(src) == set(cases.ISSUES), "incomplete fixtures")
    project = "fhbench-" + secrets.token_hex(6)
    m = dict(
        seed=SEED,
        jobs=args.jobs,
        model=wire.MODEL,
        effort="high",
        plan=plan,
        runtime=loop.version(),
        hashes=hashes(),
        issues=cases.ISSUES,
        calibration=cal,
        project=project,
        memory_hash=h.digest(mem.encode()),
        rule=RULE,
        system={a: h.digest(template(base, a).encode()) for a in ARMS},
        prompts={
            task: h.digest(launch.prompt(issue, mem).encode())
            for task, issue in cases.ISSUES.items()
        },
    )
    paired.save(root / "manifest.json", m)
    (root / "memory").write_text(mem)
    print("Calibrated", len(cal), "issues", flush=True)
    if not args.live:
        return
    check(bool(os.environ.get("FIREWORKS_API_KEY")), "key missing")

    def forward(raw, project):
        b = json.loads(raw)
        system = b["messages"][0]["content"]
        arm = "batch" if RULE in system else "base"
        check("/" + arm + "/fh/sessions/" in system, "arm mismatch")
        return wire.forward(raw, project)

    with wire.gateway(project, forward) as server:

        def pair(j):
            for arm in j["clients"]:
                d = root / f"pair-{j['pair']:03d}" / arm
                try:
                    attempt(
                        d, src[j["task"]], j["task"], mem, server, template(base, arm)
                    )
                except Exception as exc:
                    print(
                        "Error",
                        j["pair"],
                        arm,
                        type(exc).__name__,
                        str(exc)[:65],
                        flush=True,
                    )

        with ThreadPoolExecutor(args.jobs) as pool:
            jobs = [pool.submit(pair, j) for j in plan]
            for i, future in enumerate(as_completed(jobs), 1):
                future.result()
                if i % 5 == 0 or i == len(plan):
                    print("Pairs", i, flush=True)


if __name__ == "__main__":
    main()
