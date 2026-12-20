"""Render matched verifier decisions from the public, fingerprinted CSV."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from verification_report import ARMS, DATA, load


def render(records, path):
    groups = {
        a: {(r["task"], r["sample"]): r for r in records if r["arm"] == a} for a in ARMS
    }
    ink, muted, caught, alarm, clear, unknown = (
        "#162e40",
        "#42596b",
        "#03786e",
        "#c55b16",
        "#dce5eb",
        "#596883",
    )
    fig, ax = plt.subplots(figsize=(14, 4.2))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set(xlim=(-13, 83), ylim=(-1.25, 5.75))
    ax.axis("off")

    def label(x, y, s, size=11, color=ink, **kw):
        ax.text(x, y, s, fontsize=size, color=color, va="center", **kw)

    def tile(x, y, color):
        ax.add_patch(
            Rectangle(
                (x - 0.42, y - 0.29), 0.84, 0.58, facecolor=color, edgecolor="none"
            )
        )

    label(-12.4, 5.13, "Which patches triggered an alarm?", 17, weight="bold")
    label(
        -12.4,
        4.49,
        "Each column is one patch. Within each group, the same patches line up across all three checks.",
        11,
        muted,
    )
    for y, name in zip((2, 1, 0), ("Public example", "Generated test", "Minimal Pi")):
        label(-12.4, y, name, 11, weight="bold")
    x = 0
    for failed, color, title in [
        (True, caught, "Failed hidden tests"),
        (False, alarm, "Passed hidden tests"),
    ]:
        keys = sorted(
            (k for k, r in groups["public"].items() if r["failed"] == failed),
            key=lambda k: (k[0], k[1] == "high"),
        )
        label(x - 0.4, 3.55, title, 11, weight="bold")
        ax.plot([x - 0.4, x + len(keys) + 2.5], [3.07, 3.07], color=muted, lw=0.8)
        for y, arm in zip((2, 1, 0), ARMS):
            count = 0
            for i, key in enumerate(keys):
                state = groups[arm][key]["decision"]
                tile(
                    x + i, y, {"clear": clear, "unknown": unknown, "flag": color}[state]
                )
                count += state == "flag"
            label(x + len(keys), y, f"{count}/{len(keys)}", 10, color, weight="bold")
        x += len(keys) + 6
    for x, c, s in [
        (-12, caught, "Failure flagged"),
        (6, alarm, "Passing patch flagged"),
        (30, clear, "Clear"),
        (40, unknown, "No decision"),
    ]:
        tile(x, -0.86, c)
        label(x + 1.1, -0.86, s, 10, muted)
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    render(load(), DATA.with_suffix(".png"))
