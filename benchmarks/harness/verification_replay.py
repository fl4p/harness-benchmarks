"""Blind replay of generated and existing tests. Reference diagnostics require a frozen run."""

from __future__ import annotations

import argparse
import ast
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import subprocess
import time

import historical_suite as hs
import repair_public as public
from repair_effort import write_json
from repair_effort_report import DATA, read, require, validate_usage
import swebench_bench as swe
import verification_run as launch

STAGES = ("low", "high")
INVALID = "__UNSUPPORTED_SCRIPT_EXIT__"


RUNNER = hs.digest(Path(__file__))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def script_ok(source):
    if not source.strip() or len(source) > 100000:
        return False
    try:
        tree = ast.parse(source)
        compile(tree, "<check>", "exec")
        return bool(tree.body)
    except (ValueError, SyntaxError, RecursionError):
        return False


def execute(inst, patch, source):
    """Transport untrusted bytes via base64. Only the ephemeral offline guest executes them."""
    if not script_ok(source):
        return dict(state="invalid", seconds=0, tail="missing or invalid Python")
    payload = base64.b64encode(source).decode()
    wrapper = f"""
try:
    exec(compile(__import__('base64').b64decode('{payload}'), '<stdin>', 'exec'), globals())
except SystemExit as exc:
    if exc.code == 1:
        raise
    if exc.code not in (0, None):
        raise SystemExit('{INVALID}')
"""
    start = time.monotonic()
    try:
        r = public.run(inst, patch.decode(), wrapper)
    except subprocess.TimeoutExpired:
        return dict(
            state="timeout", seconds=round(time.monotonic() - start, 3), tail=""
        )
    require(not r.get("rejected"), "previously authenticated patch failed to apply")
    return dict(
        state="green"
        if r["passed"]
        else ("invalid" if r["tail"].rstrip().endswith(INVALID) else "red"),
        seconds=r["seconds"],
        tail=r["tail"],
    )


def repeat(inst, patch, source):
    first = execute(inst, patch, source)
    if first["state"] not in ("red", "green"):
        return first
    other = execute(inst, patch, source)
    return first | dict(
        state=first["state"] if first["state"] == other["state"] else "unstable",
        repeated=other["state"],
        repeat_s=other["seconds"],
    )


def verdict(base, candidate):
    if base != "red":
        return "unknown"
    return {"red": "flag", "green": "clear"}.get(candidate, "unknown")


def check_job(root, inst, stage, patch, meta):
    folder = root / inst["instance_id"] / stage
    result = read(folder / "result.json")
    worker = read(folder / "worker.json")
    test = stage == "test"
    require(
        worker["route"] == meta["routes"][0 if test else 1]
        and worker["stats"]["reported_model"] == launch.REPORTED
        and not worker["error"]
        and result["status"] == "completed",
        "incomplete launch or unexpected route",
    )
    validate_usage(worker["stats"])
    for key, file in [
        ("prompt", "prompt.txt"),
        ("script", "check.py"),
        ("answer", "answer.md"),
        ("worker", "worker.json"),
    ]:
        require(result[key] == hs.digest(folder / file), f"{folder} changed {file}")
    require(
        result["task"] == inst["instance_id"]
        and result["stage"] == stage
        and result["patch"] == digest(patch)
        and (folder / "prompt.txt").read_bytes() == launch.brief(inst, test).encode(),
        "changed assignment",
    )
    expected = (
        "unknown"
        if test or not result["unchanged"]
        else launch.decision((folder / "answer.md").read_text())
    )
    require(result["decision"] == expected, "changed verdict")
    return result


def sources(root, inst, kind, meta):
    task = inst["instance_id"]
    if kind == "public":
        b = public.probe_path(task).read_bytes()
        require(
            digest(b) == read(DATA.with_suffix(".json"))["controls"][task]["sha256"],
            "changed public example",
        )
        return b
    m = check_job(root, inst, "test", b"", meta)
    return (root / task / "test/check.py").read_bytes() if m["unchanged"] else b""


