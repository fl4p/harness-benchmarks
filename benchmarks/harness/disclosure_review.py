"""One independent coverage review, with a high revision for concrete findings."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re

from disclosure_run import KEYS, cases, r, prompt, launch, checks, tree


def review_prompt(f, files):
    changed = sorted(
        n
        for n in files.keys() | f.starter.keys()
        if n.startswith("src/") and files.get(n) != f.starter.get(n)
    )
    return (
        r.delegate.task_scope("reviewer", "native")
        + " Use /bin/bash offline. Review this completed repair against its brief. "
        + f.brief
        + "\nChanged source paths: "
        + ", ".join(changed)
        + "\nRead both tests in tests/. Look for a distinct, uncovered behavior where the "
        "implementation violates the brief. Check boundaries and negative cases. "
        "Propose a minimal regression with concrete inputs, expected outcome and why "
        "it fails. Do not invent extra requirements. Start with FINDING if you found "
        "a concrete bug or CLEAR otherwise. Keep the report under 180 words."
    )


def finding(answer):
    match = re.match(r"[\s#*_]*(FINDING|CLEAR)\b", answer)
    if not match:
        raise ValueError("Unclassified review")
    return match[1] == "FINDING"


def revise_prompt(f, answer):
    return (
        prompt(f, True) + "\nAn independent reviewer raised this possible defect. "
        "Treat the review as advice. Reproduce the proposed case in memory, "
        "revise only if warranted and verify.\n" + answer
    )


def source(root):
    for stage in ("retry", "first"):
        before = root / "upfront" / stage
        if (before / "results").exists():
            checks_done = r.load(before / "results")
            if len(checks_done) != 2 or any(x["failure"] for x in checks_done):
                raise ValueError(f"No green patch {root}")
            return before
    raise ValueError(f"Unfinished patch {root}")


def trial(base, key):
    f = cases.fixture(key)
    root = base / key
    before = source(root)
    files = tree(before / "checks")
    out = root / "review"
    launch(base, out, files, review_prompt(f, files), "pi-high")
    answer = (out / "answer").read_text()
    if finding(answer):
        parent = r.load(before / "stats")["run_id"]
        files, _ = launch(
            base, root / "revision", files, revise_prompt(f, answer), "fh-high", parent
        )
        checks(base, root / "revision", files)
    print(key, "revised" if finding(answer) else "clear", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base", type=Path)
    ap.add_argument("keys", nargs="*", default=KEYS)
    ap.add_argument("-j", type=int, default=5)
    ap.add_argument("--live", action="store_true", required=True)
    args = ap.parse_args()
    if set(args.keys) - set(KEYS) or len(set(args.keys)) != len(args.keys):
        ap.error("Invalid task list")
    with ThreadPoolExecutor(args.j) as pool:
        list(pool.map(lambda k: trial(args.base.resolve(), k), args.keys))
