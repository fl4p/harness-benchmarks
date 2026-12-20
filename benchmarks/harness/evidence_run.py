"""One trial per arm, followed by a fresh-context review of each baseline."""

from contextvars import ContextVar
import json
from pathlib import Path
import random
import subprocess
import sys

import neighbor_run as nr

exp = nr.exp
run = exp.run
start_checkout = run.start
run_trial = run.trial
source = ContextVar("source", default=None)
EVIDENCE = (
    "Before writing a check, state the expected behavior and support it with "
    "independent evidence from existing project code, documentation or tests. "
    "Identify what that evidence leaves ambiguous. Avoid assuming that the "
    "current implementation or your own patch defines the intended behavior."
)
REVIEW = (
    "You are independently reviewing another worker's proposed repair in the "
    "working tree. Inspect the diff and original request. Challenge unsupported "
    "assumptions about expected behavior using existing project evidence. Run a "
    "focused check. Correct any concrete errors you find directly in the working "
    "tree. If the repair is sound, leave it unchanged. If no patch exists, solve "
    "the request. An existing sound patch satisfies the task requirement to edit source. Report what you checked and why."
)


def start(name, inst, volume):
    start_checkout(name, inst, volume)
    patch = source.get()
    if patch:
        subprocess.run(
            [
                "podman",
                "exec",
                "-i",
                name,
                "git",
                "-C",
                "/testbed",
                "apply",
                "--whitespace=nowarn",
                "-",
            ],
            input=patch,
            check=True,
            timeout=90,
        )


def setup(root, phase):
    wave = root.parent
    load = nr.configure(wave)
    allowed = json.loads((wave / "tasks.json").read_text())
    if not allowed or len(set(allowed)) != len(allowed):
        raise ValueError("Invalid issue selection")
    instances = load(None)
    selected = {t: instances[t] for t in allowed}
    exp.load = lambda _: selected
    exp.ARMS = {
        "pairs": ("both", "evidence"),
        "review": ("review",),
        "smoke": ("both", "evidence", "review"),
    }[phase]
    exp.PROMPTS.update(
        evidence=exp.PROMPTS["both"] + "\n\n" + EVIDENCE,
        review=exp.PROMPTS["both"] + "\n\n" + REVIEW,
    )
    original = exp.manifest
    patches = {}

    def manifest(plan):
        data = original(plan)
        for f in (Path(__file__), Path(nr.__file__), wave / "tasks.json"):
            data["hashes"][f.name] = nr.hs.digest(f)
        data["source_patches"] = {
            t: exp.wire.digest(p.decode()) for t, p in patches.items()
        }
        return data

    def schedule(ids, arms=exp.ARMS):
        order = sorted(ids)
        random.Random(20261220).shuffle(order)
        for i, t in enumerate(order):
            for a in arms[:: (-1 if i % 2 else 1)]:
                yield [1, t, a]

    if phase == "review":
        base = wave / "pairs"
        expected = manifest(list(schedule(selected, ("both", "evidence"))))
        if json.loads((base / "manifest.json").read_text()) != expected:
            raise ValueError("Baseline manifest changed")
        for t in allowed:
            folder = base / "1" / t / "both"
            row = run.verified(folder, [1, t, "both"])
            inst = selected[t]
            brief = nr.swe.PROMPT_CONTAINER_TMPL.format(
                repo=inst["repo"],
                instance_id=t,
                problem_statement=inst["problem_statement"],
            )
            if (folder / "task.txt").read_text() != run.PREFIX + brief.replace(
                "\r\n", "\n"
            ).rstrip():
                raise ValueError(f"Different baseline brief {t}")
            patch = (folder / "model.patch").read_bytes()
            if nr.hs.digest(folder / "model.patch") != row["patch_sha256"]:
                raise ValueError(t)
            patches[t] = patch

    def trial(key, inst, folder):
        token = source.set(patches.get(key[1]))
        try:
            run_trial(key, inst, folder)
        finally:
            source.reset(token)

    exp.manifest = manifest
    exp.schedule = schedule
    run.start = start
    run.trial = trial
    exp.configure()


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    setup(root, root.name)
    run.main()
