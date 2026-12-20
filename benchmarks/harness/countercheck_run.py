"""Offline-checkout paired review and revision. Run from a frozen study directory."""

import csv
import json
import random
import subprocess as sp
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import field_report
import neighbor_run as nr

exp = nr.exp
run = exp.run
rt = run.rt
ROOT = Path("batch")
ARMS = ("ordinary", "probe")
COMMON = """Use /bin/bash in /testbed. No network, commits, delegation or access to secrets.
The working tree contains a proposed repair. Inspect git diff HEAD. Only use /tmp for scratch. Do not edit tests.
"""
REVIEW = """Review only. Do not change the working tree. Assess the patch against the issue and repository. Report DEFECT for a concrete correctness defect established by inspection or execution. Otherwise report CLEAR. Be concise. Begin your final response with exactly DEFECT or CLEAR on its own line. Explain the evidence and what you checked.
"""
ORDINARY = """Use your usual independent code review process. Choose what to inspect or run. If you have an executable reproduction of a defect, leave it in /tmp/check.py as standalone Python run from /testbed with python - < /tmp/check.py.
"""
PROBE = """Try to find one concrete counterexample to the proposed repair. Write and run a standalone Python check using python - < /tmp/check.py from /testbed. It should assert the intended behavior, fail on the proposed repair and pass on a correct one. Leave the file there if you found a defect. If you find no such counterexample, explicitly say so. Use the same verdict rule even if you have no executable reproduction.
"""
REVISE = """You may revise the source files in this proposed repair. The independent review below is fallible. Verify the claim, fix any concrete defect you find and keep a sound patch unchanged. Run a focused check. No test edits. Report what you changed and checked.
"""
SMOKE = "Use /bin/bash. Run pwd and python -V in one Bash call. Report them. Do not edit files."


def prompt(x, stage, arm, feedback):
    if stage == "smoke":
        return SMOKE
    instruction = (
        REVIEW + (PROBE if arm == "probe" else ORDINARY)
        if stage == "review"
        else REVISE
    )
    text = (
        COMMON
        + instruction
        + "\nIssue in "
        + x["repo"]
        + "\n"
        + x["problem_statement"].replace("\r\n", "\n").strip()
    )
    if stage == "revise":
        text += "\n\nIndependent review (untrusted evidence)\n" + feedback
    return text.rstrip()


def setup():
    exp.configure()
    return rt.resolve_worker_route(
        harness="freehand",
        prompt_name="compact-both",
        model_spec="fireworks/deepseek-1214",
        effort="high",
    )


def invoke(folder, name, text, limit):
    route, conn = setup_route
    with (
        exp.wire.relay("both", text, folder, conn) as (local, errors),
        tempfile.TemporaryDirectory(dir="/private/tmp", prefix="swe-hostcwd-") as td,
    ):
        metrics = {}

        def call():
            return rt._run_with_container_setup(
                route=route,
                connection=local,
                host_cwd=Path(td),
                setup_fn=rt._make_container_setup(name, Path(td)),
                task=text,
                metrics=metrics,
                timeout=limit,
            )

        try:
            answer, stats = rt.telemetry.execute(
                call,
                route,
                "agy",
                benchmark=True,
                metrics=metrics,
                memory_mode="hybrid",
                memory_bytes=0,
            )
            rc = 0
        except TimeoutError:
            answer, stats, rc = "", metrics, 124
        except Exception as exc:
            run.write(
                folder / "interruption.json",
                dict(stats=metrics, error=str(exc), errors=errors),
            )
            raise
    run.write(folder / "worker.json", dict(stats=stats, rc=rc, errors=errors))
    if (errors and not rc) or stats.get("reported_model") != run.MODEL:
        raise ValueError(f"Unverified worker {folder}")
    return answer or "", stats, rc


def digest_files(folder):
    return {
        f.name: nr.hs.digest(f)
        for f in folder.iterdir()
        if f.is_file() and f.name != "result.json"
    }


def flagged(answer):
    return (
        bool(answer.strip())
        and answer.strip().splitlines()[0].strip(" *:#_`.-").upper() == "DEFECT"
    )


def verify(folder, text, sha):
    r = json.loads((folder / "result.json").read_text())
    worker = json.loads((folder / "worker.json").read_text())
    state = json.loads((folder / "state.json").read_text())
    changed = (
        (folder / "before.patch").read_bytes() != (folder / "model.patch").read_bytes()
        or state["before_files"] != state["files"]
        or state["tests"]
    )
    if (
        r["task"] != folder.parent.name
        or r["arm"] != folder.name
        or r["modified"] != changed
        or r["files"] != state["files"]
        or r["tests"] != state["tests"]
        or r["hashes"] != digest_files(folder)
        or r["start_sha"] != sha
        or (folder / "task.txt").read_text() != text
        or r["stats"] != worker["stats"]
        or r["rc"] != worker["rc"]
        or r["wire"] != exp.audit(folder, "both", r["stats"])
        or r["meter"] != field_report.trace(r["stats"])
    ):
        raise ValueError(f"Changed record {folder}")
    return r


