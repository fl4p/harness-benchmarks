"""Compare DeepSeek-V4.1-Flash harness usage with pi on matched tasks.

Standalone stdlib CLI reading a harness-hub v0.1.18 ``trials.csv.gz`` and
writing a CSV summary to stdout. These are descriptive paired associations on
observed tasks, not estimates of causal harness effects.

Scored attempts (non-empty ``attempt``) for ``DeepSeek-V4.1-Flash`` are grouped
by effort and benchmark. Each non-pi harness is compared with pi on tasks
present for both. The primary stratum keeps tasks where both sides passed all
three of three scored attempts; the secondary stratum keeps every matched task.
Each task contributes its mean per-trial value, so matched tasks are weighted
equally within a stratum. Differences are harness minus pi.
"""

import csv
import gzip
import sys
from collections import defaultdict, namedtuple

TARGET_MODEL = "DeepSeek-V4.1-Flash"
REFERENCE_HARNESS = "pi"
UNCACHED_USD_PER_MILLION = 0.13
CACHED_USD_PER_MILLION = 0.002
OUTPUT_USD_PER_MILLION = 0.59

Trial = namedtuple(
    "Trial",
    (
        "cost_usd",
        "passed",
        "calls",
        "uncached_input_tokens",
        "cached_input_tokens",
        "output_tokens",
    ),
)
Means = namedtuple(
    "Means",
    (
        "cost_usd",
        "calls",
        "uncached_input_tokens",
        "cached_input_tokens",
        "output_tokens",
    ),
)

COLUMNS = (
    "effort",
    "benchmark",
    "harness",
    "stratum",
    "matched_tasks",
    "harness_cost_usd_mean",
    "pi_cost_usd_mean",
    "cost_usd_diff",
    "calls_diff",
    "uncached_input_tokens_diff",
    "cached_input_tokens_diff",
    "output_tokens_diff",
    "uncached_input_usd_diff",
    "cached_input_usd_diff",
    "output_usd_diff",
    "repriced_usd_diff",
)

STRATA = ("both_3of3_pass", "all_tasks")


def _int_field(row, key):
    raw = (row.get(key) or "").strip()
    return int(raw) if raw else 0


def _is_target_model(model):
    return model.strip().rsplit("/", 1)[-1] == TARGET_MODEL


def load_groups(path):
    """Return (effort, benchmark) -> harness -> task -> list of scored Trials."""
    groups = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if not (row.get("attempt") or "").strip():
                continue
            if not _is_target_model(row.get("model") or ""):
                continue
            input_tokens = _int_field(row, "input_tokens")
            cached_tokens = _int_field(row, "cached_tokens")
            trial = Trial(
                cost_usd=float(row["cost_usd"]),
                passed=(row.get("verdict") or "").strip() == "pass",
                calls=_int_field(row, "calls"),
                uncached_input_tokens=input_tokens - cached_tokens,
                cached_input_tokens=cached_tokens,
                output_tokens=_int_field(row, "output_tokens"),
            )
            effort = (row.get("effort") or "").strip()
            benchmark = (row.get("benchmark") or "").strip()
            harness = (row.get("harness") or "").strip()
            task = (row.get("task") or "").strip()
            groups[(effort, benchmark)][harness][task].append(trial)
    return groups


def _task_means(trials):
    count = len(trials)
    return Means(
        cost_usd=sum(trial.cost_usd for trial in trials) / count,
        calls=sum(trial.calls for trial in trials) / count,
        uncached_input_tokens=sum(trial.uncached_input_tokens for trial in trials)
        / count,
        cached_input_tokens=sum(trial.cached_input_tokens for trial in trials) / count,
        output_tokens=sum(trial.output_tokens for trial in trials) / count,
    )


def _mean(values):
    return sum(values) / len(values)


def _is_three_of_three(trials):
    return len(trials) == 3 and sum(trial.passed for trial in trials) == 3


def _format(value, places):
    return f"{value:.{places}f}"


def _comparison_row(effort, benchmark, harness, stratum, harness_means, pi_means):
    harness_cost = _mean([means.cost_usd for means in harness_means])
    pi_cost = _mean([means.cost_usd for means in pi_means])
    cost_diff = harness_cost - pi_cost
    calls_diff = _mean([means.calls for means in harness_means]) - _mean(
        [means.calls for means in pi_means]
    )
    uncached_diff = _mean(
        [means.uncached_input_tokens for means in harness_means]
    ) - _mean([means.uncached_input_tokens for means in pi_means])
    cached_diff = _mean([means.cached_input_tokens for means in harness_means]) - _mean(
        [means.cached_input_tokens for means in pi_means]
    )
    output_diff = _mean([means.output_tokens for means in harness_means]) - _mean(
        [means.output_tokens for means in pi_means]
    )

    uncached_usd_diff = uncached_diff * UNCACHED_USD_PER_MILLION / 1_000_000
    cached_usd_diff = cached_diff * CACHED_USD_PER_MILLION / 1_000_000
    output_usd_diff = output_diff * OUTPUT_USD_PER_MILLION / 1_000_000
    repriced_usd_diff = uncached_usd_diff + cached_usd_diff + output_usd_diff

    return {
        "effort": effort,
        "benchmark": benchmark,
        "harness": harness,
        "stratum": stratum,
        "matched_tasks": len(harness_means),
        "harness_cost_usd_mean": _format(harness_cost, 6),
        "pi_cost_usd_mean": _format(pi_cost, 6),
        "cost_usd_diff": _format(cost_diff, 6),
        "calls_diff": _format(calls_diff, 6),
        "uncached_input_tokens_diff": _format(uncached_diff, 6),
        "cached_input_tokens_diff": _format(cached_diff, 6),
        "output_tokens_diff": _format(output_diff, 6),
        "uncached_input_usd_diff": _format(uncached_usd_diff, 9),
        "cached_input_usd_diff": _format(cached_usd_diff, 9),
        "output_usd_diff": _format(output_usd_diff, 9),
        "repriced_usd_diff": _format(repriced_usd_diff, 9),
    }


def build_rows(groups):
    rows = []
    for effort, benchmark in sorted(groups):
        harnesses = groups[(effort, benchmark)]
        if REFERENCE_HARNESS not in harnesses:
            continue
        pi_tasks = harnesses[REFERENCE_HARNESS]
        for harness in sorted(name for name in harnesses if name != REFERENCE_HARNESS):
            harness_tasks = harnesses[harness]
            matched = sorted(set(harness_tasks) & set(pi_tasks))
            if not matched:
                continue
            both_three_of_three = [
                task
                for task in matched
                if _is_three_of_three(harness_tasks[task])
                and _is_three_of_three(pi_tasks[task])
            ]
            for stratum, tasks in zip(STRATA, (both_three_of_three, matched)):
                if not tasks:
                    continue
                rows.append(
                    _comparison_row(
                        effort,
                        benchmark,
                        harness,
                        stratum,
                        [_task_means(harness_tasks[task]) for task in tasks],
                        [_task_means(pi_tasks[task]) for task in tasks],
                    )
                )
    return rows


def main(argv):
    if len(argv) != 2:
        print(f"usage: {argv[0]} /path/to/trials.csv.gz", file=sys.stderr)
        return 2
    groups = load_groups(argv[1])
    writer = csv.DictWriter(sys.stdout, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(build_rows(groups))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
