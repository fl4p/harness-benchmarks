"""Reconstruct prior real briefs, calibrate checks, and save offline memory shortlists."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import subprocess
import time

import fresh_cases
import preflight_data as data
from preflight_report import historical, check_pairs, SEED
import verify2_native as native

w = native.r
PROJECTS = {
    "dsdig": w.h.REPO,
    "decoder": fresh_cases.FUGU,
    "docs": fresh_cases.FUGU,
    "report": Path(__file__).resolve().parents[2],
}


def prior():
    _, training = historical(data.DATA)
    earlier = data.read_csv(data.DATA / "worker-replay.csv")
    primary = [
        x for x in earlier if x["attempt"] == "1" and x["arm"] in ("fh-low", "fh-high")
    ]
    rows = []
    for t in w.TASKS:
        f = w.cases.fixture(t)
        x = dict(task=t, repo=f.family, kind=f.kind, round=1, **data.extract(f.brief))
        for a in primary:
            if a["task"] != t:
                continue
            arm = a["arm"].removeprefix("fh-")
            data.require(
                a["family"] == f.family
                and a["kind"] == f.kind
                and arm + "_run" not in x,
                "wrong prior assignment",
            )
            fields = dict(**data.checked(a), passed=int(a["passed"]), run=a["run"])
            x.update({arm + "_" + k: v for k, v in fields.items()})
        rows.append(x)
    predictions = data.predict(training, rows, False)
    for x in rows:
        x.update(predictions[x["task"]])
    check_pairs(rows, predictions)
    return rows


def prepare(root, key):
    folder = root / "prepare" / key
    folder.mkdir(parents=True, exist_ok=False)
    w.calibrate(root, key)
    f = w.cases.fixture(key)
    task = folder / "brief.md"
    task.write_text(f.brief)
    project = PROJECTS[f.family]
    start = time.monotonic()
    res = subprocess.run(
        [native.DELEGATE, "memory", "worker", "--task", task],
        cwd=project,
        capture_output=True,
        check=True,
    )
    elapsed = time.monotonic() - start
    shortlist = json.loads(res.stdout)
    data.require(
        isinstance(shortlist["candidates"], list) and not shortlist["issues"],
        "bad shortlist",
    )
    w.save(folder / "shortlist.json", shortlist)
    w.save(
        folder / "inputs.json",
        dict(
            task=key,
            family=f.family,
            kind=f.kind,
            brief=data.digest(task),
            starter=w.h.fingerprint(f.starter),
            selection_s=elapsed,
            shortlist=data.digest(folder / "shortlist.json"),
            checks=data.digest(root / (key + ".checks")),
        ),
    )
    return key, len(shortlist["candidates"])


def schedule():
    rng = random.Random(SEED)
    keys = sorted(w.TASKS)
    rng.shuffle(keys)
    order = []
    for j, key in enumerate(keys):
        first, second = ("high", "low") if j % 2 else ("low", "high")
        order.append((key, first, second))
    return order


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prior", type=Path)
    p.add_argument("--prepare", type=Path)
    a = p.parse_args()
    if a.prior:
        data.write(a.prior, prior())
    if a.prepare:
        root = native.private_base(a.prepare)
        (root / "memory").mkdir(exist_ok=True)
        with ThreadPoolExecutor(2) as threads:
            for t, n in threads.map(lambda key: prepare(root, key), w.TASKS):
                print(t, n, flush=True)
