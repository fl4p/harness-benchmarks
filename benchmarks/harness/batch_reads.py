"""Offline concurrency experiment with recorded read-only calls on clean starters.

Run with FreeHand's Python. Only replay complete batches of literal file reads.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from pathlib import Path
import random
import re
import shlex
import subprocess
import tempfile
import time

import history_fixtures as h
from batch_audit import location
from paired_export import check
from paired_stats import write_csv
import run


def literal_read(text, cwd, files):
    """Emit a newly quoted, fixed executable and arguments. Never run logged text."""
    text = text.removeprefix(f"cd {cwd} && ")
    try:
        args = shlex.split(text)
    except ValueError:
        return None
    if len(args) < 2 or args[-1] not in files or args[-1].startswith("-"):
        return None
    if args[0] == "cat" and len(args) == 2:
        exe = "/bin/cat"
    elif (
        args[:2] == ["sed", "-n"]
        and len(args) == 4
        and re.fullmatch(r"[0-9]+(?:,[0-9]+)?p", args[2])
    ):
        exe = "/usr/bin/sed"
    elif (
        args[0] == "grep"
        and len(args) in (3, 4)
        and (len(args) == 3 or re.fullmatch("-[niEF]+", args[1]))
        and not args[-2].startswith("-")
    ):
        exe = "/usr/bin/grep"
    else:
        return None
    return shlex.join([exe, *args[1:]])


def batches(d, files):
    pending = []
    for event in run.lines(d / "log-1"):
        if event["type"] == "tool_start":
            pending.append(
                literal_read(event["args"].get("command", ""), d / "work", files)
            )
        if event["type"] == "model_call":
            if len(pending) > 1 and all(pending):
                yield pending
            pending = []
    check(not pending, "unfinished tools")


@contextmanager
def sandbox(d):
    profile = d / "policy"
    profile.write_text(h.policy(d))
    actual = subprocess.Popen

    def restricted(argv, *args, **kwargs):
        check(
            argv[:2] == ["/bin/bash", "-c"] and kwargs["cwd"] == str(d / "work"),
            "unexpected command",
        )
        return actual(
            ["/usr/bin/sandbox-exec", "-f", str(profile), *argv], *args, **kwargs
        )

    subprocess.Popen = restricted
    try:
        yield
    finally:
        subprocess.Popen = actual


def replay(pool, workers, commands, parallel):
    def execute(i):
        worker = workers[i]
        worker.meta["turn"] += 1
        result = worker.tool_bash({"command": commands[i]}, i + 1)
        check(re.search(r"\[exit [01], [0-9.]+s\]$", result), "unexpected read failure")
        path = worker.out_path(i + 1)
        # A long result names its full-output file, whose turn ID differs.
        # Compare the complete captured output too, including the omitted bytes.
        shown = re.sub(r", [0-9.]+s\]$", "]", result).replace(str(path), "<output>")
        return shown, h.digest(path.read_bytes())

    start = time.monotonic()
    out = list((pool.map if parallel else map)(execute, range(len(commands))))
    return out, time.monotonic() - start


def main():
    from freehand.runtime.agent import Agent

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    os.environ["PATH"] = "/bin:/usr/bin:/opt/homebrew/bin:/usr/local/bin"
    m = run.read(root / "batch-manifest.json")
    rng = random.Random(9124)
    data = []
    with ThreadPoolExecutor(4) as pool:
        for c in m["calibration"]:
            src = h.snapshot(c["parent"])
            check(h.fingerprint(src) == c["bad"]["source"], "starter")
            with tempfile.TemporaryDirectory(dir="/tmp") as t:
                d = Path(t).resolve()
                h.write(d / "work", src)
                workers = []
                with sandbox(d):
                    for j in m["plan"]:
                        if j["task"] != c["name"] or j["pair"] not in m["included"]:
                            continue
                        for arm in j["clients"]:
                            trial = location(root, j["pair"]) / arm
                            check(
                                (trial / "complete.json").is_file(), "incomplete trial"
                            )
                            for commands in batches(trial, src):
                                while len(workers) < len(commands):
                                    worker = Agent(d / f"reader-{len(workers)}")
                                    worker.cfg.update(
                                        workdir=str(d / "work"),
                                        shell_environment_policy=dict(
                                            inherit="none",
                                            set=dict(
                                                PATH="/bin:/usr/bin",
                                                HOME=str(d / "work"),
                                            ),
                                        ),
                                    )
                                    workers.append(worker)
                                order = [False, True]
                                rng.shuffle(order)
                                result = {
                                    p: replay(pool, workers, commands, p) for p in order
                                }
                                check(
                                    result[False][0] == result[True][0],
                                    "ordered output mismatch",
                                )
                                data.append(
                                    dict(
                                        pair=j["pair"],
                                        arm=arm,
                                        calls=len(commands),
                                        parallel_first=int(order[0]),
                                        serial_s=result[False][1],
                                        parallel_s=result[True][1],
                                    )
                                )
    check(data, "no eligible reads")
    write_csv(root / "batch-reads.csv", data)


if __name__ == "__main__":
    main()
