"""Compare Pi prompts or native effort on multi-file reviews. Paid only with --live."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import secrets
import subprocess
import sys

import dsdig_review_bench as bench
import dsdig_review_grade as grading
from reviewer_instructions import EXPECTED, private_root
import telemetry
import hard_cases

ARMS = {"native": EXPECTED["pi"], "native-investigate": EXPECTED["pi-extra"]}
EFFORT_ARMS = {"native-high": "high", "native-low": "low"}
SNAPSHOT = "21f185a0c2cae0b01cf2e20c05f0f5e96f4e37328392e1bd0bb66de02a1377a9"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def plan():
    rng = random.Random(121428)
    pairs = {name: rng.sample(list(ARMS), 2) for name in bench.TASKS}
    # Start expensive support pairs early. Reverse submission order per family.
    tasks = [k for k in pairs if k != "audit_support"]
    blocks = [(rep, t) for rep in [1, 2] for t in rng.sample(tasks, len(tasks))]
    blocks.insert(1, (1, "audit_support"))
    blocks.insert(6, (2, "audit_support"))
    jobs = []
    for rep, t in blocks:
        arms = pairs[t] if rep == 1 else reversed(pairs[t])
        for arm in arms:
            jobs.append(
                dict(suite="studies", task=t, repeat=rep, arm=arm, order=len(jobs) + 1)
            )
    return jobs


def effort_pair(jobs):
    # Preserve the counterbalanced within-task order and every task assignment.
    return [
        dict(j, arm="native-high" if j["arm"] == "native" else "native-low")
        for j in jobs
    ]


def setting(j):
    if j["arm"] in EFFORT_ARMS:
        return "native", EFFORT_ARMS[j["arm"]]
    return j["arm"], "high"


def check_snapshot(d):
    work = d / "work"
    if not (d / "snapshot.json").exists():
        m = bench.build_snapshot(bench.DEFAULT_SOURCE, work)
        (d / "snapshot.json").write_text(json.dumps(m))
    files = sorted(
        (p.relative_to(work).as_posix(), p)
        for p in work.rglob("*")
        if ".git" not in p.relative_to(work).parts and p.is_file()
    )
    entries = []
    for name, p in files:
        if p.is_symlink():
            raise ValueError("linked source")
        data = p.read_bytes()
        entries.append(f"{name} {digest(data)} {len(data)}")
    if digest("\n".join(entries).encode()) != SNAPSHOT:
        raise ValueError("Frozen snapshot changed")


def path(d, j):
    return d / "runs" / f"{j['order']:03d}"


def workspace(d, j):
    return hard_cases.work(d, j) if j["suite"] == "controls" else d / "work"


def brief(j):
    if j["suite"] == "controls":
        return hard_cases.brief(j["task"])
    return bench.TASKS[j["task"]]["prompt"]


def run(d, j):
    out = path(d, j)
    out.mkdir(parents=True)
    (out / "task").write_text(brief(j))
    prompt, effort = setting(j)
    cmd = bench.build_command("pi-minimal", out / "task", effort=effort)
    cmd.extend(["--prompt", prompt])
    with (out / "log").open("w") as log, (out / "answer").open("w") as answer:
        subprocess.run(cmd, cwd=workspace(d, j), stdout=answer, stderr=log, check=True)
    (out / "done").touch()
    print("Finished", j["order"], flush=True)


def audit(d, j, runs):
    return audit_launch(path(d, j), workspace(d, j), brief(j), j, runs)


def audit_launch(out, work, task, j, runs):
    route, s = bench.parse_delegate_stderr((out / "log").read_text())
    r = runs[s["run_id"]]
    fields = (
        "seconds",
        "tools",
        "requests",
        "metered",
        "input",
        "cached",
        "output",
        "reasoning",
        "estimated_usd",
    )
    prompt, effort = setting(j)
    expected = dict(
        harness="pi-minimal",
        model=telemetry.STANDARD,
        provider="fireworks",
        effort=effort,
        role="reviewer",
        web="offline",
        prompt=prompt,
    )
    answer = (out / "answer").read_bytes()
    if not (
        (out / "done").is_file()
        and (out / "task").read_text() == task
        and answer.strip()
        and all(r[k] == route[k] == v for k, v in expected.items())
        and Path(route["root"]) == work
        and r["status"] == "completed"
        and r["benchmark"] is True
        and r["memory_mode"] == "none"
        and r["parent"] == "codex"
        and r.get("retry_of") is None
        and s["system_sha256"] == ARMS[prompt]
        and s["reported_model"] == expected["model"]
        and all(telemetry.metric(r, k) is not None and r[k] == s[k] for k in fields)
        and s["estimated_usd"] == telemetry.estimate(route, s)
        and s["seconds"] > 0
        and s["output"] > 0
        and s["reasoning"] <= s["output"]
    ):
        raise ValueError(f"Unverified review {j['order']}")
    return dict(
        **j,
        **{k: s[k] for k in fields},
        answer_sha256=digest(answer),
        system_sha256=s["system_sha256"],
    ), s["run_id"]


def blind(d, jobs):
    key = {secrets.token_hex(8): j["order"] for j in jobs}
    records = [
        dict(
            id=k,
            task=jobs[i - 1]["task"],
            text=(path(d, jobs[i - 1]) / "answer").read_bytes().decode("utf-8"),
        )
        for k, i in key.items()
    ]
    secrets.SystemRandom().shuffle(records)
    (d / "key.json").write_text(json.dumps(key))
    (d / "blind.json").write_text(json.dumps(records, indent=2))


def export(d, rows, grades_path):
    mapping = json.loads((d / "key.json").read_text())
    records = json.loads((d / "blind.json").read_text())
    blind_by_id = {r["id"]: r for r in records}
    grades = json.loads(grades_path.read_text())
    if not (
        len(records) == len(rows) == len(mapping) == len(blind_by_id)
        and set(mapping) == set(blind_by_id) == set(grades)
        and sorted(mapping.values()) == list(range(1, len(rows) + 1))
    ):
        raise ValueError("Incomplete scorecard or assignment key")
    result = []
    for token, i in mapping.items():
        row = rows[i - 1]
        answer = blind_by_id[token]
        task = row["task"]
        if (
            answer["task"] != task
            or digest(answer["text"].encode()) != row["answer_sha256"]
        ):
            raise ValueError("Mismatched blind answer")
        codes = grades[token]
        if row["suite"] == "studies":
            spec = grading.RUBRIC[task]
            targets = {v["id"].split("_")[0] for v in spec["defects"]}
            traps = {"FP"} if spec["false_positives"] else set()
            auto = grading.grade_answer(task, answer["text"])
            regex = " ".join(
                x.split("_")[0] for x in auto["found_ids"] + auto["fp_ids"]
            )
        else:
            targets = set(hard_cases.TARGETS[task])
            traps = set()
            regex = ""
        if (
            not isinstance(codes, list)
            or len(codes) != len(set(codes))
            or set(codes) - targets - traps
            or (codes and answer["text"].strip().splitlines()[:1] == ["CLEAN"])
        ):
            raise ValueError(f"Invalid grade for {token}")
        found = set(codes) & targets
        fixed = row.get("fixed", False)
        result.append(
            dict(
                **row,
                possible=0 if fixed else len(targets),
                hits=0 if fixed else len(found),
                alarms=len(found) if fixed else len(set(codes) & traps),
                codes=" ".join(sorted(codes)),
                regex=regex,
            )
        )
    result.sort(key=lambda r: r["order"])
    writer = csv.DictWriter(sys.stdout, fieldnames=result[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--controls", action="store_true")
    parser.add_argument(
        "--effort-pair", action="store_true", help="native high vs native low"
    )
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit", type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--grades", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    d = args.directory.resolve()
    private_root(d)
    d.mkdir(exist_ok=True)
    jobs = hard_cases.plan() if args.controls else plan()
    arms = ARMS
    if args.effort_pair:
        jobs = effort_pair(jobs)
        arms = {
            k: dict(prompt="native", sha256=ARMS["native"], effort=v)
            for k, v in EFFORT_ARMS.items()
        }
    if args.controls:
        if not (d / "calibration.json").exists():
            hard_cases.prepare(d)
        hard_cases.verify(d)
        manifest = json.dumps(
            dict(
                jobs=jobs,
                arms=arms,
                targets=hard_cases.TARGETS,
                tasks={k: hard_cases.brief(k) for k in hard_cases.TASKS},
                calibration=digest((d / "calibration.json").read_bytes()),
            ),
            indent=2,
        )
    else:
        check_snapshot(d)
        manifest = json.dumps(
            dict(
                jobs=jobs,
                snapshot=SNAPSHOT,
                arms=arms,
                tasks=bench.TASKS,
                rubric=grading.RUBRIC,
            ),
            indent=2,
        )
    if not (d / "plan.json").exists():
        (d / "plan.json").write_text(manifest)
    if (d / "plan.json").read_text() != manifest:
        raise ValueError("Plan mismatch")
    if not (args.live or args.grades):
        return
    pending = [j for j in jobs if not path(d, j).exists()]
    if args.live:
        runs = telemetry.access(strict=True)
        for j in jobs:
            if j not in pending:
                audit(d, j, runs)
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda j: run(d, j), pending[: args.limit]))
        if args.limit:
            return
    (hard_cases.verify if args.controls else check_snapshot)(d)
    runs = telemetry.access(strict=True)
    rows, ids = zip(*(audit(d, j, runs) for j in jobs))
    if len(set(ids)) != len(jobs):
        raise ValueError("Duplicate run")
    if args.grades:
        export(d, rows, args.grades)
    elif not (d / "blind.json").exists():
        blind(d, jobs)


if __name__ == "__main__":
    main()
