"""Draw the paired cost and resource comparisons for FreeHand repair briefs."""

import argparse
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from focus_report import DATA, ARMS, report

INK, MUTED, RULE = "#102f45", "#526778", "#d9e3ea"
LESS, MORE = "#006c66", "#ad4914"
LABELS = {"read": "Read", "decide": "Decide", "both": "Both"}


def draw(results, out):
    rows = [
        (effort, arm)
        for effort in ("high", "low")
        if effort in results
        for arm in LABELS
        if arm in results[effort]["vs_stock"]
    ]
    n = len(rows)
    fig, ax = plt.subplots(figsize=(12.8, 3.65 + n * 0.96))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set(xlim=(0, 120), ylim=(-1, 2 * n + 6.5))
    ax.axis("off")

    def text(x, y, label, size=10, color=INK, align="left", **options):
        ax.text(
            x, y, label, color=color, va="center", ha=align, fontsize=size, **options
        )

    def title(x, y, s, align="left"):
        text(x, y, s, 10, INK, align, weight="bold")

    def row_label(y, effort, arm):
        text(1, y, effort.title(), 10, MUTED)
        text(9, y, LABELS[arm], 11, weight="bold" if arm == "both" else "normal")

    def rule(y):
        ax.plot([1, 119], [y, y], color=RULE, lw=1)

    def color(change):
        return LESS if change < 0 else MORE if change > 0 else MUTED

    text(
        1,
        2 * n + 5.73,
        "What changes when FreeHand gets a more focused brief?",
        18,
        weight="bold",
    )
    text(
        1,
        2 * n + 4.91,
        "DeepSeek Flash 1214   /   52 repairs per brief   /   Each row compares an addition with the standard brief at the same effort.",
        11,
        MUTED,
    )
    head = 2 * n + 3.83
    for x, label in [
        (1, "Effort"),
        (9, "Added"),
        (24, "Verified"),
        (38, "Cost per pass"),
        (57, "Time per pass"),
    ]:
        title(x, head, label)
    title(91, head, "Change in cost per pass", "center")
    series = [results[e]["vs_stock"][a]["ratios"]["usd_per_pass"] for e, a in rows]
    scale = max(
        0.1, math.ceil(max(abs(v - 1) for r in series for v in r["ci"]) * 10) / 10
    )
    for x, label in [
        (24, "of 52"),
        (38, "US cents"),
        (57, "seconds"),
        (76, f"−{scale:.0%}"),
        (91, "0"),
        (106, f"+{scale:.0%}"),
    ]:
        text(x, head - 0.54, label, 9, MUTED, "center" if x >= 76 else "left")
    rule(head - 0.96)
    ax.plot([91, 91], [head - 0.98, n + 2.01], lw=1, color="#8da1ae")
    for i, ((effort, arm), r) in enumerate(zip(rows, series)):
        y = head - 1.76 - i
        t = results[effort]["totals"]
        a, b = t["stock"], t[arm]
        row_label(y, effort, arm)
        text(24, y, f"{a['passed']} → {b['passed']}", 11)
        text(
            38, y, f"{100 * a['usd_per_pass']:.3f} → {100 * b['usd_per_pass']:.3f}", 11
        )
        text(57, y, f"{a['seconds_per_pass']:.0f} → {b['seconds_per_pass']:.0f}", 11)
        change = r["ratio"] - 1
        c = color(change)
        ax.plot(
            [91 + 15 * (x - 1) / scale for x in r["ci"]],
            [y, y],
            lw=2.5,
            color=c,
            solid_capstyle="round",
        )
        ax.scatter(
            91 + 15 * change / scale, y, s=70, facecolor=c, edgecolor="white", zorder=4
        )
        text(118, y, f"{change:+.1%}", 11, c, "right", weight="bold")
        if i + 1 < n and rows[i + 1][0] != effort:
            rule(y - 0.5)
    rule(n + 1.84)
    text(1, n + 1.25, "Resource use across all attempts", 13, weight="bold")
    text(42, n + 1.25, "Lower usage", 10, LESS)
    text(60, n + 1.25, "Higher usage", 10, MORE)
    metrics = [
        ("first_three_bytes", "First 3 tools¹"),
        ("tool_bytes", "All tools¹"),
        ("uncached", "New input²"),
        ("reasoning", "Reasoning"),
        ("output", "Output³"),
        ("tools", "Bash calls"),
        ("seconds", "Total time"),
    ]
    centers = [27 + 14 * i for i in range(len(metrics))]
    title(1, n + 0.37, "Effort")
    title(9, n + 0.37, "Added")
    for x, (_, label) in zip(centers, metrics):
        title(x, n + 0.37, label, "center")
    rule(n - 0.1)
    for i, (effort, arm) in enumerate(rows):
        y = n - 0.61 - i
        row_label(y, effort, arm)
        totals = results[effort]["totals"]
        for x, (key, _) in zip(centers, metrics):
            delta = totals[arm][key] / totals["stock"][key] - 1
            c = color(delta)
            ax.barh(
                y,
                13.7,
                left=x - 6.85,
                height=0.92,
                color=c,
                alpha=min(0.28, abs(delta) * 0.75),
            )
            text(x, y, f"{delta:+.1%}", 11, c, "center", weight="bold")
    text(
        1,
        -0.38,
        "Whiskers show paired 95% bootstrap intervals.   ¹ Tool output in bytes.   ² Uncached input tokens.   ³ Output tokens include reasoning.",
        10,
        MUTED,
    )
    fig.savefig(out, dpi=160, facecolor="white")
    plt.close(fig)


