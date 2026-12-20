"""By-repetition results and paired issue-level tests for historical Python repairs."""

import argparse
from bisect import bisect_left
from collections import defaultdict
from decimal import Decimal
from itertools import product
from pathlib import Path
import random

import batch_report
import loop_report
from paired_export import check
from paired_stats import DATA, sign_test, write_csv
import schema_report
import run


def swap_p(blocks):
    """Two-sided test of cost per pass, swapping whole issues, including all repeats.

    Each block contains two (passes, integer spend) pairs. For each possible total
    pass count on one side, binary search the sorted spend totals of half the issues.
    The complementary assignment is the reciprocal tail.
    """

    def totals(items):
        bins = defaultdict(list)
        for group in product(*items):
            bins[sum(s for s, c in group)].append(sum(c for s, c in group))
        for costs in bins.values():
            costs.sort()
        return bins

    if not blocks or sum(min(left[0], right[0]) for left, right in blocks) == 0:
        return None
    (a, b), (c, d) = [
        (sum(p for p, q in g), sum(q for p, q in g)) for g in zip(*blocks)
    ]
    check(min(b, d) > 0, "nonpositive spend")
    num, den = sorted((b * c, a * d), reverse=True)
    if num == den:
        return 1.0
    left = totals(blocks[: len(blocks) // 2])
    right = totals(blocks[len(blocks) // 2 :])
    hits = 0
    for p, xs in left.items():
        for q, ys in right.items():
            n = p + q
            divisor = (a + c - n) * den + n * num
            threshold = (num * n * (b + d) + divisor - 1) // divisor
            hits += sum(len(ys) - bisect_left(ys, threshold - x) for x in xs)
    return 2 * hits / (2 ** len(blocks))


def values(g):
    return (
        sum(int(r["passed"]) for r in g),
        sum(int(Decimal(str(r["usd"])) * 10**10) for r in g),
        sum(round(float(r["wall_s"]) * 10000) for r in g),
    )


def stats(groups):
    def ratio(a, b, k):
        if not a[0] * b[0]:
            return None
        return (b[k] * a[0]) / (a[k] * b[0])

    def score(blocks):
        left, right = [tuple(map(sum, zip(*g))) for g in zip(*blocks)]
        return ratio(left, right, 1), ratio(left, right, 2)

    tasks = sorted({r["task"] for r in groups[0]})
    blocks = [
        [values([r for r in g if r["task"] == task]) for g in groups] for task in tasks
    ]
    paired = []
    for task in tasks:
        by_round = [
            {r["repeat"]: values([r]) for r in g if r["task"] == task} for g in groups
        ]
        check(by_round[0].keys() == by_round[1].keys(), "unmatched rounds")
        paired.append([(by_round[0][i], by_round[1][i]) for i in by_round[0]])
    rng = random.Random(9129)
    draws = [score(rng.choices(blocks, k=len(blocks))) for _ in range(10000)]
    for k, name in enumerate(("usd", "time"), 1):
        estimates = sorted(r[k - 1] for r in draws if r[k - 1] is not None)
        first = sum(a[k] < b[k] for a, b in blocks)
        second = sum(a[k] > b[k] for a, b in blocks)
        omitted = (
            [score(blocks[:i] + blocks[i + 1 :])[k - 1] for i in range(len(blocks))]
            if len(blocks) > 1
            else []
        )
        valid = omitted and None not in omitted
        yield dict(
            metric=name,
            issues=len(tasks),
            ratio=score(blocks)[k - 1],
            low=estimates[249] if len(estimates) == len(draws) else None,
            high=estimates[9749] if len(estimates) == len(draws) else None,
            swap_p=swap_p([((a[0], a[k]), (b[0], b[k])) for a, b in blocks]),
            lower_total_left=first,
            lower_total_right=second,
            sign_p=sign_test(first, second),
            lower_pairs_left=sum(a[k] < b[k] for issue in paired for a, b in issue),
            lower_pairs_right=sum(a[k] > b[k] for issue in paired for a, b in issue),
            lower_all_three_left=sum(
                len(issue) == 3 and all(a[k] < b[k] for a, b in issue)
                for issue in paired
            ),
            lower_all_three_right=sum(
                len(issue) == 3 and all(a[k] > b[k] for a, b in issue)
                for issue in paired
            ),
            omit_one_min=min(omitted) if valid else None,
            omit_one_max=max(omitted) if valid else None,
        )


def analyze(study, arms, rows, totals, tests):
    missing = {r["pair"] for r in rows if int(r["missing"]) or r.get("exclude_pair")}
    for sample in ["all", "complete"]:
        if sample == "complete" and not missing:
            continue
        selected = [r for r in rows if sample == "all" or r["pair"] not in missing]
        if not selected:
            continue
        groups = [[r for r in selected if r["arm"] == arm] for arm in arms]
        check(
            len(groups[0]) == len(groups[1])
            and all(
                len({(r["task"], r["repeat"]) for r in g}) == len(g) for g in groups
            )
            and sorted((r["task"], r["repeat"]) for r in groups[0])
            == sorted((r["task"], r["repeat"]) for r in groups[1]),
            "unmatched assignments",
        )
        labels = dict(study=study, sample=sample, left=arms[0], right=arms[1])
        tests.extend(dict(labels, **s) for s in stats(groups))
        for rep in ["1", "2", "3", "all"]:
            parts = [
                [r for r in g if rep == "all" or r["repeat"] == rep] for g in groups
            ]
            if not parts[0]:
                continue
            summary = dict(labels, repeat=rep, pairs=len(parts[0]))
            for side, g in zip(("left", "right"), parts):
                n, c, t = values(g)
                summary.update(
                    {
                        side + "_passes": n,
                        side + "_usd": c / 1e10,
                        side + "_seconds": t / 1e4,
                        side + "_usd_per_pass": c / 1e10 / n if n else None,
                        side + "_s_per_pass": t / 1e4 / n if n else None,
                    }
                )
            totals.append(summary)


def main(data, include_prompt):
    totals, tests = [], []
    loop = loop_report.load(data)
    original = run.read(data / "loop-manifest.json")
    for name in ["schema", "batch"] + (["pi-system"] if include_prompt else []):
        manifest = run.read(data / f"{name}-manifest.json")
        check(
            all(
                manifest[k] == original[k]
                for k in (
                    "calibration",
                    "model",
                    "effort",
                    "prompts",
                    "memory_hash",
                    "issues",
                    "jobs",
                    "runtime",
                )
            ),
            "task or model mismatch",
        )
    clean = {r["pair"] for r in loop_report.clean_pairs(loop)}
    for stage in ("draft", "final"):
        rows = [
            dict(
                arm=r["client"],
                task=r["task"],
                repeat=r["repeat"],
                pair=r["pair"],
                exclude_pair=r["pair"] not in clean,
                **loop_report.stage(r, stage),
            )
            for r in loop
        ]
        analyze(stage, ("pi", "freehand"), rows, totals, tests)
    design, rows = batch_report.load(data, "batch")
    check(design["plan"] == batch_report.batch.schedule(), "batch schedule")
    for (j, a), r in zip(
        ((j, a) for j in design["plan"] for a in j["clients"]), rows, strict=True
    ):
        check(
            (j["task"], str(j["pair"]), str(j["repeat"]), a)
            == (r["task"], r["pair"], r["repeat"], r["arm"]),
            "batch assignment",
        )
    analyze(
        "batch",
        ("base", "batch"),
        [dict(r, passed=int(r["grade"] == "pass")) for r in rows],
        totals,
        tests,
    )
    analyze("schema", ("base", "lean"), schema_report.load(data), totals, tests)
    if include_prompt:
        import prompt_report
        import prompt_run

        analyze("system", prompt_run.ARMS, prompt_report.load(data), totals, tests)
    write_csv(data / "repair-repetitions.csv", totals)
    write_csv(data / "repair-consistency.csv", tests)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--previous-only", action="store_true")
    args = parser.parse_args()
    main(args.data, not args.previous_only)
