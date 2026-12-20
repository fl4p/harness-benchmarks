"""Thirty tasks × five worker routes × three randomized blocks. Local checks by default."""

import argparse
from collections import Counter
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import secrets
import subprocess
import tempfile
import time
import sys

import paired_tasks
import paired_extra
import paired_tests
import run

ROUTES = [
    ("astra", "freehand"),
    ("astra", "pi"),
    ("astra", "codex"),
    ("ultra", "freehand"),
    ("ultra", "pi"),
]
SUITE = paired_tasks.CASES + paired_tests.CASES + paired_extra.CASES
CASES = {case["name"]: case for case in SUITE}
TIMEOUT = 180
COLS = "order repeat group task model client grade public hidden wall_s tools model_s first_s tool_sum_s requests first_input inputs cached cache_write output reasoning shell_commands error start_s end_s".split()


def plan(seed):
    rng = random.Random(seed)
    jobs = []
    for rep in range(1, 4):
        batch = [(name, model, client) for name in CASES for model, client in ROUTES]
        rng.shuffle(batch)
        for name, model, client in batch:
            jobs.append(
                dict(
                    order=len(jobs) + 1,
                    repeat=rep,
                    group=CASES[name]["group"],
                    task=name,
                    model=model,
                    client=client,
                )
            )
    return jobs


def assess(case, files):
    original = case["files"]
    if (
        not set(original) <= set(files)
        or files["test_public.py"] != original["test_public.py"]
    ):
        return dict(grade="invalid")
    if case["group"] == "diagnose" and any(files[k] != v for k, v in original.items()):
        return dict(grade="invalid")
    out = {}
    for label, check in [
        ("hidden", case["hidden"]),
        ("public", original["test_public.py"]),
    ]:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="worker-grade.") as tmp:
            d = Path(tmp).resolve()
            work = d / "work"
            work.mkdir()
            for k, v in files.items():
                (work / k).write_text(v)
            marker = secrets.token_hex(16)
            test = work / ("test_public.py" if label == "public" else "_heldout.py")
            test.write_text(check + "\nprint(" + repr(marker) + ")\n")
            profile = d / "policy.sb"
            profile.write_text(run.policy(d, grading=True, deps=work))
            try:
                cp = subprocess.run(
                    ["sandbox-exec", "-f", str(profile), run.PYTHON, "-B", test.name],
                    cwd=work,
                    env=dict(
                        PATH="/bin:/opt/homebrew/bin:/usr/bin",
                        TMPDIR=str(work) + "/",
                        HOME=str(work),
                    ),
                    capture_output=True,
                    timeout=8,
                )
                if cp.returncode == 0 and cp.stdout.rstrip().endswith(marker.encode()):
                    out[label] = "pass"
                elif cp.returncode == 1 and b"Traceback" in cp.stderr:
                    out[label] = "fail"
                else:
                    out[label] = "unverified"
            except subprocess.TimeoutExpired:
                out[label] = "timeout"
    if all(v == "pass" for v in out.values()):
        out["grade"] = "pass"
    elif "fail" in out.values():
        out["grade"] = "fail"
    else:
        out["grade"] = "unverified"
    return out


def calibrate(case):
    files = case["files"]
    bad = assess(case, files)
    good = assess(case, {**files, **case["gold"]})
    if (
        bad.get("hidden") != "fail"
        or good["grade"] != "pass"
        or bad.get("public") not in ("pass", "fail")
    ):
        raise RuntimeError(f"baseline mismatch {case['name']} {bad} {good}")
    if case["group"] == "tests" and bad["public"] != "fail":
        raise RuntimeError("expected visible test failure")
    if (
        assess(case, {})["grade"] != "invalid"
        or assess(case, {**files, "test_public.py": "pass"})["grade"] != "invalid"
    ):
        raise RuntimeError("accepted missing or altered test")


def preflight():
    if len(CASES) != 30 or Counter(c["group"] for c in SUITE) != dict.fromkeys(
        ("fix", "feature", "diagnose", "tests", "locate", "refactor"), 5
    ):
        raise RuntimeError("invalid task set")
    start = time.monotonic()
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(calibrate, SUITE))
    print(
        f"Validated {len(CASES)} starter and gold solutions in {time.monotonic() - start:.3f}s",
        flush=True,
    )


