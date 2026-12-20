"""Show which paired repairs got cheaper when less of each Bash result was kept."""

from bundle_plot import INK, MUTED, RULE, LESS, MORE, plt
from limit_report import DATA, load

REPOS = {
    "django": "Django",
    "sphinx-doc": "Sphinx",
    "pytest-dev": "pytest",
    "sympy": "SymPy",
}


def draw(rows, out):
    base, short = (
        {r["task"]: r for r in rows if r["arm"] == arm} for arm in ("stock", "short")
    )
    tasks = sorted(base, key=lambda t: (t.split("__")[0], int(t.rsplit("-", 1)[1])))
    fig, ax = plt.subplots(figsize=(12.5, 7.7))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set(xlim=(0, 120), ylim=(-2, 16.3))
    ax.axis("off")

    def label(x, y, s, size=10, color=INK, align="left", **options):
        ax.text(x, y, s, ha=align, va="center", fontsize=size, color=color, **options)

    label(
        1,
        15.4,
        "Does showing less Bash output make repairs cheaper?",
        18,
        weight="bold",
    )
    label(
        1,
        14.55,
        "DeepSeek 1214 Standard   /   FreeHand compact-both   /   Low effort   /   12 issues selected for large initial reads",
        11,
        MUTED,
    )
    label(
        1,
        13.66,
        "40,000 → 6,000 characters per result. Each row compares two fresh attempts. Estimated spend includes failures.",
        10,
        MUTED,
    )
    for x, s in [
        (1, "Issue"),
        (24, "Clipped¹"),
        (37, "Requests"),
        (49, "Output²"),
        (71, "Tool bytes"),
        (94, "Est. cost"),
        (113, "Verified"),
    ]:
        label(x, 12.42, s, align="left" if x == 1 else "center", weight="bold")
    for x in (61, 83):
        ax.axvline(x, ymin=0.082, ymax=0.758, color=RULE, lw=1)
    for i, task in enumerate(tasks):
        a, b = base[task], short[task]
        y = 11.4 - i
        if i % 3 == 0:
            ax.plot([1, 119], [y + 0.53] * 2, color=RULE)
        label(1, y, f"{REPOS[task.split('__')[0]]} {task.rsplit('-', 1)[1]}")
        label(24, y, f"{a['clipped']} → {b['clipped']}", align="center")
        label(37, y, f"{a['requests']} → {b['requests']}", align="center")
        label(
            49,
            y,
            f"{a['output'] / 1000:.1f} → {b['output'] / 1000:.1f}",
            9,
            align="center",
        )
        for x, key in [(61, "tool_bytes"), (83, "usd")]:
            high = max(a[key], b[key])
            color = LESS if b[key] < a[key] else MORE
            ax.plot(
                [x, x + 10 * a[key] / high],
                [y + 0.095] * 2,
                color="#adbcc8",
                lw=4,
                solid_capstyle="butt",
            )
            ax.plot(
                [x, x + 10 * b[key] / high],
                [y - 0.095] * 2,
                color=color,
                lw=4,
                solid_capstyle="butt",
            )
            label(
                x + 17.6,
                y,
                f"{100 * (b[key] / a[key] - 1):+.0f}%",
                color=color,
                align="right",
                weight="bold",
            )
        label(
            113,
            y,
            " → ".join("Yes" if item["passed"] else "No" for item in (a, b)),
            align="center",
        )
    label(
        1,
        -0.77,
        "Bars compare amounts within each pair. The grey bar is stock. The shorter limit is teal when it reduces the amount and orange when it increases it.",
        9,
        MUTED,
    )
    label(
        1,
        -1.47,
        "¹ Bash results clipped at the assigned limit.    ² Thousands of model output tokens, including reasoning. Tool bytes cover all Bash results.",
        9,
        MUTED,
    )
    fig.savefig(out, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    draw(load(DATA), DATA.with_suffix(".png"))
