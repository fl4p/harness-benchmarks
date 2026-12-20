"""Summarize the four FreeHand routes from the audited, per-attempt tuning exports."""

import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import json
from pathlib import Path
from statistics import median

from paired_stats import DATA, write_csv
from price import price

NAMES = {
    "astra": "Astra 6.3",
    "ultra": "DeepSeek 1214 Ultrafast",
    "luna": "GPT-6 Luna",
    "glm": "GLM-5.3-Flash",
}
LABELS = {
    "base": "Baseline",
    "quiet": "Status off",
    "batch": "Batch tools",
    "brief": "Brief answer",
    "low": "Low effort",
}


def label(variant):
    return " + ".join(LABELS[s] for s in variant.split("+"))


def load(data, model, sample):
    stem = f"tune-{model}-{sample}"
    manifest = json.loads((data / (stem + "-manifest.json")).read_text())
    with (data / (stem + ".csv")).open() as f:
        rows = list(csv.DictReader(f))
    groups = defaultdict(list)
    for job, row in zip(manifest["plan"], rows, strict=True):
        if any(str(v) != row[k] for k, v in job.items()) or row["model"] != model:
            raise ValueError(f"{stem}: plan mismatch")
        if (
            row["grade"] not in ("pass", "fail", "invalid")
            or not row["usd"]
            or Decimal(row["usd"]) != Decimal(price(row)["usd"])
        ):
            raise ValueError(f"{stem}: unverified result or price")
        groups[row["variant"]].append(row)
    tasks = set(r["task"] for r in rows)
    expected = Counter((task, str(i)) for task in tasks for i in range(1, 4))
    count = {"original": 30, "new": 15, "dsdig": 4}[sample]
    if len(tasks) != count or set(groups) != set(manifest["settings"]):
        raise ValueError(f"{stem}: incomplete coverage")
    for group in groups.values():
        if Counter((r["task"], r["repeat"]) for r in group) != expected:
            raise ValueError(f"{stem}: missing or duplicate repetition")
    return manifest, groups


def summarize(model, sample, variant, rows):
    def total(k):
        return sum(int(r[k]) for r in rows)

    passed = sum(r["grade"] == "pass" for r in rows)
    usd = sum(Decimal(r["usd"]) for r in rows)
    wall = sum(float(r["wall_s"]) for r in rows)
    if passed == 0:
        raise ValueError("Cost per solve undefined without passes")
    return dict(
        model=model,
        sample=sample,
        variant=variant,
        attempts=len(rows),
        passed=passed,
        invalid=sum(r["grade"] == "invalid" for r in rows),
        public_passed=sum(r["public"] == "pass" for r in rows),
        hidden_misses=sum(
            r["public"] == "pass" and r["hidden"] == "fail" for r in rows
        ),
        all_three=sum(
            n == 3
            for n in Counter(r["task"] for r in rows if r["grade"] == "pass").values()
        ),
        cost_usd=usd,
        wall_s=round(wall, 3),
        usd_per_pass=round(usd / passed, 9),
        seconds_per_pass=round(wall / passed, 4),
        median_s=round(median(float(r["wall_s"]) for r in rows), 4),
        tools=total("tools"),
        requests=total("requests"),
        inputs=total("inputs"),
        cached=total("cached"),
        output=total("output"),
        reasoning=total("reasoning"),
        model_s=round(sum(float(r["model_s"]) for r in rows), 3),
        tool_s=round(sum(float(r["tool_sum_s"]) for r in rows), 3),
        incomplete_usage=sum(r["incomplete_usage"] == "True" for r in rows),
    )


def collect(data, samples=("original", "new")):
    fingerprints = {}
    summary = []
    for model in NAMES:
        for sample in samples:
            m, groups = load(data, model, sample)
            if fingerprints.setdefault(sample, m["fixtures"]) != m["fixtures"]:
                raise ValueError("Different tasks across models")
            for variant, rows in groups.items():
                summary.append(summarize(model, sample, variant, rows))
    return summary


