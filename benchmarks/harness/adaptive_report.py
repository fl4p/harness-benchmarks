"""Public replay of three policies sharing the same initial low worker."""

import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import random
import re
import statistics

from boundary_report import read, digest, require

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"
SEED = 191228
COUNTS = (
    "requests",
    "tools",
    "input",
    "output",
    "cached",
    "reasoning",
    "memory_bytes",
    "first_input",
)
TIMES = ("seconds", "elapsed", "check_s", "selection_s", "grade_s", "model_s", "gap_s")
FIELDS = ("estimated_usd", "total_s", "client_s", "uncached", *TIMES, *COUNTS)
POLICIES = ("high", "low", "adaptive")


def unpack(row):
    r = dict(row)
    for k in ("passed", "invalid"):
        require(r[k] in ("True", "False"), "missing verdict")
        r[k] = r[k] == "True"
    for k in COUNTS:
        r[k] = int(r[k])
        require(0 <= r[k] < 10**9, "invalid count")
    for k in TIMES + ("estimated_usd", "started"):
        r[k] = float(r[k])
        require(math.isfinite(r[k]) and r[k] >= 0, "invalid time or cost")
    r["uncached"] = r["input"] - r["cached"]
    require(
        r["uncached"] >= 0
        and 0 < r["first_input"] <= r["input"]
        and r["reasoning"] <= r["output"]
        and r["requests"] > 0
        and r["memory_bytes"] > 0
        and r["started"] > 0
        and r["elapsed"] + 1 >= r["seconds"] > 0
        and r["model_s"] + r["gap_s"] <= r["seconds"] + 1
        and all(
            r[k] in ("pass", "fail", "unverified", "invalid")
            for k in ("public", "full")
        )
        and (r["full"] == "pass") == r["passed"]
        and (r["public"] == "invalid") == r["invalid"] == (r["full"] == "invalid")
        and r["gate"] in ("go", "ts", "targeted", "existing")
        and (not r["invalid"] or r["grade_s"] == r["check_s"] == 0)
        and (r["invalid"] or min(r["check_s"], r["grade_s"]) > 0),
        "bad attempt",
    )
    price = round(
        (0.15 * r["uncached"] + 0.003 * r["cached"] + 0.60 * r["output"]) / 1e6, 9
    )
    require(price == r["estimated_usd"] > 0, "incorrect price")
    require(
        re.fullmatch(r"[a-f0-9]{24}", r["run_id"])
        and all(
            re.fullmatch(r"[a-f0-9]{64}", r[k])
            for k in (
                "worker",
                "patch",
                "grade",
                "check",
                "trace",
                "prompt",
                "memory",
                "schema",
            )
        ),
        "missing receipt",
    )
    r["total_s"] = r["elapsed"] + r["check_s"] + r["selection_s"]
    r["client_s"] = r["seconds"] + r["check_s"] + r["selection_s"]
    return r


def load(path):
    meta = read(path.with_suffix(".json"))
    plan = meta["plan"]
    require(
        meta["table"] == digest(path)
        and plan["panel"] in ("features", "repairs")
        and plan["seed"] == 191227
        and meta["export"] == digest(Path(__file__).with_name("adaptive_export.py")),
        "unexpected export",
    )
    with path.open() as fp:
        rows = [unpack(r) for r in csv.DictReader(fp)]
    tasks = plan["tasks"]
    require(
        len(tasks) == len(set(tasks)) > 0
        and set(tasks) <= set(plan["screened"])
        and len({r["schema"] for r in rows}) == 1
        and all(
            len({r[k] for r in rows}) == len(rows)
            for k in ("worker", "check", "grade", "trace", "run_id")
        ),
        "missing or duplicate trial",
    )
    if plan["panel"] == "features":
        require(
            len(tasks) == 6 and all(r["gate"] == r["task"].split("-")[0] for r in rows),
            "missing extension",
        )
    else:
        require(
            len(tasks) <= 100
            and (len(tasks) == 100 or len(plan["screened"]) == 183)
            and all(r["gate"] in ("targeted", "existing") for r in rows),
            "incomplete panel",
        )
    initial = rows[: 2 * len(tasks)]
    require(
        [[r["task"], r["stage"]] for r in initial] == plan["schedule"], "order changed"
    )
    retry = [
        r["task"]
        for r in initial
        if r["stage"] == "low" and r["public"] in ("fail", "invalid")
    ]
    require(
        [(r["task"], r["stage"]) for r in rows[len(initial) :]]
        == [(t, "revision") for t in retry],
        "wrong revision path",
    )
    blocks = {t: {} for t in tasks}
    for r in rows:
        b = blocks[r["task"]]
        require(r["stage"] not in b, "reused stage")
        b[r["stage"]] = r
    for b in blocks.values():
        require(
            {"high", "low"} <= b.keys()
            and b["high"]["prompt"] == b["low"]["prompt"]
            and len({r["gate"] for r in b.values()})
            == len({r["memory"] for r in b.values()})
            == 1,
            "unpaired tasks",
        )
        if "revision" in b:
            require(
                b["revision"]["started"] > b["low"]["started"]
                and b["revision"]["prompt"] != b["low"]["prompt"],
                "stale revision",
            )
    return list(blocks.values())


