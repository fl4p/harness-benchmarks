"""Public replay of the effort comparison. Keep repeated observations clustered."""

import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import re

from boundary_report import digest, read, require
import bundle_report as base
import effort_order
import focus_stats
import location_report as earlier

DATA = earlier.DATA.parent
PANELS = ("effort-transfer", "effort-transfer2", "effort-transfer3")
EFFORTS = ("high", "low")
EXTRA = ("requests", "cached", "tool_bytes", "first_three_bytes")
CODE = (
    "effort_pair",
    "effort_controls",
    "effort_order",
    "location_run",
    "location_prepare",
    "focus_run",
    "boundary_grade",
    "boundary_route",
    "repair_effort",
)
CATALOG = Path(__file__).with_name("effort_catalog.json")


def controls(path):
    meta = read(path.with_suffix(".json"))
    require(meta["csv_sha256"] == digest(path), "changed calibration table")
    with path.open() as fp:
        rows = list(csv.DictReader(fp))
    ids = set(read(CATALOG)["tasks"])
    require(
        len(rows) == len(ids) == 102 and {r["instance_id"] for r in rows} == ids,
        "missing control",
    )
    keep = set()
    for r in rows:
        ok = (
            r["base_rc"] == "1"
            and r["gold_rc"] == "0"
            and int(r["f2p"]) > 0
            and r["f2p"] == r["base_failed"] == r["gold_passed"]
            and int(r["p2p"]) > 0
            and r["p2p"] == r["base_preserved"] == r["gold_preserved"]
        )
        require(str(ok) == r["verified"], "inconsistent control")
        if ok:
            keep.add(r["instance_id"])
    require(len(keep) == meta["verified"] > 0, "invalid control count")
    return keep


def load(root, n):
    path = root / (PANELS[n - 1] + ".csv")
    calib = root / "effort-controls.csv"
    tasks = controls(calib)
    meta = read(path.with_suffix(".json"))
    plan = meta["plan"]
    require(
        plan["panel"] == "effort_pair"
        and plan["seed"] == 190320 + n
        and plan["model"] == "accounts/fireworks/models/deepseek-v4p1-flash-1214"
        and plan["prompt"] == "compact-both"
        and plan["timeout"] == 900
        and plan["controls"] == digest(calib)
        and plan["hashes"]["effort_catalog.json"] == digest(CATALOG)
        and all(
            plan["hashes"][k] == v
            for k, v in read(calib.with_suffix(".json"))["sha256"].items()
        )
        and all(plan["hashes"][k + ".py"] == earlier.code(k) for k in CODE)
        and all(
            meta[k] == earlier.code(v)
            for k, v in dict(
                grader="effort_pair",
                wire="bundle_grade",
                base_grader="focus_grade",
                trace="focus_trace",
                turns="bundle_turns",
            ).items()
        )
        and re.fullmatch("[0-9a-f]{64}", meta["frozen"])
        and meta["csv"] == digest(path)
        and tasks == plan["prompts"].keys()
        and len(set(plan["prompts"].values())) == len(tasks)
        and plan["schedule"] == effort_order.schedule(tasks, plan["seed"]),
        "changed panel",
    )
    with path.open() as fp:
        rows = list(csv.DictReader(fp))
    require(
        [[r["task"], r["effort"]] for r in rows] == plan["schedule"]
        and len({r["run_id"] for r in rows})
        == len(rows)
        == len({r["grade"] for r in rows})
        and len({r["prefix"] for r in rows}) == 1,
        "missing or reused attempts",
    )
    for r in rows:
        base.validate(r)
        r["started"] = float(r["started"])
        require(
            math.isfinite(r["started"])
            and r["started"] > 0
            and r["arm"] == "stock"
            and r["system_sha256"] == base.SYSTEM
            and r["prompt"] == plan["prompts"][r["task"]]
            and re.fullmatch("[0-9a-f]{24}", r["run_id"])
            and all(
                re.fullmatch("[0-9a-f]{64}", r[k])
                for k in ("grade", "patch", "prompt", "prefix", "frame", "schema")
            ),
            "wrong attempt",
        )
        r.update(arm=r["effort"], round=n)
    return rows


def panels(root, rounds=3):
    previous, _ = earlier.load(earlier.DATA)
    stock = [r | dict(arm=r["effort"]) for r in previous if r["arm"] == "stock"]
    ids = {r["task"] for r in stock}
    seen = {r["run_id"] for r in previous}
    frames = {(r["effort"], r["frame"], r["schema"]) for r in stock}
    out = []
    prompts = None
    for n in range(1, rounds + 1):
        block = load(root, n)
        current = {r["task"]: r["prompt"] for r in block}
        require(
            not ids.intersection(current)
            and (prompts is None or prompts == current)
            and not seen.intersection(r["run_id"] for r in block)
            and {(r["effort"], r["frame"], r["schema"]) for r in block} == frames,
            "cross-panel mismatch",
        )
        prompts = current
        seen.update(r["run_id"] for r in block)
        out.append(block)
    return out, stock


