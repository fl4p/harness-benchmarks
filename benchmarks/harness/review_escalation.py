"""Offline replay of review escalation policies over recorded review outcomes.

Replays the pinned public scores. Optional --verify-answers checks the
uncertainty labels against the local archive without exporting any text.
Cost and serial seconds include fixed controls, and include both attempts when
a policy escalates. A unique target is a distinct grader code found on an
input, unioned across the attempts run by that policy.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import statistics
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "docs/harness-samples"

DATASETS = {
    "effort": {
        "path": SAMPLES / "reviewer-effort.csv",
        "targets": 10,
        "title": "Original patch reviews (effort study)",
        "description": "6 Python patch families, both revisions; 12 inputs and 10 hidden targets.",
    },
    "fresh": {
        "path": SAMPLES / "reviewer-fresh.csv",
        "targets": 10,
        "title": "Fresh reviews (later study)",
        "description": "10 families from Python, TypeScript and firmware, both revisions; 20 inputs and 10 targets.",
    },
}

# Derived locally from low answers. No use of target labels or high verdicts.
HEDGES = {
    "effort": {"origin-0", "recovery-1"},
    "fresh": {"chains-0", "ticks-0", "limit-0", "links-1"},
}
EXPLICIT = re.compile(
    r"\b(?:uncertain\b|uncertainty:|not sure|unclear|could not confirm|unable to verify|cannot verify|low confidence)",
    re.I,
)
POLICIES = {
    "high-only": "Native high only",
    "low-only": "Native low only",
    "low-any": "Low then high on any finding",
    "low-clean": "Low then high on CLEAN",
    "low-uncertain": "Low then high on explicit uncertainty",
    "both": "Always both",
    "extra-high": "High with native-investigate",
}


@dataclass(frozen=True)
class Review:
    arm: str
    case: str
    fixed: int
    findings: int
    seconds: float
    usd: Decimal
    codes: tuple[str, ...]


def load(name, archive=None):
    path = DATASETS[name]["path"]
    manifest = json.loads((SAMPLES / "reviewer-effort.json").read_text())
    if (
        hashlib.sha256(path.read_bytes()).hexdigest()
        != manifest["csv_sha256"][path.name]
    ):
        raise ValueError(f"Changed review data in {path}")
    rows = {}
    markers = set()
    with path.open(newline="") as src:
        for raw in csv.DictReader(src):
            arm, case, fixed = raw["arm"], raw["case"], int(raw["fixed"])
            rows[arm, case, fixed] = Review(
                arm,
                case,
                fixed,
                int(raw["findings"]),
                float(raw["seconds"]),
                Decimal(raw["estimated_usd"]),
                tuple(raw["matches"].split()),
            )
            if archive and arm == "pi-low":
                batch = "bench" if name == "effort" else "verified2"
                key = f"{case}-{fixed}"
                answer = (
                    archive / batch / "runs" / (key + "-pi-low") / "answer"
                ).read_bytes()
                if hashlib.sha256(answer).hexdigest() != raw["answer_sha256"]:
                    raise ValueError(f"Answer mismatch for {key}")
                if EXPLICIT.search(answer.decode()):
                    markers.add(key)
    if archive and markers != HEDGES[name]:
        raise ValueError(f"Changed uncertainty labels for {name}")
    return rows


def choose(policy, low, high, extra, markers):
    if policy == "extra-high":
        return [extra]
    if policy == "high-only":
        return [high]
    escalate = {
        "low-only": False,
        "both": True,
        "low-any": low.findings > 0,
        "low-clean": low.findings == 0,
        "low-uncertain": f"{low.case}-{low.fixed}" in markers,
    }[policy]
    return [low, high] if escalate else [low]


def replay(index, dataset, policy):
    cases = sorted({case for arm, case, fixed in index})
    total_targets = DATASETS[dataset]["targets"]
    total_usd = Decimal("0")
    total_seconds = 0.0
    latencies = []
    attempts = 0
    escalated = 0
    hits: set[tuple[str, str]] = set()
    alarms: set[tuple[str, str]] = set()
    for case in cases:
        for fixed in (0, 1):
            low = index[("pi-low", case, fixed)]
            high = index[("pi-high", case, fixed)]
            extra = index[("pi-extra-high", case, fixed)]
            chosen = choose(policy, low, high, extra, HEDGES[dataset])
            attempts += len(chosen)
            if len(chosen) == 2:
                escalated += 1
            total_usd += sum((row.usd for row in chosen), Decimal("0"))
            elapsed = sum(row.seconds for row in chosen)
            total_seconds += elapsed
            latencies.append(elapsed)
            union = set().union(*(row.codes for row in chosen))
            matched = {(case, code) for code in union}
            if fixed == 0:
                hits |= matched
            else:
                alarms |= matched
    found = len(hits)
    missed = total_targets - found
    return (
        f"| {POLICIES[policy]} | {attempts} | {escalated} | {found}/{total_targets} | "
        f"{missed} | {len(alarms)} | ${total_usd:.4f} | {Decimal(found) / total_usd:.2f} | "
        f"{total_seconds:,.1f} | {statistics.median(latencies):.1f} |"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=("all", *DATASETS), default="all")
    parser.add_argument("--verify-answers", type=Path)
    args = parser.parse_args()
    for name in DATASETS if args.dataset == "all" else (args.dataset,):
        index = load(name, args.verify_answers)
        print("## " + DATASETS[name]["title"] + "\n")
        print(
            "| Policy | Attempts | Escalated inputs | Unique targets | Missed | Target alarms | Estimated USD | Defects / $ | Serial seconds | Median latency s |"
        )
        print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for policy in POLICIES:
            print(replay(index, name, policy))
        print()


if __name__ == "__main__":
    main()
