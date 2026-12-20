"""Rebuild the figure from the public verification ledger."""

import csv
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from verify2_report import ATTEMPTS, DATA, policies

INK, DIM, TEAL, ORANGE, PURPLE = "#162e42", "#4b677a", "#00766c", "#b94819", "#774696"


def plot(data):
    with (data / ATTEMPTS).open() as f:
        rows = policies(csv.DictReader(f))
    groups = {
        k: [r for r in rows if r["policy"] == k] for k in ("low", "high", "route")
    }
    revisions = [x for x in groups["route"] if x["revision"]]
    outcomes = [
        sum(not x["accepted"] for x in revisions),
        sum(x["accepted"] and not x["verified"] for x in revisions),
        sum(x["verified"] for x in revisions),
    ]
    fig = plt.figure(figsize=(12, 5.3), facecolor="white")

    def label(x, y, text, size, color=INK, bold=False):
        fig.text(
            x, y, text, fontsize=size, color=color, weight="bold" if bold else "normal"
        )

    label(0.04, 0.89, "What did the extra repair attempts buy?", 21, bold=True)
    label(
        0.04,
        0.82,
        "FreeHand  /  DeepSeek 1214 Standard  /  100 paired issues from Django, SymPy and Sphinx",
        12,
        DIM,
    )
    label(0.04, 0.69, "Model cost per verified repair", 14, bold=True)
    label(
        0.57, 0.69, f"Outcomes of {len(revisions)} high-effort revisions", 14, bold=True
    )
    ax = fig.add_axes([0.16, 0.22, 0.35, 0.40])
    ax.set_xlim(0, 6.6)
    ax.set_ylim(-0.5, 2.5)
    ax.axis("off")
    for idx, (name, group) in enumerate(
        zip(("Low alone", "High alone", "Routing"), groups.values())
    ):
        y = 2 - idx
        n = sum(x["verified"] for x in group)
        cents = 100 * sum(x["usd"] for x in group) / n
        ax.text(-0.18, y, name, ha="right", va="center", fontsize=12, color=INK)
        ax.barh(y, cents, height=0.53, color=(TEAL, INK, PURPLE)[idx])
        ax.text(
            cents - 0.12,
            y,
            f"{cents:.2f}¢",
            ha="right",
            va="center",
            fontsize=12,
            color="white",
            weight="bold",
        )
        ax.text(cents + 0.12, y, f"{n} verified", va="center", fontsize=11, color=DIM)
    ax = fig.add_axes([0.57, 0.22, 0.39, 0.40])
    ax.axis("off")
    ax.set_ylim(-0.5, 2.5)
    ax.set_xlim(0, len(revisions))
    for j, (count, title, color) in enumerate(
        zip(
            outcomes,
            (
                "Public check rejected",
                "Public pass, full suite failed",
                "Verified repair",
            ),
            (DIM, ORANGE, TEAL),
        )
    ):
        y = 2 - j
        ax.barh(y, count, color=color, height=0.5)
        ax.text(
            0.24, y, str(count), va="center", color="white", fontsize=11, weight="bold"
        )
        ax.text(0, y + 0.34, title, color=INK, va="bottom", fontsize=11)
    label(
        0.04,
        0.12,
        "Routing starts low when a targeted regression is available and allows one high-effort revision after failure.",
        11,
        DIM,
    )
    label(
        0.04,
        0.065,
        "The other 23 issues start high. Cost includes failed attempts. Public checks and grading use local compute.",
        11,
        DIM,
    )
    fig.savefig(data / "verification-depth.png", dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    plot(DATA)
