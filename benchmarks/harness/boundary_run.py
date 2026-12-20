"""Blind FreeHand test generation and fresh low-effort repairs on offline SWE-bench issues."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import random
import subprocess
import time

import historical_suite as hs
import repair_effort as repair
from repair_effort import write_json
from repair_effort_report import read, require, validate_usage
import swebench_bench as swe
import verification_run as launch

SEED = 181212
ARMS = ("standard", "boundary")
CATALOG = Path(__file__).with_name("boundary_cases.json")
OLD = "Exercise the reported behavior and at least one nearby boundary or caller when relevant."
NEW = """Exercise the reported behavior. Also trace the behavior to a shared operation and test it through a DIFFERENT supported caller or API boundary than the issue example. Choose an independent observable assertion that would catch a fix limited to the reported call site. If no second caller exists, test the nearest distinct public path or compatibility case. Run both cases independently during development. Name the two paths and report what each checked."""
RULE = """Require a failing original and stable repeated results. Red/red routes one high-effort targeted revision. Unknown is never counted as a clear test and retains the initial patch. Grade the last submission. Compare one high-effort self-check on the same initial patch for the union of alarms. Never use hidden results or reference fixes to route."""


def brief(inst, arm):
    require(arm in ARMS and launch.TEST.count(OLD) == 1, "unexpected generator prompt")
    text = launch.brief(inst, True)
    return text if arm == "standard" else text.replace(OLD, NEW, 1)


def cohort(name):
    if name == "original":
        return hs.load(swe.DEFAULT_PARQUET)
    require(name == "fresh", "unknown cohort")
    before = read(hs.CATALOG)
    catalog = read(CATALOG)
    require(
        catalog["data"] == before["parquet_sha256"] == hs.digest(swe.DEFAULT_PARQUET),
        "dataset",
    )
    ids = [r["id"] for r in catalog["tasks"]]
    exclude = {r["id"] for r in before["tasks"]} | set(swe.ALL_9)
    require(
        len(ids) == len(set(ids)) > 0 and not set(ids) & exclude, "fresh sample overlap"
    )
    rows = swe.load_instances(swe.DEFAULT_PARQUET, ids)
    for entry in catalog["tasks"]:
        x = rows[entry["id"]]
        f, p = x["fail_to_pass"], x["pass_to_pass"]
        require(
            x["base_commit"] == entry["base_commit"]
            and f
            and p
            and len(set(f + p)) == len(f + p)
            and x["patch"]
            and x["test_patch"],
            "incomplete fresh issue",
        )
        x.update(
            image=before["runtimes"][entry["runtime"]]["image_id"],
            historical=True,
            test_command=hs.command(x),
        )
    return rows


def schedule(rows, fresh):
    rng = random.Random(SEED)
    ids = sorted(rows)
    rng.shuffle(ids)
    first, second = [], []
    for i, t in enumerate(ids):
        a, b = ARMS if i % 2 == 0 else ARMS[::-1]
        first.append([t, a])
        second.append([t, b])
    # Space paired launches apart. Low repairs are independent of test generation.
    if fresh:
        workers = [[t, "low"] for t in ids]
        rng.shuffle(workers)
        first = [item for pair in zip(workers, first) for item in pair]
    return first + second


def manifest(rows, name):
    sources = [Path(__file__), Path(repair.__file__)]
    if name == "fresh":
        sources.append(CATALOG)
    common = launch.manifest(rows)
    return dict(
        cohort=name,
        seed=SEED,
        rule=RULE,
        route=common["routes"][0],
        timeout=launch.TIMEOUT,
        schedule=schedule(rows, name == "fresh"),
        hashes=common["inputs"] | {p.name: hs.digest(p) for p in sources},
    )


def generate(folder, inst, arm):
    folder.mkdir(parents=True, exist_ok=False)
    prompt = brief(inst, arm)
    route, conn = launch.select(True)
    (folder / "prompt.txt").write_bytes(prompt.encode())
    start = time.monotonic()
    name = launch.rt.make_container_name("caller")
    launch.rt.start_trial_container(
        inst["image"], name, base_commit=inst["base_commit"]
    )
    try:

        def command(*args):
            return subprocess.check_output(
                ["podman", "exec", "-w", "/testbed", name, *args], timeout=45
            )

        require(not command("git", "diff", "--binary", "HEAD"), "dirty original")
        answer, stats, error = launch.agent(name, route, conn, prompt)
        write_json(folder / "worker.json", dict(stats=stats, route=route, error=error))
        (folder / "answer.md").write_text(answer)
        unchanged = not command("git", "diff", "--binary", "HEAD")
        source = command(
            "/bin/bash",
            "-ec",
            "if [[ -f /tmp/check.py && ! -L /tmp/check.py ]]; then head -c 100001 /tmp/check.py; fi",
        )
        (folder / "check.py").write_bytes(source)
    finally:
        launch.rt.stop_trial_container(name)
    result = dict(
        task=inst["instance_id"],
        arm=arm,
        status="error" if error else "completed",
        unchanged=unchanged,
        total_s=round(time.monotonic() - start, 3),
        files={p.name: hs.digest(p) for p in sorted(folder.iterdir())},
    )
    write_json(folder / "result.json", result)
    print(
        inst["instance_id"],
        arm,
        result["status"],
        stats.get("seconds"),
        stats.get("tools"),
        len(source),
        flush=True,
    )


def check(folder, inst, arm, meta):
    r = read(folder / "result.json")
    w = read(folder / "worker.json")
    require(
        r["task"] == inst["instance_id"]
        and r["arm"] == arm
        and r["status"] == "completed"
        and w["route"] == meta["route"]
        and w["stats"]["reported_model"] == repair.REPORTED
        and not w["error"]
        and type(r["unchanged"]) is bool,
        "invalid generation",
    )
    require(
        r["files"]
        == {
            k: hs.digest(folder / k)
            for k in ("prompt.txt", "answer.md", "check.py", "worker.json")
        }
        and (folder / "prompt.txt").read_bytes() == brief(inst, arm).encode(),
        "changed generator evidence",
    )
    validate_usage(w["stats"])
    return (folder / "check.py").read_bytes() if r["unchanged"] else b""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("original", "fresh"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    root = args.root
    rows = cohort(args.name)
    meta = manifest(rows, args.name)
    root.mkdir(exist_ok=True, parents=True)
    path = root / "experiment.json"
    if path.exists():
        require(read(path) == meta, "generation manifest changed")
    else:
        write_json(path, meta)
    pending = []
    for t, arm in meta["schedule"]:
        folder = root / t / arm
        if not folder.exists():
            pending.append((t, arm))
        elif arm == "low":
            require(
                read(folder / "result.json")["status"] == "completed", "inspect repair"
            )
        else:
            check(folder, rows[t], arm, meta)
    print(len(pending), "pending", meta["route"], flush=True)
    if not args.live:
        return

    def job(t, arm):
        if arm == "low":
            require(
                repair.submit(t, arm, rows[t], root) == "completed",
                "inspect new repair",
            )
        else:
            folder = root / t / arm
            generate(folder, rows[t], arm)
            check(folder, rows[t], arm, meta)

    with ThreadPoolExecutor(args.jobs) as pool:
        futures = [pool.submit(job, *pair) for pair in pending[: args.limit]]
        try:
            for future in as_completed(futures):
                future.result()
        except BaseException:
            for f in futures:
                f.cancel()
            raise


if __name__ == "__main__":
    main()
