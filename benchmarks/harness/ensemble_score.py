"""Export blind reviews, then join grades in patch-grading.md format."""
import argparse
import csv
import json
from pathlib import Path

import patch_models_score
import patch_review
import patch_score
import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--grades", type=Path)
    args = parser.parse_args()
    root = args.root
    manifest = patch_score.read(root / "manifest.json")
    jobs = sorted(manifest["jobs"], key=lambda j: j["id"])
    blind = {}
    rows = []
    grades = patch_score.read(args.grades) if args.grades else None
    for job in jobs:
        key, patch = job["id"], job["patch"]
        family = patch.rsplit("-", 1)[0]
        d = root / key
        if grades is None:
            if (d / "result").exists() and run.read(d / "result")[0] == 0:
                blind[key] = [family, patch_review.answer(d, "freehand")]
            continue
        digest = manifest["fixtures"][patch]["sha256"]
        patch_review.PROMPT = manifest["prompts"][job["slot"]]
        audit = patch_review.inspect if job["model"] == "astra" else patch_models_score.audit
        row, answer = audit(d, job, digest)
        if answer:
            hits, claims = patch_score.validate_grade(family, grades[key])
        else:
            hits, claims = [], ""
        rows.append(dict(patch=patch, slot=job["slot"], seconds=row["wall_s"],
                         cost=row["usd"], hits=" ".join(hits), claims=claims,
                         false_claims=len(hits) if patch.endswith("-1") else 0,
                         ok=int(bool(answer)), id=key, answer_sha256=row["answer_sha256"],
                         **{k: row[k] for k in ("inputs", "cached", "output", "tools")}))
    if grades is None:
        (root / "blind.json").write_text(json.dumps(blind, indent=2))
        print(len(blind), "completed")
    else:
        with (root / "scores.csv").open("w") as out:
            writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
