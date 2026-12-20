"""Draw the historical coverage and the paired live header test."""

import json
from matplotlib.ticker import MaxNLocator, FuncFormatter

from affinity_history import DATA, PANELS, report
from affinity_report import load
from bundle_plot import INK, LESS, MORE, MUTED, RULE, plt


def draw(path, out, n=32):
    history = json.loads((DATA / "affinity-history.json").read_text())
    for name, row in report()["panels"].items():
        if not row.items() <= history["panels"][name].items():
            raise ValueError("history differs from source panels")
    pairs = load(path, n, 18122026)
    fig = plt.figure(figsize=(12, 7.6))

    def title(y, label, sz=14):
        fig.text(0.035, y, label, fontsize=sz, color=INK, weight="bold")

    def note(y, label):
        fig.text(0.035, y, label, fontsize=10, color=MUTED)

    title(0.946, "How much of the previous input did FreeHand reuse?", 18)
    note(
        0.907,
        "DeepSeek 1214 Standard    /    656 repair attempts    /    12,480 follow-up requests    /    Panels in run order",
    )
    ax = fig.add_axes([0.03, 0.582, 0.94, 0.299])
    ax.set(xlim=(0, 110), ylim=(-0.6, 5.6))
    ax.axis("off")

    def label(x, y, s, c=INK, align="left", weight="normal"):
        ax.text(x, y, s, ha=align, va="center", color=c, weight=weight, fontsize=10)

    colors = [LESS, "#7796ba", MORE]
    for x, s, c in zip([77, 93, 108], ["Within 130", "Partial", "Zero credit"], colors):
        label(x, 5, s, c, "right", "bold")
    label(0.6, 5, "Repair study", weight="bold")
    label(20, 5, "Share of follow-up requests", weight="bold")
    for j, key in enumerate(PANELS):
        row = history["panels"][key]
        y = 4 - j
        label(
            0.6,
            y,
            [
                "Focus · high",
                "Focus · low",
                "Grouping · high",
                "Grouping · low",
                "Repeat · low",
            ][j],
        )
        total = row["followups"]
        near = row["patterns"]["near"]
        zero = row["zeros"]
        x = 20
        for count, c, pos in zip(
            [near, total - near - zero, zero], colors, [77, 93, 108]
        ):
            w = 44 * count / total
            ax.barh(y, w, left=x, height=0.53, color=c)
            x += w
            label(pos, y, f"{100 * count / total:.1f}%", c, "right", "bold")
    note(
        0.548,
        "Within 130 means cached tokens fell at most 130 short of the preceding input. Partial means a larger shortfall with some credit.",
    )
    title(0.482, "Does sending a session ID lower uncached input?")
    note(
        0.443,
        "Synthetic six-turn conversations    /    Each bar shows uncached tokens with affinity minus uncached tokens without it.",
    )
    ax = fig.add_axes([0.105, 0.121, 0.855, 0.279])
    diffs = [p["affinity"]["uncached"] - p["plain"]["uncached"] for _, p in pairs]
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=RULE)
    ax.bar(
        range(1, n + 1),
        diffs,
        color=[MORE if x > 0 else LESS for x in diffs],
        width=0.73,
    )
    ax.axhline(0, color=INK, lw=0.9)
    ax.set_xlim(0.2, n + 0.8)
    ax.set_xticks([1, *range(4, n + 1, 4)])
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:+,.0f}" if x else "0"))
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6, colors=MUTED)
    fig.text(
        0.035,
        0.035,
        "Fewer tokens with affinity",
        color=LESS,
        fontsize=10,
        weight="bold",
    )
    fig.text(
        0.34, 0.035, "More tokens with affinity", color=MORE, fontsize=10, weight="bold"
    )
    fig.text(
        0.96, 0.035, "Pair number in launch order", color=MUTED, ha="right", fontsize=10
    )
    fig.savefig(out, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    draw(DATA / "affinity.csv", DATA / "affinity.png")
