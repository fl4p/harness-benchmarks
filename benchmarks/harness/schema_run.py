"""Measure the Bash description field alone, without changing installed defaults."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
import urllib.error

import batch_run as batch
import history_fixtures as h
import history_run as history
import loop_cases as cases
import loop_launch as launch
import loop_run as loop
import loop_wire as wire
import paired
from paired_export import check
import run

SEED = 9125
ARMS = ("base", "lean")


def schedule():
    rename = dict(zip(loop.CLIENTS, ARMS))
    return [
        dict(j, clients=[rename[c] for c in j["clients"]]) for j in loop.schedule(SEED)
    ]


def hashes():
    return dict(
        batch.hashes(),
        **{
            k: h.digest((run.HERE / k).read_bytes())
            for k in ("schema_run.py", "schema_meter.py")
        },
    )


def compare(schemas):
    tools = deepcopy(schemas["base"])
    check(len(tools) == 1 and tools[0]["function"]["name"] == "bash", "tool name")
    schema = tools[0]["function"]["parameters"]
    check(
        schema["properties"].pop("description")["type"] == "string",
        "description property",
    )
    schema["required"].remove("description")
    check(
        schema["required"] == ["command"] and tools == schemas["lean"],
        "unmatched schemas",
    )


def worker(d, server):
    check(d.name in ARMS, "assignment")
    s = launch.Session(d, "freehand", server)
    s.cmd[1] = str(run.HERE / "schema_meter.py")
    s.env["FH_SCHEMA_ARM"] = d.name
    return s


def probe(root, mem):
    schemas = {}
    for arm in ARMS:

        def mock(raw, project):
            b = json.loads(raw)
            check(schemas.setdefault(arm, b["tools"]) == b["tools"], "unstable tools")
            return launch.simulated(raw, project)

        with wire.gateway("mock", mock) as server:
            d = root / "probe" / arm
            (d / "work/.tmp").mkdir(parents=True)
            (d / "private").write_text("private")
            sess = worker(d, server)
            try:
                sess.turn(launch.prompt("Exercise Bash once.", mem))
                check(
                    (d / "work/.tmp/executed").is_file()
                    and len(list(run.lines(d / "wire-1"))) == 2,
                    "probe",
                )
            finally:
                sess.close()
    compare(schemas)
    print(
        "Both Bash tools verified. Only the description argument differs.", flush=True
    )
    return schemas


def fingerprint(tools):
    return h.digest(json.dumps(tools, sort_keys=True).encode())


def attempt(d, src, task, mem, server):
    (d / "work/.tmp").mkdir(parents=True)
    h.write(d / "work", src)
    s = worker(d, server)
    try:
        start = time.monotonic()
        s.turn(launch.prompt(cases.ISSUES[task], mem))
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
        s.close()


def setup(root, jobs, mem, schemas):
    cal = history.preflight()
    with ThreadPoolExecutor(4) as pool:
        cal += list(pool.map(cases.calibrate, cases.EXTRA))
    check({c["name"] for c in cal} == set(cases.ISSUES), "incomplete fixtures")
    system = h.digest(batch.stock().encode())
    m = dict(
        seed=SEED,
        jobs=jobs,
        model=wire.MODEL,
        effort="high",
        plan=schedule(),
        runtime=loop.version(),
        hashes=hashes(),
        issues=cases.ISSUES,
        calibration=cal,
        project="fhbench-" + secrets.token_hex(6),
        memory_hash=h.digest(mem.encode()),
        system={a: system for a in ARMS},
        schema={a: fingerprint(schemas[a]) for a in ARMS},
        prompts={
            task: h.digest(launch.prompt(issue, mem).encode())
            for task, issue in cases.ISSUES.items()
        },
    )
    paired.save(root / "manifest.json", m)
    (root / "memory").write_text(mem)
    print("Calibrated", len(cal), "issues", flush=True)
    return m


def location(root, j):
    return root / f"pair-{j['pair']:03d}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--jobs", type=int, default=24)
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    root = (
        args.resume or Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-schema."))
    ).resolve()
    print(root, flush=True)
    mem = (root / "memory").read_text() if args.resume else launch.memory()
    schemas = probe(root / ("check-" + secrets.token_hex(3)), mem)
    m = (
        run.read(root / "manifest.json")
        if args.resume
        else setup(root, args.jobs, mem, schemas)
    )
    check(
        m["hashes"] == hashes()
        and m["runtime"] == loop.version()
        and m["plan"] == schedule()
        and m["memory_hash"] == h.digest(mem.encode())
        and m["schema"] == {a: fingerprint(schemas[a]) for a in ARMS},
        "runner mismatch",
    )
    src = {c["name"]: h.snapshot(c["parent"]) for c in m["calibration"]}
    for c in m["calibration"]:
        check(h.fingerprint(src[c["name"]]) == c["bad"]["source"], "starter")
    plan = [
        j
        for j in m["plan"]
        if not all((location(root, j) / a / "complete.json").is_file() for a in ARMS)
    ]
    print("Remaining pairs", len(plan), flush=True)
    if not args.live or not plan:
        return
    check(bool(os.environ.get("FIREWORKS_API_KEY")), "key missing")
    with wire.forward(
        json.dumps(
            dict(
                model=wire.MODEL,
                reasoning_effort="high",
                messages=[dict(role="user", content="Reply OK")],
            )
        ).encode(),
        m["project"],
    ) as f:
        check(json.load(f)["model"] == wire.MODEL, "route")
    stopped = threading.Event()

    def forward(raw, project):
        b = json.loads(raw)
        system = b["messages"][0]["content"]
        d = Path(
            system.split("Your editable context is stored in ", 1)[1].split(
                "/fh/sessions/", 1
            )[0]
        )
        check(
            d.parent.parent == root
            and d.name in ARMS
            and schemas[d.name] == b["tools"],
            "schema mismatch",
        )
        wire.append(
            d / "tools.jsonl",
            dict(request=h.digest(raw), schema=fingerprint(b["tools"])),
        )
        if stopped.is_set():
            raise ValueError("provider unavailable")
        try:
            return wire.forward(raw, project)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 412):
                stopped.set()
            raise

    with wire.gateway(m["project"], forward) as server:

        def pair(j):
            if stopped.is_set():
                return
            loc = location(root, j)
            if loc.exists():
                check(args.resume, "unexpected existing worker")
                loc.rename(
                    root / ("interrupted-" + loc.name + "-" + secrets.token_hex(4))
                )
            for arm in j["clients"]:
                if stopped.is_set():
                    return
                try:
                    attempt(loc / arm, src[j["task"]], j["task"], mem, server)
                except Exception as exc:
                    print(
                        "Error",
                        j["pair"],
                        arm,
                        type(exc).__name__,
                        str(exc)[:65],
                        flush=True,
                    )
                    return

        with ThreadPoolExecutor(m["jobs"]) as pool:
            jobs = [pool.submit(pair, j) for j in plan]
            for i, future in enumerate(as_completed(jobs), 1):
                future.result()
                if i % 10 == 0 or i == len(plan):
                    print("Pairs processed", i, flush=True)
    check(
        all(
            (location(root, j) / a / "complete.json").is_file()
            for a in ARMS
            for j in plan
        ),
        "incomplete run",
    )


if __name__ == "__main__":
    main()
