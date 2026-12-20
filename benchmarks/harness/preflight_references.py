"""Measure reference behavior on every usable unmodified suite, independently of worker outcomes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from boundary_report import digest, read, require
import preflight_data as data
from preflight_existing import config, evaluate, exercise
from preflight_existing_report import EXISTING
from preflight_outer import OUTER, outer


def bases():
    primary = data.read_csv(data.DATA / EXISTING)
    supplement = data.read_csv(data.DATA / OUTER)
    usable = [
        (r, kind)
        for source, kind in ((primary, "full"), (supplement, "outer"))
        for r in source
        if r["arm"] == "base" and r["status"] == "green"
    ]
    require(
        len(usable) == len({r["task"] for r, k in usable}) == 222, "wrong base count"
    )
    return usable


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "full", "folder"):
        p.add_argument(name, type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--run", action="store_true")
    p.add_argument("--stop-starting", type=float)
    a = p.parse_args()
    items, _ = config(a.root, a.full)
    binding = dict(
        plan=digest(a.root / "plan.json"),
        auditor=digest(Path(__file__)),
        executor=digest(Path(__file__).with_name("preflight_existing.py")),
        parser=digest(Path(__file__).with_name("preflight_outer.py")),
    )

    def test(entry):
        r, kind = entry
        t = r["task"]
        i = items[t]

        def parse(record, base=None):
            return evaluate(
                i["repo"], outer(record) if kind == "outer" else record, base
            )

        path = a.folder / f"{t}-base.json"
        require(digest(path) == r["receipt"], "wrong base receipt")
        state, passed, _ = parse(read(path))
        require(state == "green" and len(passed) == int(r["passed"]), "changed base")
        link = dict(
            **binding,
            task=t,
            arm="reference-all",
            base=r["receipt"],
            kind=kind,
            patch=data.sha(i["patch"]),
        )
        ref, proof = exercise(a.folder, i, i["patch"], link, a.run, a.stop_starting)
        status, now, failed = parse(ref, passed)
        return dict(
            task=t,
            parser=kind,
            base=r["receipt"],
            status=status,
            code=ref["returncode"],
            passed=len(now),
            missing=len(passed - now),
            failed=failed,
            seconds=ref["seconds"],
            receipt=proof,
        )

    rows = []
    with ThreadPoolExecutor(2) as pool:
        for j, r in enumerate(pool.map(test, bases(), buffersize=2), 1):
            rows.append(r)
            print(j, r["task"], r["status"], flush=True)
    data.write(a.out, rows)


if __name__ == "__main__":
    main()