def group(rows):
    return {e: base.totals([r for r in rows if r["effort"] == e]) for e in EFFORTS}


def ratio(a, b):
    if not a or b is None:
        return None
    return b / a


def differences(rows):
    g = group(rows)
    high, low = g["high"], g["low"]
    return dict(
        high=high["passed"],
        low=low["passed"],
        n=high["n"],
        **{
            k: ratio(high[k], low[k])
            for k in ("usd", "usd_per_pass", "seconds_per_pass", "tools")
        },
    )


def compare(blocks, draws=5000):
    """High is the reference. Every bootstrap draw is a list of whole issues."""
    counts = focus_stats._INT_FIELDS + EXTRA
    prepared = [focus_stats._prepare(rows, "high", "low", counts) for rows in blocks]
    pairs = []
    for repeated in zip(*prepared, strict=True):
        require(len({t for _, _, t in repeated}) == 1, "different tasks across rounds")
        pairs.append(
            tuple(
                tuple(map(sum, zip(*vectors)))
                for vectors in zip(*[(a, b) for a, b, _ in repeated])
            )
        )
    stats = focus_stats._resample(pairs, counts, draws, 1218, len(blocks))
    rows = sum(blocks, [])
    record = group(rows)
    record["paired"] = stats
    joint = Counter()
    for high, low in pairs:
        joint["more_passes"] += low[0] > high[0]
        joint["fewer_passes"] += low[0] < high[0]
        joint["cheaper"] += low[1] < high[1]
        joint["faster"] += low[2] < high[2]
        joint["both"] += low[1] < high[1] and low[2] < high[2]
        joint["low_varies"] += 0 < low[0] < len(blocks)
        joint["high_varies"] += 0 < high[0] < len(blocks)
    record["issues"] = dict(joint)
    if len(blocks) == 1:
        record["p_exact"] = focus_stats.exact_p(
            joint["more_passes"], joint["fewer_passes"]
        )
        starts = {r["task"]: r["started"] for r in rows if r["effort"] == "high"}
        record["low_first"] = sum(
            r["started"] < starts[r["task"]] for r in rows if r["effort"] == "low"
        )
    repos = sorted({r["task"].split("__")[0] for r in rows})
    record["repositories"] = {
        k: differences([r for r in rows if r["task"].startswith(k + "__")])
        for k in repos
    }
    record["omit_repository"] = {
        k: differences([r for r in rows if not r["task"].startswith(k + "__")])
        for k in repos
        if len(repos) > 1
    }
    return record


def perfect_gate(blocks):
    """Diagnostic only. Reveal a held-out verdict to select a second independent run."""
    attempts = sum(blocks, [])
    high, low = (
        {(r["task"], r["round"]): r for r in attempts if r["effort"] == e}
        for e in EFFORTS
    )
    require(
        len(high) * 2 == len(attempts) and high.keys() == low.keys(), "incomplete pairs"
    )
    extra = [high[key] for key, row in low.items() if not row["passed"]]
    chosen = list(low.values()) + extra
    recovered = sum(r["passed"] for r in extra)
    passed = sum(r["passed"] for r in chosen)
    usd = sum(r["usd"] for r in chosen)
    seconds = sum(r["seconds"] for r in chosen)
    return dict(
        retries=len(extra),
        recovered=recovered,
        passed=passed,
        usd=usd,
        seconds=seconds,
        usd_per_pass=usd / passed if passed else None,
        seconds_per_pass=seconds / passed if passed else None,
    )


def summary(blocks, stock, draws=5000):
    return dict(
        rounds=[compare([rows], draws) for rows in blocks],
        clustered=compare(blocks, draws),
        prior=compare([stock], draws),
        combined_first=compare([stock + blocks[0]], draws),
        perfect_gate=perfect_gate(blocks),
    )


