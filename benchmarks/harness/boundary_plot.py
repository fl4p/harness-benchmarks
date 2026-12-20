"""Aligned patch outcomes and model cost from the paired verification studies."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from boundary_summary import DATA, groups


def draw(studies, out):
    ink, muted, pass_color, fail_color, gain, loss = (
        "#182f40",
        "#455e71",
        "#71aaa6",
        "#dce4ec",
        "#00604f",
        "#c64f11",
    )
    fig, ax = plt.subplots(figsize=(13, 6.7))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set(xlim=(0, 105), ylim=(-0.5, 13))
    ax.axis("off")

    def label(x, y, s, size=10, color=ink, **kwargs):
        ax.text(x, y, s, fontsize=size, color=color, va="center", **kwargs)

    def tile(x, y, c):
        ax.add_patch(
            Rectangle((x, y - 0.27), 0.82, 0.54, facecolor=c, edgecolor="none")
        )

    label(
        1, 12.35, "Did asking for a second caller improve repairs?", 18, weight="bold"
    )
    label(
        1,
        11.67,
        "Within each group, columns align by issue. Dark green and orange show changes from the first row.",
        11,
        muted,
    )
    for x, s in [(81, "Verified"), (92, "Spend"), (104, "Per pass")]:
        label(x, 10.75, s, 10, muted, ha="right", weight="bold")
    y = 10.75
    for name, arms in studies:
        label(1, y, name, 11, weight="bold")
        ax.plot([1, 104], [y - 0.4, y - 0.4], lw=0.8, color=fail_color)
        y -= 0.92
        base = arms[0][1]
        for title, items in arms:
            label(1, y, title)
            assert set(base) == set(items)
            for i, t in enumerate(sorted(base)):
                prior = base[t][0]
                passed = items[t][0]
                color = (
                    (pass_color if passed else fail_color)
                    if prior == passed
                    else (gain if passed else loss)
                )
                tile(22 + i * 0.976, y, color)
            n = sum(v[0] for v in items.values())
            cost = sum(v[1] for v in items.values())
            label(81, y, f"{n}/{len(items)}", ha="right", weight="bold")
            label(92, y, f"${cost:.2f}", ha="right")
            label(104, y, f"${cost / n:.4f}" if n else "—", ha="right")
            y -= 0.82
        y -= 0.38
    for x, color, text in [
        (1, pass_color, "Pass"),
        (12, fail_color, "Fail"),
        (23, gain, "Gained pass"),
        (39, loss, "Lost pass"),
    ]:
        tile(x, 0, color)
        label(x + 1.4, 0, text, 10, muted)
    label(
        104,
        0,
        "Estimated USD per policy, including failed attempts",
        10,
        muted,
        ha="right",
    )
    fig.savefig(out, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    draw(groups(), DATA.with_suffix(".png"))
