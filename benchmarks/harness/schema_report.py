"""Audit the isolated Bash schema trial and summarize paired cost and time effects."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
from pathlib import Path
import random
from statistics import mean
import tempfile
import time

import batch_audit as audit
import batch_report as stats
import history_fixtures as h
import history_audit
import paired
from paired_export import check
from paired_stats import DATA, write_csv
from price import price
import run
import schema_run as exp
import transcript_analysis as transcript


def design(m):
    check(
        m["plan"] == exp.schedule()
        and m["seed"] == exp.SEED
        and m["model"] == exp.wire.MODEL
        and m["effort"] == "high"
        and m["issues"] == exp.cases.ISSUES,
        "trial design",
    )
    check(
        set(m["schema"]) == set(exp.ARMS)
        and len(set(m["schema"].values())) == 2
        and m["system"]["base"] == m["system"]["lean"],
        "experimental contrast",
    )


def fixtures(root, m):
    design(m)
    check(
        m["hashes"] == exp.hashes() and m["runtime"] == exp.loop.version(),
        "code changed",
    )
    mem = (root / "memory").read_text()
    check(
        m["memory_hash"] == h.digest(mem.encode())
        and m["prompts"]
        == {
            task: h.digest(exp.launch.prompt(issue, mem).encode())
            for task, issue in exp.cases.ISSUES.items()
        },
        "prompts",
    )
    with tempfile.TemporaryDirectory(dir="/tmp") as t:
        schemas = exp.probe(Path(t).resolve(), mem)
    check(
        m["schema"] == {a: exp.fingerprint(schemas[a]) for a in exp.ARMS}
        and m["system"]["base"] == h.digest(exp.batch.stock().encode()),
        "tools or prompt changed",
    )
    cal = m["calibration"]
    bundle = history_audit.bundle_for({"calibration": cal[:20]})
    for c, (name, rev, sel) in zip(cal[20:], exp.cases.EXTRA, strict=True):
        check(c["name"] == name and c["fix"].startswith(rev), "fixture")
        src = h.snapshot(c["parent"])
        tests = exp.cases.regression(c["fix"], sel)
        check(
            h.fingerprint(src) == c["bad"]["source"]
            and h.fingerprint(tests[0]) == c["tests"],
            "content",
        )
        bundle[name] = (src, tests, c["fixed"])
    return bundle


def verified_requests(wire, tools, expected):
    check(len(wire) > 0 and len(wire) == len(tools), "request coverage")
    for r, t in zip(wire, tools, strict=True):
        check(
            r["request_hash"] == t["request"] and t["schema"] == expected,
            "schema mismatch",
        )


def inspect(d, m, j, fixture):
    req = list(run.lines(d / "wire-1"))
    verified_requests(req, list(run.lines(d / "tools.jsonl")), m["schema"][d.name])
    result = audit.inspect(d, m, j, fixture)
    counts = transcript.classify(d)
    check(counts["calls"] == result["tools"], "calls")
    for metric in ("turns", "output", "reasoning"):
        key = "requests" if metric == "turns" else metric
        check(
            sum(counts[p + "_" + metric] for p in transcript.PHASES) == result[key],
            "stage totals",
        )
    return dict(
        result,
        **{
            k: counts[k]
            for k in (
                "described",
                "description_chars",
                "edit_calls",
                "first_edit_smoke",
                "failed_edit_calls",
                "nonzero",
                "repeated_command",
                "result_chars",
            )
        },
        **{
            p + "_" + k: counts[p + "_" + k]
            for p in transcript.PHASES
            for k in ("turns", "tools", "reasoning", "output")
        },
        http_errors=sum("status" in r for r in req),
        cutoffs=sum(r.get("finish") == "length" for r in req),
    )


def export(root):
    start = time.monotonic()
    m = run.read(root / "manifest.json")
    bundle = fixtures(root, m)

    def pair(j):
        rows = []
        end = 0
        for arm in j["clients"]:
            d = exp.location(root, j) / arm
            try:
                result = inspect(d, m, j, bundle[j["task"]])
            except Exception as exc:
                raise ValueError(f"{d.name} pair {j['pair']}") from exc
            t = run.read(d / "complete.json")["start_s"]
            check(t > end - 0.001, "overlapping pair")
            end = t + result["wall_s"]
            rows.append(
                dict(
                    pair=j["pair"],
                    task=j["task"],
                    repeat=j["repeat"],
                    arm=arm,
                    position=len(rows) + 1,
                    **result,
                )
            )
        return rows

    with ThreadPoolExecutor(5) as pool:
        rows = [r for group in pool.map(pair, m["plan"]) for r in group]
    write_csv(root / "schema.csv", rows)
    paired.save(
        root / "schema-manifest.json",
        dict(
            m,
            data_hash=h.digest((root / "schema.csv").read_bytes()),
            audit_hashes={
                k: h.digest((run.HERE / k).read_bytes())
                for k in [
                    "transcript_analysis.py",
                    "schema_report.py",
                    "batch_audit.py",
                    "loop_audit.py",
                    "batch_report.py",
                ]
            },
        ),
    )
    print(
        "Replayed",
        len(rows),
        "workers in",
        round(time.monotonic() - start, 1),
        "seconds",
    )


def load(data):
    m = run.read(data / "schema-manifest.json")
    design(m)
    f = data / "schema.csv"
    check(m["data_hash"] == h.digest(f.read_bytes()), "stale export")
    with f.open() as src:
        rows = list(csv.DictReader(src))
    for (j, a), r in zip(
        ((j, a) for j in m["plan"] for a in j["clients"]), rows, strict=True
    ):
        check(
            r["arm"] == a
            and r["task"] == j["task"]
            and int(r["pair"]) == j["pair"]
            and int(r["repeat"]) == j["repeat"]
            and j["clients"][int(r["position"]) - 1] == a,
            "assignment",
        )
        check(
            Decimal(r["usd"]) == Decimal(price(dict(r, model="direct"))["usd"]),
            "price mismatch",
        )
        check(
            r["grade"] in ("pass", "fail", "invalid")
            and (r["grade"] == "pass") == (r["public"] == r["hidden"] == "pass")
            and float(r["wall_s"]) >= float(r["worker_s"]) > 0
            and 0 <= int(r["batched"]) <= int(r["turns"]) <= int(r["tools"]),
            "grade or timing",
        )
        r["passed"] = int(r["grade"] == "pass")
        r["uncached"] = int(r["inputs"]) - int(r["cached"])
        r["other_output"] = int(r["output"]) - int(r["reasoning"])
    return rows


def ratios(rows):
    # Recompute the ratio of totals for each paired issue resample.
    def sums(task, arm):
        g = [r for r in rows if r["task"] == task and r["arm"] == arm]
        return tuple(sum(float(r[k]) for r in g) for k in ("passed", "usd", "wall_s"))

    blocks = [
        sums(t, "base") + sums(t, "lean") for t in sorted({r["task"] for r in rows})
    ]

    def score(sub):
        a, b, c, d, e, f = map(sum, zip(*sub))
        return (a * e / (b * d), a * f / (c * d)) if a * d else (None, None)

    rng = random.Random(9126)
    draws = [score(rng.choices(blocks, k=len(blocks))) for _ in range(10000)]
    for name, value, sample in zip(
        ("usd_per_pass_ratio", "seconds_per_pass_ratio"), score(blocks), zip(*draws)
    ):
        valid = sorted(v for v in sample if v is not None)
        yield dict(
            metric=name,
            delta=value,
            low=valid[249] if len(valid) == len(draws) else None,
            high=valid[9749] if len(valid) == len(draws) else None,
        )


def effects(rows):
    for key in [
        "passed",
        "requests",
        "tools",
        "first_s",
        "first_input",
        "wall_s",
        "usd",
        "output",
        "reasoning",
        "other_output",
        "uncached",
    ]:

        def avg(arm, t):
            return mean(
                float(r[key]) for r in rows if r["task"] == t and r["arm"] == arm
            )

        yield stats.contrast(
            key,
            [
                avg("lean", t) - avg("base", t)
                for t in sorted({r["task"] for r in rows})
            ],
        )
    yield from ratios(rows)


def analyze(data):
    rows = load(data)
    miss = {r["pair"] for r in rows if int(r["missing"])}
    results = []
    estimates = []
    samples = [("all", rows)]
    if miss:
        samples.append(("reported_pairs", [r for r in rows if r["pair"] not in miss]))
    for label, group in samples:
        if not group:
            continue
        for arm in exp.ARMS:
            g = [r for r in group if r["arm"] == arm]
            results.append(
                dict(
                    sample=label,
                    **stats.summarize(g),
                    **{
                        "mean_" + k: mean(float(r[k]) for r in g)
                        for k in ["first_input", "uncached", "other_output"]
                    },
                    **{
                        k: sum(int(r[k]) for r in g)
                        for k in [
                            "tools",
                            "turns",
                            "batched",
                            "described",
                            "description_chars",
                            "requests",
                            "http_errors",
                            "cutoffs",
                        ]
                    },
                )
            )
        estimates.extend(dict(sample=label, **e) for e in effects(group))
    write_csv(data / "schema-summary.csv", results)
    write_csv(data / "schema-effects.csv", estimates)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    dest = args.data
    if args.audit:
        dest = args.audit.resolve()
        export(dest)
    analyze(dest)
