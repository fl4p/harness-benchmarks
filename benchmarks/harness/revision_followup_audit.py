"""Re-run the second regression and both acceptance gates on the saved trees."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import asdict
import os
from pathlib import Path
import tempfile
import subprocess

from revision_audit import stats, fingerprint
import revision_followup as study
from revision_followup import r, repair, cases, SECOND, tree


def check_in(base, work, files, path):
    r.h.write(work, files)
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    return repair.Check(work, work, r.route("fh-high"), cases.python(base), path).run()


def grade(base, key, effort, events, primary):
    f, original, files, name, prompt = study.context(base, key, effort)
    root = base / "followup" / key / effort
    parent = fingerprint(original["run_id"])
    if primary["run"] != parent or primary["submission"] != r.h.fingerprint(
        {k: v for k, v in files.items() if k != SECOND}
    ):
        raise ValueError("Parent mismatch")
    with tempfile.TemporaryDirectory(dir=base) as t:
        temp = Path(t)
        before = check_in(base, temp / "before", files, SECOND)
        if asdict(before) != r.load(root / "before"):
            raise ValueError("Second test baseline changed")
        final = tree(root / "work")
        if not before.failure:
            if (
                final != files
                or r.load(root / "done") != asdict(before)
                or (root / "launch").exists()
            ):
                raise ValueError("Unexpected revision")
            return None
        row = stats(
            root,
            events,
            "high",
            repair.revision(prompt, before),
            r.h.fingerprint(files),
            original["run_id"],
        )
        if (
            final.get(SECOND) != files[SECOND]
            or final.get(cases.PUBLIC) != files[cases.PUBLIC]
        ):
            raise ValueError("Public test edited")
        after = check_in(base, temp / "after", final, SECOND)
        if after.suite != before.suite or asdict(after) != r.load(root / "done"):
            raise ValueError("Inventory or outcome changed")
        del final[SECOND]
        first = check_in(base, temp / "grade", final, cases.PUBLIC)
        meta = r.load(base / (key + ".fresh"))
        r.validate(f, meta)
        if first.suite != meta["suite"]:
            raise ValueError("Original tests changed")
        result = r.grade(f, temp / "grade", meta)
        if result["reason"] == "unverified":
            raise ValueError(key)
        remaining = [n for n in meta["good"] if n.split("::")[-1].split("[")[0] != name]
        if not remaining:
            raise ValueError("No withholding")
        prior = f.evaluate({k: v for k, v in files.items() if k != SECOND})
        if prior.keys() != meta["good"].keys() or all(
            prior[n] for n in prior if n not in remaining
        ):
            raise ValueError("Second test did not fail independently")
        return dict(
            task=key,
            revision_effort="high",
            effort=effort,
            attempt=2,
            parent=parent,
            passed=int(not first.failure and not after.failure and result["passed"]),
            public=int(not first.failure),
            second=int(not after.failure),
            remaining_before=int(all(prior[n] for n in remaining)),
            remaining=int(all(result.get("results", {}).get(n) for n in remaining)),
            submission=result["source"],
            **row,
        )


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    base = args.base.resolve()
    events = r.telemetry.access(strict=True)
    with (base / "fresh.csv").open() as file:
        primary = {
            (p["task"], p["effort"]): p
            for p in csv.DictReader(file)
            if p["attempt"] == "1"
        }
    with ThreadPoolExecutor(4) as pool:
        rows = [
            p
            for p in pool.map(
                lambda job: grade(base, *job, events, primary[job]), study.eligible()
            )
            if p
        ]
    actual = {
        fingerprint(r.load(p)["run_id"]) for p in (base / "followup").glob("*/*/stats")
    }
    if len(actual) != len(rows) or actual != {p["run"] for p in rows}:
        raise ValueError("Missing or repeated launch")
    with args.out.open("w") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    r.save(
        args.out.with_suffix(".json"),
        dict(
            csv=r.h.digest(args.out.read_bytes()),
            prior=r.h.digest((base / "fresh.csv").read_bytes()),
            eligible=study.eligible(),
            scripts={
                s.name: r.h.digest(s.read_bytes())
                for s in [Path(__file__), Path(study.__file__), Path(repair.__file__)]
            },
        ),
    )
    print(len(rows), sum(int(p["passed"]) for p in rows))


if __name__ == "__main__":
    main()
