"""One real memory-enabled worker trial, without access to any evaluation tests."""

from pathlib import Path
import json
import subprocess
import tempfile
import time

import adaptive_features as features
import adaptive_memory as notes
from boundary_report import digest, read, require
import repair_effort as repair
import swebench_container_runtime as rt
import memory


def checked_stats(stats, route, effort):
    require(
        repair.route_ok(route, effort)
        and stats["reported_model"] == repair.REPORTED
        and stats["system_sha256"] == digest(rt.routing.ASSETS / "compact-both.md")
        and stats["requests"] == stats["metered"] > 0
        and stats["web_calls"] == 0
        and 0 <= stats["cached"] <= stats["input"]
        and 0 <= stats["reasoning"] <= stats["output"]
        and stats["estimated_usd"] is not None
        and stats["seconds"] > 0,
        "unverified worker or incomplete usage",
    )


def excerpt(root, task, i):
    folder = root / "selection" / task
    meta = read(folder.parent / "memory.json")
    r = meta["rows"][task]
    require(
        meta["code"] == digest(Path(notes.__file__))
        and meta["ranker"] == digest(Path(memory.__file__))
        and r["brief"] == digest(folder / "task.md")
        and notes.brief(i) == (folder / "task.md").read_text()
        and r["excerpt"] == digest(folder / "selection.md"),
        "changed selection",
    )
    path = folder / "selection.md"
    lang = i.get("lang", "django")
    require(
        r["ids"] == [n for n in r["candidates"] if n in notes.ALLOWED[lang]][:2]
        and path.read_text() == "\n\n".join(notes.NOTES[lang][n][1] for n in r["ids"]),
        "unreviewed note",
    )
    block = memory.reviewed(path) if r["ids"] else ""
    require(len(block.encode()) == r["bytes"], "memory length changed")
    return block, path, r


def native(folder, i, initial, effort, selection):
    with tempfile.TemporaryDirectory(
        dir="/private/tmp", prefix="adaptive-work-"
    ) as raw:
        work = Path(raw) / "project"
        features.checkout(work, i, initial)
        args = [
            features.DELEGATE,
            "worker",
            "--parent",
            "codex",
            "--benchmark",
            "--web",
            "offline",
            "--model",
            repair.MODEL,
            "--harness",
            "freehand",
            "--prompt",
            repair.PROMPT,
            "--effort",
            effort,
            "--task",
            folder / "prompt.txt",
            "--memory-mode",
            "hybrid",
        ]
        if selection:
            args.extend(["--memory", selection])
        p = subprocess.run(args, cwd=work, capture_output=True)
        (folder / "launcher.log").write_bytes(p.stderr)
        (folder / "answer.md").write_bytes(p.stdout)
        require(p.returncode == 0, "feature worker failed")
        info = [
            json.loads(line) for line in p.stderr.splitlines() if line.startswith(b"{")
        ]
        route, stats = info[0], info[-1]
        changed = subprocess.check_output(
            ["git", "-C", work, "diff", "--name-only", "HEAD"], text=True
        ).splitlines()
        extra = subprocess.check_output(
            ["git", "-C", work, "ls-files", "--others", "--exclude-standard"], text=True
        ).splitlines()
        invalid = bool(set(changed + extra) - set(i["editable"]))
        for file in i["editable"]:
            require(
                (work / file).is_file() and not (work / file).is_symlink(),
                "missing source",
            )
        patch = subprocess.check_output(
            ["git", "-C", work, "diff", "HEAD", "--", *i["editable"]]
        )
        return route, stats, patch, invalid


def container(folder, i, initial, effort, block):
    name = rt.make_container_name("adaptive")
    rt.start_trial_container(i["image"], name, base_commit=i["base_commit"])
    try:
        exec_cmd = ["podman", "exec", "-i", "-w", "/testbed", name, "git"]
        require(
            not subprocess.check_output(exec_cmd + ["status", "--porcelain"]),
            "unclean checkout",
        )
        if initial:
            subprocess.run(
                exec_cmd + ["apply", "--whitespace=nowarn", "-"],
                input=initial,
                check=True,
            )
        r = rt.routing
        policy = [(str(r.ASSETS / "defaults.yaml"), r.load(r.ASSETS / "defaults.yaml"))]
        user = Path.home() / ".config/delegate/delegation.yaml"
        if user.is_file():
            policy.append((str(user), r.load(user)))
        parent = dict(
            parent_harness="codex", parent_provider="codex", parent_model=None
        )
        overrides = dict(
            model=repair.MODEL,
            harness="freehand",
            effort=effort,
            prompt=repair.PROMPT,
            web="offline",
        )
        route = r.resolve("worker", parent, policy, overrides)
        require(repair.route_ok(route, effort), "unexpected route")
        conn = r.connection(route, parent, read(Path.home() / ".pi/agent/models.json"))
        task = (
            block
            + "\n\nImplement the scoped change and run a focused check. Report changed paths and verification. "
            "Use /bin/bash. Work inside /testbed. Use /tmp for scratch. No network, commits, delegation or access to secrets.\n\n"
            + (folder / "prompt.txt").read_text()
        ).strip()
        with tempfile.TemporaryDirectory(
            dir="/private/tmp", prefix="adaptive-client-"
        ) as path:
            host = Path(path)
            metrics = {}

            def invoke():
                return rt._run_with_container_setup(
                    route=route,
                    connection=conn,
                    host_cwd=host,
                    setup_fn=rt._make_container_setup(name, host, compaction=False),
                    task=task,
                    metrics=metrics,
                    timeout=repair.TIMEOUT,
                )

            try:
                answer, stats = rt.telemetry.execute(
                    invoke,
                    route,
                    "codex",
                    benchmark=True,
                    metrics=metrics,
                    memory_mode="hybrid",
                    memory_bytes=len(block.encode()),
                )
            finally:
                repair.write_json(folder / "usage.json", metrics)
            (folder / "answer.md").write_text(answer)
        patch, files, tests = rt.extract_container_patch(
            name, [], repair.swe.is_test_path
        )
        return route, stats, patch.encode(), tests
    finally:
        rt.stop_trial_container(name)


def launch(root, folder, task, i, stage, feedback="", initial=b""):
    block, path, record = excerpt(root, task, i)
    effort = "low" if stage == "low" else "high"
    folder.mkdir(parents=True, exist_ok=False)
    prompt = notes.brief(i) + ("\n\n" + feedback if feedback else "")
    (folder / "prompt.txt").write_text(prompt)
    started = time.time()
    if "lang" in i:
        route, stats, patch, invalid = native(
            folder, i, initial, effort, path if block else None
        )
    else:
        route, stats, patch, invalid = container(folder, i, initial, effort, block)
    elapsed = time.time() - started
    (folder / "model.patch").write_bytes(patch)
    result = dict(
        task=task,
        stage=stage,
        effort=effort,
        started=started,
        elapsed=elapsed,
        stats=stats,
        route={
            k: route[k]
            for k in ("model", "effort", "prompt", "provider", "harness", "web")
        },
        invalid=invalid,
        patch=digest(folder / "model.patch"),
        prompt=digest(folder / "prompt.txt"),
        memory=record,
    )
    repair.write_json(folder / "worker.json", result)
    checked_stats(stats, route, effort)
    return result
