"""Fresh factorial crossover. Reuse offline historical checkout, grading and metering."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import random
import time

from four_run import PREFIX, MODEL, start, grade, write, rt, swe, hs
import cross_wire as wire

ARMS = ("pi-pi", "pi-compact", "fh-pi", "fh-compact")
SEED = 20261218


def schedule(ids):
    rng = random.Random(SEED)
    for rep in range(1, 4):
        order = sorted(ids)
        rng.shuffle(order)
        for i in range(0, len(order), 4):
            arms = list(ARMS)
            rng.shuffle(arms)
            for shift in range(4):
                for j, task in enumerate(order[i : i + 4]):
                    yield [rep, task, arms[(j + shift) % 4]]


def audit(folder, arm, stats):
    rows = [
        json.loads(line) for line in (folder / "wire.jsonl").read_text().splitlines()
    ]
    expected = dict(
        system=wire.digest(wire.PROMPTS[arm.split("-")[1]]),
        tools=wire.digest(wire.encode(wire.TOOLS)),
        task=hs.digest(folder / "task.txt"),
    )
    if (
        not rows
        or len(rows) != stats["requests"]
        or rows[0]["messages"] != 2
        or any(r[k] != v for r in rows for k, v in expected.items())
    ):
        raise ValueError(f"Wire mismatch {folder}")
    return dict(**expected, first_request=rows[0]["request"])


def trial(key, inst, root):
    rep, task, arm = key
    folder = root / str(rep) / task / arm
    folder.mkdir(parents=True, exist_ok=False)
    brief = swe.PROMPT_CONTAINER_TMPL.format(
        repo=inst["repo"], instance_id=task, problem_statement=inst["problem_statement"]
    )
    if not rep:
        brief = "Run exactly one Bash tool call: pwd && python -V && git status --porcelain. Answer with the path and Python version. Make no changes."
    # FreeHand's text reader translates CRLF, while Pi keeps it.
    brief = brief.replace("\r\n", "\n").rstrip()
    text = PREFIX + brief
    (folder / "task.txt").write_text(text)
    name = rt.make_container_name("cross")
    harness, prompt = (
        ("pi-minimal", None) if arm.startswith("pi-") else ("freehand", "compact-both")
    )
    _, conn = rt.resolve_worker_route(
        harness=harness,
        prompt_name=prompt,
        model_spec="fireworks/deepseek-1214",
        effort="high",
    )
    print("start", key, name, flush=True)
    t0 = time.monotonic()
    try:
        start(name, inst, "four1218")
        with wire.relay(arm, text, folder, conn) as (local, errors):
            answer, route, stats, rc, error = rt.run_container_worker(
                container_name=name,
                harness=harness,
                prompt_name=prompt,
                brief=brief,
                timeout=900 if rep else 120,
                connection_override=local,
            )
        write(
            folder / "worker.json", dict(stats=stats, rc=rc, errors=errors, error=error)
        )
        (folder / "answer.md").write_text(answer or "")
        if (
            rc not in (0, 124)
            or (rc == 0 and (error or errors or stats.get("estimated_usd") is None))
            or stats.get("reported_model") != MODEL
        ):
            raise RuntimeError(f"{folder} {rc} {error} {errors}")
        evidence = audit(folder, arm, stats)
        patch, files, tests = rt.extract_container_patch(
            name, list(inst["test_files"]), swe.is_test_path
        )
        (folder / "model.patch").write_text(patch)
    finally:
        rt.stop_trial_container(name)
    status = "timeout" if rc == 124 else "completed"
    if not rep and (rc or files or not stats["tools"] or "/testbed" not in answer):
        raise ValueError(f"Smoke failed {arm}")
    row = dict(
        rep=rep,
        task=task,
        arm=arm,
        status=status,
        worker_s=round(time.monotonic() - t0, 3),
        files=files,
        tests_modified=tests,
        stats=stats,
        wire=evidence,
        patch_sha256=hs.digest(folder / "model.patch"),
    )
    if rep:
        outcome = grade(inst, patch, tests, status)
        write(folder / "grade.json", outcome)
        if outcome.get("infrastructure_error"):
            raise RuntimeError(f"Grader failed {folder}")
        row["passed"] = outcome["passed"]
    write(folder / "result.json", row)
    print("finish", key, status, row.get("passed"), stats["estimated_usd"], flush=True)


def manifest(plan):
    pi = Path(rt.delegate_runtime.PI).resolve()
    fh = Path(rt.delegate_runtime.FH).parent.parent / "lib"
    (agent,) = fh.glob("python*/site-packages/freehand/runtime/agent.py")
    paths = [
        pi,
        agent,
        Path(__file__),
        Path(wire.__file__),
        Path(__file__).with_name("four_run.py"),
        Path(rt.telemetry.__file__),
        Path(rt.delegate_runtime.__file__),
        rt.DELEGATE_SCRIPTS / "freehand_client.py",
    ]
    return dict(
        plan=plan,
        pi=json.loads((pi.parents[2] / "package.json").read_text())["version"],
        freehand=next(agent.parents[2].glob("freehand_ai-*.dist-info")).name,
        options=wire.OPTIONS,
        tools=wire.TOOLS,
        prompts={k: wire.digest(v) for k, v in wire.PROMPTS.items()},
        hashes=hs.fingerprints() | {p.name: hs.digest(p) for p in paths},
    )


def verified(folder, key):
    rep, task, arm = key
    row = json.loads((folder / "result.json").read_text())
    worker = json.loads((folder / "worker.json").read_text())
    stats = worker["stats"]
    rc = worker["rc"]
    if (
        [row["rep"], row["task"], row["arm"]] != key
        or stats != row["stats"]
        or rc not in (0, 124)
        or row["status"] != ("completed" if rc == 0 else "timeout")
        or stats.get("reported_model") != MODEL
        or (
            rc == 0
            and (worker["error"] or worker["errors"] or stats["estimated_usd"] is None)
        )
        or rt.telemetry.estimate(dict(provider="fireworks", model=MODEL), stats)
        != stats["estimated_usd"]
        or audit(folder, arm, stats) != row["wire"]
        or hs.digest(folder / "model.patch") != row["patch_sha256"]
    ):
        raise ValueError(f"Changed trial {folder}")
    if rep:
        g = json.loads((folder / "grade.json").read_text())
        if (
            g.get("infrastructure_error")
            or row["passed"] != g["passed"]
            or (
                row["passed"]
                and (
                    rc
                    or row["tests_modified"]
                    or not g["apply_ok"]
                    or g["empty_patch"]
                    or g["returncode"]
                    or g["f2p_passed"] != g["f2p_total"]
                    or g["p2p_passed"] != g["p2p_total"]
                )
            )
        ):
            raise ValueError(f"Grade mismatch {folder}")
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    rows = hs.load(swe.DEFAULT_PARQUET)
    plan = (
        [[0, sorted(rows)[0], arm] for arm in ARMS]
        if args.smoke
        else list(schedule(rows))
    )
    root = args.root.resolve()
    data = manifest(plan)
    path = root / "manifest.json"
    if path.exists() and json.loads(path.read_text()) != data:
        raise ValueError("Changed inputs")
    pending = []
    for rep, t, a in plan:
        folder = root / str(rep) / t / a
        if not folder.exists():
            pending.append([rep, t, a])
        else:
            if not path.exists():
                raise ValueError("Missing manifest")
            verified(folder, [rep, t, a])
    print(len(pending), "pending of", len(plan), flush=True)
    if not args.live:
        return
    root.mkdir(exist_ok=True, parents=True)
    if not path.exists():
        write(path, data)
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = [pool.submit(trial, k, rows[k[1]], root) for k in pending]
        try:
            for future in as_completed(futures):
                future.result()
        finally:
            for f in futures:
                f.cancel()


if __name__ == "__main__":
    main()
