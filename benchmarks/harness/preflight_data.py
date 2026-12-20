"""Build the training ledger, extract issue features and seal prospective scores."""

import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
from statistics import fmean
import subprocess

from boundary_report import require, digest
from preflight_features import extract, FEATURE_NAMES
from preflight_fit import predict

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"
FULL = "db4f70ef735b3162c74801ddcdf8d7bae8d704193788c6d844f898c20b571cbb"
ROSTER = "c4d2ee034403fd4ce114c54f3dea3112b9a1a1adb809972dc99613ac638dab18"
HISTORY = "preflight-history.csv"
PANEL = "preflight-panel.csv"
COUNTS = ("input", "cached", "output", "reasoning", "requests", "tools")
RAW = (
    "location",
    "effort-transfer",
    "effort-transfer2",
    "effort-transfer3",
    "adaptive-repairs",
    "verification-attempts",
)
SCOPE = {
    "astropy__astropy-13838",
    "astropy__astropy-14295",
    "pylint-dev__pylint-7993",
    "pytest-dev__pytest-8861",
    "sympy__sympy-24455",
    "sympy__sympy-12529",
}


def read_csv(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def archive(full, ids, verified=False):
    import swebench_bench as swe

    require(digest(full) == FULL, "unexpected full dataset")
    source = swe.DEFAULT_PARQUET if verified else full
    if verified:
        require(digest(source) == source.name, "verified dataset")
    path = str(source.resolve()).replace("'", "''")
    require(
        ids and all(re.fullmatch(r"[a-zA-Z0-9._-]+", i) for i in ids), "bad task IDs"
    )
    keys = ",".join("'" + k + "'" for k in sorted(ids))
    sql = f"SELECT instance_id,repo,base_commit,version,problem_statement,patch,test_patch,FAIL_TO_PASS,PASS_TO_PASS FROM read_parquet('{path}') WHERE instance_id IN ({keys})"
    rows = json.loads(subprocess.check_output(["duckdb", "-json", "-c", sql]))
    result = {}
    for i in rows:
        i["fail_to_pass"] = json.loads(i.pop("FAIL_TO_PASS"))
        i["pass_to_pass"] = json.loads(i.pop("PASS_TO_PASS"))
        i["test_files"] = swe.test_files_from_patch(i["test_patch"])
        i["problem_statement"] = (
            i["problem_statement"].replace("\r\n", "\n").replace("\r", "\n")
        )
        result[i["instance_id"]] = i
    require(len(rows) == len(result) and set(result) == set(ids), "missing issue")
    return result


def checked(a):
    s = float(a["seconds"])
    x = {k: int(a[k]) for k in COUNTS}
    require(
        0 < s < 1e6
        and 0 < x["requests"]
        and all(0 <= v < 10**10 for v in x.values())
        and x["input"] >= x["cached"]
        and x["output"] >= x["reasoning"],
        "bad usage",
    )
    usd = round(
        ((x["input"] - x["cached"]) * 0.15 + x["cached"] * 0.003 + x["output"] * 0.60)
        / 1e6,
        9,
    )
    require(usd == float(a["estimated_usd"]) > 0, "incorrect price")
    return dict(s=s, usd=usd, **x)


def history(data=DATA):
    corrections = json.loads((data / "effort-artifacts.json").read_text())["rows"]
    fixed = {a["run_id"]: a for a in corrections}
    require(len(fixed) == len(corrections) == 12, "correction count")
    pairs = defaultdict(dict)
    seen = set()
    for source in RAW:
        for x in read_csv(data / (source + ".csv")):
            arm = x.get("stage", x.get("effort"))
            if arm not in ("low", "high") or x.get("arm", "stock") != "stock":
                continue
            t = x["task"]
            r = x["run_id"]
            n = 2 if source.endswith("2") else 3 if source.endswith("3") else 1
            base = "effort-transfer" if source.startswith("effort-transfer") else source
            truth = x.get("passed", x.get("full"))
            require(
                r not in seen
                and arm not in pairs[t, n]
                and truth in ("True", "False", "pass", "fail", "invalid")
                and not int(x.get("missing", 0)),
                "invalid history",
            )
            seen.add(r)
            ok = truth in ("True", "pass")
            if r in fixed:
                patch = fixed.pop(r)
                require(
                    (t, n, arm, x["grade"])
                    == (patch["task"], patch["round"], patch["effort"], patch["grade"])
                    and type(patch["passed"]) is bool,
                    "wrong correction",
                )
                ok = patch["passed"]
            pairs[t, n][arm] = dict(source=base, run=r, passed=int(ok), **checked(x))
    require(
        not fixed and len(pairs) == 558 and len({t for t, _ in pairs}) == 354,
        "incomplete history",
    )
    return pairs


def combine(pairs):
    out = []
    for (t, n), arms in sorted(pairs.items()):
        require(
            set(arms) == {"low", "high"}
            and arms["low"]["source"] == arms["high"]["source"],
            "missing pair",
        )
        row = dict(task=t, round=n, source=arms["low"]["source"])
        for arm, a in arms.items():
            row.update({arm + "_" + k: v for k, v in a.items() if k != "source"})
        out.append(row)
    return out


def describe(i):
    body = i["problem_statement"]
    return dict(
        repo=i["repo"], base=i["base_commit"], statement=sha(body), **extract(body)
    )


def training(rows):
    by = defaultdict(list)
    for r in rows:
        by[r["task"]].append(r)
    result = []
    for task, group in sorted(by.items()):
        require(
            len(
                {
                    tuple(
                        x[k]
                        for k in (*FEATURE_NAMES, "repo", "source", "base", "statement")
                    )
                    for x in group
                }
            )
            == 1,
            "feature drift",
        )
        require(
            sorted(int(x["round"]) for x in group)
            == ([1, 2, 3] if group[0]["source"] == "effort-transfer" else [1]),
            "incomplete rounds",
        )
        result.append(
            dict(
                task=task,
                repo=group[0]["repo"],
                gain=fmean(int(x["high_passed"]) - int(x["low_passed"]) for x in group),
                difficulty=fmean(1 - int(x["low_passed"]) for x in group),
                **{k: int(group[0][k]) for k in FEATURE_NAMES},
            )
        )
    return result


def keys(i):
    return (
        ("base", i["base_commit"]),
        ("brief", sha(" ".join(i["problem_statement"].split()))),
        ("tests", sha(i["test_patch"] + json.dumps(sorted(i["fail_to_pass"])))),
    )


def build(full, roster, out):
    rows = combine(history())
    vi = {r["task"] for r in rows if r["source"] != "verification-attempts"}
    vi.update(
        x["task"]
        for x in read_csv(DATA / "verification-screen.csv")
        if x["group"] == "verified" and x["included"] == "1"
    )
    known = archive(full, vi, True) | archive(full, {x["task"] for x in rows} - vi)
    require(len(known) == 354 and len(vi) == 281, "unexpected training panel")
    meta = {k: describe(i) for k, i in known.items()}
    for x in rows:
        x.update(meta[x["task"]])
    learn = training(rows)
    preds = predict(learn, learn)
    for x in rows:
        x.update(preds[x["task"]])
    require(digest(roster) == ROSTER, "wrong historical roster")
    control = [r for r in read_csv(roster) if r["verified"] == "True"]
    pool = archive(full, {r["instance_id"] for r in control})
    seen = {a for i in known.values() for a in keys(i)}
    candidates = []
    for x in sorted(control, key=lambda r: r["instance_id"]):
        t = x["instance_id"]
        i = pool[t]
        require(
            i["repo"] == x["repo"]
            and i["base_commit"] == x["base_commit"]
            and x["base_rc"] == "1"
            and x["gold_rc"] == "0"
            and x["control_ok"] == "True"
            and x["untouched_sha256"] == sha("")
            and x["f2p"]
            == x["base_failed"]
            == x["gold_passed"]
            == str(len(i["fail_to_pass"]))
            and x["p2p"]
            == x["base_preserved"]
            == x["gold_preserved"]
            == str(len(i["pass_to_pass"])),
            "unverified historical panel",
        )
        reason = (
            "scope"
            if t in SCOPE
            else next((k for k, v in keys(i) if (k, v) in seen), "")
        )
        if not reason:
            seen.update(keys(i))
        candidates.append(dict(task=t, exclude=reason, image=x["image"], **describe(i)))
    pred = predict(learn, candidates)
    for x in candidates:
        x.update(pred[x["task"]])
    write(out / HISTORY, rows)
    write(out / PANEL, candidates)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("full", type=Path)
    p.add_argument("--roster", type=Path, default=DATA / "preflight-candidates.csv")
    p.add_argument("--out", type=Path, default=DATA)
    a = p.parse_args()
    build(a.full, a.roster, a.out)
