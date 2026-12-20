"""Regrade isolated copies and reconcile every paid attempt with the parent event log."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from io import StringIO
import os
from pathlib import Path

import worker_replay as runner
from worker_replay import cases, h, load, previous, save, telemetry

COUNTERS = (
    "seconds",
    "tools",
    "requests",
    "input",
    "cached",
    "output",
    "reasoning",
    "estimated_usd",
)


def verify(stats, record, arm, retry, *, role="worker"):
    cfg = dict(runner.route(arm), role=role)
    expected = dict(
        **cfg,
        benchmark=True,
        memory_mode="none",
        memory_bytes=0,
        parent="codex",
        status="completed",
        retry_of=retry,
    )
    system = previous.SYSTEM[previous.PI if arm == "pi-high" else previous.FH]
    if (
        any(record.get(k) != v for k, v in expected.items())
        or any(
            telemetry.metric(record, k) is None or record[k] != stats.get(k)
            for k in (*COUNTERS, "metered", "web_calls")
        )
        or stats["system_sha256"] != system
        or stats["reported_model"] != cfg["model"]
        or not stats["requests"]
        or stats["requests"] != stats["metered"]
        or stats["web_calls"]
        or stats["reasoning"] > stats["output"]
        or stats["estimated_usd"] != telemetry.estimate(cfg, stats)
    ):
        raise ValueError(f"Unverified usage {stats['run_id']}")


def bind(f):
    return dict(
        assignment=h.digest(f.assignment.encode()),
        kind=f.kind,
        family=f.family,
        revision=f.revision,
        starter=h.fingerprint(f.starter),
        tests=f.tests,
        reference=h.fingerprint(f.reference),
        task=h.digest(runner.prompt(f).encode()),
    )


def regrade(base, f, arm, runs):
    key = f.key
    meta = load(base / (key + ".checks"))
    runner.validate(f, meta)
    previous_id = None
    rows = []
    for attempt in (1, 2):
        out = base / "runs" / f"{key}-{arm}-{attempt}"
        stats = load(out / "stats")
        run_id = stats["run_id"]
        launch = load(out / "launch")
        if (
            launch["task"] != h.digest(runner.prompt(f).encode())
            or launch["route"] != runner.route(arm)
            or not (out / "answer").read_text().strip()
        ):
            raise ValueError(out.name)
        verify(stats, runs[run_id], arm, previous_id)
        res = runner.grade(f, out / "work", meta)
        original = load(out / "verdict")
        if res.get("source") != original.get("source") or not res.get("source"):
            raise ValueError(f"Submission changed or missing {out.name}")
        if res["passed"] is not original["passed"]:
            raise ValueError(f"Reconcile changed result {out.name} {res['passed']}")
        rows.append(
            dict(
                task=key,
                family=f.family,
                kind=f.kind,
                arm=arm,
                attempt=attempt,
                passed=int(res["passed"]),
                reason=res["reason"],
                **{k: stats[k] for k in COUNTERS},
                system_sha256=stats["system_sha256"],
                submission=res["source"],
                run=h.digest(run_id.encode()),
            )
        )
        previous_id = run_id
        if res["passed"]:
            break
    return rows


def audit(base, out, jobs):
    runs = telemetry.access(strict=True)
    fixtures = {k: cases.fixture(k) for k in runner.TASKS}
    with ThreadPoolExecutor(jobs) as pool:
        groups = pool.map(
            lambda job: regrade(base, fixtures[job[0]], job[1], runs),
            [(k, a) for k in runner.TASKS for a in runner.ARMS],
        )
        rows = [r for group in groups for r in group]
    publish(base, out, fixtures, rows)


def publish(base, out, fixtures, rows):
    actual = {p.name for p in (base / "runs").iterdir() if p.is_dir()}
    expected = {f"{r['task']}-{r['arm']}-{r['attempt']}" for r in rows}
    pairs = {(r["task"], r["arm"]) for r in rows}
    if (
        pairs != {(k, a) for k in runner.TASKS for a in runner.ARMS}
        or actual != expected
        or len(expected) != len(rows)
        or len({r["run"] for r in rows}) != len(rows)
    ):
        raise ValueError("Unaccounted or duplicate attempts")
    data = StringIO()
    writer = csv.DictWriter(data, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    out.write_text(data.getvalue())
    scripts = [
        Path(__file__).with_name(k + ".py")
        for k in (
            "worker_replay",
            "worker_replay_audit",
            "worker_replay_report",
            "worker_replay_cases",
            "worker_replay_more",
            "history_fixtures",
            "fresh_cases",
            "history_cases",
            "worker_selection",
            "focused",
        )
    ]
    scripts.extend(
        Path(__file__).parents[2] / "skills/delegate/scripts" / (k + ".py")
        for k in ("runtime", "delegate", "telemetry", "routing")
    )
    save(
        out.with_suffix(".json"),
        dict(
            tasks={k: bind(f) for k, f in fixtures.items()},
            grading_scripts={s.name: h.digest(s.read_bytes()) for s in scripts},
            csv=h.digest(out.read_bytes()),
            model=previous.MODEL,
        ),
    )
    print(
        len(rows), "attempts,", sum(r["passed"] for r in rows), "verified completions"
    )


if __name__ == "__main__":
    os.umask(0o077)
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("-j", type=int, default=3)
    args = ap.parse_args()
    audit(args.base, args.out, args.j)
