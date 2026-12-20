"""Audit and summarize the Standard high concurrency sweep."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
from math import ceil
from pathlib import Path
from statistics import median

import fleet_run as fleet
from paired_export import check
from paired_stats import DATA, write_csv
from price import price
import paired
import run
import tune_audit


def inspect(root, m, j):
    d = root / f"trial-{j['order']:03d}"
    case = fleet.CASES[j["task"]]
    check(
        (d / "sandbox.sb").read_text() == fleet.focused.policy(d, grading=True),
        "policy",
    )
    r, s = tune_audit.inspect_trace(
        root, m, j, m["profile"], case["prompt"], models=m["models"]
    )
    grade = paired.assess(case, paired.submission(d / "work"))
    check(grade["grade"] in ("pass", "fail", "invalid"), "missing score")
    if "error" not in r:
        check(all(r[k] == v for k, v in grade.items()), "grade changed")
    else:
        check(r.get("error") == "KeyError" and r["incomplete_usage"], "worker failure")
    return dict({**r, **s, **grade, **price(dict(r, **s))}, effort="high")


def audit(root):
    m = run.read(root / "manifest.json")
    expected = fleet.manifest(m["seed"])
    check(all(m[k] == v for k, v in expected.items()), "design changed")
    windows = run.read(root / "windows.json")
    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(lambda j: inspect(root, m, j), m["plan"]))
    write_csv(root / "fleet.csv", rows)
    paired.save(root / "fleet-manifest.json", dict(m, windows=windows))


def load(data):
    m = run.read(data / "fleet-manifest.json")
    with (data / "fleet.csv").open() as f:
        rows = list(csv.DictReader(f))
    check(
        m["models"] == fleet.exp.history.STANDARD
        and m["profile"] == fleet.PROFILE
        and m["plan"] == fleet.schedule(m["seed"])
        and len(rows) == 450,
        "design",
    )
    for j, r in zip(m["plan"], rows, strict=True):
        check(
            all(r[k] == str(v) for k, v in j.items()) and r["effort"] == "high",
            "assignment",
        )
        check(Decimal(r["usd"]) == Decimal(price(r)["usd"]), "price mismatch")
        check(
            r["grade"] in ("pass", "fail", "invalid")
            and (r["grade"] == "pass")
            == (r.get("hidden") == r.get("public") == "pass"),
            "inconsistent result",
        )
    return m, rows


def summary(group, seconds, width, repeat):
    def total(k):
        return sum(int(r[k]) for r in group)

    verified = sum(r["grade"] == "pass" for r in group)
    elapsed = sorted(float(r["wall_s"]) for r in group)
    check(verified > 0 and min(elapsed) > 0 and seconds > 0, "invalid totals")
    cost = sum(Decimal(r["usd"]) for r in group)
    return dict(
        width=width,
        repeat=repeat,
        attempts=len(group),
        passes=verified,
        elapsed_s=round(seconds, 3),
        fixes_min=round(verified * 60 / seconds, 3),
        average_busy=round(sum(elapsed) / seconds, 3),
        median_s=round(median(elapsed), 3),
        p95_s=elapsed[ceil(0.95 * len(group)) - 1],
        usd=cost,
        usd_per_pass=round(cost / verified, 8),
        input=total("inputs"),
        cached=total("cached"),
        cache_pct=round(100 * total("cached") / total("inputs"), 2),
        output=total("output"),
        reasoning=total("reasoning"),
        requests=total("requests"),
        tools=total("tools"),
        batch_tok_s=round(total("output") / seconds, 2),
        active_tok_s=round(
            total("output")
            / sum(
                float(r["successful_model_s"]) - float(r["successful_first_s"])
                for r in group
            ),
            2,
        ),
        server_errors=total("server_errors"),
        stream_errors=total("stream_errors"),
        rejected_429=total("rejected_429"),
        missing=sum(r["incomplete_usage"] == "True" for r in group),
    )


def summarize(m, rows):
    windows = m["windows"]
    check(len(windows) == 10, "missing window")
    blocks = []
    last = 0
    for i, w in enumerate(windows):
        g = rows[45 * i : 45 * (i + 1)]
        check(
            all(
                (int(r["width"]), int(r["repeat"])) == (w["width"], w["repeat"])
                for r in g
            ),
            "block identity",
        )
        start = min(float(r["start_s"]) for r in g)
        end = max(float(r["end_s"]) for r in g)
        check(
            start >= last and abs(end - start - w["elapsed"]) < 1,
            "overlap or clock gap",
        )
        events = sorted(
            (float(r[k]), v) for r in g for k, v in [("start_s", 1), ("end_s", -1)]
        )
        busy = peak = 0
        for _, delta in events:
            busy += delta
            peak = max(peak, busy)
        check(peak == w["width"], "concurrency not reached")
        blocks.append(summary(g, w["elapsed"], w["width"], w["repeat"]))
        last = end
    combined = [
        summary(
            [r for r in rows if int(r["width"]) == n],
            sum(w["elapsed"] for w in windows if w["width"] == n),
            n,
            "both",
        )
        for n in fleet.WIDTHS
    ]
    return blocks, combined


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    dest = args.data
    if args.audit:
        dest = args.audit.resolve()
        audit(dest)
    blocks, combined = summarize(*load(dest))
    write_csv(dest / "fleet-windows.csv", blocks)
    write_csv(dest / "fleet-summary.csv", combined)


if __name__ == "__main__":
    main()
