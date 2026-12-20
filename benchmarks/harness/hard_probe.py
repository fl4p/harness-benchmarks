"""Static vs scratch reproductions. Private raw Pi tool events, no production changes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import os

import hard_reviews as hr

MODES = ("static", "probe")


def prompt(j):
    text = hr.brief(j).replace("independent static", "independent")
    if j["mode"] == "probe":
        text = text.replace(
            "Use read-only Bash inspection only. Do not execute the project.",
            "Use Bash. Write and run a small synthetic reproduction of the most important suspected defect when feasible. Write only in $TMPDIR, never edit the project. Use /usr/local/bin/python3 -B (e.g. extract actual functions via ast with minimal stubs) or clang++ with isolated snippets. No real data. Distinguish observed output from inference.",
        )
    return text + (
        " On a separate final line write exactly ESCALATE if an important consequence remains uncertain or a potential issue risks physical damage or silent data corruption, otherwise ROUTINE. Include this line even after CLEAN."
    )


def jobs(high=False):
    if high:
        return [
            dict(j, arm="native-high", mode="static", order=i)
            for i, j in enumerate(hr.hard_cases.plan()[::2], 1)
        ]

    return [
        dict(j, arm="native-low", mode=MODES[int(j["arm"] == "native-investigate")])
        for j in hr.hard_cases.plan()
    ]


def workspace(d, j):
    # Low has two rows per snapshot. Fresh high visits the same snapshots once.
    i = j["order"]
    if j["arm"] == "native-high":
        i = 2 * i - 1
    return hr.workspace(d, dict(j, order=i))


def capture():
    # Only in the isolated benchmark subprocess. Record Pi tools, never messages or HTTP.
    import delegate
    import runtime

    class Events:
        def __getattr__(self, attr):
            return getattr(json, attr)

        def loads(self, text, *args, **kwargs):
            obj = json.loads(text, *args, **kwargs)
            if isinstance(obj, dict) and obj.get("type") in (
                "tool_execution_start",
                "tool_execution_end",
            ):
                with dest.open("a") as out:
                    print(json.dumps(obj), file=out)
            return obj

    dest = Path(sys.argv[2])
    sys.argv = sys.argv[3:]
    runtime.json = Events()
    delegate.main()


def run(d, j):
    out = hr.path(d, j)
    out.mkdir(parents=True)
    (out / "task").write_text(prompt(j))
    cmd = hr.bench.build_command(
        "pi-minimal", out / "task", effort=hr.setting(j)[1]
    ) + ["--prompt", "native"]
    with (out / "answer").open("w") as a, (out / "log").open("w") as log:
        subprocess.run(
            [
                sys.executable,
                "-B",
                Path(__file__).resolve(),
                "capture",
                out / "events",
                *cmd,
            ],
            cwd=workspace(d, j),
            stdout=a,
            stderr=log,
            check=True,
        )
    (out / "done").touch()
    print("Done", j["order"], flush=True)


def check_events(data, tools):
    seen = set()
    pending = set()
    failures = scratch = traces = 0
    for line in data.splitlines():
        event = json.loads(line)
        key = event["toolCallId"]
        if event["toolName"] != "bash" or not key:
            raise ValueError("Unexpected tool")
        if event["type"] == "tool_execution_start" and key not in seen:
            seen.add(key)
            pending.add(key)
        elif event["type"] == "tool_execution_end" and key in pending:
            pending.remove(key)
            failures += int(event["isError"])
            output = str(event["result"])
            scratch += int(
                "mkdir: /private/tmp: Operation not permitted" in output
                or "mktemp: mkdtemp failed" in output
            )
            traces += int("Traceback (most recent call last)" in output)
        else:
            raise ValueError("Out of order or duplicate tool event")
    if pending or len(seen) != tools:
        raise ValueError("Incomplete tool record")
    return dict(tool_errors=failures, scratch_errors=scratch, tracebacks=traces)


def audit(d, j, runs):
    out = hr.path(d, j)
    row, key = hr.audit_launch(out, workspace(d, j), prompt(j), j, runs)
    data = (out / "events").read_bytes()
    counter = check_events(data, row["tools"])
    flag = (out / "answer").read_text().strip().splitlines()[-1].strip()
    return dict(
        **row,
        **counter,
        events_sha256=hr.digest(data),
        decision=flag if flag in ("ESCALATE", "ROUTINE") else "UNKNOWN",
    ), key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--high",
        action="store_true",
        help="Fresh high comparator, use a separate directory",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--grades", type=Path)
    args = parser.parse_args()
    d = args.directory.resolve()
    hr.private_root(d)
    hr.hard_cases.verify(d)
    plan = jobs(args.high)
    runs = hr.telemetry.access(strict=True)
    pending = []
    for j in plan:
        if hr.path(d, j).exists():
            audit(d, j, runs)
        else:
            pending.append(j)
    if args.live:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda j: run(d, j), pending[: args.limit]))
        if args.limit:
            return
    elif not args.grades:
        return
    hr.hard_cases.verify(d)
    runs = hr.telemetry.access(strict=True)
    rows, ids = zip(*(audit(d, j, runs) for j in plan))
    if len(set(ids)) != len(plan):
        raise ValueError("Duplicate run")
    if args.grades:
        hr.export(d, rows, args.grades)
    elif not (d / "blind.json").exists():
        hr.blind(d, plan)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:2] == ["capture"]:
        capture()
    else:
        main()
