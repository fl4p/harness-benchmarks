#!/usr/bin/env python3
"""Summarize paired plain/both rules trials across CSVs, excluding Django tasks.

Input CSVs must use the rules-35.csv schema. Every non-Django issue must have
three distinct rounds with one plain and one both trial per round, complete
meters, matching finite estimated/observed USD, and 0/1 grades. Output is JSON
with per-repository and overall totals, pooled and equal-repository comparisons,
and 10,000 fixed-seed stratified issue-bootstrap percentile intervals.
"""

import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import random
import sys

SEED = 20261218
DRAWS = 10000
ARMS = ("plain", "both")
REPS = ("1", "2", "3")
FIELDS = (
    "rep",
    "task",
    "arm",
    "passed",
    "status",
    "worker_s",
    "tests_modified",
    "patch_sha256",
    "first_sha256",
    "seconds",
    "tools",
    "requests",
    "metered",
    "input",
    "cached",
    "output",
    "reasoning",
    "estimated_usd",
    "observed_usd",
    "first_input",
    "labels",
    "label_words",
    "tool_turns",
    "multi",
    "opening_calls",
    "observed_input",
    "observed_cached",
    "observed_output",
)


def _uint(value, where, positive=False):
    if isinstance(value, bool):
        raise ValueError(f"{where} must be an integer")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str):
        text = value.strip()
        if not text or not text.isascii() or not text.isdigit():
            raise ValueError(f"{where} must be an integer")
        number = int(text)
    else:
        raise ValueError(f"{where} must be an integer")
    if number < 0 or (positive and number == 0):
        raise ValueError(f"{where} must be {'positive' if positive else 'nonnegative'}")
    return number


def _usd(value, where):
    if isinstance(value, bool):
        raise ValueError(f"{where} must be a finite nonnegative number")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError(f"{where} must be a finite nonnegative number")
        try:
            number = float(text)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"{where} must be a finite nonnegative number") from exc
    elif isinstance(value, (int, float)):
        number = float(value)
    else:
        raise ValueError(f"{where} must be a finite nonnegative number")
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{where} must be a finite nonnegative number")
    return number


def _coerce(raw_rows):
    if not isinstance(raw_rows, list) or not raw_rows:
        raise ValueError("no trial rows")
    prepared, seen = [], set()
    for index, row in enumerate(raw_rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{index}] must be a dict")
        missing = [key for key in FIELDS if key not in row]
        if missing:
            raise ValueError(f"rows[{index}] missing columns: {missing}")
        where = f"rows[{index}]"
        task = row["task"]
        if not isinstance(task, str) or not task.strip():
            raise ValueError(f"{where}[task] must be a nonempty string")
        if task.startswith("django__"):
            continue
        rep = row["rep"]
        if type(rep) is int:
            rep = str(rep)
        if not isinstance(rep, str) or rep not in REPS:
            raise ValueError(f"{where}[rep] must be one of {REPS}")
        arm = row["arm"]
        if arm not in ARMS:
            raise ValueError(f"{where}[arm] must be one of {ARMS}")
        passed = row["passed"]
        if isinstance(passed, str):
            text = passed.strip()
            if text not in ("0", "1"):
                raise ValueError(f"{where}[passed] must be 0 or 1")
            passed = int(text)
        elif type(passed) is int and passed in (0, 1):
            pass
        else:
            raise ValueError(f"{where}[passed] must be 0 or 1")
        requests = _uint(row["requests"], f"{where}[requests]", positive=True)
        metered = _uint(row["metered"], f"{where}[metered]")
        if metered != requests:
            raise ValueError(f"{where} incomplete meter: {metered}/{requests}")
        input_tokens = _uint(row["input"], f"{where}[input]")
        cached = _uint(row["cached"], f"{where}[cached]")
        output_tokens = _uint(row["output"], f"{where}[output]")
        reasoning = _uint(row["reasoning"], f"{where}[reasoning]")
        observed_input = _uint(row["observed_input"], f"{where}[observed_input]")
        observed_cached = _uint(row["observed_cached"], f"{where}[observed_cached]")
        observed_output = _uint(row["observed_output"], f"{where}[observed_output]")
        if cached > input_tokens or reasoning > output_tokens:
            raise ValueError(f"{where} inconsistent token meter")
        if (observed_input, observed_cached, observed_output) != (
            input_tokens,
            cached,
            output_tokens,
        ):
            raise ValueError(f"{where} observed tokens differ from meter")
        estimated = _usd(row["estimated_usd"], f"{where}[estimated_usd]")
        observed = _usd(row["observed_usd"], f"{where}[observed_usd]")
        if observed != estimated:
            raise ValueError(f"{where} observed_usd differs from estimated_usd")
        key = (task, rep, arm)
        if key in seen:
            raise ValueError(f"duplicate trial: {key}")
        seen.add(key)
        prepared.append(
            {
                "task": task,
                "repo": task.split("__", 1)[0],
                "rep": rep,
                "arm": arm,
                "passed": passed,
                "observed_usd": observed,
                "requests": requests,
                "metered": metered,
            }
        )
    if not prepared:
        raise ValueError("no non-Django trials")
    grouped = defaultdict(lambda: {arm: [] for arm in ARMS})
    for row in prepared:
        grouped[row["task"]][row["arm"]].append(row["rep"])
    for task in sorted(grouped):
        for arm in ARMS:
            reps = sorted(grouped[task][arm])
            if reps != list(REPS):
                raise ValueError(
                    f"incomplete paired trials for {task}/{arm}: reps {reps}"
                )
    return sorted(prepared, key=lambda r: (r["task"], r["rep"], r["arm"]))


