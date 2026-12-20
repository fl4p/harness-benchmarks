"""Repeat the FreeHand full-patch comparison with four additional reviewers."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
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
import patch_review
import patch_score
import run

MODELS = {
    "ultra": (run.ULTRA, "max"),
    "glm": (run.GLM, "high"),
    "luna": (run.LUNA, "medium"),
    "opus": ("claude-opus-5-5", "medium"),
}
SAMPLES = run.HERE.parents[1] / "docs/harness-samples"
BASE = SAMPLES / "patch-review.csv"
SEED = 1218
TIMEOUT = 240


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def sources():
    files = (
        "patch_models.py",
        "patch_review.py",
        "patch_cases.py",
        "patch_score.py",
        "patch-grading.md",
        "paired_export.py",
        "run.py",
        "meter.py",
        "price.py",
    )
    hashes = {f: digest(run.HERE / f) for f in files}
    baseline = patch_score.read(BASE.with_name("patch-review-manifest.json"))
    for f, h in (baseline["sha256"] | baseline["scoring_sha256"]).items():
        if f != "patch_retry.py":
            check(hashes[f] == h, f"Astra source changed: {f}")
    check(digest(BASE) == baseline["scores_sha256"], "Astra CSV changed")
    return hashes, baseline


def schedule():
    rng = random.Random(SEED)
    for rep in (1, 2):
        block = [
            dict(rep=rep, patch=f"{case.name}-{fixed}", model=model, client="freehand")
            for case in patch_cases.PATCHES
            for fixed in (0, 1)
            for model in MODELS
        ]
        rng.shuffle(block)
        yield from block


def launch(root, job, fixtures):
    d = root / job["id"]
    work = d / "work"
    shutil.copytree(root / "fixtures" / job["patch"], work)
    (work / ".tmp").mkdir()
    env = {k: os.environ[k] for k in ("USER", "HOME", "LANG") if k in os.environ}
    env.update(
        SHELL=run.BASH,
        PATH="/bin:/opt/homebrew/bin:" + os.environ["PATH"],
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH="",
        TMPDIR=str(d) + "/",
    )
    cmd = run.freehand(
        d,
        "freehand",
        env,
        "Use /bin/bash. Read-only code review.",
        patch_review.PROMPT,
        False,
        job["model"],
    )
    profile = d / "sandbox.sb"
    profile.write_text(
        run.policy(d, grading=True)
        + f"(deny file-write* (subpath {json.dumps(str(work))}))\n"
    )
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
    check(actual == fixtures[job["patch"]]["sha256"], "changed source")
    (d / "record.json").write_text(json.dumps(dict(job, source=actual, result=result)))
    print(job["order"], rc, flush=True)
    return rc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    hashes, baseline = sources()
    if not args.live:
        with tempfile.TemporaryDirectory() as tmp:
            check(
                patch_cases.prepare(Path(tmp)) == baseline["fixtures"], "fixture drift"
            )
        return
    run.credentials()
    for name in ("FIREWORKS_API_KEY", "BENCH_ANTHROPIC_BASE_URL"):
        check(bool(os.environ.get(name)), f"missing {name}")
    root = Path(
        tempfile.mkdtemp(dir=Path.home() / "Library/Caches", prefix="review-models-")
    ).resolve()
    print(root, flush=True)
    fixtures = patch_cases.prepare(root / "fixtures")
    check(fixtures == baseline["fixtures"], "fixture drift")
    jobs = [
        dict(job, order=i, id=secrets.token_hex(5))
        for i, job in enumerate(schedule(), 1)
    ]
    manifest = dict(
        jobs=jobs,
        fixtures=fixtures,
        seed=SEED,
        concurrency=6,
        timeout=TIMEOUT,
        models=MODELS,
        sha256=hashes,
        astra_sha256=digest(BASE),
        freehand=subprocess.check_output(["freehand", "--version"], text=True).strip(),
    )
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2))
    with ThreadPoolExecutor(6) as pool:
        for rep in (1, 2):
            block = [job for job in jobs if job["rep"] == rep]
            results = list(pool.map(lambda j: launch(root, j, fixtures), block))
            check(not any(results), "failed attempts, inspect before continuing")


if __name__ == "__main__":
    main()
