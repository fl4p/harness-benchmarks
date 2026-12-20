"""Write a local results page for a fully graded round or the full repair comparison."""

import argparse
from pathlib import Path

from repair_memory_report import (
    ARMS,
    CSV,
    DATA,
    META,
    analysis,
    check,
    h,
    load_rows,
    read,
)

LABELS = dict(none="No memory", parent="Full index", hybrid="Shortlist")


def money(x):
    return "—" if x is None else f"${x:.5f}"


def change(value):
    return "—" if value is None else f"{value:+.1%}"


def interval(bounds):
    return "—" if bounds is None else " to ".join(change(v) for v in bounds)


def results_page(rows, result):
    rounds = result["design"]["repeats"]
    title = (
        f"Interim results through round {rounds} of 3"
        if rounds < 3
        else "Results across all three rounds"
    )
    lines = [
        "# " + title,
        "",
        "[Study design, limitations and revision check](../harness-repair-memory.md) · [Graded drafts](repair-memory.csv) · [Fixture and selection records](repair-memory-manifest.json)",
        "",
        f"{len(rows)} first drafts on 24 historical bugs with 101 hidden regression tests. Each bug has {rounds} {'attempt' if rounds == 1 else 'attempts'} per arm.",
        "",
    ]
    if rounds < 3:
        lines.extend(
            [
                "This is a checkpoint. Only completed, balanced rounds enter these tables. The planned study has 216 drafts.",
                "",
            ]
        )
    lines.extend(
        [
            "![Verified repairs, estimated cost and issue grid](repair-memory.png)",
            "",
            "## Estimated cost per verified repair",
            "",
            "| Method | Passed | Unique bugs fixed at least once | Worker only | With selection | Seconds per fix |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for arm in ARMS:
        a = result["arms"][arm]
        seconds = "—" if a["seconds_per_fix"] is None else f"{a['seconds_per_fix']:.1f}"
        lines.append(
            f"| {LABELS[arm]} | {a['successes']}/{a['n']} | {result['totals'][arm]['verified_issues']}/24 | {money(a['worker_cost_per_verified_fix'])} | {money(a['cost_per_verified_fix'])} | {seconds} |"
        )
    lines.extend(
        [
            "",
            "Costs include failed drafts and one full selector charge per assignment. Time includes the worker and any selector. Dashes indicate missing prices or no passes.",
            "",
            "## Paired comparisons",
            "",
            "| Change | Cost per fix | 95% issue interval | Holm p | Pass rate change | New passes / lost passes |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for c in result["contrasts"].values():
        cost = c["cost_per_verified_fix"]
        diff = c["pass_rate"]
        discordant = diff["discordant"]
        p = "—" if cost["p_holm"] is None else f"{cost['p_holm']:.3f}"
        lines.append(
            f"| {LABELS[c['left']]} → {LABELS[c['right']]} | {change(cost['ratio_minus_1'])} | {interval(cost['ci95'])} | {p} | {100 * diff['difference']:+.1f} pp | {discordant['right_pass_left_fail']} / {discordant['left_pass_right_fail']} |"
        )
    lines.extend(
        [
            "",
            "Negative cost changes favor the second method. Intervals resample whole issues. The three cost tests use Holm correction. Pass rate changes are percentage points.",
            "",
        ]
    )
    if result["unpriced_issues"]:
        lines.append(
            "At least one price is missing for "
            + ", ".join(result["unpriced_issues"])
            + "."
        )
        if "complete_meter" in result:
            cm = result["complete_meter"]
            lines.append(
                f"Sensitivity on {cm['design']['issues']} fully metered issues gives "
                + ", ".join(
                    f"{LABELS[a]} {money(cm['arms'][a]['cost_per_verified_fix'])}"
                    for a in ARMS
                )
                + " per verified repair."
            )
    else:
        lines.append(
            "All drafts and selector decisions have complete price data. The matched complete-meter analysis includes every issue."
        )
    lines.extend(
        [
            "",
            "## Worker activity per draft",
            "",
            "| Method | Input | Cached subset | Output | Reasoning subset | Model requests | Bash calls | Seconds |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for arm in ARMS:
        totals = result["totals"][arm]
        values = [
            "—"
            if totals[k] is None
            else format(totals[k] / totals["n"], ",.0f" if i < 4 else ".1f")
            for i, k in enumerate(
                (
                    "input",
                    "cached",
                    "output",
                    "reasoning",
                    "requests",
                    "tools",
                    "worker_seconds",
                )
            )
        ]
        lines.append("| " + LABELS[arm] + " | " + " | ".join(values) + " |")
    lines.extend(
        [
            "",
            "## What drives the cost per draft",
            "",
            "The table uses all attempts, including failures. Uncached input costs 50 times as much per token as cached input at the modeled rates.",
            "",
            "| Method | Uncached tokens | Worker USD | Selection USD | Total USD |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for arm in ARMS:
        t = result["totals"][arm]
        uncached = (
            "—"
            if None in (t["input"], t["cached"])
            else f"{(t['input'] - t['cached']) / t['n']:,.0f}"
        )
        costs = [
            money(None if t[k] is None else t[k] / t["n"])
            for k in ("worker_usd", "selector_usd", "usd")
        ]
        lines.append("| " + " | ".join([LABELS[arm], uncached, *costs]) + " |")
    counts = {
        task: sum(row["passed"] for row in rows if row["task"] == task)
        for task in {row["task"] for row in rows}
    }
    n_all = sum(c == rounds * len(ARMS) for c in counts.values())
    never = sorted(k for k, c in counts.items() if not c)
    lines.extend(
        [
            "",
            "## Consistency",
            "",
            f"All drafts passed on {n_all} issues. Results varied on {len(counts) - n_all - len(never)}. No draft passed on {len(never)}"
            + (" (" + ", ".join(never) + ")." if never else "."),
            "",
            "Each cell shows passes and estimated USD per verified repair, including selection. The last two rows compare issues where the two selectors supplied identical or different text. These groups are descriptive.",
            "",
            "| Sample | No memory | Full index | Shortlist |",
            "|---|---:|---:|---:|",
        ]
    )
    groups = [(f"Round {i}", summary) for i, summary in result["rounds"].items()]
    groups.extend(
        [
            ("Identical excerpts", result["same"]),
            ("Different excerpts", result["different"]),
        ]
    )
    for name, group in groups:
        cells = [
            f"{group[a]['passes']}/{group[a]['n']} · {money(group[a]['per_fix'])}"
            for a in ARMS
        ]
        lines.append("| " + name + " | " + " | ".join(cells) + " |")
    overlap = result["overlap"]
    lines.extend(
        [
            "",
            "## Where selection diverged",
            "",
            f"Of {result['selection']['parent']['notes']} full-index picks, both selectors chose {overlap['shared']}. "
            f"The shortlist omitted {overlap['outside_shortlist']} before the model decided. "
            f"The model skipped {overlap['skipped']} others it could see and added {overlap['new']} different picks. "
            "These counts measure agreement. Neither selector had an answer key.",
        ]
    )
    if overlap["omissions"]:
        lines.extend(
            [
                "",
                "Full-index picks outside the top five",
                "",
                "| Issue | Note ID |",
                "|---|---|",
            ]
        )
        for task, ids in sorted(overlap["omissions"].items()):
            lines.append(f"| {task} | {', '.join(ids)} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    meta = read(args.data / META)
    check(
        h.digest((args.data / CSV).read_bytes()) == meta["csv_sha256"],
        "CSV digest changed",
    )
    rows = load_rows(args.data / CSV)
    (args.data / "repair-memory-results.md").write_text(
        results_page(rows, analysis(rows, meta))
    )
