"""Join independent first attempts. Export only metrics, hashes and low-effort signals."""

import csv
import json
from pathlib import Path

import boundary_report as boundary
from boundary_report import digest, read, require
import repair_effort_report as prior
import triage_rules as rules

DATA = prior.DATA.parent
PAIRS = DATA / "triage-pairs.csv"
HIGH = DATA / "triage-high.json"
SIZES = {
    "original": 36,
    "fresh": 16,
    "direct": 60,
    "ultra": 60,
    "replay": 21,
    "recovery": 21,
    "visible": 20,
}


def source(name):
    path = DATA / (name + ".csv")
    require(read(path.with_suffix(".json"))["csv"] == digest(path), "changed source")
    with path.open(newline="") as fp:
        return list(csv.DictReader(fp))


def add(rows, cohort, task, repeat, low, high, files=None, notes=None, public=None):
    uncached = int(low["input"]) - int(low["cached"])
    fields = dict(
        tools=int(low["tools"]),
        output=int(low["output"]),
        reasoning=int(low["reasoning"]),
        uncached=uncached,
    )
    pair = dict(
        cohort=cohort,
        task=task,
        repeat=repeat,
        **fields,
        files=files,
        caveat=notes,
        public_issue=public,
        check_s=low["check_s"] if public is not None else None,
    )
    for arm, x in (("low", low), ("high", high)):
        require(
            type(x["passed"]) is bool
            and x["run_id"]
            and float(x["estimated_usd"]) > 0
            and float(x["seconds"]) > 0,
            "invalid attempt",
        )
        pair.update(
            {
                arm: x["passed"],
                arm + "_usd": x["estimated_usd"],
                arm + "_s": x["seconds"],
                arm + "_id": x["run_id"],
            }
        )
    rows.append(pair)


def historical(rows, earlier, fresh_path):
    import triage_run as run

    cases = run.run.cohort("original")
    saved = {(r["task"], r["stage"]): r for r in prior.load_csv(prior.DATA)}
    for t, inst in cases.items():
        low, high = (saved[t, a] for a in ("low", "high"))
        record = run.record(earlier / t / "low", inst, "low")
        require(
            all(
                record[k] == low[k] for k in ("patch", "prompt", "run_id", *prior.USAGE)
            )
            and low["prompt"] == high["prompt"]
            and low["check"] in ("pass", "issue"),
            "unmatched original patch",
        )
        add(
            rows,
            "original",
            t,
            1,
            low,
            high,
            record["files"],
            record["signals"]["caveat"],
            low["check"] == "issue",
        )

    fresh = read(fresh_path)
    plan = fresh["plan"]
    require(
        plan["baseline"] == digest(boundary.DATA)
        and plan["hashes"]["triage_rules.py"] == digest(Path(rules.__file__)),
        "changed fresh data",
    )
    base = {
        r["task"]: r
        for r in boundary.load()
        if r["cohort"] == "fresh" and r["policy"] == "baseline"
    }
    for t, low, high, score in zip(
        plan["order"], plan["low"], fresh["high"], fresh["scores"], strict=True
    ):
        require(
            t == low["task"] == high["task"] == score["task"]
            and base[t]["patch"] == low["patch"]
            and base[t]["repair_run_id"] == low["run_id"]
            and low["prompt"] == high["prompt"]
            and low["system_sha256"] == high["system_sha256"],
            "unmatched fresh patch",
        )
        add(
            rows,
            "fresh",
            t,
            1,
            low | dict(passed=base[t]["passed"]),
            high | dict(passed=score["passed"]),
            low["files"],
            low["signals"]["caveat"],
        )


def project_effort(path, out):
    """Keep the needed columns from the private 360-run study."""
    fields = (
        "order model effort task repeat client incomplete_usage rc grade public "
        "usd inputs cached tools output reasoning wall_s changed"
    ).split()
    with path.open(newline="") as src, out.open("w", newline="") as dest:
        writer = csv.DictWriter(
            dest, fieldnames=fields, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(
            r for r in csv.DictReader(src) if r["effort"] in ("low", "high")
        )
    out.with_suffix(".json").write_text(
        json.dumps(dict(csv=digest(out), original=digest(path)), indent=2) + "\n"
    )


def dsdig(rows):
    by_key = {}
    for r in source("triage-dsdig"):
        key = (r["model"], r["task"], int(r["repeat"]), r["effort"])
        require(
            key not in by_key
            and r["model"] in ("direct", "ultra")
            and r["effort"] in ("low", "high")
            and r["client"] == "freehand"
            and r["incomplete_usage"] == "False"
            and r["rc"] == "0"
            and r["grade"] in ("pass", "fail")
            and r["public"] == "pass",
            "invalid dsdig record",
        )
        by_key[key] = r | dict(
            run_id="effort-" + r["order"],
            passed=r["grade"] == "pass",
            estimated_usd=r["usd"],
            input=r["inputs"],
            seconds=r["wall_s"],
        )
    require(len(by_key) == 240, "missing effort attempt")
    for route, t, i, arm in sorted(by_key):
        if arm == "low":
            low = by_key[route, t, i, arm]
            add(
                rows, route, t, i, low, by_key[route, t, i, "high"], int(low["changed"])
            )


def production(rows):
    for group, name in (("replay", "worker-replay"), ("recovery", "worker-recovery")):
        by_key = {}
        for r in source(name):
            if group == "replay":
                if r["attempt"] != "1" or r["family"] == "docs":
                    continue
                arm = r["arm"].removeprefix("fh-")
            else:
                arm = r["stage"]
                r.update(
                    input=int(r["uncached"]) + int(r["cached"]), estimated_usd=r["usd"]
                )
            if arm not in ("low", "high"):
                continue
            key = (r["task"], arm)
            require(
                key not in by_key and r["passed"] in ("0", "1"),
                "invalid production record",
            )
            by_key[key] = r | dict(run_id=r["run"], passed=r["passed"] == "1")
        require(len(by_key) == 42, "missing production attempt")
        for t in sorted({k[0] for k in by_key}):
            add(rows, group, t, 1, by_key[t, "low"], by_key[t, "high"])


def visible(rows):
    pairs = {}
    for r in source("revision-fresh"):
        key = r["task"], r["effort"]
        require(
            key not in pairs
            and r["attempt"] == "1"
            and r["public"] == "1"
            and r["passed"] in ("0", "1"),
            "invalid public-example pair",
        )
        pairs[key] = r | dict(run_id=r["run"], passed=r["passed"] == "1")
    require(len(pairs) == 40, "missing public-example pair")
    for t in sorted({k[0] for k in pairs}):
        a, b = pairs[t, "low"], pairs[t, "high"]
        require(
            a["prompt"] == b["prompt"] and a["initial"] == b["initial"],
            "unmatched tasks",
        )
        add(rows, "visible", t, 1, a, b)


def export(earlier, high, path):
    rows = []
    historical(rows, earlier, high)
    dsdig(rows)
    production(rows)
    visible(rows)
    with path.open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    meta = dict(csv=digest(path), inputs=fingerprints(high))
    path.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n")


def fingerprints(high):
    sources = [
        prior.DATA,
        boundary.DATA,
        high,
        DATA / "triage-dsdig.csv",
        DATA / "triage-dsdig.json",
        DATA / "worker-replay.csv",
        DATA / "worker-recovery.csv",
        DATA / "revision-fresh.csv",
        DATA / "revision-followup.csv",
        DATA / "revision-manual.csv",
        Path(__file__),
        Path(rules.__file__),
    ]
    return {p.name: digest(p) for p in sources}
