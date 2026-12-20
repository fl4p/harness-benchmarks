"""Export the pre-trial controls in eligibility order, including rejected candidates."""

import argparse
import csv
from pathlib import Path
from collections import Counter

import adaptive_run as experiment
from boundary_report import read, require


def control_rows(root):
    tasks, plan = experiment.panel(root, "repairs")
    cases = experiment.controls.candidates()
    for task, receipt in plan["screened"].items():
        x = read(root / "control" / (task + ".json"))
        grades = x["grades"]
        check = x["public"]
        base = grades["base"]["outcome"]
        kind = "existing" if check == "existing" else "targeted" if check else None
        reason = "included" if check else "rejected_" + list(grades)[-1]
        for g in grades.values():
            if g["outcome"] is not None:
                require(
                    g["rc"] == int(bool(g["outcome"]["failed"])),
                    "conflicting control status",
                )
        require(bool(check) == (task in tasks), "task selection drift")
        row = dict(
            task=task,
            version=cases[task]["version"],
            commit=x["commit"],
            image=x["image"],
            status=reason,
            gate=kind,
            receipt=receipt,
        )
        for k in ("base", "gold", "probe", "reference"):
            g = grades.get(k)
            row[k + "_rc"] = g["rc"] if g else None
            row[k + "_seconds"] = g["seconds"] if g else None
            for field in ("passed", "failed", "skipped"):
                row[k + "_" + field] = (
                    len(g["outcome"][field]) if g and g["outcome"] else None
                )
        row["held_out"] = (
            len(base["failed"]) - int(kind == "targeted") if check else None
        )
        require(not check or row["held_out"] > 0, "no hidden regression")
        yield row


def summary(path, manifest):
    with path.open() as fp:
        rows = list(csv.DictReader(fp))
    require(
        [r["task"] for r in rows] == list(manifest["screened"])
        and [r["receipt"] for r in rows] == list(manifest["screened"].values())
        and [r["task"] for r in rows if r["status"] == "included"] == manifest["tasks"],
        "changed selection",
    )
    counts = Counter(r["status"] for r in rows)
    gates = Counter()
    for r in rows:
        if r["status"] != "included":
            require(not r["gate"] and not r["held_out"], "unverified check")
            continue
        target = r["gate"] == "targeted"
        gates[r["gate"]] += 1
        require(
            r["gate"] in ("targeted", "existing")
            and r["base_rc"] == "1"
            and r["gold_rc"] == "0"
            and r["probe_rc"] == str(int(target))
            and r["reference_rc"] == "0"
            and int(r["base_passed"]) > 0
            and int(r["base_failed"]) - int(target) == int(r["held_out"]) > 0
            and int(r["gold_passed"]) >= int(r["base_passed"]) + int(r["base_failed"])
            and r["reference_failed"] == r["gold_failed"] == "0"
            and r["probe_failed"] == str(int(target))
            and int(r["reference_passed"]) == int(r["probe_passed"]) + int(target) > 0
            and (not target or r["probe_passed"] == "0"),
            "invalid public control",
        )
    return dict(
        screened=len(rows),
        status=dict(counts),
        gates=dict(gates),
        held_out=sum(int(r["held_out"] or 0) for r in rows),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    rows = list(control_rows(a.root))
    with a.out.open("w") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(summary(a.out, experiment.panel(a.root, "repairs")[1]))
