"""Isolate the two compact FreeHand decision rules on 35 additional repairs."""

import csv
import json
from pathlib import Path
import random
import re

import cross_resume
import cross_run as run
import cross_wire as wire

ARMS = ("plain", "both")
SCREEN = (
    Path(__file__).resolve().parents[2]
    / "docs/harness-samples/bash-field-candidates.csv"
)
STOCK = Path(__file__).with_name("field_stock.json")
TOOLS = json.loads(STOCK.read_text())
PROMPTS = {
    a: (run.rt.routing.ASSETS / name)
    .read_text()
    .replace("{benchmark_workdir}", "/testbed")
    for a, name in zip(ARMS, ("compact.md", "compact-both.md"))
}
OPTIONS = dict(
    model=run.MODEL,
    stream=True,
    stream_options=dict(include_usage=True),
    thinking=dict(type="enabled"),
    reasoning_effort="high",
)
base_manifest = run.manifest
base_load = run.hs.load
normalize = wire.transform
WRAPPER = """<context>
<environment>
cwd: /testbed
os: macOS 15.8.3 (arm64)
shell: bash (commands run in bash -lc)
date: 2026-12-18
</environment>
</context>

"""


def load(parquet):
    existing = base_load(parquet)
    catalog = json.loads(run.hs.CATALOG.read_text())
    with SCREEN.open() as stream:
        chosen = [r for r in csv.DictReader(stream) if r["screen"] == "eligible"]
    ids = [r["instance_id"] for r in chosen]
    if (
        len(ids) != 35
        or len(set(ids)) != 35
        or set(ids).intersection(existing)
        or set(ids).intersection(run.swe.ALL_9)
    ):
        raise ValueError("Invalid holdout")
    rows = run.swe.load_instances(parquet, ids)
    for r in chosen:
        inst = rows[r["instance_id"]]
        image = catalog["runtimes"][r["runtime"]]
        if (
            r["verified"] != "True"
            or r["base_commit"] != inst["base_commit"]
            or int(r["f2p"]) != len(inst["fail_to_pass"])
            or int(r["p2p"]) != len(inst["pass_to_pass"])
        ):
            raise ValueError("Changed controls")
        inst.update(
            historical=True,
            image=image["image_id"],
            image_reference=image["reference"],
            test_command=run.hs.command(inst),
        )
    return rows


def schedule(ids):
    rng = random.Random(2026121805)
    order = sorted(ids)
    rng.shuffle(order)
    first = {task: i % 2 for i, task in enumerate(order)}
    for rep in range(1, 4):
        rng.shuffle(order)
        for task in order:
            for arm in ARMS if (first[task] + rep) % 2 else ARMS[::-1]:
                yield [rep, task, arm]


def request(arm, task):
    return dict(
        **OPTIONS,
        tools=TOOLS,
        messages=[
            dict(role="system", content=PROMPTS[arm]),
            dict(role="user", content=WRAPPER + task + "\n"),
        ],
    )


def transform(frame, arm, task):
    normalize(frame, "fh-compact", task)
    data = request(arm, task)
    wrapped = frame["messages"][1]["content"]
    wrapped = re.sub(
        r"(?m)^cwd: /private/tmp/swe-hostcwd-[^\n]+$", "cwd: /testbed", wrapped, count=1
    )
    wrapped = re.sub(
        r"(?m)^date: \d{4}-\d{2}-\d{2}$", "date: 2026-12-18", wrapped, count=1
    )
    if (
        wrapped != data["messages"][1]["content"]
        or frame["tools"] != TOOLS
        or {k: v for k, v in frame.items() if k not in ("tools", "messages")} != OPTIONS
    ):
        raise ValueError("Unexpected FreeHand wrapper, route or tools")
    data["messages"].extend(frame["messages"][2:])
    return data


def audit(folder, arm, stats):
    rows = list(map(json.loads, (folder / "wire.jsonl").read_text().splitlines()))
    first = request(arm, (folder / "task.txt").read_text())
    expected = dict(
        system=wire.digest(PROMPTS[arm]),
        task=wire.digest(first["messages"][1]["content"]),
        tools=wire.digest(wire.encode(TOOLS)),
    )
    digest = wire.digest(wire.encode(first))
    if (
        not rows
        or len(rows) != stats["requests"]
        or rows[0]["messages"] != 2
        or rows[0]["request"] != digest
        or any(r[k] != v for r in rows for k, v in expected.items())
    ):
        raise ValueError(f"Wire mismatch {folder}")
    return dict(**expected, first_request=digest)


def manifest(plan):
    data = base_manifest(plan)
    data.update(
        runtime="freehand",
        options=OPTIONS,
        tools=TOOLS,
        wrapper=WRAPPER,
        prompts={k: wire.digest(v) for k, v in PROMPTS.items()},
    )
    for p in (SCREEN, STOCK, Path(__file__), Path(cross_resume.__file__)):
        data["hashes"][p.name] = run.hs.digest(p)
    return data


def configure():
    if not PROMPTS["both"].startswith(PROMPTS["plain"] + "\n\n"):
        raise ValueError("Prompt prefix changed")
    run.ARMS = ARMS
    run.schedule = schedule
    run.hs.load = load
    run.manifest = manifest
    run.audit = audit
    run.rt.stop_trial_container = cross_resume.stop
    wire.transform = transform


if __name__ == "__main__":
    configure()
    run.main()