def load(paths):
    raw_rows = []
    for path in paths:
        with Path(path).open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames is None:
                raise ValueError(f"{path}: missing header")
            if tuple(reader.fieldnames) != FIELDS:
                raise ValueError(f"{path}: CSV schema does not match rules-35.csv")
            for line, row in enumerate(reader, 2):
                if None in row or any(row.get(k) is None for k in FIELDS):
                    raise ValueError(f"{path}:{line}: wrong number of fields")
                raw_rows.append(row)
    _coerce(raw_rows)
    return raw_rows


def _arm_summary(rows):
    n = len(rows)
    passes = sum(row["passed"] for row in rows)
    usd = math.fsum(row["observed_usd"] for row in rows)
    if not math.isfinite(usd):
        raise ValueError("non-finite observed_usd total")
    cost_per_pass = usd / passes if passes else None
    return {
        "trials": n,
        "passes": passes,
        "pass_rate": passes / n,
        "observed_usd": usd,
        "total_usd": usd,
        "spend_per_attempt": usd / n,
        "cost_per_pass": cost_per_pass,
        "observed_usd_per_pass": cost_per_pass,
        "cost_per_pass_reason": None if cost_per_pass is not None else "zero_passes",
    }


def _cost_ratio(both_cost_per_pass, plain_cost_per_pass):
    if both_cost_per_pass is None or plain_cost_per_pass in (None, 0):
        return None
    ratio = both_cost_per_pass / plain_cost_per_pass
    return ratio if math.isfinite(ratio) else None


def _point_comparison(plain, both):
    reason = None
    if not plain["passes"] or not both["passes"]:
        reason = "zero_passes"
    elif plain["cost_per_pass"] in (None, 0):
        reason = "zero_plain_cost_per_pass"
    ratio = _cost_ratio(both["cost_per_pass"], plain["cost_per_pass"])
    difference = both["pass_rate"] - plain["pass_rate"]
    return {
        "cost_per_pass_ratio": ratio,
        "total_cost_per_pass_ratio": ratio,
        "ratio": ratio,
        "cost_per_pass_ratio_reason": reason,
        "pass_difference": difference,
        "pass_difference_pp": 100.0 * difference,
        "difference_pp": 100.0 * difference,
    }


def _quantile(ordered, probability):
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * probability
    low, high = math.floor(position), math.ceil(position)
    if low == high:
        return float(ordered[low])
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _ci95(values):
    if not values:
        return None
    ordered = sorted(values)
    return [_quantile(ordered, 0.025), _quantile(ordered, 0.975)]


