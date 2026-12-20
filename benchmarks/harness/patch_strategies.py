"""Compare adversarial static and executable Astra reviews on the paired dsdig patches."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import secrets
import shutil
import subprocess
import tempfile
import time

from paired_export import check
import patch_cases
from patch_models import BASE, TIMEOUT, digest
import patch_review
from patch_score import read
import run

SEED = 1219
JOBS = 6
VENV = patch_cases.REPO / ".venv"
PY = VENV / "bin/python"
ATTACK = """Act as an adversarial reviewer. Identify the invariants that each change
relies on. Try to falsify them with minimal realistic inputs, especially when
several candidates compete, measurements are incomplete or a proxy for the final
result can look correct. Trace the effect through the consumer. Try to disprove
each suspected bug before reporting it. Give the expected and actual behavior."""
STATIC = """Construct counterexamples by reasoning through the code only.
This is a static review. Do not edit files or run the project."""
EXECUTE = """Test your counterexamples by running small Python probes against the code.
Use at least one successful invocation of a changed function on synthetic inputs.
Use .tmp/probe 'multiline Python here' with double quotes inside the Python.
Here-docs are blocked. The probe loads src/ and project dependencies. Print expected and
observed values. Briefly identify the observed result for any reproduced finding.
You may also report independently justified static findings. Do not edit files."""
START, END = (
    patch_review.PROMPT.split("This is a static review.")[0],
    patch_review.PROMPT.split("Report up to five")[1],
)
PROMPTS = {
    key: START
    + ATTACK
    + "\n"
    + instructions
    + """
Use /bin/bash within this directory. Do not access external files, credentials,
history or the network, or delegate. You may use at most 12 Bash calls in total.
Report up to five"""
    + END
    for key, instructions in (("adversarial", STATIC), ("executable", EXECUTE))
}

# Record actual calls, excluding imports and class definitions. No examples or test
# names from the grading suite appear in the work directory.
PROBE = f"""#!/bin/bash
exec {PY} -I -B -c '
import pathlib, sys
root = pathlib.Path.cwd()/"src"
sys.path.insert(0,str(root))
import datasheet_chart_digitizer as pkg
assert pathlib.Path(pkg.__file__).resolve().is_relative_to(root)
calls = set()
def observe(frame, event, arg):
    if event != "call": return
    code=frame.f_code
    if code.co_flags & 1 and code.co_filename.startswith(str(root)+"/"):
        calls.add(code.co_filename[len(str(root))+1:]+":"+code.co_name)
sys.setprofile(observe)
exec(compile(sys.argv[1] if len(sys.argv)>1 else sys.stdin.read(), "<probe>", "exec"), {{"__name__":"__main__"}})
sys.setprofile(None)
print("PROBE_OK", *sorted(calls), file=sys.stderr)
' "$@"
"""


def schedule():
    rng = random.Random(SEED)
    for rep in (1, 2):
        block = [
            dict(
                patch=f"{p.name}-{fixed}",
                rep=rep,
                strategy=k,
                model="astra",
                client="freehand",
            )
            for p in patch_cases.PATCHES
            for fixed in (0, 1)
            for k in PROMPTS
        ]
        rng.shuffle(block)
        yield from block


def hashes():
    return {
        f: digest(run.HERE / f)
        for f in (
            "patch_strategies.py",
            "patch_cases.py",
            "patch_models.py",
            "patch_models_score.py",
            "patch_review.py",
            "patch_score.py",
            "patch-grading.md",
            "paired_export.py",
            "run.py",
            "meter.py",
            "price.py",
        )
    }


def baseline():
    m = read(BASE.with_name("patch-review-manifest.json"))
    check(digest(BASE) == m["scores_sha256"], "Astra scores changed")
    for name, value in (m["sha256"] | m["scoring_sha256"]).items():
        if name not in ("run.py", "patch_retry.py"):
            check(digest(run.HERE / name) == value, f"source changed: {name}")
    return m


def policy(d, strategy):
    work = d / "work"
    if strategy == "adversarial":
        return (
            run.policy(d, grading=True)
            + f"(deny file-write* (subpath {json.dumps(str(work))}))\n"
        )
    check(strategy == "executable", "strategy")
    return run.policy(d, grading=True, deps=VENV) + (
        f'(allow file-read* (subpath "{PY.resolve().parents[1]}") (subpath "{PY.readlink().parent.parent}"))\n'
        f'(allow file-read-metadata (literal "{d}"))\n'
        f'(deny file-write* (subpath "{work}"))\n'
    )


def setup(d, strategy):
    work = d / "work"
    tmp = work / ".tmp"
    tmp.mkdir()
    if strategy == "executable":
        (tmp / "out").mkdir()
        (tmp / "probe").write_text(PROBE)
        (tmp / "probe").chmod(0o700)
    (d / "sandbox.sb").write_text(policy(d, strategy))


def preflight(root):
    d = root / "preflight"
    work = d / "work"
    shutil.copytree(root / "fixtures" / "recovery-0", work)
    setup(d, "executable")
    (d / "private").write_text("private")
    test = """set -e