def submission(work):
    files = {}
    for path in work.iterdir():
        if path.name in (".tmp", "__pycache__", ".git"):
            continue
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 1000000:
            return {}
        if path.suffix == ".py" or path.name == "answer.json":
            files[path.name] = path.read_text()
    return files


def dispatch(root, job):
    record = dict(job, start_s=time.time(), grade="unverified")
    case = CASES[job["task"]]
    d = root / f"trial-{job['order']:03d}"
    stamp = time.monotonic()
    try:
        record.update(
            run.launch(
                d,
                job["task"],
                job["client"],
                None,
                job["model"],
                case=case,
                timeout=TIMEOUT,
            )
        )
        record.update(assess(case, submission(d / "work")))
    except Exception as e:
        record["error"] = type(e).__name__
        if isinstance(e, subprocess.TimeoutExpired):
            record["grade"] = "timeout"
        if (d / "result").is_file():
            record["wall_s"] = round(run.read(d / "result")[1], 3)
        else:
            record["wall_s"] = round(time.monotonic() - stamp, 3)
    record["end_s"] = time.time()
    save(d / "record.json", record)
    return record


def save(path, data):
    tmp = path.with_suffix(".pending")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def export(root):
    records = [run.read(path) for path in sorted(root.glob("trial-*/record.json"))]
    tmp = root / "results.new"
    with tmp.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=COLS)
        writer.writeheader()
        writer.writerows(records)
    tmp.replace(root / "results.csv")
    print(
        f"{len(records)} trials {dict(Counter(r['grade'] for r in records))}",
        flush=True,
    )
    return records


def manifest(args):
    src = [Path(__file__), Path(run.__file__), run.HERE / "meter.py"] + [
        run.HERE / (name + ".py")
        for name in ("paired_tasks", "paired_tests", "paired_extra")
    ]
    return dict(
        seed=args.seed,
        jobs=args.jobs,
        timeout=TIMEOUT,
        plan=plan(args.seed),
        hashes={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in src},
        fixtures=hashlib.sha256(json.dumps(SUITE, sort_keys=True).encode()).hexdigest(),
        versions={
            name: subprocess.check_output([name, "--version"], text=True).strip()
            for name in ("pi", "freehand", "codex", run.PYTHON)
        },
    )


def live(root, args):
    expected = manifest(args)
    m = root / "manifest.json"
    if args.resume:
        if run.read(m) != expected:
            raise RuntimeError("inconsistent experiment or changed source")
    else:
        save(m, expected)
    run.credentials()
    if not os.environ.get("FIREWORKS_API_KEY"):
        raise RuntimeError("FIREWORKS_API_KEY missing")
    jobs = []
    for job in expected["plan"]:
        d = root / f"trial-{job['order']:03d}"
        if (d / "record.json").exists():
            record = run.read(d / "record.json")
            if any(record[k] != v for k, v in job.items()):
                raise RuntimeError("trial does not match manifest")
            continue
        if d.exists():
            # Never rerun or silently drop a started attempt.
            (d / "pi/auth.json").unlink(missing_ok=True)
            save(d / "record.json", dict(job, grade="unverified", error="Interrupted"))
        else:
            jobs.append(job)
    with ThreadPoolExecutor(args.jobs) as pool:
        pending = [pool.submit(dispatch, root, job) for job in jobs]
        for future in as_completed(pending):
            result = future.result()
            print(json.dumps(result), flush=True)
    records = export(root)
    if len(records) != 450 or any(r["grade"] != "pass" for r in records):
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--jobs", type=int, default=12)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--status", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.status:
        export(args.status.resolve())
        return
    preflight()
    if not args.live:
        return
    root = (
        args.resume or Path(tempfile.mkdtemp(dir="/tmp", prefix="paired-workers."))
    ).resolve()
    print(root, flush=True)
    with (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        live(root, args)


if __name__ == "__main__":
    main()
