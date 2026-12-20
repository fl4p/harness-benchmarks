"""Reconcile manual and public-only revisions with meter records and fresh grading."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

import revision_cases as cases
from revision_cases import r, repair
import worker_recovery as w
import worker_replay_audit as audit


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest() if text else ""


def stats(out, events, effort, prompt, initial, parent=None):
    launch = r.load(out / "launch")
    record = r.load(out / "stats")
    arm = "fh-" + effort
    audit.verify(record, events[record["run_id"]], arm, parent)
    if (
        launch["route"] != r.route(arm)
        or launch["task"] != fingerprint(prompt)
        or launch["initial"] != initial
        or launch.get("previous") != parent
        or not (out / "answer").read_text().strip()
    ):
        raise ValueError(f"Unexpected launch {out}")
    return dict(
        run=fingerprint(record["run_id"]),
        prompt=launch["task"],
        initial=initial,
        **{k: record[k] for k in audit.COUNTERS},
    )


def manual(base, events, key):
    f = r.cases.fixture(key)
    root = base / "runs" / key
    old = r.load(root / "low" / "stats")
    verdict = r.load(root / "low" / "verdict")
    meta = r.load(base / (key + ".checks"))
    r.validate(f, meta)
    audit.verify(old, events[old["run_id"]], "fh-low", None)
    if r.grade(f, root / "low" / "work", meta) != verdict:
        raise ValueError(key)
    out = root / "low-feedback"
    _, task, info = w.inputs(base, f, "low-feedback")
    symptom = r.load(base / "symptoms.json")[key]
    if (
        not info.items() <= r.load(out / "launch").items()
        or verdict["results"][symptom["check"]] is not False
    ):
        raise ValueError("Wrong trigger")
    row = stats(out, events, "high", task, verdict["source"])
    res = r.grade(f, out / "work", meta)
    if res != r.load(out / "verdict") or res["reason"] == "unverified":
        raise ValueError(key)
    return dict(
        task=key,
        effort="low",
        attempt=2,
        passed=int(res["passed"]),
        public=None,
        parent=fingerprint(old["run_id"]),
        submission=res["source"],
        **row,
    )


def fresh(base, events, key):
    f = cases.fixture(key)
    meta = r.load(base / (key + ".fresh"))
    r.validate(f, meta)
    rows = []
    for effort in ("low", "high"):
        root = base / "fresh" / key / effort
        task = repair.assignment(r.prompt(f), cases.PUBLIC)
        prior = None
        initial = meta["starter"]
        for stage in ("first", "retry"):
            out = root / stage
            row = stats(out, events, "high" if prior else effort, task, initial, prior)
            files = w.tree(out / "submission")
            with tempfile.TemporaryDirectory(dir=base) as t:
                work = Path(t)
                r.h.write(work, files)
                subprocess.run(["git", "init", "-q"], cwd=work, check=True)
                if files[cases.PUBLIC] != f.starter[cases.PUBLIC]:
                    raise ValueError("Public test edited")
                check = cases.public(base, work).run()
                if check.suite != meta["suite"]:
                    raise ValueError("Unexpected inventory")
                res = r.grade(f, work, meta)
            if res["reason"] == "unverified":
                raise ValueError((out, res.get("detail")))
            initial = res["source"]
            rows.append(
                dict(
                    task=key,
                    effort=effort,
                    attempt=2 if prior else 1,
                    passed=int(not check.failure and res["passed"]),
                    public=int(not check.failure),
                    parent=fingerprint(prior),
                    submission=initial,
                    **row,
                )
            )
            if not check.failure:
                if stage == "first" and (root / "retry").exists():
                    raise ValueError("Retry after success")
                break
            task = repair.revision(task, check)
            prior = r.load(out / "stats")["run_id"]
        if (
            asdict(check) != r.load(root / "done")
            or r.h.fingerprint(w.tree(root / "work")) != initial
        ):
            raise ValueError("Final check or tree changed")
    return rows


def export(base, out, jobs, old):
    events = r.telemetry.access(strict=True)
    with ThreadPoolExecutor(jobs) as pool:
        if old:
            prior = (
                Path(__file__).parents[2] / "docs/harness-samples/worker-recovery.csv"
            )
            with prior.open() as file:
                failures = {
                    p["task"]: p["run"]
                    for p in csv.DictReader(file)
                    if p["stage"] == "low" and p["passed"] == "0"
                }
            rows = list(pool.map(lambda key: manual(base, events, key), failures))
            if len(rows) != 16 or {p["task"]: p["parent"] for p in rows} != failures:
                raise ValueError("Missing low failures")
            inputs = {
                "prior": r.h.digest(prior.read_bytes()),
                "symptoms": r.h.digest((base / "symptoms.json").read_bytes()),
            }
        else:
            groups = pool.map(lambda k: fresh(base, events, k), cases.TASKS)
            rows = [row for group in groups for row in group]
            inputs = {
                "cases": r.h.digest(
                    Path(cases.__file__).with_suffix(".json").read_bytes()
                ),
                "fixtures": {
                    k: r.h.digest((base / (k + ".fresh")).read_bytes())
                    for k in cases.TASKS
                },
            }
    root = base / ("runs" if old else "fresh")
    actual = {
        fingerprint(r.load(p)["run_id"])
        for p in root.glob("*/low-feedback/stats" if old else "*/*/*/stats")
    }
    if len(actual) != len(rows) or actual != {row["run"] for row in rows}:
        raise ValueError("Missing or repeated launches")
    with out.open("w") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    scripts = [
        Path(__file__).with_name(k + ".py")
        for k in (
            "revision_run",
            "revision_manual",
            "revision_audit",
            "revision_cases",
            "revision_split",
            "worker_replay",
            "worker_replay_audit",
            "worker_recovery",
            "history_fixtures",
            "focused",
            "run",
            "worker_replay_cases",
            "worker_replay_more",
        )
    ]
    scripts.extend(
        Path(__file__).parents[2] / "skills/delegate/scripts" / (k + ".py")
        for k in ("runtime", "repair", "telemetry", "routing", "freehand_client")
    )
    r.save(
        out.with_suffix(".json"),
        dict(
            csv=r.h.digest(out.read_bytes()),
            scripts={p.name: r.h.digest(p.read_bytes()) for p in scripts},
            **inputs,
        ),
    )
    print(
        len(rows), sum(p["passed"] for p in rows), sum(p["estimated_usd"] for p in rows)
    )


if __name__ == "__main__":
    os.umask(0o077)
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--manual", action="store_true")
    ap.add_argument("-j", type=int, default=4)
    args = ap.parse_args()
    export(args.base.resolve(), args.out, args.j, args.manual)
