"""Run frozen independent tests on original, candidate and historical repair twice."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import historical_suite as hs
import paired_cases
import repair_effort
import repair_effort_report as report
import swebench_bench as swe
import verification_replay as replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--tasks", nargs="+")
    args = parser.parse_args()
    rows = hs.load(swe.DEFAULT_PARQUET)
    work = {
        task: {"base": b"", "reference": inst["patch"].encode()}
        for task, inst in rows.items()
    }
    for row, patch in paired_cases.material(args.source):
        work[row["task"]][row["patch_sha256"][:16]] = patch

    def execute(arm, task):
        folder = args.root / arm / task / "test"
        result = report.read(folder / "result.json")
        source = (folder / "check.py").read_bytes()
        report.require(replay.digest(source) == result["script"], "script changed")
        output = {}
        for label, patch in work[task].items():
            if result["status"] != "completed" or not result["unchanged"]:
                output[label] = dict(state="unknown")
                continue
            try:
                output[label] = replay.repeat(rows[task], patch, source)
            except (RuntimeError, ValueError) as exc:
                output[label] = dict(state="unknown", error=str(exc))
        repair_effort.write_json(folder / "replay.json", output)
        print(arm, task, [v["state"] for v in output.values()], flush=True)

    pending = {(arm, t) for arm in ("plain", "history") for t in (args.tasks or work)}
    futures = []
    with ThreadPoolExecutor(2) as pool:
        while pending:
            for arm, task in sorted(pending):
                if (args.root / arm / task / "test/result.json").exists():
                    pending.remove((arm, task))
                    futures.append(pool.submit(execute, arm, task))
            if pending:
                raise RuntimeError(f"missing tests {pending}")
        for f in as_completed(futures):
            f.result()


if __name__ == "__main__":
    main()
