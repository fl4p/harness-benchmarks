"""Randomize three system instructions independently on 32 FreeHand tasks."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import json
import os
from pathlib import Path
import random
import secrets
import tempfile
import threading
from unittest.mock import patch
from urllib.error import HTTPError

import adapted_holdout as extra
import adapted_run as compact
import history_fixtures as h
import loop_cases as cases
import paired
from paired_export import check
import prompt_run as trial
import run

SEED = 9132
ARMS = tuple(f"{i:03b}" for i in range(8))
ISSUES = {**cases.ISSUES, **extra.ISSUES}
EXTRA = cases.EXTRA + extra.CASES
wire = trial.wire
location, render, expanded = trial.location, trial.render, trial.expanded
_existing_tests = cases.regression

SCREEN = "transcript"
EDIT = "Once you know where the behavior comes from and how to check the fix, make the smallest complete change. Read more only to resolve a specific question that could change the implementation."
GROUP = "Apply related edits together before running a focused check. Use its result to decide whether another edit is needed."


def regression(rev, selection):
    if any(rev.startswith(short) for _, short, _ in extra.CASES):
        return extra.regression(rev, selection)
    return _existing_tests(rev, selection)


@contextmanager
def combined():
    with patch.multiple(cases, ISSUES=ISSUES, EXTRA=EXTRA, regression=regression):
        yield


def schedule():
    """Every issue sees all eight prompts once. Balance position within each round."""
    rng = random.Random(SEED)
    tasks = list(ISSUES)
    rng.shuffle(tasks)
    offsets = {t: i % 8 for i, t in enumerate(tasks)}
    order = list(ARMS)
    rng.shuffle(order)
    plan = []
    for r in range(4):
        rng.shuffle(tasks)
        for task in tasks:
            clients = [order[(offsets[task] + 2 * r + i) % 8] for i in range(2)]
            plan.append(
                dict(pair=len(plan) + 1, task=task, repeat=r + 1, clients=clients)
            )
    return plan


def screened(stock):
    identity, tools, rules, cwd = compact.ADAPTED.split("\n\n")
    intro, tool, transcript, finish = stock.split("\n\n")
    if SCREEN == "identity":
        return "\n\n".join((identity, tool, transcript, finish))
    if SCREEN == "tool":
        return "\n\n".join((intro, tools, transcript, finish))
    if SCREEN == "transcript":
        return "\n\n".join((intro, tool, finish))
    if SCREEN == "cwd":
        return stock + "\n\n" + cwd
    line = dict(
        zip(("bash", "concise", "paths", "done"), rules.splitlines()[1:-1], strict=True)
    )[SCREEN]
    return stock + "\n\n" + line.removeprefix("- ")


def templates(stock):
    return {
        bits: (screened(stock) if bits[0] == "1" else stock)
        + ("\n\n" + EDIT if bits[1] == "1" else "")
        + ("\n\n" + GROUP if bits[2] == "1" else "")
        for bits in ARMS
    }


def probe(root, mem):
    messages = templates(trial.batch.stock())
    check(len(set(messages.values())) == 8, "duplicate treatments")
    tools = None

    def mock(raw, project):
        nonlocal tools
        if tools is None:
            tools = json.loads(raw)["tools"]
            check(
                "description" in tools[0]["function"]["parameters"]["required"],
                "description",
            )
        trial.verify(raw, messages, tools, {d})
        return trial.launch.simulated(raw, project)

    with wire.gateway("mock", mock) as server:
        for arm in ARMS:
            d = root / "probe" / arm
            (d / "work/.tmp").mkdir(parents=True)
            (d / "system").write_text(render(messages, d))
            (d / "private").write_text("private")
            sess = trial.launch.Session(d, "freehand", server)
            sess.cmd[1] = str(run.HERE / "batch_meter.py")
            sess.env["FH_BENCH_PROMPT"] = str(d / "system")
            try:
                sess.turn(trial.launch.prompt("Exercise Bash once.", mem))
                check(
                    (d / "work/.tmp/executed").is_file()
                    and len(list(run.lines(d / "tools.jsonl"))) == 2
                    and len(list(run.lines(d / "wire-1"))) == 2,
                    "probe",
                )
            finally:
                sess.close()
    print("All eight system messages verified with stock Bash", flush=True)
    return messages, tools


def hashes():
    return {**extra.hashes(), "decision_run.py": h.digest(Path(__file__).read_bytes())}


def design(jobs, mem, templates, tools):
    with patch.multiple(
        compact, ARMS=ARMS, SEED=SEED, hashes=hashes, schedule=schedule
    ):
        return dict(
            compact.design(jobs, mem, templates, tools), factors=[SCREEN, EDIT, GROUP]
        )


def launch(root, m, mem, messages, tools):
    src = {c["name"]: h.snapshot(c["parent"]) for c in m["calibration"]}
    check(set(src) == set(ISSUES), "incomplete fixtures")
    for c in m["calibration"]:
        check(h.fingerprint(src[c["name"]]) == c["bad"]["source"], "starter")
    plan = [
        j
        for j in m["plan"]
        if not all(
            (location(root, j) / a / "complete.json").is_file() for a in j["clients"]
        )
    ]
    if not plan:
        return
    check(bool(os.environ.get("FIREWORKS_API_KEY")), "key missing")
    request = dict(
        model=wire.MODEL,
        reasoning_effort="high",
        messages=[dict(role="user", content="Reply OK")],
    )
    with wire.forward(json.dumps(request).encode(), m["project"]) as f:
        check(json.load(f)["model"] == wire.MODEL, "model")
    stopped = threading.Event()
    allowed = {location(root, j) / a for j in plan for a in j["clients"]}

    def forward(raw, project):
        trial.verify(raw, messages, tools, allowed)
        check(not stopped.is_set(), "provider unavailable")
        try:
            return wire.forward(raw, project)
        except HTTPError as e:
            if e.code in (401, 403, 412):
                stopped.set()
            raise

    with wire.gateway(m["project"], forward) as server:

        def pair(j):
            if stopped.is_set():
                return
            loc = location(root, j)
            if loc.exists():
                loc.rename(
                    root / ("interrupted-" + loc.name + "-" + secrets.token_hex(4))
                )
            for arm in j["clients"]:
                if stopped.is_set():
                    return
                d = loc / arm
                try:
                    trial.batch.attempt(
                        d, src[j["task"]], j["task"], mem, server, render(messages, d)
                    )
                except Exception as exc:
                    print("Error", j["pair"], arm, type(exc).__name__, flush=True)
                    return

        with ThreadPoolExecutor(m["jobs"]) as pool:
            jobs = [pool.submit(pair, j) for j in plan]
            for i, future in enumerate(as_completed(jobs), 1):
                future.result()
                if i % 10 == 0 or i == len(plan):
                    print("Pairs processed", i, flush=True)
    check(all((d / "complete.json").is_file() for d in allowed), "incomplete run")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=24)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    root = (
        args.resume or Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-decision."))
    ).resolve()
    print(root, flush=True)
    mem = (root / "memory").read_text() if args.resume else trial.launch.memory()
    messages, tools = probe(root / ("check-" + secrets.token_hex(4)), mem)
    expected = design(args.jobs, mem, messages, tools)
    if args.resume:
        m = run.read(root / "manifest.json")
        check(
            all(m[k] == v for k, v in expected.items()), "runner or treatment changed"
        )
    else:
        cal = trial.history.preflight()
        with ThreadPoolExecutor(4) as pool:
            cal += list(pool.map(cases.calibrate, EXTRA))
        m = dict(expected, calibration=cal, project="fhbench-" + secrets.token_hex(6))
        paired.save(root / "manifest.json", m)
        (root / "memory").write_text(mem)
    print("Calibrated", len(m["calibration"]), "issues", flush=True)
    if args.live:
        launch(root, m, mem, messages, tools)


if __name__ == "__main__":
    with combined():
        main()
