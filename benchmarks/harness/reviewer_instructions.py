"""Static patch reviews with the installed delegate clients. Offline unless --live."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import random
import secrets
import subprocess
import sys
import time

import patch_cases
import fresh_cases
from patch_review import PROMPT
import patch_score
from paired_export import check

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/delegate/scripts"))
import delegate
import routing
import runtime
import telemetry

ARMS = {
    "pi": ("pi-minimal", "native"),
    "pi-extra": ("pi-minimal", "native-investigate"),
    "fh": ("freehand", "compact"),
    "fh-extra": ("freehand", "compact-investigate"),
}
TASK = (
    delegate.task_scope("reviewer", "native")
    + " Use /bin/bash. Work inside the repository. Use $TMPDIR for scratch. No network, commits, delegation or access to secrets.\n\n"
    + PROMPT
)
EXTRA = runtime.investigation_suffix()


# Normalized DeepSeek hashes from the investigation cross-test. Check what
# actually reached the provider rather than trusting client configuration.
EXPECTED = {
    "pi": "c0d3e8dada2cf3ba59c53cb22be882fd4ae749678c2516dbd4a81693a44e8e4e",
    "pi-extra": "f2551296fef9ddea9142440150bd7f599374baf8d91dc4bc6c700db03d8da950",
    "fh": runtime.PROMPTS["compact"],
    "fh-extra": runtime.PROMPTS["compact-investigate"],
}
METRICS = (
    "seconds",
    "tools",
    "requests",
    "input",
    "cached",
    "output",
    "reasoning",
    "estimated_usd",
)


EFFORT_ARMS = {
    f"{arm}-{effort}": (arm, effort)
    for arm in ("pi", "pi-extra")
    for effort in ("low", "medium", "high")
}


def schedule(efforts=False, fresh=None):
    if fresh == "low-only" and not efforts:
        jobs = [job for job in fresh_cases.schedule("pi-low") if job[1] == "pi-low"]
        random.Random(121425).shuffle(jobs)
        return jobs
    if fresh is not None:
        check(
            not efforts and fresh in EFFORT_ARMS and fresh != "pi-high",
            "invalid challenger",
        )
        return fresh_cases.schedule(fresh)
    if efforts:
        # Two randomized Latin squares. Each setting gets each launch
        # position once per square, with all settings adjacent per fixture.
        rng = random.Random(121422)
        keys = [f"{p.name}-{f}" for p in patch_cases.PATCHES for f in range(2)]
        rng.shuffle(keys)
        jobs = []
        arms = list(EFFORT_ARMS)
        for i in range(0, len(keys), len(arms)):
            rng.shuffle(arms)
            offsets = list(range(len(arms)))
            rng.shuffle(offsets)
            for key, n in zip(keys[i : i + len(arms)], offsets):
                jobs.extend([key, arm] for arm in arms[n:] + arms[:n])
        return jobs
    jobs = [
        [f"{case.name}-{fixed}", arm]
        for case in patch_cases.PATCHES
        for fixed in range(2)
        for arm in ARMS
    ]
    random.Random(121421).shuffle(jobs)
    return jobs


def task(key, fresh):
    if not fresh:
        return TASK
    focus = fresh_cases.CASES[key.split("-")[0]].focus
    return TASK.replace(
        "The entire post-change Python source tree is in src/.",
        f"The changed source file is included. Focus on {focus}.",
    ).replace(
        "Follow\ncall sites when needed.",
        "Dependencies outside the supplied file are unavailable.",
    )


def check_plan(d):
    plan = patch_score.read(d / "plan.json")
    fresh = plan.get("fresh")
    jobs = schedule(plan.get("efforts", False), fresh)
    check(
        plan["jobs"] == jobs
        and plan["task"] == ({k: task(k, fresh) for k, _ in jobs} if fresh else TASK)
        and plan["extra"] == EXTRA,
        "review design changed",
    )
    for key in {k for k, _ in plan["jobs"]}:
        work = d / "cases" / key
        h = hashlib.sha256()
        for path in sorted(work.rglob("*")):
            name = path.relative_to(work)
            if name.parts[0] == ".git":
                continue
            check(not path.is_symlink(), "unexpected link")
            if path.is_file():
                h.update(name.as_posix().encode() + b"\0")
                h.update(hashlib.sha256(path.read_bytes()).digest())
        check(h.hexdigest() == plan["cases"][key]["sha256"], f"changed fixture {key}")
    return plan


def verified_metrics(stats, arm, *, legacy=False):
    # The original four-arm study predated effort recording. Never apply
    # that compatibility exception to fresh launches or effort comparisons.
    original = arm in ARMS
    arm, effort = EFFORT_ARMS.get(arm, (arm, "high"))
    if not (legacy and original and "requested_effort" not in stats):
        check(stats.get("requested_effort") == effort, "wrong requested effort")
    check(
        stats["system_sha256"] == EXPECTED[arm]
        and stats["reported_model"] == routing.STANDARD,
        "wrong prompt or model",
    )
    check(all(telemetry.metric(stats, k) is not None for k in METRICS), "missing usage")
    check(
        stats["seconds"] > 0
        and stats["output"] > 0
        and stats["reasoning"] <= stats["output"],
        "invalid usage",
    )
    price = telemetry.estimate(
        dict(provider=routing.FIRE, model=routing.STANDARD), stats
    )
    check(
        price is not None and price == stats["estimated_usd"],
        "incomplete metering or incorrect price",
    )
    return {k: stats[k] for k in METRICS}


def score(d, grades):
    plan = check_plan(d)
    mapping = patch_score.read(d / "key.json")
    blind = patch_score.read(d / "blind.json")
    records = patch_score.unique([(r["id"], r) for r in blind])
    check(set(grades) == set(mapping) == set(records), "incomplete scorecard")
    ids = patch_score.unique([(tuple(job), token) for token, job in mapping.items()])
    check(set(ids) == set(map(tuple, plan["jobs"])), "wrong assignments")
    for i, (key, arm) in enumerate(plan["jobs"], 1):
        token = ids[key, arm]
        name, fixed = key.split("-")
        answer = records[token]["text"]
        if plan.get("fresh"):
            # One binary target per pair. Reuse the existing single-code
            # grade format, without accepting codes from the first study.
            grade = grades[token]
            check(
                type(grade) is list and len(grade) == 2 and grade[0] in ([], [name]),
                "invalid fresh target",
            )
            codes, n = grade
            check(type(n) is int and n >= len(codes), "invalid finding count")
        else:
            codes, n = patch_score.validate_grade(name, grades[token])
        check((answer.strip() == "CLEAN") == (n == 0), "inconsistent verdict")
        path = d / "runs" / (key + "-" + arm)
        check(
            name == records[token]["family"]
            and answer.strip()
            and answer == (path / "answer").read_text(),
            "mismatched answer",
        )
        stats = patch_score.read(path / "stats")
        yield dict(
            order=i,
            case=name,
            fixed=int(fixed),
            arm=arm,
            matches=" ".join(codes),
            findings=n,
            **verified_metrics(stats, arm, legacy="efforts" not in plan),
            system_sha256=stats["system_sha256"],
            answer_sha256=hashlib.sha256(answer.encode()).hexdigest(),
        )


def prepare(d, efforts=False, fresh=None):
    cases = (fresh_cases if fresh else patch_cases).prepare(d / "cases")
    write_plan(d, cases, efforts, fresh)


def write_plan(d, cases, efforts, fresh):
    for key in cases:
        subprocess.run(["git", "init", "-q"], cwd=d / "cases" / key, check=True)
    jobs = schedule(efforts, fresh)
    tasks = {k: task(k, fresh) for k in cases} if fresh else TASK
    data = {
        "cases": cases,
        "jobs": jobs,
        "task": tasks,
        "extra": EXTRA,
        "efforts": efforts,
        "fresh": fresh,
    }
    (d / "plan.json").write_text(json.dumps(data, indent=2))


def review(job):
    d, key, arm, fresh = job
    work = d / "cases" / key
    out = d / "runs" / (key + "-" + arm)
    out.mkdir(parents=True)
    base, effort = EFFORT_ARMS.get(arm, (arm, "high"))
    harness, prompt = ARMS[base]
    route = dict(
        role="reviewer",
        provider=routing.FIRE,
        model=routing.STANDARD,
        effort=effort,
        harness=harness,
        prompt=prompt,
        web="offline",
    )
    con = routing.connection(
        route, {}, json.loads((Path.home() / ".pi/agent/models.json").read_text())
    )
    stats = {}
    try:
        (out / "start").write_text(str(time.time()))
        answer, stats = telemetry.execute(
            lambda: runtime.run(route, con, work, work, task(key, fresh), stats),
            route,
            "codex",
            True,
            stats,
        )
        (out / "answer").write_text(answer)
    finally:
        stats["requested_effort"] = route["effort"]
        (out / "stats").write_text(json.dumps(stats))
    verified_metrics(stats, arm)
    print("completed", stats["seconds"], stats["tools"], flush=True)


def blind(d, jobs):
    records = []
    mapping = {}
    for key, arm in jobs:
        path = d / "runs" / (key + "-" + arm)
        text = (path / "answer").read_text()
        token = secrets.token_hex(6)
        mapping[token] = [key, arm]
        records.append(dict(id=token, family=key.split("-")[0], text=text))
    secrets.SystemRandom().shuffle(records)
    (d / "key.json").write_text(json.dumps(mapping))
    (d / "blind.json").write_text(json.dumps(records, indent=2))


def private_root(d):
    # Keep assignment keys and sibling fixtures outside the readable paths
    # granted by runtime.profile, including its uv installation exceptions.
    home = Path.home().resolve()
    work = d.resolve()
    check(
        (Path("/private/tmp") in work.parents or home in work.parents)
        and not any(
            work.is_relative_to((home / ".local/share/uv" / name).resolve())
            for name in ("tools", "python")
        ),
        "use a private directory under /private/tmp or home outside uv",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    design = parser.add_mutually_exclusive_group()
    design.add_argument(
        "--efforts",
        action="store_true",
        help="Compare Pi low, medium and high with both prompts",
    )
    design.add_argument(
        "--fresh",
        choices=sorted((set(EFFORT_ARMS) - {"pi-high"}) | {"low-only"}),
        help="Compare this challenger to Pi high or run the standalone low supplement",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--grades", type=Path, help="Score locked grades to stdout")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    d = args.directory.resolve()
    if args.grades:
        rows = list(score(d, patch_score.read(args.grades)))
        writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return
    if args.live:
        private_root(d)
    d.mkdir(exist_ok=True, mode=0o700)
    if not (d / "plan.json").exists():
        prepare(d, args.efforts, args.fresh)
    plan = check_plan(d)
    check(
        plan.get("efforts", False) == args.efforts and plan.get("fresh") == args.fresh,
        "wrong experiment",
    )
    if not args.live:
        return
    jobs = plan["jobs"]
    for k, a in jobs:
        path = d / "runs" / (k + "-" + a)
        if path.exists():
            verified_metrics(
                patch_score.read(path / "stats"), a, legacy="efforts" not in plan
            )
            check((path / "answer").read_text().strip(), "unfinished review")
    todo = [
        (d, k, a, args.fresh)
        for k, a in jobs
        if not (d / "runs" / (k + "-" + a)).exists()
    ]
    with ProcessPoolExecutor(args.workers) as pool:
        list(pool.map(review, todo[: args.limit]))
    if args.limit is None and not (d / "blind.json").exists():
        blind(d, jobs)


if __name__ == "__main__":
    main()
