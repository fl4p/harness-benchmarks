"""Matched guide-only ablation. Runs paid DeepSeek Standard high trials on macOS."""

import argparse
import concurrent.futures
import csv
import hashlib
import json
from pathlib import Path
import random
import subprocess
import tempfile
import time

from docs_run import checked, runtime, submission, PY
from startup_cases import CASES
from routing import STANDARD, connection
from telemetry import estimate

GUIDES = Path.home() / ".local/state/startup-guides-20261216"
PACKS = ("pi", "claude", "codex")
ARMS = ("before", "after")
ROUTE = dict(
    role="worker",
    harness="pi-minimal",
    provider="fireworks",
    model=STANDARD,
    effort="high",
    web="offline",
    prompt="native",
)
EXEC = """import sys,json,copy
sys.path.insert(0,'.')
from solution import solve
values=json.loads(sys.stdin.read())
before=copy.deepcopy(values)
results=[solve(x) for x in values]
name=sys.argv[1]
if name in ("merge_intervals","deep_merge") and before != values:
    raise ValueError("input mutation")
if name=="dedupe_events":
    for inp,out in zip(values,results):
        if any(x is y for x in inp for y in out):
            raise ValueError("reused input event")
if name=="deep_merge":
    for inp,out in zip(values,results):
        if out is inp["base"] or out is inp["patch"]:
            raise ValueError("reused input object")
print(json.dumps(results,allow_nan=False))
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def grade(name, source):
    examples = CASES[name][2]
    if len(examples) < 6:
        raise ValueError("insufficient tests")
    with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
        folder = Path(tmp)
        checked(["/usr/bin/git", "init", "-q"], cwd=folder)
        (folder / "solution.py").write_bytes(source)
        scratch = folder / "scratch"
        scratch.mkdir()
        spec = runtime.profile(folder, folder, scratch, "reviewer")
        try:
            actual = checked(
                ["/usr/bin/sandbox-exec", "-p", spec, PY, "-IB", "-c", EXEC, name],
                cwd=folder,
                env=dict(
                    PATH=runtime.PATH, HOME=str(scratch), TMPDIR=str(scratch) + "/"
                ),
                timeout=10,
                input=json.dumps([e[0] for e in examples]),
            )
            return json.dumps(json.loads(actual), sort_keys=True) == json.dumps(
                [e[1] for e in examples], sort_keys=True
            )
        except (ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return False


def plan():
    rng = random.Random(1214)
    pairs = []
    for pack in PACKS:
        names = list(CASES)
        rng.shuffle(names)
        for i, name in enumerate(names):
            pairs.append((pack, name, i % 2))
    rng.shuffle(pairs)
    return pairs


def brief(name, recorded=False):
    _, contract, examples = CASES[name]
    interpreter = "python3" if recorded else PY
    return f"""Repair solve(value) in solution.py. {contract}
Example input/output pair: {json.dumps(examples[0])}.
Use Python 3.14 stdlib and /bin/bash. Small standalone offline task. Edit solution.py only, no Git commands or delegation. Run a focused check with {interpreter} -B, then summarize in one line."""


def trial(out, conn, index, pack, name, arm, guide, recorded=False):
    work = out / f"{index:03d}"
    work.mkdir()
    checked(["/usr/bin/git", "init", "-q"], cwd=work)
    (work / "solution.py").write_text(CASES[name][0])
    task = brief(name, recorded)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
        d = Path(tmp)
        with runtime.gateway(ROUTE, conn, d, work) as server:
            cmd, env = runtime.setup(
                d,
                work,
                work,
                ROUTE,
                f"http://127.0.0.1:{server.server_port}/v1",
                server.token,
            )
            cmd[1:1] = ["--append-system-prompt", guide]
            with (out / f"{index:03d}.jsonl").open("w") as log:
                p = subprocess.run(
                    cmd,
                    env=env,
                    cwd=work,
                    input=task,
                    text=True,
                    stdout=log,
                    stderr=subprocess.PIPE,
                )
        events = [
            json.loads(line)
            for line in (out / f"{index:03d}.jsonl").read_text().splitlines()
        ]
        calls = sum(e["type"] == "tool_execution_start" for e in events)
        launched = (
            (d / "launches").read_text().splitlines()
            if (d / "launches").exists()
            else []
        )
        answers = [
            e["message"]
            for e in events
            if e["type"] == "message_end" and e["message"]["role"] == "assistant"
        ]
        if (
            p.returncode
            or server.error
            or calls != len(launched)
            or not answers
            or answers[-1].get("stopReason") != "stop"
        ):
            raise RuntimeError(
                f"unverified {index}: {p.returncode} {server.error} {calls} {len(launched)}"
            )
        stats = dict(server.stats)
        runtime.summarize(stats, server, calls, start)
        cost = estimate(ROUTE, stats)
        if cost is None or not server.usages or stats["reported_model"] != STANDARD:
            raise RuntimeError("unverified usage")
        row = dict(
            index=index,
            pack=pack,
            name=name,
            arm=arm,
            first_input=server.usages[0]["prompt_tokens"],
            usd=cost,
            guide_sha256=sha(guide.encode()),
            task_sha256=sha(task.encode()),
            **stats,
        )
    try:
        submitted = submission(work)
    except (OSError, ValueError):
        submitted = b""
    row.update(solution_sha256=sha(submitted), passed=grade(name, submitted))
    (out / f"{index:03d}.json").write_text(json.dumps(row))
    print(
        index,
        pack,
        name,
        arm,
        row["first_input"],
        row["seconds"],
        row["passed"],
        flush=True,
    )
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--recorded-brief",
        action="store_true",
        help="Reproduce the original python3 check (3.9 on this Mac). Default explicitly pins the grader interpreter.",
    )
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3), default=3)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    allowed = json.loads(Path(__file__).with_name("startup_guides.json").read_text())
    guides = {}
    for key, expected in allowed.items():
        data = (GUIDES / key).read_bytes()
        if sha(data) != expected:
            raise RuntimeError("guide differs from reviewed, sanitized snapshot")
        guides[key] = data.decode()
    conn = connection(
        ROUTE, {}, json.loads((Path.home() / ".pi/agent/models.json").read_text())
    )
    pairs = plan()
    if args.reverse:
        pairs.reverse()

    def pair(item):
        i, (pack, name, flip) = item
        order = ARMS[::-1] if flip ^ args.reverse else ARMS
        return [
            trial(
                out,
                conn,
                2 * i + j,
                pack,
                name,
                arm,
                guides[pack + "." + arm],
                args.recorded_brief,
            )
            for j, arm in enumerate(order)
        ]

    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        rows = [row for block in pool.map(pair, enumerate(pairs)) for row in block]
    with (out / "runs.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
