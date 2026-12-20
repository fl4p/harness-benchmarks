"""Regrade scikit-learn after excluding byte-identical fresh-checkout artifacts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess

from boundary_report import digest, read, require

CODE = digest(Path(__file__))


def parts(patch):
    pieces = [b for b in re.split(rb"(?m)(?=^diff --git )", patch) if b]
    require(
        pieces and all(b.startswith(b"diff --git ") for b in pieces), "invalid patch"
    )
    return pieces


def corrected(baseline, patch):
    known = set(parts(baseline))
    require(
        all(
            re.match(
                rb"diff --git a/(sklearn/[\w./-]+\.(?:pyx|pxd)) b/\1\nnew file mode 100644\n",
                b,
            )
            for b in known
        ),
        "unexpected baseline",
    )
    # Keep any differing file verbatim. It must still apply and pass the grader.
    submitted = parts(patch)
    kept = [b for b in submitted if b not in known]
    return b"".join(kept), len(submitted) - len(kept)


def clean_diff(inst, hs):
    script = (
        "set -eo pipefail\n"
        + hs.runtime.historical_checkout(inst["base_commit"])
        + """
git ls-files -oz --exclude-standard | xargs -0 -r git add -N --
git diff HEAD -- . ':(exclude)tests/*' ':(exclude)testing/*' ':(exclude)test/*'
"""
    )
    return subprocess.check_output(
        [
            "podman",
            "run",
            "-i",
            "--rm",
            "--pull=never",
            "--network=none",
            "--entrypoint",
            "/bin/bash",
            inst["image"],
            "-l",
            "-s",
        ],
        input=script.encode(),
    )


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def audit(root, jobs):
    import effort_pair as study

    cases = study.controls.verified(root / "calib")
    known = {
        t: clean_diff(i, study.controls.hs)
        for t, i in cases.items()
        if i["repo"] == "scikit-learn/scikit-learn"
    }
    records = []
    failed = []
    for n, name in enumerate(("effort", "effort2", "effort3"), 1):
        run = root / name
        _, _, frozen = study.run(root / "calib", run, 190320 + n, jobs)
        for rec in frozen:
            task, effort = rec["task"], rec["effort"]
            folder = run / "stock" / task / effort
            old = read(folder / "effort-grade.json")
            require(
                old["binding"]["run_id"] == rec["run_id"]
                and old["grade"]["patch"] == rec["patch"],
                "wrong grade",
            )
            if not old["grade"]["raw"]["apply_ok"]:
                failed.append(rec["run_id"])
            if task in known:
                records.append((n, folder, rec, old["grade"]))
    require(len(records) == 12 and len(known) == 2, "missing target")

    def score(data):
        n, folder, rec, old = data
        task = rec["task"]
        source = (folder / "model.patch").read_bytes()
        require(fingerprint(source) == rec["patch"], "changed submission")
        changed = study.audit.focus_grade.check_paths(
            read(folder / "result.json"), study.audit.focus_grade.paths(folder)
        )
        patch, removed = corrected(known[task], source)
        collisions = []
        if removed:
            collisions = re.findall(
                r"^error: (.+): already exists in working directory$",
                old["raw"]["output_tail"],
                re.M,
            )
            omitted = [
                b.split(b" ", 3)[2][2:].decode()
                for b in parts(source)
                if b in parts(known[task])
            ]
            require(sorted(collisions) == sorted(omitted), "unexplained Git collision")
        raw = study.controls.hs.grade(cases[task], patch.decode(), 300)
        g = dict(
            raw=raw, passed=raw["passed"] and not changed, patch=fingerprint(patch)
        )
        study.audit.focus_grade.validate(
            g, dict(patch=g["patch"]), cases[task], changed
        )
        require(
            raw["apply_ok"] and (removed == 0) == old["raw"]["apply_ok"],
            "unresolved application",
        )
        return dict(
            round=n,
            task=task,
            effort=rec["effort"],
            run_id=rec["run_id"],
            grade=digest(folder / "effort-grade.json"),
            original=rec["patch"],
            corrected=g["patch"],
            removed=removed,
            collisions=len(collisions),
            passed=g["passed"],
            apply_ok=raw["apply_ok"],
            test_edits=changed,
            **{
                k: raw[k]
                for k in (
                    "returncode",
                    "f2p_passed",
                    "f2p_total",
                    "p2p_passed",
                    "p2p_total",
                )
            },
        )

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(score, records))
    require(
        sorted(failed) == sorted(r["run_id"] for r in rows if r["removed"]),
        "other application failures",
    )
    require(digest(Path(__file__)) == CODE, "artifact replay changed during grading")
    return dict(
        baseline={
            k: dict(hash=fingerprint(v), files=len(parts(v))) for k, v in known.items()
        },
        code=CODE,
        rows=rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--jobs", type=int, choices=(1, 2, 3), default=2)
    a = p.parse_args()
    result = audit(a.root, a.jobs)
    a.out.write_text(json.dumps(result, indent=2) + "\n")
