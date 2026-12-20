"""Issue-level costs and paired uncertainty from the three matched rounds."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from collections import defaultdict

import effort_transfer as effort

INK = "#142e43"
DIM = "#486274"
PURPLE = "#744593"
TEAL = "#007a72"
ORANGE = "#b44718"


def draw(blocks, stock):
    report = effort.summary(blocks, stock)
    fig = plt.figure(figsize=(12, 6.65), facecolor="white")
    fig.text(
        0.045,
        0.921,
        "How much does low effort save?",
        weight="bold",
        fontsize=21,
        color=INK,
    )
    fig.text(
        0.045,
        0.865,
        "DeepSeek 1214 Standard in FreeHand  /  102 additional issues  /  3 rounds at each effort",
        fontsize=11,
        color=DIM,
    )
    data = defaultdict(lambda: defaultdict(list))
    for block in blocks:
        for r in block:
            data[r["task"]][r["effort"]].append(r)
    ax = fig.add_axes([0.09, 0.205, 0.345, 0.57])
    groups = defaultdict(list)
    for task in data:
        high, low = (data[task][e] for e in effort.EFFORTS)
        delta = sum(r["passed"] for r in low) - sum(r["passed"] for r in high)
        key = 0 if not delta else 1 if delta > 0 else -1
        groups[key].append(
            tuple(sum(r["usd"] for r in arr) * 100 / len(arr) for arr in (high, low))
        )
    lim = max(x for group in groups.values() for pair in group for x in pair) * 1.07
    ax.plot([0, lim], [0, lim], ls="--", color="#879eac", lw=1, zorder=1)
    ax.fill_between([0, lim], [0, lim], [0, 0], color="#f0f7f7", zorder=0)
    for k, color, label, marker in (
        (0, DIM, "Same passes", "o"),
        (1, TEAL, "Low passed more", "^"),
        (-1, ORANGE, "High passed more", "s"),
    ):
        pts = groups[k]
        if pts:
            x, y = zip(*pts)
            ax.scatter(
                x,
                y,
                s=32 if k == 0 else 63,
                alpha=0.72 if k == 0 else 0.97,
                c=color,
                marker=marker,
                edgecolor="white",
                linewidth=0.65,
                label=f"{label} ({len(pts)})",
                zorder=3,
            )
    ax.set(xlim=(0, lim), ylim=(0, lim))
    ax.set_title(
        "Mean model cost per attempt",
        color=INK,
        loc="left",
        weight="bold",
        fontsize=12,
        pad=12,
    )
    ax.set_xlabel("High effort (US cents)", color=INK)
    ax.set_ylabel("Low effort (US cents)", color=INK)
    ax.tick_params(colors=DIM, length=0)
    ax.spines[:].set_visible(False)
    ax.grid(color="#e2e8ec", lw=0.65, zorder=0)
    ax.legend(loc="upper left", frameon=False, labelcolor=INK, fontsize=9)
    ax.text(
        0.95,
        0.06,
        "Low costs less",
        ha="right",
        color=TEAL,
        transform=ax.transAxes,
        fontsize=10,
    )
    for j, (key, label, color) in enumerate(
        (
            ("usd_per_pass", "Model cost per verified repair", PURPLE),
            ("seconds_per_pass", "Time per verified repair", TEAL),
        )
    ):
        axis = fig.add_axes([0.605, 0.556 - j * 0.36, 0.335, 0.214])
        axis.set_title(label, loc="left", color=INK, weight="bold", fontsize=12, pad=14)
        axis.axvline(0, color=INK, lw=1)
        for i, rec in enumerate(report["rounds"] + [report["clustered"]]):
            ratio = rec["paired"]["ratios"][key]
            y = 3 - i
            value = (ratio["ratio"] - 1) * 100
            lo, hi = [(n - 1) * 100 for n in ratio["ci"]]
            axis.plot([lo, hi], [y, y], lw=3 if not y else 2, color=color)
            axis.scatter(
                [value],
                [y],
                s=86 if not y else 43,
                marker="D" if not y else "o",
                color=color,
                edgecolor="white",
                zorder=3,
            )
            axis.text(
                1.02,
                y,
                f"{value:+.0f}%",
                transform=axis.get_yaxis_transform(),
                va="center",
                color=color,
                fontsize=10,
                weight="bold" if not y else "normal",
            )
        axis.set_yticks([3, 2, 1, 0], ["Round 1", "Round 2", "Round 3", "All rounds"])
        axis.set_ylim(-0.45, 3.4)
        axis.set_xlim(-53, 7)
        axis.set_xticks([-50, -40, -30, -20, -10, 0])
        axis.xaxis.set_major_formatter(FuncFormatter(lambda n, _: f"{n:.0f}%"))
        axis.grid(axis="x", color="#e4eaef")
        axis.spines[:].set_visible(False)
        axis.tick_params(length=0, colors=DIM, labelsize=9, pad=5)
    fig.text(
        0.045,
        0.07,
        "Each dot on the left represents one issue. On the right, changes compare low effort with high and include failed attempts.",
        fontsize=10,
        color=INK,
    )
    fig.text(
        0.045,
        0.034,
        "Bars show paired 95% bootstrap intervals. The combined interval keeps all six attempts on each issue together.",
        fontsize=9.7,
        color=DIM,
    )
    return fig


if __name__ == "__main__":
    draw(*effort.panels(effort.DATA)).savefig(
        effort.DATA / "effort-transfer.png", dpi=170
    )
