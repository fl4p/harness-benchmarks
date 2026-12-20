"""Summarize paired worker recovery policies from a launch CSV."""

import argparse
import csv
import hashlib
import json
from dataclasses import dataclass
from fractions import Fraction
from math import comb, isfinite
from pathlib import Path

COLUMNS = (
    "task",
    "stage",
    "passed",
    "usd",
    "seconds",
    "tools",
    "requests",
    "uncached",
    "cached",
    "output",
    "reasoning",
)
STAGES = (
    "low",
    "high",
    "blind-low",
    "blind-high",
    "repeat",
    "feedback",
    "review",
    "revision",
)
POLICIES = (
    ("low only", "low", ()),
    ("high only", "high", ()),
    ("low->blind-low", "low", ("blind-low",)),
    ("low->blind-high", "low", ("blind-high",)),
    ("high->repeat", "high", ("repeat",)),
    ("high->feedback", "high", ("feedback",)),
    ("high->review+revision", "high", ("review", "revision")),
)
COMPARISONS = (
    ("low->blind-high", "high->repeat"),
    ("low only", "high only"),
    ("low->blind-low", "low->blind-high"),
    ("high->feedback", "high->repeat"),
    ("high->review+revision", "high->repeat"),
    ("high->review+revision", "high->feedback"),
)


@dataclass(frozen=True)
class Launch:
    task: str
    stage: str
    passed: bool | None
    usd: float
    seconds: float
    tools: int
    requests: int
    uncached: int
    cached: int
    output: int
    reasoning: int


@dataclass(frozen=True)
class PolicyResult:
    passed: bool
    initial_passed: bool
    usd: float
    seconds: float
    tools: int
    incremental_usd: float


def _nonnegative_float(raw, name, where):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"Bad {name} for {where}") from None
    if not isfinite(value) or value < 0:
        raise ValueError(f"Bad {name} for {where}")
    return value


def _nonnegative_int(raw, name, where):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"Bad {name} for {where}") from None
    if value < 0:
        raise ValueError(f"Bad {name} for {where}")
    return value


def parse_row(raw):
    task = (raw.get("task") or "").strip()
    stage = (raw.get("stage") or "").strip()
    where = (task or "<blank task>", stage or "<blank stage>")
    if not task:
        raise ValueError("Missing task")
    if stage not in STAGES:
        raise ValueError(f"Unknown stage for {where}")
    passed_raw = raw.get("passed")
    passed_raw = "" if passed_raw is None else passed_raw.strip()
    if stage == "review":
        if passed_raw != "":
            raise ValueError(f"Review must have blank passed for {where}")
        passed = None
    else:
        if passed_raw not in ("0", "1"):
            raise ValueError(f"Bad passed for {where}")
        passed = passed_raw == "1"
    counts = {
        name: _nonnegative_int(raw.get(name), name, where)
        for name in ("tools", "requests", "uncached", "cached", "output", "reasoning")
    }
    if not counts["requests"] or counts["reasoning"] > counts["output"]:
        raise ValueError(f"Inconsistent usage for {where}")
    return Launch(
        task=task,
        stage=stage,
        passed=passed,
        usd=_nonnegative_float(raw.get("usd"), "usd", where),
        seconds=_nonnegative_float(raw.get("seconds"), "seconds", where),
        **counts,
    )


def parse_rows(raw_rows):
    launches = {}
    for raw in raw_rows:
        launch = parse_row(raw)
        key = (launch.task, launch.stage)
        if key in launches:
            raise ValueError(f"Duplicate branch: {launch.task} {launch.stage}")
        launches[key] = launch
    return launches


def load(path):
    with Path(path).open(newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError("Empty CSV")
        missing = [name for name in COLUMNS if name not in reader.fieldnames]
        if missing:
            raise ValueError("Missing columns: " + ", ".join(missing))
        return parse_rows(reader)


def exact_sign_p(wins, losses):
    n = wins + losses
    if not n:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(wins, losses) + 1))
    return float(min(Fraction(1), Fraction(2 * tail, 1 << n)))


def evaluate_policy(launches, initial, recovery):
    results = {}
    for task in sorted({task for task, _ in launches}):
        first = launches[task, initial]
        attempts = [] if first.passed else [launches[task, stage] for stage in recovery]
        extra_usd = sum(row.usd for row in attempts)
        results[task] = PolicyResult(
            passed=attempts[-1].passed if attempts else first.passed,
            initial_passed=first.passed,
            usd=first.usd + extra_usd,
            seconds=first.seconds + sum(row.seconds for row in attempts),
            tools=first.tools + sum(row.tools for row in attempts),
            incremental_usd=extra_usd,
        )
    return results


