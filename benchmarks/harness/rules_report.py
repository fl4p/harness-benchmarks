"""Export and summarize the plain versus compact-both decision-rule trial."""

import argparse
from collections import defaultdict
from decimal import Decimal
from field_randomization import probability
import csv
import json
from pathlib import Path

import field_effects
import field_report
from four_report import METRICS
import rules_run as exp

ARMS = ("plain", "both")
COMPARISONS = (("both_vs_plain", "both", "plain", "primary"),)


def summarize(rows):
    result = field_effects.summarize(
        rows,
        arms=ARMS,
        comparisons_spec=COMPARISONS,
    )
    for arm in ARMS:
        part = [row for row in rows if row["arm"] == arm]
        result["raw_totals"][arm].update(
            labels=sum(row["labels"] for row in part),
            multi=sum(row["multi"] for row in part),
            tool_turns=sum(row["tool_turns"] for row in part),
            extra=sum(row["tools"] - row["tool_turns"] for row in part),
            unmetered=sum(row["requests"] - row["metered"] for row in part),
        )
    # Under a paired label swap, pooled spend and pass count are fixed.
    score = defaultdict(int)
    dollars = sum(Decimal(str(r["observed_usd"])) for r in rows)
    passes = sum(int(r["passed"]) for r in rows)
    for r in rows:
        signed = passes * Decimal(str(r["observed_usd"])) - dollars * int(r["passed"])
        score[r["task"]] += (1 if r["arm"] == "both" else -1) * int(signed * 10**9)
    result["cost_swap_p"] = (
        probability(list(score.values()))
        if all(
            result["raw_totals"][a]["passes"]
            and not result["raw_totals"][a]["unmetered"]
            for a in ARMS
        )
        else None
    )
    return result


def collect(root):
    exp.configure()
    instances = exp.load(exp.run.swe.DEFAULT_PARQUET)
    plan = list(exp.schedule(instances))
    if json.loads((root / "manifest.json").read_text()) != exp.manifest(plan):
        raise ValueError("Manifest drift")
    rows = []
    for key in plan:
        rep, task, arm = key
        folder = root / str(rep) / task / arm
        row = exp.run.verified(folder, key)
        inst = instances[task]
        brief = exp.run.swe.PROMPT_CONTAINER_TMPL.format(
            repo=inst["repo"],
            instance_id=task,
            problem_statement=inst["problem_statement"],
        )
        if (folder / "task.txt").read_text() != exp.run.PREFIX + brief.replace(
            "\r\n", "\n"
        ).rstrip():
            raise ValueError(f"Different task {key}")
        stats = row["stats"]
        rows.append(
            dict(
                rep=rep,
                task=task,
                arm=arm,
                passed=int(row["passed"]),
                status=row["status"],
                worker_s=row["worker_s"],
                tests_modified=row["tests_modified"],
                patch_sha256=row["patch_sha256"],
                first_sha256=row["wire"]["first_request"],
                **{k: stats[k] for k in METRICS},
                **field_report.trace(stats),
            )
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    rows = collect(args.root)
    result = summarize(rows)
    overlap = {"django__django-15957", "sphinx-doc__sphinx-9602"}
    result["excluding_prior_workers"] = summarize(
        [r for r in rows if r["task"] not in overlap]
    )
    with args.csv.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(result, indent=2, allow_nan=False))
