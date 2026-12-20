"""Interleave minimal Pi with stock FreeHand and three compact FreeHand prompts."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import random
import secrets
import tempfile
import threading
import time
from urllib.error import HTTPError

import adapted_run
import batch_probe
import decision_run as trial
import history_fixtures as h
import loop_launch as launch
import loop_run as loop
import loop_wire as wire
import paired
from paired_export import check
from paired_stats import DATA
import prompt_run as harness
import run

SEED = 9136
ARMS = ("pi", "base", "mini", "edit", "both")
ISSUES, cases = trial.ISSUES, trial.cases
location, expanded, render = trial.location, trial.expanded, trial.render
combined = trial.combined
CONTRASTS = (("pi", "mini"), ("base", "mini"), ("mini", "edit"), ("mini", "both"))
PREREG = dict(
    primary="Estimated total reported USD / public and hidden passes, right vs left, all three repetitions including failures",
    contrasts=[list(p) for p in CONTRASTS],
    method="Two-sided label swaps of whole issues, Holm across four cost contrasts at 0.05. 10000 paired issue resamples for 95% intervals.",
    secondary="Tool calls, completed model requests, grade, elapsed time, batching and usage. Report fully metered pair sensitivity for missing usage.",
    design="Fresh sandbox per draft, three randomized rounds, dispatch each task's five variants together in rotated order. No review or total worker deadline.",
)


def schedule():
    rng = random.Random(SEED)
    tasks = list(ISSUES)
    rng.shuffle(tasks)
    orders = {}
    for i in range(0, len(tasks), 5):
        seq = list(ARMS)
        rng.shuffle(seq)
        for j, t in enumerate(tasks[i : i + 5]):
            orders[t] = [seq[k:] + seq[:k] for k in ((j + 2 * r) % 5 for r in range(3))]
    plan = []
    for r in range(3):
        rng.shuffle(tasks)
        for t in tasks:
            plan.append(
                dict(pair=len(plan) + 1, task=t, repeat=r + 1, clients=orders[t][r])
            )
    return plan


def templates(pi):
    mini = adapted_run.ADAPTED
    edit = mini + "\n\n" + trial.EDIT
    return dict(
        pi=pi,
        base=harness.batch.stock(),
        mini=mini,
        edit=edit,
        both=edit + "\n\n" + trial.GROUP,
    )


def transport(messages, tools, allowed, send):
    pi_paths = {render(messages, d): d for d in allowed if d.name == "pi"}

    def forward(raw, project):
        b = json.loads(raw)
        system = b["messages"][0]
        if system.get("content") in pi_paths:
            d = pi_paths[system["content"]]
            check(
                system["role"] == "system"
                and len([m for m in b["messages"] if m["role"] == "system"]) == 1
                and b["tools"] == tools["pi"],
                "Pi request drift",
            )
            wire.append(
                d / "tools.jsonl",
                dict(
                    request=h.digest(raw),
                    schema=harness.fingerprint(b["tools"]),
                    system=h.digest(system["content"].encode()),
                ),
            )
        else:
            d = harness.verify(raw, messages, tools["base"], allowed)
            check(d.name != "pi", "wrong harness")
        return send(raw, project)

    return forward


def session(d, messages, server):
    (d / "system").write_text(render(messages, d))
    pi = d.name == "pi"
    sess = launch.Session(d, "pi" if pi else "freehand", server)
    if not pi:
        sess.cmd[1] = str(run.HERE / "batch_meter.py")
        sess.env["FH_BENCH_PROMPT"] = str(d / "system")
    return sess


def probe(root, mem):
    frames = batch_probe.templates(root)
    system = frames["pi"]["messages"][0]["content"]
    cwd = str(root / "capture/pi/work")
    check(system.count(cwd) == 1 and harness.CWD not in system, "Pi working directory")
    messages = templates(system.replace(cwd, harness.CWD))
    tools = {a: frames["pi" if a == "pi" else "freehand"]["tools"] for a in ARMS}
    paths = {root / "probe" / a for a in ARMS}
    with wire.gateway(
        "mock", transport(messages, tools, paths, launch.simulated)
    ) as server:
        for d in sorted(paths):
            (d / "work/.tmp").mkdir(parents=True)
            (d / "private").write_text("private")
            sess = session(d, messages, server)
            try:
                sess.turn(launch.prompt("Exercise Bash once.", mem))
                check(
                    (d / "work/.tmp/executed").is_file()
                    and all(
                        len(list(run.lines(d / name))) == 2
                        for name in ("tools.jsonl", "wire-1")
                    ),
                    "sandbox probe",
                )
            finally:
                sess.close()
    return messages, tools


def design(jobs, mem, messages, tools):
    return dict(
        seed=SEED,
        jobs=jobs,
        model=wire.MODEL,
        effort="high",
        plan=schedule(),
        runtime=loop.version(),
        hashes={
            **trial.hashes(),
            "compact_run.py": h.digest(Path(__file__).read_bytes()),
        },
        issues=ISSUES,
        memory_hash=h.digest(mem.encode()),
        system={a: h.digest(v.encode()) for a, v in messages.items()},
        schema={a: harness.fingerprint(v) for a, v in tools.items()},
        prompts={
            k: h.digest(launch.prompt(t, mem).encode()) for k, t in ISSUES.items()
        },
        preregistration=PREREG,
    )


def verify(m):
    ref = run.read(DATA / "decision-manifest.json")
    check(
        all(
            m[k] == ref[k]
            for k in (
                "calibration",
                "runtime",
                "model",
                "effort",
                "issues",
                "prompts",
                "memory_hash",
            )
        ),
        "reference drift",
    )
    pi = run.read(DATA / "pi-system-manifest.json")["system"]["pi_prompt"]
    check(
        m["system"]
        == {
            k: h.digest(v.encode()) if k != "pi" else pi
            for k, v in templates("").items()
        }
        and m["system"]["base"] == ref["system"]["000"]
        and m["system"]["mini"]
        == run.read(DATA / "adapted-original-manifest.json")["system"]["adapted"],
        "prompt mismatch",
    )
    check(
        set(m["schema"]) == set(ARMS)
        and {m["schema"][k] for k in ARMS[1:]} == {ref["schema"]["000"]}
        and m["schema"]["pi"] != m["schema"]["base"],
        "schema mismatch",
    )
    check(
        m["preregistration"] == PREREG
        and m["seed"] == SEED
        and m["plan"] == schedule(),
        "design mismatch",
    )


def attempt(d, src, task, mem, messages, server):
    if d.exists():
        d.rename(
            d.parents[1]
            / f"interrupted-{d.parent.name}-{d.name}-{secrets.token_hex(4)}"
        )
    (d / "work/.tmp").mkdir(parents=True)
    h.write(d / "work", src)
    sess = session(d, messages, server)
    try:
        start = time.monotonic()
        sess.turn(launch.prompt(ISSUES[task], mem))
        files, public = loop.capture(d, src, d / "draft")
        total = time.monotonic() - start
        paired.save(
            d / "complete.json",
            dict(
                start_s=start,
                draft_s=total,
                public=public,
                submission=h.fingerprint(files),
            ),
        )
    finally:
        sess.close()


def live(root, m, mem, messages, tools):
    todo = {
        location(root, j) / a: j["task"]
        for j in m["plan"]
        for a in j["clients"]
        if not (location(root, j) / a / "complete.json").exists()
    }
    if not todo:
        return
    src = {c["name"]: h.snapshot(c["parent"]) for c in m["calibration"]}
    for c in m["calibration"]:
        check(h.fingerprint(src[c["name"]]) == c["bad"]["source"], "starter changed")
    check(bool(os.environ.get("FIREWORKS_API_KEY")), "key missing")
    request = dict(
        model=wire.MODEL,
        reasoning_effort="high",
        messages=[dict(role="user", content="Reply OK")],
    )
    with wire.forward(json.dumps(request).encode(), m["project"]) as f:
        check(json.load(f)["model"] == wire.MODEL, "model")
    stop = threading.Event()

    def send(raw, project):
        check(not stop.is_set(), "provider unavailable")
        try:
            return wire.forward(raw, project)
        except HTTPError as exc:
            if exc.code in (401, 403, 412):
                stop.set()
            raise

    with wire.gateway(m["project"], transport(messages, tools, todo, send)) as server:

        def work(d, task):
            if not stop.is_set():
                attempt(d, src[task], task, mem, messages, server)

        with ThreadPoolExecutor(m["jobs"]) as pool:
            jobs = {pool.submit(work, d, t): d for d, t in todo.items()}
            for i, future in enumerate(as_completed(jobs), 1):
                d = jobs[future]
                if future.exception():
                    print(
                        "Error",
                        d.parent.name,
                        d.name,
                        type(future.exception()).__name__,
                        flush=True,
                    )
                if i % 40 == 0 or i == len(todo):
                    print("Processed", i, "of", len(todo), flush=True)
    check(all((d / "complete.json").exists() for d in todo), "incomplete run")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=32)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    root = (
        args.resume or Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-compact."))
    ).resolve()
    print(root, flush=True)
    mem = (root / "memory").read_text() if args.resume else launch.memory()
    messages, tools = probe(root / ("check-" + secrets.token_hex(4)), mem)
    print("All five prompts and both Bash schemas verified offline", flush=True)
    expected = design(args.jobs, mem, messages, tools)
    if args.resume:
        m = run.read(root / "manifest.json")
        check(all(m[k] == v for k, v in expected.items()), "changed configuration")
    else:
        cal = harness.history.preflight()
        with ThreadPoolExecutor(4) as pool:
            cal += list(pool.map(cases.calibrate, trial.EXTRA))
        m = dict(expected, calibration=cal, project="fhbench-" + secrets.token_hex(6))
        paired.save(root / "manifest.json", m)
        (root / "memory").write_text(mem)
    verify(m)
    print("All 32 fixtures match prior trials", flush=True)
    if args.live:
        live(root, m, mem, messages, tools)


if __name__ == "__main__":
    with combined():
        main()
