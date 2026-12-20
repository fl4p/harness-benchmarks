"""Fresh Django issues with independent public and held-out test identities."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import re
import subprocess
import shlex
import time

import historical_suite as hs
import swebench_bench as swe
from boundary_report import digest, read, require
from repair_effort import write_json

HERE = Path(__file__).parent
SEED = 191226
OLD = "django__django-11885"
NEW = "django__django-16263"


def candidates():
    source = read(hs.CATALOG)
    require(
        hs.digest(swe.DEFAULT_PARQUET) == source["parquet_sha256"], "dataset changed"
    )
    used = set(swe.ALL_9) | set(read(HERE / "effort_catalog.json")["tasks"])
    for f in (hs.CATALOG, HERE / "boundary_cases.json"):
        used.update(r["id"] for r in read(f)["tasks"])
    sql = f"select instance_id from read_parquet('{swe.DEFAULT_PARQUET}') where repo='django/django'"
    tasks = {
        r["instance_id"]
        for r in json.loads(subprocess.check_output(["duckdb", "-json", "-c", sql]))
    }
    rows = swe.load_instances(swe.DEFAULT_PARQUET, sorted(tasks - used))
    out = {}
    for task, i in sorted(rows.items()):
        f, p = i["fail_to_pass"], i["pass_to_pass"]
        if not (
            p and f and len(set(f + p)) == len(f + p) and i["patch"] and i["test_patch"]
        ):
            continue
        try:
            cmd = hs.command(i)
        except ValueError:
            continue
        i.update(
            historical=True,
            test_command=cmd,
            image=source["runtimes"][OLD if i["version"] < "3.2" else NEW]["image_id"],
        )
        out[task] = i
    ids = sorted(out)
    random.Random(SEED).shuffle(ids)
    return {t: out[t] for t in ids}


def fingerprint():
    return hs.fingerprints() | {
        f.name: digest(f)
        for f in (
            HERE / "effort_catalog.json",
            HERE / "boundary_cases.json",
            Path(__file__),
        )
    }


# Capture unittest method identities even when verbose output uses a docstring.
DRIVER = """
import json, os, runpy, sys, unittest
sys.path.insert(0, os.path.abspath('tests'))
sys.argv[0]='./tests/runtests.py'
run=unittest.TextTestRunner.run
def observe(runner,suite):
    started=[]
    original=runner._makeResult
    def capture():
        result=original()
        begin=result.startTest
        def start(test):
            started.append(test.id())
            begin(test)
        result.startTest=start
        return result
    runner._makeResult=capture
    result=run(runner,suite)
    def names(group):
        return [getattr(t,'test_case',t).id() for t, _ in group]
    print('__LAB_RESULT__'+json.dumps(dict(started=started, count=result.testsRun,
          failed=names(result.failures+result.errors),skipped=names(result.skipped+result.expectedFailures),
          unexpected=[t.id() for t in result.unexpectedSuccesses],ok=result.wasSuccessful())),flush=True)
    return result
unittest.TextTestRunner.run=observe
runpy.run_path(sys.argv[0],run_name='__main__')
"""


def decode(rc, output):
    _, marker, tests = output.partition(hs.MARKER + "\n")
    lines = [
        line[14:] for line in tests.splitlines() if line.startswith("__LAB_RESULT__")
    ]
    if not marker or rc not in (0, 1) or len(lines) != 1:
        return None
    d = json.loads(lines[0])
    started = set(d["started"])
    failures = set(d["failed"])
    skipped = set(d["skipped"])
    if (
        not started
        or len(started) != len(d["started"])
        or len(started) != d["count"]
        or failures & skipped
        or not (failures | skipped) <= started
        or d["unexpected"]
        or d["ok"] is not (rc == 0)
        or bool(failures) != (rc == 1)
    ):
        return None
    return dict(
        passed=sorted(started - failures - skipped),
        failed=[name for name in d["started"] if name in failures],
        skipped=sorted(skipped),
    )


def measure(i, patch, public=None):
    cmd = i["test_command"]
    case = i.copy()
    if public == "existing":
        case["test_patch"] = ""
    elif public:
        require(re.fullmatch(r"[a-zA-Z0-9_.]+", public), "invalid public id")
        cmd = cmd.split("--parallel 1 ")[0] + "--parallel 1 " + public
    case["test_command"] = cmd.replace(
        "./tests/runtests.py", "python -c " + shlex.quote(DRIVER), 1
    )
    start = time.monotonic()
    rc, out = hs.execute(case, patch, 300)
    body = out.split("__LAB_RESULT__")[0]
    return dict(
        outcome=decode(rc, out),
        rc=rc,
        seconds=round(time.monotonic() - start, 3),
        tail=body[-2600:],
    )


def qualify(base, gold):
    if not base or not gold or not base["failed"] or not base["passed"]:
        return None
    if gold["failed"] or not set(base["failed"] + base["passed"]) <= set(
        gold["passed"]
    ):
        return None
    names = base["failed"]
    if len(names) > 1:
        return names[0] if re.fullmatch(r"[a-zA-Z0-9_.]+", names[0]) else None
    return "existing"


def verified_public(public, base, probe, reference):
    if not public or not probe or not reference or reference["failed"]:
        return False
    if public == "existing":
        return bool(
            probe["passed"]
            and not probe["failed"]
            and probe == reference
            and set(probe["passed"]).isdisjoint(base["failed"])
        )
    return (
        probe == dict(passed=[], failed=[public], skipped=[])
        and reference == dict(passed=[public], failed=[], skipped=[])
        and bool(set(base["failed"]) - {public})
    )


def calibrate(root, jobs):
    root.mkdir(exist_ok=True, parents=True)
    cases = candidates()
    inputs = fingerprint()
    print("candidates", len(cases), flush=True)

    def check(task):
        i = cases[task]
        path = root / (task + ".json")
        if path.exists():
            require(read(path)["inputs"] == inputs, "stale calibration")
            return
        grades = {}
        for name, patch in (("base", ""), ("gold", i["patch"])):
            g = measure(i, patch)
            grades[name] = g
            if not g["outcome"] or (name == "base" and not g["outcome"]["failed"]):
                break
        public = qualify(
            grades["base"]["outcome"], grades.get("gold", {}).get("outcome")
        )
        if public:
            for name, patch in (("probe", ""), ("reference", i["patch"])):
                grades[name] = measure(i, patch, public)
                if grades[name]["outcome"] is None:
                    break
            if not verified_public(
                public,
                grades["base"]["outcome"],
                grades["probe"]["outcome"],
                grades.get("reference", {}).get("outcome"),
            ):
                public = None
        require(inputs == fingerprint(), "code changed")
        write_json(
            path,
            dict(
                task=task,
                inputs=inputs,
                image=i["image"],
                commit=i["base_commit"],
                public=public,
                grades=grades,
            ),
        )
        print(task, public, list(grades)[-1], flush=True)

    done = 0
    with ThreadPoolExecutor(jobs) as pool:
        for t, _ in zip(cases, pool.map(check, cases, buffersize=jobs), strict=False):
            done += bool(read(root / (t + ".json"))["public"])
            if done == 100:
                break
    print("qualified", done, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--jobs", type=int, default=3)
    a = p.parse_args()
    calibrate(a.root, a.jobs)
