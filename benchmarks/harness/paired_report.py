"""Audit the review matrix, export redacted rows and compare fixed routing policies."""

import argparse
from collections import Counter
import csv
import hashlib
from pathlib import Path
import statistics

import paired_cases
import paired_review
import patch_models_score
import patch_review
import repair_effort_report as report
import verification_replay
import verification_run

read = report.read
require = report.require


def reviews(root):
    fixtures = read(root / "fixtures.json")
    jobs = read(root / "review.json")["jobs"]
    outcomes = {}
    for job in jobs:
        path = root / job["id"]
        key, arm = job["patch"], job["arm"]
        digest = fixtures[key]["sha256"]
        patch_review.PROMPT = paired_review.ARMS[arm][1]
        audit = patch_review.inspect if arm == "astra" else patch_models_score.audit
        row, answer = audit(path, job, digest)
        outcomes[key, arm] = dict(
            decision=verification_run.decision(answer or ""),
            seconds=row["wall_s"],
            usd=row["usd"],
            tools=row["tools"],
            evidence=row["answer_sha256"],
        )
    return outcomes


def generated(root, task, key, arm, n):
    path = root / arm / task / "test"
    result = read(path / "result.json")
    worker = read(path / "worker.json")
    stats = worker["stats"]
    report.validate_usage(stats)
    require(stats["reported_model"] == verification_run.REPORTED, "wrong model")
    require(
        result["script"] == paired_cases.hs.digest(path / "check.py"), "script drift"
    )
    replay_path = path / "snapshot.json"
    if not replay_path.exists():
        replay_path = path / "replay.json"
    data = read(replay_path)
    if (
        any(v["state"] == "unknown" for v in data.values())
        and (path / "replay.json").exists()
    ):
        replay_path = path / "replay.json"
        data = read(replay_path)
    base = data["base"]["state"]
    candidate = data[key]["state"]
    # Share one generation cost across the issue's submissions. Show standalone time.
    seconds = stats["seconds"] + sum(data[i].get("seconds", 0) for i in ("base", key))
    return dict(
        decision=verification_replay.verdict(base, candidate),
        seconds=round(seconds, 3),
        usd=stats["estimated_usd"] / n,
        tools=stats["tools"],
        evidence=result["script"],
        replay=replay_path.stem,
        base=base,
        candidate=candidate,
        reference=data["reference"]["state"],
        examples=(path.parent / "history.txt").read_text().count("\n- ")
        if arm == "history"
        else 0,
    )


def export(root, out):
    outcomes = reviews(root)
    cases = paired_cases.sample()
    counts = Counter(r["task"] for r in cases)
    rows = []
    for case in cases:
        key, task = case["patch_sha256"][:16], case["task"]
        require(
            hashlib.sha256(
                (root / "fixtures" / key / "change.diff").read_bytes()
            ).hexdigest()
            == case["patch_sha256"],
            "wrong patch",
        )
        for arm in ("plain", "history", *paired_review.ARMS):
            result = (
                outcomes[key, arm]
                if arm in paired_review.ARMS
                else generated(root, task, key, arm, counts[task])
            )
            rows.append(
                dict(
                    task=task,
                    patch=case["patch_sha256"],
                    passed=case["passed"],
                    arm=arm,
                    **result,
                )
            )
    with out.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def combine(a, b):
    if "flag" in (a, b):
        return "flag"
    return "clear" if a == b == "clear" else "unknown"


def summarize(path):
    cases = {}
    with path.open() as f:
        for r in csv.DictReader(f):
            group = cases.setdefault(r["patch"], {})
            require(
                r["arm"] not in group
                and r["decision"] in {"flag", "clear", "unknown"}
                and r["passed"] in {"True", "False"},
                "duplicate or invalid score",
            )
            group[r["arm"]] = r
    require(
        len(cases) == 72
        and all(
            set(g) == {"plain", "history", *paired_review.ARMS} for g in cases.values()
        ),
        "incomplete matrix",
    )
    policies = {}
    for group in cases.values():
        astra, deep, adv = (group[k] for k in ("astra", "deep", "adversary"))

        def add(name, verdict, used, sequential=False):
            times = [float(x["seconds"]) for x in used]
            policies.setdefault(name, []).append(
                (
                    astra["task"],
                    astra["passed"] == "False",
                    verdict,
                    sum(float(x["usd"]) for x in used),
                    sum(times) if sequential else max(times),
                    len(used),
                )
            )

        for key, row in group.items():
            add(key, row["decision"], [row])
        add("parallel", combine(astra["decision"], adv["decision"]), [astra, adv])
        escalate = deep["decision"] != "clear"
        add(
            "confirm",
            astra["decision"] if escalate else "clear",
            [deep, astra] if escalate else [deep],
            True,
        )
    print("arm hits alarms unknown issues_hit usd median_s calls")
    for name, rows in policies.items():
        hits = [t for t, b, d, *_ in rows if b and d == "flag"]
        print(
            name,
            len(hits),
            sum(not b and d == "flag" for _, b, d, *_ in rows),
            sum(r[2] == "unknown" for r in rows),
            len(set(hits)),
            round(sum(r[3] for r in rows), 4),
            round(statistics.median(r[4] for r in rows), 1),
            sum(r[5] for r in rows)
            if name not in ("plain", "history")
            else len({r[0] for r in rows}),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    if args.export:
        export(args.export, args.csv)
    summarize(args.csv)
