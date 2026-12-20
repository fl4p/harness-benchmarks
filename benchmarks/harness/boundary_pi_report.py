"""Summarize the supplemental Pi run against the previously published low-patch reviews."""

import argparse
import csv
import json
from pathlib import Path
import statistics

from boundary_report import DATA, digest, metrics, read, require
import repair_effort_report as prior
import verification_report as previous
from verification_stats import compare, summarize


TABLE = DATA.with_name("repair-boundary-pi.csv")


def export(out, source, root):
    import boundary_pi_recovery as trial
    import boundary_revise as revise
    from repair_effort import write_json

    rows, patches, meta = trial.pi.experiment(source, root)
    calls = trial.decisions(root, rows, patches, meta)
    revise.frozen(root, source, rows, calls)
    frozen = digest(root / "frozen.json")
    # Reviewers get issue-only records. Load the grader's full cases after freeze.
    cases = trial.pi.run.cohort("original")
    records = []
    grades = {}
    for task, inst in sorted(rows.items()):
        folder = root / task
        decision, stats = trial.pi.check(folder, inst, patches[task], meta)
        proof = read(folder / "replay.json")
        check = proof["candidate"]
        g = read(folder / "grade.json")
        require(g["frozen"] == frozen, "changed grades")
        grades[task] = digest(folder / "grade.json")
        revised = proof["decision"] == "flag"
        arms = {"pi", "self"} if revised else set()
        require(
            set(g["scores"]) == arms
            and set(g["checks"]) == arms | ({"reference"} if check else set()),
            "missing diagnostics",
        )
        for r in g["checks"].values():
            revise.route.validate_trial(r)
        record = dict(
            task=task,
            patch=trial.replay.digest(patches[task]),
            decision=decision,
            gate=proof["decision"],
            witness=check["state"] if check else "",
            reference=g["checks"].get("reference", {}).get("state", ""),
            replay_s=round(check["seconds"] + check.get("repeat_s", 0), 3)
            if check
            else 0,
            **metrics("review", stats),
        )
        for arm in ("pi", "self"):
            stats = {}
            if revised:
                info, stats = revise.revision(root, source, inst, arm)
                result = g["scores"][arm]
                raw = result["raw"]
                require(
                    not raw["infrastructure_error"]
                    and info["patch_sha256"] == result["patch"]
                    and raw["f2p_total"] == len(cases[task]["fail_to_pass"])
                    and raw["p2p_total"] == len(cases[task]["pass_to_pass"])
                    and raw["passed"]
                    == bool(
                        raw["apply_ok"]
                        and not raw["empty_patch"]
                        and raw["returncode"] == 0
                        and raw["f2p_passed"] == raw["f2p_total"]
                        and raw["p2p_passed"] == raw["p2p_total"]
                    )
                    and result["passed"]
                    == bool(raw["passed"] and not info["tests_modified"]),
                    "changed grade",
                )
            record.update(metrics(arm, stats))
            record[arm + "_passed"] = g["scores"][arm]["passed"] if revised else ""
            record[arm + "_patch"] = g["scores"][arm]["patch"] if revised else ""
            record[arm + "_check"] = g["checks"][arm]["state"] if revised else ""
        records.append(record)
    trial.decisions(root, rows, patches, meta)
    revise.frozen(root, source, rows, calls)
    out.parent.mkdir(exist_ok=True, parents=True)
    with out.open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=records[0], lineterminator="\n")
        w.writeheader()
        w.writerows(records)
    write_json(
        out.with_suffix(".json"),
        dict(
            experiment=meta,
            frozen=frozen,
            csv=digest(out),
            previous=digest(previous.DATA),
            grades=grades,
            analysis={
                p.name: digest(p)
                for p in [
                    Path(__file__),
                    Path(trial.__file__),
                    Path(revise.__file__),
                    Path(trial.grade.__file__),
                ]
            },
        ),
    )


def analyze(path=TABLE):
    m = read(path.with_suffix(".json"))
    require(
        digest(path) == m["csv"]
        and digest(previous.DATA) == m["previous"]
        and digest(prior.DATA) == m["experiment"]["attempts"],
        "changed Pi data",
    )
    old = {
        r["task"]: r
        for r in previous.load()
        if r["sample"] == "low" and r["arm"] == "pi"
    }
    initial = {r["task"]: r for r in prior.load_csv(prior.DATA) if r["stage"] == "low"}
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    require(
        len(rows) == len(old) == 36 and {r["task"] for r in rows} == set(old),
        "incomplete Pi cohort",
    )
    raw, gate = [], []
    existing = {
        r["run_id"] for r in previous.load() + prior.load_csv(prior.DATA) if r["run_id"]
    }
    runs = set()
    for r in rows:
        t = r["task"]
        a = old[t]
        require(
            a["patch"] == r["patch"] == initial[t]["patch"]
            and a["failed"] != initial[t]["passed"],
            "wrong Pi patch",
        )
        flagged = r["decision"] == "flag"
        routed = flagged and r["witness"] == "red"
        require(
            bool(r["witness"]) == flagged
            and r["gate"] == ("unknown" if flagged and not routed else r["decision"]),
            "invalid witness",
        )
        for k in ("review", "pi", "self"):
            uid = r[k + "_run_id"]
            needed = k == "review" or routed
            require(
                bool(uid) == needed and uid not in runs and uid not in existing,
                "missing or repeated Pi workflow launch",
            )
            if needed:
                runs.add(uid)
                require(
                    float(r[k + "_estimated_usd"]) > 0 and float(r[k + "_seconds"]) > 0,
                    "invalid cost or time",
                )
            else:
                require(
                    all(r[field] == str(v) for field, v in metrics(k, {}).items()),
                    "unused Pi metrics",
                )
            if k != "review":
                require(
                    r[k + "_passed"] in (("True", "False") if routed else ("",)),
                    "invalid revision label",
                )
        raw.append(
            a
            | dict(
                decision=r["decision"],
                seconds=float(r["review_seconds"]),
                usd=float(r["review_estimated_usd"]),
            )
        )
        gate.append(
            raw[-1]
            | dict(
                decision=r["gate"], seconds=raw[-1]["seconds"] + float(r["replay_s"])
            )
        )
    result = dict(
        previous=summarize(old.values()),
        current=summarize(raw),
        paired=compare(old.values(), raw),
        routed=summarize(gate),
        launches=len(runs),
        incremental_usd=sum(
            float(r[k + "_estimated_usd"])
            for r in rows
            for k in ("review", "pi", "self")
        ),
    )
    for k in ("pi", "self"):
        accepted = []
        usd = 0
        latency = []
        for r, review in zip(rows, gate):
            b = initial[r["task"]]
            after = r[k + "_passed"] == "True" if r["gate"] == "flag" else b["passed"]
            accepted.append((b["passed"], after))
            usd += b["estimated_usd"] + review["usd"] + float(r[k + "_estimated_usd"])
            latency.append(b["seconds"] + review["seconds"] + float(r[k + "_seconds"]))
        passed = sum(o for _, o in accepted)
        result[k] = dict(
            passed=passed,
            recovered=accepted.count((False, True)),
            regressed=accepted.count((True, False)),
            usd=usd,
            usd_per_pass=usd / passed if passed else None,
            median_s=statistics.median(latency),
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path, default=TABLE)
    p.add_argument("--export", type=Path, nargs=2, metavar=("REPAIRS", "RUN"))
    args = p.parse_args()
    if args.export:
        export(args.csv, *args.export)
    print(json.dumps(analyze(args.csv), indent=2, allow_nan=False))
