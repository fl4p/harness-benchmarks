"""Reproduce the study roster, including previously screened Verified exclusions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time

import verify2_run as run
from verify2_run import cases, read, require, write_json

# Avoid out-of-scope subject matter even when the candidate passed keyword filtering.
OMIT = {
    "django__django-13279",
    "django__django-12553",
    "sympy__sympy-12194",
    "sympy__sympy-14333",
    "sympy__sympy-23808",
}


def pool(root, full):
    return {t: i for t, i in cases.candidates(root, full).items() if t not in OMIT}


def enhance(root, t, i):
    path = root / "control" / (t + ".json")
    while not path.exists():
        time.sleep(3)
    x = read(path)
    checks = run.control(root, t, i)
    if not checks or isinstance(x["public"], list):
        return bool(checks)
    g = x["grades"]
    names = cases.distinct(cases.select(i, g))
    if len(names) >= 3:
        require(checks == names[:1], "non-nested checks")
        probe = g["probe2"] = cases.measure(i, "", names[1])
        ref = g["reference2"] = cases.measure(i, i["patch"], names[1])
        if cases.ac.verified_public(
            names[1], g["base"]["outcome"], probe["outcome"], ref["outcome"]
        ):
            checks.append(names[1])
        x["public"] = checks
        x["inputs"]["verify2_cases.py"] = cases.digest(Path(cases.__file__))
        write_json(path, x)
    return True


def extra(root, candidates, jobs):
    n = 0
    for t, i in candidates.items():
        if i["group"] == "verified":
            n += int(enhance(root, t, i))
    print("verified eligible", n, flush=True)
    with ThreadPoolExecutor(jobs) as threads:
        ids = [t for t, i in candidates.items() if i["group"] == "extra"]
        for ok in threads.map(
            lambda t: cases.screen(root, t, candidates[t]), ids, buffersize=jobs
        ):
            n += bool(ok)
            if n == 70:
                break
    require(n == 70, "not enough Django cases")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("mode", choices=("extra", "launch"))
    p.add_argument("--jobs", type=int, default=3)
    args = p.parse_args()
    candidates = pool(args.root, args.full)
    run.once(
        args.root / "candidate-ids.json",
        dict(code=cases.digest(Path(__file__)), ids=list(candidates)),
    )
    if args.mode == "extra":
        extra(args.root, candidates, args.jobs)
    else:
        run.run(args.root, candidates, args.jobs, 0)
