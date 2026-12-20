"""Compare initial and reviewed submissions, pairing repetitions by historical issue."""

import argparse
import csv
from decimal import Decimal
import math
from pathlib import Path
import random
from statistics import median

import history_fixtures as h
import loop_audit
import loop_cases
import loop_run as loop
import loop_wire
from paired_export import check
from paired_stats import DATA, sign_test, write_csv
from price import price
import run


def validate(r):
    revised = r["revised"] == "1"
    check(
        r["revised"] in ("0", "1")
        and r["changed"] in ("0", "1")
        and r["verdict"] in ("approve", "revise", "unverified"),
        "routing",
    )
    check(revised == (r["verdict"] != "approve" or r["public"] != "pass"), "feedback")
    if not revised:
        check(
            r["changed"] == "0"
            and not any(v for k, v in r.items() if k.startswith("revision_")),
            "unexpected revision",
        )
    if r["changed"] == "0":
        check(
            r["draft"] == r["final"] and r["draft_failed"] == r["final_failed"],
            "unstable score",
        )
    for k, public in (("draft", "public"), ("final", "final_public")):
        check(
            r[k] in ("pass", "fail", "invalid")
            and (r[k] == "pass")
            == (r[public] == "pass" and r[k + "_hidden"] == "pass"),
            "unsupported pass",
        )
    for phase in ["initial", "review"] + (["revision"] if revised else []):
        v = {
            k.removeprefix(phase + "_"): x
            for k, x in r.items()
            if k.startswith(phase + "_")
        }
        check(int(v["missing"]) >= 0, "missing calls")
        if phase == "review" and v["missing"] == "1":
            check(
                v["error"]
                and not v.get("usd")
                and r["verdict"] == "unverified"
                and v["requests"] == "0",
                "review failure",
            )
            continue
        check(
            Decimal(v["usd"]) == Decimal(price(dict(v, model="direct"))["usd"]), "price"
        )
        check(
            int(v["requests"]) > 0 and int(v["output"]) >= int(v["reasoning"]) >= 0,
            "usage",
        )
        if phase != "review":
            check(
                0
                < float(v["first_s"])
                <= float(v["api_s"])
                <= float(v["worker_s"]) + 0.02
                and float(v["tool_s"]) >= 0
                and int(v["tools"]) >= 0,
                "stage time",
            )
    a, b, c = map(float, (r["draft_s"], r["review_s"], r["total_s"]))
    check(
        math.isfinite(c)
        and a >= float(r["initial_worker_s"]) > 0
        and b > 0
        and c + 0.001 >= a + b + float(r.get("revision_worker_s") or 0),
        "elapsed",
    )


def load(data):
    m = run.read(data / "loop-manifest.json")
    file = data / "loop.csv"
    check(
        m["model"] == loop_wire.MODEL
        and m["effort"] == "high"
        and m["plan"] == loop.schedule(m["seed"])
        and m["issues"] == loop_cases.ISSUES
        and m["controls"] == ["revise", "approve"]
        and m["data_hash"] == h.digest(file.read_bytes()),
        "design or data changed",
    )
    with file.open() as f:
        rows = list(csv.DictReader(f))
    expected = [
        (j["pair"], j["task"], j["repeat"], client, i)
        for j in m["plan"]
        for i, client in enumerate(j["clients"], 1)
    ]
    for r, keys in zip(rows, expected, strict=True):
        check(
            [r[k] for k in ("pair", "task", "repeat", "client", "position")]
            == list(map(str, keys)),
            "assignment",
        )
        validate(r)
    return rows


def stage(r, when):
    prefixes = ["initial"] if when == "draft" else ["initial", "review", "revision"]
    return dict(
        passed=int(r[when] == "pass"),
        wall_s=float(r["draft_s" if when == "draft" else "total_s"]),
        usd=sum(Decimal(r.get(p + "_usd") or 0) for p in prefixes),
        **{
            k: sum(int(r.get(p + "_" + k) or 0) for p in prefixes)
            for k in (
                "tools",
                "requests",
                "missing",
                "inputs",
                "cached",
                "output",
                "reasoning",
            )
        },
    )


def summary(rows, client, when):
    group = [stage(r, when) for r in rows if r["client"] == client]
    sums = {k: sum(r[k] for r in group) for k in group[0]}
    n = sums["passed"]
    times = sorted(r["wall_s"] for r in group)
    return dict(
        client=client,
        stage=when,
        attempts=len(group),
        pricing="partial" if sums["missing"] else "estimated",
        **sums,
        usd_per_pass=round(sums["usd"] / n, 7) if n else None,
        seconds_per_pass=round(sums["wall_s"] / n, 2) if n else None,
        median_s=round(median(times), 2),
        p95_s=round(times[math.ceil(0.95 * len(times)) - 1], 2),
        cache_pct=round(sums["cached"] * 100 / sums["inputs"], 2),
    )


def effects(rows, left, right):
    # All three repetitions and both policies travel together when resampling.
    def by_task(client, when, task):
        part = [
            stage(r, when) for r in rows if r["task"] == task and r["client"] == client
        ]
        return tuple(
            sum(float(r[k]) for r in part) for k in ("passed", "usd", "wall_s")
        )

    included = {r["task"] for r in rows}
    blocks = [
        by_task(*left, t) + by_task(*right, t)
        for t in loop_cases.ISSUES
        if t in included
    ]
    wins = sum(a > d for a, _, _, d, _, _ in blocks)
    losses = sum(a < d for a, _, _, d, _, _ in blocks)

    def score(block):
        a, b, c, d, e, f = map(sum, zip(*block))
        # Left minus right for passes. Ratios compare spend or time per pass.
        return (
            a - d,
            b * d / (e * a) if a and d else None,
            c * d / (f * a) if a and d else None,
        )

    rng = random.Random(9111)
    draws = [score(rng.choices(blocks, k=len(blocks))) for _ in range(10000)]
    for key, est, sample in zip(
        ("passes", "usd_per_pass_ratio", "seconds_per_pass_ratio"),
        score(blocks),
        zip(*draws),
    ):
        valid = sorted(v for v in sample if v is not None)
        yield dict(
            left="/".join(left),
            right="/".join(right),
            metric=key,
            estimate=est,
            low=valid[249] if len(valid) == len(draws) else None,
            high=valid[9749] if len(valid) == len(draws) else None,
            task_wins=wins if key == "passes" else None,
            task_losses=losses if key == "passes" else None,
            sign_p=sign_test(wins, losses) if key == "passes" else None,
        )


def clean_pairs(rows):
    drop = {
        r["pair"]
        for r in rows
        if r["verdict"] == "unverified" or stage(r, "final")["missing"]
    }
    return [r for r in rows if r["pair"] not in drop]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    dest = args.data
    if args.audit:
        dest = args.audit.resolve()
        loop_audit.export(dest)
    rows = load(dest)
    samples = [("all", rows), ("complete_pairs", clean_pairs(rows))]
    results = [
        dict(sample=k, **summary(sub, c, s))
        for k, sub in samples
        if sub
        for s in ("draft", "final")
        for c in loop.CLIENTS
    ]
    write_csv(dest / "loop-summary.csv", results)
    contrasts = [(("freehand", s), ("pi", s)) for s in ("draft", "final")] + [
        ((c, "final"), (c, "draft")) for c in loop.CLIENTS
    ]
    write_csv(
        dest / "loop-effects.csv",
        [
            dict(sample=k, **r)
            for k, sub in samples
            if sub
            for a, b in contrasts
            for r in effects(sub, a, b)
        ],
    )


if __name__ == "__main__":
    main()
