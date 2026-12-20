"""Analyze the interleaved FreeHand prompt comparisons, separately by workload."""

import csv
from collections import Counter
from statistics import median

from paired_stats import DATA, sign_test, summarize, write_csv
from price import price


def trials(study):
    with (DATA / f"{study}-results.csv").open() as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row.setdefault(
            "variant", "search" if row["client"] == "freehand-rules" else "plain"
        )
        row.update(price(row))
    count = Counter(
        (r["model"], r["variant"], r["task"], r.get("repeat", "1")) for r in rows
    )
    tasks = {r["task"] for r in rows}
    variants = ["plain", "search"] if study == "repo" else ["plain", "search", "direct"]
    reps = 1 if study == "repo" else 3
    if (
        len(tasks) != (12 if study == "repo" else 15)
        or len(rows) != len(tasks) * 2 * len(variants) * reps
    ):
        raise ValueError(f"Unexpected size for {study}")
    for m in ("ultra", "astra"):
        for v in variants:
            for t in tasks:
                for i in range(reps):
                    if count[m, v, t, str(i + 1)] != 1:
                        raise ValueError(f"Missing or duplicated {m}/{v}/{t}/{i + 1}")
    return rows, variants


def main():
    summaries = []
    comparisons = []
    for study in ("repo", "focused"):
        rows, variants = trials(study)
        for model in ("ultra", "astra"):
            groups = {"all": {r["task"] for r in rows}}
            if study == "focused":
                groups["named"] = {r["task"] for r in rows if r["group"] != "locate"}
                groups["locate"] = groups["all"] - groups["named"]
            for group, tasks in groups.items():
                cells = {
                    v: [
                        r
                        for r in rows
                        if r["model"] == model
                        and r["task"] in tasks
                        and r["variant"] == v
                    ]
                    for v in variants
                }
                common = dict(study=study, model=model, group=group)
                for v in variants:
                    summaries.append(dict(**common, variant=v, **summarize(cells[v])))
                for v in variants[1:]:
                    for key in (
                        "usd",
                        "wall_s",
                        "tools",
                        "inputs",
                        "output",
                        "requests",
                    ):
                        ratios = []
                        for t in sorted(tasks):
                            pair = [
                                [r.get(key) for r in cells[h] if r["task"] == t]
                                for h in ("plain", v)
                            ]
                            if not all(all(x) for x in pair):
                                continue
                            a, b = [median(float(x) for x in s) for s in pair]
                            if a:
                                ratios.append(b / a)
                        wins = sum(x < 1 for x in ratios)
                        losses = sum(x > 1 for x in ratios)
                        comparisons.append(
                            dict(
                                **common,
                                variant=v,
                                metric=key,
                                wins=wins,
                                losses=losses,
                                ties=len(ratios) - wins - losses,
                                unavailable=len(tasks) - len(ratios),
                                median_ratio=round(median(ratios), 5)
                                if ratios
                                else None,
                                p_raw=sign_test(wins, losses),
                            )
                        )
    write_csv(DATA / "prompt-summary.csv", summaries)
    write_csv(DATA / "prompt-comparisons.csv", comparisons)


if __name__ == "__main__":
    main()
