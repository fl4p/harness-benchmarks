"""Summarize paired stock vs brief benchmark results from a CSV file."""

import argparse
from collections import Counter
import csv
from math import isfinite
from pathlib import Path
from statistics import median as std_median

COLUMNS = (
    "repo",
    "task",
    "round",
    "arm",
    "passed",
    "public",
    "hidden",
    "seconds",
    "tools",
    "output",
    "estimated_usd",
)
ARMS = ("stock", "brief")
ROUNDS = (1, 2, 3)


def _flag(raw, name, where):
    value = "" if raw is None else raw.strip().lower()
    if value in ("1", "true"):
        return True
    if value in ("0", "false"):
        return False
    raise ValueError(f"Bad {name} for {where}")


def _nonnegative(raw, name, where):
    if raw is None or not str(raw).strip():
        raise ValueError(f"Bad {name} for {where}")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"Bad {name} for {where}") from None
    if not isfinite(value) or value < 0:
        raise ValueError(f"Bad {name} for {where}")
    return value


def _integer(raw, name, where):
    value = _nonnegative(raw, name, where)
    if not value.is_integer():
        raise ValueError(f"Bad {name} for {where}")
    return int(value)


def _round(raw, where):
    value = "" if raw is None else raw.strip()
    if value not in ("1", "2", "3"):
        raise ValueError(f"Bad round for {where}")
    return int(value)


