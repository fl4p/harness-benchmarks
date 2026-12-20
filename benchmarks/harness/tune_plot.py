"""Plot the two outcomes on the 15 held-out problems. Optional Matplotlib dependency."""

import csv
from collections import defaultdict
import random

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
from paired_stats import DATA

LABELS = {
    "quiet": "Status off",
    "low": "Low effort",
    "batch": "Batch tools",
    "brief": "Brief answer",
}


def compare(path):
    groups = defaultdict(lambda: defaultdict(list))
    with path.open() as f:
        for r in csv.DictReader(f):
            groups[r["variant"]][r["task"]].append(r)
    tasks = sorted(groups["base"])
    if len(tasks) != 15:
        raise ValueError("Expected 15 held-out tasks")

    def vector(v, t):
        rows = groups[v][t]
        if sorted(r["repeat"] for r in rows) != ["1", "2", "3"]:
            raise ValueError("Missing repeats")
        return (
            sum(r["grade"] == "pass" for r in rows),
            sum(float(r["usd"]) for r in rows),
            sum(float(r["wall_s"]) for r in rows),
        )

    for variant in ["quiet", "batch", "brief", "low"] + sorted(
        v for v in groups if "+" in v
    ):
        if variant not in groups:
            continue
        a = [vector("base", t) for t in tasks]
        b = [vector(variant, t) for t in tasks]

        def contrast(ids):
            x = [sum(a[i][j] for i in ids) for j in range(3)]
            y = [sum(b[i][j] for i in ids) for j in range(3)]
            return [y[j] * x[0] / (x[j] * y[0]) - 1 for j in [1, 2]]

        rng = random.Random(6103)
        samples = [contrast(rng.choices(range(15), k=15)) for _ in range(5000)]
        result = []
        for j, point in enumerate(contrast(range(15))):
            sorted_samples = sorted(row[j] for row in samples)
            result.append((point, sorted_samples[125], sorted_samples[4874]))
        yield (
            " + ".join(LABELS[s] for s in variant.split("+")),
            sum(x[0] for x in b),
            result,
        )


def draw():
    ink = "#182d38"
    gray = "#536675"
    fig, axes = plt.subplots(1, 2, figsize=(12, 6.6), sharey=True)
    fig.subplots_adjust(left=0.338, right=0.98, top=0.75, bottom=0.15, wspace=0.14)
    fig.text(
        0.028,
        0.923,
        "FreeHand on 15 new coding problems",
        size=21,
        weight="bold",
        color=ink,
    )
    fig.text(
        0.028,
        0.866,
        "Change per verified solution relative to each model’s baseline. Lower values are better.",
        size=12,
        color=gray,
    )
    fig.text(0.028, 0.792, "Model and setting", size=11, color=ink, weight="bold")
    fig.text(0.298, 0.792, "Passes", ha="right", size=11, color=ink, weight="bold")
    for j, title in enumerate(["Estimated API cost", "Worker time"]):
        ax = axes[j]
        ax.set_title(title, fontsize=12, weight="bold", pad=16, color=ink)
        ax.axvline(0, color=gray, lw=1)
        ax.set_yticks([])
        ax.spines[:].set_visible(False)
        ax.grid(axis="x", color="#e8ecef", lw=0.8)
        ax.tick_params(axis="x", length=0, pad=7, labelcolor=gray)
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.set_xticks([-0.15, 0, 0.15, 0.30] if j == 0 else [-0.20, 0, 0.4, 0.8, 1.2])
    pos = 0

    def label(x, y, s, color, bold=False, align="left"):
        axes[0].text(
            x,
            y,
            s,
            ha=align,
            va="center",
            fontsize=10,
            color=color,
            fontweight="bold" if bold else "normal",
            transform=axes[0].get_yaxis_transform(),
            clip_on=False,
        )

    for model, name, color in [
        ("astra", "Astra 6.3", "#176f84"),
        ("ultra", "DeepSeek 1214 Ultrafast", "#80469a"),
    ]:
        path = DATA / f"tune-{model}-new.csv"
        with path.open() as f:
            passed = sum(
                r["grade"] == "pass"
                for r in csv.DictReader(f)
                if r["variant"] == "base"
            )
        label(-1.03, pos, name, color, True)
        label(-0.13, pos, f"{passed}/45", color, True, "right")
        for setting, count, points in compare(path):
            pos += 1
            label(-0.99, pos, setting, ink)
            label(-0.13, pos, f"{count}/45", ink, False, "right")
            for ax, (p, lo, hi) in zip(axes, points):
                ax.plot([lo, hi], [pos, pos], lw=2, color=color, solid_capstyle="round")
                ax.plot(
                    p,
                    pos,
                    "o",
                    color=color,
                    markersize=7,
                    markeredgewidth=1,
                    markeredgecolor="white",
                )
        pos += 1.25
    axes[0].set_ylim(pos - 0.65, -0.45)
    for ax in axes:
        left, right = ax.get_xlim()
        ax.set_xlim(min(-0.02, left), max(0.02, right))
    fig.text(
        0.028,
        0.035,
        "Dots show observed changes. Lines show 95% paired task bootstrap intervals. Model rows show baseline passes.",
        size=10,
        color=gray,
    )
    fig.savefig(DATA / "tune-new.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    draw()
