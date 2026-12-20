"""Offline SWE-bench Verified history replay using pinned local ARM64 runtimes."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

import historical_results
import swebench_container_runtime as runtime

CATALOG = Path(__file__).with_name("historical_repairs.json")
READY = "__HISTORY_CHECKOUT__"
MARKER = "__HISTORY_TESTS__"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprints():
    return {
        p.name: digest(p)
        for p in (
            CATALOG,
            Path(__file__),
            Path(historical_results.__file__),
            Path(runtime.__file__),
            CATALOG.with_name("swebench_bench.py"),
        )
    }


def load(parquet):
    import swebench_bench as swe

    catalog = json.loads(CATALOG.read_text())
    if digest(parquet) != catalog["parquet_sha256"]:
        raise ValueError("Wrong SWE-bench Verified dataset fingerprint")
    ids = [row["id"] for row in catalog["tasks"]]
    if len(set(ids)) != 36 or len(ids) != 36 or set(ids).intersection(swe.ALL_9):
        raise ValueError("Expected 36 distinct new historical repairs")
    rows = swe.load_instances(parquet, ids)
    instances = {}
    for entry in catalog["tasks"]:
        iid = entry["id"]
        inst = rows[iid]
        if inst["base_commit"] != entry["base_commit"]:
            raise ValueError(f"{iid}: wrong source commit")
        f, p = inst["fail_to_pass"], inst["pass_to_pass"]
        if (
            not f
            or not p
            or len(set(f + p)) != len(f + p)
            or not inst["patch"]
            or not inst["test_patch"]
        ):
            raise ValueError(f"{iid}: incomplete or overlapping test groups")
        image = catalog["runtimes"][entry["runtime"]]["image_id"]
        if not re.fullmatch("[0-9a-f]{64}", image):
            raise ValueError(f"{iid}: expected immutable image ID")
        inst.update(
            image=image,
            historical=True,
            test_command=command(inst),
            image_reference=catalog["runtimes"][entry["runtime"]]["reference"],
        )
        instances[iid] = inst
    return instances


def command(inst):
    import swebench_bench as swe

    paths = inst["test_files"]
    if not paths or any(
        not re.fullmatch(r"[a-zA-Z0-9_./+-]+", p)
        or p.startswith(("-", "/"))
        or ".." in Path(p).parts
        for p in paths
    ):
        raise ValueError("Unsupported test path")
    cmd = swe.build_test_command(inst["repo"], paths)
    if cmd.endswith(" "):
        raise ValueError("Empty test selection")
    return cmd


def execute(inst, patch, timeout):
    """Apply source and held-out regression patches in a separate offline checkout."""

    def apply(data):
        if not data:
            return ""
        payload = base64.b64encode(data.encode()).decode()
        return f"printf %s '{payload}' | base64 -d | git apply --whitespace=nowarn -\n"

    name = runtime.make_container_name("history-grade")
    script = (
        "set -eo pipefail\nexec 2>&1\nexport PYTHONUNBUFFERED=1\n"
        + runtime.historical_checkout(inst["base_commit"])
        + f"echo {READY}\n"
        + apply(patch)
        + apply(inst["test_patch"])
        + f"echo {MARKER}\n"
        + inst["test_command"]
        + "\n"
    )
    try:
        proc = subprocess.run(
            [
                "podman",
                "run",
                "-i",
                "--rm",
                "--pull=never",
                "--network=none",
                "--name",
                name,
                "--entrypoint",
                "/bin/bash",
                inst["image"],
                "-l",
                "-s",
            ],
            input=script,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        runtime.stop_trial_container(name)
        return 124, "Grading timed out"
    return proc.returncode, proc.stdout


def grade(inst, patch, timeout):
    start = time.monotonic()
    rc, output = execute(inst, patch, timeout)
    _, ready, after_checkout = output.partition(READY + "\n")
    _, marker, tests = after_checkout.partition(MARKER + "\n")
    seen = historical_results.parse(inst["repo"], tests)
    f, p = inst["fail_to_pass"], inst["pass_to_pass"]
    missing_f = [t for t in f if seen.get(t) != "pass"]
    missing_p = [t for t in p if seen.get(t) != "pass"]
    failed = sum(seen.get(t) in ("fail", "error") for t in f)
    preserved = bool(marker and f and p and not missing_p)
    return dict(
        passed=preserved and rc == 0 and not missing_f and bool(patch.strip()),
        base_ok=preserved and rc == 1 and failed == len(f) and not patch.strip(),
        empty_patch=not patch.strip(),
        apply_ok=bool(marker),
        infrastructure_error=not ready or rc in (124, 125, 126, 127, 137),
        f2p_passed=len(f) - len(missing_f),
        f2p_failed=failed,
        f2p_total=len(f),
        p2p_passed=len(p) - len(missing_p),
        p2p_total=len(p),
        missing_f2p=missing_f,
        missing_p2p=missing_p[:10],
        returncode=rc,
        grade_seconds=round(time.monotonic() - start, 3),
        output_tail=output[-4000:],
    )


def calibrate(instances, out, jobs, timeout):
    """Replay both controls per repair. Never reuse results from an earlier attempt."""
    start = time.monotonic()
    out.mkdir(parents=True, exist_ok=False)
    hashes = fingerprints()

    def replay(inst):
        base = grade(inst, "", timeout)
        gold = grade(inst, inst["patch"], timeout)
        ok = base["base_ok"] and gold["passed"]
        iid = inst["instance_id"]
        if not ok:
            (out / f"{iid}.json").write_text(
                json.dumps(dict(base=base, gold=gold), indent=2)
            )
        print(iid, "ok" if ok else "FAILED", flush=True)
        return dict(
            instance_id=iid,
            f2p=base["f2p_total"],
            p2p=base["p2p_total"],
            base_rc=base["returncode"],
            base_failed=base["f2p_failed"],
            base_preserved=base["p2p_passed"],
            gold_rc=gold["returncode"],
            gold_passed=gold["f2p_passed"],
            gold_preserved=gold["p2p_passed"],
            base_s=base["grade_seconds"],
            gold_s=gold["grade_seconds"],
            verified=ok,
        )

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(replay, instances.values()))
    if hashes != fingerprints():
        raise RuntimeError("Historical inputs changed during replay")
    with (out / "calibration.csv").open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report = dict(
        jobs=jobs,
        seconds=round(time.monotonic() - start, 3),
        sha256=hashes,
        csv_sha256=digest(out / "calibration.csv"),
        verified=sum(r["verified"] for r in rows),
    )
    (out / "calibration.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return int(report["verified"] != len(rows))
