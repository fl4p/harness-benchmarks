"""Paired repair test of a 6,000-character Bash result budget."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import random
import re
from unittest.mock import patch

from boundary_report import digest, read, require
import bundle_run as trial
from repair_effort import rt

CLIENT = Path(__file__).with_name("limit_client.py")
LIMITS = {"stock": 40000, "short": 6000}
SEED = 182224


def inputs(previous, source):
    issues, plan = trial.base.inputs(previous, source, "low")
    # Select on prior opening size only. Ignore outcomes and attempt length.
    opening = {t: 0 for t in issues}
    for panel in ("focus-high", "focus-low", "bundle-high", "bundle-low"):
        p = (
            Path(__file__).resolve().parents[2]
            / "docs/harness-samples"
            / (panel + ".csv")
        )
        require(
            digest(p) == read(p.with_suffix(".json"))["csv"], "selection data changed"
        )
        plan["hashes"][p.name] = digest(p)
        with p.open() as fp:
            group = [r for r in csv.DictReader(fp) if r["arm"] == "stock"]
        require(
            len(group) == len(issues) and {r["task"] for r in group} == issues.keys(),
            "selection panel",
        )
        for r in group:
            opening[r["task"]] += int(r["first_three_bytes"])
    rng = random.Random(SEED)
    ids = []
    for repo in sorted({t.split("__")[0] for t in issues}):
        tasks = [t for t in issues if t.startswith(repo + "__")]
        ids.extend(sorted(tasks, key=lambda t: (-opening[t], t))[:3])
    require(len(ids) == 12, "unexpected issue mix")
    rng.shuffle(ids)
    arms = list(LIMITS) * 6
    rng.shuffle(arms)
    order = [[t, a] for t, a in zip(ids, arms)]
    order.extend([[t, "stock" if a == "short" else "short"] for t, a in order])
    plan.update(
        panel="limit",
        schedule=order,
        seed=SEED,
        limits=LIMITS,
        extra={a: "" for a in LIMITS},
    )
    for f in (
        Path(__file__),
        CLIENT,
        Path(trial.__file__),
        rt.DELEGATE_SCRIPTS / "freehand_client.py",
    ):
        plan["hashes"][f.name] = digest(f)
    return issues, plan


def folder(root, task, arm):
    return trial.base.folder(root / arm, task, "stock", "low")


def verify(events, log, limit):
    with events.open() as fp:
        results = [e["result"] for e in map(json.loads, fp) if e["type"] == "tool_end"]
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    require(len(results) == len(calls) > 0, "missing length record")
    for result, c in zip(results, calls):
        raw = re.sub(
            r"(?:\n)?\[(?:exit -?\d+, [0-9.]+s|killed after [0-9.]+s timeout)\]\Z",
            "",
            result,
        )
        require(
            c["limit"] == limit
            and type(c["chars"]) is int
            and c["chars"] >= 0
            and hashlib.sha256(raw.encode()).hexdigest() == c["body"],
            "wrong treatment or output",
        )
        if c["chars"] > limit:
            require(
                f"{c['chars'] - limit} chars truncated" in raw,
                "missing truncation marker",
            )
    return dict(
        clipped=sum(c["chars"] > limit for c in calls),
        removed=sum(max(0, c["chars"] - limit) for c in calls),
    )


def attempt(args):
    root, inst, arm, live = args
    task = inst["instance_id"]
    d = folder(root, task, arm)
    log = d / "lengths.jsonl"
    original = rt._make_container_setup

    def configure(*args):
        setup = original(*args)

        def client(*args):
            cmd, env = setup(*args)
            require(
                Path(cmd[3]).name == "freehand_client.py" and not log.exists(),
                "unexpected client",
            )
            cmd[3:3] = [str(CLIENT), str(LIMITS[arm]), str(log)]
            return cmd, env

        return client

    # Isolate this one change in the worker process. Use the same stock brief twice.
    with patch.object(rt, "_make_container_setup", configure):
        rec = trial.collect(root / arm, inst, "stock", "low", live)
    rec["arm"] = arm
    rec["evidence"][log.name] = digest(log)
    rec.update(
        verify(
            trial.base.TRANSCRIPTS / rec["run_id"] / "events.jsonl", log, LIMITS[arm]
        )
    )
    print(task, arm, rec["clipped"], "clipped", flush=True)
    return rec


def experiment(previous, source, root, jobs=4, live=False, smoke=False):
    issues, plan = inputs(previous, source)
    path = root / "experiment.json"
    if live and not path.exists():
        root.mkdir(exist_ok=True, parents=True)
        trial.write_json(path, plan)
    require(read(path) == plan, "changed plan")
    order = plan["schedule"]
    if smoke:
        order = [next(p for p in order if p[1] == "short")]
    with ProcessPoolExecutor(jobs) as pool:
        records = list(
            pool.map(attempt, [(root, issues[t], a, live) for t, a in order])
        )
    require(inputs(previous, source)[1] == plan, "inputs changed")
    if smoke:
        return
    require(len({r["run_id"] for r in records}) == len(order), "reused run")
    stamp = root / "frozen.json"
    data = dict(plan=digest(path), records=records)
    if live and not stamp.exists():
        trial.write_json(stamp, data)
    require(read(stamp) == data, "changed submissions")
    return issues, plan, records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "source", "root"):
        p.add_argument(name, type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    p.add_argument("--live", action="store_true")
    p.add_argument("--smoke", action="store_true")
    args = p.parse_args()
    experiment(**vars(args))
