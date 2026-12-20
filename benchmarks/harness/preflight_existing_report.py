"""Cross-tabulate unmodified test results and original hidden grades on uninterrupted pairs."""

from collections import Counter, defaultdict
import json
import math
import re

import preflight_data as data
from preflight_existing import original

EXISTING = "preflight-existing.csv"


def tally(panel, rows):
    pairs = {(r["task"], r["arm"]): r for r in rows}
    data.require(
        len(rows) == len(pairs) == 3 * len(panel) > 0, "missing or duplicate test"
    )
    counts = defaultdict(Counter)
    receipts = set()
    elapsed = defaultdict(list)
    for task in panel:
        t = task["task"]
        base = pairs[t, "base"]
        for arm in ("base", "low", "high"):
            r = pairs.pop((t, arm))
            state = r["status"]
            actual = task[arm + "_state"] if arm != "base" else "base"
            data.require(
                actual in ("pass", "fail", "invalid", "base"), "incomplete original"
            )
            counts[arm, actual][state] += 1
            if arm == "low" and actual != "pass" and task["high_state"] == "pass":
                counts["only_high", actual][state] += 1
            skip = (
                "invalid"
                if actual == "invalid"
                else "no_base"
                if arm != "base" and base["status"] != "green"
                else None
            )
            if skip:
                data.require(
                    state == skip
                    and not any(
                        r[k]
                        for k in (
                            "receipt",
                            "seconds",
                            "code",
                            "passed",
                            "failed",
                            "missing",
                        )
                    ),
                    "wrong skip",
                )
                continue
            rc, passed, failed, missing = (
                int(r[k]) for k in ("code", "passed", "failed", "missing")
            )
            s = float(r["seconds"])
            data.require(
                0 < s < math.inf
                and re.fullmatch("[0-9a-f]{64}", r["receipt"])
                and r["receipt"] not in receipts
                and min(passed, failed, missing) >= 0,
                "bad test receipt",
            )
            receipts.add(r["receipt"])
            elapsed[arm].append(s)
            n = int(base["passed"])
            data.require(
                missing == 0 if arm == "base" else n - passed <= missing <= n,
                "impossible baseline overlap",
            )
            data.require(
                (
                    state == "green"
                    and rc == failed == missing == 0
                    and passed >= int(base["passed"]) > 0
                )
                or (state == "red" and rc == 1 and failed > 0)
                or (
                    state == "missing"
                    and arm != "base"
                    and rc == failed == 0
                    and passed > 0
                    and missing > 0
                )
                or (state == "unavailable" and not (rc == 1 and failed)),
                "inconsistent test result",
            )
    return dict(
        pairs=len(panel),
        tests=len(receipts),
        counts={f"{a}_{b}": dict(c) for (a, b), c in counts.items()},
        test_seconds={a: math.fsum(t) for a, t in elapsed.items()},
    )


def references(panel, rows, conflicts):
    grades = {r["task"]: r for r in panel}
    expected = {
        (r["task"], r["arm"]): int(r["failed"])
        for r in rows
        if r["arm"] != "base" and r["status"] == "red"
    }
    refs = {}
    counts = defaultdict(Counter)
    for r in conflicts:
        t, a = r["task"], r["arm"]
        n = expected.pop((t, a), None)
        status = r["reference"]
        failed = int(r["reference_failed"])
        s = float(r["reference_s"])
        info = (status, failed, s, r["receipt"])
        data.require(
            n == int(r["worker_failed"]) > 0
            and r["hidden"] == grades[t][a + "_state"]
            and refs.setdefault(t, info) == info
            and 0 < s < math.inf
            and failed >= 0
            and re.fullmatch("[0-9a-f]{64}", r["receipt"])
            and status in ("green", "red", "missing", "unavailable")
            and (status != "green" or failed == 0)
            and (status != "red" or failed > 0),
            "inconsistent reference",
        )
        shared = r["shared"]
        category = "unknown"
        if shared != "":
            data.require(
                status in ("red", "green") and 0 <= int(shared) <= min(n, failed),
                "bad failure overlap",
            )
            category = "all" if int(shared) == n else "some" if int(shared) else "none"
        counts[r["hidden"]][category] += 1
    data.require(
        not expected and len({v[3] for v in refs.values()}) == len(refs),
        "incomplete reference coverage",
    )
    return dict(
        issues=len(refs),
        status=Counter(v[0] for v in refs.values()),
        seconds=math.fsum(v[2] for v in refs.values()),
        overlap=counts,
    )


def reference_panel(rows, original_refs, repeat_refs, previous, outer_tasks):
    bases = {
        r["task"]: r for r in rows if r["arm"] == "base" and r["status"] == "green"
    }
    by = {r["task"]: r for r in original_refs}
    repeat = {r["task"]: r for r in repeat_refs}
    data.require(
        set(bases) == set(by) == set(repeat)
        and len(original_refs) == len(repeat_refs) == len(bases) > 0,
        "reference panel drift",
    )
    receipts = set()
    for r in original_refs + repeat_refs:
        t = r["task"]
        rc, passed, failed, missing = (
            int(r[k]) for k in ("code", "passed", "failed", "missing")
        )
        base = int(bases[t]["passed"])
        data.require(
            r["base"] == bases[t]["receipt"]
            and r["parser"] == ("outer" if t in outer_tasks else "full")
            and re.fullmatch("[0-9a-f]{64}", r["receipt"])
            and r["receipt"] not in receipts
            and 0 < float(r["seconds"]) < math.inf
            and min(passed, failed, missing) >= 0
            and base - passed <= missing <= base
            and (
                (r["status"] == "red" and rc == 1 and failed > 0)
                or (r["status"] == "green" and rc == failed == missing == 0)
                or (
                    r["status"] in ("missing", "unavailable")
                    and not (rc == 1 and failed)
                )
            ),
            "invalid reference result",
        )
        receipts.add(r["receipt"])
    keys = ("status", "code", "passed", "failed", "missing")
    return dict(
        bases=len(bases),
        primary=Counter(r["status"] for r in original_refs if r["parser"] == "full"),
        outer=Counter(r["status"] for r in original_refs if r["parser"] == "outer"),
        changed_earlier=len(
            {
                r["task"]
                for r in previous
                if (r["reference"], r["reference_failed"])
                != (by[r["task"]]["status"], by[r["task"]]["failed"])
            }
        ),
        changed_repeat=sum(any(by[t][k] != repeat[t][k] for k in keys) for t in by),
        seconds=[
            math.fsum(float(r["seconds"]) for r in group)
            for group in (original_refs, repeat_refs)
        ],
    )


def report():
    panel = original()
    rows = data.read_csv(data.DATA / EXISTING)
    initial = tally(panel, rows)
    conflicts = data.read_csv(data.DATA / "preflight-conflicts.csv")
    reference = references(panel, rows, conflicts)
    changed = data.read_csv(data.DATA / "preflight-outer.csv")
    bases = {
        r["task"]: r["receipt"]
        for r in rows
        if r["arm"] == "base" and r["status"] == "unavailable" and r["code"] == "0"
    }
    data.require(
        len(bases) == 30
        and bases == {r["task"]: r["receipt"] for r in changed if r["arm"] == "base"},
        "wrong outer summary cohort",
    )
    augmented = [r for r in rows if r["task"] not in bases] + changed
    return dict(
        primary=initial,
        reference=reference,
        outer_sensitivity=tally(panel, augmented),
        reference_panel=reference_panel(
            augmented,
            data.read_csv(data.DATA / "preflight-references.csv"),
            data.read_csv(data.DATA / "preflight-references-repeat.csv"),
            conflicts,
            bases,
        ),
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
