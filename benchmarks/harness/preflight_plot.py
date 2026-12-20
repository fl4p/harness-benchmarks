"""Draw primary quality and separately labelled cost sensitivity from report JSON."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from boundary_report import require

INK = "#162d3d"
MUTED = "#506575"
PALETTE = ("#00796b", "#3968ac", "#925491", "#b4541b")
ROWS = [
    ("gain", "Benefit score"),
    ("difficulty", "Difficulty score"),
    ("low", "Always low"),
    ("scope", "Scope label"),
]


def measure(group, policy, key):
    comparison = group["scope"] if policy == "scope" else group["paired"][policy]
    metric = comparison["intervals"]["task_cluster"]["metrics"][key]
    require(
        not metric["undefined_draws"] and metric["defined_draws"] == 10_000,
        "incomplete intervals",
    )
    return comparison["comparison"][key], *metric["interval_95"]


def draw(fresh, field, out):
    study = fresh, field["code"]
    sensitivity = (
        fresh["sensitivity"]["uninterrupted_pairs"],
        field["sensitivity"]["uninterrupted_pairs"]["code"],
    )
    require(
        [g["attempt_pairs"] for g in study] == [236, 63]
        and [g["attempt_pairs"] for g in sensitivity] == [231, 62],
        "unexpected coverage",
    )
    fig, axes = plt.subplots(1, 2, figsize=(12, 6.6), dpi=160)
    fig.subplots_adjust(left=0.208, right=0.927, top=0.76, bottom=0.19, wspace=0.28)
    fig.text(
        0.045,
        0.923,
        "When does lower effort pay off?",
        size=21,
        weight="bold",
        color=INK,
    )
    fig.text(
        0.045,
        0.875,
        "FreeHand compact-both  /  DeepSeek 1214 Standard  /  differences from always high",
        size=11,
        color=MUTED,
    )
    parts = [
        (study, "pass_diff_pp", "Verified repairs", "percentage points", -3, "pp"),
        (
            sensitivity,
            "usd_per_verified_change_pct",
            "Cost per verified repair",
            "percent, uninterrupted pairs only",
            -15,
            "%",
        ),
    ]
    for j, (ax, (groups, key, title, subtitle, target, unit)) in enumerate(
        zip(axes, parts)
    ):
        ax.set_ylim(-0.6, 8.05)
        for side in ax.spines.values():
            side.set_visible(False)
        ax.text(
            0, 1.096, title, transform=ax.transAxes, color=INK, weight="bold", size=13
        )
        ax.text(0, 1.037, subtitle, transform=ax.transAxes, color=MUTED, size=10)
        ax.axvline(0, color="#8295A1", lw=1, zorder=1)
        ax.axvline(target, color="#977225", lw=1.3, ls=(0, (3, 3)), zorder=1)
        ax.axhline(4.24, color="#dce4e8", lw=0.9)
        for idx, group in enumerate(groups):
            top = 7 if not idx else 3
            if j == 0:
                ax.text(
                    -0.5,
                    top + 0.65,
                    "REPAIR ISSUES" if idx == 0 else "RECONSTRUCTED CODE",
                    transform=ax.get_yaxis_transform(),
                    size=9,
                    weight="bold",
                    color=MUTED,
                )
            for i, (policy, label) in enumerate(ROWS[: 3 + idx]):
                y = top - i
                value, lo, hi = measure(group, policy, key)
                color = PALETTE[i]
                ax.plot(
                    [lo, hi],
                    [y, y],
                    color=color,
                    lw=2.7,
                    solid_capstyle="round",
                    zorder=2,
                )
                ax.scatter(
                    [value], [y], color=color, s=64, edgecolors="white", lw=1, zorder=3
                )
                txt = f"{value:+.1f}" if abs(value) >= 0.05 else "0.0"
                ax.text(
                    1.015,
                    y,
                    txt.replace("-", "−") + unit,
                    transform=ax.get_yaxis_transform(),
                    va="center",
                    size=9.6,
                    color=INK,
                    weight="bold",
                )
                if j == 0:
                    ax.text(
                        -0.5,
                        y,
                        label,
                        transform=ax.get_yaxis_transform(),
                        va="center",
                        size=10.4,
                        color=INK,
                    )
        ax.set_yticks([])
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.tick_params(axis="x", labelsize=9, colors=MUTED, length=0)
        ax.grid(axis="x", color="#e8edef", linewidth=0.7)
        ax.set_axisbelow(True)
        ax.margins(x=0.06)
    fig.text(
        0.045,
        0.093,
        "Lines show 95% paired bootstrap intervals grouped by task. Dashed targets are −3 points for quality and −15% for cost.",
        size=9.6,
        color=MUTED,
    )
    fig.text(
        0.045,
        0.052,
        "Quality includes all 236 repairs and 63 runs of 21 code tasks. Cost excludes 5 repair pairs and 1 code pair with relay errors.",
        size=9.6,
        color=MUTED,
    )
    fig.savefig(out, facecolor="white", bbox_inches="tight", pad_inches=0.21)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fresh", type=Path)
    p.add_argument("field", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    draw(json.loads(a.fresh.read_text()), json.loads(a.field.read_text()), a.out)
