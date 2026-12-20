"""Reconcile each paired trial with the launch log and re-test frozen sources offline."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import os
from pathlib import Path

import brief_run as run
from brief_run import r, cases, tree, meter
from revision_audit import fingerprint


def check_calibration(f, meta):
    if not cases.identity(f).items() <= meta.items():
        raise ValueError("Calibration changed")
    for group in ("public", "hidden"):
        a = meta["starter_tests"][group]
        b = meta["reference_tests"][group]
        if (
            not a["failure"]
            or b["failure"]
            or a["count"] < (2 if group == "public" else 1)
            or (a["suite"], a["count"]) != (b["suite"], b["count"])
        ):
            raise ValueError("Uncalibrated suite")


def classify(f, files):
    changes = {
        p for p in f.starter.keys() | files.keys() if f.starter.get(p) != files.get(p)
    }
    permitted = {p for p in changes if p.startswith(f.prefix) and p.endswith(".py")}
    # Reconstruct even a scope violation on clean input for functional diagnostics.
    source = f.starter.copy()
    for path in permitted:
        if path in files:
            source[path] = files[path]
        else:
            del source[path]
    return source, bool(changes) and changes == permitted


def bind_result(out, identity, info, stats, event, finished):
    # The first experiment captured independent stdout ledgers before the runner
    # stored a digest alongside each completion. Do not synthesize missing hashes.
    if "trial" in info or "launch" in finished:
        if info.get("trial") != list(identity) or finished.get("launch") != r.h.digest(
            (out / "launch").read_bytes()
        ):
            raise ValueError(f"Trial identity mismatch {out}")
        return "digest"
    repo, key, rnd, arm = identity
    ledger = out.parents[3] / (repo + ".live")
    rows = [line.split() for line in ledger.read_text().splitlines()]
    metrics = [str(stats["seconds"]), str(stats["tools"])]
    matches = [row for row in rows if row[-2:] == metrics]
    if (
        matches != [[repo, key, str(rnd), arm, *metrics]]
        or not abs(event["at"] - event["elapsed"] - info["start"]) < 0.25
    ):
        raise ValueError(f"Trial timing or ledger mismatch {out}")
    return "ledger"


def grade(base, repo, key, rnd, arm, f, events):
    root = base / repo / key
    out = root / str(rnd) / arm
    meta = r.load(root / "calibration")
    check_calibration(f, meta)
    info = r.load(out / "launch")
    expected = dict(
        route=r.route("fh-low"),
        initial=meta["starter"],
        task=fingerprint(run.prompt(f, arm)),
        calibration=r.h.digest((root / "calibration").read_bytes()),
    )
    if not expected.items() <= info.items() or not (out / "answer").read_text().strip():
        raise ValueError(f"Launch mismatch {out}")
    stats = r.load(out / "stats")
    rid = stats["run_id"]
    meter.verify(stats, events[rid], "fh-low", None)
    finished = r.load(out / "finished")
    binding = bind_result(
        out, (repo, key, rnd, arm), info, stats, events[rid], finished
    )
    files = tree(out / "submission")
    digest = r.h.fingerprint(files)
    if (
        not dict(submission=digest, run=rid).items() <= finished.items()
        or files != tree(out / "work")
        or any(
            p.is_symlink() for d in ("submission", "work") for p in (out / d).rglob("*")
        )
    ):
        raise ValueError(f"Submission mismatch {out}")
    source, scope = classify(f, files)
    results = cases.run_checks(base, source, f.hidden, meta["reference_tests"])
    flags = {}
    for group, result in results.items():
        reference = meta["reference_tests"][group]
        if result["failure"] == "pytest collection or fixture setup/teardown":
            flags[group] = 0
            continue
        if (result["suite"], result["count"]) != (
            reference["suite"],
            reference["count"],
        ):
            raise ValueError(f"Unexpected collection {out}")
        flags[group] = int(result["failure"] is None)
    return dict(
        repo=repo,
        task=key,
        round=rnd,
        arm=arm,
        passed=int(scope and all(flags.values())),
        scope=int(scope),
        **flags,
        run=fingerprint(rid),
        binding=binding,
        submission=digest,
        prompt=info["task"],
        initial=info["initial"],
        calibration=info["calibration"],
        **{k: stats[k] for k in meter.COUNTERS},
    )


def audit(base, repo, jobs):
    events = r.telemetry.access(strict=True)
    fixtures = {k: cases.fixture(repo, k) for k in cases.specs(repo)}
    schedule = list(run.jobs(repo))
    with ThreadPoolExecutor(jobs) as pool:
        futures = [
            pool.submit(grade, base, repo, k, rnd, arm, fixtures[k], events)
            for k, rnd, arm in schedule
        ]
        rows = [f.result() for f in futures]
    expected = {base / repo / k / str(rnd) / arm / "launch" for k, rnd, arm in schedule}
    if expected != set((base / repo).glob("*/*/*/launch")):
        raise ValueError("Unexpected launch set")
    return rows


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("-j", type=int, default=6)
    args = ap.parse_args()
    base = args.base.resolve()
    rows = []
    for repo in run.REPOS:
        rows.extend(audit(base, repo, args.j))
        print("regraded", repo, flush=True)
    if len({v["run"] for v in rows}) != 180 or len(rows) != 180:
        raise ValueError("Missing or repeated launch")
    with args.out.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    sources = [
        *cases.ROOT.glob("brief_*.py"),
        *cases.ROOT.glob("brief_*.json"),
        *(
            Path(m.__file__)
            for m in (
                meter,
                r,
                r.h,
                r.previous,
                r.delegate,
                r.routing,
                r.runtime,
                r.telemetry,
                cases.repair,
            )
        ),
        *(
            cases.ROOT / n
            for n in (
                "revision_cases.py",
                "revision_split.py",
                "revision_audit.py",
                "worker_recovery.py",
            )
        ),
    ]
    r.save(
        args.out.with_suffix(".json"),
        dict(
            csv=r.h.digest(args.out.read_bytes()),
            scripts={p.name: r.h.digest(p.read_bytes()) for p in sources},
            model=r.previous.MODEL,
            effort="low",
            prompt="compact-both",
            extra=run.EXTRA,
            sample=len(rows),
            public_per_task=2,
            hidden={
                repo: {
                    k: r.load(base / repo / k / "calibration")["reference_tests"][
                        "hidden"
                    ]["count"]
                    for k in cases.specs(repo)
                }
                for repo in run.REPOS
            },
        ),
    )


if __name__ == "__main__":
    main()
