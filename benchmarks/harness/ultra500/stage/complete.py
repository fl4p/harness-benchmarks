"""Append extra controls in a separate directory without mutating the original run."""

import json
import sys
import os
from pathlib import Path
import runpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pool

ORIGINAL = pool.ROOT
STAGE = ORIGINAL / "study"


def additions():
    rows = json.loads((ORIGINAL / "available.json").read_text())
    return {
        k: x
        for k, x in rows.items()
        if not (
            x["repo"] == "scikit-learn/scikit-learn" and x["version"].startswith("0.")
        )
        and not (x["repo"] == "astropy/astropy" and int(x["version"][0]) < 4)
    }


def append_only(primary, old, updated):
    if (
        list(updated)[: len(old)] != list(old)
        or len(updated) <= len(old)
        or set(primary) & set(updated)
        or any(updated[k] != v for k, v in old.items())
    ):
        raise ValueError("Only disjoint additional candidates are allowed")


def prepare():
    from schedule500 import load, inputs, check, FIRST, rotate, MODEL

    a, b = load()
    first = json.loads((ORIGINAL / "first.json").read_text())
    if first != dict(
        model=MODEL,
        effort="high",
        keys=[list(k) for k in rotate(FIRST, 1)],
        hashes=inputs(),
    ):
        raise ValueError("invalid original manifest")
    for key in first["keys"]:
        check(key, ORIGINAL / "run" / str(key[0]) / key[1] / key[2])
    more = additions()
    sources = {}
    for group in ("large", "other"):
        supplement = json.loads((ORIGINAL / group / "pool.json").read_text())
        append_only(a, b | more, b | more | supplement)
        if set(supplement) & (set(more) | set(b)):
            raise ValueError("duplicate candidates")
        more.update(supplement)
        sources.update(dict.fromkeys(supplement, ORIGINAL / group))
    new = b | more
    append_only(a, b, new)
    if set(more) & set(b) or any(
        row["instance_id"] != k or row["cohort"] != "new" or not pool.eligible(row)
        for k, row in more.items()
    ):
        raise ValueError("Bad additional cases")
    STAGE.mkdir()
    for name in ("run", "lock", "smoke1", "images.json", "candidates.json", "HOLD"):
        (STAGE / name).symlink_to(ORIGINAL / name)
    (STAGE / "controls").mkdir()
    for k in a | new:
        parent = sources.get(k, ORIGINAL / "reserves" if k in more else ORIGINAL)
        (STAGE / "controls" / k).symlink_to(parent / "controls" / k)
    pool.four.write(STAGE / "extras.json", new)
    hashes = first["hashes"] | {"extras.json": pool.hs.digest(STAGE / "extras.json")}
    pool.four.write(STAGE / "first.json", first | {"hashes": hashes})
    pool.four.write(
        STAGE / "transition.json",
        dict(
            original=pool.hs.digest(ORIGINAL / "first.json"),
            extended=pool.hs.digest(STAGE / "first.json"),
            extra_count=len(more),
            staging=pool.hs.digest(Path(__file__)),
            old_hash=first["hashes"]["extras.json"],
            new_hash=hashes["extras.json"],
        ),
    )
    print("Verified 25 original outcomes. Appended", len(more), "candidates.")


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1] == "prepare":
        prepare()
    else:
        trans = json.loads((STAGE / "transition.json").read_text())
        if (
            trans["original"] != pool.hs.digest(ORIGINAL / "first.json")
            or trans["extended"] != pool.hs.digest(STAGE / "first.json")
            or trans["staging"] != pool.hs.digest(Path(__file__))
        ):
            raise ValueError("transition mismatch")
        pool.ROOT = STAGE
        sys.argv.pop(0)
        if sys.argv[0] not in ("report500", "launch500", "monitor500", "test_ultra"):
            raise ValueError("unexpected command")
        runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
