"""Randomized, blocked FreeHand trials. A separate process per model and sample."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import random
import secrets
import shutil
import subprocess
import tempfile

import focused
import paired
import run

ROOT = run.HERE
PROFILES = ROOT.parents[1] / "freehand/worker-prompts.json"
MODELS = {"astra": run.ASTRA, "luna": run.LUNA, "ultra": run.ULTRA, "glm": run.GLM}
RESPONSES = {"astra", "luna"}
BASE = {
    "astra": (ROOT / "astra-coding.md").read_text().strip(),
    "ultra": run.read(PROFILES)[run.ULTRA],
}
BASE["luna"] = BASE["astra"]
BASE["glm"] = BASE["ultra"]
NOTES = {
    "batch": "For a straightforward change, aim for two Bash calls. First inspect the relevant source and tests together, then edit and run tests in one call. Use additional calls whenever needed for correctness.",
    "brief": "Skip progress updates. Unless asked for detail, finish with one short sentence naming the change and test outcome. State any unresolved issues.",
}


def settings(model, name):
    flags = [] if name == "base" else name.split("+")
    if (
        len(set(flags)) != len(flags)
        or set(flags) - set(NOTES) - {"quiet", "low"}
        or (model == "ultra" and "low" in flags)
    ):
        raise ValueError(name)
    return {
        "text": "\n\n".join([BASE[model]] + [NOTES[k] for k in flags if k in NOTES]),
        "status_line": "quiet" not in flags,
        "effort": "max"
        if model == "ultra"
        else ("low" if "low" in flags else ("high" if model == "glm" else "medium")),
    }


def suite(which):
    if which == "dsdig":
        import dsdig_tasks

        for case in dsdig_tasks.CASES:
            if paired.CASES.setdefault(case["name"], case) != case:
                raise ValueError(f"Duplicate task {case['name']}")
        return dsdig_tasks.CASES
    if which == "new":
        import tune_tasks

        if len(tune_tasks.CASES) != 15 or any(
            c["name"] in paired.CASES for c in tune_tasks.CASES
        ):
            raise ValueError("Expected 15 new tasks")
        paired.CASES.update({c["name"]: c for c in tune_tasks.CASES})
        return tune_tasks.CASES
    if which == "smoke":
        return [paired.CASES["csv-comments"]]
    return paired.SUITE


def make_manifest(args, tasks):
    m = paired.manifest(args)
    variants = ["base", "quiet", "batch", "brief"] + (
        ["low"] if args.model != "ultra" else []
    )
    if args.sample == "dsdig":
        variants = ["base"]
    if args.combo:
        if "+" not in args.combo:
            raise ValueError("Expected combined flags")
        variants += [args.combo]
    rng = random.Random(args.seed)
    jobs = []
    for rep in range(1, 2 if args.sample == "smoke" else 4):
        block = [(case, v) for case in tasks for v in variants]
        rng.shuffle(block)
        for c, v in block:
            jobs.append(
                dict(
                    order=len(jobs) + 1,
                    repeat=rep,
                    task=c["name"],
                    group=c["group"],
                    model=args.model,
                    client="freehand",
                    variant=v,
                )
            )
    m.update(
        plan=jobs,
        sample=args.sample,
        settings={v: settings(args.model, v) for v in variants},
        fixtures=hashlib.sha256(json.dumps(tasks, sort_keys=True).encode()).hexdigest(),
    )
    files = [
        "tune.py",
        "tune_meter.py",
        "focused.py",
        "price.py",
        "astra-coding.md",
    ] + (["tune_tasks.py"] if args.sample == "new" else [])
    if args.sample == "dsdig":
        files.extend(["dsdig_tasks.py", "dsdig.json", "export_dsdig.py"])
    for f in files:
        m["hashes"][f] = hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
    py = Path(shutil.which("freehand")).resolve().parent / "python"
    pkg = Path(
        subprocess.check_output(
            [py, "-I", "-B", "-c", "import freehand; print(freehand.__file__)"],
            text=True,
        ).strip()
    ).parent
    m["installed"] = {
        f: hashlib.sha256((pkg / f).read_bytes()).hexdigest()
        for f in ["runtime/agent.py", "runtime/providers.py", "session.py", "cli.py"]
    }
    return m


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=BASE)
    parser.add_argument("sample", choices=["smoke", "original", "new", "dsdig"])
    parser.add_argument("--combo")
    parser.add_argument("--seed", type=int, default=6101)
    parser.add_argument("--jobs", type=int, default=10)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    tasks = suite(args.sample)
    if len({c["name"] for c in tasks}) != len(tasks):
        raise ValueError("Duplicate task")
    focused.check_policy()
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(paired.calibrate, tasks))
    m = make_manifest(args, tasks)
    print("Validated", len(tasks), "fixtures,", len(m["plan"]), "attempts", flush=True)
    if not args.live:
        return
    if args.model in RESPONSES:
        run.credentials()
    elif not os.environ.get("FIREWORKS_API_KEY"):
        raise RuntimeError("missing Fireworks key")
    root = Path(tempfile.mkdtemp(prefix="fh-tune.", dir="/tmp")).resolve()
    print(root, flush=True)
    if args.model not in RESPONSES:
        m["project"] = "fhbench-" + secrets.token_hex(6)
    paired.save(root / "manifest.json", m)
    normal = run.freehand
    run.policy = focused.policy

    def launcher(d, client, env, *rest):
        cmd = normal(d, client, env, *rest)
        spec = m["settings"][m["plan"][int(d.name.split("-")[-1]) - 1]["variant"]]
        cmd[cmd.index("--effort") + 1] = spec["effort"]
        cfg = d / "fh/config.json"
        config = {**run.read(cfg), "status_line": spec["status_line"]}
        if args.model == "glm":
            config["request_extra"]["reasoning_effort"] = spec["effort"]
        paired.save(cfg, config)
        key = MODELS[args.model]
        paired.save(d / "fh/worker-prompts.json", {key: spec["text"]})
        if args.model not in RESPONSES:
            env["FH_BENCH_PROJECT"] = m["project"]
        cmd[1] = str(ROOT / "tune_meter.py")
        return cmd

    run.freehand = launcher
    counts = Counter()
    with ThreadPoolExecutor(args.jobs) as pool:
        for i, future in enumerate(
            as_completed([pool.submit(paired.dispatch, root, j) for j in m["plan"]]), 1
        ):
            r = future.result()
            counts[r.get("error", r["grade"])] += 1
            if i % 30 == 0 or r.get("error") or args.sample == "smoke":
                print(i, r["variant"], dict(counts), flush=True)
    print(dict(counts), flush=True)


if __name__ == "__main__":
    main()
