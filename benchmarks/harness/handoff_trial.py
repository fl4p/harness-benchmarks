"""Blocked, paired solo/manual/automatic handoff trial on 30 offline assignments."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import subprocess as sp
import time

import paired
from handoff_clients import decision
from handoff_stats import ARMS, CLIENTS, summarize
from parent_fork import git
from parent_history import telemetry
from parent_replay import write_csv


LAUNCHER = Path.home() / ".local/bin/delegate"
SEED = 20261220
RULES = (
    "Use Python standard library. Run python3 -B test_public.py. Keep tests unchanged. "
    "Only edit the requested code or diagnostic answer. Use Bash with pipefail. Offline, no commits."
)
# Provider-safe, reviewed project conventions shared by both worker treatments.
NOTES = [
    dict(
        keywords="timestamp offset UTC timezone date",
        excerpt="Check boundary cases without depending on the machine's local timezone.",
    ),
    dict(
        keywords="iterator iterable generator stream chunks",
        excerpt="Exercise one-shot inputs when the contract allows them.",
    ),
    dict(
        keywords="integer cents precision",
        excerpt="Check whether arithmetic needs to preserve large integer values.",
    ),
    dict(
        keywords="investigate culprit incident",
        excerpt="For diagnostics inspect the first incorrect operation. Preserve all original source files.",
    ),
    dict(
        keywords="mapping dictionary mutable sequence",
        excerpt="Check whether the caller can observe changes to their input objects.",
    ),
]
FORMAT = 'Return only JSON {"files":{"filename":"entire new file text"}} with changed files only. Do not edit tests. An answer.json value is a string containing JSON.'


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def transcript(case):
    return (
        "Offline Python assignment. Standard library only. Keep tests unchanged. No tools. Respond with JSON only. A supervisor applies edits and runs tests.\n"
        + json.dumps(dict(task=case["prompt"], files=case["files"]), sort_keys=True)
        + "\n"
    )


def design():
    rng = random.Random(SEED)
    by_group = {}
    for c in paired.SUITE:
        by_group.setdefault(c["group"], []).append(c["name"])
    jobs = []
    orders = list(itertools.permutations(ARMS)) * 5
    rng.shuffle(orders)
    for i, names in enumerate(by_group.values()):
        rng.shuffle(names)
        for j, name in enumerate(names):
            jobs.append((name, CLIENTS[(i + j) % 3], orders.pop()))
    rng.shuffle(jobs)
    return jobs


def scope(c):
    return c["prompt"] + "\n" + RULES


def setup(work, c):
    work.mkdir(parents=True)
    git(work, "init", "-q", "--template=")
    for name, text in c["files"].items():
        (work / name).write_text(text)
    git(work, "add", "-f", ".")
    git(
        work,
        "-c",
        "user.name=Trial",
        "-c",
        "user.email=trial@localhost",
        "commit",
        "-qm",
        "fixture",
    )
    return git(work, "write-tree").decode().strip()


def local_memory(work, task):
    cmd = [LAUNCHER, "memory", "worker", "--task", str(task)]
    data = json.loads(sp.check_output(cmd, cwd=work))
    if data["issues"] or data["searched"] or data["candidates"]:
        raise ValueError(
            "Unexpected local notes in disposable project. Inspect manually."
        )
    return data


def prepare(root):
    paired.preflight()
    root.mkdir(mode=0o700)
    for name, client, order in design():
        c = paired.CASES[name]
        for arm in ARMS:
            d = root / name / arm
            work = d / "work"
            tree = setup(work, c)
            (d / "initial").write_text(scope(c))
            if arm != "solo":
                local_memory(work, d / "initial")
                catalog = dict(
                    root=str(work), role="worker", provider="fireworks", notes=NOTES
                )
                (d / "approved.json").write_text(json.dumps(catalog))
            (d / "tree").write_text(tree)
    (root / "plan.json").write_text(json.dumps(plan()))
    print("All 60 local shortlists empty. Reviewed catalogs only.", flush=True)


def plan():
    return dict(
        order=design(),
        fixtures=digest(paired.SUITE),
        notes=digest(NOTES),
        rules=RULES,
        launcher=digest(
            [
                (LAUNCHER.resolve().parent / (k + ".py")).read_text()
                for k in ("delegate", "memory", "runtime", "routing", "telemetry")
            ]
        ),
        runner=digest(
            [
                Path(__file__).with_name(k + ".py").read_text()
                for k in (
                    "handoff_trial",
                    "handoff_clients",
                    "paired",
                    "run",
                    "price",
                    "parent_fork",
                    "parent_history",
                )
            ]
        ),
    )


def decode(answer):
    try:
        text = answer.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].removesuffix("```")
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except (ValueError, IndexError):
        return {}


def apply(case, base, obj):
    files = obj.get("files")
    if not isinstance(files, dict):
        return None
    allowed = set(case["files"]) - {"test_public.py"} | set(case["gold"])
    if not set(files) <= allowed or any(not isinstance(s, str) for s in files.values()):
        return None
    return dict(base, **files)


def check(case, files):
    if not files or not set(files) <= set(case["files"]) | set(case["gold"]):
        return dict(grade="invalid")
    return paired.assess(case, files)


def launch(d, brief, arm, chosen):
    work = d / "work"
    path = d / "brief"
    path.write_text(brief)
    local_memory(work, path)
    cmd = [
        LAUNCHER,
        "worker",
        "--parent",
        "codex",
        "--task",
        str(path),
        "--benchmark",
        "--web",
        "offline",
        "--memory-mode",
        "hybrid",
        "--compact",
        "--timeout",
        "210",
    ]
    if arm == "auto":
        cmd += ["--auto-memory", str(d / "approved.json")]
    elif chosen:
        (d / "memory").write_text("\n\n".join(NOTES[i]["excerpt"] for i in chosen))
        cmd += ["--memory", str(d / "memory")]
    # The completion of this process is the notification. No model polls the worker.
    cp = sp.run(cmd, cwd=work, text=True, capture_output=True)
    (d / "worker.log").write_text(cp.stderr)
    status = [
        json.loads(line) for line in cp.stderr.splitlines() if line.startswith("{")
    ]
    route, receipt = status[0], status[-1]
    if (
        cp.returncode
        or receipt.get("metered") != receipt.get("requests")
        or receipt.get("estimated_usd") is None
    ):
        raise RuntimeError("Incomplete worker")
    if (
        route["model"] != "accounts/fireworks/models/deepseek-v4p1-flash-1214"
        or route["provider"] != "fireworks"
        or route["harness"] != "freehand"
        or route["effort"] != "high"
    ):
        raise RuntimeError("Unexpected worker route")
    record = telemetry()[receipt["run_id"]]
    if (
        not record["benchmark"]
        or record["status"] != "completed"
        or record["prompt"] != "compact-both"
        or record["web"] != "offline"
    ):
        raise ValueError("Unexpected launch receipt")
    return record, route.get("approved_indices", chosen), paired.submission(work)


def attempt(root, name, client, arm, position):
    c = paired.CASES[name]
    d = root / name / arm
    prefix = transcript(c)
    calls = []
    row = dict(
        task=name,
        group=c["group"],
        client=client,
        arm=arm,
        position=position,
        grade="unverified",
        tree=(d / "tree").read_text(),
        prefix=digest(prefix),
        parent_usd="",
        child_usd="",
        parent_tokens="",
        child_tokens="",
        parent_calls="",
        error="",
    )

    def ask(suffix, phase):
        answer, usage = decision(client, prefix + suffix)
        calls.append(dict(phase=phase, **usage))
        (d / (phase + ".json")).write_text(json.dumps(dict(answer=answer, usage=usage)))
        return decode(answer)

    start = time.monotonic()
    try:
        if arm != "solo" and json.loads((d / "approved.json").read_text()) != dict(
            root=str(d / "work"), role="worker", provider="fireworks", notes=NOTES
        ):
            raise ValueError("Catalog changed")
        if (
            paired.submission(d / "work") != c["files"]
            or git(d / "work", "write-tree").decode().strip() != row["tree"]
        ):
            raise ValueError("Dirty starter")
        if arm == "solo":
            candidate = apply(
                c, c["files"], ask("Implement the task. " + FORMAT, "draft")
            )
            row.update(child_tokens=0, child_usd="0", child_calls=0, memory_count=0)
        else:
            brief = scope(c)
            chosen = []
            if arm == "manual":
                reply = ask(
                    'Prepare a worker handoff. The exact task and constraints are already attached. Supply a short focus or verification tip and select 0-2 relevant approved note indices (zero based). Return {"tip":"...","indices":[0]}. Notes: '
                    + json.dumps(NOTES),
                    "prepare",
                )
                chosen = reply.get("indices", [])
                if (
                    not isinstance(chosen, list)
                    or len(chosen) > 2
                    or any(
                        type(i) is not int or not 0 <= i < len(NOTES) for i in chosen
                    )
                ):
                    raise ValueError("Invalid selection")
                brief += "\n" + reply["tip"]
            receipt, selected, candidate = launch(d, brief, arm, chosen)
            row.update(
                child_input=receipt["input"],
                child_output=receipt["output"],
                child_cached=receipt["cached"],
                child_tokens=receipt["input"] + receipt["output"],
                child_usd=str(receipt["estimated_usd"]),
                child_calls=receipt["requests"],
                memory_count=len(selected),
            )
        (d / "candidate.json").write_text(json.dumps(candidate))
        initial = check(c, candidate)
        row.update(
            initial=initial["grade"], public_before=initial.get("public", "invalid")
        )
        changed = {k: v for k, v in (candidate or {}).items() if c["files"].get(k) != v}
        reply = ask(
            "Independently verify the proposed changes against the original task. Keep them if correct, otherwise fix in one revision. Public test status: "
            + row["public_before"]
            + ". Changes: "
            + json.dumps(changed, sort_keys=True)
            + '\nReturn {"accept":true} to keep the proposal, or '
            + FORMAT,
            "verify",
        )
        if reply == {"accept": True}:
            final = candidate
        else:
            final = apply(
                c,
                candidate
                if candidate and initial["grade"] != "invalid"
                else c["files"],
                reply,
            )
        (d / "final.json").write_text(json.dumps(final))
        grade = check(c, final)
        row.update(
            grade=grade["grade"],
            revised=int(final != candidate),
            public=grade.get("public", "invalid"),
            hidden=grade.get("hidden", "invalid"),
            parent_calls=len(calls),
            parent_tokens=sum(x["inputs"] + x["output"] for x in calls),
            parent_usd=str(sum(Decimal(x["usd"]) for x in calls)),
        )
    except Exception as exc:
        row["error"] = type(exc).__name__
        # Completed phase costs survive in the row even if a later phase fails.
        row["observed_parent_usd"] = str(sum(Decimal(x["usd"]) for x in calls))
        row["observed_parent_tokens"] = sum(x["inputs"] + x["output"] for x in calls)
        (d / "error").write_text(str(exc)[:500])
    row.update(seconds=round(time.monotonic() - start, 3))
    for x in calls:
        for field in ("inputs", "cached", "cache_write", "output", "usd"):
            row[x["phase"] + "_" + field] = x[field]
    (d / "row.json").write_text(json.dumps(row))
    print(name, client, arm, row["grade"], row["error"], row["seconds"], flush=True)
    return row


def run_task(root, job):
    name, client, order = job
    for pos, arm in enumerate(order):
        d = root / name / arm
        if (d / "row.json").exists():
            if job == design()[0] and json.loads((d / "row.json").read_text())["error"]:
                raise RuntimeError("Pilot failed")
            continue
        (d / "started").touch(exist_ok=False)
        row = attempt(root, name, client, arm, pos)
        if row["error"] and job == design()[0]:
            raise RuntimeError("Pilot failed")


def report(root):
    rows = []
    for name, client, order in design():
        trial = []
        for i, arm in enumerate(order):
            row = json.loads((root / name / arm / "row.json").read_text())
            if (row["task"], row["client"], row["arm"], row["position"]) != (
                name,
                client,
                arm,
                i,
            ):
                raise ValueError("Roster changed")
            trial.append(row)
        if len({(r["tree"], r["prefix"]) for r in trial}) != 1:
            raise ValueError("Nonidentical input")
        rows.extend(trial)
    result = summarize(rows)
    write_csv(root / "results.csv", rows)
    (root / "summary.json").write_text(json.dumps(result, indent=2))
    print(result["by_arm"])


def require_pilot(root, job):
    name, client, order = job
    for i, arm in enumerate(order):
        path = root / name / arm / "row.json"
        if not path.is_file():
            raise RuntimeError("Run pilot first")
        r = json.loads(path.read_text())
        if (
            (r["task"], r["client"], r["position"], r["arm"]) != (name, client, i, arm)
            or r["error"]
            or r["grade"] == "unverified"
            or r["parent_usd"] == ""
            or r["child_usd"] == ""
        ):
            raise RuntimeError("Pilot incomplete. Inspect the saved results.")


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("prepare", "pilot", "run", "report"))
    cli.add_argument("root", type=Path)
    cli.add_argument("--jobs", type=int, default=5)
    args = cli.parse_args()
    root = args.root.resolve()
    if args.action == "prepare":
        return prepare(root)
    if json.loads((root / "plan.json").read_text()) != json.loads(json.dumps(plan())):
        raise ValueError("Study changed")
    if args.action == "report":
        return report(root)
    jobs = design()
    if args.action == "pilot":
        return run_task(root, jobs[0])
    require_pilot(root, jobs[0])
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(lambda j: run_task(root, j), jobs))


if __name__ == "__main__":
    main()