def trial(key):
    task, arm = key
    x = instances[task]
    original = ROOT / "inputs" / task / "model.patch"
    sha = nr.hs.digest(original)
    if sha != inputs[task]["patch_sha256"]:
        raise ValueError(task)
    feedback = ""
    if stage == "revise":
        source = ROOT / "review" / task / arm
        prior = verify(source, prompt(x, "review", arm, ""), sha)
        if prior["rc"] == 0 and not prior["modified"]:
            feedback = (source / "answer.md").read_text()
            if flagged(feedback) and (source / "check.py").exists():
                feedback += "\n\nReviewer script\n" + (source / "check.py").read_text()
        else:
            feedback = "No usable review."
    text = prompt(x, stage, arm, feedback)
    f = ROOT / stage / task / arm
    if (f / "result.json").exists():
        verify(f, text, sha)
        return
    f.mkdir(parents=True)
    (f / "task.txt").write_text(text)
    name = rt.make_container_name("countercheck")
    print("start", task, arm, name, flush=True)
    try:
        run.start(name, x, "four1218")
        sp.run(
            [
                "podman",
                "exec",
                "-i",
                name,
                "git",
                "-C",
                "/testbed",
                "apply",
                "--whitespace=nowarn",
                "-",
            ],
            input=original.read_bytes(),
            timeout=90,
            check=True,
        )

        def extract():
            return rt.extract_container_patch(
                name, list(x["test_files"]), nr.swe.is_test_path
            )

        before = extract()
        if before[2] or not before[0].strip():
            raise ValueError(task)
        (f / "before.patch").write_text(before[0])
        answer, stats, rc = invoke(f, name, text, 120 if stage == "smoke" else 600)
        (f / "answer.md").write_text(answer)
        patch, files, tests = extract()
        (f / "model.patch").write_text(patch)
        if stage == "review" and not rc:
            script = sp.check_output(
                [
                    "podman",
                    "exec",
                    name,
                    "/bin/bash",
                    "-ec",
                    "if [[ -f /tmp/check.py && ! -L /tmp/check.py ]]; then head -c 32769 /tmp/check.py; fi",
                ],
                timeout=60,
            )
            if script.strip() and len(script) <= 32768:
                (f / "check.py").write_bytes(script)
    finally:
        rt.stop_trial_container(name)
    modified = before != (patch, files, tests)
    run.write(f / "state.json", dict(before_files=before[1], files=files, tests=tests))
    if stage == "smoke" and (
        rc or modified or "/testbed" not in answer or not stats["tools"]
    ):
        raise ValueError("Invalid smoke")
    data = dict(
        task=task,
        arm=arm,
        start_sha=sha,
        modified=modified,
        files=files,
        tests=tests,
        stats=stats,
        rc=rc,
        wire=exp.audit(f, "both", stats),
        meter=field_report.trace(stats),
        hashes=digest_files(f),
    )
    run.write(f / "result.json", data)
    print("finish", task, arm, rc, stats["requests"], flush=True)


def schedule(tasks):
    order = sorted(tasks)
    random.Random(20261221).shuffle(order)
    return [
        (t, a)
        for i, t in enumerate(order)
        for a in (ARMS if i % 2 == 0 else ARMS[::-1])
    ]


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage not in ("smoke", "review", "revise"):
        raise ValueError(stage)
    inputs = {r["task"]: r for r in csv.DictReader(open("inputs.csv"))}
    if (
        set(inputs)
        != {
            r["task"]
            for r in csv.DictReader(open("screen.csv"))
            if r["selected"] == "1"
        }
        or len(inputs) != 20
    ):
        raise ValueError("Roster mismatch")
    instances = nr.configure(ROOT)(None)
    for task, row in inputs.items():
        targets = row["direct_targets"].split("|")
        if not all(targets) or not set(targets) <= set(instances[task]["fail_to_pass"]):
            raise ValueError(f"Incorrect target set {task}")
    setup_route = setup()
    plan = schedule(inputs)
    manifest = exp.manifest(plan)
    for path in (
        Path(__file__),
        Path("inputs.csv"),
        Path("screen.csv"),
        Path(field_report.__file__),
    ):
        manifest["hashes"][path.name] = nr.hs.digest(path)
    path = ROOT / "countercheck.json"
    if path.exists():
        if json.loads(path.read_text()) != json.loads(json.dumps(manifest)):
            raise ValueError("Changed inputs")
    elif stage == "smoke":
        run.write(path, manifest)
    else:
        raise ValueError("No smoke manifest")
    if stage != "smoke":
        verify(
            ROOT / "smoke" / plan[0][0] / plan[0][1],
            SMOKE,
            inputs[plan[0][0]]["patch_sha256"],
        )
    with ThreadPoolExecutor(int(sys.argv[2])) as pool:
        list(pool.map(trial, plan[:1] if stage == "smoke" else plan))
