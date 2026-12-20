"""Draw the task grid from the audited memory comparison. Needs matplotlib."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from repair_memory_report import (
    ARMS,
    CSV,
    DATA,
    ISSUES,
    META,
    analysis,
    check,
    h,
    load_rows,
    read,
)

INK = "#162b42"
SLATE = "#466579"
MUTED = "#e9eff3"
TEAL = "#006c68"
BLUE = "#255f9e"
AMBER = "#a35714"
LABELS = ["No memory", "Full index", "Shortlist"]


def draw(rows, summary, destination):
    rounds = summary["design"]["repeats"]
    totals = summary["totals"]
    denom = summary["design"]["trials_per_arm"]
    fig, ax = plt.subplots(figsize=(13, 7.3), dpi=135)
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    ax.set(xlim=(0, 1300), ylim=(730, 0))
    ax.axis("off")

    def label(x, y, s, size=11, weight="normal", color=INK, **kwargs):
        ax.text(
            x,
            y,
            s,
            ha=kwargs.pop("ha", "left"),
            va=kwargs.pop("va", "center"),
            fontsize=size,
            color=color,
            weight=weight,
            **kwargs,
        )

    def bar(x, y, w, height, color):
        ax.add_patch(Rectangle((x, y), w, height, color=color, lw=0))

    phase = f"INTERIM   /   {rounds} OF 3 ROUNDS" if rounds < 3 else "3 ROUNDS"
    label(
        51,
        37,
        "COMPACT FREEHAND     /     DEEPSEEK 1214 STANDARD HIGH",
        10,
        "bold",
        SLATE,
    )
    label(1247, 37, phase, 10, "bold", AMBER if rounds < 3 else TEAL, ha="right")
    label(50, 81, "Does project memory help on historical repairs?", 23, "bold")
    label(
        51,
        122,
        f"{len(ISSUES)} Python bugs   ·   {len(rows)} first drafts   ·   Public checks and hidden regression tests",
        12,
        color=SLATE,
    )
    for x, heading in (
        (52, "Selection"),
        (276, "Verified drafts"),
        (720, "USD / fix"),
        (873, "Seconds / fix"),
        (1048, "Bash / draft"),
        (1192, "Notes"),
    ):
        label(x, 170, heading, 10, "bold", SLATE)
    for i, (arm, color) in enumerate(zip(ARMS, (SLATE, BLUE, TEAL))):
        y = 207 + 47 * i
        row = totals[arm]
        n = row["passes"]
        label(52, y, LABELS[i], 12, "bold", color)
        bar(277, y - 9, 300, 18, MUTED)
        bar(277, y - 9, 300 * n / denom, 18, color)
        label(598, y, f"{n} / {denom}", 12, "bold")
        label(
            720,
            y,
            "—" if row["per_fix"] is None else f"${row['per_fix']:.4f}",
            12,
            "bold",
        )
        label(
            874,
            y,
            "—"
            if not n
            else f"{(row['worker_seconds'] + row['selector_seconds']) / n:,.0f}",
            12,
        )
        label(1049, y, f"{row['tools'] / denom:.1f}", 12)
        notes = summary["selection"].get(arm, {}).get("notes", 0)
        label(1192, y, f"{notes / len(ISSUES):.2f}", 12)
    bar(50, 337, 1197, 1, MUTED)
    label(51, 371, "Verified drafts per issue", 14, "bold")
    label(1248, 371, f"0 to {rounds} passes in each cell", 10, color=SLATE, ha="right")
    step = 42.4
    for i, arm in enumerate(ARMS):
        y = 413 + 38 * i
        label(52, y, LABELS[i], 11, "bold")
        for j, task in enumerate(ISSUES):
            x = 232 + step * j
            count = sum(
                r["passed"] for r in rows if r["arm"] == arm and r["task"] == task
            )
            frac = count / rounds
            shade = (
                MUTED
                if not count
                else "#99d6cb"
                if frac < 0.5
                else "#3b968b"
                if frac < 1
                else TEAL
            )
            bar(x, y - 17, step - 3, 34, shade)
            label(
                x + (step - 3) / 2,
                y,
                str(count),
                11,
                "bold",
                "white" if frac >= 0.5 else INK,
                ha="center",
            )
    for j, task in enumerate(ISSUES):
        label(
            253 + step * j,
            519,
            task,
            9,
            color=SLATE,
            ha="right",
            va="top",
            rotation=48,
            rotation_mode="anchor",
        )
    label(
        52,
        649,
        "Cost and seconds per verified fix include failed drafts and one full selector decision per assignment.",
        11,
        color=SLATE,
    )
    label(
        52,
        676,
        "Bash counts cover the worker. Notes are mean excerpts per issue. Costs are estimates from reported token usage.",
        11,
        color=SLATE,
    )
    label(
        52,
        704,
        "A dash indicates missing prices or no verified fixes. The same 24 issues appear in each round.",
        10,
        color=SLATE,
    )
    fig.savefig(destination, facecolor="white")
    plt.close(fig)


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
    draw(rows, analysis(rows, meta), args.data / "repair-memory.png")
