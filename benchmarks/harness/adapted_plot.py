"""Pair verified outcomes with cost and time changes on individual issues."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, MaxNLocator

import adapted_holdout
import adapted_run
from paired_export import check
from paired_stats import DATA
import prompt_report


def group(rows):
    results = []
    for task in sorted({r["task"] for r in rows}):
        sides = [
            [r for r in rows if r["task"] == task and r["arm"] == a]
            for a in adapted_run.ARMS
        ]
        check(all(len(g) == 3 for g in sides), "incomplete task")
        passes = [sum(r["passed"] for r in g) for g in sides]
        changes = []
        for key in ("usd", "wall_s"):
            base, adapted = [sum(float(r[key]) for r in g) for g in sides]
            changes.append(adapted / base - 1)
        results.append((task, *passes, *changes))
    return sorted(results, key=lambda row: row[3])


def plot(data):
    orig = group(prompt_report.load(data, adapted_run, "adapted-original"))
    with adapted_holdout.holdout():
        fresh = group(prompt_report.load(data, adapted_run, "adapted-new"))
    ink, sub, good, bad = "#102f42", "#4b6477", "#007570", "#a13e0c"
    fig, axes = plt.subplots(1, 2, figsize=(12, 13))
    fig.subplots_adjust(left=0.35, right=0.96, top=0.858, bottom=0.087, wspace=0.10)
    fig.text(
        0.04,
        0.946,
        "How the shorter FreeHand prompt performed by issue",
        size=19,
        weight="bold",
        color=ink,
    )
    fig.text(
        0.04,
        0.913,
        "DeepSeek 1214 Standard high   /   Three paired attempts per issue   /   Changes relative to stock FreeHand",
        size=11,
        color=sub,
    )
    fig.text(0.04, 0.872, "Issue", weight="bold", color=ink, size=11)
    for x, label in [(0.214, "Stock"), (0.292, "Adapted")]:
        fig.text(x, 0.872, label, ha="center", weight="bold", color=ink, size=11)
    lo = min(-0.3, min(min(r[3:]) for r in orig + fresh)) - 0.08
    hi = max(0.25, max(max(r[3:]) for r in orig + fresh)) + 0.08
    for j, (ax, title) in enumerate(zip(axes, ("Estimated spend", "Worker seconds"))):
        ax.set_xlim(lo, hi)
        ax.set_ylim(len(orig + fresh) + 2 - 0.4, -0.54)
        ax.set_yticks([])
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=8, colors=sub)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 5, 10]))
        ax.xaxis.set_major_formatter(PercentFormatter(1, 0))
        ax.set_title(title, loc="center", color=ink, weight="bold", size=11, pad=13)
        ax.grid(axis="x", color="#e2eaf0", linewidth=0.7)
        ax.axvline(0, color="#8097a4", lw=1)
        ax.set_axisbelow(True)
        for y, row in enumerate([None, *orig, None, *fresh]):
            yf = fig.transFigure.inverted().transform(ax.transData.transform((0, y)))[1]
            if row is None:
                ax.axhspan(y - 0.47, y + 0.47, color="#e6eff4", zorder=4)
                if j == 0:
                    fig.text(
                        0.04,
                        yf,
                        "Original 24 issues" if y == 0 else "Eight new issues",
                        color=ink,
                        weight="bold",
                        size=11,
                        va="center",
                    )
                continue
            name, a, b, usd, secs = row
            if j == 0:
                fig.text(0.04, yf, name, size=10, color=ink, va="center")
                for x, n in [(0.214, a), (0.292, b)]:
                    changed = x > 0.25 and a != b
                    fig.text(
                        x,
                        yf,
                        f"{n}/3",
                        ha="center",
                        va="center",
                        size=10,
                        color=(good if b > a else bad) if changed else sub,
                        weight="bold" if changed else "normal",
                    )
            value = (usd, secs)[j]
            color = good if value < 0 else bad
            ax.barh(y, value, height=0.48, color=color)
            ax.text(
                value + (0.012 if value >= 0 else -0.012),
                y,
                f"{value:+.0%}" if abs(value) >= 0.005 else "~0%",
                va="center",
                ha="left" if value >= 0 else "right",
                size=8.5,
                color=color,
            )
    fig.text(
        0.04,
        0.035,
        "Counts show verified fixes. Bars include failed attempts. Lower values favor the adapted prompt. Some retries lacked usage.",
        size=10,
        color=sub,
    )
    fig.savefig(data / "adapted.png", dpi=140, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    plot(parser.parse_args().data)
