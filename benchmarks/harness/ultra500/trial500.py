"""Matched offline trial with an independent grading checkout."""

from pool import hs, swe, four, ROOT
from route500 import SPEC, MODEL, BASE, rt, require_route, price
import native500
import time
import subprocess

ARMS = ("pi-minimal", "pi-stock", "freehand-compact-both", "dsh", "openhands")
SMOKE = "Run exactly one Bash tool call: pwd && python -V && git status --porcelain. Answer with the path and Python version. Make no changes."


def start(name, inst, arm):
    if arm != "pi-stock":
        return four.start(name, inst, "four1218")
    subprocess.run(
        [
            "podman",
            "run",
            "-d",
            "--rm",
            "--network=none",
            "--pull=never",
            "--cpus=2",
            "--memory=4g",
            "--name",
            name,
            "-v",
            "four1218:/opt/arms:ro",
            "-v",
            "ultra500-pi-1221:/opt/stock:ro",
            inst["image"],
            "sleep",
            "infinity",
        ],
        capture_output=True,
        check=True,
    )
    subprocess.run(
        [
            "podman",
            "exec",
            name,
            "/bin/bash",
            "-ec",
            rt.historical_checkout(inst["base_commit"])
            + "git config status.showUntrackedFiles all\ngit config status.renames false\n",
        ],
        check=True,
        capture_output=True,
    )


def trial(key, inst, folder, smoke=False):
    rep, task, arm = key
    if arm not in ARMS or inst["instance_id"] != task:
        raise ValueError(key)
    folder.mkdir(parents=True, exist_ok=False)
    brief = (
        SMOKE
        if smoke
        else swe.PROMPT_CONTAINER_TMPL.format(
            repo=inst["repo"],
            instance_id=task,
            problem_statement=inst["problem_statement"],
        )
    )
    (folder / "task.txt").write_text(four.PREFIX + brief)
    name = rt.make_container_name("ultra500")
    begin = time.monotonic()
    limit = 120 if smoke else 900
    try:
        start(name, inst, arm)
        if arm in ("pi-stock", "dsh", "openhands"):
            stats, rc, errors = native500.native(
                name, arm, four.PREFIX + brief, folder, limit
            )
        else:
            conf = swe.ARMS[arm]
            opts = dict(
                harness=conf["harness"],
                prompt_name=conf["prompt"],
                model_spec=SPEC,
                effort="high",
            )
            expected, conn = rt.resolve_worker_route(**opts)
            require_route(expected, conn)
            answer, route, stats, rc, error = rt.run_container_worker(
                container_name=name,
                brief=brief,
                timeout=limit,
                connection_override=conn,
                **opts,
            )
            require_route(route, conn)
            errors = [error] if error else []
            (folder / "answer.md").write_text(answer or "")
        stats.update(estimated_usd=price(stats), requested_model=MODEL)
        four.write(folder / "worker.json", dict(stats=stats, rc=rc, errors=errors))
        patch, files, tests = rt.extract_container_patch(
            name, list(inst["test_files"]), swe.is_test_path
        )
        (folder / "model.patch").write_text(patch)
    finally:
        rt.stop_trial_container(name)
    status = "completed"
    if stats.get("reported_model") not in (MODEL, BASE):
        status = "error"
    elif rc == 124 and not smoke:
        status = "timeout"
    elif (
        rc
        or errors
        or stats["estimated_usd"] is None
        or (smoke and (not stats.get("tools") or files))
    ):
        status = "error"
    result = dict(
        rep=rep,
        task=task,
        arm=arm,
        status=status,
        tests_modified=tests,
        files=files,
        worker_s=round(time.monotonic() - begin, 3),
        patch_sha256=hs.digest(folder / "model.patch"),
        stats=stats,
    )
    if not smoke and status != "error":
        grade = four.grade(inst, patch, tests, status)
        four.write(folder / "grade.json", grade)
        if grade.get("infrastructure_error"):
            result["status"] = "grade_error"
        result["passed"] = grade["passed"]
    four.write(folder / "result.json", result)
    print(
        key,
        result["status"],
        result.get("passed"),
        stats["estimated_usd"],
        stats.get("reported_model"),
        stats.get("tool_names"),
        str(errors)[:120],
        flush=True,
    )
    return result


if __name__ == "__main__":
    import sys
    from concurrent.futures import ThreadPoolExecutor

    x = next(iter(hs.load(swe.DEFAULT_PARQUET).values()))

    def smoke(arm):
        return trial((0, x["instance_id"], arm), x, ROOT / sys.argv[1] / arm, True)[
            "status"
        ]

    with ThreadPoolExecutor(2) as executor:
        statuses = list(executor.map(smoke, sys.argv[2:] or ARMS))
    if set(statuses) != {"completed"}:
        raise SystemExit(1)
