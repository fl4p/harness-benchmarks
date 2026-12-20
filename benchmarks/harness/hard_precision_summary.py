"""Summarize verification cost and claim dispositions from the frozen review study."""

from collections import Counter
import csv
from decimal import Decimal
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"


def load(name):
    with (DATA / f"hard-{name}.csv").open() as f:
        return list(csv.DictReader(f))


def count(items):
    counts = Counter(items)
    return "/".join(str(counts[k]) for k in "SFRU")


def totals(rows):
    rows = list(rows)
    return tuple(sum(Decimal(r[k]) for r in rows) for k in ("seconds", "estimated_usd"))


def report():
    items = load("precision")
    decisions = {r["id"]: r["verdict"] for r in load("extras")}
    checks = load("checks")
    second = {r["order"]: r for r in checks if r["pass_type"] == "extras"}
    print("S/F/R/U = supported, contradicted, irrelevant, unresolved")
    print(
        "| Suite | Prompt | All | First check | Extras | Adjudicated | Agree | Checks | Seconds | USD | Checks with no support | Their seconds | Their USD |"
    )
    print("|---|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for suite in ("studies", "controls", "both"):
        for arm in ("native", "native-investigate", "both"):
            group = [
                r
                for r in items
                if arm in ("both", r["arm"]) and suite in ("both", r["suite"])
            ]
            extras = [r for r in group if not r["targets"]]
            keys = {r["extra_group"] for r in extras}
            supported = {r["extra_group"] for r in extras if decisions[r["id"]] == "S"}
            s, usd = totals(second[k] for k in keys)
            ds, dc = totals(second[k] for k in keys - supported)
            agree = sum(r["initial"] == r["recheck"] for r in extras)
            initial = count(r["initial"] for r in group)
            final = count(decisions[r["id"]] for r in extras)
            print(
                f"| {suite} | {arm} | {len(group)} | {initial} | {len(extras)} | {final} | {agree} | {len(keys)} | {s:.1f} | {usd:.4f} | {len(keys - supported)} | {ds:.1f} | {dc:.4f} |"
            )
    for stage in ("all", "extras"):
        rows = [r for r in checks if r["pass_type"] == stage]
        print(
            stage,
            len(rows),
            "checks, median seconds",
            median(Decimal(r["seconds"]) for r in rows),
            "totals (s, USD)",
            *totals(rows),
        )
    for label, test in (("Exclusively", all), ("Including", any)):
        affected = [
            row
            for key, row in second.items()
            if test(
                decisions[r["id"]] in {"F", "R"}
                for r in items
                if r["extra_group"] == key
            )
        ]
        print(
            label,
            "contradicted or irrelevant (checks, s, USD)",
            len(affected),
            *totals(affected),
        )
    print("Original reviews (s, USD)", *totals(load("studies") + load("controls")))


if __name__ == "__main__":
    report()