def plot(rows, dest, sample="new"):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import NullLocator

    groups = defaultdict(list)
    for r in rows:
        if r["sample"] == sample and (r["variant"] == "base" or "+" in r["variant"]):
            groups[r["model"]].append(r)

    def baseline_cost(model):
        return next(r["usd_per_pass"] for r in groups[model] if r["variant"] == "base")

    order = sorted(groups, key=baseline_cost)
    dsdig = sample == "dsdig"
    ink = "#182d38"
    gray = "#536675"
    teal = "#006d73"
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.5 if dsdig else 6.65), sharey=True)
    fig.subplots_adjust(left=0.357, right=0.965, top=0.75, bottom=0.18, wspace=0.31)
    fig.text(
        0.028,
        0.924,
        "FreeHand workers on four dsdig Python problems"
        if dsdig
        else "FreeHand workers on 15 coding problems",
        size=21,
        weight="bold",
        color=ink,
    )
    fig.text(
        0.028,
        0.861,
        "Three runs per task and setting. Both metrics include failed attempts. Lower values are better.",
        size=12,
        color=gray,
    )
    fig.text(0.028, 0.79, "Model and setting", size=11, color=ink, weight="bold")
    fig.text(0.314, 0.79, "Passes", ha="right", size=11, color=ink, weight="bold")
    for ax, title in zip(
        axes, ["Estimated API cost per solve", "Worker time per solve"]
    ):
        ax.set_title(title, fontsize=12, weight="bold", pad=16, color=ink)
        ax.set_yticks([])
        ax.spines[:].set_visible(False)
        ax.grid(axis="x", color="#e8ecef", lw=0.8)
        ax.tick_params(axis="x", length=0, pad=7, labelcolor=gray)
    axes[0].set_xscale("log")
    axes[0].xaxis.set_minor_locator(NullLocator())
    axes[0].set_xticks(
        [0.0005, 0.002, 0.01, 0.05],
        ["$0.0005", "$0.002", "$0.01", "$0.05"],
    )
    axes[0].set_xlim(0.00023, 0.23)
    max_time = max(r["seconds_per_pass"] for group in groups.values() for r in group)
    axes[1].set_xlim(0, max_time * 1.25)

    def line(x, y, s, c=ink, bold=False, align="left"):
        axes[0].text(
            x,
            y,
            s,
            ha=align,
            va="center",
            fontsize=10,
            color=c,
            fontweight="bold" if bold else "normal",
            transform=axes[0].get_yaxis_transform(),
            clip_on=False,
        )

    y = 0
    for model in order:
        line(-1.25, y, NAMES[model], ink, True)
        y += 1
        for row in sorted(groups[model], key=lambda r: r["variant"] != "base"):
            c = gray if row["variant"] == "base" else teal
            line(-1.21, y, label(row["variant"]), c)
            line(-0.165, y, f"{row['passed']}/{row['attempts']}", c, False, "right")
            for ax, x, txt in (
                (axes[0], float(row["usd_per_pass"]), f"${row['usd_per_pass']:.5f}"),
                (axes[1], row["seconds_per_pass"], f"{row['seconds_per_pass']:.2f} s"),
            ):
                ax.plot(x, y, "o", color=c, markersize=7)
                ax.annotate(
                    txt,
                    (x, y),
                    xytext=(8, 0),
                    textcoords="offset points",
                    va="center",
                    color=c,
                    size=10,
                )
            y += 1
        y += 0.3
    axes[0].set_ylim(y - 0.58, -0.52)
    fig.text(
        0.028,
        0.051,
        "Cost uses a log scale. Each worker repaired code that processes numeric chart traces. All four models ran concurrently."
        if dsdig
        else "Cost uses a log scale. Each second row combines the two changes selected on the original 30 tasks. Routes ran in separate batches.",
        size=10,
        color=gray,
    )
    fig.savefig(dest, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--plot", action="store_true")
    parser.add_argument(
        "--dsdig", action="store_true", help="Summarize the separate dsdig sample"
    )
    args = parser.parse_args()
    records = collect(args.data, ("dsdig",)) if args.dsdig else collect(args.data)
    stem = "worker-dsdig" if args.dsdig else "worker-models"
    write_csv(args.data / (stem + ".csv"), records)
    if args.plot:
        plot(records, args.data / (stem + ".png"), "dsdig" if args.dsdig else "new")
