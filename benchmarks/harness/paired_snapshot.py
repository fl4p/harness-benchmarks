"""One disposable clean Podman image per task, a fresh offline guest per check."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import subprocess
import time
import uuid

import historical_suite as hs
import paired_cases
import repair_effort
import repair_effort_report as report
import swebench_bench as swe
import swebench_container_runtime as rt
import verification_replay as replay

checkout = rt.historical_checkout


def podman(*args):
    return subprocess.check_output(["podman", *args], text=True).strip()


def evaluate(job):
    root, task, inst, work = job
    tag = "localhost/paired-" + uuid.uuid4().hex + ":base"
    name = rt.make_container_name("paired")
    start = time.monotonic()
    rt.historical_checkout = checkout
    rt.start_trial_container(inst["image"], name, base_commit=inst["base_commit"])
    try:
        try:
            tree = podman(
                "exec", "-w", "/testbed", name, "git", "rev-parse", "HEAD^{tree}"
            )
            podman("commit", name, tag)
        finally:
            rt.stop_trial_container(name)
        print(task, "setup", round(time.monotonic() - start, 1), flush=True)
        rt.historical_checkout = lambda commit: (
            'cd /testbed\ntest "$(git rev-parse HEAD^{tree})" = ' + tree + "\n"
        )
        guest = dict(inst, image=tag)
        for arm in ("plain", "history"):
            folder = root / arm / task / "test"
            result = report.read(folder / "result.json")
            source = (folder / "check.py").read_bytes()
            report.require(replay.digest(source) == result["script"], "script changed")
            output = {}
            for label, patch in work.items():
                if result["status"] != "completed" or not result["unchanged"]:
                    output[label] = dict(state="unknown")
                    continue
                try:
                    output[label] = replay.repeat(guest, patch, source)
                except (RuntimeError, ValueError) as exc:
                    output[label] = dict(state="unknown", error=str(exc))
            repair_effort.write_json(folder / "snapshot.json", output)
            print(arm, task, [v["state"] for v in output.values()], flush=True)
    finally:
        if subprocess.run(["podman", "image", "exists", tag]).returncode == 0:
            podman("rmi", tag)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--tasks", nargs="+")
    parser.add_argument("--wait", action="store_true")
    args = parser.parse_args()
    rows = hs.load(swe.DEFAULT_PARQUET)
    work = {
        task: {"base": b"", "reference": inst["patch"].encode()}
        for task, inst in rows.items()
    }
    for row, patch in paired_cases.material(args.source):
        work[row["task"]][row["patch_sha256"][:16]] = patch
    pending = set(args.tasks or rows)
    futures = []
    end = time.monotonic() + 5400
    with ProcessPoolExecutor(2) as pool:
        while pending:
            for t in sorted(pending):
                if all(
                    (args.root / a / t / "test/result.json").exists()
                    for a in ("plain", "history")
                ):
                    pending.remove(t)
                    futures.append(
                        pool.submit(evaluate, (args.root, t, rows[t], work[t]))
                    )
            if pending:
                if not args.wait or time.monotonic() > end:
                    raise RuntimeError(f"missing trials {pending}")
                time.sleep(10)
        for future in futures:
            future.result()


if __name__ == "__main__":
    main()
