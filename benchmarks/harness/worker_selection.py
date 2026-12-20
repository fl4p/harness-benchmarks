"""Run or regrade balanced worker pairs on the Mac. No paid calls without --live."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import math
from itertools import product
from statistics import median
import sys
import os
from pathlib import Path
import random
import subprocess
import time

import paired
import tune_tasks
from dsdig_worker_bench import build_command, parse_delegate_stderr, ARMS

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/delegate/scripts"))
import telemetry

PI = "pi-minimal"
FH = "freehand-compact-both"
MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1214"


SYSTEM = {
    PI: "c0d3e8dada2cf3ba59c53cb22be882fd4ae749678c2516dbd4a81693a44e8e4e",
    FH: "8ac6b86f7951a2584682d5e9f04642b28bb426cb79befda7e165ecf436bede5c",
}


def fixture(case):
    files = case["files"].copy()
    instructions = case["prompt"]
    if case["group"] == "feature":
        category = "standalone"
        (module,) = case["gold"]
        files[module] = ""
        instructions = (
            instructions.replace(
                "Extend parse in ranges.py from single byte ranges to comma-separated ranges. Keep the existing parse(header,size) API",
                "Implement parse(header,size) in ranges.py for comma-separated byte ranges",
            )
            .replace(
                "Preserve inputs and the direct function.",
                "Preserve inputs. Also implement direct(deps,name) returning the sorted list of immediate dependents of name.",
            )
            .replace(
                "Preserve count().",
                "Also implement count(stock,sku) returning the quantity or zero for a missing sku.",
            )
        )
        if module == "tree.py":
            files["test_public.py"] = (
                "from tree import replace\nassert replace([0], '/0', 2)==[2]\n"
            )
    else:
        category = "localized" if len(files) == 2 else "multi"
    brief = (
        instructions
        + "\nUse Python 3 standard library only. Change only the supplied implementation "
        "files. Run python3 -B test_public.py and check relevant edge cases."
    )
    return dict(case, files=files, category=category, prompt=brief)


CASES = {c["name"]: fixture(c) for c in tune_tasks.CASES}


def schedule():
    rng = random.Random(121417)
    order = {name: rng.sample([PI, FH], 2) for name in CASES}
    for repeat in (1, 2):
        for name in rng.sample(list(CASES), len(CASES)):
            arms = order[name]
            for arm in arms if repeat == 1 else reversed(arms):
                yield dict(
                    repeat=repeat, task=name, category=CASES[name]["category"], arm=arm
                )


def launch(directory, job):
    directory.mkdir()
    root = directory / "work"
    root.mkdir()
    case = CASES[job["task"]]
    for path, code in case["files"].items():
        (root / path).write_text(code)
    subprocess.run(["/usr/bin/git", "init", "-q"], cwd=root, check=True)
    task = directory / "brief"
    task.write_text(case["prompt"])
    command = build_command(job["arm"], task)
    start = time.monotonic()
    with (directory / "answer").open("w") as out, (directory / "log").open("w") as err:
        proc = subprocess.run(command, cwd=root, stdout=out, stderr=err)
    duration = time.monotonic() - start
    proc.check_returncode()
    (directory / "seconds").write_text(str(round(duration, 3)))
    print(directory.name, job["arm"], job["task"], round(duration, 1), flush=True)


def grade(directory, job, runs, launch_root):
    case = CASES[job["task"]]
    spec = ARMS[job["arm"]]
    route, stats = parse_delegate_stderr((directory / "log").read_text())
    expected = dict(
        model=MODEL,
        provider="fireworks",
        effort="high",
        web="offline",
        harness=spec["harness"],
        prompt=spec["expected_prompt"],
        role="worker",
    )
    if not route or any(route.get(k) != v for k, v in expected.items()):
        raise ValueError(f"Unexpected route in {directory}")
    if (
        not stats
        or not stats["requests"]
        or stats["requests"] != stats["metered"]
        or stats["estimated_usd"] is None
    ):
        raise ValueError(f"Incomplete meter in {directory}")
    run = runs[stats["run_id"]]
    seconds = float((directory / "seconds").read_text())
    if (
        stats["system_sha256"] != SYSTEM[job["arm"]]
        or stats["reported_model"] != MODEL
        or stats["estimated_usd"] != telemetry.estimate(route, stats)
        or any(run.get(k) != v for k, v in expected.items())
        or run["status"] != "completed"
        or run["benchmark"] is not True
        or run["memory_mode"] != "none"
        or run.get("retry_of") is not None
        or any(
            telemetry.metric(run, k) is None or run[k] != stats[k]
            for k in (
                "requests",
                "metered",
                "tools",
                "estimated_usd",
                "input",
                "output",
                "reasoning",
                "cached",
            )
        )
        or stats["reasoning"] > stats["output"]
        or not math.isfinite(seconds)
        or seconds < run["elapsed"] - 0.002
        or Path(route["root"]) != launch_root / directory.name / "work"
    ):
        raise ValueError(f"Unexpected run evidence in {directory}")
    if (directory / "brief").read_text() != case["prompt"]:
        raise ValueError("Mismatched task")
    work = directory / "work"
    files = paired.submission(work)
    submitted = {p.name for p in work.iterdir()} - {".git", "__pycache__"}
    if submitted != set(files):
        files = {}
    verdict = (
        paired.assess(case, files)
        if set(files) == set(case["files"])
        else dict(grade="invalid")
    )
    return dict(
        **job,
        run_id=stats["run_id"],
        grade=verdict["grade"],
        public=verdict.get("public"),
        hidden=verdict.get("hidden"),
        wall_s=seconds,
        **{
            k: stats[k]
            for k in (
                "tools",
                "requests",
                "input",
                "cached",
                "output",
                "reasoning",
                "estimated_usd",
                "system_sha256",
            )
        },
    )


def contrast(rows, field):
    # Flip whole task families, keeping repetitions together.
    deltas = {}
    for r in rows:
        key = r["task"]
        deltas[key] = deltas.get(key, 0) + (1 if r["arm"] == PI else -1) * float(
            r[field]
        )
    extreme = sum(
        abs(sum(d * s for d, s in zip(deltas.values(), signs)))
        >= abs(sum(deltas.values())) - 1e-12
        for signs in product([-1, 1], repeat=len(deltas))
    )
    return (
        sum(v < 0 for v in deltas.values()),
        len(deltas),
        extreme / (2 ** len(deltas)),
    )


def report(rows):
    if [
        (int(r["order"]), int(r["repeat"]), r["task"], r["arm"], r["category"])
        for r in rows
    ] != [
        (i, j["repeat"], j["task"], j["arm"], j["category"])
        for i, j in enumerate(schedule(), 1)
    ]:
        raise ValueError("Expected the complete balanced plan in submission order")
    for row in rows:
        if row["grade"] not in ("pass", "fail", "invalid") or (
            row["grade"] == "pass"
            and (row.get("public"), row.get("hidden")) != ("pass", "pass")
        ):
            raise ValueError("Unverified or inconsistent grade")
        for field in ("estimated_usd", "wall_s"):
            value = float(row[field])
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"Bad {field}")
    for group in ("standalone", "localized", "multi", "all"):
        block = [r for r in rows if group == "all" or r["category"] == group]
        print(
            group,
            "Pi cheaper / families / p",
            contrast(block, "estimated_usd"),
            "Pi faster / families / p",
            contrast(block, "wall_s"),
        )
        for strategy in [PI, FH, "split"] if group == "all" else [PI, FH]:
            subset = [
                r
                for r in block
                if r["arm"]
                == (
                    (PI if r["category"] == "standalone" else FH)
                    if strategy == "split"
                    else strategy
                )
            ]
            n = sum(r["grade"] == "pass" for r in subset)
            cost = sum(float(r["estimated_usd"]) for r in subset)
            seconds = [float(r["wall_s"]) for r in subset]
            print(
                strategy,
                f"{n}/{len(subset)}",
                f"${cost:.6f}",
                "per pass",
                round(cost / n, 6) if n else None,
                "total s",
                round(sum(seconds), 2),
                "median s",
                round(median(seconds), 2),
                *[
                    f"{k}={sum(int(r[k]) for r in subset)}"
                    for k in (
                        "tools",
                        "requests",
                        "input",
                        "cached",
                        "output",
                        "reasoning",
                    )
                ],
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--limit", type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--grade", action="store_true")
    mode.add_argument(
        "--report",
        action="store_true",
        help="Pass results.csv instead of a run directory",
    )
    args = parser.parse_args()
    if args.report:
        with args.directory.open() as src:
            return report(list(csv.DictReader(src)))
    if args.limit is not None and not 1 <= args.limit <= len(list(schedule())):
        parser.error("limit outside schedule")
    os.umask(0o077)
    root = args.directory.resolve()
    plan = [dict(order=i, **job) for i, job in enumerate(schedule(), 1)]
    manifest = (
        json.dumps(
            dict(
                plan=plan,
                cases_sha256=hashlib.sha256(
                    json.dumps(CASES, sort_keys=True).encode()
                ).hexdigest(),
            ),
            indent=2,
        )
        + "\n"
    )
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(paired.calibrate, CASES.values()))
        print("Calibrated", len(CASES), "fixtures", flush=True)
        if not (args.live or args.grade):
            return
        if not root.exists() and args.live:
            root.mkdir()
            (root / "plan.json").write_text(manifest)
        if (root / "plan.json").read_text() != manifest:
            raise ValueError("Plan mismatch")
        pairs = [(root / f"{j['order']:03d}", j) for j in plan[: args.limit]]
        if args.live:
            if (root / "archived-from").exists():
                raise ValueError("Cannot resume archived trials")
            pending = [p for p in pairs if not (p[0] / "seconds").exists()]
            if any(d.exists() for d, j in pending):
                raise ValueError("Inspect incomplete trials before resuming")
            list(pool.map(lambda p: launch(*p), pending))
        runs = telemetry.access(strict=True)
        # Archived trials keep the log's original absolute launch directory.
        launch_root = root
        origin = root / "archived-from"
        if origin.exists():
            launch_root = Path(origin.read_text().strip())
        results = list(pool.map(lambda p: grade(*p, runs, launch_root), pairs))
        if len({r.pop("run_id") for r in results}) != len(results):
            raise ValueError("Repeated launch ID")
    filename = "results.csv" if len(results) == len(plan) else "pilot.csv"
    with (root / filename).open("w") as out:
        writer = csv.DictWriter(out, fieldnames=results[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
