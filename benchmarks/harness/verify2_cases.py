"""Fresh SWE-bench candidates and isolated public-test calibration."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import random
import re
import shlex
import subprocess
import time

import adaptive_controls as ac
from boundary_report import digest, read, require
from repair_effort import write_json

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "docs/harness-samples"
FULL = "db4f70ef735b3162c74801ddcdf8d7bae8d704193788c6d844f898c20b571cbb"
SEED = 191230
DJ = "django/django"
SP = "sphinx-doc/sphinx"
SY = "sympy/sympy"
SENSITIVE = re.compile(r"(?i)\b(cve|security|exploit|xss|vulnerab\w+|cryptograph\w+|injection|authenticat\w+|hmac|attack\w*|cryptanal\w*|cipher\w*|encryption|rsa|elliptic|discrete log\w*)\b")


def query(sql):
    return json.loads(subprocess.check_output(["duckdb", "-json", "-c", sql]))


def csv_rows(name):
    with (DATA / name).open() as f:
        return list(csv.DictReader(f))


def keys(i):
    return [(i["repo"], i["problem_statement"].strip()),
            (i["repo"], i["test_patch"], tuple(sorted(i["fail_to_pass"])))]


def candidates(root, full):
    require(digest(full) == FULL, "unexpected SWE-bench test split")
    verified = ac.swe.DEFAULT_PARQUET
    prior = ac.candidates()
    prefix = [r["task"] for r in csv_rows("adaptive-screen.csv")]
    require(list(prior)[:143] == prefix and len(prior) == 183, "changed prior panel")
    previous = {r["instance_id"] for r in csv_rows("neighbor-all-roster.csv")}
    previous.update(r["instance_id"] for r in csv_rows("bash-field-candidates.csv"))
    extra = root / "full.parquet"
    if not extra.exists():
        def q(p):
            return "'" + str(p.resolve()).replace("'", "''") + "'"
        sql = (f"COPY (SELECT *, NULL::VARCHAR AS difficulty FROM read_parquet({q(full)}) "
               f"WHERE repo IN ('{DJ}', '{SY}', '{SP}') AND instance_id NOT IN "
               f"(SELECT instance_id FROM read_parquet({q(verified)})) AND base_commit NOT IN "
               f"(SELECT base_commit FROM read_parquet({q(verified)})) ORDER BY instance_id) TO {q(extra)} (FORMAT PARQUET)")
        subprocess.run(["duckdb", "-c", sql], check=True)

    def load(p):
        ids = query(f"select instance_id from read_parquet('{str(p).replace(chr(39), chr(39)*2)}') order by instance_id")
        return ac.swe.load_instances(p, [r["instance_id"] for r in ids])

    all_rows = load(extra)
    verified_rows = load(verified)
    known = list(verified_rows.values()) + [i for t, i in all_rows.items() if t in previous]
    seen = {key for i in known for key in keys(i)}
    out = {}
    for t in list(prior)[143:]:
        if t not in previous and not SENSITIVE.search(prior[t]["problem_statement"]):
            out[t] = prior[t] | dict(group="verified")
    images = read(ac.hs.CATALOG)["runtimes"]
    ids = sorted(all_rows)
    random.Random(SEED).shuffle(ids)
    for t in sorted(ids, key=lambda t: ([SP, SY, DJ].index(all_rows[t]["repo"]),
                                        -min(3, len(all_rows[t]["fail_to_pass"])))):
        i = all_rows[t]
        f, p = i["fail_to_pass"], i["pass_to_pass"]
        if (t in previous or any(k in seen for k in keys(i)) or not f or not p
                or len(f+p) != len(set(f+p)) or not i["test_patch"] or not i["patch"]
                or not i["problem_statement"].strip() or SENSITIVE.search(i["problem_statement"])):
            continue
        repo = i["repo"]
        if repo != DJ and len(f+p) > 300:
            continue
        try:
            cmd = ac.hs.command(i)
            version = tuple(map(int, i["version"].split(".")[:2]))
        except ValueError:
            continue
        ref = {DJ: ac.OLD if version < (3, 2) else ac.NEW,
               SY: "sympy__sympy-" + ("13091" if version < (1, 3) else "16597"),
               SP: "sphinx-doc__sphinx-" + ("7590" if version < (4, 0) else "9461")}[repo]
        out[t] = i | dict(group="extra" if repo == DJ else "other", historical=True,
                          image=images[ref]["image_id"], test_command=cmd)
        seen.update(keys(i))
    return out


def measure(i, patch, name=None):
    if i["repo"] == DJ:
        return ac.measure(i, patch, name)
    case = i.copy()
    if name == "existing":
        case["test_patch"] = ""
    elif name:
        require(name in i["fail_to_pass"], "unlisted probe")
        if i["repo"] == SY:
            require(re.fullmatch(r"test\w+", name), "bad test method")
            case["test_command"] += " -k " + name
        else:
            require(re.fullmatch(r"tests/[\w/]+\.py::[\w:.\[\]-]+", name), "bad pytest id")
            case["test_command"] = "pytest -rA " + shlex.quote(name)
    start = time.monotonic()
    rc, output = ac.hs.execute(case, patch, 300)
    _, marker, body = output.partition(ac.hs.MARKER + "\n")
    seen = ac.hs.historical_results.parse(i["repo"], body)
    result = None
    if marker and rc in (0, 1) and seen and "ambiguous" not in seen.values():
        failed = sorted(k for k, v in seen.items() if v in ("fail", "error"))
        if bool(failed) == bool(rc):
            result = dict(failed=failed, passed=sorted(k for k,v in seen.items() if v == "pass"),
                          skipped=sorted(k for k,v in seen.items() if v == "skip"))
    return dict(rc=rc, outcome=result, tail=body[-1000:], seconds=round(time.monotonic()-start,3))


def select(i, grades):
    b = grades["base"]["outcome"]
    g = grades.get("gold", {}).get("outcome")
    if not b or not g or not b["passed"] or not b["failed"] or g["failed"]:
        return []
    if not set(b["failed"] + b["passed"]) <= set(g["passed"]):
        return []
    if i["repo"] != DJ and (set(i["fail_to_pass"]) != set(b["failed"])
                            or not set(i["pass_to_pass"]) <= set(b["passed"])):
        return []
    return b["failed"]


def distinct(names):
    unique = {}
    for n in names:
        unique.setdefault(n.partition("[")[0], n)
    return list(unique.values())


def screen(root, task, i):
    path = root / "control" / (task + ".json")
    inputs = ac.fingerprint() | {Path(__file__).name: digest(Path(__file__))}
    if path.exists():
        archive = read(path)
        require(archive["inputs"] == inputs, "changed controls")
        return archive["public"]
    grades = {}
    for label, patch in (("base", ""), ("gold", i["patch"])):
        r = grades[label] = measure(i, patch)
        if not r["outcome"] or (label == "base" and not r["outcome"]["failed"]):
            break
    names = distinct(select(i, grades))
    public = []
    for j,name in enumerate(names[:min(2, len(names)-1)] if len(names)>1 else (["existing"] if names else [])):
        suffix = "2" if j else ""
        try:
            probe = grades["probe"+suffix] = measure(i, "", name)
            ref = grades["reference"+suffix] = measure(i, i["patch"], name)
        except ValueError:
            break
        if not ac.verified_public(name, grades["base"]["outcome"], probe["outcome"], ref["outcome"]):
            break
        public.append(name)
    require(inputs[Path(__file__).name] == digest(Path(__file__)), "screen changed")
    write_json(path, dict(task=task, inputs=inputs, commit=i["base_commit"], image=i["image"],
                          grades=grades, public=public))
    print(task, public, flush=True)
    return public


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("group", choices=["other", "extra", "verified"])
    p.add_argument("n", type=int)
    p.add_argument("--jobs", type=int, default=2)
    a = p.parse_args()
    (a.root / "control").mkdir(exist_ok=True, parents=True)
    pool = {t:i for t,i in candidates(a.root,a.full).items() if i["group"] == a.group}
    print(len(pool), a.group, flush=True)
    done = 0
    with ThreadPoolExecutor(a.jobs) as executor:
        for ok in executor.map(lambda t:screen(a.root,t,pool[t]), pool, buffersize=a.jobs):
            done += bool(ok)
            if done == a.n:
                break
    print("qualified", done, flush=True)


if __name__ == "__main__":
    main()
