"""Show the paired request and cost outcomes alongside verified repair counts."""

import argparse
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from bundle_report import report, tables
from focus_report import DATA

INK, MUTED, RULE = "#102f45", "#526778", "#d9e3ea"
LESS, MORE = "#006c66", "#ad4914"


def draw(results, out):
    cases = [
        (p, a) for p in ("high", "low") if p in results for a in ("multi", "shell")
    ]
    n = len(cases)
    fig, ax = plt.subplots(figsize=(13, 3.8 + n * 0.97))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set(xlim=(0, 120), ylim=(-1, n * 2 + 6.6))
    ax.axis("off")

    def text(x, y, label, size=10, color=INK, align="left", **options):
        ax.text(
            x, y, label, color=color, va="center", ha=align, fontsize=size, **options
        )

    def title(x, y, label):
        text(x, y, label, 10, weight="bold")

    def line(y):
        ax.plot([1, 119], [y, y], color=RULE, lw=1)

    text(
        1,
        2 * n + 5.88,
        "Does grouping Bash calls make FreeHand repairs cheaper?",
        18,
        weight="bold",
    )
    text(
        1,
        2 * n + 5.02,
        "DeepSeek Flash 1214   /   52 repairs per brief   /   Each row compares a new instruction with stock at the same effort.",
        11,
        MUTED,
    )
    text(
        1,
        2 * n + 4.38,
        "Multi asks for separate calls in one response. Shell asks for several reads in one Bash command.",
        11,
        MUTED,
    )
    top = 2 * n + 3.33
    for x, label in [
        (1, "Effort"),
        (10, "Added"),
        (21, "Verified"),
        (34, "Model requests"),
        (80, "Cost per verified repair"),
    ]:
        title(x, top, label)
    for x, label in [(21, "of 52"), (34, "all attempts"), (80, "US cents")]:
        text(x, top - 0.58, label, 9, MUTED)
    line(top - 1)
    for j, key in enumerate(("requests", "usd_per_pass")):
        x0 = 57 + 44 * j
        series = [results[p][a + "_vs_stock"]["ratios"][key] for p, a in cases]
        scale = max(
            0.1, math.ceil(max(abs(v - 1) for r in series for v in r["ci"]) * 10) / 10
        )
        for x, label in (
            (x0 - 10, f"−{scale:.0%}"),
            (x0, "0"),
            (x0 + 10, f"+{scale:.0%}"),
        ):
            text(x, top - 0.58, label, 9, MUTED, "center")
        ax.plot([x0, x0], [top - 1, n + 1.24], color="#90a5b4", lw=1)
        for i, ((effort, arm), r) in enumerate(zip(cases, series)):
            y = top - 1.6 - i
            totals = results[effort]["totals"]
            a, b = totals["stock"], totals[arm]
            if j == 0:
                text(1, y, effort.title(), 11, MUTED)
                text(10, y, arm.title(), 11, weight="bold")
                text(21, y, f"{a['passed']} → {b['passed']}", 11)
                text(34, y, f"{a[key]:,} → {b[key]:,}", 10)
            else:
                text(80, y, f"{100 * a[key]:.2f} → {100 * b[key]:.2f}", 10)
            delta = r["ratio"] - 1
            color = LESS if delta <= 0 else MORE
            ax.plot(
                [x0 + 10 * (x - 1) / scale for x in r["ci"]],
                [y, y],
                lw=2.5,
                color=color,
                solid_capstyle="round",
            )
            ax.scatter(
                x0 + 10 * delta / scale,
                y,
                s=70,
                color=color,
                edgecolor="white",
                zorder=4,
            )
            text(x0 + 17, y, f"{delta:+.1%}", 11, color, "right", weight="bold")
            if i + 1 < n and cases[i + 1][0] != effort:
                line(y - 0.5)
    line(n + 1.24)
    text(1, n + 0.65, "What changed across all attempts?", 13, weight="bold")
    metrics = [
        ("multi_share", "Multi-call turns¹"),
        ("tools", "Bash calls"),
        ("uncached", "New input²"),
        ("output", "Output³"),
        ("reasoning", "Reasoning"),
        ("seconds", "Total time"),
    ]
    centers = [27 + 16.9 * i for i in range(len(metrics))]
    title(1, n - 0.16, "Effort")
    title(10, n - 0.16, "Added")
    for x, (_, name) in zip(centers, metrics):
        text(x, n - 0.16, name, 10, weight="bold", align="center")
    line(n - 0.55)
    for i, (effort, arm) in enumerate(cases):
        y = n - 1.02 - i
        text(1, y, effort.title(), 10, MUTED)
        text(10, y, arm.title(), 10, weight="bold")
        t = results[effort]["totals"]
        for x, (key, _) in zip(centers, metrics):
            a, b = t["stock"][key], t[arm][key]
            if key == "multi_share":
                text(x, y, f"{a:.1%} → {b:.1%}", 10, align="center")
                continue
            delta = b / a - 1
            color = LESS if delta <= 0 else MORE
            ax.barh(
                y,
                16.55,
                left=x - 8.275,
                height=0.92,
                color=color,
                alpha=min(0.28, abs(delta) * 0.75),
            )
            text(x, y, f"{delta:+.1%}", 11, color, "center", weight="bold")
    text(
        1,
        -0.77,
        "Whiskers show paired 95% intervals.   ¹ Tool-using replies with several Bash calls.   ² Uncached tokens.   ³ Output includes reasoning.",
        10,
        MUTED,
    )
    fig.savefig(out, dpi=160, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tables", nargs="*", type=Path)
    p.add_argument("--out", type=Path, default=DATA / "bundle.png")
    args = p.parse_args()
    draw(report(args.tables or tables()), args.out)