def load(path):
    """Read and validate one row per task, arm and round."""
    with Path(path).open(newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError("Empty CSV")
        missing = [name for name in COLUMNS if name not in reader.fieldnames]
        if missing:
            raise ValueError("Missing columns: " + ", ".join(missing))
        rows = {}
        for raw in reader:
            repo = (raw.get("repo") or "").strip()
            task = (raw.get("task") or "").strip()
            arm = (raw.get("arm") or "").strip()
            where = f"{repo or '?'}/{task or '?'} {arm or '?'}"
            if not repo or not task or not arm:
                raise ValueError(f"Missing repo, task or arm for {where}")
            if arm not in ARMS:
                raise ValueError(f"Unknown arm {arm!r} for {where}")
            rnd = _round(raw.get("round"), where)
            where = f"{repo}/{task} {arm} round {rnd}"
            key = (repo, task, arm, rnd)
            if key in rows:
                raise ValueError(f"Duplicate row for {where}")
            passed = _flag(raw.get("passed"), "passed", where)
            public = _flag(raw.get("public"), "public", where)
            hidden = _flag(raw.get("hidden"), "hidden", where)
            rows[key] = dict(
                repo=repo,
                task=task,
                arm=arm,
                round=rnd,
                passed=passed,
                public=public,
                hidden=hidden,
                strict=passed and public and hidden,
                seconds=_nonnegative(raw.get("seconds"), "seconds", where),
                tools=_integer(raw.get("tools"), "tools", where),
                output=_integer(raw.get("output"), "output", where),
                estimated_usd=_nonnegative(
                    raw.get("estimated_usd"), "estimated_usd", where
                ),
            )
    if not rows:
        raise ValueError("CSV has no data rows")
    seen_rounds = {}
    for repo, task, arm, rnd in rows:
        seen_rounds.setdefault((repo, task, arm), set()).add(rnd)
    for (repo, task, arm), rounds in seen_rounds.items():
        if rounds != set(ROUNDS):
            raise ValueError(f"Missing rounds for {repo}/{task} {arm}")
    stock_tasks = {(repo, task) for repo, task, arm, _ in rows if arm == "stock"}
    brief_tasks = {(repo, task) for repo, task, arm, _ in rows if arm == "brief"}
    if stock_tasks != brief_tasks:
        raise ValueError("Arms do not cover the same tasks")
    repos = sorted({repo for repo, _ in stock_tasks})
    return repos, stock_tasks, rows


def sign_flip(values):
    """Two-sided exact sign-flip tail under sign symmetry across tasks."""
    counts = Counter({0: 1})
    for value in values:
        nxt = Counter()
        for total, count in counts.items():
            nxt[total + value] += count
            nxt[total - value] += count
        counts = nxt
    observed = abs(sum(values))
    return sum(
        count for total, count in counts.items() if abs(total) >= observed
    ) / (2 ** len(values))


def arm_totals(rows, arm, tasks):
    selected = [
        rows[(repo, task, arm, rnd)]
        for repo, task in sorted(tasks)
        for rnd in ROUNDS
    ]
    trials = len(selected)
    strict = sum(row["strict"] for row in selected)
    usd = sum(row["estimated_usd"] for row in selected)
    seconds = sum(row["seconds"] for row in selected)
    return dict(
        tasks=len(tasks),
        trials=trials,
        public=sum(row["public"] for row in selected),
        hidden=sum(row["hidden"] for row in selected),
        strict=strict,
        strict_rate=strict / trials if trials else None,
        usd=usd,
        usd_per_pass=usd / strict if strict else None,
        median_seconds=std_median(row["seconds"] for row in selected)
        if selected
        else None,
        seconds=seconds,
        minutes=seconds / 60,
        tools=sum(row["tools"] for row in selected),
        output=sum(row["output"] for row in selected),
    )


def compare(rows, tasks):
    """Compare per-task strict success counts across the three rounds."""
    diffs = []
    stock_strict = brief_strict = 0
    brief_wins = stock_wins = ties = 0
    for repo, task in sorted(tasks):
        stock = sum(rows[(repo, task, "stock", rnd)]["strict"] for rnd in ROUNDS)
        brief = sum(rows[(repo, task, "brief", rnd)]["strict"] for rnd in ROUNDS)
        stock_strict += stock
        brief_strict += brief
        diff = brief - stock
        diffs.append(diff)
        if diff > 0:
            brief_wins += 1
        elif diff < 0:
            stock_wins += 1
        else:
            ties += 1
    return dict(
        tasks=len(diffs),
        stock_strict=stock_strict,
        brief_strict=brief_strict,
        brief_wins=brief_wins,
        stock_wins=stock_wins,
        ties=ties,
        diff=sum(diffs),
        exact_p=sign_flip(diffs),
    )


def _fmt(value, places=6):
    if value is None:
        return "-"
    return f"{float(value):.{places}g}"


def _print_block(title, arms, comparison):
    print(title)
    print(
        "| Arm | Tasks | Trials | Public | Hidden | Strict | Strict rate | USD | "
        "USD/pass | Median seconds | Summed minutes | Tools | Output |"
    )
    print(
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | "
        "---: | ---: | ---: |"
    )
    for arm in ARMS:
        row = arms[arm]
        print(
            "| "
            + " | ".join(
                (
                    arm,
                    str(row["tasks"]),
                    str(row["trials"]),
                    str(row["public"]),
                    str(row["hidden"]),
                    str(row["strict"]),
                    _fmt(row["strict_rate"]),
                    _fmt(row["usd"]),
                    _fmt(row["usd_per_pass"]),
                    _fmt(row["median_seconds"]),
                    _fmt(row["minutes"]),
                    str(row["tools"]),
                    str(row["output"]),
                )
            )
            + " |"
        )
    print()
    print(
        "Paired strict-pass comparison (two-sided exact task sign-flip, "
        "three rounds per task)"
    )
    print(
        "| Tasks | Stock strict | Brief strict | Brief wins | Stock wins | Ties | "
        "Diff | Exact p |"
    )
    print("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    print(
        "| "
        + " | ".join(
            (
                str(comparison["tasks"]),
                str(comparison["stock_strict"]),
                str(comparison["brief_strict"]),
                str(comparison["brief_wins"]),
                str(comparison["stock_wins"]),
                str(comparison["ties"]),
                str(comparison["diff"]),
                _fmt(comparison["exact_p"]),
            )
        )
        + " |"
    )


def summarize(path):
    """Print per-repository and combined summaries; return the same data."""
    repos, tasks, rows = load(path)
    by_repo = {}
    for repo in repos:
        repo_tasks = {pair for pair in tasks if pair[0] == repo}
        arms = {arm: arm_totals(rows, arm, repo_tasks) for arm in ARMS}
        comparison = compare(rows, repo_tasks)
        by_repo[repo] = dict(arms=arms, comparison=comparison)
        _print_block(f"Repository {repo}", arms, comparison)
        print()
    combined_arms = {arm: arm_totals(rows, arm, tasks) for arm in ARMS}
    combined_comparison = compare(rows, tasks)
    _print_block("Combined", combined_arms, combined_comparison)
    return dict(repos=by_repo, arms=combined_arms, comparison=combined_comparison)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args(argv)
    summarize(args.csv)


if __name__ == "__main__":
    main()
