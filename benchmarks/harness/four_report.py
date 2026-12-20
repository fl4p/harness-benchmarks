"""Summarize completed four-arm runs, preserving missing meter readings."""

import argparse
import csv
import json
from pathlib import Path
import random
import statistics

from four_run import ARMS, MODEL, hs, schedule

METRICS = (
    "seconds tools requests metered input cached output reasoning estimated_usd".split()
)


def read(root):
    manifest = json.loads((root / "manifest.json").read_text())
    plan = list(
        schedule([x["id"] for x in json.loads(hs.CATALOG.read_text())["tasks"]])
    )
    if (
        manifest["model"] != MODEL
        or manifest["effort"] != "high"
        or manifest["plan"] != list(map(list, plan))
    ):
        raise ValueError("Unexpected schedule or route")
    rows = []
    for rep, task, arm in plan:
        folder = root / str(rep) / task / arm
        if not (folder / "result.json").exists():
            continue
        row = json.loads((folder / "result.json").read_text())
        stats = row["stats"]
        if (row["rep"], row["task"], row["arm"]) != (rep, task, arm) or row[
            "patch_sha256"
        ] != hs.digest(folder / "model.patch"):
            raise ValueError(f"Trial identity or patch changed: {folder}")
        if row["status"] not in ("completed", "timeout"):
            raise ValueError(f"Unresolved trial {folder}")
        grade = json.loads((folder / "grade.json").read_text())
        if row["passed"] != grade["passed"] or (
            row["passed"]
            and (
                row["tests_modified"]
                or row["status"] != "completed"
                or grade["returncode"] != 0
            )
        ):
            raise ValueError(f"Grade mismatch: {folder}")
        rows.append(
            {
                **{
                    k: row[k]
                    for k in (
                        "rep",
                        "task",
                        "arm",
                        "status",
                        "passed",
                        "tests_modified",
                        "worker_s",
                        "patch_sha256",
                    )
                },
                **{k: stats.get(k) for k in METRICS},
            }
        )
    return rows


def paired(rows, draws=20000):
    """Resample whole issues with all three attempts and all workers kept together."""
    groups = {}
    for r in rows:
        key = (r["task"], r["arm"])
        groups.setdefault(key, []).append(r)
    tasks = sorted({t for t, a in groups})
    out = {}
    for arm in ARMS:
        passes = []
        costs = []
        for t in tasks:
            sub = groups[t, arm]
            if sorted(x["rep"] for x in sub) != [1, 2, 3]:
                raise ValueError(f"Incomplete repair {t}, {arm}")
            passes.append(sum(x["passed"] for x in sub))
            costs.append(sum(x["estimated_usd"] for x in sub))
        out[arm] = (passes, costs)
    rng = random.Random(20261218)
    reference = ARMS[0]
    changes = {arm: ([], []) for arm in ARMS[1:]}
    for _ in range(draws):
        sample = rng.choices(range(len(tasks)), k=len(tasks))
        counts = {
            a: (sum(p[i] for i in sample), sum(c[i] for i in sample))
            for a, (p, c) in out.items()
        }
        ref_pass, ref_cost = counts[reference]
        for a, (delta, ratio) in changes.items():
            n, c = counts[a]
            delta.append(100 * (n - ref_pass) / (3 * len(tasks)))
            if n and ref_pass and c:
                ratio.append(100 * (1 - ref_cost * n / (ref_pass * c)))

    def ci(series):
        if len(series) != draws:
            return None
        cuts = statistics.quantiles(series, n=40, method="inclusive")
        return (round(cuts[0], 2), round(cuts[-1], 2))

    return {
        arm: dict(
            all_three=p.count(3),
            any_three=len(tasks) - p.count(0),
            diff_pp_ci=ci(changes[arm][0]) if arm != reference else None,
            pi_savings_ci=ci(changes[arm][1]) if arm != reference else None,
        )
        for arm, (p, c) in out.items()
    }


def summary(rows):
    print(f"{len(rows)}/432 attempts")
    for arm in ARMS:
        sub = [r for r in rows if r["arm"] == arm]
        if not sub:
            continue
        passed = sum(r["passed"] for r in sub)
        priced = [r["estimated_usd"] for r in sub if r["estimated_usd"] is not None]
        spend = sum(priced)
        cpp = (
            f"{spend / passed:.5f}"
            if len(priced) == len(sub) and passed
            else "unavailable"
        )
        print(
            f"{arm} {passed}/{len(sub)}, priced {len(priced)}, observed USD {spend:.5f}, USD/pass {cpp}, median {statistics.median(r['worker_s'] for r in sub):.1f}s"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    rows = read(args.root)
    summary(rows)
    if len(rows) == 432 and all(r["estimated_usd"] is not None for r in rows):
        print(json.dumps(paired(rows), indent=2))
    if args.csv:
        if len(rows) != 432:
            raise SystemExit("Incomplete run")
        with args.csv.open("x", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
