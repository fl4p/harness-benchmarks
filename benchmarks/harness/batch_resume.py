"""Re-run both sides of interrupted pairs from clean starters after account recovery."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import threading
import urllib.error

import batch_run as batch
import batch_audit
import history_fixtures as h
import loop_wire as wire
import paired
from paired_export import check
import run


def pending(m, root):
    check(m["plan"] == batch.schedule(), "schedule")
    selected = []
    for j in m["plan"]:
        name = f"pair-{j['pair']:03d}"
        d = root / name
        if all((d / a / "complete.json").exists() for a in j["clients"]):
            continue
        check(j["pair"] not in m["included"], "lost an audited pair")
        target = root / "resume" / name
        if target.exists():
            check(
                all((target / a / "complete.json").exists() for a in j["clients"]),
                "incomplete prior replay",
            )
        else:
            selected.append(j)
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    os.umask(0o077)
    m = run.read(root / "batch-manifest.json")
    mem = (root / "memory").read_text()
    fixtures = batch_audit.fixtures(m, mem)
    plan = pending(m, root)
    print("Pairs remaining", len(plan), flush=True)
    if not args.live or not plan:
        return
    project = m["project"]
    with wire.forward(
        json.dumps(
            dict(
                model=wire.MODEL,
                reasoning_effort="high",
                messages=[dict(role="user", content="Reply OK")],
            )
        ).encode(),
        project,
    ) as f:
        check(json.load(f)["model"] == wire.MODEL, "route")
    dst = root / "resume"
    dst.mkdir(exist_ok=True)
    fingerprint = dict(hash=h.digest(Path(__file__).read_bytes()))
    if (dst / "runner.json").exists():
        check(run.read(dst / "runner.json") == fingerprint, "replay changed")
    else:
        paired.save(dst / "runner.json", fingerprint)
    base = batch.stock()
    stopped = threading.Event()

    def forward(raw, project):
        text = json.loads(raw)["messages"][0]["content"]
        arm = "batch" if batch.RULE in text else "base"
        check("/" + arm + "/fh/sessions/" in text, "arm")
        check(not stopped.is_set(), "stopped")
        try:
            return wire.forward(raw, project)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 412):
                stopped.set()
            raise

    with wire.gateway(project, forward) as server:

        def replay(j):
            if stopped.is_set():
                return
            name = f"pair-{j['pair']:03d}"
            work = dst / name
            work.mkdir()
            for a in j["clients"]:
                if stopped.is_set():
                    return
                batch.attempt(
                    work / a,
                    fixtures[j["task"]][0],
                    j["task"],
                    mem,
                    server,
                    batch.template(base, a),
                )

        with ThreadPoolExecutor(m["jobs"]) as pool:
            list(pool.map(replay, plan))
    check(not stopped.is_set(), "account error")


if __name__ == "__main__":
    main()
