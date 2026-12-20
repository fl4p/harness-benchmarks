"""Summarize paired drafts and crossed first-call probes. Reads only audited exports."""

import argparse
import csv
from decimal import Decimal
import random
from statistics import median, mean
from pathlib import Path

import batch_run as batch
import batch_probe as probe
import history_fixtures as h
from paired_export import check
from paired_stats import DATA, sign_test, write_csv
from price import price
import run


def load(data, name):
    f = data / (name + ".csv")
    m = run.read(data / (name + "-manifest.json"))
    check(
        m["data_hash"] == h.digest(f.read_bytes())
        and m["rule"] == batch.RULE
        and m["model"] == batch.wire.MODEL,
        "stale export",
    )
    with f.open() as src:
        rows = list(csv.DictReader(src))
    for r in rows:
        check(
            Decimal(r["usd"]) == Decimal(price(dict(r, model="direct"))["usd"]),
            "price mismatch",
        )
    return m, rows


def timing(data):
    with (data / "batch-history.csv").open() as f:
        rows = list(csv.DictReader(f))
    with (data / "loop.csv").open() as f:
        workers = list(csv.DictReader(f))
    check(
        len(workers) == 144
        and len(rows)
        == sum(int(w["initial_requests"]) + int(w["initial_missing"]) for w in workers),
        "history coverage",
    )
    for w in workers:
        g = [r for r in rows if r["pair"] == w["pair"] and r["client"] == w["client"]]
        check(
            [int(r["index"]) for r in g] == list(range(1, len(g) + 1))
            and sum(int(r["calls"]) for r in g) == int(w["initial_tools"])
            and abs(sum(float(r["first_s"]) for r in g) - float(w["initial_first_s"]))
            < 0.001,
            "draft metrics",
        )
    for c in ("pi", "freehand"):
        g = [r for r in rows if r["client"] == c]
        first = [float(r["first_s"]) for r in g]
        opening = [r for r in g if r["index"] == "1"]
        yield dict(
            client=c,
            attempts=len(opening),
            requests=len(g),
            mean_first_s=mean(first),
            median_first_s=median(first),
            p95_first_s=sorted(first)[int(0.95 * len(first))],
            per_task_s=sum(first) / len(opening),
            opening_mean_s=mean(float(r["first_s"]) for r in opening),
            opening_batch=sum(int(r["calls"]) > 1 for r in opening),
            tool_turns=sum(int(r["calls"]) > 0 for r in g),
            batched=sum(int(r["calls"]) > 1 for r in g),
        )


def contrast(name, deltas):
    wins = sum(d > 0 for d in deltas)
    losses = sum(d < 0 for d in deltas)
    rng = random.Random(9123)
    sample = sorted(mean(rng.choices(deltas, k=len(deltas))) for _ in range(10000))
    return dict(
        metric=name,
        delta=mean(deltas),
        low=sample[249],
        high=sample[9749],
        positive=wins,
        negative=losses,
        p=sign_test(wins, losses),
    )


def factors(data):
    m, rows = load(data, "batch-frames")
    check(m["plan"] == probe.schedule(), "schedule")
    for j, r in zip(m["plan"], rows, strict=True):
        check(
            all(r[k] == v for k, v in j.items()) and int(r["calls"]) >= 0,
            "frame assignment",
        )
    for i, name in enumerate((*probe.FACTORS, *probe.EXTRA)):

        def part(v):
            if i >= 4:
                return [r for r in rows if r["variant"] == (name if v else "0000")]
            return [
                r for r in rows if len(r["variant"]) == 4 and int(r["variant"][i]) == v
            ]

        a, b = part(0), part(1)

        def rate(g, task):
            return mean(int(r["calls"]) > 1 for r in g if r["task"] == task)

        yield dict(
            contrast(name, [rate(b, t) - rate(a, t) for t in batch.cases.ISSUES]),
            n=len(a),
            original=sum(int(r["calls"]) > 1 for r in a),
            variant=sum(int(r["calls"]) > 1 for r in b),
        )


