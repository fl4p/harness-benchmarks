"""Reconcile the model-free screen and export only calibrated pairs."""

import argparse
from pathlib import Path
import time

import preflight_data as data
from boundary_report import require, read, digest
import preflight_grade as grade
from preflight_controls import config, control

SCREEN = "preflight-controls.csv"
FRESH = "preflight-fresh.csv"


def screen(root, items, order):
    rows = []
    for j, (t, a, b) in enumerate(order, 1):
        path = root / "controls" / (t + ".json")
        ok = control(root, t, items[t])
        c = read(path)
        fields = dict(task=t, index=j, first=a, eligible=int(ok), receipt=digest(path))
        for label in ("base", "reference"):
            result = c[label]
            fields.update(
                {
                    label + "_" + k: result[k]
                    for k in (
                        "returncode",
                        "apply_ok",
                        "f2p_total",
                        "p2p_total",
                        "f2p_passed",
                        "f2p_failed",
                        "p2p_passed",
                        "grade_seconds",
                    )
                }
            )
        rows.append(fields)
    return rows


def eligible(rows, panel):
    seen = set()
    keep = {}
    for j, x in enumerate(rows, 1):
        t = x["task"]
        require(
            t in panel
            and t not in seen
            and int(x["index"]) == j
            and x["first"] in ("low", "high"),
            "invalid controls",
        )
        f = int(x["base_f2p_total"])
        p = int(x["base_p2p_total"])
        valid = (
            int(x["base_returncode"]) == 1
            and int(x["reference_returncode"]) == 0
            and str(x["base_apply_ok"]) == str(x["reference_apply_ok"]) == "True"
            and f > 0
            and p > 0
            and f
            == int(x["reference_f2p_total"])
            == int(x["base_f2p_failed"])
            == int(x["reference_f2p_passed"])
            and p
            == int(x["reference_p2p_total"])
            == int(x["base_p2p_passed"])
            == int(x["reference_p2p_passed"])
        )
        require(str(x["eligible"]) == str(int(valid)), "control verdict drift")
        if valid:
            keep[t] = panel[t]
        seen.add(t)
    require(seen == set(panel), "missing controls")
    return keep


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--controls-only", action="store_true")
    p.add_argument(
        "--prefix",
        action="store_true",
        help="Stop at the first missing pair of grades, before any later pairs",
    )
    args = p.parse_args()
    grade.launch.register()
    items, order = config(args.root, args.full)
    base = screen(args.root, items, order)
    panel = {
        x["task"]: x for x in data.read_csv(data.DATA / data.PANEL) if not x["exclude"]
    }
    approved = eligible(base, panel)
    data.write(args.out / SCREEN, base)
    print("controls", len(approved), len(base))
    if args.controls_only:
        return
    results = []
    start = time.monotonic()
    for trial in order:
        t = trial[0]
        if t not in approved:
            require(not (args.root / "workers" / t).exists(), "ineligible worker")
            continue
        if args.prefix and not all(
            (args.root / "workers" / t / arm / "grade.json").exists()
            for arm in trial[1:]
        ):
            break
        r = grade.grade(args.root, items[t], trial, False)
        r.update(
            {
                k: v
                for k, v in approved[t].items()
                if k.endswith(("_arm", "_score", "_cutoff"))
            }
        )
        results.append(r)
    require(
        results and (args.prefix or len(results) == len(approved)), "incomplete panel"
    )
    data.write(args.out / ("preflight-prefix.csv" if args.prefix else FRESH), results)
    print("audited", len(results), round(time.monotonic() - start, 3))


if __name__ == "__main__":
    main()