test ! -r ../private
test ! -r ../../fixtures/recovery-1/change.diff
if touch src/write-test 2>/dev/null; then exit 1; fi
.tmp/probe '
import numpy, scipy, cv2, pymupdf, sys
from datasheet_chart_digitizer import gate_axis_ocr as g
print(sys.version.split()[0], numpy.__version__, scipy.__version__, cv2.__version__, pymupdf.__version__)
assert g._fill_ticks_from_other_reads([], [], None) == []
'
"""
    result = subprocess.run(
        ["/usr/bin/sandbox-exec", "-f", str(d / "sandbox.sb"), run.BASH, "-c", test],
        env=dict(
            PATH="/bin:/usr/bin:/opt/homebrew/bin",
            HOME=str(work),
            TMPDIR=str(work / ".tmp/out") + "/",
        ),
        cwd=work,
        capture_output=True,
        text=True,
        timeout=30,
    )
    check(
        result.returncode == 0
        and "gate_axis_ocr.py:_fill_ticks_from_other_reads" in result.stderr,
        result.stderr,
    )
    return result.stdout.strip()


def launch(root, job, fixtures):
    d = root / job["id"]
    work = d / "work"
    shutil.copytree(root / "fixtures" / job["patch"], work)
    env = {k: os.environ[k] for k in ("USER", "HOME", "LANG") if k in os.environ}
    env.update(
        SHELL=run.BASH,
        PATH="/bin:/opt/homebrew/bin:" + os.environ["PATH"],
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH="",
        TMPDIR=str(d) + "/",
    )
    key = job["strategy"]
    cmd = run.freehand(
        d,
        "freehand",
        env,
        "Use /bin/bash. Read-only code review.",
        PROMPTS[key],
        False,
        "astra",
    )
    setup(d, key)
    if key == "executable":
        path = d / "fh/config.json"
        config = read(path)
        config["shell_environment_policy"]["set"].update(
            TMPDIR=str(work / ".tmp/out") + "/", OPENBLAS_NUM_THREADS="1"
        )
        path.write_text(json.dumps(config))
    start = time.monotonic()
    with (d / "log").open("x") as out, (d / "errors").open("x") as err:
        try:
            rc = subprocess.run(
                cmd,
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                timeout=TIMEOUT,
            ).returncode
        except subprocess.TimeoutExpired:
            rc = 124
    result = [rc, round(time.monotonic() - start, 3)]
    (d / "result").write_text(json.dumps(result))
    actual = patch_cases.fingerprint(work)
    check(actual == fixtures[job["patch"]]["sha256"], "source changed")
    (d / "record.json").write_text(json.dumps(dict(job, result=result, source=actual)))
    print(job["order"], rc, flush=True)
    return rc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    base = baseline()
    if args.live:
        run.credentials()
    root = Path(
        tempfile.mkdtemp(dir=Path.home() / "Library/Caches", prefix="patch-strategies-")
    ).resolve()
    print(root, flush=True)
    fixtures = patch_cases.prepare(root / "fixtures")
    check(fixtures == base["fixtures"], "fixture drift")
    runtime = preflight(root)
    print(runtime, flush=True)
    if not args.live:
        shutil.rmtree(root)
        return
    jobs = [
        dict(job, id=secrets.token_hex(5), order=i)
        for i, job in enumerate(schedule(), 1)
    ]
    manifest = dict(
        jobs=jobs,
        fixtures=fixtures,
        seed=SEED,
        concurrency=JOBS,
        timeout=TIMEOUT,
        sha256=hashes(),
        astra_sha256=digest(BASE),
        runtime=runtime,
        freehand=subprocess.check_output(["freehand", "--version"], text=True).strip(),
    )
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2))
    with ThreadPoolExecutor(JOBS) as pool:
        for rep in (1, 2):
            block = [j for j in jobs if j["rep"] == rep]
            results = list(pool.map(lambda j: launch(root, j, fixtures), block))
            check(set(results) <= {0, 124}, "client failure")


if __name__ == "__main__":
    main()
