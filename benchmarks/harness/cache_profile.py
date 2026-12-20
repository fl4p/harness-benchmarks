"""Compare two Astra worker profiles on the same installed FreeHand adapter."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import random
import shutil
import subprocess
import tempfile

import cache_trial
import focused
import paired
import paired_export
import run
from paired_stats import write_csv
from price import price


def measure(d, job, guidance):
    record = paired_export.audit(d, job)
    if record.get("error"):
        raise RuntimeError(f"{d.name} unverified: {record['error']}")
    layout = cache_trial.verify_layout(d, "candidate")
    (trace,) = (d / "fh/trace").iterdir()
    blobs = {e["h"]: e["v"] for e in run.lines(trace / "blobs.jsonl")}
    events = list(run.lines(trace / "requests.jsonl"))
    text = blobs[events[0]["add"][1]]["content"][0]["text"]
    if text.count(guidance) != int(job["variant"] == "coding"):
        raise ValueError(f"{d.name} unexpected profile")
    usage = [e["usage"] for e in events if e["kind"] == "response"]
    reads = [u["input_tokens_details"]["cached_tokens"] for u in usage]
    if len(usage) != record["requests"] or sum(reads) != record["cached"]:
        raise ValueError(f"{d.name} inconsistent trace")
    return dict(
        **record,
        **layout,
        second_read=reads[1] if len(reads) > 1 else None,
        fresh=record["inputs"] - sum(reads),
        **price(record),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--jobs", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20261217)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    focused.check_policy()
    run.policy = focused.policy
    guidance = (run.HERE / "astra-coding.md").read_text().strip()
    if not guidance:
        raise ValueError("Empty profile")
    plan = [
        dict(
            task=c["name"],
            group=c["group"],
            client="freehand",
            model="astra",
            variant=v,
            repeat=1,
        )
        for c in paired.SUITE
        if not args.smoke or c["name"] == "csv-comments"
        for v in ("plain", "coding")
    ]
    random.Random(args.seed).shuffle(plan)
    plan = [dict(j, order=i) for i, j in enumerate(plan, 1)]
    m = paired.manifest(args)
    m["plan"] = plan
    for name in (
        "focused.py",
        "cache_profile.py",
        "cache_trial.py",
        "paired_export.py",
        "price.py",
        "astra-coding.md",
    ):
        m["hashes"][name] = hashlib.sha256((run.HERE / name).read_bytes()).hexdigest()
    py = Path(shutil.which("freehand")).resolve().parent / "python"
    pkg = Path(
        subprocess.check_output(
            [py, "-I", "-B", "-c", "import freehand; print(freehand.__file__)"],
            text=True,
        ).strip()
    ).parent
    m["installed"] = {
        p: hashlib.sha256((pkg / p).read_bytes()).hexdigest()
        for p in ("runtime/providers.py", "session.py", "cli.py")
    }
    print(len(plan), "attempts", flush=True)
    if not args.live:
        return
    root = Path(tempfile.mkdtemp(prefix="fh-profile.", dir="/tmp")).resolve()
    print(root, flush=True)
    paired.save(root / "manifest.json", m)
    normal = run.freehand

    def launcher(d, *rest):
        cmd = normal(d, *rest)
        variant = plan[int(d.name.split("-")[-1]) - 1]["variant"]
        paired.save(
            d / "fh/worker-prompts.json",
            {run.ASTRA: guidance if variant == "coding" else ""},
        )
        return cmd

    run.freehand = launcher

    def trial(job):
        paired.dispatch(root, job)
        return measure(root / f"trial-{job['order']:03d}", job, guidance)

    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(trial, plan))
    write_csv(root / "profile-results.csv", rows)
    for r in rows:
        print(
            r["variant"],
            r["task"],
            r["grade"],
            r["first_input"],
            r["second_read"],
            r["usd"],
        )


if __name__ == "__main__":
    main()