def scatter(results, out):
    """One marker per issue and effort, using estimated cost on both attempts."""
    panels = [p for p in ("high", "low") if p in results]
    fig, axes = plt.subplots(
        1, len(panels), figsize=(6 * len(panels), 6.2), squeeze=False
    )
    fig.subplots_adjust(left=0.085, right=0.975, bottom=0.18, top=0.77, wspace=0.18)
    fig.text(
        0.05,
        0.935,
        "Did the same repair get faster and cheaper?",
        fontsize=17,
        color=INK,
        weight="bold",
    )
    fig.text(
        0.05,
        0.876,
        "Each point compares Both with stock on one issue. A ratio below 1 means lower cost or less time.",
        fontsize=11,
        color=MUTED,
    )
    symbols = {
        (True, True): ("Both patches passed", "o", "#184e80", 48),
        (False, False): ("Neither passed", "X", "#777987", 74),
        (False, True): ("Recovered", "^", LESS, 119),
        (True, False): ("Lost", "v", MORE, 119),
    }
    extremes = (
        max(r, 1 / r)
        for panel in panels
        for pair in results[panel]["vs_stock"]["both"]["pairs"].values()
        for r in (pair["cost_ratio"], pair["time_ratio"])
    )
    limit = max(6.25, 1.15 * max(extremes))
    for i, effort in enumerate(panels):
        ax = axes[0, i]
        pairs = list(results[effort]["vs_stock"]["both"]["pairs"].values())
        joint = [p for p in pairs if p["cost_ratio"] < 1 and p["time_ratio"] < 1]
        ax.set_title(
            f"{effort.title()} effort    ·    {len(joint)} of {len(pairs)} faster and cheaper",
            fontsize=12,
            pad=12,
            color=INK,
            weight="bold",
        )
        ax.axvspan(1 / limit, 1, ymin=0, ymax=0.5, color="#e1f4ef", zorder=-1)
        ax.axhline(1, lw=1, color=MUTED)
        ax.axvline(1, lw=1, color=MUTED)
        for (a, b), (label, marker, c, size) in symbols.items():
            group = [p for p in pairs if (p["stock_pass"], p["both_pass"]) == (a, b)]
            ax.scatter(
                [p["time_ratio"] for p in group],
                [p["cost_ratio"] for p in group],
                marker=marker,
                label=label,
                color=c,
                alpha=0.83 if a == b else 1,
                s=size,
                edgecolor="white",
                linewidth=0.75,
                zorder=3,
            )
        for direction in ("x", "y"):
            getattr(ax, f"set_{direction}scale")("log", base=2)
            getattr(ax, f"set_{direction}ticks")(
                [0.25, 0.5, 1, 2, 4], labels=["0.25×", "0.5×", "1×", "2×", "4×"]
            )
            getattr(ax, f"set_{direction}lim")(1 / limit, limit)
        ax.set_xlabel("Worker time relative to stock", color=MUTED)
        if i == 0:
            ax.set_ylabel("Estimated cost relative to stock", color=MUTED)
        ax.tick_params(length=0, pad=6, colors=MUTED)
        for spine in ax.spines.values():
            spine.set_color(RULE)
        ax.grid(color=RULE, lw=0.6, zorder=0)
        ax.text(
            0.03,
            0.94,
            "More expensive",
            transform=ax.transAxes,
            color=MUTED,
            fontsize=9,
        )
        ax.text(
            0.97,
            0.04,
            "Slower",
            ha="right",
            transform=ax.transAxes,
            color=MUTED,
            fontsize=9,
        )
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        ncol=4 if len(panels) > 1 else 2,
        frameon=False,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.008),
        labelcolor=INK,
        fontsize=10,
    )
    fig.savefig(out, dpi=160, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tables", nargs="*", type=Path)
    p.add_argument("--out", type=Path, default=DATA / "focus.png")
    args = p.parse_args()
    default = [DATA / f"focus-{panel}.csv" for panel in ARMS]
    results = report(args.tables or [f for f in default if f.exists()])
    draw(results, args.out)
    if "high" in results and "low" in results:
        scatter(results, args.out.with_name(args.out.stem + "-pairs.png"))
