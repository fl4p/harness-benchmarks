"""Recalibrate prospective cases on pinned historical images, without model calls."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import time

import effort_order
import historical_suite as hs
import preflight_data as data
from boundary_report import digest, read, require
from repair_effort import write_json

SEED = 201230
NATIVE = {"sympy/sympy", "sphinx-doc/sphinx", "pytest-dev/pytest"}


def pinned(path, record):
    if not path.exists():
        write_json(path, record)
    require(read(path) == record, f"changed {path.name}")


def test_command(i):
    if i["repo"] in NATIVE:
        return hs.command(i)
    paths = i["test_files"]
    require(
        paths
        and all(
            re.fullmatch(r"[a-zA-Z0-9_./+-]+", p)
            and not p.startswith(("-", "/"))
            and ".." not in Path(p).parts
            for p in paths
        ),
        "unsupported test path",
    )
    modules = [p for p in paths if p.endswith(".py") and Path(p).name != "conftest.py"]
    require(modules, "missing test module")
    return "OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest -rA " + " ".join(
        modules
    )


def config(root, full):
    panel = data.DATA / data.PANEL
    records = {r["task"]: r for r in data.read_csv(panel) if not r["exclude"]}
    items = data.archive(full, set(records))
    require(
        len(items) == 237 and len({i["base_commit"] for i in items.values()}) == 237,
        "wrong panel",
    )
    for t, i in items.items():
        x = records[t]
        require(
            all(x[k] == str(v) for k, v in data.describe(i).items())
            and re.fullmatch(r"[0-9a-f]{64}", x["image"]),
            "wrong environment",
        )
        i.update(image=x["image"], historical=True, test_command=test_command(i))
        hs.historical_results._SUPPORTED_REPOS.add(x["repo"])
    order = effort_order.schedule(items, SEED)[: len(items)]
    order = [[t, a, "low" if a == "high" else "high"] for t, a in order]
    paths = [
        Path(__file__),
        Path(data.__file__),
        Path(effort_order.__file__),
        Path(hs.__file__),
        Path(hs.historical_results.__file__),
        Path(hs.runtime.__file__),
        panel,
        data.DATA / data.HISTORY,
        Path(__file__).with_name("preflight_features.py"),
        Path(__file__).with_name("preflight_fit.py"),
        Path(__file__).with_name("swebench_bench.py"),
    ]
    plan = dict(
        full=data.FULL,
        seed=SEED,
        hashes={p.name: digest(p) for p in paths},
        order=order,
    )
    root.mkdir(exist_ok=True, parents=True)
    pinned(root / "plan.json", plan)
    return items, order


def verify(control, i, binding):
    require(control["binding"] == binding, "wrong calibration")
    base, gold = control["base"], control["reference"]
    f, p = len(i["fail_to_pass"]), len(i["pass_to_pass"])
    require(
        f
        and p
        and all(x["f2p_total"] == f and x["p2p_total"] == p for x in (base, gold)),
        "wrong test inventory",
    )
    ok = (
        base["base_ok"]
        and gold["passed"]
        and base["returncode"] == 1
        and gold["returncode"] == 0
        and base["empty_patch"]
        and not gold["empty_patch"]
        and base["f2p_failed"] == gold["f2p_passed"] == f
        and base["p2p_passed"] == gold["p2p_passed"] == p
        and all(x["apply_ok"] and not x["infrastructure_error"] for x in (base, gold))
    )
    require(ok == bool(base["base_ok"] and gold["passed"]), "inconsistent controls")
    return ok


def control(root, t, i, live=False, wait=False):
    binding = dict(
        task=t,
        plan=digest(root / "plan.json"),
        commit=i["base_commit"],
        image=i["image"],
        command=i["test_command"],
    )
    folder = root / "controls"
    folder.mkdir(exist_ok=True)
    path = folder / (t + ".json")
    if live and not path.exists():
        b = hs.grade(i, "", 300)
        g = hs.grade(i, i["patch"], 300)
        pinned(path, dict(binding=binding, base=b, reference=g))
    while wait and not path.exists():
        time.sleep(3)
    return verify(read(path), i, binding)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("-j", type=int, default=2)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    items, order = config(args.root, args.full)

    def job(row):
        t = row[0]
        return t, control(args.root, t, items[t], args.live)

    with ThreadPoolExecutor(args.j) as pool:
        for j, (t, eligible) in enumerate(pool.map(job, order), 1):
            print(j, t, eligible, flush=True)


if __name__ == "__main__":
    main()
