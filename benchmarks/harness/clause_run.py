"""Screen eight FreeHand prompt changes using first responses only.

Run with --live to send the 576 requests after local validation. --resume ROOT
reuses captured request data and skips completed responses. No generated Bash
command, assistant text or reasoning is stored or executed.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
import json
import os
from pathlib import Path
import random
import secrets
import tempfile
import threading
import time

import adapted_holdout as extra
import adapted_run as exp
from batch_probe import observe
import history_fixtures as h
import loop_launch as launch
import loop_wire as wire
import paired
from paired_export import check
import run

SEED = 9131
FACTORS = ("identity", "tool", "bash", "concise", "paths", "done", "transcript", "cwd")
FULL = "11111101"
ISSUES = {**exp.cases.ISSUES, **extra.ISSUES}
LIMIT = 5
REF = run.HERE.parents[1] / "docs/harness-samples"


def fraction(offset):
    # All four singleton columns and the four triples have odd parity.
    # No sum of one, two or three columns is zero over GF(2). Varying
    # the last four intercepts partitions the full factorial into 16 blocks.
    columns = (1, 2, 4, 8, 7, 11, 13, 14)
    for x in range(16):
        row = sum(((x & c).bit_count() % 2) << (7 - i) for i, c in enumerate(columns))
        yield format(row ^ offset, "08b")


def schedule():
    rng = random.Random(SEED)
    tasks = list(ISSUES)
    check(len(tasks) == 32, "expected 32 tasks")
    rng.shuffle(tasks)
    offsets = list(range(16)) * 2
    rng.shuffle(offsets)
    plan = []
    for task, offset in zip(tasks, offsets, strict=True):
        cells = list(fraction(offset))
        for cols in combinations(range(8), 3):
            counts = Counter(tuple(c[i] for i in cols) for c in cells)
            check(
                len(counts) == 8 and set(counts.values()) == {2}, "unbalanced fraction"
            )
        variants = cells + ["stock", "adapted"]
        rng.shuffle(variants)
        for v in variants:
            plan.append(dict(task=task, variant=v))
    counts = Counter(j["variant"] for j in plan)
    check(
        counts.pop("stock") == counts.pop("adapted") == 32
        and len(counts) == 256
        and set(counts.values()) == {2},
        "unbalanced design",
    )
    return plan


def system(frame, v):
    stock = frame["messages"][0]["content"]
    if v == "stock":
        return stock
    identity, tool, transcript, _ = stock.split("\n\n")
    intro, tools, rules, cwd = exp.ADAPTED.replace(
        exp.trial.CWD, frame["messages"][1]["content"].splitlines()[2][5:]
    ).split("\n\n")
    if v == "adapted":
        return "\n\n".join((intro, tools, rules, cwd))
    lines = rules.splitlines()
    blocks = [intro if v[0] == "1" else identity, tools if v[1] == "1" else tool]
    if v[6] == "1":
        blocks.append(transcript)
    selected = [
        line for line, bit in zip(lines[1:-1], v[2:6], strict=True) if bit == "1"
    ]
    blocks.append("\n".join([lines[0], *selected, lines[-1]]))
    if v[7] == "1":
        blocks.append(cwd)
    return "\n\n".join(blocks)


def capture(root):
    # Ask the real CLI for a request. Return only a mock stop response.
    d = root / "capture" / "base"
    (d / "work/.tmp").mkdir(parents=True)
    frames = []

    def mock(raw, project):
        frames.append(json.loads(raw))
        return launch.simulated(b'{"messages":[{"role":"tool"}]}', project)

    with wire.gateway("offline", mock) as server:
        session = launch.Session(d, "freehand", server)
        try:
            session.turn("Inspect the project once.")
        finally:
            session.close()
    (frame,) = frames
    return frame


def body(frame, j, mem):
    user = launch.prompt(ISSUES[j["task"]], mem)
    s, u = frame["messages"]
    content = u["content"].replace("Inspect the project once.", user)
    request = dict(
        frame,
        messages=[
            dict(s, content=system(frame, j["variant"])),
            dict(u, content=content),
        ],
    )
    check(
        wire.verify(request, [user]) == [h.digest(user.encode())],
        "user content changed",
    )
    return json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode()


def design(root, frame, mem):
    stock = exp.trial.batch.stock()
    d = root / "capture" / "base"
    s, u = frame["messages"]
    check(
        s == dict(role="system", content=exp.expanded({"base": stock}, d)),
        "stock mismatch",
    )
    check(
        u["content"].endswith("Inspect the project once.\n")
        and u["content"].splitlines()[2] == f"cwd: {d}/work",
        "capture",
    )
    check(
        system(frame, FULL)
        == system(frame, "adapted")
        == exp.ADAPTED.replace(exp.trial.CWD, str(d / "work")),
        "adapted mismatch",
    )
    refs = {}
    prompts = {}
    for group in ("original", "new"):
        path = REF / f"adapted-{group}-manifest.json"
        m = run.read(path)
        refs[group] = h.digest(path.read_bytes())
        check(m["memory_hash"] == h.digest(mem.encode()), "changed memory")
        check(
            m["system"]
            == dict(
                base=h.digest(stock.encode()), adapted=h.digest(exp.ADAPTED.encode())
            ),
            "changed system",
        )
        check(m["schema"]["base"] == exp.fingerprint(frame["tools"]), "changed schema")
        check(m["model"] == wire.MODEL and m["effort"] == "high", "changed model")
        prompts.update(m["prompts"])
    check(
        prompts
        == {
            t: h.digest(launch.prompt(issue, mem).encode())
            for t, issue in ISSUES.items()
        },
        "changed task",
    )
    plan = schedule()
    payloads = [body(frame, j, mem) for j in plan]
    # The adapted anchor is also a factorial cell, present on two tasks.
    check(
        sorted(Counter(payloads).values()) == [1] * 572 + [2] * 2,
        "unexpected duplicates",
    )
    meta = dict(
        seed=SEED,
        jobs=LIMIT,
        model=wire.MODEL,
        effort="high",
        memory_hash=h.digest(mem.encode()),
        hashes={
            **extra.hashes(),
            "clause_run.py": h.digest(Path(__file__).read_bytes()),
        },
        references=refs,
        frame=exp.fingerprint(frame),
        factors=list(FACTORS),
        plan=plan,
        requests=[h.digest(raw) for raw in payloads],
    )
    return meta, payloads


def path_for(root, i):
    return root / f"response-{i:03}.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    root = (
        args.resume or Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-clause."))
    ).resolve()
    print(root, flush=True)
    if args.resume:
        frame = run.read(root / "frame.json")
        mem = (root / "memory").read_text()
        project = run.read(root / "manifest.json")["project"]
    else:
        frame = capture(root)
        mem = launch.memory()
        project = "fhbench-" + secrets.token_hex(6)
    meta, payloads = design(root, frame, mem)
    meta["project"] = project
    if args.resume:
        check(run.read(root / "manifest.json") == meta, "changed experiment")
    else:
        paired.save(root / "manifest.json", meta)
        paired.save(root / "frame.json", frame)
        (root / "memory").write_text(mem)
    todo = [i for i in range(len(payloads)) if not path_for(root, i).exists()]
    print("Validated", len(payloads), "requests,", len(todo), "remaining", flush=True)
    if not args.live or not todo:
        return
    check(bool(os.environ.get("FIREWORKS_API_KEY")), "key missing")
    stopped = threading.Event()

    def send(i):
        if stopped.is_set():
            return
        start = time.monotonic()
        try:
            result = observe(payloads[i], project)
        except Exception as e:
            code = getattr(e, "code", None)
            if code in (401, 402, 403, 412, 429):
                stopped.set()
            wire.append(
                root / "failed.jsonl",
                dict(index=i, error=type(e).__name__, status=code),
            )
            print("Error", i, type(e).__name__, code, flush=True)
            return
        paired.save(
            path_for(root, i),
            dict(
                meta["plan"][i],
                request_hash=meta["requests"][i],
                start=start,
                seconds=time.monotonic() - start,
                **result,
            ),
        )

    # The first planned request doubles as a route check.
    send(todo[0])
    check(path_for(root, todo[0]).exists(), "first request failed")
    with ThreadPoolExecutor(LIMIT) as pool:
        for i, _ in enumerate(pool.map(send, todo[1:]), 2):
            if i % 72 == 0 and not stopped.is_set():
                print("Processed", i, flush=True)
    check(all(path_for(root, i).is_file() for i in todo), "incomplete responses")


if __name__ == "__main__":
    main()