def test_replay(root, inst, patches, kind, meta):
    task = inst["instance_id"]
    (root / task).mkdir(exist_ok=True)
    path = root / task / (kind + ".json")
    source = sources(root, inst, kind, meta)
    binding = dict(
        script=digest(source),
        runner=RUNNER,
        executor=hs.digest(Path(public.__file__)),
        patches={s: digest(patches[task, s]) for s in STAGES},
    )
    if path.exists():
        require(read(path)["binding"] == binding, f"stale replay {path}")
        return
    base = repeat(inst, b"", source)
    results = {}
    for s in STAGES:
        trial = repeat(inst, patches[task, s], source)
        results[s] = trial | dict(decision=verdict(base["state"], trial["state"]))
    require(RUNNER == hs.digest(Path(__file__)), "replay changed while running")
    write_json(path, dict(binding=binding, base=base, results=results))
    print(task, kind, base["state"], flush=True)


def freeze(root, rows, patches, meta):
    files = {}
    for task, inst in rows.items():
        for stage in ("test", *STAGES):
            check_job(root, inst, stage, patches.get((task, stage), b""), meta)
            path = root / task / stage / "result.json"
            files[str(path.relative_to(root))] = hs.digest(path)
        for kind in ("public", "generated"):
            path = root / task / (kind + ".json")
            require(path.exists(), "missing replay")
            test_replay(root, inst, patches, kind, meta)
            record = read(path)
            for r in record["results"].values():
                require(
                    r["decision"] == verdict(record["base"]["state"], r["state"]),
                    "changed replay verdict",
                )
            files[str(path.relative_to(root))] = hs.digest(path)
    frozen = dict(experiment=hs.digest(root / "experiment.json"), files=files)
    path = root / "frozen.json"
    if path.exists():
        require(read(path) == frozen, "changed decisions")
    else:
        write_json(path, frozen)


def diagnostics(root, inst, patches, meta):
    task = inst["instance_id"]
    gold = inst["patch"].encode()
    report = {}
    for arm in ("generated", *STAGES):
        if arm == "generated":
            source = sources(root, inst, arm, meta)
        else:
            folder = root / task / arm
            if read(folder / "result.json")["decision"] != "flag":
                continue
            source = (folder / "check.py").read_bytes()
        fixed = repeat(inst, gold, source)
        report[arm] = dict(reference=fixed)
        if arm != "generated":
            report[arm]["candidate"] = repeat(inst, patches[task, arm], source)
    write_json(
        root / task / "diagnostics.json",
        dict(frozen=hs.digest(root / "frozen.json"), checks=report),
    )
    print(task, "diagnostics", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "phase", choices=["public", "generated", "freeze", "diagnostics"]
    )
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Wait for individual generated scripts as launches finish",
    )
    args = parser.parse_args()
    root = args.root
    rows, patches = launch.material(args.source)
    meta = read(root / "experiment.json")
    require(meta == launch.manifest(rows), "launch inputs changed")
    if args.phase == "freeze":
        freeze(root, rows, patches, meta)
        return
    if args.phase == "diagnostics":
        require(
            (root / "frozen.json").is_file(), "freeze before seeing reference results"
        )
        freeze(root, rows, patches, meta)
        full = hs.load(swe.DEFAULT_PARQUET)
        with ThreadPoolExecutor(args.jobs) as pool:
            list(pool.map(lambda x: diagnostics(root, x, patches, meta), full.values()))
        return

    def one(task):
        if args.phase == "generated" and args.watch:
            deadline = time.monotonic() + 2 * launch.TIMEOUT
            while not (root / task / "test/result.json").exists():
                require(time.monotonic() < deadline, "generation stalled for " + task)
                time.sleep(3)
        test_replay(root, rows[task], patches, args.phase, meta)

    with ThreadPoolExecutor(args.jobs) as pool:
        tasks = [t for t, s in meta["schedule"] if s == "test"]
        list(pool.map(one, tasks))


if __name__ == "__main__":
    main()
