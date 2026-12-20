"""Score synthetic delegation memory choices. Only --run makes model calls."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/delegate/scripts"))
import memory

HERE = Path(__file__).resolve().parent

FIXTURE = json.loads((HERE / "memory_cases.json").read_text())
NOTES, CASES = FIXTURE["notes"], FIXTURE["cases"]
RESULTS = HERE.parents[1] / "docs/harness-samples/memory-selection.jsonl"
BRIEF = """As the parent preparing a handoff, choose zero, one or two memory notes that materially help the assignment below. Read index.json in this directory for available filenames, titles and descriptions. Check the bodies of plausible notes in notes/ for applicability and stale advice before deciding. Skip tangential notes. Return only a JSON array of selected filenames, or [] if none apply. Do not solve the assignment. No edits. Use /bin/bash.\n"""


def shortlist(case):
    notes = [
        ("profile", file, x["name"], x["description"], x["body"])
        for file, x in NOTES.items()
    ]
    return [
        r["file"] for r in memory.rank(notes, case["role"], case["task"], case["paths"])
    ]


def validate(record):
    i, arm, selected = record["case"], record["arm"], record["selected"]
    if (
        type(i) is not int
        or not 0 <= i < len(CASES)
        or arm not in ("parent", "shortlist")
    ):
        raise ValueError("Invalid trial")
    choices = NOTES if arm == "parent" else shortlist(CASES[i])
    if not (
        isinstance(selected, list)
        and len(selected) == len(set(selected)) <= 2
        and set(selected) <= set(choices)
    ):
        raise ValueError(f"Bad selection in trial {i}, {arm}")


def run(job):
    i, arm = job
    case = CASES[i]
    choices = list(NOTES) if arm == "parent" else shortlist(case)
    brief = BRIEF + json.dumps({k: case[k] for k in ("role", "task", "paths")})
    with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
        root = Path(tmp)
        subprocess.run(["/usr/bin/git", "init", "-q"], cwd=root, check=True)
        (root / "notes").mkdir()
        index = {}
        for file in choices:
            item = NOTES[file]
            index[file] = [item["name"], item["description"]]
            (root / "notes" / file).write_text(item["body"])
        (root / "index.json").write_text(json.dumps(index, indent=1))
        proc = subprocess.run(
            [
                Path.home() / ".local/bin/delegate",
                "reviewer",
                "--benchmark",
                "--parent",
                "codex",
                "--web",
                "offline",
            ],
            input=brief,
            cwd=root,
            text=True,
            capture_output=True,
            check=True,
        )
    route = json.loads(proc.stderr.splitlines()[0])
    usage = json.loads(proc.stderr.splitlines()[-1])
    record = dict(
        case=i,
        arm=arm,
        selected=json.loads(
            proc.stdout.strip().removeprefix("```json").removesuffix("```")
        ),
        model=route["model"],
        effort=route["effort"],
        **{
            k: usage[k]
            for k in (
                "tools",
                "input",
                "cached",
                "output",
                "seconds",
                "estimated_usd",
                "run_id",
            )
        },
    )
    validate(record)
    return record


def report(rows):
    results = {}
    for row in rows:
        validate(row)
        key = row["case"], row["arm"]
        if key in results:
            raise ValueError("Duplicate trial")
        results[key] = row["selected"]
    for arm in ("none", "auto2", "all5", "parent", "shortlist"):
        hit = miss = extra = exact = 0
        for i, case in enumerate(CASES):
            candidates = shortlist(case)
            simulated = {"none": [], "auto2": candidates[:2], "all5": candidates}
            picked = set(simulated[arm] if arm in simulated else results[i, arm])
            expected = set(case["expected"])
            hit += len(picked & expected)
            miss += len(expected - picked)
            extra += len(picked - expected)
            exact += int(picked == expected)
        trials = [r for r in rows if r["arm"] == arm]
        print(
            arm,
            dict(hit=hit, miss=miss, extra=extra, exact=exact),
            {
                k: round(sum(r[k] for r in trials), 6)
                for k in ("input", "output", "tools", "estimated_usd", "seconds")
            }
            if trials
            else "",
        )
    pairs = {(r["case"], r["arm"]): r for r in rows}
    for metric in ("input", "estimated_usd", "seconds"):
        # Exact two-sided paired sign flips, using integer units to preserve ties.
        deltas = [
            round((pairs[i, "parent"][metric] - pairs[i, "shortlist"][metric]) * 10**9)
            for i in range(len(CASES))
        ]
        observed = abs(sum(deltas))
        extreme = sum(
            abs(sum(w * d for w, d in zip(weights, deltas))) >= observed
            for weights in product((-1, 1), repeat=len(deltas))
        )
        print(
            metric,
            "shortlist wins",
            sum(d > 0 for d in deltas),
            "p",
            extreme / 2 ** len(deltas),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run",
        action="store_true",
        help="32 paid delegate selections, writing to a new file",
    )
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()
    if args.run:
        jobs = [(i, a) for i in range(len(CASES)) for a in ("parent", "shortlist")]
        random.Random(1214).shuffle(jobs)
        with args.results.open("x") as f, ThreadPoolExecutor(max_workers=3) as pool:
            for row in pool.map(run, jobs):
                print(json.dumps(row), file=f, flush=True)
    report([json.loads(s) for s in args.results.read_text().splitlines()])
