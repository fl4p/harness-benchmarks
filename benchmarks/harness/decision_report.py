"""Audit and analyze the three system-instruction effects on paired repairs."""

import argparse
from math import isfinite
from pathlib import Path
import time

import numpy as np

import decision_run as exp
import history_fixtures as h
from paired_export import check
from paired_stats import DATA, sign_test, write_csv
import prompt_report
import run
import trial_consistency as paired

NAMES = ("omit_context", "edit", "group")
MEASURES = (
    "passed",
    "usd",
    "wall_s",
    "requests",
    "tools",
    "output",
    "reasoning",
    "first_input",
    "uncached",
    "first_s",
    "api_s",
    "tool_s",
    "multi_open",
    "before_turns",
    "before_tools",
    "first_edit_turns",
    "first_edit_smoke",
    "later_edit_turns",
    "after_turns",
    "edit_calls",
    "failed_edit_calls",
)


def verify(m, data):
    prompt_report.design(m, exp)
    refs = [
        run.read(data / f"adapted-{label}-manifest.json")
        for label in ("original", "new")
    ]
    check(
        m["calibration"] == refs[0]["calibration"] + refs[1]["calibration"],
        "case changes",
    )
    check(
        m["prompts"] == {k: v for ref in refs for k, v in ref["prompts"].items()},
        "prompt changes",
    )
    check(
        m["factors"] == [exp.SCREEN, exp.EDIT, exp.GROUP]
        and exp.SCREEN == "transcript",
        "instruction drift",
    )
    check(
        m["system"]
        == {
            key: h.digest(value.encode())
            for key, value in exp.templates(exp.trial.batch.stock()).items()
        },
        "unexpected system messages",
    )
    for ref in refs:
        check(
            all(m[k] == ref[k] for k in ("runtime", "model", "effort", "memory_hash"))
            and m["system"]["000"] == ref["system"]["base"]
            and set(m["schema"].values()) == {ref["schema"]["base"]},
            "baseline drift",
        )


def holm(values):
    """Keep unknown tests in the family without fabricating a p-value."""
    out = [None] * len(values)
    maximum = 0
    for rank, (p, i) in enumerate(
        sorted((p, i) for i, p in enumerate(values) if p is not None)
    ):
        check(isfinite(p) and 0 <= p <= 1, "bad p-value")
        maximum = max(maximum, min(1.0, p * (len(values) - rank)))
        out[i] = maximum
    return out


def matches(rows, index, clean=False):
    """Pair rows differing in only the chosen bit within the same issue."""
    pairs = {}
    for r in rows:
        bits = r["arm"]
        other = bits[:index] + bits[index + 1 :]
        key = (r["task"], other)
        p = pairs.setdefault(key, {})
        check(bits[index] not in p, "duplicate arm")
        p[bits[index]] = dict(r, repeat=other)
    check(
        set(pairs) == {(t, b) for t in exp.ISSUES for b in ("00", "01", "10", "11")}
        and all(set(p) == {"0", "1"} for p in pairs.values()),
        "missing match",
    )
    selected = [
        p
        for p in pairs.values()
        if not clean or not any(int(r["missing"]) for r in p.values())
    ]
    check(selected, "no metered pairs")
    return [[p[bit] for p in selected] for bit in "01"]


def summary(rows):
    n = sum(r["passed"] for r in rows)
    usd = sum(float(r["usd"]) for r in rows)
    seconds = sum(float(r["wall_s"]) for r in rows)
    return dict(
        drafts=len(rows),
        passes=n,
        missing=sum(int(r["missing"]) for r in rows),
        usd_per_pass=usd / n if n else None,
        seconds_per_pass=seconds / n if n else None,
        batched_fraction=sum(int(r["batched"]) for r in rows)
        / sum(int(r["turns"]) for r in rows),
        **{"mean_" + k: sum(float(r[k]) for r in rows) / len(rows) for k in MEASURES},
    )


def contrasts(groups):
    tasks = sorted({r["task"] for r in groups[0]})
    weights = np.random.default_rng(9133).integers(0, len(tasks), (10000, len(tasks)))
    for k in MEASURES:
        totals = np.array(
            [
                [sum(float(r[k]) for r in rows if r["task"] == task) for task in tasks]
                for rows in groups
            ]
        )
        sizes = np.array([sum(r["task"] == task for r in groups[0]) for task in tasks])
        delta = totals[1] - totals[0]
        boot = delta[weights].sum(axis=1) / sizes[weights].sum(axis=1)
        lo, hi = np.percentile(boot, [2.5, 97.5])
        npos, nneg = (int((delta > 0).sum()), int((delta < 0).sum()))
        yield dict(
            metric=k,
            delta=delta.sum() / sizes.sum(),
            low=lo,
            high=hi,
            positive=npos,
            negative=nneg,
            sign_p=sign_test(npos, nneg),
        )


def analyze(data, reference):
    verify(run.read(data / "decision-manifest.json"), reference)
    rows = prompt_report.load(data, exp, "decision")
    for r in rows:
        r["multi_open"] = int(int(r["opening"]) > 1)
        check(
            all(isfinite(float(r[k])) and float(r[k]) >= 0 for k in MEASURES),
            "invalid metric",
        )
    summaries = []
    effects = []
    ratios = []
    for arm in exp.ARMS:
        group = [r for r in rows if r["arm"] == arm]
        summaries.append(dict(sample="all", factor="cell", arm=arm, **summary(group)))
    samples = ["all"] + (["complete"] if any(int(r["missing"]) for r in rows) else [])
    for sample in samples:
        primary = []
        for i, name in enumerate(NAMES):
            groups = matches(rows, i, sample == "complete")
            label = dict(sample=sample, factor=name)
            for side, g in zip(("off", "on"), groups, strict=True):
                summaries.append(dict(**label, arm=side, **summary(g)))
            effects.extend(dict(**label, **row) for row in contrasts(groups))
            for row in paired.stats(groups):
                # The matched levels here are four settings, not three repetitions.
                ratios.append(
                    dict(
                        **label,
                        **{
                            k: v
                            for k, v in row.items()
                            if not k.startswith("lower_all_three")
                        },
                    )
                )
                if row["metric"] == "usd":
                    primary.append(ratios[-1])
        for rec, adjusted in zip(
            primary, holm([r["swap_p"] for r in primary]), strict=True
        ):
            rec["holm_p"] = adjusted
    write_csv(data / "decision-summary.csv", summaries)
    write_csv(data / "decision-effects.csv", effects)
    write_csv(data / "decision-ratios.csv", ratios)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--audit", type=Path)
    modes.add_argument(
        "--preflight",
        type=Path,
        help="check the mock design against both reference runs",
    )
    args = parser.parse_args()
    if args.preflight:
        verify(run.read(args.preflight / "manifest.json"), args.data)
        print("Matched the reference fixtures, prompts, tools, memory and runtime")
        return
    dest = args.data
    if args.audit:
        dest = args.audit.resolve()
        verify(run.read(dest / "manifest.json"), args.data)
        prompt_report.export(dest, exp, "decision")
    start = time.monotonic()
    analyze(dest, args.data)
    print("Analyzed in", round(time.monotonic() - start, 1), "seconds")


if __name__ == "__main__":
    with exp.combined():
        main()
