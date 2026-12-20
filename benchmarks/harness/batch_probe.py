"""Cross four parts of the real first request. No proposed tool call is executed."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import product
import json
import os
from pathlib import Path
import random
import secrets
import tempfile

import batch_run as batch
import loop_launch as launch
import loop_wire as wire
import loop_cases as cases
import history_fixtures as h
import paired
from paired_export import check

MARKER = "Inspect the project once."
FACTORS = ("system", "user", "tools", "options")
STYLES = ("freehand", "pi")
EXTRA = ("omit_description", "batch_instruction")
SEED = 9122


def templates(root):
    frames = {}

    def capture(raw, project):
        b = json.loads(raw)
        if len(b["messages"]) == 2:
            frames[c] = b
        return launch.simulated(raw, project)

    with wire.gateway("offline", capture) as server:
        for c in STYLES:
            d = root / "capture" / c
            (d / "work/.tmp").mkdir(parents=True)
            sess = launch.Session(d, c, server)
            try:
                sess.turn(MARKER)
            finally:
                sess.close()
            check(frames[c]["messages"][0]["role"] == "system", "system")
            wire.verify(frames[c], [MARKER])
    return frames


def schedule():
    rng = random.Random(SEED)
    jobs = []
    tasks = list(cases.ISSUES)
    rng.shuffle(tasks)
    for task in tasks:
        variants = ["".join(bits) for bits in product("01", repeat=4)] + list(EXTRA)
        rng.shuffle(variants)
        jobs.extend(dict(task=task, variant=v) for v in variants)
    return jobs


def request(frames, job, mem):
    v = job["variant"]
    s, u, t, o = [frames[STYLES[int(k)]] for k in ("0000" if v in EXTRA else v)]
    body = deepcopy(o)
    user = launch.prompt(cases.ISSUES[job["task"]], mem)
    body["messages"] = [deepcopy(s["messages"][0]), deepcopy(u["messages"][1])]
    block = body["messages"][1]
    if isinstance(block["content"], str):
        block["content"] = block["content"].replace(MARKER, user)
    else:
        check(block["content"][0]["text"] == MARKER, "missing placeholder")
        block["content"][0]["text"] = user
    body["tools"] = deepcopy(t["tools"])
    if v == "omit_description":
        schema = body["tools"][0]["function"]["parameters"]
        schema["required"].remove("description")
        del schema["properties"]["description"]
    if v == "batch_instruction":
        body["messages"][0]["content"] += "\n" + batch.RULE + "\n"
    wire.verify(body, [user])
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()


def observe(raw, project):
    indices = set()
    finish = usage = model = None
    done = False
    with wire.forward(raw, project) as stream:
        for line in stream:
            if not line.startswith(b"data:"):
                continue
            if line[5:].strip() == b"[DONE]":
                done = True
                continue
            obj = json.loads(line[5:])
            if obj.get("model"):
                model = obj["model"]
            if obj.get("usage"):
                usage = obj["usage"]
            for choice in obj.get("choices") or []:
                for tc in (choice.get("delta") or {}).get("tool_calls") or []:
                    indices.add(tc["index"])
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
    check(
        model == wire.MODEL and done and usage and finish in ("tool_calls", "stop"),
        "incomplete",
    )
    check(
        set(range(len(indices))) == indices
        and bool(indices) == (finish == "tool_calls"),
        "indices",
    )
    return dict(model=model, calls=len(indices), usage=usage, finish=finish)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    root = Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-frames.")).resolve()
    print(root, flush=True)
    frames = templates(root)
    mem = launch.memory()
    jobs = schedule()
    project = "fhbench-" + secrets.token_hex(6)
    paired.save(root / "frames.json", frames)
    (root / "memory").write_text(mem)
    paired.save(
        root / "manifest.json",
        dict(
            project=project,
            seed=SEED,
            model=wire.MODEL,
            memory_hash=h.digest(mem.encode()),
            plan=jobs,
            hashes=batch.hashes(),
            probe_hash=h.digest(Path(__file__).read_bytes()),
            rule=batch.RULE,
        ),
    )
    payloads = [request(frames, j, mem) for j in jobs]
    check(len(set(payloads)) == len(jobs), "duplicate payloads")
    print("Validated", len(jobs), "requests", flush=True)
    if not args.live:
        return

    def run_one(i):
        raw = payloads[i]
        try:
            row = observe(raw, project)
        except Exception as e:
            print("Error", i, type(e).__name__, getattr(e, "code", ""), flush=True)
            return
        paired.save(
            root / f"response-{i}.json",
            dict(jobs[i], request_hash=h.digest(raw), **row),
        )

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(run_one, range(len(jobs))))


if __name__ == "__main__":
    main()
