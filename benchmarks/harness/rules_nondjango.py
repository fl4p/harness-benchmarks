"""Non-Django replication of the two-rule comparison. Run in its own process."""

import csv
import json
from pathlib import Path
import random
import sys

import rules_run as exp
import rules_report as report

SCREEN = exp.SCREEN.with_name("rules-nondjango-screen.csv")
original_manifest = exp.manifest


def load(parquet):
    prior = set(exp.base_load(parquet)) | set(exp.run.swe.ALL_9)
    with exp.SCREEN.open() as stream:
        prior.update(r["instance_id"] for r in csv.DictReader(stream))
    catalog = json.loads(exp.run.hs.CATALOG.read_text())
    with SCREEN.open() as stream:
        selected = [r for r in csv.DictReader(stream) if r["verified"] == "True"]
    ids = [r["instance_id"] for r in selected]
    if not ids or len(ids) != len(set(ids)) or prior.intersection(ids):
        raise ValueError("Invalid replication sample")
    rows = exp.run.swe.load_instances(parquet, ids)
    for r in selected:
        x = rows[r["instance_id"]]
        image = catalog["runtimes"][r["runtime"]]
        if (
            x["repo"] not in {"sympy/sympy", "sphinx-doc/sphinx", "pytest-dev/pytest"}
            or x["base_commit"] != r["base_commit"]
            or r["base_rc"] != "1"
            or r["gold_rc"] != "0"
            or not (
                str(len(x["fail_to_pass"]))
                == r["f2p"]
                == r["base_failed"]
                == r["gold_passed"]
            )
            or not (
                str(len(x["pass_to_pass"]))
                == r["p2p"]
                == r["base_preserved"]
                == r["gold_preserved"]
            )
        ):
            raise ValueError(f"Unverified controls {r['instance_id']}")
        x.update(
            image=image["image_id"],
            historical=True,
            image_reference=image["reference"],
            test_command=exp.run.hs.command(x),
        )
    return rows


def manifest(plan):
    data = original_manifest(plan)
    for p in (SCREEN, Path(__file__)):
        data["hashes"][p.name] = exp.run.hs.digest(p)
    return data


def swaps(values):
    rng = random.Random(2026121806)
    target = abs(sum(values))
    n = 200000
    extreme = sum(
        abs(sum(v if rng.getrandbits(1) else -v for v in values)) >= target
        for _ in range(n)
    )
    return (extreme + 1) / (n + 1)


def configure():
    exp.load = load
    exp.manifest = manifest
    exp.configure()


if __name__ == "__main__":
    configure()
    if sys.argv[1:2] == ["--report"]:
        rows = report.collect(Path(sys.argv[2]))
        if len(rows) > 38 * 6:
            report.probability = swaps
        result = report.summarize(rows)
        result["swap_method"] = "200000 simulated" if len(rows) > 38 * 6 else "exact"
        with Path(sys.argv[3]).open("x", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(rows[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        exp.run.main()
