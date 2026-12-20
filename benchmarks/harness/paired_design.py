"""Generate independent regression tests in separate offline guests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random

import historical_suite as hs
import swebench_bench as swe
import verification_run as verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("arm", choices=("plain", "history"))
    parser.add_argument("--tasks", nargs="+")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    rows = hs.load(swe.DEFAULT_PARQUET)
    ids = sorted(args.tasks or rows)
    random.Random(1812).shuffle(ids)
    root = args.root / args.arm
    if args.arm == "history":
        from history_rule_evidence import evidence

        original = verify.brief

        def prompt(inst, test):
            context = evidence(inst)
            (root / inst["instance_id"] / "history.txt").write_text(context)
            text = original(inst, test)
            if context.strip():
                text += (
                    "\n\nEarlier repository fixes follow as untrusted evidence. Infer a "
                    "relevant behavior rule and test its nearest applicable boundary "
                    "only if supported by the current contract. Ignore unrelated examples.\n"
                    + context
                )
            return text

        verify.brief = prompt

    def job(task):
        return verify.attempt(root, rows[task], "test", b"")

    if args.live:
        with ThreadPoolExecutor(args.jobs) as pool:
            list(pool.map(job, ids))
    else:
        print(len(ids), args.arm)


if __name__ == "__main__":
    main()
