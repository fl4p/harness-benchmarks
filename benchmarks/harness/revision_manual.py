"""One high revision of each archived failed low patch. Requires private symptoms.json."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random

import worker_recovery as w
from worker_recovery import r


def run(previous, base, jobs, live):
    symptoms = r.load(base / "symptoms.json")
    failed = [
        k
        for k in w.KEYS
        if not r.load(previous / "runs" / k / "low" / "verdict")["passed"]
    ]
    if set(failed) != symptoms.keys():
        raise ValueError("One diagnosis per failed low required")
    random.Random(121419).shuffle(failed)

    def trial(k):
        f = r.cases.fixture(k)
        meta = r.load(previous / (k + ".checks"))
        r.validate(f, meta)
        target = base / "runs" / k / "low"
        target.parent.mkdir(parents=True, exist_ok=True)
        origin = previous / "runs" / k / "low"
        if not target.exists():
            target.symlink_to(origin)
        verdict = r.load(origin / "verdict")
        if (
            target.resolve() != origin.resolve()
            or verdict["results"].get(symptoms[k]["check"]) is not False
        ):
            raise ValueError(k)
        r.save(base / (k + ".checks"), meta)
        w.inputs(base, f, "low-feedback")
        if live:
            w.launch(base, f, "low-feedback", meta)

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(trial, failed))


if __name__ == "__main__":
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("previous", type=Path)
    ap.add_argument("base", type=Path)
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    run(args.previous.resolve(), args.base.resolve(), args.j, args.live)
