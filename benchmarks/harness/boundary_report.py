"""Recompute paired boundary-check economics from a local CSV or export frozen cohorts."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import statistics

from boundary_stats import POLICIES, summarize
from repair_effort_report import USAGE, DATA as PRIOR, load_csv, read, require
import verification_stats

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples/repair-boundary.csv"
COHORTS = ("original", "fresh")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def controls(root, instances):
    import historical_suite as hs

    path = root / "controls/calibration.csv"
    meta = read(path.with_suffix(".json"))
    require(
        meta["sha256"] == hs.fingerprints()
        and meta["csv_sha256"] == digest(path)
        and meta["verified"] == len(instances),
        "calibration mismatch",
    )
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    require(
        len(rows) == len(instances)
        and {r["instance_id"] for r in rows} == set(instances),
        "control coverage",
    )
    for r in rows:
        inst = instances[r["instance_id"]]
        f, p = len(inst["fail_to_pass"]), len(inst["pass_to_pass"])
        require(
            r["verified"] == "True"
            and r["base_rc"] == "1"
            and r["gold_rc"] == "0"
            and int(r["f2p"]) == int(r["base_failed"]) == int(r["gold_passed"]) == f
            and int(r["p2p"])
            == int(r["base_preserved"])
            == int(r["gold_preserved"])
            == p,
            "invalid calibration",
        )
    return meta | dict(rows=rows)


def export(out, base, original, fresh):
    import boundary_grade as grade
    import boundary_route as route
    from repair_effort import write_json

    prior = {r["task"]: r["passed"] for r in load_csv(PRIOR) if r["stage"] == "low"}
    rows = []
    meta = {}
    for name, root, source in (("original", original, base), ("fresh", fresh, None)):
        instances, experiment, source, calls = grade.audit(root, name, source)
        frozen = digest(root / "frozen.json")
        details = {}
        for task, inst in sorted(instances.items()):
            folder = root / task
            g = read(folder / "grade.json")
            require(
                g["binding"]
                == dict(frozen=frozen, grader=digest(Path(grade.__file__))),
                "unbound grading",
            )
            scores = g["scores"]
            require(
                set(scores) == {"low"} | {arm for t, arm in calls if t == task},
                "revision set",
            )
            init = scores["low"]["passed"]
            if name == "original":
                require(prior[task] == init, "baseline grading drift: " + task)
            details[task] = digest(folder / "grade.json")

            def worker(a):
                if a == "low":
                    return source / task / a
                return root / "revisions" / a / task / "revision"

            for a, x in scores.items():
                info = read(worker(a) / "result.json")
                raw = x["raw"]
                require(
                    x["patch"] == info["patch_sha256"]
                    and not raw["infrastructure_error"]
                    and raw["f2p_total"] == len(inst["fail_to_pass"])
                    and raw["p2p_total"] == len(inst["pass_to_pass"]),
                    "grade evidence",
                )
                passed = bool(
                    raw["apply_ok"]
                    and raw["returncode"] == 0
                    and raw["f2p_passed"] == raw["f2p_total"]
                    and raw["p2p_passed"] == raw["p2p_total"]
                    and not raw["empty_patch"]
                    and not info["tests_modified"]
                )
                require(passed == x["passed"], "grade decision")
            for policy in POLICIES:
                baseline = policy == "baseline"
                alarm = policy in scores
                final = policy if alarm else "low"
                check = {} if baseline else read(folder / policy / "replay.json")
                diagnostic = {} if baseline else g["checks"][policy]
                expected = set() if baseline else {"reference"}
                if alarm:
                    expected.update((policy, "self"))
                require(set(diagnostic) == expected, "incomplete diagnostics")
                for trial in diagnostic.values():
                    route.validate_trial(trial)
                generation = (
                    {} if baseline else read(folder / policy / "worker.json")["stats"]
                )
                attempt = read(worker(final) / "worker.json")["stats"]
                other = read(worker("self") / "worker.json")["stats"] if alarm else {}
                require(
                    (check.get("decision") == "flag") == alarm,
                    "decision and grade disagree",
                )
                replay_s = 0 if baseline else replay_time(check)
                stats = attempt if baseline or alarm else {}
                rows.append(
                    dict(
                        task=task,
                        cohort=name,
                        policy=policy,
                        initial=init,
                        passed=scores[final]["passed"],
                        decision=check.get("decision", "none"),
                        patch=scores[final]["patch"],
                        script=check.get("binding", {}).get("script", ""),
                        original=check.get("original", {}).get("state", ""),
                        candidate=check.get("candidate", {}).get("state", ""),
                        reference=diagnostic.get("reference", {}).get("state", ""),
                        targeted_check=diagnostic.get(policy, {}).get("state", ""),
                        self_check=diagnostic.get("self", {}).get("state", ""),
                        self_passed=scores["self"]["passed"] if alarm else "",
                        self_patch=scores["self"]["patch"] if alarm else "",
                        replay_s=round(replay_s, 3),
                        **metrics("generate", generation),
                        **metrics("repair", stats),
                        **metrics("self", other),
                    )
                )
        meta[name] = dict(
            experiment=experiment,
            frozen=frozen,
            grades=details,
            calls=calls,
            controls=controls(root, instances),
        )
        grade.audit(root, name, source if name == "original" else None)
    verify(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    paths = [
        Path(__file__).with_name(k + ".py")
        for k in (
            "boundary_grade",
            "boundary_route",
            "boundary_revise",
            "boundary_report",
            "boundary_stats",
            "verification_stats",
            "verification_replay",
            "repair_effort_report",
            "repair_public",
        )
    ]
    write_json(
        out.with_suffix(".json"),
        dict(
            cohorts=meta,
            csv=digest(out),
            prior=digest(PRIOR),
            hashes={p.name: digest(p) for p in paths},
        ),
    )


def replay_time(check):
    return sum(
        check[k]["seconds"] + check[k].get("repeat_s", 0)
        for k in ("original", "candidate")
    )


def metrics(prefix, stats):
    return {
        prefix + "_" + k: stats.get(k, "" if k in ("run_id", "system_sha256") else 0)
        for k in ("run_id", "system_sha256", "estimated_usd", "seconds", *USAGE)
    }


def verify(rows):
    counts = Counter(r["cohort"] for r in rows)
    require(counts == {"original": 108, "fresh": 48}, "incomplete cohort")
    calls, matched = {}, {}
    for r in rows:
        t, a = r["task"], r["policy"]
        flag = r["decision"] == "flag"
        require(
            bool(r["self_patch"]) == flag
            and (type(r["self_passed"]) is bool if flag else r["self_passed"] == ""),
            "missing matched control",
        )
        if flag:
            result = (r["self_patch"], r["self_passed"])
            require(
                matched.setdefault(t, result) == result, "inconsistent matched control"
            )
        for p, needed, key in [
            ("generate", a != "baseline", (t, a, "test")),
            ("repair", a == "baseline" or flag, (t, a, "repair")),
            ("self", flag, (t, "self")),
        ]:
            m = tuple(r[k] for k in metrics(p, {}))
            if needed:
                require(
                    m[0]
                    and m[1]
                    and m[2] > 0
                    and m[3] > 0
                    and calls.setdefault(key, m) == m,
                    "missing or inconsistent worker",
                )
            else:
                require(m == tuple(metrics(p, {}).values()), "unused worker cost")
    require(len({v[0] for v in calls.values()}) == len(calls), "duplicate launch")
    require(len({v[1] for v in calls.values()}) == 1, "system prompt drift")
    summarize(policies(rows), draws=1)


def load(path=DATA):
    require(digest(path) == read(path.with_suffix(".json"))["csv"], "changed CSV")
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    for r in rows:
        for k in ("initial", "passed", "self_passed"):
            if k == "self_passed" and not r[k]:
                continue
            require(r[k] in ("True", "False"), "missing score")
            r[k] = r[k] == "True"
        r["replay_s"] = float(r["replay_s"])
        for p in ("generate", "repair", "self"):
            for k in (*USAGE, "seconds", "estimated_usd"):
                field = p + "_" + k
                r[field] = (int if k in USAGE else float)(r[field])
    verify(rows)
    return rows


def policies(rows, control=False):
    """Charge the baseline once in every policy. A matched self-check still needs routing."""
    bases = {r["task"]: r for r in rows if r["policy"] == "baseline"}
    results = []
    for r in rows:
        shared = r["policy"] != "baseline"
        swap = control and r["decision"] == "flag"
        p = "self" if swap else "repair"

        def total(k):
            return (
                (bases[r["task"]]["repair_" + k] if shared else 0)
                + r["generate_" + k]
                + r[p + "_" + k]
            )

        results.append(
            r
            | dict(
                usd=total("estimated_usd"),
                seconds=total("seconds") + r["replay_s"],
                passed=r["self_passed"] if swap else r["passed"],
                **{k: total(k) for k in USAGE},
            )
        )
    return results


def incremental(rows):
    # A self-check can appear twice. Historical low repairs were previously paid for.
    calls = {}
    for r in rows:
        for p in ("generate", "repair", "self"):
            key = r[p + "_run_id"]
            if not key or (r["cohort"] == "original" and r["policy"] == "baseline"):
                continue
            calls[key] = {
                k: r[p + "_" + k] for k in ("estimated_usd", "seconds", *USAGE)
            }
    return dict(
        launches=len(calls),
        **{
            k: sum(c[k] for c in calls.values())
            for k in ("estimated_usd", "seconds", *USAGE)
        },
    )


def describe(rows):
    parts = policies(rows)
    result = summarize(parts)
    result["incremental"] = incremental(rows)
    result["self_on_same_flags"] = summarize(policies(rows, control=True))["policies"]
    checks = {}
    for arm in POLICIES:
        items = [r for r in parts if r["policy"] == arm]
        stats = result["policies"][arm]
        stats.update({k: sum(r[k] for r in items) for k in USAGE})
        if arm == "baseline":
            continue
        flagged = [r for r in items if r["decision"] == "flag"]
        checks[arm] = [r | dict(failed=not r["initial"], sample="low") for r in items]
        stats.update(
            generated_usd=sum(r["generate_estimated_usd"] for r in items),
            revision_usd=sum(r["repair_estimated_usd"] for r in flagged),
            median_check_s=statistics.median(
                r["generate_seconds"] + r["replay_s"] for r in items
            ),
            reference=Counter(r["reference"] for r in items),
            flagged_reference=Counter(r["reference"] for r in flagged),
            targeted_vs_self=Counter(
                str(r["passed"]) + "/" + str(r["self_passed"]) for r in flagged
            ),
            replay_after=Counter(r["targeted_check"] for r in flagged),
        )
    result["detection_delta"] = verification_stats.compare(
        checks["standard"], checks["boundary"]
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path, default=DATA)
    p.add_argument(
        "--export", type=Path, nargs=3, metavar=("REPAIRS", "ORIGINAL", "FRESH")
    )
    args = p.parse_args()
    if args.export:
        export(args.csv, *args.export)
    records = load(args.csv)
    report = {k: describe([r for r in records if r["cohort"] == k]) for k in COHORTS}
    report["pooled"] = describe(records)
    print(json.dumps(report, indent=2, allow_nan=False))
