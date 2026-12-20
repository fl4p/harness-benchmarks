"""One row per comparison. Never pool repeated tasks from different panels."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from triage_report import PAIRS, analyze, load

LABELS = {
    "original": "SWE-bench · original",
    "fresh": "SWE-bench · additional",
    "direct": "dsdig · Standard",
    "ultra": "dsdig · Ultrafast",
    "visible": "dsdig · visible test",
    "replay": "Production · replay",
    "recovery": "Production · recovery",
}


def draw(results, out):
    ink, muted, green, amber, grey = (
        "#162c42",
        "#526478",
        "#007467",
        "#bc531d",
        "#e6ebef",
    )
    fig, ax = plt.subplots(figsize=(12, 5.7))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set(xlim=(0, 110), ylim=(-1.5, 10.6))
    ax.axis("off")

    def label(x, y, s, size=10, color=ink, **opts):
        ax.text(x, y, s, color=color, fontsize=size, va="center", **opts)

    def bar(x, y, w, c):
        ax.add_patch(Rectangle((x, y - 0.13), w, 0.26, facecolor=c, edgecolor="none"))

    label(1, 9.95, "Should high token use trigger a FreeHand retry?", 17, weight="bold")
    label(
        1,
        9.18,
        "After a low-effort run uses at least 16,000 output tokens including reasoning, try high effort and keep the new patch.",
        11,
        muted,
    )
    for x, title in [
        (1, "Task group"),
        (26, "Retried"),
        (39, "Low failures caught"),
        (64, "Verified"),
        (78, "Cost per pass vs. low"),
    ]:
        label(x, 8.05, title, 10, weight="bold")
    for x, title in [
        (26, "of all pairs"),
        (39, "of all low failures"),
        (64, "low → retry policy"),
        (78, "both attempts charged"),
    ]:
        label(x, 7.53, title, 9, muted)
    ax.plot([1, 108], [7.08] * 2, color=grey, lw=1)
    scale = max(
        1.0,
        max(abs(results[k]["policies"]["long_output"]["ratio"] - 1) for k in LABELS),
    )
    for j, (k, title) in enumerate(LABELS.items()):
        g = results[k]
        n = g["attempts"]
        low = g["policies"]["low"]
        p = g["policies"]["long_output"]
        f = n - low["passed"]
        y = 6.5 - j
        label(1, y, title)
        label(26, y, f"{p['selected']}/{n}")
        bar(39, y, 12, grey)
        if f:
            bar(39, y, 12 * p["caught"] / f, green)
        label(52, y, f"{p['caught']}/{f}" if f else "—")
        label(64, y, f"{low['passed']} → {p['passed']}", weight="bold")
        delta = p["ratio"] - 1
        color = amber if delta > 0 else green
        bar(78, y, 21 * abs(delta) / scale, color)
        label(108, y, f"{delta:+.0%}", 10, color, ha="right", weight="bold")
    ax.plot([1, 108], [-0.1] * 2, color=grey, lw=1)
    label(
        1,
        -0.8,
        "Some groups share tasks. Standard and Ultrafast each include three paired attempts per issue. Costs are estimates.",
        10,
        muted,
    )
    fig.savefig(out, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    draw(analyze(load(), draws=1), PAIRS.with_suffix(".png"))
