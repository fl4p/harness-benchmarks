"""Run four FreeHand baselines or replicate just DeepSeek on Standard."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import random
import secrets
import shutil
import subprocess
import tempfile
import time

import history_fixtures as h
from history_cases import CASES, ISSUES
import paired
import run
import tune

TIMEOUT = 480
STANDARD = {"direct": "accounts/fireworks/models/deepseek-v4p1-flash-1214"}
RULES = f"""Use /bin/bash. Work only in this isolated directory. The project's Python package is under src.
Fix the issue in production Python code under src. Keep existing APIs and unrelated behavior. Do not edit the tests or runner.
Use ./check to run the public axis smoke tests. They do not reproduce the bug. Make your own focused checks as needed.
Use {h.PY} -B with PYTHONPATH=src for Python including pytest and the project dependencies. Use .tmp/ for scratch files.
Do not access credentials, external files or session history. Summarize the fix and tests briefly."""


def profile(model):
    return tune.settings("ultra" if model == "direct" else model, "base")


def schedule(seed, standard=False):
    rng = random.Random(seed)
    plan = []
    for rep in range(1, 4):
        block = [(case[0], model) for case in CASES for model in tune.MODELS]
        rng.shuffle(block)
        for task, model in block:
            if standard and model != "ultra":
                continue
            plan.append(
                dict(
                    order=len(plan) + 1,
                    task=task,
                    model="direct" if standard else model,
                    repeat=rep,
                    client="freehand",
                    variant="base",
                )
            )
    return plan


def hashes():
    return {
        f: h.digest((run.HERE / f).read_bytes())
        for f in [
            "history_run.py",
            "history_fixtures.py",
            "history_cases.py",
            "meter.py",
            "tune_meter.py",
            "run.py",
            "paired.py",
            "focused.py",
            "tune.py",
            "price.py",
        ]
    }


def runtime():
    py = Path(shutil.which("freehand")).resolve().parent / "python"
    path = Path(
        subprocess.check_output(
            [py, "-I", "-B", "-c", "import freehand; print(freehand.__file__)"],
            text=True,
        ).strip()
    ).parent
    return dict(
        freehand=subprocess.check_output(["freehand", "--version"], text=True).strip(),
        installed={
            f: h.digest((path / f).read_bytes())
            for f in [
                "runtime/agent.py",
                "runtime/providers.py",
                "session.py",
                "cli.py",
            ]
        },
        python=subprocess.check_output(
            [
                h.PY,
                "-I",
                "-B",
                "-c",
                "import sys,pytest,numpy,scipy,cv2,pymupdf,PIL;print(sys.version,*[m.__version__ for m in (pytest,numpy,scipy,cv2,pymupdf,PIL)])",
            ],
            text=True,
        ).strip(),
    )


def command(d, model, project, task):
    work = d / "work"
    env = dict(
        PATH="/bin:/opt/homebrew/bin:/usr/bin:/usr/local/bin",
        SHELL="/bin/bash",
        HOME=str(Path.home()),
        TMPDIR=str(work / ".tmp") + "/",
        PYTHONPATH=str(work / "src"),
        PYTHONDONTWRITEBYTECODE="1",
    )
    cmd = run.freehand(d, "freehand", env, RULES, ISSUES[task], False, model)
    cmd[1] = str(run.HERE / "tune_meter.py")
    cfg = profile(model)
    route = (STANDARD if model == "direct" else tune.MODELS)[model]
    if cmd[cmd.index("--model") + 1] != route:
        raise ValueError("unexpected FreeHand route")
    cmd[cmd.index("--effort") + 1] = cfg["effort"]
    home = d / "fh"
    config = run.read(home / "config.json")
    config["status_line"] = True
    config["shell_environment_policy"]["set"].update(
        OPENBLAS_NUM_THREADS="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
    )
    if model == "glm":
        config["request_extra"]["reasoning_effort"] = cfg["effort"]
    if model not in tune.RESPONSES:
        env["FH_BENCH_PROJECT"] = project
    paired.save(home / "config.json", config)
    paired.save(home / "worker-prompts.json", {route: cfg["text"]})
    (d / "sandbox.sb").write_text(h.policy(d))
    return cmd, env


def attempt(root, job, source, project):
    d = root / f"trial-{job['order']:03d}"
    work = d / "work"
    (work / ".tmp").mkdir(parents=True)
    h.write(work, source)
    cmd, env = command(d, job["model"], project, job["task"])
    record = dict(job, start_s=time.time())
    start = time.monotonic()
    try:
        with (d / "log").open("w") as log, (d / "errors").open("w") as err:
            rc = subprocess.run(
                cmd,
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=err,
                timeout=TIMEOUT,
            ).returncode
    except subprocess.TimeoutExpired:
        rc = 124
    elapsed = time.monotonic() - start
    paired.save(d / "result", [rc, elapsed])
    record.update(wall_s=round(elapsed, 3), end_s=time.time(), rc=rc)
    paired.save(d / "record.json", record)
    return record


def preflight():
    if len(CASES) != 20 or {c[0] for c in CASES} != ISSUES.keys():
        raise ValueError("case list")
    with ThreadPoolExecutor(5) as pool:
        calibration = list(pool.map(h.calibrate, CASES))
    with tempfile.TemporaryDirectory(dir="/tmp") as t:
        d = Path(t).resolve()
        work = d / "work"
        (work / ".tmp").mkdir(parents=True)
        h.write(work, h.snapshot(CASES[0][1] + "^"))
        (d / "profile").write_text(h.policy(d))
        (d / "private").write_text("denied")
        subprocess.run(
            [
                "sandbox-exec",
                "-f",
                str(d / "profile"),
                "/bin/bash",
                "-c",
                "set -e; test ! -r ../private; test ! -r "
                + str(h.REPO / "src/datasheet_chart_digitizer/__init__.py")
                + "; rg -l 'import' src > /dev/null; ./check",
            ],
            cwd=work,
            env=dict(
                PATH="/bin:/opt/homebrew/bin:/usr/bin",
                HOME=str(work),
                TMPDIR=str(work / ".tmp"),
            ),
            check=True,
        )
    return calibration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=9101)
    parser.add_argument("--jobs", type=int, default=24)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--standard", action="store_true", help="only 60 DeepSeek 1214 Standard trials")
    args = parser.parse_args()
    os.umask(0o077)
    start = time.monotonic()
    version = runtime()
    cal = preflight()
    print(
        "Calibrated",
        len(cal),
        "snapshots in",
        round(time.monotonic() - start, 1),
        "s",
        flush=True,
    )
    if not args.live:
        return
    if not args.standard:
        run.credentials()
    if not os.environ.get("FIREWORKS_API_KEY"):
        raise RuntimeError("Fireworks key required")
    root = Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-history.")).resolve()
    print(root, flush=True)
    plan = schedule(args.seed, args.standard)
    models = STANDARD if args.standard else tune.MODELS
    project = "fhbench-" + secrets.token_hex(6)
    source = {c["name"]: h.snapshot(c["parent"]) for c in cal}
    for c in cal:
        if h.fingerprint(source[c["name"]]) != c["bad"]["source"]:
            raise ValueError(c["name"])
    paired.save(
        root / "manifest.json",
        dict(
            seed=args.seed,
            jobs=args.jobs,
            timeout=TIMEOUT,
            plan=plan,
            project=project,
            issues=ISSUES,
            rules=RULES,
            calibration=cal,
            hashes=hashes(),
            runtime=version,
            models=models,
            settings={k: profile(k) for k in models},
        ),
    )
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = [
            pool.submit(attempt, root, j, source[j["task"]], project) for j in plan
        ]
        for i, future in enumerate(as_completed(futures), 1):
            r = future.result()
            if i % 10 == 0 or r["rc"]:
                print(
                    i,
                    r["order"],
                    r["model"],
                    r["rc"],
                    round(time.monotonic() - start, 1),
                    flush=True,
                )


if __name__ == "__main__":
    main()