def interruptions(blocks, receipts):
    """Keep cost from the original transport errors separate from complete attempts."""
    require(
        len(receipts) == 5 and len({r["task"] for r in receipts}) == 5,
        "incomplete published interruption table",
    )
    completed = sum(blocks, [])
    seen = {r["run_id"] for r in completed}
    known = sum(r["usd"] for r in completed)
    reruns = [r.copy() for r in completed]
    changed = set()
    missing = 0
    identical = 0
    for r in receipts:
        n = {"effort": 1, "effort2": 2, "effort3": 3}[r["panel"]]
        t, e = r["task"], r["effort"]
        (row,) = [
            v for v in reruns if (v["round"], v["task"], v["effort"]) == (n, t, e)
        ]
        i, c, o = (r["metered_" + key] for key in ("input", "cached", "output"))
        cost = round(((i - c) * 0.15 + c * 0.003 + o * 0.60) / 1e6, 9)
        require(
            r["run_id"] not in seen
            and re.fullmatch("[0-9a-f]{24}", r["run_id"])
            and r["arm"] == "stock"
            and r["prompt_sha256"] == row["prompt"]
            and r["patch_passed"] is row["passed"]
            and all(
                re.fullmatch("[a-f0-9]{64}", r[k])
                for k in (
                    "trace_sha256",
                    "patch_sha256",
                    "worker_sha256",
                    "held_out_grade",
                )
            )
            and 0 <= c <= i
            and o >= 0
            and r["metered_usd"] == cost
            and r["estimated_usd"] is None
            and r["attempted"] > r["metered"] >= 0
            and r["attempted"] - r["metered"] == len(r["missing"])
            and 0 < r["client_seconds"] < 900
            and all(1 <= x[0] <= r["attempted"] for x in r["missing"]),
            "inconsistent partial usage",
        )
        known += cost
        missing += len(r["missing"])
        seen.add(r["run_id"])
        identical += r["patch_sha256"] == row["patch"]
        changed.add(t)
        row["usd"] += cost
        row["seconds"] += r["client_seconds"]
        row["tools"] += r["tools"]
    return dict(
        known_usd=known,
        missing=missing,
        identical_patches=identical,
        with_retries=differences(reruns),
        without_issues=differences([r for r in completed if r["task"] not in changed]),
    )


def artifact_sensitivity(blocks, evidence, draws=5000):
    """Keep the original denominators available alongside the post-hoc replay."""
    base_files = evidence["baseline"]
    require(
        evidence["code"] == earlier.code("effort_artifacts")
        and len(base_files) == 2
        and sorted(v["files"] for v in base_files.values()) == [1, 20],
        "unexpected baseline",
    )
    original = {
        r["run_id"]: r
        for group in blocks
        for r in group
        if r["task"].startswith("scikit-learn__")
    }
    outcomes = evidence["rows"]
    with (DATA / "effort-controls.csv").open() as fp:
        calibration = {r["instance_id"]: r for r in csv.DictReader(fp)}
    require(
        len(original) == len(outcomes) == 12
        and sum(r["removed"] > 0 for r in outcomes) == 11
        and {r["run_id"] for r in outcomes} == original.keys(),
        "missing scikit-learn grades",
    )
    overrides = {}
    for r in outcomes:
        old = original[r["run_id"]]
        require(
            all(
                r[k] == old[k]
                for k in ("task", "round", "effort", "grade", "test_edits")
            )
            and r["original"] == old["patch"]
            and not old["passed"]
            and r["removed"] in (0, base_files[r["task"]]["files"])
            and r["removed"] == r["collisions"]
            and r["apply_ok"] is True
            and (r["removed"] == 0) == (r["corrected"] == r["original"])
            and all(
                0
                <= r[k + "_passed"]
                <= r[k + "_total"]
                == int(calibration[r["task"]][k])
                for k in ("p2p", "f2p")
            )
            and r["passed"]
            is (
                r["returncode"] == 0
                and not r["test_edits"]
                and all(r[k + "_passed"] == r[k + "_total"] for k in ("p2p", "f2p"))
            ),
            "inconsistent artifact regrade",
        )
        overrides[r["run_id"]] = r["passed"]
    clean = [
        [r | dict(passed=overrides.get(r["run_id"], r["passed"])) for r in b]
        for b in blocks
    ]
    return dict(
        corrected=compare(clean, draws),
        primary=differences(clean[0]),
        excluded=differences(
            [r for b in blocks for r in b if r["run_id"] not in original]
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, nargs="?", default=DATA)
    p.add_argument("--rounds", type=int, choices=(1, 2, 3), default=3)
    args = p.parse_args()
    blocks, stock = panels(args.root, args.rounds)
    result = summary(blocks, stock)
    if args.rounds == 3 and args.root.resolve() == DATA:
        receipts = read(DATA / "effort-interruptions.json")
        require(receipts, "missing interruption receipts")
        result["interruptions"] = interruptions(blocks, receipts)
        result["artifacts"] = artifact_sensitivity(
            blocks, read(DATA / "effort-artifacts.json")
        )
    print(json.dumps(result, indent=2, allow_nan=False))
