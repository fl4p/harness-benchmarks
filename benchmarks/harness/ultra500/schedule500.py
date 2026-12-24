"""One fixed schedule, scored in matched blocks of five issues."""

import hashlib
import json
from pathlib import Path
import random
from trial500 import ARMS, ROOT, hs, MODEL, BASE, rt, price
from pool import eligible

SEED = 20261221
# Calibrated first block, picked before any solution was requested.
FIRST = [
    "django__django-11543",
    "django__django-11377",
    "pydata__xarray-4966",
    "sympy__sympy-22840",
    "django__django-15031",
]


def load():
    a, b = [
        json.loads((ROOT / (f + ".json")).read_text()) for f in ("candidates", "extras")
    ]
    if set(a) & set(b):
        raise ValueError("overlapping candidate sets")
    hs.historical_results._SUPPORTED_REPOS.update(
        x["repo"] for x in [*a.values(), *b.values()]
    )
    return a, b


def verified(row):
    task = row["instance_id"]
    folder = ROOT / "controls" / task
    record = folder / "control.json"
    if not record.is_file():
        return None
    d = json.loads(record.read_text())
    if (
        d["instance"]
        != hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
    ):
        raise ValueError(f"control drift {task}")
    if not d["ok"]:
        return False
    f, p = len(row["fail_to_pass"]), len(row["pass_to_pass"])
    b, g = d["base"], d["gold"]
    if not (
        eligible(row)
        and b["base_ok"]
        and g["passed"]
        and b["returncode"] == 1
        and g["returncode"] == 0
        and b["f2p_failed"] == g["f2p_passed"] == f
        and b["p2p_passed"] == g["p2p_passed"] == p
        and d["empty"]["files"] == []
        and d["empty"]["image"] == row["image"]
        and d["empty"]["commit"] == row["base_commit"]
        and (folder / (task + ".patch")).read_bytes() == b""
    ):
        raise ValueError(f"invalid controls {task}")
    return True


def rotate(tasks, rep):
    rng = random.Random(SEED + rep)
    tasks = list(tasks)
    if rep == 1:
        if tasks[:5] != FIRST:
            raise ValueError("changed first block")
        rest = tasks[5:]
        rng2 = random.Random(SEED)
        rng2.shuffle(rest)
        tasks = FIRST + rest
    else:
        rng.shuffle(tasks)
    for i in range(0, len(tasks), 5):
        arms = list(ARMS)
        rng.shuffle(arms)
        for shift in range(5):
            for j, t in enumerate(tasks[i : i + 5]):
                yield rep, t, arms[(j + shift) % 5]


def inputs():
    here = Path(__file__).parent
    files = [
        *here.glob("*.py"),
        *(
            here.parent / n
            for n in (
                "four_run.py",
                "four_deepseek.py",
                "four_openhands.py",
                "four_bridge.py",
            )
        ),
        Path(rt.telemetry.__file__),
        Path(rt.delegate_runtime.__file__),
        Path(rt.routing.__file__),
        rt.routing.ASSETS / "compact-both.md",
        ROOT / "candidates.json",
        ROOT / "extras.json",
    ]
    return hs.fingerprints() | {
        p.name: hs.digest(p)
        for p in files
        if p.name not in ("report500.py", "monitor500.py")
    }


def check(key, folder):
    result = json.loads((folder / "result.json").read_text())
    stats = result["stats"]
    grade = json.loads((folder / "grade.json").read_text())
    if not (
        tuple(result[n] for n in ("rep", "task", "arm")) == tuple(key)
        and stats["requested_model"] == MODEL
        and stats["reported_model"] in (BASE, MODEL)
        and result["patch_sha256"] == hs.digest(folder / "model.patch")
        and result["passed"] == grade["passed"]
        and not grade.get("infrastructure_error")
        and (
            not grade["passed"]
            or (grade["returncode"] == 0 and not result["tests_modified"])
        )
        and (
            (result["status"] == "timeout" and not result["passed"])
            or (
                result["status"] == "completed"
                and price(stats) is not None
                and price(stats) == stats["estimated_usd"]
            )
        )
    ):
        raise ValueError(f"incomplete or changed trial {key}")
    return result