def summarize(g):
    def total(k):
        return sum(float(r[k]) for r in g)

    n = len(g)
    passed = sum(r["grade"] == "pass" for r in g)
    return dict(
        arm=g[0]["arm"],
        attempts=n,
        passed=passed,
        missing=int(total("missing")),
        seconds=total("wall_s"),
        usd=total("usd"),
        s_per_fix=total("wall_s") / passed if passed else None,
        usd_per_fix=total("usd") / passed if passed else None,
        median_s=median(float(r["wall_s"]) for r in g),
        opening_batch=sum(int(r["opening"]) > 1 for r in g),
        batch_pct=100 * total("batched") / total("turns"),
        cached_pct=100 * total("cached") / total("inputs"),
        **{
            "mean_" + k: total(k) / n
            for k in (
                "requests",
                "turns",
                "tools",
                "batched",
                "first_s",
                "api_s",
                "tool_s",
                "parallel_bound_s",
                "wall_s",
                "inputs",
                "cached",
                "output",
                "reasoning",
            )
        },
    )


def analyze(data):
    m, rows = load(data, "batch")
    check(m["plan"] == batch.schedule() and m["effort"] == "high", "plan")
    used = [j for j in m["plan"] if j["pair"] in m["included"]]
    check(used and [j["pair"] for j in used] == m["included"], "included pairs")
    if len(used) < len(m["plan"]):
        x = data / "batch-excluded.csv"
        check(h.digest(x.read_bytes()) == m["excluded_hash"], "exclusion table")
        with x.open() as f:
            excluded = list(csv.DictReader(f))
        check(
            [(int(r["pair"]), r["arm"]) for r in excluded]
            == [
                (j["pair"], a) for j in m["plan"] if j not in used for a in j["clients"]
            ],
            "exclusions",
        )
    for (j, a), r in zip(
        ((j, a) for j in used for a in j["clients"]), rows, strict=True
    ):
        check(
            r["arm"] == a
            and r["task"] == j["task"]
            and int(r["pair"]) == j["pair"]
            and (r["grade"] == "pass") == (r["hidden"] == r["public"] == "pass")
            and float(r["wall_s"]) >= float(r["worker_s"])
            and 0 <= int(r["batched"]) <= int(r["turns"]) <= int(r["tools"]),
            "record",
        )
        r["passed"] = int(r["grade"] == "pass")
    miss = {r["pair"] for r in rows if int(r["missing"])}
    results = []
    samples = [("all" if len(used) == len(m["plan"]) else "partial", rows)]
    if m.get("recovery"):
        previous = m["recovery"]
        check(
            h.digest((data / "batch-excluded.csv").read_bytes())
            == previous["excluded_hash"],
            "interruption records",
        )
        check(
            [j["pair"] for j in used if j["pair"] not in previous["included"]]
            == m["resumed"],
            "recovered assignments",
        )
        samples += [
            (label, [r for r in rows if int(r["pair"]) in ids])
            for label, ids in [
                ("before", previous["included"]),
                ("resumed", m["resumed"]),
            ]
        ]
    if miss:
        samples.append(("reported_pairs", [r for r in rows if r["pair"] not in miss]))
    for label, group in samples:
        if not group:
            continue
        for arm in batch.ARMS:
            results.append(
                dict(sample=label, **summarize([r for r in group if r["arm"] == arm]))
            )
    write_csv(data / "batch-summary.csv", results)
    effects = []
    for key in [
        "passed",
        "requests",
        "tools",
        "first_s",
        "wall_s",
        "usd",
        "reasoning",
        "output",
    ]:

        def avg(arm, t):
            return mean(
                float(r[key]) for r in rows if r["task"] == t and r["arm"] == arm
            )

        effects.append(
            contrast(
                key,
                [
                    avg("batch", t) - avg("base", t)
                    for t in sorted({r["task"] for r in rows})
                ],
            )
        )
    write_csv(data / "batch-effects.csv", effects)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--only", choices=["timing", "frames", "experiment"])
    args = parser.parse_args()
    if args.only in (None, "timing"):
        write_csv(args.data / "batch-timing.csv", list(timing(args.data)))
    if args.only in (None, "frames"):
        write_csv(args.data / "batch-factors.csv", list(factors(args.data)))
    if args.only in (None, "experiment"):
        analyze(args.data)
