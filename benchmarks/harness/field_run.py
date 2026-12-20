"""One-process benchmark adapter for the FreeHand Bash field experiment."""
from copy import deepcopy
import json
from pathlib import Path
import random

import cross_run as run
import cross_wire as wire
import cross_resume

ARMS = ("required", "optional", "absent")
STOCK = Path(__file__).with_name("field_stock.json")
native = json.loads(STOCK.read_text())
normalize = wire.transform
base_manifest = run.manifest


def schema(arm):
    tools = deepcopy(native)
    params = tools[0]["function"]["parameters"]
    if arm != "required":
        params["required"].remove("description")
    if arm == "absent":
        del params["properties"]["description"]
    elif arm == "optional":
        field = params["properties"]["description"]
        field["description"] = field["description"].replace("Required:", "Optional:", 1)
    return tools


schemas = {a: schema(a) for a in ARMS}


def transform(frame, arm, task):
    if frame["tools"] != native:
        raise ValueError("FreeHand Bash schema changed")
    data = normalize(frame, "fh-pi", task)
    data["tools"] = schemas[arm]
    return data


def schedule(ids):
    rng = random.Random(2026121802)
    for rep in range(1, 4):
        order = sorted(ids)
        rng.shuffle(order)
        for i in range(0, len(order), 3):
            arms = list(ARMS)
            rng.shuffle(arms)
            for shift in range(3):
                for j, task in enumerate(order[i:i+3]):
                    yield [rep, task, arms[(j + shift) % 3]]


def audit(folder, arm, stats):
    rows = list(map(json.loads, (folder / "wire.jsonl").read_text().splitlines()))
    task = (folder / "task.txt").read_text()
    system = wire.PROMPTS["pi"]
    tools = schemas[arm]
    expected = dict(system=wire.digest(system), tools=wire.digest(wire.encode(tools)),
                    task=wire.digest(task))
    header = [dict(role="system", content=system), dict(role="user", content=task)]
    first = wire.digest(wire.encode(dict(**wire.OPTIONS, tools=tools, messages=header)))
    if (not rows or len(rows) != stats["requests"] or rows[0]["messages"] != 2
            or rows[0]["request"] != first
            or any(r[k] != v for r in rows for k, v in expected.items())):
        raise ValueError(f"Wire mismatch {folder}")
    return dict(**expected, first_request=first)


def manifest(plan):
    data = base_manifest(plan)
    data.update(tools=schemas, system="pi", runtime="freehand")
    for p in (Path(__file__), STOCK, Path(cross_resume.__file__)):
        data["hashes"][p.name] = run.hs.digest(p)
    return data


def configure():
    run.ARMS = ARMS
    run.schedule = schedule
    run.audit = audit
    run.manifest = manifest
    run.rt.stop_trial_container = cross_resume.stop
    wire.transform = transform


if __name__ == "__main__":
    configure()
    run.main()
