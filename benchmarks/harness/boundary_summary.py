"""Standard-library paired worker analysis and aligned outcome rows for the chart."""

import csv
import json
import statistics

from boundary_report import DATA, USAGE, digest, load, policies, read, require
from boundary_pi_report import TABLE as PI_TABLE
from repair_effort_stats import compare, exact_p

WORKERS = DATA.with_name("repair-boundary-worker.csv")
PATHS = DATA.with_name("repair-boundary-paths.csv")


def workers(path=WORKERS):
    meta = read(path.with_suffix(".json"))
    require(meta["csv"] == digest(path), "changed worker sample")
    with path.open(newline="") as fp:
        rows = list(csv.DictReader(fp))
    require(
        len(rows) == 56
        and [[r["task"], r["arm"]] for r in rows] == meta["schedule"]
        and len({r["run_id"] for r in rows}) == 56
        and len({r["system_sha256"] for r in rows}) == 1,
        "worker identity",
    )
    for r in rows:
        require(
            r["passed"] in ("True", "False")
            and r["cohort"] == meta["cohorts"][r["task"]],
            "worker outcome",
        )
        r["passed"] = r["passed"] == "True"
        for k in ("estimated_usd", "seconds", *USAGE):
            r[k] = (int if k in USAGE else float)(r[k])
    return rows


def totals(rows):
    passed = sum(r["passed"] for r in rows)
    usd = sum(r["estimated_usd"] for r in rows)
    return dict(
        n=len(rows),
        passed=passed,
        usd=usd,
        usd_per_pass=usd / passed if passed else None,
        median_s=statistics.median(r["seconds"] for r in rows),
        **{k: sum(r[k] for r in rows) for k in USAGE},
    )


def repeat_outcomes(standard, baseline):
    """Descriptive variation between the saved patch and a fresh identical brief."""
    pairs = [(baseline[r["task"]], r["passed"]) for r in standard]
    return dict(
        previous=sum(a for a, _ in pairs),
        both_pass=pairs.count((True, True)),
        both_fail=pairs.count((False, False)),
        gained=pairs.count((False, True)),
        lost=pairs.count((True, False)),
    )


def summary(rows, path=PATHS):
    with path.open(newline="") as fp:
        samples = list(csv.DictReader(fp))
    require(
        len(samples) == 28
        and {(r["task"], r["cohort"]) for r in samples}
        == {(r["task"], r["cohort"]) for r in rows},
        "wrong review sample",
    )
    baseline = {r["task"]: r["passed"] for r in load() if r["policy"] == "baseline"}
    results = {}
    for cohort in ("original", "fresh", "pooled"):
        arms = [
            [r for r in rows if r["arm"] == arm and cohort in ("pooled", r["cohort"])]
            for arm in ("standard", "boundary")
        ]
        pairs = [
            (r["standard"] == "D", r["boundary"] == "D")
            for r in samples
            if cohort in ("pooled", r["cohort"])
        ]
        wins, losses = pairs.count((False, True)), pairs.count((True, False))
        results[cohort] = dict(
            standard=totals(arms[0]),
            boundary=totals(arms[1]),
            paired=compare(*arms),
            standard_repeat=repeat_outcomes(arms[0], baseline),
            reviewed_tests=dict(
                standard=sum(a for a, b in pairs),
                boundary=sum(b for a, b in pairs),
                wins=wins,
                losses=losses,
                p_exact=exact_p(wins, losses),
            ),
        )
    return results


def groups():
    primary = policies(load())

    def main_arm(arm):
        return {
            r["task"]: (r["passed"], r["usd"]) for r in primary if r["policy"] == arm
        }

    checks = [
        ("Low repair", main_arm("baseline")),
        ("Standard test + revision", main_arm("standard")),
        ("Different caller + revision", main_arm("boundary")),
    ]
    low = {
        r["task"]: r
        for r in primary
        if r["cohort"] == "original" and r["policy"] == "baseline"
    }
    require(
        digest(PI_TABLE) == read(PI_TABLE.with_suffix(".json"))["csv"],
        "changed Pi sample",
    )
    with PI_TABLE.open(newline="") as fp:
        pi = list(csv.DictReader(fp))
    require(len(pi) == 36 and {r["task"] for r in pi} == set(low), "Pi cohort")
    before = {t: (b["passed"], b["usd"]) for t, b in low.items()}
    revised = {}
    for r in pi:
        t = r["task"]
        initial, usd = before[t]
        require(
            r["patch"] == low[t]["patch"]
            and r["pi_passed"] in (("True", "False") if r["gate"] == "flag" else ("",)),
            "Pi mismatch",
        )
        revised[t] = (
            r["pi_passed"] == "True" if r["gate"] == "flag" else initial,
            usd + float(r["review_estimated_usd"]) + float(r["pi_estimated_usd"]),
        )
    direct = workers()

    def worker(arm):
        return {
            r["task"]: (r["passed"], r["estimated_usd"])
            for r in direct
            if r["arm"] == arm
        }

    return [
        ("Generated tests   /   52 issues", checks),
        (
            "Minimal Pi   /   36 original issues",
            [("Low repair", before), ("Review + revision", revised)],
        ),
        (
            "Worker only   /   28 paired issues",
            [
                ("Standard worker", worker("standard")),
                ("Different caller", worker("boundary")),
            ],
        ),
    ]


if __name__ == "__main__":
    print(json.dumps(summary(workers()), indent=2, allow_nan=False))
