"""Paired FreeHand drafts with the stock or minimal Pi system prompt."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import urllib.error

import batch_probe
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

SEED = 9128
ARMS = ("base", "pi_prompt")
CWD = "{benchmark_workdir}"


def schedule():
    rename = dict(zip(loop.CLIENTS, ARMS, strict=True))
    return [
        dict(j, clients=[rename[c] for c in j["clients"]]) for j in loop.schedule(SEED)
    ]


def hashes():
    return dict(
        batch.hashes(),
        **{
            k: h.digest((run.HERE / k).read_bytes())
            for k in ("batch_probe.py", "prompt_run.py")
        },
    )


def location(root, j):
    return root / f"pair-{j['pair']:03d}"


def fingerprint(tools):
    return h.digest(json.dumps(tools, sort_keys=True).encode())


def render(templates, d):
    return templates[d.name].replace(CWD, str(d / "work"))


def expanded(templates, d):
    (session,) = (d / "fh/sessions").glob("*/prompt.md")
    return (
        render(templates, d)
        .replace("{transcript_path}", str(session.with_name("transcript.json")))
        .replace("{image_part}", "an image_url part")
    )


def verify(raw, templates, tools, allowed):
    b = json.loads(raw)
    msg, user = b["messages"][:2]
    first = user["content"].splitlines()[:3]
    check(
        user["role"] == "user"
        and first[:2] == ["<context>", "<environment>"]
        and first[2].startswith("cwd: "),
        "FreeHand environment",
    )
    work = Path(first[2][5:])
    d = work.parent
    check(d in allowed and work == d / "work", "trial path")
    check(
        msg == dict(role="system", content=expanded(templates, d))
        and sum(m["role"] == "system" for m in b["messages"]) == 1,
        "system changed",
    )
    check(tools == b["tools"], "tool schema changed")
    wire.append(
        d / "tools.jsonl",
        dict(
            request=h.digest(raw),
            schema=fingerprint(tools),
            system=h.digest(msg["content"].encode()),
        ),
    )
    return d


def probe(root, mem):
    # Capture the actual prompts, including Pi's identity, documentation and model text.
    frames = batch_probe.templates(root)
    pi = frames["pi"]["messages"][0]["content"]
    cwd = str(root / "capture/pi/work")
    check(pi.count(cwd) == 1 and CWD not in pi and wire.MODEL in pi, "Pi template")
    templates = {"base": batch.stock(), "pi_prompt": pi.replace(cwd, CWD)}
    check(
        frames["freehand"]["messages"][0]["content"]
        == expanded({"freehand": templates["base"]}, root / "capture/freehand"),
        "FreeHand expansion",
    )
    tools = frames["freehand"]["tools"]
    check(
        "description" in tools[0]["function"]["parameters"]["required"],
        "stock description",
    )

    def mock(raw, project):
        verify(raw, templates, tools, {d})
        return launch.simulated(raw, project)

    with wire.gateway("mock", mock) as server:
        for arm in ARMS:
            d = root / "probe" / arm
            (d / "work/.tmp").mkdir(parents=True)
            (d / "system").write_text(render(templates, d))
            (d / "private").write_text("private")
            sess = launch.Session(d, "freehand", server)
            sess.cmd[1] = str(run.HERE / "batch_meter.py")
            sess.env["FH_BENCH_PROMPT"] = str(d / "system")
            try:
                sess.turn(launch.prompt("Exercise Bash once.", mem))
                check(
                    (d / "work/.tmp/executed").is_file()
                    and len(list(run.lines(d / "tools.jsonl"))) == 2
                    and len(list(run.lines(d / "wire-1"))) == 2,
                    "probe",
                )
            finally:
                sess.close()
    print(
        "Both prompts and stock FreeHand tools verified through mock relay", flush=True
    )
    return templates, tools


def design(jobs, mem, templates, tools):
    return dict(
        seed=SEED,
        jobs=jobs,
        model=wire.MODEL,
        effort="high",
        plan=schedule(),
        runtime=loop.version(),
        hashes=hashes(),
        issues=cases.ISSUES,
        memory_hash=h.digest(mem.encode()),
        system={a: h.digest(templates[a].encode()) for a in ARMS},
        schema={a: fingerprint(tools) for a in ARMS},
        prompts={
            task: h.digest(launch.prompt(issue, mem).encode())
            for task, issue in cases.ISSUES.items()
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--jobs", type=int, default=24)
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    root = (
        args.resume or Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-prompt."))
    ).resolve()
    print(root, flush=True)
    mem = (root / "memory").read_text() if args.resume else launch.memory()
    templates, tools = probe(root / ("check-" + secrets.token_hex(4)), mem)
    expected = design(args.jobs, mem, templates, tools)
    if args.resume:
        m = run.read(root / "manifest.json")
        check(
            all(m[k] == v for k, v in expected.items()), "runner or treatment changed"
        )
    else:
        cal = history.preflight()
        with ThreadPoolExecutor(4) as pool:
            cal += list(pool.map(cases.calibrate, cases.EXTRA))
        m = dict(expected, calibration=cal, project="fhbench-" + secrets.token_hex(6))
        paired.save(root / "manifest.json", m)
        (root / "memory").write_text(mem)
    src = {c["name"]: h.snapshot(c["parent"]) for c in m["calibration"]}
    check(set(src) == set(cases.ISSUES), "incomplete fixtures")
    for c in m["calibration"]:
        check(h.fingerprint(src[c["name"]]) == c["bad"]["source"], "starter")
    plan = [
        j
        for j in m["plan"]
        if not all((location(root, j) / a / "complete.json").is_file() for a in ARMS)
    ]
    print("Calibrated", len(src), "issues. Remaining pairs", len(plan), flush=True)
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
    allowed = {location(root, j) / a for j in plan for a in ARMS}

    def forward(raw, project):
        verify(raw, templates, tools, allowed)
        check(not stopped.is_set(), "provider unavailable")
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
                d = loc / arm
                try:
                    batch.attempt(
                        d, src[j["task"]], j["task"], mem, server, render(templates, d)
                    )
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
