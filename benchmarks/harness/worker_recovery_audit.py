"""Reconcile recovery branches with the launcher log, then regrade all submissions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from io import StringIO
import os
import sys
import json
from pathlib import Path

import worker_recovery as w
import worker_recovery_report as report
import worker_replay_audit as audit
from worker_replay import cases, grade, h, load, previous, save, telemetry, validate


def token(s):
    return h.digest(s.encode()) if s else ""


def regrade(base, f, events):
    checks = load(base / (f.key + ".checks"))
    validate(f, checks)
    if (
        f.evaluate(f.reference) != checks["good"]
        or f.evaluate(f.starter) != checks["bad"]
    ):
        raise ValueError(f"Calibration changed for {f.key}")
    rows = []
    for out in sorted((base / "runs" / f.key).iterdir()):
        stage = out.name
        if stage not in report.STAGES:
            raise ValueError(out)
        files, prompt, meta = w.inputs(base, f, stage)
        launch = load(out / "launch")
        stats = load(out / "stats")
        answer = (out / "answer").read_text()
        if not answer.strip() or not meta.items() <= launch.items():
            raise ValueError(f"Unexpected launch {out}")
        cfg = meta["route"]
        arm = "pi-high" if stage == "review" else "fh-" + cfg["effort"]
        audit.verify(stats, events[stats["run_id"]], arm, None, role=cfg["role"])
        old = load(out / "verdict")
        if stage == "review":
            if w.tree(out / "work") != files or old != dict(
                reason="review", passed=None
            ):
                raise ValueError("Unexpected review result")
        else:
            result = grade(f, out / "work", checks)
            if (
                result != old
                or result["reason"] == "unverified"
                or not result.get("source")
            ):
                raise ValueError(f"Inconsistent grade {out}")
        remaining = None
        target = None
        if (
            stage in ("high", "repeat", "feedback", "revision")
            and (base / "runs" / f.key / "review").exists()
        ):
            test = load(base / "symptoms.json")[f.key]["check"]
            if (
                test not in checks["good"]
                or load(base / "runs" / f.key / "high/verdict")
                .get("results", {})
                .get(test)
                is not False
            ):
                raise ValueError(f"Feedback check did not fail {out}")
            outcomes = old.get("results", {})
            target = int(outcomes.get(test) is True)
            # Ignore shared smoke tests when describing withheld evidence.
            other = [
                n
                for n in checks["good"]
                if n != test
                and not n.startswith(
                    "tests/test_axis_calibration.py::CalibrateAxesLogXTests::"
                )
            ]
            if other:
                remaining = int(all(outcomes.get(n) is True for n in other))
        rows.append(
            dict(
                task=f.key,
                stage=stage,
                passed="" if stage == "review" else int(old["passed"]),
                usd=stats["estimated_usd"],
                uncached=stats["input"] - stats["cached"],
                **{
                    k: stats[k]
                    for k in (
                        "seconds",
                        "tools",
                        "requests",
                        "cached",
                        "output",
                        "reasoning",
                    )
                },
                target=target,
                remaining=remaining,
                run=token(stats["run_id"]),
                parent=token(meta.get("parent")),
                review=token(meta.get("review")),
                initial=meta["initial"],
                submission=old.get("source", ""),
                prompt=token(prompt),
                answer=token(answer),
                system=stats["system_sha256"],
            )
        )
    return rows


def publish(base, path, jobs):
    events = telemetry.access(strict=True)
    if {d.name for d in (base / "runs").iterdir()} != set(w.KEYS):
        raise ValueError("Unexpected task set")
    fixtures = [cases.fixture(k) for k in w.KEYS]
    with ThreadPoolExecutor(jobs) as pool:
        groups = pool.map(lambda f: regrade(base, f, events), fixtures)
        rows = [row for group in groups for row in group]
    if len(set(row["run"] for row in rows)) != len(rows):
        raise ValueError("Repeated launch")
    symptoms = load(base / "symptoms.json")
    if set(symptoms) != {row["task"] for row in rows if row["stage"] == "review"}:
        raise ValueError("Feedback coverage")
    data = StringIO()
    writer = csv.DictWriter(data, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    launches = report.parse_rows(csv.DictReader(StringIO(data.getvalue())))
    report.complete(launches, expected_tasks=w.KEYS)
    root = Path(__file__).resolve().parents[2]
    scripts = {
        Path(module.__file__).resolve()
        for module in list(sys.modules.values())
        if getattr(module, "__file__", None)
        and Path(module.__file__).resolve().is_relative_to(root)
    }
    scripts.add(root / "skills/delegate/scripts/freehand_client.py")
    manifest = dict(
        csv=token(data.getvalue()),
        tasks={f.key: audit.bind(f) for f in fixtures},
        scripts={str(s.relative_to(root)): h.digest(s.read_bytes()) for s in scripts},
        symptoms={k: token(json.dumps(v, sort_keys=True)) for k, v in symptoms.items()},
        seed=w.SEED,
        model=previous.MODEL,
    )
    path.write_text(data.getvalue())
    save(path.with_suffix(".json"), manifest)
    print(report.report(launches))


if __name__ == "__main__":
    os.umask(0o077)
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("-j", type=int, default=4)
    args = ap.parse_args()
    publish(args.base.resolve(), args.out, args.j)
