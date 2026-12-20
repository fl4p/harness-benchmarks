"""Reconcile local clean-grader outputs with the archived trial records."""

import argparse
import csv
import hashlib
import json
from pathlib import Path


def reconcile(root, studies):
    for study, folder in studies.items():
        plan = json.loads((folder / "manifest.json").read_text())["plan"]
        for rep, task, arm in plan:
            trial = folder / str(rep) / task / arm
            r = json.loads((trial / "result.json").read_text())
            patch = (trial / "model.patch").read_bytes()
            digest = hashlib.sha256(patch).hexdigest()
            if (r["rep"], r["task"], r["arm"], r["patch_sha256"]) != (
                rep,
                task,
                arm,
                digest,
            ):
                raise ValueError(f"Trial identity mismatch {trial}")
            if r["status"] == "timeout":
                if r["passed"]:
                    raise ValueError(f"Passing timeout {trial}")
                continue
            if r["status"] != "completed" or r["tests_modified"] or not patch.strip():
                raise ValueError(f"Unexpected submission {trial}")
            replay = root / (task + "-" + digest + ".json")
            g = json.loads(replay.read_text())
            if g["infrastructure_error"] or g["passed"] != r["passed"]:
                raise ValueError(f"Replay mismatch {trial}")
            yield dict(
                study=study,
                rep=rep,
                task=task,
                arm=arm,
                patch_sha256=digest,
                passed=int(g["passed"]),
                returncode=g["returncode"],
                f2p_passed=g["f2p_passed"],
                f2p_total=g["f2p_total"],
                p2p_passed=g["p2p_passed"],
                p2p_total=g["p2p_total"],
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("regraded", type=Path)
    parser.add_argument("output", type=Path)
    for study in ("field", "short", "cross", "four"):
        parser.add_argument("--" + study, type=Path, required=True)
    args = parser.parse_args()
    studies = {k: getattr(args, k) for k in ("field", "short", "cross", "four")}
    rows = list(reconcile(args.regraded, studies))
    with args.output.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
