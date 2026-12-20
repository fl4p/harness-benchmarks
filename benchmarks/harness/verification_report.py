"""Reproduce the verifier comparison from the published CSV, or export a frozen run."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import statistics
from repair_effort_report import USAGE

from verification_stats import summarize, compare

DATA = (
    Path(__file__).resolve().parents[2] / "docs/harness-samples/repair-verification.csv"
)
ARMS = ("public", "generated", "pi")


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, error):
    if not condition:
        raise ValueError(error)


def export(source, root, out):
    import verification_run as launch
    import verification_replay as replay
    import repair_effort_report as prior

    rows, patches = launch.material(source)
    meta = read(root / "experiment.json")
    require(meta == launch.manifest(rows), "launch fingerprint changed")
    require((root / "frozen.json").is_file(), "freeze before scoring")
    replay.freeze(root, rows, patches, meta)
    stamp = sha(root / "frozen.json")
    labels = {
        (r["task"], r["stage"]): r
        for r in prior.load_csv(prior.DATA)
        if r["stage"] in replay.STAGES
    }
    records = []
    for task in sorted(rows):
        diag = read(root / task / "diagnostics.json")
        require(diag["frozen"] == stamp, "diagnostics from different decisions")
        for sample in replay.STAGES:
            label = labels[task, sample]
            for arm in ARMS:
                gen = arm == "generated"
                pi = arm == "pi"
                public = arm == "public"
                folder = root / task / (sample if pi else "test")
                stats = {} if public else read(folder / "worker.json")["stats"]
                source_file = folder / "check.py"
                check_s = 0
                state = base = reference = witness = ""
                if pi:
                    decision = read(folder / "result.json")["decision"]
                    if decision == "flag":
                        check = diag["checks"][sample]
                        reference = check["reference"]["state"]
                        witness = check["candidate"]["state"]
                else:
                    test = read(root / task / (arm + ".json"))
                    trial = test["results"][sample]
                    base = test["base"]["state"]
                    state = trial["state"]
                    decision = trial["decision"]
                    check_s = trial["seconds"] + (test["base"]["seconds"] if gen else 0)
                    if public:
                        require(
                            base == "red"
                            and decision in ("flag", "clear")
                            and (decision == "clear")
                            == (label["visible_pass"] == "True"),
                            "public replay drift: " + task + " " + sample,
                        )
                    else:
                        reference = diag["checks"][arm]["reference"]["state"]
                records.append(
                    dict(
                        task=task,
                        sample=sample,
                        arm=arm,
                        patch=label["patch"],
                        failed=not label["passed"],
                        decision=decision,
                        usd=stats.get("estimated_usd", 0),
                        seconds=round(stats.get("seconds", 0) + check_s, 3),
                        client_s=stats.get("seconds", 0),
                        check_s=round(check_s, 3),
                        base=base,
                        candidate=state,
                        reference=reference,
                        witness=witness,
                        run_id=stats.get("run_id", ""),
                        system=stats.get("system_sha256", ""),
                        script=(
                            read(root / task / "public.json")["binding"]["script"]
                            if public
                            else sha(source_file)
                        ),
                        **{k: stats.get(k, 0) for k in USAGE},
                    )
                )
    validate(records)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    paths = [
        Path(replay.__file__),
        Path(replay.public.__file__),
        Path(__file__),
        Path(__file__).with_name("verification_stats.py"),
    ]
    meta.update(
        csv=sha(out),
        frozen=stamp,
        analysis={p.name: sha(p) for p in paths},
        diagnostics={t: sha(root / t / "diagnostics.json") for t in rows},
    )
    launch.write_json(out.with_suffix(".json"), meta)


def validate(records):
    labels = {}
    unique = {}
    for arm in ARMS:
        subset = [r for r in records if r["arm"] == arm]
        require(len(subset) == 72, "incomplete arm")
        summarize(subset)
        for r in subset:
            key = r["task"], r["sample"]
            require(r["sample"] in ("low", "high"), "sample")
            truth = r["failed"], r["patch"]
            require(labels.setdefault(key, truth) == truth, "label or patch changed")
            if arm != "public":
                launch = (key[0], "test" if arm == "generated" else key[1])
                identity = tuple(
                    r[k]
                    for k in ("run_id", "usd", "client_s", "script", "system", *USAGE)
                )
                require(
                    identity[0] and unique.setdefault(launch, identity) == identity,
                    "inconsistent worker",
                )
    require(
        len(records) == 216 and len(labels) == 72 and len({t for t, _ in labels}) == 36,
        "cohort",
    )
    require(
        len(unique) == len(set(v[0] for v in unique.values())) == 108, "reused worker"
    )


def load(path=DATA):
    require(sha(path) == read(path.with_suffix(".json"))["csv"], "changed CSV")
    with path.open(newline="") as fp:
        records = list(csv.DictReader(fp))
    for r in records:
        require(r["failed"] in ("True", "False"), "missing score")
        r["failed"] = r["failed"] == "True"
        for k in USAGE:
            r[k] = int(r[k])
        for k in ("usd", "seconds", "client_s", "check_s"):
            r[k] = float(r[k])
    validate(records)
    return records


def usage_summary(rows):
    # All rows carry standalone costs. Count shared generators once in cohort totals.
    runs = {r["run_id"]: r for r in rows if r["run_id"]}
    usage = {k: sum(r[k] for r in runs.values()) for k in USAGE}
    result = summarize(rows)
    spent = sum(r["usd"] for r in runs.values())
    result.update(
        usd=spent,
        usd_per_hit=spent / result["tp"] if result["tp"] else None,
        usd_per_new_issue=statistics.mean(r["usd"] for r in rows) if rows else None,
        launches=len(runs),
        **usage,
    )
    return result


def aggregate(records):
    arms = {arm: [r for r in records if r["arm"] == arm] for arm in ARMS}
    results = {arm: usage_summary(rows) for arm, rows in arms.items()}
    for arm, rows in arms.items():
        results[arm]["by_sample"] = {
            k: usage_summary([r for r in rows if r["sample"] == k])
            for k in ("low", "high")
        }
    # Conditional replay on patches the existing public check accepted.
    clean = {
        (r["task"], r["sample"]) for r in arms["public"] if r["decision"] == "clear"
    }
    for arm in ("generated", "pi"):
        extra = [r for r in arms[arm] if (r["task"], r["sample"]) in clean]
        results[arm]["after_public_pass"] = usage_summary(extra)
    for a, b in (("public", "generated"), ("public", "pi"), ("generated", "pi")):
        results[b + "_vs_" + a] = compare(arms[a], arms[b])
    results["reference_checks"] = {
        "generated_by_issue": dict(
            Counter(r["reference"] for r in arms["generated"] if r["sample"] == "low")
        ),
        "pi_by_alarm": dict(
            Counter(
                "/".join(
                    (
                        "failed" if r["failed"] else "passed",
                        r["witness"],
                        r["reference"],
                    )
                )
                for r in arms["pi"]
                if r["decision"] == "flag"
            )
        ),
    }
    decisions = {(r["task"], r["sample"]): [] for r in arms["public"]}
    for r in records:
        decisions[r["task"], r["sample"]].append(r["decision"])
    results["all_clear"] = dict(
        Counter(
            "failed" if r["failed"] else "passed"
            for r in arms["public"]
            if all(d == "clear" for d in decisions[r["task"], r["sample"]])
        )
    )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", nargs=2, type=Path, metavar=("REPAIRS", "RUN"))
    parser.add_argument("--csv", type=Path, default=DATA)
    args = parser.parse_args()
    if args.export:
        export(*args.export, args.csv)
    print(json.dumps(aggregate(load(args.csv)), indent=2, allow_nan=False))
