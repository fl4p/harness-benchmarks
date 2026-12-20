"""Public arithmetic replay for low vs high effort and task selection."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import random
from statistics import fmean

import preflight_data as data
from preflight_fit import predict
from preflight_stats import summarize
from verify2_report import lower

SEED = 201230
FIELDS = (
    "passed",
    "usd",
    "s",
    "tools",
    "input",
    "cached",
    "output",
    "reasoning",
    "requests",
)
RULES = ("gain", "difficulty", "low")


def check_pairs(rows, decisions):
    seen = set()
    pairs = set()
    for r in rows:
        t = r["task"]
        key = (t, int(r["round"]))
        data.require(
            key not in pairs and t in decisions, "duplicate or unknown assignment"
        )
        pairs.add(key)
        for k, v in decisions[t].items():
            data.require(
                str(v) == str(r[k])
                if isinstance(v, str)
                else math.isclose(v, float(r[k]), rel_tol=0, abs_tol=1e-12),
                "decision drift",
            )
        for arm in ("low", "high"):
            info = {k: r[arm + "_" + k] for k in (*FIELDS, "run")}
            data.require(
                info["run"] not in seen and str(info["passed"]) in ("0", "1"),
                "duplicate run or invalid grade",
            )
            seen.add(info["run"])
            data.checked(dict(info, estimated_usd=info["usd"], seconds=info["s"]))
            if arm + "_state" in r:
                status = r[arm + "_state"]
                data.require(
                    status in ("pass", "fail", "invalid", "unavailable")
                    and bool(int(info["passed"])) == (status == "pass")
                    and int(r[arm + "_missing"]) in range(1 + int(r[arm + "_timeout"]))
                    and r[arm + "_timeout"] in ("0", "1", 0, 1)
                    and r[arm + "_test_edit"] in ("0", "1", 0, 1)
                    and int(r[arm + "_timeout"]) + int(r[arm + "_test_edit"]) <= 1
                    and (status == "invalid" or not int(r[arm + "_timeout"]))
                    and (status == "invalid" or not int(r[arm + "_test_edit"])),
                    "unresolved or contradictory attempt",
                )
    data.require({t for t, _ in pairs} == set(decisions), "missing assignment")


def choose(r, policy):
    return policy if policy in ("low", "high") else r[policy + "_arm"]


def match(r, policy):
    a = choose(r, policy)
    data.require(a in ("low", "high"), "invalid effort")
    result = dict(task=r["task"], repo=r["repo"], round=r["round"], low=a == "low")
    for label, arm in (("chosen", a), ("high", "high")):
        result[label + "_pass"] = bool(int(r[arm + "_passed"]))
        for k in ("usd", "s", "tools"):
            result[label + "_" + k] = float(r[arm + "_" + k])
    return result


def total(rows, policy, weights):
    v = {
        k: math.fsum(
            float(r[choose(r, policy) + "_" + k]) * weights[r["task"]] for r in rows
        )
        for k in FIELDS
    }
    v["unpriced_requests"] = sum(
        int(r.get(choose(r, policy) + "_missing", 0)) for r in rows
    )
    v["low"] = math.fsum(weights[r["task"]] for r in rows if choose(r, policy) == "low")
    v["n"] = math.fsum(weights[r["task"]] for r in rows)
    for k in ("s", "usd"):
        v[k + "_per_pass"] = v[k] / v["passed"] if v["passed"] else None
    if v["unpriced_requests"]:
        v["usd_floor"] = v.pop("usd")
        v["usd_per_pass_floor"] = v.pop("usd_per_pass")
    return v


def compare(rows, policy, draws):
    a = [match(r, policy) for r in rows]
    s = summarize(a, draws=draws, seed=SEED)
    c = s["comparison"]
    n = len(rows)
    unpriced = any(
        int(r.get(arm + "_missing", 0)) for arm in ("low", "high") for r in rows
    )
    s["complete_evidence"] = not unpriced and not any(
        r.get(arm + "_state") == "unavailable" for arm in ("low", "high") for r in rows
    )
    if n == s["inputs"]["tasks"]:
        s["lower_quality_pp"] = 100 * (
            lower(c["alternative_only_wins"], n) + lower(n - c["high_only_wins"], n) - 1
        )
    if unpriced:
        # Ratios of lower bounds have no bound in either direction.
        for bucket in s["intervals"].values():
            if isinstance(bucket, dict) and "metrics" in bucket:
                bucket["metrics"].pop("usd_per_verified_change_pct", None)
        for k in list(c):
            if k.startswith("usd_"):
                del c[k]
        for x in s["policies"].values():
            x["known_usd"] = x.pop("total_usd")
            x.pop("usd_per_verified", None)
            x.pop("usd_per_verified_denominator", None)
    return s


def placebo(by, draws):
    """Shuffle the high decisions within repositories, preserving task clusters."""
    groups = defaultdict(list)
    for t, cluster in sorted(by.items()):
        r = cluster[0]
        groups[r["repo"]].append(
            (
                r["gain_arm"] == "high",
                *[
                    fmean(float(x["high_" + k]) - float(x["low_" + k]) for x in cluster)
                    for k in ("passed", "usd")
                ],
            )
        )
    unpriced = any(
        int(r.get(a + "_missing", 0))
        for g in by.values()
        for r in g
        for a in ("low", "high")
    )
    slots = [(g, sum(x[0] for x in g)) for g in groups.values()]
    base = [
        sum(fmean(float(x["low_" + k]) for x in c) for c in by.values())
        for k in ("passed", "usd")
    ]

    def aggregate(subset):
        a, b = base
        for _, gain, cost in subset:
            a += gain
            b += cost
        return a, b / a if a > 0 and not unpriced else None

    observed = aggregate(x for g, n in slots for x in g if x[0])
    rng = random.Random(SEED)
    scores = [
        aggregate(x for g, n in slots for x in rng.sample(g, n)) for _ in range(draws)
    ]
    return dict(
        observed=observed,
        mean_pass=fmean(a for a, b in scores),
        mean_usd_per_pass=fmean(b for a, b in scores)
        if all(b is not None for a, b in scores)
        else None,
        pass_ge=fmean(a >= observed[0] - 1e-9 for a, b in scores),
        dominates=fmean(
            a >= observed[0] - 1e-9 and b <= observed[1] + 1e-12 for a, b in scores
        )
        if observed[1] is not None and all(b is not None for a, b in scores)
        else None,
    )


def contrast(rows, weights, base="high", policy="gain"):
    a, b = (total(rows, p, weights) for p in (base, policy))
    return dict(
        n=b["n"],
        low=b["low"],
        high_solved=a["passed"],
        policy_solved=b["passed"],
        diff_pp=100 * (b["passed"] - a["passed"]) / b["n"],
        change_pct=100 * (b["usd_per_pass"] / a["usd_per_pass"] - 1)
        if b.get("usd_per_pass") and a.get("usd_per_pass")
        else None,
    )


def discrimination(by, rule):
    """Same-repository ranking of issues with opposite observed effort effects."""
    pos, neg = [], []
    for group in by.values():
        effect = sum(int(r["high_passed"]) - int(r["low_passed"]) for r in group)
        if effect:
            x = group[0]
            (pos if effect > 0 else neg).append((x["repo"], float(x[rule + "_score"])))
    comparisons = [
        (a > b) + 0.5 * (a == b) for repo, a in pos for other, b in neg if repo == other
    ]
    return dict(
        prefer_high=len(pos),
        prefer_low=len(neg),
        within_repo_pairs=len(comparisons),
        concordance=fmean(comparisons) if comparisons else None,
    )


def resource_change(rows, policy):
    """Paired cost decomposition using task means, on priced pairs only."""
    groups = defaultdict(list)
    for r in rows:
        if not any(int(r.get(a + "_missing", 0)) for a in ("low", "high")):
            groups[r["task"]].append(r)
    if not groups:
        return None
    subset = [r for g in groups.values() for r in g]
    weights = {k: 1 / len(g) for k, g in groups.items()}
    new, old = (total(subset, p, weights) for p in (policy, "high"))
    d = {k: (new[k] - old[k]) / len(groups) for k in FIELDS}
    costs = dict(
        uncached=(d["input"] - d["cached"]) * 0.15 / 1e6,
        cached=d["cached"] * 0.003 / 1e6,
        reasoning=d["reasoning"] * 0.60 / 1e6,
        other_output=(d["output"] - d["reasoning"]) * 0.60 / 1e6,
    )
    data.require(
        abs(math.fsum(costs.values()) - d["usd"]) < 1.01e-9, "cost component mismatch"
    )
    return dict(tasks=len(groups), pairs=len(subset), mean_delta=d, usd_per_task=costs)


def describe(rows, draws):
    by = defaultdict(list)
    for r in rows:
        by[r["task"]].append(r)
    weights = {t: 1 / len(g) for t, g in by.items()}
    uniform = {t: 1 for t in by}
    repos = sorted(set(r["repo"] for r in rows))
    return dict(
        tasks=len(by),
        attempt_pairs=len(rows),
        repos=len(repos),
        equal_issue={p: total(rows, p, weights) for p in ("high", *RULES)},
        per_attempt={p: total(rows, p, uniform) for p in ("high", *RULES)},
        paired={p: compare(rows, p, draws) for p in RULES},
        random_split=placebo(by, draws),
        ranking={k: discrimination(by, k) for k in ("gain", "difficulty")},
        resource_delta={k: resource_change(rows, k) for k in RULES},
        by_repo={
            k: contrast([r for r in rows if r["repo"] == k], weights) for k in repos
        },
        omit_repo={
            k: contrast([r for r in rows if r["repo"] != k], weights)
            for k in repos
            if len(repos) > 1
        },
        vs_low=contrast(rows, weights, "low"),
        by_choice={
            a: contrast(g, weights, "high", "low")
            for a in ("low", "high")
            if (g := [x for x in rows if x["gain_arm"] == a])
        },
    )


def historical(data_dir):
    rows = data.read_csv(data_dir / data.HISTORY)
    source = data.combine(data.history(data_dir))
    data.require(
        len(source) == len(rows)
        and all(
            all(str(r[k]) == str(v) for k, v in x.items()) for x, r in zip(source, rows)
        ),
        "history ledger differs",
    )
    training = data.training(rows)
    check_pairs(rows, predict(training, training))
    return rows, training


def first_pass(rows, incidents, field=False):
    """Start from the fully checked sensitivity ledger and undo replacements."""
    chosen = {
        (x["task"], int(x["round"])): x
        for x in incidents
        if (x["task"] == "units") == field
    }
    output, clean = [], []
    ids = {x[a + "_run"] for x in rows for a in ("low", "high")}
    for row in rows:
        rec = chosen.pop((row["task"], int(row["round"])), None)
        if rec is None:
            clean.append(row)
            output.append(row)
            continue
        a = rec["arm"] + "_"
        data.require(
            rec["run"] not in ids
            and rec["opening"] == row[a + "opening" if field else "opening"]
            and rec["system"] == row[a + "system" if field else "system"]
            and float(rec["started"]) + float(rec["s"]) < float(row[a + "started"]),
            "unmatched recovery",
        )
        ids.add(rec["run"])
        # Remove every outcome and meter field for the replacement. Keep
        # only assignment and policy fields, plus the unaffected partner.
        kept = {k: v for k, v in row.items() if not k.startswith(a)}
        stats = {
            k: rec[k] for k in (*data.COUNTS, "missing", "started", "s", "run", "trace")
        }
        stats.update(
            usd=rec["known_usd"], passed=0, state="transport", elapsed=rec["s"]
        )
        output.append(kept | {a + k: v for k, v in stats.items()})
    data.require(not chosen, "missing recovery pair")
    return output, clean


def incident_report(rows, folder, report, field=False, prefix=False):
    from preflight_interruptions import LEDGER, check

    incidents = data.read_csv(folder / LEDGER)
    check(incidents)
    if prefix:
        tasks = {r["task"] for r in rows}
        incidents = [x for x in incidents if x["task"] in tasks]
    initial, clean = first_pass(rows, incidents, field)
    for r in initial:
        first = r["first"]
        other = "low" if first == "high" else "high"
        data.require(
            float(r[first + "_started"]) < float(r[other + "_started"]),
            "wrong first-start order",
        )
    result = report(initial)
    if not field and not prefix:
        primary = result["paired"]["gain"]
        cost = primary["intervals"]["task_cluster"]["metrics"].get(
            "usd_per_verified_change_pct"
        )
        primary["clears_intervals"] = bool(
            primary["complete_evidence"]
            and primary["lower_quality_pp"] > -3
            and cost
            and not cost["undefined_draws"]
            and cost["interval_95"]
            and cost["interval_95"][1] <= -15
        )
    result["sensitivity"] = dict(
        complete_pairs=report(rows), uninterrupted_pairs=report(clean)
    )
    result["accounting"] = dict(
        starts=2 * len(rows) + len(rows) - len(clean),
        affected_pairs=len(rows) - len(clean),
        unpriced_requests=sum(
            int(r.get(a + "_missing", 0)) for a in ("low", "high") for r in rows
        )
        + sum(int(x["missing"]) for x in incidents if (x["task"] == "units") == field),
        experiment_usd_floor=math.fsum(
            float(r[a + "_usd"]) for a in ("low", "high") for r in rows
        )
        + math.fsum(
            float(x["known_usd"]) for x in incidents if (x["task"] == "units") == field
        ),
        caveat="First-pass costs include only metered requests. Replacements enter only the sensitivity and experiment total.",
    )
    return result


def field(rows, prior, training, draws, folder=None):
    examples = {x["task"]: x for x in prior}
    rounds = sorted({int(x["round"]) for x in rows})
    data.require(
        rounds in ([1], [1, 2], [1, 2, 3])
        and len(rows) == len(rounds) * 30
        and len(examples) == 30,
        "incomplete field panel",
    )
    historical_rows = rows == prior and rounds == [1]
    data.require(
        historical_rows or all("first" in r for r in rows),
        "missing field order or historical mismatch",
    )
    rows = [r.copy() for r in rows]
    for r in rows:
        x = examples[r["task"]]
        data.require(
            all(x[k] == r[k] for k in ("kind", "repo", *data.FEATURE_NAMES)),
            "changed field assignment",
        )
        r["scope_arm"] = "low" if x["kind"] == "localized" else "high"
        if not historical_rows:
            data.require(
                r["first"] in ("low", "high")
                and all(r[a + "_reason"] != "unverified" for a in ("low", "high"))
                and r["low_opening"] == r["high_opening"],
                "unmatched field work",
            )
    check_pairs(rows, predict(training, prior, False))
    if not historical_rows:
        from preflight_rounds import order

        expected = [(n, t, a) for n in rounds for t, a, b in order(n)]
        data.require(
            expected == [(int(r["round"]), r["task"], r["first"]) for r in rows],
            "field schedule drift",
        )
        data.require(folder is not None, "missing interruption ledger")
        return incident_report(
            rows, folder, lambda r: field_summary(r, rounds, draws), True
        )
    return field_summary(rows, rounds, draws)


def field_summary(rows, rounds, draws):
    result = {}
    for label, flag in (("code", False), ("documentation", True)):
        subset = [r for r in rows if (r["repo"] == "docs") == flag]
        result[label] = describe(subset, draws)
        result[label]["scope"] = compare(subset, "scope", draws)
        result[label]["by_round"] = {
            n: {
                p: total(block, p, {r["task"]: 1 for r in block})
                for p in ("high", "low", "scope", "gain", "difficulty")
            }
            for n in rounds
            if (block := [r for r in subset if int(r["round"]) == n])
        }
        if "selection_s" in subset[0]:
            times = [
                r
                | {
                    a + "_s": float(r[a + "_elapsed"]) + float(r["selection_s"])
                    for a in ("low", "high")
                }
                for r in subset
            ]
            result[label]["launcher_inclusive"] = {
                p: compare(times, p, draws) for p in (*RULES, "scope")
            }
    return result


def schedule_check(controls, rows, prefix):
    data.require(
        rows and len(rows) <= len(controls) and (prefix or len(rows) == len(controls)),
        "incomplete panel",
    )
    data.require(
        all(
            (x["task"], x["first"], "1") == (r["task"], r["first"], r["round"])
            for x, r in zip(controls[: len(rows)], rows, strict=True)
        ),
        "schedule drift",
    )
    return [x["task"] for x in controls[len(rows) :]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=data.DATA)
    parser.add_argument("--draws", type=int, default=10000)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--file", type=Path)
    mode.add_argument("--field", type=Path)
    parser.add_argument(
        "--prefix",
        action="store_true",
        help="Allow only a sequential partial --file report with no decision",
    )
    p = parser.parse_args()
    if p.prefix and not p.file:
        parser.error("--prefix requires --file")
    rows, training = historical(p.data)
    if p.field:
        result = field(
            data.read_csv(p.field),
            data.read_csv(p.data / "preflight-prior.csv"),
            training,
            p.draws,
            p.field.parent,
        )
        print(json.dumps(result, allow_nan=False, indent=2))
        return
    if p.file:
        from preflight_export import SCREEN, eligible

        rows = data.read_csv(p.file)
        panel = {
            x["task"]: x for x in data.read_csv(p.data / data.PANEL) if not x["exclude"]
        }
        panel = eligible(data.read_csv(p.file.parent / SCREEN), panel)
        controls = [
            x for x in data.read_csv(p.file.parent / SCREEN) if x["eligible"] == "1"
        ]
        pending = schedule_check(controls, rows, p.prefix)
        data.require(
            all(r["repo"] == panel[r["task"]]["repo"] for r in rows), "repository drift"
        )
        check_pairs(rows, predict(training, [panel[r["task"]] for r in rows]))
        result = incident_report(
            rows, p.file.parent, lambda r: describe(r, p.draws), prefix=p.prefix
        )
        if p.prefix:
            result["scope"] = dict(
                prefix_only=True,
                assigned=len(controls),
                outside_prefix=pending,
                accounting="For the prefix alone. Run preflight_inventory.py to account for every outstanding start.",
            )
    else:
        result = describe(rows, p.draws)
    print(json.dumps(result, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
