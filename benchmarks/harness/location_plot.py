"""Draw the paired cost and time changes from the location panel."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

import location_report as report

INK = "#142e43"
DIM = "#486274"
COLORS = {"paths": "#007c76", "lines": "#8848a0"}


def draw(summary):
    fig = plt.figure(figsize=(11.4, 5.25), facecolor="white")
    fig.text(
        0.04,
        0.915,
        "Did a source search pay for itself?",
        fontsize=20,
        color=INK,
        weight="bold",
    )
    fig.text(
        0.04,
        0.85,
        "FreeHand compact-both  /  DeepSeek 1214 Standard  /  52 paired repairs at each effort",
        fontsize=11,
        color=DIM,
    )
    pairs = [("high", "paths"), ("high", "lines"), ("low", "paths"), ("low", "lines")]
    for col, (label, key) in enumerate(
        (
            ("Model cost per verified repair", "usd_per_pass"),
            ("Seconds per verified repair", "seconds_per_pass"),
        )
    ):
        ax = fig.add_axes([0.21 + 0.405 * col, 0.24, 0.335, 0.45])
        ax.set_title(label, fontsize=12, weight="bold", loc="left", pad=16, color=INK)
        ax.axvline(0, color=INK, lw=1.1)
        ax.set_xlim(-26, 61)
        ax.set_xticks([-20, 0, 20, 40, 60])
        ax.xaxis.set_major_formatter(
            FuncFormatter(lambda n, _: f"{n:.0f}%" if n <= 0 else f"+{n:.0f}%")
        )
        ax.set_ylim(-0.5, 3.8)
        ax.set_yticks([])
        ax.grid(axis="x", color="#e4eaef")
        ax.tick_params(length=0, colors=DIM, pad=7)
        ax.spines[:].set_visible(False)
        ax.axhline(1.65, color="#e4eaef")
        for (effort, arm), y in zip(pairs, [3.32, 2.38, 0.92, 0]):
            if col == 0:
                ax.text(
                    -0.06,
                    y,
                    effort.capitalize()
                    + "   /   "
                    + ("Paths" if arm == "paths" else "Lines"),
                    transform=ax.get_yaxis_transform(),
                    ha="right",
                    va="center",
                    color=INK,
                    fontsize=11,
                )
            r = summary[effort]["contrasts"]["stock_" + arm]["ratios"][key]
            lo, hi = [100 * (n - 1) for n in r["ci"]]
            value = 100 * (r["ratio"] - 1)
            c = COLORS[arm]
            ax.plot([lo, hi], [y, y], color=c, lw=2.3, solid_capstyle="round")
            ax.scatter([value], [y], s=83, color=c, edgecolor="white", zorder=4)
            ax.text(
                value,
                y + 0.19,
                f"{value:+.1f}%",
                color=c,
                weight="bold",
                fontsize=10,
                ha="center",
            )
    fig.text(
        0.04,
        0.09,
        "Change from stock at the same effort. Lower is better. Bars show paired 95% bootstrap intervals.",
        fontsize=10,
        color=INK,
    )
    fig.text(
        0.04,
        0.045,
        "Time includes search in an available checkout. Lines adds source excerpts to the same file and line suggestions.",
        fontsize=9.5,
        color=DIM,
    )
    return fig


if __name__ == "__main__":
    draw(report.summary(*report.load(report.DATA))).savefig(
        report.DATA.with_suffix(".png"), dpi=170
    )
