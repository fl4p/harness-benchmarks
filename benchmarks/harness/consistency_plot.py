"""Plot the three raw repetitions and issue-level intervals for each comparison."""

import argparse
import csv
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MaxNLocator
from paired_stats import DATA


def read(data, name):
    with (data / f"repair-{name}.csv").open() as f:
        return [r for r in csv.DictReader(f) if r["sample"] == "all"]


def plot(data):
    reps = read(data, "repetitions")
    summary = read(data, "consistency")
    labels = {
        "draft": "FreeHand vs Pi · draft",
        "final": "FreeHand vs Pi · reviewed",
        "batch": "Batching instruction",
        "schema": "No Bash descriptions",
        "system": "Pi system prompt",
    }
    order = [s for s in labels if any(r["study"] == s for r in reps)]
    ink, sub, teal, light = "#122f41", "#4b6376", "#006f6a", "#dce6ec"
    colors = ["#9e4a0b", "#3962b3", "#8051a8"]
    fig, axes = plt.subplots(1, 2, figsize=(14, 7.2))
    fig.subplots_adjust(left=0.244, right=0.974, bottom=0.18, top=0.706, wspace=0.115)
    fig.text(
        0.037,
        0.912,
        "How much did the results vary across repetitions?",
        fontsize=20,
        color=ink,
        weight="bold",
    )
    fig.text(
        0.037,
        0.857,
        "DeepSeek 1214 Standard high   /   24 Python issues per repetition   /   Lower values favor the named variant.",
        size=12,
        color=sub,
    )
    for i, c in enumerate(colors):
        fig.text(
            0.037 + 0.112 * i,
            0.796,
            "●  Round " + str(i + 1),
            color=c,
            weight="bold",
            size=11,
        )
    fig.text(
        0.389,
        0.796,
        "━◆━  Combined change and 95% interval by issue",
        color=teal,
        weight="bold",
        size=11,
    )
    for ax, metric, field, title in zip(
        axes,
        ["usd", "time"],
        ["usd", "s"],
        ["Estimated cost per verified fix", "Seconds per verified fix"],
    ):
        ax.set_title(title, loc="left", weight="bold", color=ink, size=13, pad=12)
        ax.axvline(0, color="#93a6b0", lw=1.5)
        ax.set_ylim(len(order) - 0.5, -0.5)
        ax.set_yticks(
            range(len(order)),
            [labels[s] for s in order] if ax is axes[0] else [""] * len(order),
        )
        ax.tick_params(length=0, pad=8, colors=ink, labelsize=11)
        ax.spines[:].set_visible(False)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 5, 10]))
        ax.xaxis.set_major_formatter(
            FuncFormatter(lambda x, _: f"{x:+.0%}" if x else "0%")
        )
        ax.grid(axis="x", color=light, lw=0.6)
        ax.set_axisbelow(True)
        for i, s in enumerate(order):
            row = next(r for r in summary if r["study"] == s and r["metric"] == metric)
            lo, mid, hi = (float(row[k]) - 1 for k in ("low", "ratio", "high"))
            ax.plot(
                [lo, hi], [i + 0.18] * 2, color=teal, lw=2.2, solid_capstyle="round"
            )
            ax.plot(mid, i + 0.18, "D", color=teal, ms=6)
            for k, c in enumerate(colors):
                r = next(
                    r for r in reps if r["study"] == s and r["repeat"] == str(k + 1)
                )
                val = (
                    float(r["right_" + field + "_per_pass"])
                    / float(r["left_" + field + "_per_pass"])
                    - 1
                )
                ax.plot(
                    val, i - 0.24 + k * 0.115, "o", color=c, ms=7, mec="white", mew=0.7
                )
            if i > 0:
                ax.axhline(
                    i - 0.5,
                    lw=1.3 if i == 2 else 0.6,
                    color="#a4b9c5" if i == 2 else light,
                )
    xmin = min(-0.3, *(ax.get_xlim()[0] for ax in axes))
    xmax = max(0.75, *(ax.get_xlim()[1] for ax in axes))
    for ax in axes:
        ax.set_xlim(xmin, xmax)
    fig.text(
        0.037,
        0.081,
        "The first two rows compare FreeHand with Pi. Remaining rows compare each change with its own paired FreeHand baseline.",
        color=ink,
        size=11,
    )
    fig.text(
        0.037,
        0.038,
        "Costs use reported tokens. Some retried streams lacked usage. Intervals resample whole issues and include all three repetitions.",
        color=sub,
        size=10,
    )
    fig.savefig(data / "repair-consistency.png", dpi=135, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    plot(parser.parse_args().data)
