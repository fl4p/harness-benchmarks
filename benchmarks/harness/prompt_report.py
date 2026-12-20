"""Verify paired FreeHand system prompt trials and summarize matched drafts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
from pathlib import Path
from statistics import mean
import tempfile
import time

import batch_report
import history_audit
import history_fixtures as h
import paired
from paired_export import check
from paired_stats import DATA, write_csv
from price import price
import prompt_run
import run
import schema_report


def design(m, exp=prompt_run):
    check(
        m["seed"] == exp.SEED
        and m["model"] == exp.wire.MODEL
        and m["effort"] == "high"
        and m["plan"] == exp.schedule()
        and m["issues"] == exp.cases.ISSUES,
        "trial design",
    )
    check(
        set(m["schema"]) == set(m["system"]) == set(exp.ARMS)
        and len(set(m["schema"].values())) == 1
        and len(set(m["system"].values())) == len(exp.ARMS) >= 2,
        "experimental contrast",
    )


def fixtures(root, m, exp=prompt_run):
    design(m, exp)
    mem = (root / "memory").read_text()
    with tempfile.TemporaryDirectory(dir="/tmp") as t:
        templates, tools = exp.probe(Path(t).resolve(), mem)
    expected = exp.design(m["jobs"], mem, templates, tools)
    check(
        all(m[k] == v for k, v in expected.items()), "prompt, runner or tools changed"
    )
    cal = m["calibration"]
    n = len(exp.cases.ISSUES) - len(exp.cases.EXTRA)
    check(len(cal) == len(exp.cases.ISSUES) and n >= 0, "missing fixtures")
    bundle = history_audit.bundle_for({"calibration": cal[:n]}) if n else {}
    for c, (name, rev, sel) in zip(cal[n:], exp.cases.EXTRA, strict=True):
        check(c["name"] == name and c["fix"].startswith(rev), "fixture")
        src = h.snapshot(c["parent"])
        tests = exp.cases.regression(c["fix"], sel)
        check(
            h.fingerprint(src) == c["bad"]["source"]
            and h.fingerprint(tests[0]) == c["tests"],
            "content",
        )
        bundle[name] = (src, tests, c["fixed"])
    check(set(bundle) == set(exp.cases.ISSUES), "fixture coverage")
    return templates, bundle


def inspect(d, m, j, templates, fixture, exp=prompt_run):
    system = exp.render(templates, d)
    check((d / "system").read_text() == system, "prompt file")
    digest = h.digest(exp.expanded(templates, d).encode())
    stamps = list(run.lines(d / "tools.jsonl"))
    check(stamps and all(r["system"] == digest for r in stamps), "wire system mismatch")
    # The shared inspector expects the per-session file hash before placeholder expansion.
    settings = dict(m, system={d.name: h.digest(system.encode())})
    return schema_report.inspect(d, settings, j, fixture)


def export(root, exp=prompt_run, stem="pi-system"):
    start = time.monotonic()
    m = run.read(root / "manifest.json")
    templates, bundle = fixtures(root, m, exp)

    def pair(j):
        rows = []
        end = 0
        for arm in j["clients"]:
            d = exp.location(root, j) / arm
            try:
                result = inspect(d, m, j, templates, bundle[j["task"]], exp)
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
    write_csv(root / f"{stem}.csv", rows)
    paired.save(
        root / f"{stem}-manifest.json",
        dict(
            m,
            data_hash=h.digest((root / f"{stem}.csv").read_bytes()),
            interrupted=sorted(d.name for d in root.glob("interrupted-pair-*")),
            audit_hashes={
                k: h.digest((run.HERE / k).read_bytes())
                for k in [
                    "transcript_analysis.py",
                    "schema_report.py",
                    "prompt_report.py",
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


def load(data, exp=prompt_run, stem="pi-system"):
    m = run.read(data / f"{stem}-manifest.json")
    design(m, exp)
    f = data / f"{stem}.csv"
    check(m["data_hash"] == h.digest(f.read_bytes()), "stale export")
    with f.open() as src:
        rows = list(csv.DictReader(src))
    expected = [
        (j["pair"], j["task"], j["repeat"], a, i)
        for j in m["plan"]
        for i, a in enumerate(j["clients"], 1)
    ]
    for keys, r in zip(expected, rows, strict=True):
        check(
            [r[k] for k in ("pair", "task", "repeat", "arm", "position")]
            == list(map(str, keys)),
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


def summarize(data, rows, arms, stem):
    miss = {r["pair"] for r in rows if int(r["missing"])}
    results = []
    estimates = []
    samples = [("all", rows)]
    if miss:
        samples.append(("reported_pairs", [r for r in rows if r["pair"] not in miss]))
    for label, group in samples:
        if not group:
            continue
        for arm in arms:
            g = [r for r in group if r["arm"] == arm]
            results.append(
                dict(
                    sample=label,
                    **batch_report.summarize(g),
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
                            "requests",
                            "http_errors",
                            "cutoffs",
                            "before_turns",
                            "first_edit_turns",
                            "later_edit_turns",
                            "after_turns",
                            "edit_calls",
                            "failed_edit_calls",
                            "first_edit_smoke",
                        ]
                    },
                )
            )
        # Reuse the two-arm estimator under its original internal arm names.
        renamed = [
            dict(r, arm="lean" if r["arm"] == arms[1] else "base") for r in group
        ]
        estimates.extend(
            dict(sample=label, **e) for e in schema_report.effects(renamed)
        )
    write_csv(data / f"{stem}-summary.csv", results)
    write_csv(data / f"{stem}-effects.csv", estimates)


def analyze(data):
    summarize(data, load(data), prompt_run.ARMS, "pi-system")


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
