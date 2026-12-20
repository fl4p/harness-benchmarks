"""Show which turns account for differences in two independent paired samples."""

import csv
from paired_stats import DATA
from schema_report import load
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot():
    with (DATA / "transcript-analysis.csv").open() as f:
        previous = list(csv.DictReader(f))
    current = load(DATA)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.3))
    ink = "#172f44"
    muted = "#506979"
    fig.subplots_adjust(left=0.16, right=0.963, bottom=0.22, top=0.69, wspace=0.16)
    fig.text(
        0.037,
        0.89,
        "Where the extra model requests went",
        size=21,
        weight="bold",
        color=ink,
    )
    fig.text(
        0.037,
        0.815,
        "Differences across 72 matched drafts in each experiment   •   DeepSeek 1214 Standard high",
        size=12,
        color=muted,
    )
    labels = [
        "Before first edit",
        "First edit",
        "Later edits",
        "Other follow-up tools",
        "Final reply",
    ]
    fields = ["before", "first_edit", "later_edit", "after", "answer"]
    for ax, rows, key, first, second, title in [
        (axes[0], previous, "client", "freehand", "pi", "FreeHand minus Pi"),
        (
            axes[1],
            current,
            "arm",
            "lean",
            "base",
            "Without descriptions minus stock FreeHand",
        ),
    ]:

        def totals(cohort):
            group = [r for r in rows if r[key] == cohort]
            assert len(group) == 72 and all(
                int(r["first_edit_turns"]) == 1 for r in group
            )
            return [sum(int(r[field + "_turns"]) for r in group) for field in fields]

        values = [a - b for a, b in zip(totals(first), totals(second))]
        ax.set_title(title, loc="left", color=ink, weight="bold", size=12.2, pad=14)
        ax.axvline(0, color="#aec2cc", lw=1)
        ax.set_xlim(-122, 309)
        ax.set_ylim(4.5, -0.5)
        ax.set_yticks(range(5), labels if ax is axes[0] else [""] * 5)
        ax.set_xticks([-100, 0, 100, 200])
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=8, colors=muted)
        for i, v in enumerate(values):
            color = "#286290" if v > 0 else "#008073" if v < 0 else muted
            ax.barh(i, v, height=0.48, color=color)
            ax.text(
                v + (7 if v >= 0 else -7),
                i,
                f"{v:+d}" if v else "0",
                ha="left" if v >= 0 else "right",
                va="center",
                color=color,
                weight="bold",
            )
    fig.text(
        0.037,
        0.055,
        "A positive value means more completed requests. Edit attempts are inferred from Bash commands. Interrupted streams are excluded.",
        color=muted,
        size=10,
    )
    fig.savefig(DATA / "schema-phases.png", dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    plot()
