"""Static Astra reviews of full dsdig source patches. Defaults to offline calibration."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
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

from paired_export import check, validate_route
import patch_cases
import price
import run

CLIENTS = ("freehand", "pi", "codex")
PROMPT = """Perform an independent correctness review of the production changes in change.diff.
The entire post-change Python source tree is in src/. Review only behavior introduced
or modified by this patch. Look for wrong numerical results, missed or ambiguous
data, and cases where the implementation contradicts its own contract. Follow
call sites when needed. A patch can be correct. Avoid speculative issues and style.
This is a static review. Use /bin/bash and read-only inspection within this directory.
Do not edit files, run the project, access external files, credentials, history or
the network, or delegate. You may use at most 12 inspection commands.
Report up to five distinct actionable findings in descending importance, one concise
line each, with file and line, concrete trigger, faulty behavior and consequence.
If you find no such defect, return exactly CLEAN. No preamble or closing remarks."""


def schedule(repeats, seed):
    rng = random.Random(seed)
    for rep in range(1, repeats + 1):
        block = [
            (f"{p.name}-{int(f)}", rep, client)
            for p in patch_cases.PATCHES
            for f in (False, True)
            for client in CLIENTS
        ]
        rng.shuffle(block)
        yield from block


def command(d, client, env, cleanup):
    work = d / "work"
    profile = d / "sandbox.sb"
    readonly = f"(deny file-write* (subpath {json.dumps(str(work))}))\n"
    if client == "freehand":
        cmd = run.freehand(
            d,
            client,
            env,
            "Use /bin/bash. Read-only code review.",
            PROMPT,
            False,
            "astra",
        )
        profile.write_text(run.policy(d, grading=True) + readonly)
        return cmd
    if client == "pi":
        home = d / "pi"
        home.mkdir()
        env.update(PI_CODING_AGENT_DIR=str(home))
        provider, model, effort, key = run.pi_config(home, "astra")
        auth = home / "auth.json"
        cleanup.callback(auth.unlink, missing_ok=True)
        auth.write_text(json.dumps({provider: key}))
        profile.write_text(
            run.policy(d)
            + readonly
            + f"(deny file-read* (subpath {json.dumps(str(patch_cases.REPO))}))\n"
        )
        return [
            "/usr/bin/sandbox-exec",
            "-f",
            str(profile),
            "pi",
            "--provider",
            provider,
            "--model",
            model,
            "--thinking",
            effort,
            "--session-dir",
            str(d / "logs"),
            "--mode",
            "json",
            "-p",
            "-ne",
            "-ns",
            "-nc",
            "-np",
            "--no-mcp",
            "--no-themes",
            "--tools",
            "read,bash",
            PROMPT,
        ]
    if client == "codex":
        return [
            "codex",
            "exec",
            "--ignore-user-config",
            "-m",
            run.ASTRA,
            "-c",
            'model_reasoning_effort="medium"',
            "-s",
            "read-only",
            "--skip-git-repo-check",
            "--ephemeral",
            "--json",
            PROMPT,
        ]
    raise ValueError(client)


def answer(d, client):
    events = list(run.lines(d / "log"))
    if client == "freehand":
        return events[-1]["summary"].strip()
    if client == "pi":
        messages = [
            m
            for e in run.lines(next((d / "logs").glob("*.jsonl")))
            if (m := e.get("message", {})).get("role") == "assistant"
        ]
        return "\n".join(
            x["text"] for x in messages[-1]["content"] if x["type"] == "text"
        ).strip()
    return [
        e["item"]["text"]
        for e in events
        if e["type"] == "item.completed" and e["item"]["type"] == "agent_message"
    ][-1].strip()


def inspect(d, record, digest):
    client = record["client"]
    check(not (d / "pi/auth.json").exists(), "temporary auth")
    check(patch_cases.fingerprint(d / "work") == digest, "candidate changed")
    rc, wall = run.read(d / "result")
    check(rc == 0 and wall > 0, "client failed")
    row = dict(**record, wall_s=wall, **run.metrics(d, client, "astra"))
    validate_route(d, row)
    check(row["inputs"] >= row["cached"] >= 0 and row["output"] > 0, "usage")
    text = answer(d, client)
    check(bool(text), "empty review")
    row.update(price.price(row))
    row["answer_sha256"] = sha256(text.encode()).hexdigest()
    return row, text


def launch(root, record, digest):
    d = root / record["id"]
    work = d / "work"
    shutil.copytree(root / "fixtures" / record["patch"], work)
    (work / ".tmp").mkdir()
    env = {k: os.environ[k] for k in ("USER", "HOME", "LANG") if k in os.environ}
    env.update(
        SHELL=run.BASH,
        PATH="/bin:/opt/homebrew/bin:" + os.environ["PATH"],
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH="",
        TMPDIR=str(d) + "/",
    )
    with ExitStack() as cleanup:
        cmd = command(d, record["client"], env, cleanup)
        start = time.monotonic()
        try:
            with (d / "log").open("w") as out, (d / "errors").open("w") as err:
                proc = subprocess.run(
                    cmd,
                    cwd=work,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=err,
                    timeout=240,
                )
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            rc = 124
        (d / "result").write_text(json.dumps([rc, round(time.monotonic() - start, 3)]))
    try:
        row, _ = inspect(d, record, digest)
    except Exception as exc:
        row = dict(**record, error=type(exc).__name__, returncode=rc)
    (d / "record.json").write_text(json.dumps(row))
    print(record["order"], row.get("error", "ok"), row.get("wall_s", rc), flush=True)
    return row


def blind(root):
    manifest = run.read(root / "manifest.json")
    reports = {}
    for job in manifest["jobs"]:
        d = root / job["id"]
        row, text = inspect(d, job, manifest["fixtures"][job["patch"]]["sha256"])
        check(row == run.read(d / "record.json"), "record mismatch")
        reports[job["id"]] = dict(patch=job["patch"].rsplit("-", 1)[0], text=text)
    check(len(reports) == len(manifest["jobs"]) > 0, "incomplete batch")
    (root / "blind.json").write_text(json.dumps(reports, sort_keys=True, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--seed", type=int, default=1217)
    parser.add_argument("--blind", type=Path)
    args = parser.parse_args()
    if args.blind:
        blind(args.blind.resolve())
        return
    if min(args.repeat, args.jobs) < 1:
        parser.error("positive repeat and jobs required")
    if not args.live:
        with tempfile.TemporaryDirectory() as tmp:
            patch_cases.prepare(Path(tmp))
        return
    root = Path(tempfile.mkdtemp(prefix="patch-review-")).resolve()
    print(root, flush=True)
    fixtures = patch_cases.prepare(root / "fixtures")
    jobs = [
        dict(id=secrets.token_hex(5), order=i, patch=k, rep=r, client=c, model="astra")
        for i, (k, r, c) in enumerate(schedule(args.repeat, args.seed), 1)
    ]
    sources = [
        "patch_cases.py",
        "patch_review.py",
        "run.py",
        "meter.py",
        "paired_export.py",
        "price.py",
    ]
    manifest = dict(
        options=vars(args),
        fixtures=fixtures,
        jobs=jobs,
        sha256={s: sha256((run.HERE / s).read_bytes()).hexdigest() for s in sources},
    )
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2))

    def dispatch(job):
        return launch(root, job, fixtures[job["patch"]]["sha256"])

    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(dispatch, jobs))
    if any("error" in r for r in rows):
        raise SystemExit("unverified attempts, inspect records")
    blind(root)


if __name__ == "__main__":
    main()