def evaluate(launches):
    complete(launches)
    return {
        name: evaluate_policy(launches, initial, recovery)
        for name, initial, recovery in POLICIES
    }


def summarize(results_by_policy):
    summaries = []
    for name, _, _ in POLICIES:
        results = list(results_by_policy[name].values())
        passes = sum(int(result.passed) for result in results)
        usd = sum(result.usd for result in results)
        seconds = sum(result.seconds for result in results)
        tools = sum(result.tools for result in results)
        recoveries = sum(
            int(not result.initial_passed and result.passed) for result in results
        )
        incremental_usd = sum(result.incremental_usd for result in results)
        summaries.append(
            dict(
                policy=name,
                tasks=len(results),
                passes=passes,
                usd=usd,
                seconds=seconds,
                tools=tools,
                usd_per_pass=usd / passes if passes else None,
                seconds_per_pass=seconds / passes if passes else None,
                tools_per_pass=tools / passes if passes else None,
                recoveries=recoveries,
                incremental_usd=incremental_usd,
                incremental_usd_per_recovery=(
                    incremental_usd / recoveries if recoveries else None
                ),
            )
        )
    return summaries


def comparisons(results_by_policy):
    rows = []
    for left_name, right_name in COMPARISONS:
        left = results_by_policy[left_name]
        right = results_by_policy[right_name]
        common = sorted(set(left) & set(right))
        left_only = sum(
            int(left[task].passed and not right[task].passed) for task in common
        )
        right_only = sum(
            int(not left[task].passed and right[task].passed) for task in common
        )
        rows.append(
            dict(
                comparison=f"{left_name} vs {right_name}",
                tasks=len(common),
                left_only=left_only,
                right_only=right_only,
                discordant=left_only + right_only,
                exact_p=exact_sign_p(left_only, right_only) if common else None,
            )
        )
    return rows


def _fmt(value, digits=4):
    return "—" if value is None else f"{value:.{digits}f}"


def markdown(summaries, pairs):
    lines = [
        "| Policy | Tasks | Passes | USD | Seconds | Tools | USD/pass | Sec/pass | Tools/pass | Inc recoveries | Inc USD | Inc USD/recovery |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in summaries:
        lines.append(
            "| "
            + " | ".join(
                (
                    row["policy"],
                    str(row["tasks"]),
                    str(row["passes"]),
                    _fmt(row["usd"]),
                    _fmt(row["seconds"], 1),
                    str(row["tools"]),
                    _fmt(row["usd_per_pass"]),
                    _fmt(row["seconds_per_pass"], 1),
                    _fmt(row["tools_per_pass"], 2),
                    str(row["recoveries"]),
                    _fmt(row["incremental_usd"]),
                    _fmt(row["incremental_usd_per_recovery"]),
                )
            )
            + " |"
        )
    lines.extend(
        (
            "",
            "| Comparison | Paired | A only | B only | Discordant | Exact p |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        )
    )
    for row in pairs:
        lines.append(
            "| "
            + " | ".join(
                (
                    row["comparison"],
                    str(row["tasks"]),
                    str(row["left_only"]),
                    str(row["right_only"]),
                    str(row["discordant"]),
                    _fmt(row["exact_p"], 4),
                )
            )
            + " |"
        )
    return "\n".join(lines)


def complete(launches, *, expected_tasks=None):
    tasks = {task for task, _ in launches}
    if expected_tasks is not None and tasks != set(expected_tasks):
        raise ValueError("Missing or unexpected task")
    expected = {(task, stage) for task in tasks for stage in ("low", "high")}
    if not tasks or not expected <= launches.keys():
        raise ValueError("Missing first attempts")
    for task in tasks:
        for _, initial, recovery in POLICIES:
            if not launches[task, initial].passed:
                expected.update((task, stage) for stage in recovery)
    if launches.keys() != expected:
        raise ValueError("Missing or unexpected continuation")


def report(launches):
    results = evaluate(launches)
    return markdown(summarize(results), comparisons(results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.csv.with_suffix(".json").read_bytes())
    if hashlib.sha256(args.csv.read_bytes()).hexdigest() != manifest["csv"]:
        raise ValueError("CSV fingerprint mismatch")
    launches = load(args.csv)
    tasks = {task for task, _ in launches}
    if tasks != manifest["tasks"].keys() or len(tasks) != 21:
        raise ValueError("Incomplete benchmark")
    print(report(launches))


if __name__ == "__main__":
    main()
