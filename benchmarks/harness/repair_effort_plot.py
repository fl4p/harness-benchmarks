"""Render per-task outcomes from the published repair-effort attempt table."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from repair_effort_report import DATA, load_csv, policies


def render(attempts, path):
    groups = {"Django": [], "pytest": [], "Sphinx": [], "SymPy": []}
    arms = policies(attempts)
    revised = {r["task"] for r in attempts if r["stage"] == "revision"}
    for row in arms["low"]:
        repo = row["task"].split("-")[0].split("__")[0]
        groups[next(label for label in groups if label.lower() == repo)].append(
            row["task"]
        )
    ink, muted, green, grey, orange = (
        "#162e40",
        "#42596b",
        "#03786e",
        "#dee5eb",
        "#cc5a13",
    )
    fig, ax = plt.subplots(figsize=(15, 4.4))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set(xlim=(-4.4, 45.4), ylim=(-2, 5.1))
    ax.axis("off")

    def label(x, y, s, size=10, color=ink, **kw):
        ax.text(x, y, s, fontsize=size, color=color, va="center", **kw)

    def tile(x, y, passed, revision=False):
        ax.add_patch(
            Rectangle(
                (x - 0.41, y - 0.34),
                0.82,
                0.68,
                facecolor=green if passed else grey,
                edgecolor="none",
            )
        )
        if revision:
            ax.add_patch(
                Rectangle(
                    (x - 0.45, y - 0.36),
                    0.90,
                    0.72,
                    fill=False,
                    edgecolor=orange,
                    linewidth=1.6,
                )
            )

    label(-4.15, 4.56, "Which repairs passed the held-out tests?", 17, weight="bold")
    label(
        -4.15,
        4.03,
        "DeepSeek 1214 Standard    /    FreeHand compact-both    /    One paired run per issue",
        11,
        muted,
    )
    coords = {}
    offset = 0
    for repo, tasks in groups.items():
        end = offset + len(tasks)
        label(offset - 0.4, 3.3, repo, 11, weight="bold")
        ax.plot([offset - 0.4, end - 0.6], [3.02, 3.02], color=muted, lw=0.8)
        for i, task in enumerate(sorted(tasks, key=lambda t: int(t.rsplit("-", 1)[1]))):
            coords[task] = offset + i
            label(
                offset + i,
                2.52,
                task.rsplit("-", 1)[1],
                8,
                muted,
                ha="center",
                rotation=90,
            )
        offset = end + 0.8
    for x, header in [(40.8, "Pass"), (43.7, "USD/pass")]:
        label(x, 2.4, header, 10, muted, ha="center")
    for idx, (key, title) in enumerate(
        [("low", "Low"), ("adaptive", "Low → high"), ("high", "High")]
    ):
        rows = arms[key]
        y = 1.65 - idx * 0.91
        label(-4.15, y, title, 10, weight="bold")
        for r in rows:
            tile(
                coords[r["task"]],
                y,
                r["passed"],
                key == "adaptive" and r["task"] in revised,
            )
        wins = sum(r["passed"] for r in rows)
        cost = sum(r["estimated_usd"] for r in rows)
        label(40.8, y, f"{wins}/{len(rows)}", 11, ha="center", weight="bold")
        label(43.7, y, f"{cost / wins:.4f}" if wins else "—", 11, ha="center")
    for x, text, passed in [(-3.7, "Verified", True), (1.2, "Failed", False)]:
        tile(x, -1.23, passed)
        label(x + 0.8, -1.23, text, 10, muted)
    ax.add_patch(
        Rectangle((5.5, -1.59), 0.90, 0.72, edgecolor=orange, fill=False, linewidth=1.6)
    )
    label(6.9, -1.23, f"Revised at high effort ({len(revised)} tasks)", 10, muted)
    label(
        45, -1.23, "Costs include failed attempts and revisions.", 10, muted, ha="right"
    )
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    render(load_csv(DATA), Path(DATA).with_suffix(".png"))
