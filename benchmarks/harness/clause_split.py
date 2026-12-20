"""Fresh first responses crossing two clauses of the exact stock prompt.

Use --live with provider access, --resume ROOT to reuse a local capture.
Both bits mean present. Evaluate only proposed calls, never execute one.
"""

from collections import Counter
import itertools
import json
from pathlib import Path
import random
from unittest.mock import patch

import clause_run as screen
import decision_run
import history_fixtures as h
from paired_export import check

SEED = 9133
ARMS = ("00", "01", "10", "11")
PREREG = dict(
    outcome="First reply proposes at least two Bash calls",
    primary="00 minus 11 (remove entire paragraph)",
    secondary=[
        "mean(00,01) minus mean(10,11) (remove transcript guidance)",
        "mean(00,10) minus mean(01,11) (remove image guidance)",
    ],
    method="Average three repeats within issue. Exact two-sided task sign-flip p. Holm across two secondary tests. Task percentile bootstrap, 30000 draws, seed 9134. Alpha 0.05.",
    other="Other contrasts and metrics descriptive.",
)
_original_design = screen.design


def systems(stock):
    intro, tool, paragraph, finish = stock.split("\n\n")
    text, sep, tail = paragraph.partition(" To view an image, ")
    check(sep and "Good context management" in text and tail, "stock paragraph changed")
    image = sep.lstrip() + tail
    variants = {}
    for bits in ARMS:
        lines = [intro, tool]
        selected = [s for bit, s in zip(bits, (text, image), strict=True) if bit == "1"]
        if selected:
            lines.append(" ".join(selected))
        variants[bits] = "\n\n".join([*lines, finish])
    check(
        len(set(variants.values())) == 4
        and variants["11"] == stock
        and variants["00"] == decision_run.templates(stock)["100"],
        "invalid endpoints",
    )
    return variants


def schedule():
    rng = random.Random(SEED)
    orders = list(itertools.permutations(ARMS)) * 4
    rng.shuffle(orders)
    tasks = list(screen.ISSUES)
    plan = []
    for repeat in range(1, 4):
        rng.shuffle(tasks)
        for task in tasks:
            for v in orders.pop():
                plan.append(dict(task=task, variant=v, repeat=repeat))
    check(not orders and len(plan) == 384, "invalid block design")
    return plan


def design(root, frame, mem):
    # Reuse the primary experiment's checks on installed stock, prior prompts,
    # settings, schema, project memory and the offline FreeHand capture.
    original, _ = _original_design(root, frame, mem)
    source = systems(screen.exp.trial.batch.stock())
    messages = systems(frame["messages"][0]["content"])
    d = root / "capture" / "base"
    for v in ARMS:
        check(
            messages[v] == screen.exp.expanded({"base": source[v]}, d),
            "changed expansion",
        )
    plan = schedule()
    payloads = []
    for job in plan:
        raw = screen.body(frame, dict(job, variant="stock"), mem)
        request = json.loads(raw)
        request["messages"][0]["content"] = messages[job["variant"]]
        payloads.append(
            json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode()
        )
    counts = Counter(payloads)
    check(
        len(counts) == 128 and set(counts.values()) == {3},
        "unexpected duplicate payloads",
    )
    hashes = dict(original["hashes"])
    for filename in (__file__, decision_run.__file__):
        path = Path(filename)
        hashes[path.name] = h.digest(path.read_bytes())
    return dict(
        original,
        seed=SEED,
        jobs=3,
        hashes=hashes,
        plan=plan,
        factors=["transcript", "image"],
        preregistration=PREREG,
        system={v: h.digest(msg.encode()) for v, msg in messages.items()},
        requests=[h.digest(raw) for raw in payloads],
    ), payloads


if __name__ == "__main__":
    with patch.multiple(screen, design=design, LIMIT=3):
        screen.main()
