"""Blind selection from reviewed, pre-fix project notes. Uses only synthetic worktrees."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/delegate/scripts"))
import memory
import history_cases
import history_fixtures as h
import loop_cases

HERE = Path(__file__).resolve().parent
CASES = history_cases.CASES + loop_cases.EXTRA
ISSUES = loop_cases.ISSUES
NOTES = json.loads((HERE / "repair_memory_notes.json").read_text())
MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1214"
SEED = 121417
SELECT = """Choose zero, one or two project notes for a Python bug-fix worker. Inspect notes.json (id -> [title, reviewed excerpt]). Select only material that could change the implementation or its verification. Skip tangential advice. Return only a JSON array of selected IDs as strings, [] if none apply. Do not solve the bug. Use /bin/bash.\n\n"""
LAUNCHER = Path.home() / ".local/bin/delegate"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sources():
    expected = None
    for task, rev, _ in CASES:
        files = (
            h.git("ls-tree", "-r", rev + "^", ".claude/memory").decode().splitlines()
        )
        inventory = {line.split()[2]: line.split("\t")[1] for line in files}
        selected = {
            oid[:8]: dict(file=path, oid=oid)
            for oid, path in inventory.items()
            if oid[:8] in NOTES
        }
        check(
            selected.keys() == NOTES.keys() and expected in (None, selected),
            f"Pre-fix note drift: {task}",
        )
        expected = selected
    return expected


def candidates(task, arm, provenance):
    if arm == "parent":
        return list(NOTES)
    check(arm == "hybrid", "unknown selector")
    docs = [
        ("checkout", Path(provenance[k]["file"]).name, title, "", body)
        for k, (title, body) in NOTES.items()
    ]
    keys = {Path(p["file"]).name: k for k, p in provenance.items()}
    return [keys[r["file"]] for r in memory.rank(docs, "worker", ISSUES[task], [])]


def launch(role, cwd, task, flags=(), launcher=LAUNCHER):
    p = subprocess.run(
        [
            launcher,
            role,
            "--parent",
            "codex",
            "--web",
            "offline",
            "--benchmark",
            *flags,
        ],
        input=task,
        cwd=cwd,
        text=True,
        capture_output=True,
    )
    check(p.returncode == 0, f"delegate failed ({p.returncode}): {p.stderr[-300:]}")
    lines = p.stderr.splitlines()
    route, stats = json.loads(lines[0]), json.loads(lines[-1])
    check(
        route["provider"] == "fireworks"
        and route["model"] == stats["reported_model"] == MODEL
        and route["effort"] == "high"
        and route["web"] == "offline"
        and stats["web_calls"] == 0
        and (route["harness"], route["prompt"])
        == (
            ("freehand", "compact-both")
            if role == "worker"
            else ("pi-minimal", "native")
        ),
        "delegate route drift",
    )
    return p.stdout, stats


def read(file):
    return json.loads(file.read_text())


def store(file, data):
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True))
    tmp.replace(file)


def excerpt(ids):
    check(
        isinstance(ids, list)
        and len(ids) == len(set(ids)) <= 2
        and set(ids) <= NOTES.keys(),
        "invalid selection",
    )
    return "\n\n".join("\n".join(NOTES[k]) for k in ids)


def choose(folder, task, arm, provenance):
    path = folder / f"{task}-{arm}.json"
    available = candidates(task, arm, provenance)
    if path.exists():
        return
    with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
        root = Path(tmp)
        subprocess.run(["/usr/bin/git", "init", "-q"], cwd=root, check=True)
        (root / "notes.json").write_text(
            json.dumps({k: NOTES[k] for k in available}, indent=1)
        )
        answer, stats = launch("reviewer", root, SELECT + ISSUES[task])
    ids = json.loads(answer.strip().removeprefix("```json").removesuffix("```"))
    text = excerpt(ids)
    check(set(ids) <= set(available), "selection out of bounds")
    store(
        path,
        dict(
            task=task,
            arm=arm,
            available=available,
            selected=ids,
            memory_hash=h.digest(text.encode()),
            bytes=len(text.encode()),
            stats=stats,
        ),
    )
    print(task, arm, ids, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--live", action="store_true", help="Run 48 paid parent decisions"
    )
    parser.add_argument("--jobs", default=6, type=int)
    args = parser.parse_args()
    args.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    provenance = sources()
    jobs = [(task, a) for task in ISSUES for a in ("parent", "hybrid")]
    random.Random(SEED).shuffle(jobs)
    spec = dict(
        sources=provenance,
        issues=ISSUES,
        notes=NOTES,
        prompt=SELECT,
        model=MODEL,
        jobs=[list(job) for job in jobs],
        ranker=h.digest(Path(memory.__file__).read_bytes()),
    )
    manifest = args.folder / "manifest.json"
    if manifest.exists():
        check(read(manifest) == spec, "selection design changed")
    else:
        store(manifest, spec)
    if args.live:
        with ThreadPoolExecutor(args.jobs) as pool:
            futures = [
                pool.submit(choose, args.folder, t, a, provenance) for t, a in jobs
            ]
            for f in futures:
                f.result()
    else:
        for t in ISSUES:
            print(t, candidates(t, "hybrid", provenance))


if __name__ == "__main__":
    main()
