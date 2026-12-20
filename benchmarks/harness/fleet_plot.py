"""Generate the concurrency curve and review comparison from the audited tables."""

import csv
from paired_stats import DATA


def read(name):
    with (DATA / name).open() as f:
        return list(csv.DictReader(f))


def plot():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    rows = read("fleet-summary.csv")
    windows = read("fleet-windows.csv")
    policies = [r for r in read("loop-summary.csv") if r["sample"] == "all"]
    ink, sub, blue, teal = "#142e41", "#506979", "#2459a7", "#00796b"
    fig = plt.figure(figsize=(14, 7))

    def title(x, y, text, size=13, color=ink, bold=True):
        fig.text(
            x, y, text, fontsize=size, color=color, weight="bold" if bold else "normal"
        )

    title(
        0.045,
        0.908,
        "DeepSeek 1214 Standard high   /   Worker queues and patch review",
        21,
    )
    title(
        0.045,
        0.852,
        "Two workloads with independent tests   •   16 December 2026",
        12,
        sub,
        False,
    )
    title(0.045, 0.753, "FreeHand throughput on 45 short tasks")
    title(
        0.045,
        0.699,
        "Each gray line shows one run. Blue combines both runs.",
        10.7,
        sub,
        False,
    )
    title(0.545, 0.753, "Pi and FreeHand on 24 historical bugs")
    title(
        0.545,
        0.699,
        "72 drafts each. One review and at most one revision.",
        10.7,
        sub,
        False,
    )
    a = fig.add_axes([0.09, 0.205, 0.36, 0.43])
    a.set_xticks(range(len(rows)), [r["width"] for r in rows])
    a.set_xlabel("Maximum concurrent workers", labelpad=9, color=ink)
    a.set_ylabel("Verified fixes per minute", labelpad=8, color=ink)
    a.grid(axis="y", color="#dce6ed")
    a.set_axisbelow(True)
    a.spines[:].set_visible(False)
    a.tick_params(length=0, pad=8, colors=sub)
    a.yaxis.set_major_locator(MaxNLocator(6))
    for rep in ("1", "2"):
        values = [
            float(
                next(
                    b["fixes_min"]
                    for b in windows
                    if b["repeat"] == rep and b["width"] == r["width"]
                )
            )
            for r in rows
        ]
        a.plot(range(len(rows)), values, "o--", lw=1.5, color="#9bafc0", ms=5)
    means = [float(r["fixes_min"]) for r in rows]
    a.set_ylim(0, 1.35 * max(means))
    a.set_xlim(-0.35, len(rows) - 0.6)
    a.plot(range(len(rows)), means, color=blue, lw=2.8, marker="o", ms=8)
    for i, y in enumerate(means):
        a.annotate(
            f"{y:.1f}",
            (i, y),
            xytext=(0, 16 if i < len(rows) - 1 else 24),
            textcoords="offset points",
            ha="center",
            color=blue,
            weight="bold",
        )
    p = fig.add_axes([0.545, 0.17, 0.427, 0.47])
    p.set_xlim(0, 10.4)
    p.set_ylim(4.5, -0.5)
    p.axis("off")
    for x, label in [
        (0, "Worker"),
        (4.6, "Verified / 72"),
        (7.5, "USD / fix"),
        (9.6, "Sec / fix"),
    ]:
        p.text(
            x,
            -0.27,
            label,
            ha="left" if x == 0 else "center",
            color=sub,
            weight="bold",
            size=10,
        )
    for i, client in enumerate(("freehand", "pi")):
        for j, stage in enumerate(("draft", "final")):
            r = next(
                r for r in policies if r["client"] == client and r["stage"] == stage
            )
            y = 0.45 + 2.12 * i + 0.88 * j
            col = teal if i == 0 else blue
            p.text(
                0,
                y,
                "FreeHand" if i == 0 else "Pi",
                color=ink,
                weight="bold",
                va="center",
                size=10.4,
            )
            p.text(
                0,
                y + 0.29,
                "Draft" if j == 0 else "Reviewed",
                color=sub,
                va="center",
                size=9.6,
            )
            p.barh(y + 0.11, 3.55, left=2.25, height=0.39, color="#e9eff3")
            p.barh(
                y + 0.11,
                3.55 * int(r["passed"]) / int(r["attempts"]),
                left=2.25,
                height=0.39,
                color=col,
                alpha=0.52 if not j else 1,
            )
            p.text(
                6.1,
                y + 0.11,
                r["passed"],
                ha="center",
                va="center",
                weight="bold",
                color=col,
            )
            p.text(
                7.5,
                y + 0.11,
                f"${float(r['usd_per_pass']):.4f}"
                + ("*" if r["pricing"] == "partial" else ""),
                ha="center",
                va="center",
                color=ink,
            )
            p.text(
                9.6,
                y + 0.11,
                f"{float(r['seconds_per_pass']):.0f}",
                ha="center",
                va="center",
                color=ink,
            )
    p.axhline(2.07, color="#dce6ed", lw=1)
    title(
        0.045,
        0.044,
        "* Costs use reported tokens only. Some interrupted calls lack usage. Both costs and elapsed time include unsuccessful attempts.",
        10.2,
        sub,
        False,
    )
    fig.savefig(DATA / "fleet.png", dpi=152, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    plot()
