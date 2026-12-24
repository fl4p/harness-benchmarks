"""Form a deterministic offline calibration queue with fresh cases first."""

import collections
import csv
import hashlib
import json
import random
import re
import subprocess
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import four_run as four
import rules_baseline

hs, swe = four.hs, four.swe
SAMPLES = Path(__file__).resolve().parents[3] / "docs/harness-samples"
OLD = Path("/private/tmp/neighbor-1219")
ROOT = Path("/private/tmp/ultra500-1221")


def read_csv(path):
    with path.open() as fp:
        return list(csv.DictReader(fp))


def eligible(x):
    f, p = x["fail_to_pass"], x["pass_to_pass"]
    return bool(
        f
        and p
        and len(f + p) == len(set(f + p))
        and x["patch"]
        and x["test_patch"]
        and x["problem_statement"]
        and not re.search(
            r"(?i)\b(cve|security|exploit|xss|vulnerab\w+|cryptograph\w+|injection|authenticat\w+|hmac|attack\w*|password\w*|secret\w*|csrf|decrypt\w*|cipher\w*|rsa|credential\w*|hashlib|key derivation|private key|session hijack)\b",
            x["problem_statement"],
        )
    )


def pool():
    roster = read_csv(SAMPLES / "neighbor-all-roster.csv")
    tested = {r["instance_id"] for r in roster}
    known = {
        r["instance_id"]: r
        for r in roster
        if r["verified"] == "True" and not r["duplicate_of"]
    }
    meta = json.loads((OLD / "selected.json").read_text())
    source = json.loads(hs.CATALOG.read_text())
    ids = json.loads(
        subprocess.check_output(
            [
                "duckdb",
                "-json",
                "-c",
                f"""select instance_id from read_parquet('{ROOT}/full.parquet') where repo='django/django' and instance_id not in (select instance_id from read_parquet('{swe.DEFAULT_PARQUET}')) and base_commit not in (select base_commit from read_parquet('{swe.DEFAULT_PARQUET}')) order by instance_id""",
            ]
        )
    )
    prior = set()
    for path in SAMPLES.glob("*.csv"):
        if path.stat().st_size > 100_000_000:
            continue
        prior.update(
            re.findall(
                rb"(?:django__django|sympy__sympy|sphinx-doc__sphinx)-[0-9]+",
                path.read_bytes(),
            )
        )
    ids = sorted(
        set(known)
        | ((set(meta) - tested) | {i["instance_id"] for i in ids})
        - {i.decode() for i in prior}
    )
    rows = swe.load_instances(ROOT / "full.parquet", ids)
    rng = random.Random(20261221)
    rng.shuffle(ids)
    out = {}
    seen = set()
    for k in sorted(ids, key=lambda i: i not in known):
        x = rows[k]
        if not eligible(x):
            continue
        if k in meta:
            m = meta[k]
            if x["base_commit"] != m["base_commit"]:
                raise ValueError(k)
            x.update(image=m["image"], test_command=m["test_command"])
        else:
            name = "django__django-" + ("11885" if x["version"] < "3.2" else "16263")
            try:
                cmd = hs.command(x)
            except ValueError:
                continue
            if len(x["pass_to_pass"]) > 450:
                continue
            x.update(image=source["runtimes"][name]["image_id"], test_command=cmd)
        keys = [
            x["base_commit"],
            x["patch"],
            x["test_patch"],
            re.sub(r"\W+", "", x["problem_statement"].lower()),
        ]
        if any(z in seen for z in keys):
            continue
        seen.update(keys)
        x.update(historical=True, cohort="archive" if k in known else "new")
        out[k] = x
    return out


def control(x):
    iid = x["instance_id"]
    d = ROOT / "controls" / iid
    d.mkdir(parents=True, exist_ok=True)
    fn = d / "control.json"
    if fn.exists():
        return json.loads(fn.read_text())["ok"]
    base = hs.grade(x, "", 150)
    gold = hs.grade(x, x["patch"], 150) if base["base_ok"] else None
    good = bool(gold and gold["passed"])
    empty = None
    if good:
        empty = rules_baseline.capture(x, d)
        good = not empty["files"] and empty["sha256"] == hashlib.sha256(b"").hexdigest()
    four.write(
        fn,
        dict(
            ok=good,
            base=base,
            gold=gold,
            empty=empty,
            instance=hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest(),
        ),
    )
    print(iid, good, flush=True)
    return good


if __name__ == "__main__":
    dest = ROOT / "candidates.json"
    if not dest.exists():
        four.write(dest, pool())
    rows = json.loads(dest.read_text())
    print(
        collections.Counter((x["cohort"], x["repo"]) for x in rows.values()), flush=True
    )
    hs.historical_results._SUPPORTED_REPOS.update(x["repo"] for x in rows.values())
    if "go" in sys.argv:
        with ThreadPoolExecutor(4) as executor:
            for _ in executor.map(
                control,
                sorted(rows.values(), key=lambda x: x["cohort"] == "archive"),
                buffersize=6,
            ):
                pass
