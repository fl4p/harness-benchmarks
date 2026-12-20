"""Private audit and public replay of paired verification policies."""

import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import re
import statistics

from boundary_report import require
import verify2_stats as stats

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"
ATTEMPTS = "verification-attempts.csv"
COUNT = ("input", "cached", "output", "reasoning", "tools", "requests")
TIMES = (
    "seconds",
    "elapsed",
    "selection_s",
    "model_s",
    "gap_s",
    "grade_s",
    "p1_s",
    "p2_s",
    "estimated_usd",
)
VALID = ("pass", "fail", "unverified", "invalid", "unavailable")


def write(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def export(root, full, output):
    import verify2_grade as g
    import verify2_resume as recovery
    from unittest.mock import patch
    import verify2_panel as panel
    import verify2_stages as stages
    import verify2_study as study
    from verify2_run import read, digest

    pool = study.roster(root, full)
    require(
        read(root / "entry.json")
        == dict(code=digest(Path(study.__file__)), prior=digest(study.PRIOR)),
        "changed study entry",
    )
    require(
        read(root / "candidate-ids.json")
        == dict(code=digest(Path(panel.__file__)), ids=list(pool)),
        "changed candidates",
    )
    tasks = dict(panel.run.ordered(root, pool))
    require(len(tasks) == 100, "partial panel")
    parser = root / "sympy-parser.json"
    require(
        read(parser)
        == dict(
            stage=digest(Path(stages.__file__)),
            parser=digest(Path(panel.cases.ac.hs.historical_results.__file__)),
        ),
        "changed SymPy parser",
    )
    schedule = panel.run.ar.design(list(tasks))
    for j in range(25):
        jobs = schedule[8 * j : 8 * j + 8]
        block = read(root / f"block-{j:02}.json")
        require(
            block
            == dict(
                schedule=[list(job) for job in jobs],
                controls={
                    t: digest(root / "jobs" / t / "control.json") for t, _ in jobs
                },
            ),
            "changed block",
        )
    rows = []
    for t, i in tasks.items():
        home = root / "jobs" / t
        if i["repo"] == panel.cases.SY:
            require(
                read(root / "sympy" / (t + ".json"))
                == dict(
                    parser=digest(parser),
                    control=digest(root / "control" / (t + ".json")),
                ),
                "unbound SymPy control",
            )
        with patch.object(g, "attempt", recovery.attempt):
            manifest, grades = g.full(root, t, i, False)
        checks = manifest["checks"]
        for stage, r in manifest["rows"].items():
            folder = home / stage
            w = read(folder / "worker.json")
            require(read(folder / "usage.json") == w["stats"], "meter mismatch")
            u = w["stats"]
            if w.get("timeout"):
                require(
                    recovery.INTERRUPTED.get((t, stage)) == u["run_id"]
                    or w["recovery"] == digest(Path(recovery.__file__)),
                    "unrecognized interruption",
                )
                meta = dict(w["wire"])
                u = u | meta.pop("counts") | dict(estimated_usd=meta.pop("known_usd"))
                meta.pop("first_ts")
                missing = meta.pop("missing")
            else:
                meta = g.audit.wire(home, folder, i, w)
                missing = 0
            grade = grades[stage]
            p = r["probes"]
            policies = [
                k for k, seq in manifest["policies"].items() if seq[-1] == stage
            ]
            rows.append(
                dict(
                    task=t,
                    repo=i["repo"],
                    group=i["group"],
                    stage=stage,
                    final_for=" ".join(sorted(policies)),
                    effort=w["effort"],
                    run_id=r["run_id"],
                    first=checks[0],
                    second=checks[1] if len(checks) > 1 else "",
                    p1=p[0]["state"],
                    p2=p[1]["state"] if len(p) > 1 else "",
                    p1_s=p[0]["seconds"],
                    p2_s=p[1]["seconds"] if len(p) > 1 else 0,
                    full=grade["state"],
                    grade_s=grade["seconds"],
                    grade=grade["receipt"],
                    elapsed=w["elapsed"],
                    selection_s=w["memory"]["seconds"],
                    started=w["started"],
                    timeout=int(bool(w.get("timeout"))),
                    missing=missing,
                    **{k: u[k] for k in (*COUNT, "seconds", "estimated_usd")},
                    patch=w["patch"],
                    worker=r["binding"]["worker"],
                    memory=w["memory"]["excerpt"],
                    prompt=w["prompt"],
                    submitted=digest(home / "submitted.json"),
                    **meta,
                )
            )
    screens = []
    for t, i in pool.items():
        path = root / "control" / (t + ".json")
        if not path.exists():
            continue
        x = read(path)
        d = x["grades"]
        b = d["base"]["outcome"] or {"failed": []}
        review = root / "depth" / (t + ".json")
        screens.append(
            dict(
                task=t,
                group=i["group"],
                commit=i["base_commit"],
                image=i["image"],
                listed=len(i["fail_to_pass"]),
                failed=len(b["failed"]),
                base_rc=d["base"]["rc"],
                gold_rc=d.get("gold", {}).get("rc", ""),
                timeouts=" ".join(k for k, v in d.items() if v["rc"] == 124),
                probe2_rc=d.get("probe2", {}).get("rc", ""),
                reference2_rc=d.get("reference2", {}).get("rc", ""),
                qualified=int(bool(x["public"])),
                included=int(t in tasks),
                review=read(review)["reason"] if review.exists() else "",
                receipt=digest(path),
            )
        )
    write(output / ATTEMPTS, rows)
    write(output / "verification-screen.csv", screens)


def normalize(row):
    x = dict(row)
    x["missing"] = int(x.get("missing", 0))
    x["timeout"] = int(x.get("timeout", 0))
    require(
        0 <= x["missing"] <= x["timeout"] <= 1
        and (
            not x["timeout"] or (x["full"] == "invalid" and float(x["seconds"]) >= 900)
        ),
        "inconsistent timeout",
    )
    for k in COUNT:
        x[k] = int(x[k])
        require(0 <= x[k] < 1e10, "bad count")
    for k in TIMES:
        x[k] = float(x[k])
        require(math.isfinite(x[k]) and x[k] >= 0, "bad meter")
    price = round(
        ((x["input"] - x["cached"]) * 0.15 + x["cached"] * 0.003 + x["output"] * 0.60)
        / 1e6,
        9,
    )
    require(
        x["elapsed"] + 1 >= x["seconds"] > 0
        and x["requests"]
        and x["cached"] <= x["input"]
        and x["reasoning"] <= x["output"]
        and x["estimated_usd"] == price > 0,
        "invalid usage",
    )
    require(
        x["full"] in VALID
        and x["p1"] in VALID
        and x["p2"] in ("", *VALID)
        and (x["p1"] == "invalid") == (x["full"] == "invalid")
        and x["effort"] == ("low" if x["stage"] == "low" else "high")
        and x["first"]
        and (not x["second"] or x["first"] not in ("existing", x["second"])),
        "invalid attempt",
    )
    for k in (
        "grade",
        "worker",
        "patch",
        "memory",
        "prompt",
        "schema",
        "submitted",
        "trace",
    ):
        require(re.fullmatch("[0-9a-f]{64}", x[k]), "missing fingerprint")
    require(re.fullmatch("[0-9a-f]{24}", x["run_id"]), "run id")
    return x


def policies(rows):
    by_task = defaultdict(dict)
    seen = set()
    for row in rows:
        x = normalize(row)
        t = x["task"]
        require(
            x["stage"] not in by_task[t] and x["run_id"] not in seen, "duplicate worker"
        )
        seen.add(x["run_id"])
        by_task[t][x["stage"]] = x
    out = []
    for t, attempts in by_task.items():
        require({"low", "high"} <= attempts.keys(), "missing effort")
        lo = attempts["low"]
        depth = 0 if lo["first"] == "existing" else 2 if lo["second"] else 1
        for key in (
            "first",
            "second",
            "memory",
            "repo",
            "group",
            "submitted",
            "schema",
            "selection_s",
        ):
            require(len({x[key] for x in attempts.values()}) == 1, "unmatched " + key)
        require(lo["prompt"] == attempts["high"]["prompt"], "different briefs")
        final = {}
        for stage, x in attempts.items():
            for policy in x["final_for"].split():
                require(policy not in final, "duplicate policy")
                final[policy] = stage
        expected = {"low", "high", "route"}
        if depth:
            expected.add("low1")
        if depth == 2:
            expected.update(("low2", "high1", "high2"))
        require(
            set(final) == expected and set(final.values()) == set(attempts),
            "incomplete policies",
        )
        require(final["route"] == final["low1" if depth else "high"], "wrong routing")
        for policy, stage in sorted(final.items()):
            key = policy if policy != "route" else "low1" if depth else "high"
            effort = "high" if key.startswith("high") else "low"
            n = 2 if key.endswith("2") else 1
            base = attempts[effort]
            checked = [base[f"p{k}"] for k in range(1, n + 1)]
            retry = key not in ("high", "low") and bool(
                {"fail", "invalid"} & set(checked)
            )
            require(
                (stage.startswith(effort + "-rev-") if retry else stage == effort),
                "invalid revision",
            )
            last = attempts[stage]
            used = [base, last] if retry else [base]
            require(
                all(x[f"p{k}"] in VALID for x in used for k in range(1, n + 1)),
                "missing public grade",
            )
            checks = sum(x[f"p{k}_s"] for x in used for k in range(1, n + 1))
            status = last["full"]
            out.append(
                dict(
                    task=t,
                    policy=policy,
                    depth=depth,
                    group=lo["group"],
                    repo=lo["repo"],
                    verified=status == "pass",
                    observed=status in ("pass", "fail", "invalid"),
                    accepted=all(last[f"p{k}"] == "pass" for k in range(1, n + 1)),
                    revision=retry,
                    missing=sum(x["missing"] for x in used),
                    interrupted=sum(x["timeout"] for x in used),
                    model_s=sum(x["model_s"] for x in used),
                    gap_s=sum(x["gap_s"] for x in used),
                    public_s=checks,
                    seconds=base["selection_s"]
                    + checks
                    + sum(x["elapsed"] for x in used),
                    usd=sum(x["estimated_usd"] for x in used),
                    **{k: sum(x[k] for x in used) for k in COUNT},
                )
            )
    return out


def lower(k, n):
    """Exact 97.5% one-sided binomial lower limit."""
    if k == 0:
        return 0.0
    a, b = 0.0, 1.0
    for _ in range(60):
        p = (a + b) / 2
        tail = sum(math.comb(n, j) * p**j * (1 - p) ** (n - j) for j in range(k, n + 1))
        if tail < 0.025:
            a = p
        else:
            b = p
    return a


def compare(rows, a, b):
    s = stats.summarize(rows, a, b)
    n = s["n"]
    d = s["comparison"]["pass_rate"]["discordant"]
    bound = lower(d["alternative_only"], n) + lower(n - d["baseline_only"], n) - 1
    s["lower95"] = bound
    cost = s["comparison"]["usd_per_verified_repair"]
    missing = any(x["missing"] for x in rows if x["policy"] in (a, b))
    s["meets_rule"] = bool(
        not missing
        and bound > -0.03
        and not cost["bootstrap_undefined_draws"]
        and cost["relative_change_ci95"]
        and cost["relative_change_ci95"][1] < -0.05
        and all(x["observed"] for x in rows if x["policy"] in (a, b))
    )
    for k, v in s["arms"].items():
        arm = [x for x in rows if x["policy"] == k]
        v.update(
            missing_requests=sum(x["missing"] for x in arm),
            timeouts=sum(x["interrupted"] for x in arm),
            model_s=sum(x["model_s"] for x in arm),
            gap_s=sum(x["gap_s"] for x in arm),
            revisions=sum(x["revision"] for x in arm),
            median_s=statistics.median(x["seconds"] for x in arm),
            public_s=sum(x["public_s"] for x in arm),
            unobserved=sum(not x["observed"] for x in arm),
        )
        if v["missing_requests"]:
            for name in ("usd", "usd_per_verified_repair"):
                v["metered_" + name] = v.pop(name)
    if missing:
        s["comparison"]["usd_per_verified_repair"] = {
            "reason": "incomplete pricing on at least one request"
        }
    return s


def replay(path):
    with path.open() as f:
        attempts = list(csv.DictReader(f))
    rows = policies(attempts)
    require(len([x for x in rows if x["policy"] == "route"]) == 100, "incomplete study")
    targeted = [x for x in rows if x["depth"]]
    double = [x for x in rows if x["depth"] == 2]
    single = [x for x in rows if x["depth"] == 1]
    result = {
        "all": compare(rows, "high", "route"),
        "targeted": compare(targeted, "high", "route"),
        "low": compare(rows, "high", "low"),
        "ordinary": compare([x for x in rows if not x["depth"]], "high", "low"),
        "single": compare(single, "high", "route"),
        "second": compare(double, "low1", "low2"),
        "effort": compare(double, "high2", "low2"),
        "second_high": compare(double, "high1", "high2"),
    }
    result["promote"] = all(result[k]["meets_rule"] for k in ("all", "targeted"))
    # Descriptive follow-ups only. Never change the primary panel or decision.
    result["sensitivity"] = {
        key: compare([x for x in rows if x["task"] not in omit], "high", "route")
        for key, omit in (
            ("without_triple_timeout", {"sympy__sympy-19885"}),
            ("without_shared_base", {"sympy__sympy-21259", "sympy__sympy-21260"}),
        )
    }
    partial = {x["task"] for x in double if x["missing"]}
    clean = [x for x in double if x["task"] not in partial]
    if partial and clean:
        result["sensitivity"]["complete_prices_only"] = compare(clean, "low1", "low2")
    result["additional_detections"] = {
        stage: [
            x["task"]
            for x in attempts
            if x["stage"] == stage and x["p1"] == "pass" and x["p2"] == "fail"
        ]
        for stage in ("low", "high")
    }
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--export", type=Path, nargs=2, metavar=("ROOT", "FULL_PARQUET"))
    a = p.parse_args()
    if a.export:
        export(*a.export, a.data)
    print(json.dumps(replay(a.data / ATTEMPTS), indent=2, allow_nan=False))
