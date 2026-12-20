"""Show variation between two low-effort Stock/Shell pairs per issue."""

import argparse
import csv
import math
from pathlib import Path

import bundle_followup as followup
from bundle_plot import INK, MUTED, RULE, LESS, plt
from bundle_report import tables

LABELS = {
    "django": "Django",
    "pytest-dev": "pytest",
    "sphinx-doc": "Sphinx",
    "sympy": "SymPy",
}


def differences(path):
    with path.open(newline="") as fp:
        rows = [r for r in csv.DictReader(fp) if r["cohort"] == "fresh"]
    stock, shell = (
        {r["task"]: r for r in rows if r["arm"] == a} for a in ("stock", "shell")
    )
    return {
        t: 100 * (float(shell[t]["estimated_usd"]) - float(stock[t]["estimated_usd"]))
        for t in stock
    }


def draw(low, repeat, out):
    followup.analyze(repeat, low, draws=1)
    first, second = differences(low), differences(repeat)
    issues = sorted(first, key=lambda t: (t.split("__")[0], int(t.rsplit("-", 1)[1])))
    series = list(first.values()) + list(second.values())
    limit = max(1, math.ceil(max(abs(v) for v in series)))
    fig, ax = plt.subplots(figsize=(11.5, 8.4))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set(xlim=(0, 108), ylim=(-2, 20.5))
    ax.axis("off")

    def text(x, y, label, size=10, color=INK, align="left", **options):
        ax.text(
            x, y, label, color=color, va="center", ha=align, fontsize=size, **options
        )

    def pos(v):
        return 50 + 30 * v / limit

    a, b = "#335e9d", "#bb530f"
    text(1, 19.65, "Did the same issues get cheaper twice?", 18, weight="bold")
    text(
        1,
        18.75,
        "Low effort   /   Estimated Shell cost minus stock cost per attempt, in US cents. Each pair uses fresh workers.",
        11,
        MUTED,
    )
    text(1, 17.35, "Issue", weight="bold")
    text(20, 17.35, "Shell costs less", 10, LESS, weight="bold")
    text(80, 17.35, "Stock costs less", 10, MUTED, "right", weight="bold")
    for x, label, c in ((93, "First", a), (106, "Repeat", b)):
        text(x, 17.35, label, 10, c, "right", weight="bold")
    for val in (-limit, -limit / 2, 0, limit / 2, limit):
        ax.plot([pos(val)] * 2, [-0.5, 15.65], lw=1, color=RULE if val else "#8494a2")
        text(pos(val), 16.33, f"{val:g}¢", 9, MUTED, "center")
    for i, t in enumerate(issues):
        y = 15 - i
        repo = t.split("__")[0]
        if i and repo != issues[i - 1].split("__")[0]:
            ax.plot([1, 106], [y + 0.5] * 2, lw=0.7, color=RULE)
        text(1, y, f"{LABELS[repo]} {t.rsplit('-', 1)[1]}")
        ax.plot(
            [pos(first[t]), pos(second[t])], [y + 0.1, y - 0.1], lw=1.5, color="#9baab8"
        )
        for v, c, marker, x, dy in (
            (first[t], a, "o", 93, 0.1),
            (second[t], b, "D", 106, -0.1),
        ):
            ax.scatter(
                pos(v),
                y + dy,
                s=63,
                marker=marker,
                color=c,
                edgecolor="white",
                linewidth=0.75,
                zorder=4,
            )
            text(x, y, f"{v:+.2f}¢".replace("-", "−"), 10, c, "right")
    n = sum(first[t] < 0 and second[t] < 0 for t in issues)
    text(
        1,
        -1.23,
        f"Shell cost less on both attempts for {n} of 16 issues. Costs include failed attempts. See the report for verified repairs.",
        10,
        MUTED,
    )
    fig.savefig(out, dpi=160, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--low", type=Path, default=tables()[1])
    p.add_argument("--repeat", type=Path, default=followup.DATA)
    p.add_argument("--out", type=Path, default=followup.DATA.with_suffix(".png"))
    args = p.parse_args()
    draw(args.low, args.repeat, args.out)
