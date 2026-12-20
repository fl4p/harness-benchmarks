"""Fresh matched full-patch static reviews. Use --live to incur model charges."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import random
import secrets
import tempfile

import patch_cases
import patch_models
import patch_review
import run

BASE = patch_review.PROMPT
SCOPES = {
    "s1": "Algorithmic correctness, numerical results and invariants.",
    "s2": "Follow callers and data flow across functions, including ownership and integration.",
    "s3": "Boundary conditions, ambiguous inputs and exceptional cases.",
    "s4": "Regression testing. Derive concrete missing test cases from the production contract and trace them statically. Report actual failures only, never test omissions alone.",
}
SLOTS = ["astra", "g1", "g2", "g3", "g4", *SCOPES]


def prompt(slot):
    return BASE if slot not in SCOPES else BASE + "\nLimit your review to this scope. " + SCOPES[slot]


def launch(root, job, fixtures):
    # Process-local prompt, reset on each assignment.
    patch_review.PROMPT = prompt(job["slot"])
    return patch_models.launch(root, job, fixtures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(dir=Path.home() / "Library/Caches", prefix="ensemble-")).resolve()
    print(root, flush=True)
    fixtures = patch_cases.prepare(root / "fixtures")
    baseline = run.read(patch_models.BASE.with_name("patch-review-manifest.json"))
    if fixtures != baseline["fixtures"]:
        raise ValueError("fixture drift")
    pairs = [(p, slot) for p in sorted(fixtures) for slot in SLOTS]
    random.Random(1218).shuffle(pairs)
    jobs = [dict(patch=p, slot=s, model="astra" if s == "astra" else "ultra",
                 client="freehand", order=i, id=secrets.token_hex(5))
            for i, (p, s) in enumerate(pairs, 1)]
    manifest = dict(jobs=jobs, fixtures=fixtures, prompts={s: prompt(s) for s in SLOTS},
                    models=[run.ASTRA, run.ULTRA], timeout=patch_models.TIMEOUT,
                    hashes={f: patch_models.digest(run.HERE / f) for f in
                            ("ensemble_run.py", "run.py", "patch_models.py", "meter.py", "patch-grading.md")})
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2))
    if not args.live:
        return
    run.credentials()
    if not os.environ.get("FIREWORKS_API_KEY"):
        raise RuntimeError("Set FIREWORKS_API_KEY")
    with ProcessPoolExecutor(10) as pool:
        pilots = [next(j for j in jobs if j["model"] == m) for m in ("astra", "ultra")]
        for batch in (pilots, [j for j in jobs if j not in pilots]):
            futures = [pool.submit(launch, root, j, fixtures) for j in batch]
            codes = [f.result() for f in futures]
            if any(codes):
                raise RuntimeError("inspect failed runs")


if __name__ == "__main__":
    main()
