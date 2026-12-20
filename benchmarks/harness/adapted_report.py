"""Replay stock vs adapted FreeHand drafts and compare the two issue sets."""

import argparse
from contextlib import nullcontext
from pathlib import Path

import adapted_holdout
import adapted_run as exp
import history_fixtures as h
from paired_export import check
from paired_stats import DATA, write_csv
import prompt_report
import run
import trial_consistency


def verify(m, reference, fresh):
    prompt_report.design(m, exp)
    check(
        all(m[k] == reference[k] for k in ("runtime", "model", "effort", "memory_hash"))
        and m["system"]["base"] == reference["system"]["base"]
        and m["system"]["adapted"] == h.digest(exp.ADAPTED.encode())
        and set(m["schema"].values()) == {reference["schema"]["base"]},
        "prompt, tools, runtime or memory changed",
    )
    check(m["jobs"] == (8 if fresh else 24), "concurrency")
    if fresh:
        old = {r["fix"] for r in reference["calibration"]}
        check(
            not old.intersection(r["fix"] for r in m["calibration"])
            and not set(m["issues"]).intersection(reference["issues"])
            and [r["name"] for r in m["calibration"]] == list(adapted_holdout.ISSUES)
            and all(
                c["fix"].startswith(rev)
                for c, (_, rev, _) in zip(
                    m["calibration"], adapted_holdout.CASES, strict=True
                )
            ),
            "unexpected holdout cases",
        )
    else:
        check(
            all(m[k] == reference[k] for k in ("calibration", "prompts", "issues")),
            "original tasks changed",
        )


def run_set(data, reference, fresh, audit=False):
    stem = "adapted-new" if fresh else "adapted-original"
    with adapted_holdout.holdout() if fresh else nullcontext():
        if audit:
            verify(run.read(data / "manifest.json"), reference, fresh)
            prompt_report.export(data, exp, stem)
        m = run.read(data / f"{stem}-manifest.json")
        verify(m, reference, fresh)
        rows = prompt_report.load(data, exp, stem)
        prompt_report.summarize(data, rows, exp.ARMS, stem)
    return [dict(r, pair=f"{stem}-{r['pair']}") for r in rows]


def analyze(data):
    reference = run.read(data / "pi-system-manifest.json")
    original = run_set(data, reference, False)
    fresh = run_set(data, reference, True)
    combined = original + fresh
    prompt_report.summarize(data, combined, exp.ARMS, "adapted-combined")
    totals, tests = [], []
    for label, rows in (("original", original), ("new", fresh), ("combined", combined)):
        trial_consistency.analyze(label, exp.ARMS, rows, totals, tests)
    write_csv(data / "adapted-repetitions.csv", totals)
    write_csv(data / "adapted-consistency.csv", tests)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--holdout", action="store_true")
    args = parser.parse_args()
    if args.audit:
        reference = run.read(args.data / "pi-system-manifest.json")
        run_set(args.audit.resolve(), reference, args.holdout, audit=True)
    elif args.holdout:
        parser.error("--holdout requires --audit")
    else:
        analyze(args.data)


if __name__ == "__main__":
    main()
