"""Re-run a pair only when the original relay blocked a native cutoff notice."""

import argparse
import os
from pathlib import Path

import history_fixtures as h
import loop_run as loop
import loop_wire as wire
import paired
from paired_export import check
import run


def affected(d):
    f = d / "freehand" / "wire-1"
    if not f.exists():
        return False
    rows = list(run.lines(f))
    if not rows or rows[-1].get("error") != "prompt mismatch":
        return False
    check(
        rows[-2].get("finish") == "length"
        and run.read(f.parent / "result-1")["rc"] != 0,
        "unexpected failure",
    )
    (trace,) = (f.parent / "fh/trace").glob("*/requests.jsonl")
    request = [r for r in run.lines(trace) if r["kind"] == "request"][-1]
    key = request["add"][-1]
    msg = next(
        b["v"] for b in run.lines(trace.with_name("blobs.jsonl")) if b["h"] == key
    )
    check(msg == dict(role="user", content=wire.CUTOFF), "unknown prompt")
    return True


def original(root, m):
    hashes = loop.hashes()
    hashes["loop_wire.py"] = h.digest((root / "original-wire.py").read_bytes())
    check(hashes == m["hashes"] and m["runtime"] == loop.version(), "original runner")
    check(h.digest((root / "memory").read_bytes()) == m["memory_hash"], "memory")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    os.umask(0o077)
    m = run.read(root / "manifest.json")
    original(root, m)
    dst = root / "relay-fix"
    mem = (root / "memory").read_text()
    for j in m["plan"]:
        name = f"pair-{j['pair']:03d}"
        if not affected(root / name):
            continue
        print(name, j["task"], flush=True)
        if not args.live:
            continue
        task = j["task"]
        c = next(x for x in m["calibration"] if x["name"] == task)
        src = h.snapshot(c["parent"])
        check(h.fingerprint(src) == c["bad"]["source"], "starter")
        d = dst / name
        d.mkdir(parents=True)
        paired.save(
            d / "replay.json",
            dict(
                assignment=j,
                hashes=loop.hashes(),
                replay=h.digest(Path(__file__).read_bytes()),
            ),
        )
        with wire.gateway(m["project"]) as server:
            for client in j["clients"]:
                loop.attempt(d / client, client, src, m["issues"][task], mem, server)
                print(name, client, "finished", flush=True)


if __name__ == "__main__":
    main()
