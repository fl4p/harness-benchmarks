"""Paired repair outcomes plus the cost of each revision policy."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter
import adaptive_report as report

INK = "#162e42"
LIGHT = "#dfe6ea"
DIM = "#4b677a"
TEAL = "#00766c"
PURPLE = "#774696"
ORANGE = "#b94819"


def plot(data):
    pairs = report.load(data / "adaptive-repairs.csv")
    scores = report.describe(pairs, 0)["policies"]
    fig = plt.figure(figsize=(13, 7.6), facecolor="white")

    def label(x, y, s, size=11, bold=False, c=INK, **kwargs):
        fig.text(
            x,
            y,
            s,
            fontsize=size,
            fontweight="bold" if bold else "normal",
            color=c,
            **kwargs,
        )

    label(0.05, 0.917, "Does a failed check justify another worker?", 22, True)
    label(
        0.05,
        0.864,
        f"FreeHand with DeepSeek 1214 Standard    /    {len(pairs)} Django repairs    /    same initial low patch in both low policies",
        12,
        c=DIM,
    )
    label(0.05, 0.768, "Initial model spend by issue (log scale)", 14, True)
    ax = fig.add_axes([0.09, 0.242, 0.355, 0.472])
    categories = [
        (0, "Same verdict", "#627d8c", "o"),
        (1, "Only low passed", TEAL, "^"),
        (-1, "Only high passed", ORANGE, "s"),
    ]
    for v, name, color, marker in categories:
        pts = [
            (100 * b["high"]["estimated_usd"], 100 * b["low"]["estimated_usd"])
            for b in pairs
            if int(b["low"]["passed"]) - int(b["high"]["passed"]) == v
        ]
        ax.scatter(
            [x for x, y in pts],
            [y for x, y in pts],
            s=39 if v == 0 else 72,
            c=color,
            marker=marker,
            alpha=0.76 if v == 0 else 1,
            lw=0.6,
            edgecolors="white",
            label=f"{name} ({len(pts)})",
            zorder=3,
        )
    start, end = 0.05, 10
    ax.set(xscale="log", yscale="log", xlim=(start, end), ylim=(start, end))
    ax.fill([start, end, end], [start, end, start], color="#edf6f5")
    ax.plot([start, end], [start, end], linestyle="--", color="#90a9b5", linewidth=1)
    ax.set_xlabel("High effort (US cents)", color=DIM)
    ax.set_ylabel("Low effort (US cents)", color=DIM)
    ax.text(
        0.95, 0.06, "Low costs less", transform=ax.transAxes, ha="right", color=TEAL
    )
    ax.legend(
        loc="upper left",
        facecolor="white",
        edgecolor="none",
        framealpha=0.9,
        fontsize=9,
    )
    ax.grid(color=LIGHT, linewidth=0.7)
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_locator(FixedLocator([0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10]))
        axis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}"))
    ax.minorticks_off()
    ax.tick_params(length=0, pad=5, colors=DIM)
    for spine in ax.spines.values():
        spine.set_visible(False)
    arms = ["high", "low", "adaptive"]
    names = ["High", "Low", "Low + revision"]
    colors = [INK, TEAL, PURPLE]
    for top, title, key, fmt in [
        (0.768, "Verified repairs", "passed", lambda v: f"{v}/{len(pairs)}"),
        (
            0.565,
            "Model cost per verified repair",
            "estimated_usd_per_pass",
            lambda v: f"{100 * v:.3f}¢",
        ),
        (
            0.362,
            "Seconds per verified repair",
            "total_s_per_pass",
            lambda v: f"{v:.1f} s",
        ),
    ]:
        label(0.53, top, title, 13, True)
        values = [scores[k][key] for k in arms]
        maximum = len(pairs) if key == "passed" else max(values) * 1.03
        for j, (n, v, c) in enumerate(zip(names, values, colors)):
            y = top - 0.043 - j * 0.044
            label(0.53, y, n, 10, c=c, va="center")
            fig.add_artist(
                plt.Rectangle(
                    (0.654, y - 0.009),
                    0.202,
                    0.018,
                    transform=fig.transFigure,
                    facecolor="#ecf1f3",
                )
            )
            fig.add_artist(
                plt.Rectangle(
                    (0.654, y - 0.009),
                    0.202 * v / maximum,
                    0.018,
                    transform=fig.transFigure,
                    facecolor=c,
                )
            )
            label(0.94, y, fmt(v), 11, True, c, ha="right", va="center")
    a = scores["adaptive"]
    label(
        0.05,
        0.098,
        f"One high-effort revision after a public failure    /    {a['revised']} revisions    /    {a['rescued']} repairs recovered    /    {a['harmed']} passing repairs lost",
        11,
        True,
    )
    label(
        0.05,
        0.049,
        "Costs include failed attempts. Time includes shortlist lookup, setup, worker execution and public checks. Final grading is excluded.",
        10,
        c=DIM,
    )
    fig.savefig(
        data / "adaptive-repairs.png", dpi=155, metadata={"Software": "Matplotlib"}
    )
    plt.close(fig)


if __name__ == "__main__":
    plot(report.DATA)