def _comparison(plain, both, ratios, pass_diffs, zero_pass, draws):
    result = _point_comparison(plain, both)
    ratio = result["cost_per_pass_ratio"]
    ratio_ci = _ci95(ratios)
    diff_ci = _ci95(pass_diffs)
    result.update(
        {
            "cost_per_pass_pct_change": None
            if ratio is None
            else 100.0 * (ratio - 1.0),
            "cost_per_pass_ratio_ci95": ratio_ci,
            "ratio_ci95": ratio_ci,
            "cost_per_pass_pct_change_ci95": (
                None if not ratios else [100.0 * (value - 1.0) for value in ratio_ci]
            ),
            "pass_difference_ci95": diff_ci,
            "pass_difference_pp_ci95": (
                None if diff_ci is None else [100.0 * diff_ci[0], 100.0 * diff_ci[1]]
            ),
            "difference_pp_ci95": (
                None if diff_ci is None else [100.0 * diff_ci[0], 100.0 * diff_ci[1]]
            ),
            "bootstrap_draws": draws,
            "bootstrap_valid_draws": len(ratios),
            "bootstrap_undefined_draws": draws - len(ratios),
            "zero_pass_draws": zero_pass,
        }
    )
    return result


def summarize(raw_rows, draws=DRAWS, seed=SEED):
    if isinstance(draws, bool) or not isinstance(draws, int) or draws < 1:
        raise ValueError("draws must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    rows = _coerce(raw_rows)
    tasks = sorted({row["task"] for row in rows})
    grouped = defaultdict(lambda: {arm: [] for arm in ARMS})
    for row in rows:
        grouped[row["task"]][row["arm"]].append(row)
    repo_of = {task: task.split("__", 1)[0] for task in tasks}
    repos = sorted(set(repo_of.values()))
    repo_tasks = {repo: [t for t in tasks if repo_of[t] == repo] for repo in repos}

    repos_out = {}
    repo_stats = []
    for repo in repos:
        subset = [row for row in rows if row["repo"] == repo]
        plain = _arm_summary([r for r in subset if r["arm"] == "plain"])
        both = _arm_summary([r for r in subset if r["arm"] == "both"])
        repos_out[repo] = {
            "issues": len(repo_tasks[repo]),
            "plain": plain,
            "both": both,
            "both_vs_plain": _point_comparison(plain, both),
        }
        repo_stats.append((repo, len(repo_tasks[repo]), plain, both))

    plain_all = _arm_summary([r for r in rows if r["arm"] == "plain"])
    both_all = _arm_summary([r for r in rows if r["arm"] == "both"])
    overall = {"issues": len(tasks), "plain": plain_all, "both": both_all}

    def sensitivity_arm(index):
        mean_spend = math.fsum(
            stat[index]["spend_per_attempt"] for stat in repo_stats
        ) / len(repo_stats)
        mean_rate = math.fsum(stat[index]["pass_rate"] for stat in repo_stats) / len(
            repo_stats
        )
        cost_per_pass = mean_spend / mean_rate if mean_rate > 0 else None
        return {
            "mean_spend_per_attempt": mean_spend,
            "spend_per_attempt": mean_spend,
            "mean_pass_rate": mean_rate,
            "pass_rate": mean_rate,
            "passes": sum(stat[index]["passes"] for stat in repo_stats),
            "cost_per_pass": cost_per_pass,
            "cost_per_pass_reason": None
            if cost_per_pass is not None
            else "zero_passes",
        }

    sens_plain, sens_both = sensitivity_arm(2), sensitivity_arm(3)

    clusters = {
        repo: [
            (
                math.fsum(r["observed_usd"] for r in grouped[task]["plain"]),
                sum(r["passed"] for r in grouped[task]["plain"]),
                math.fsum(r["observed_usd"] for r in grouped[task]["both"]),
                sum(r["passed"] for r in grouped[task]["both"]),
            )
            for task in repo_tasks[repo]
        ]
        for repo in repos
    }
    rng = random.Random(seed)
    ratios, sens_ratios, diffs, sens_diffs = [], [], [], []
    zero = {"plain": 0, "both": 0, "either": 0}
    total_trials = 3 * len(tasks)
    for _ in range(draws):
        overall_plain = [0.0, 0]
        overall_both = [0.0, 0]
        sens_plain_spend = sens_plain_rate = 0.0
        sens_both_spend = sens_both_rate = 0.0
        for repo in repos:
            cells = clusters[repo]
            n = len(cells)
            repo_plain_cost = repo_both_cost = 0.0
            repo_plain_pass = repo_both_pass = 0
            for index in rng.choices(range(n), k=n):
                p_cost, p_pass, b_cost, b_pass = cells[index]
                repo_plain_cost += p_cost
                repo_plain_pass += p_pass
                repo_both_cost += b_cost
                repo_both_pass += b_pass
            overall_plain[0] += repo_plain_cost
            overall_plain[1] += repo_plain_pass
            overall_both[0] += repo_both_cost
            overall_both[1] += repo_both_pass
            trials = 3 * n
            sens_plain_spend += repo_plain_cost / trials
            sens_plain_rate += repo_plain_pass / trials
            sens_both_spend += repo_both_cost / trials
            sens_both_rate += repo_both_pass / trials
        if overall_plain[1] == 0:
            zero["plain"] += 1
        if overall_both[1] == 0:
            zero["both"] += 1
        if overall_plain[1] == 0 or overall_both[1] == 0:
            zero["either"] += 1
        diffs.append((overall_both[1] - overall_plain[1]) / total_trials)
        plain_cpp = overall_plain[0] / overall_plain[1] if overall_plain[1] else None
        both_cpp = overall_both[0] / overall_both[1] if overall_both[1] else None
        ratio = _cost_ratio(both_cpp, plain_cpp)
        if ratio is not None:
            ratios.append(ratio)

        r = len(repos)
        s_plain_spend, s_plain_rate = sens_plain_spend / r, sens_plain_rate / r
        s_both_spend, s_both_rate = sens_both_spend / r, sens_both_rate / r
        sens_diffs.append(s_both_rate - s_plain_rate)
        s_plain_cpp = s_plain_spend / s_plain_rate if s_plain_rate > 0 else None
        s_both_cpp = s_both_spend / s_both_rate if s_both_rate > 0 else None
        s_ratio = _cost_ratio(s_both_cpp, s_plain_cpp)
        if s_ratio is not None:
            sens_ratios.append(s_ratio)

    overall_cmp = _comparison(plain_all, both_all, ratios, diffs, dict(zero), draws)
    sens_cmp = _comparison(
        sens_plain, sens_both, sens_ratios, sens_diffs, dict(zero), draws
    )
    overall["both_vs_plain"] = overall_cmp
    sensitivity = {
        "name": "equal_repo_weight",
        "method": "average per-arm per-attempt spend and pass rates equally over repos before division",
        "repos": len(repos),
        "plain": sens_plain,
        "both": sens_both,
        "both_vs_plain": sens_cmp,
    }
    bootstrap = {
        "seed": seed,
        "draws": draws,
        "resample": "whole issues within each repo, keeping both arms and all three rounds",
        "zero_pass_draws": dict(zero),
        "overall": {
            "valid_cost_ratio_draws": len(ratios),
            "undefined_cost_ratio_draws": draws - len(ratios),
            "zero_pass_draws": dict(zero),
        },
        "sensitivity": {
            "valid_cost_ratio_draws": len(sens_ratios),
            "undefined_cost_ratio_draws": draws - len(sens_ratios),
            "zero_pass_draws": dict(zero),
        },
    }
    return {
        "seed": seed,
        "draws": draws,
        "design": {
            "arms": list(ARMS),
            "reps": list(REPS),
            "issues": len(tasks),
            "trials": 6 * len(tasks),
            "issues_per_repo": {repo: len(repo_tasks[repo]) for repo in repos},
        },
        "repos": repos_out,
        "overall": overall,
        "comparison": {"both_vs_plain": overall_cmp},
        "sensitivity": sensitivity,
        "equal_repo_weight": sensitivity,
        "bootstrap": bootstrap,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csvs", nargs="+", type=Path, help="trial CSV files")
    parser.add_argument("--draws", type=int, default=DRAWS)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    try:
        rows = load(args.csvs)
        result = summarize(rows, draws=args.draws, seed=args.seed)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
