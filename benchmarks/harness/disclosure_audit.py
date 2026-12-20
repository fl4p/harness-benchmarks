"""Offline-only replay of accepted inputs, both public checks and withheld tests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import asdict
import os
from pathlib import Path
import tempfile

import disclosure_review as review
import disclosure_run as run
from disclosure_run import audit, cases, r, repair, SECOND, select, tree
from revision_audit import fingerprint
from revision_followup_audit import check_in


def verify(out, files, prompt, arm, events, parent=None):
    stats = r.load(out / "stats")
    cfg = dict(r.route(arm), role="reviewer" if arm == "pi-high" else "worker")
    meta = dict(
        route=cfg,
        initial=r.h.fingerprint(files),
        task=fingerprint(prompt),
        previous=parent,
    )
    if (
        not meta.items() <= r.load(out / "launch").items()
        or not (out / "answer").read_text().strip()
    ):
        raise ValueError(f"Launch mismatch {out}")
    audit.verify(stats, events[stats["run_id"]], arm, parent, role=cfg["role"])
    if any(p.is_symlink() for p in (out / "work").rglob("*")):
        raise ValueError("Unexpected symlink")
    return stats


def compare_snapshot(out, files):
    snapshot = out / "checks"
    if tree(snapshot) != files or any(p.is_symlink() for p in snapshot.rglob("*")):
        raise ValueError(f"Submission differs from public check snapshot {out}")


def evaluate(base, out, f, meta, name, extra, delayed=False):
    raw = tree(out / "work")
    files = run.source_files(raw)
    scope = files == raw
    if delayed:
        if SECOND in files:
            raise ValueError("Premature disclosure")
        files[SECOND] = extra
    compare_snapshot(out, files)
    if files.pop(SECOND) != extra or files[cases.PUBLIC] != f.starter[cases.PUBLIC]:
        raise ValueError("Edited regression")
    with tempfile.TemporaryDirectory(dir=base) as d:
        target = Path(d) / "grade"
        first = check_in(base, target, files, cases.PUBLIC)
        verdict = r.grade(f, target, meta)
        files[SECOND] = extra
        second = check_in(base, Path(d) / "second", files, SECOND)
    results = verdict.get("results", {})
    if (
        results.keys() != meta["good"].keys()
        or first.suite != meta["suite"]
        or [asdict(first), asdict(second)] != r.load(out / "results")
    ):
        raise ValueError(f"Unverified or changed grade {out}")
    exposed = {n for n in results if n.split("::")[-1].split("[")[0] == name}
    withheld = results.keys() - exposed
    if (
        not exposed
        or not withheld
        or all(results[n] for n in exposed) != (not second.failure)
    ):
        raise ValueError("Invalid partition or second check mismatch")
    failure = first if first.failure else second if second.failure else None
    functional = not failure and verdict["passed"]
    outcome = dict(
        passed=int(scope and functional),
        scope=int(scope),
        functional=int(functional),
        remaining=int(all(results[n] for n in withheld)),
        public=int(not first.failure),
        second=int(not second.failure),
        submission=verdict["source"],
        raw=r.h.fingerprint(raw),
    )
    return files, failure, outcome


def row(key, arm, first, final, calls, name):
    return dict(
        task=key,
        arm=arm,
        **final,
        first_pass=first["passed"],
        first_public=first["public"],
        first_second=first["second"],
        first_remaining=first["remaining"],
        disclosed=name,
        launches=len(calls),
        runs=" ".join(fingerprint(c["run_id"]) for c in calls),
        **{k: round(sum(c[k] for c in calls), 9) for k in audit.COUNTERS},
    )


def grade(base, key, events):
    root = base / key
    f = cases.fixture(key)
    meta = r.load(base / (key + ".fresh"))
    r.validate(f, meta)
    if run.source_files(f.starter) != f.starter:
        raise ValueError("Unexpected bytecode in starter")
    name, extra = select(base, key)
    rows = []
    for arm in run.ARMS:
        both = arm == "upfront"
        files = f.starter.copy()
        if both:
            files[SECOND] = extra
        out = root / arm / "first"
        calls = [verify(out, files, run.prompt(f, both), "fh-low", events)]
        files, failure, first = evaluate(base, out, f, meta, name, extra, not both)
        final = first
        if failure:
            out = root / arm / "retry"
            task = repair.revision(run.prompt(f, True), failure)
            calls.append(
                verify(out, files, task, "fh-high", events, calls[-1]["run_id"])
            )
            files, failure, final = evaluate(base, out, f, meta, name, extra)
        rows.append(row(key, arm, first, final, calls, name))
        if both:
            if failure or out != review.source(root):
                raise ValueError("Review did not start on green patch")
            review_dir = root / "review"
            reviewer = verify(
                review_dir, files, review.review_prompt(f, files), "pi-high", events
            )
            if tree(review_dir / "work") != files:
                raise ValueError("Reviewer modified source")
            answer = (review_dir / "answer").read_text()
            parent = calls[-1]["run_id"]
            calls.append(reviewer)
            if review.finding(answer):
                out = root / "revision"
                calls.append(
                    verify(
                        out,
                        files,
                        review.revise_prompt(f, answer),
                        "fh-high",
                        events,
                        parent,
                    )
                )
                files, failure, final = evaluate(base, out, f, meta, name, extra)
            rows.append(row(key, "reviewed", first, final, calls, name))
    return rows


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("-j", type=int, default=5)
    args = ap.parse_args()
    base = args.base.resolve()
    events = r.telemetry.access(strict=True)
    with ThreadPoolExecutor(args.j) as pool:
        rows = [
            row
            for group in pool.map(lambda k: grade(base, k, events), run.KEYS)
            for row in group
        ]
    # Reviewed shares all the upfront calls. Count those only once.
    used = [
        rid for row in rows if row["arm"] != "upfront" for rid in row["runs"].split()
    ]
    paths = [p for k in run.KEYS for p in (base / k).rglob("launch")]
    actual = [fingerprint(r.load(p.parent / "stats")["run_id"]) for p in paths]
    if len(set(used)) != len(used) or sorted(used) != sorted(actual):
        raise ValueError("Missing or repeated launch")
    with args.out.open("w") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    sources = [
        Path(__file__),
        Path(cases.__file__).with_suffix(".json"),
        *(
            Path(m.__file__)
            for m in (
                run,
                review,
                cases,
                audit,
                r,
                r.h,
                repair,
                r.runtime,
                r.telemetry,
                r.delegate,
                r.routing,
                r.cases,
                r.previous,
                r.h.focused,
            )
        ),
        *(
            Path(__file__).with_name(s)
            for s in (
                "revision_split.py",
                "revision_followup.py",
                "revision_audit.py",
                "revision_followup_audit.py",
                "worker_recovery.py",
                "disclosure_report.py",
                "disclosure_probes.py",
            )
        ),
    ]
    r.save(
        args.out.with_suffix(".json"),
        dict(
            csv=r.h.digest(args.out.read_bytes()),
            launches=len(used),
            scripts={s.name: r.h.digest(s.read_bytes()) for s in sources},
            calibration={
                k: r.h.digest((base / (k + ".fresh")).read_bytes()) for k in run.KEYS
            },
        ),
    )
    print(len(rows), len(used), flush=True)


if __name__ == "__main__":
    main()
