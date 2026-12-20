"""Price independent high second reviews and score final or combined target codes."""

from collections import defaultdict
import argparse
import csv
from decimal import Decimal
from pathlib import Path

import hard_probe as hp
from hard_review_summary import sign_flip_p

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"
FIELDS = (
    "estimated_usd",
    "seconds",
    "tools",
    "requests",
    "input",
    "cached",
    "output",
    "reasoning",
)


def load(low, high):
    cases = defaultdict(dict)
    for path, is_high in [(low, False), (high, True)]:
        with path.open() as f:
            for j, r in zip(hp.jobs(is_high), csv.DictReader(f), strict=True):
                task = j["task"]
                codes = r["codes"].split()
                targets = hp.hr.hard_cases.TARGETS[task]
                if (
                    any(r[k] != str(v) for k, v in j.items())
                    or len(set(codes)) != len(codes)
                    or set(codes) - set(targets)
                    or r["decision"] not in ("ROUTINE", "ESCALATE", "UNKNOWN")
                    or any(
                        not Decimal(r[k]).is_finite() or Decimal(r[k]) < 0
                        for k in FIELDS
                    )
                    or Decimal(r["estimated_usd"]) <= 0
                    or Decimal(r["seconds"]) <= 0
                ):
                    raise ValueError(f"Bad record {path} {j['order']}")
                cases[task, j["fixed"]]["high" if is_high else r["mode"]] = r
    return cases


def choose(task, arms, policy):
    if policy in arms:
        return [policy]
    version, mode = policy.split("/")
    flag = arms[mode]["decision"] != "ROUTINE"
    firmware = task in hp.hr.hard_cases.FIRMWARE
    if version == "direct":
        return ["high" if firmware else mode]
    if version == "flag":
        return [mode, "high"] if flag else [mode]
    if version == "firmware":
        return [mode, "high"] if firmware and flag else [mode]
    raise ValueError(policy)


def score(cases, policy, union=False):
    totals = defaultdict(int)
    families = defaultdict(lambda: defaultdict(int))
    marks = [set(), set()]
    for (task, fixed), arms in cases.items():
        route = choose(task, arms, policy)
        totals["high"] += int("high" in route)
        totals["second"] += len(route) - 1
        for stage in route:
            for k in FIELDS:
                value = Decimal(arms[stage][k])
                totals[k] += value
                families[task][k] += value
        found = {
            code
            for stage in (route if union else route[-1:])
            for code in arms[stage]["codes"].split()
        }
        marks[fixed].update((task, c) for c in found)
        families[task]["alarms" if fixed else "hits"] += len(found)
    totals.update(
        hits=len(marks[0]), alarms=len(marks[1]), clean=len(marks[0] - marks[1])
    )
    return dict(totals), families


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prior",
        choices=("effort", "original"),
        help="Use earlier high answers for sensitivity analysis",
    )
    parser.add_argument(
        "--omit", choices=hp.hr.hard_cases.TASKS, help="Exclude a whole family"
    )
    args = parser.parse_args()
    cases = load(DATA / "hard-probe.csv", DATA / "hard-high.csv")
    if args.prior:
        effort = args.prior == "effort"
        path = DATA / ("hard-effort-controls.csv" if effort else "hard-controls.csv")
        with path.open() as f:
            earlier = [
                r
                for r in csv.DictReader(f)
                if r["arm"] == ("native-high" if effort else "native")
            ]
        for (task, fixed), prior in zip(cases, earlier, strict=True):
            if (task, fixed) != (prior["task"], int(prior["fixed"])):
                raise ValueError("Unmatched prior case")
            cases[task, fixed]["high"] = prior
    if args.omit:
        cases = {k: v for k, v in cases.items() if k[0] != args.omit}
    print(
        "policy high second hits alarms clean USD seconds tools requests input cached output reasoning"
    )
    for mode in ("high", "static", "probe"):
        policies = [mode]
        if mode != "high":
            policies.extend(f"{p}/{mode}" for p in ("flag", "firmware", "direct"))
        for policy in policies:
            for union in (
                [False, True] if policy.startswith(("flag/", "firmware/")) else [False]
            ):
                t, _ = score(cases, policy, union)
                print(
                    policy + ("+" if union else ""),
                    *(
                        t[k]
                        for k in ("high", "second", "hits", "alarms", "clean", *FIELDS)
                    ),
                )
    a, b = [score(cases, m)[1] for m in ("static", "probe")]
    for k in ("hits", "alarms", "estimated_usd", "seconds", "tools"):
        print(k, sign_flip_p([a[name][k] - b[name][k] for name in a]))


if __name__ == "__main__":
    main()
