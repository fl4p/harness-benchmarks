"""Regrade only exact baseline additions in a separate copy of the archived run."""

import argparse
import importlib
import json
from pathlib import Path
import re
import shutil

from four_run import grade, hs, swe, write


def sections(data):
    chunks = re.split(rb"(?m)(?=^diff --git )", data)
    if chunks[0]:
        raise ValueError("Malformed patch")
    return chunks[1:]


def subtract(data, baseline):
    chunks = sections(data)
    for before in sections(baseline):
        if not re.match(
            rb"diff --git a/(sklearn/[\w./-]+\.(?:pyx|pxd)) b/\1\nnew file mode 100644\n",
            before,
        ):
            raise ValueError("Unexpected baseline entry")
        if chunks.count(before) != 1:
            raise ValueError("Baseline addition missing, repeated or modified")
        chunks.remove(before)
    return b"".join(chunks)


def correct(source, target, baseline, module):
    module.configure()
    instances = module.load(swe.DEFAULT_PARQUET)
    evidence = json.loads((baseline / "baseline.json").read_text())
    plan = list(module.exp.schedule(instances))
    if json.loads((source / "manifest.json").read_text()) != module.exp.manifest(plan):
        raise ValueError("Manifest drift")
    diffs = {}
    for task in {t for _, t, _ in plan}:
        meta = evidence[task]
        inst = instances[task]
        path = baseline / (task + ".patch")
        if (
            inst["base_commit"] != meta["commit"]
            or inst["image"] != meta["image"]
            or hs.digest(path) != meta["sha256"]
            or bool(path.stat().st_size) != bool(meta["files"])
        ):
            raise ValueError(f"Changed baseline {task}")
        if meta["files"]:
            diffs[task] = path.read_bytes()
    shutil.copytree(source, target)
    records = []
    for rep, t, a in plan:
        if t not in diffs:
            continue
        rel = Path(str(rep)) / t / a
        folder = target / rel
        row = module.exp.run.verified(source / rel, [rep, t, a])
        patch = folder / "model.patch"
        clean = subtract(patch.read_bytes(), diffs[t])
        if row["tests_modified"] or row["status"] != "completed":
            raise ValueError(f"Unexpected status {rel}")
        result = grade(instances[t], clean.decode(), False, "completed")
        if result.get("infrastructure_error") or (
            clean.strip() and not result["apply_ok"]
        ):
            raise ValueError(f"Unresolved grade {rel}")
        patch.write_bytes(clean)
        records.append(
            dict(
                rep=rep,
                task=t,
                arm=a,
                original=row["patch_sha256"],
                baseline=evidence[t]["sha256"],
                clean=hs.digest(patch),
                before=row["passed"],
                after=result["passed"],
            )
        )
        row.update(
            patch_sha256=hs.digest(patch),
            passed=result["passed"],
            files=[p for p in row["files"] if p not in evidence[t]["files"]],
        )
        write(folder / "grade.json", result)
        write(folder / "result.json", row)
        print(rel, result["passed"], flush=True)
    write(target / "corrections.json", records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("module", choices=["rules_wide", "rules_factor_wide"])
    args = parser.parse_args()
    correct(
        args.source, args.target, args.baseline, importlib.import_module(args.module)
    )
