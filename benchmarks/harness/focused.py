"""Interleave three prompt variants on known paths and bug localization."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile

import paired
import paired_export
import run
from paired_stats import write_csv
from price import price

DIRECT = "When source and test paths are known, read the relevant parts together. Skip the directory listing. If paths are unknown, start with one scoped file listing."
ORIGINAL_POLICY = run.policy


def policy(d, grading=False, **kwargs):
    text = ORIGINAL_POLICY(d, grading=grading, **kwargs)
    if grading and not kwargs.get("deps"):
        # FreeHand tool commands only. Keep the independent grader unchanged.
        text += f"(allow file-read-metadata (literal {json.dumps(str(d.resolve()))}))\n"
    return text


def check_policy():
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        root = Path(tmp).resolve()
        d = root / "client"
        work = d / "work"
        work.mkdir(parents=True)
        for name in (d / "private", root / "sibling"):
            name.write_text("test")
        for fn, expected in [(ORIGINAL_POLICY, False), (policy, True)]:
            p = d / "policy.sb"
            p.write_text(fn(d, grading=True))
            for command, ok in [
                ("ls -la", expected),
                ("cat ../private", False),
                ("cat ../../sibling", False),
                ("touch ../unexpected", False),
            ]:
                cp = subprocess.run(
                    ["sandbox-exec", "-f", str(p), "/bin/bash", "-c", command],
                    cwd=work,
                    capture_output=True,
                )
                if (cp.returncode == 0) != ok:
                    raise RuntimeError(f"Unexpected access policy result for {command}")
    print("Parent metadata and sibling isolation checked.", flush=True)


def schedule(args):
    m = paired.manifest(args)
    rng = random.Random(args.seed)
    jobs = []
    for rep in range(1, 4):
        block = [
            dict(
                group=c["group"],
                task=c["name"],
                repeat=rep,
                model=model,
                variant=v,
                client="freehand-rules" if v == "search" else "freehand",
            )
            for c in paired.SUITE
            if c["group"] in ("locate", "fix", "feature")
            for model in ("astra", "ultra")
            for v in ("plain", "search", "direct")
        ]
        rng.shuffle(block)
        jobs.extend(block)
    if len(jobs) != 270:
        raise ValueError("unexpected fixture count")
    m["plan"] = [dict(j, order=i) for i, j in enumerate(jobs, 1)]
    for name in ("focused.py", "search.md", "price.py", "paired_export.py"):
        m["hashes"][name] = hashlib.sha256((run.HERE / name).read_bytes()).hexdigest()
    return m


def audit(root, m):
    if run.read(root / "manifest.json") != m:
        raise ValueError("Manifest mismatch")
    search = (run.HERE / "search.md").read_text().strip()

    def verify(j):
        d = root / f"trial-{j['order']:03d}"
        r = paired_export.audit(d, j)
        if not r.get("error"):
            (task,) = (d / "fh/sessions").glob("*/task.md")
            text = task.read_text()
            if text.count(DIRECT) != int(j["variant"] == "direct") or text.count(
                search
            ) != int(j["variant"] == "search"):
                raise ValueError(f"Wrong prompt {d}")
            if (d / "sandbox.sb").read_text() != policy(d, grading=True):
                raise ValueError("Wrong tool policy")
        return {**r, **price(r)}

    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(verify, m["plan"]))
    write_csv(root / "focused-results.csv", rows)
    print(Counter((r["model"], r["variant"], r["grade"]) for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--jobs", type=int, default=12)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--audit", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    m = schedule(args)
    check_policy()
    if args.audit:
        return audit(args.audit.resolve(), m)
    paired.preflight()
    if not args.live:
        return
    run.credentials()
    if not os.environ.get("FIREWORKS_API_KEY"):
        raise RuntimeError("Missing Fireworks key")
    root = Path(tempfile.mkdtemp(prefix="fh-focused.", dir="/tmp")).resolve()
    print(root, flush=True)
    paired.save(root / "manifest.json", m)
    run.policy = policy
    freehand = run.freehand

    def launch(d, client, env, rules, question, proxy, model):
        if m["plan"][int(d.name.split("-")[-1]) - 1]["variant"] == "direct":
            rules += "\n\n" + DIRECT
        return freehand(d, client, env, rules, question, proxy, model)

    run.freehand = launch
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = [pool.submit(paired.dispatch, root, j) for j in m["plan"]]
        counts = Counter()
        for i, future in enumerate(as_completed(futures), 1):
            counts[future.result()["grade"]] += 1
            if i % 30 == 0:
                print(i, dict(counts), flush=True)
    audit(root, m)


if __name__ == "__main__":
    main()