def policy(b, k):
    first = b["low" if k == "adaptive" else k]
    extra = b.get("revision") if k == "adaptive" else None
    final = extra or first
    record = {
        f: first[f]
        + (extra[f] if extra and f not in ("memory_bytes", "selection_s") else 0)
        for f in FIELDS
    }
    if extra:
        for f in ("total_s", "client_s"):
            record[f] -= extra["selection_s"]
    return record | dict(
        passed=int(final["passed"]),
        revised=int(bool(extra)),
        missed=int(final["full"] == "fail" and final["public"] == "pass"),
        full_unverified=int(final["full"] == "unverified"),
        invalid=int(final["invalid"]),
        invalid_retries=int(bool(extra) and first["invalid"]),
        invalid_rescued=int(first["invalid"] and final["passed"]),
        check_rescued=int(
            first["public"] == "fail" and final["passed"] and not first["passed"]
        ),
        unverified=int(final["public"] == "unverified"),
        failed_check=int(final["public"] == "fail"),
        rescued=int(final["passed"] and not first["passed"]),
        harmed=int(first["passed"] and not final["passed"]),
    )


def total(rows):
    x = {k: sum(r[k] for r in rows) for k in rows[0]}
    x["n"] = len(rows)
    for k in ("estimated_usd", "seconds", "total_s", "client_s", "tools"):
        x[k + "_per_pass"] = x[k] / x["passed"] if x["passed"] else None
    x["median_s"] = statistics.median(r["total_s"] for r in rows)
    return x


def contrast(a, b, draws):
    rng = random.Random(SEED)
    keys = ("estimated_usd", "total_s", "client_s")
    obs = [
        (x["passed"], y["passed"], *(x[k] for k in keys), *(y[k] for k in keys))
        for x, y in zip(a, b, strict=True)
    ]

    def effect(items):
        win, ref, *sums = map(sum, zip(*items))
        return [100 * (win - ref) / len(items)] + [
            100 * (sums[i] * ref / (sums[i + len(keys)] * win) - 1)
            if win and ref
            else None
            for i in range(len(keys))
        ]

    point = effect(obs)
    samples = [effect(rng.choices(obs, k=len(obs))) for _ in range(draws)]
    out = {}
    for k, v, values in zip(
        ("pass_pp", *keys),
        point,
        (zip(*samples) if samples else [()] * len(point)),
        strict=True,
    ):
        valid = [x for x in values if x is not None]
        ci = None
        if len(valid) == draws and draws >= 2:
            q = statistics.quantiles(valid, n=40, method="inclusive")
            ci = [q[0], q[-1]]
        out[k] = dict(value=v, ci=ci, undefined=draws - len(valid))
    return out


def describe(blocks, draws):
    runs = {k: [policy(b, k) for b in blocks] for k in POLICIES}
    return dict(
        policies={k: total(rows) for k, rows in runs.items()},
        first_low=sum(b["low"]["started"] < b["high"]["started"] for b in blocks),
        public_vs_hidden={
            k: dict(Counter(r[k]["public"] + "_then_" + r[k]["full"] for r in blocks))
            for k in ("low", "high")
        },
        contrasts={
            k + "_vs_" + other: contrast(runs[k], runs[other], draws)
            for k, other in (("adaptive", "high"), ("low", "high"), ("adaptive", "low"))
        },
    )


def report(blocks, draws=10000):
    return dict(
        overall=describe(blocks, draws),
        strata={
            gate: describe([b for b in blocks if b["low"]["gate"] == gate], 0)
            for gate in sorted({b["low"]["gate"] for b in blocks})
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", choices=["repairs", "features"])
    p.add_argument("--data", type=Path, default=DATA)
    a = p.parse_args()
    print(
        json.dumps(
            report(
                load(a.data / ("adaptive-" + a.panel + ".csv")),
                0 if a.panel == "features" else 10000,
            ),
            indent=2,
            allow_nan=False,
        )
    )
