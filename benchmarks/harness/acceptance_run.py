"""Fresh revisions with the previous paired reviews held fixed."""

from concurrent.futures import ThreadPoolExecutor
import csv
import itertools
import json
from pathlib import Path
import random
import sys

import countercheck_run as cr

ARMS = ("alone", "ordinary", "probe")
SEED = 20261222
original_prompt = cr.prompt
ROOT = cr.ROOT
STAGE = "acceptance"


def schedule(tasks):
    rng = random.Random(SEED)
    ids = sorted(tasks)
    rng.shuffle(ids)
    orders = list(itertools.permutations(ARMS))
    rng.shuffle(orders)
    return [(t, a) for i, t in enumerate(ids) for a in orders[i % len(orders)]]


def instructions(x, arm, feedback):
    if arm not in ARMS:
        raise ValueError(arm)
    return original_prompt(
        x,
        "revise",
        arm,
        feedback
        if arm != "alone"
        else "No review provided. Assess the patch independently.",
    )


def configure():
    inputs = list(csv.DictReader(Path("inputs.csv").open()))
    cr.inputs = {r["task"]: r for r in inputs}
    frozen = json.loads(Path("frozen.json").read_text())
    if len(inputs) != 20 or len(cr.inputs) != 20 or set(cr.inputs) != set(frozen):
        raise ValueError("Invalid issue set")
    cr.instances = cr.nr.configure(ROOT)(None)
    cr.stage = STAGE
    plan = schedule(cr.inputs)
    prompts = {}
    for task, arm in plan:
        x = cr.instances[task]
        sha = cr.inputs[task]["patch_sha256"]
        if cr.nr.hs.digest(ROOT / "inputs" / task / "model.patch") != sha:
            raise ValueError(task)
        feedback = ""
        if arm != "alone":
            d = ROOT / "review" / task / arm
            r = cr.verify(d, original_prompt(x, "review", arm, ""), sha)
            if r["modified"] or r["rc"]:
                raise ValueError(d)
            feedback = (d / "answer.md").read_text()
            if cr.flagged(feedback) and (d / "check.py").exists():
                feedback += "\n\nReviewer script\n" + (d / "check.py").read_text()
        text = instructions(x, arm, feedback)
        if (
            arm != "alone"
            and text != (ROOT / "revise" / task / arm / "task.txt").read_text()
        ):
            raise ValueError("Changed feedback")
        prompts[task, arm] = text
    cr.prompt = lambda x, stage, arm, feedback: (
        prompts[x["instance_id"], arm]
        if stage == STAGE
        else original_prompt(x, stage, arm, feedback)
    )
    info = cr.exp.manifest(plan)
    for p in (
        Path(__file__),
        Path(cr.__file__),
        Path(cr.field_report.__file__),
        Path("inputs.csv"),
        Path("frozen.json"),
        ROOT / "countercheck.json",
    ):
        info["hashes"][p.name] = cr.nr.hs.digest(p)
    info["tasks"] = {
        t + "/" + a: cr.exp.wire.digest(text) for (t, a), text in prompts.items()
    }
    old = json.loads((ROOT / "countercheck.json").read_text())
    for k in ("tools", "options", "prompts", "wrapper"):
        if old[k] != info[k]:
            raise ValueError(k)
    path = ROOT / "acceptance.json"
    if path.exists():
        if json.loads(path.read_text()) != json.loads(json.dumps(info)):
            raise ValueError("Changed acceptance run inputs")
    else:
        cr.run.write(path, info)
    return plan, prompts


def audit(plan, prompts):
    for t, a in plan:
        f = ROOT / STAGE / t / a
        sha = cr.inputs[t]["patch_sha256"]
        cr.verify(f, prompts[t, a], sha)
        if cr.nr.hs.digest(f / "before.patch") != sha:
            raise ValueError(f)


if __name__ == "__main__":
    plan, prompts = configure()
    if sys.argv[1] == "run":
        cr.setup_route = cr.setup()
        with ThreadPoolExecutor(int(sys.argv[2])) as pool:
            list(pool.map(cr.trial, plan))
    audit(plan, prompts)
    print("verified", len(plan))
