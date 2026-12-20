"""Balanced diagnostic slice of archived repairs. Keep labels outside reviewer folders."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
import random
import subprocess

import historical_suite as hs
import patch_cases
import repair_effort
import swebench_bench as swe

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples/four.csv"


def sample():
    rows = list(csv.DictReader(DATA.open()))
    rng = random.Random(18122026)
    rng.shuffle(rows)
    groups = defaultdict(list)
    seen = set()
    for r in rows:
        key = (r["task"], r["patch_sha256"])
        if key in seen or r["status"] != "completed" or r["tests_modified"] != "False":
            continue
        seen.add(key)
        groups[r["passed"], r["task"]].append(r)
    selected = []
    for label in ("True", "False"):
        pool = sorted(t for y, t in groups if y == label)
        rng.shuffle(pool)
        queue = [groups[label, t] for t in pool]
        picks = [g[i] for i in range(12) for g in queue if i < len(g)]
        selected.extend(picks[:36])
    rng.shuffle(selected)
    return selected


def material(source):
    for row in sample():
        path = source / row["rep"] / row["task"] / row["arm"] / "model.patch"
        if hs.digest(path) != row["patch_sha256"] or not path.stat().st_size:
            raise ValueError(path)
        yield row, path.read_bytes()


def prepare(root, source):
    rows = hs.load(swe.DEFAULT_PARQUET)
    fixtures = {}
    for row, patch in material(source):
        key = row["patch_sha256"][:16]
        inst = rows[row["task"]]
        folder = root / "fixtures" / key
        folder.mkdir(parents=True)
        (folder / "change.diff").write_bytes(patch)
        (folder / "issue.txt").write_text(inst["problem_statement"])
        files = [
            line.split(" b/", 1)[0][len("diff --git a/") :]
            for line in patch.decode().splitlines()
            if line.startswith("diff --git a/")
        ]
        # Archive only text from the original changed files, never run patch contents.
        for i, file in enumerate(files):
            result = subprocess.run(
                [
                    "podman",
                    "run",
                    "--pull=never",
                    "--rm",
                    "--network=none",
                    "--entrypoint",
                    "git",
                    "-w",
                    "/testbed",
                    inst["image"],
                    "show",
                    inst["base_commit"] + ":" + file,
                ],
                capture_output=True,
                timeout=60,
            )
            if result.returncode:
                raise RuntimeError(result.stderr[:300])
            (folder / f"before-{i}.txt").write_bytes(
                file.encode() + b"\n" + result.stdout
            )
        fixtures[key] = dict(sha256=patch_cases.fingerprint(folder), task=row["task"])
    repair_effort.write_json(root / "fixtures.json", fixtures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    prepare(args.root, args.source)
