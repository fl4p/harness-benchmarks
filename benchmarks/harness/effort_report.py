"""Recompute the interleaved DeepSeek deadline and effort comparison offline."""

import argparse
from collections import defaultdict
import csv
from decimal import Decimal
from itertools import combinations
import json
from pathlib import Path
import random
from statistics import median

import effort_run as exp
from model_comparison import summarize
from paired_export import check
from paired_stats import DATA, sign_test, write_csv
from price import price

NAMES = {"direct": "Standard", "ultra": "Ultrafast"}


def validate(m, rows):
    baseline = json.loads((DATA / "history-standard-manifest.json").read_text())
    check(m["calibration"] == baseline["calibration"], "historical fixtures changed")
    check(m["models"] == exp.ROUTES and m["settings"] == exp.settings(), "settings")
    check(
        m["issues"] == exp.history.ISSUES and m["rules"] == exp.history.RULES, "prompts"
    )
    check(
        m["timeout"] == exp.DEADLINES[-1] and m["deadlines"] == list(exp.DEADLINES),
        "deadlines",
    )
    check(
        m["plan"] == exp.schedule(m["seed"]) and len(rows) == 360, "incomplete matrix"
    )
    for j, r in zip(m["plan"], rows, strict=True):
        check(all(str(v) == r[k] for k, v in j.items()), "assignment mismatch")
        check(Decimal(r["usd"]) == Decimal(price(r)["usd"]), "price mismatch")
        wall = float(r["wall_s"])
        check(
            0 < wall and abs(float(r["end_s"]) - float(r["start_s"]) - wall) <= 1,
            "clock gap",
        )
        if r["grade"] == "timeout":
            check(
                int(r["rc"]) == 124
                and wall >= m["timeout"]
                and r["public"] == r["hidden"] == "not_run",
                "timeout evidence",
            )
        else:
            check(int(r["rc"]) == 0 and wall <= m["timeout"], "unexpected exit")
            if r["grade"] == "invalid":
                check(
                    r["hidden"] in ("collection_error", "not_run"), "invalid submission"
                )
            else:
                check(
                    r["grade"] in ("pass", "fail")
                    and {r["public"], r["hidden"]} <= {"pass", "fail"}
                    and (r["grade"] == "pass")
                    == (r["public"] == r["hidden"] == "pass"),
                    "grade",
                )
        errors = [int(r[k]) for k in ("rejected_429", "stream_errors", "server_errors")]
        check(
            min(errors) >= 0
            and r["incomplete_usage"] == str(r["grade"] == "timeout" or any(errors)),
            "usage status",
        )
        check(
            int(r["requests"]) > 0
            and 0 <= int(r["reasoning"]) <= int(r["output"])
            and int(r["output"]) > 0,
            "usage",
        )


def load(data):
    m = json.loads((data / "effort-manifest.json").read_text())
    with (data / "effort.csv").open() as f:
        rows = list(csv.DictReader(f))
    validate(m, rows)
    return rows


def by_deadline(rows, seconds):
    return sum(r["grade"] == "pass" and float(r["wall_s"]) <= seconds for r in rows)


def aggregate(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["model"], r["effort"]].append(r)
    results = []
    for (model, effort), g in sorted(groups.items()):
        s = summarize(model, "history", effort, g)
        s.update({f"by_{t}s": by_deadline(g, t) for t in exp.DEADLINES})
        s["timeouts"] = sum(r["grade"] == "timeout" for r in g)
        s["ever_passed"] = len({r["task"] for r in g if r["grade"] == "pass"})
        for field in ("server_errors", "stream_errors", "rejected_429"):
            s[field] = sum(int(r[field]) for r in g)
        for field in (
            "successful_model_s",
            "successful_first_s",
            "failed_model_s",
            "retry_gap_s",
        ):
            s[field] = round(sum(float(r[field]) for r in g), 3)
        s["cache_pct"] = round(100 * s["cached"] / s["inputs"], 2)
        s["thinking_pct"] = round(100 * s["reasoning"] / s["output"], 2)
        s["mean_first_s"] = round(s["successful_first_s"] / s["requests"], 3)
        stream = s["successful_model_s"] - s["successful_first_s"]
        check(stream > 0, "invalid response duration")
        s["output_per_stream_s"] = round(s["output"] / stream, 2)
        s["extra_worker_s_after_480"] = round(
            sum(max(0, float(r["wall_s"]) - 480) for r in g), 3
        )
        results.append(s)
    return sorted(results, key=lambda s: s["seconds_per_pass"])


def task_rows(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["task"], r["model"], r["effort"]].append(r)
    results = []
    for (task, model, effort), g in sorted(groups.items()):
        results.append(
            dict(
                task=task,
                model=model,
                effort=effort,
                passes=by_deadline(g, 900),
                median_s=median(float(r["wall_s"]) for r in g),
                wall_s=round(sum(float(r["wall_s"]) for r in g), 3),
                usd=sum(Decimal(r["usd"]) for r in g),
                **{f"by_{t}s": by_deadline(g, t) for t in exp.DEADLINES},
            )
        )
    return results


def contrasts(tasks):
    """Match issues across arms. Keep all three repetitions in each sampled issue."""
    grouped = defaultdict(dict)
    for r in tasks:
        grouped[r["model"], r["effort"]][r["task"]] = r
    results = []
    for a, b in combinations(sorted(grouped), 2):
        pairs = [(grouped[a][k], grouped[b][k]) for k in sorted(exp.history.ISSUES)]
        deltas = [x["passes"] - y["passes"] for x, y in pairs]
        wins = sum(d > 0 for d in deltas)
        losses = sum(d < 0 for d in deltas)
        values = [
            (
                r["passes"],
                float(r["usd"]),
                r["wall_s"],
                s["passes"],
                float(s["usd"]),
                s["wall_s"],
            )
            for r, s in pairs
        ]

        def metrics(sample):
            pa, ca, ta, pb, cb, tb = map(sum, zip(*sample, strict=True))
            check(min(pa, pb, ca, cb, ta, tb) > 0, "undefined per-pass comparison")
            return (100 * (pa - pb) / 60, (ca / pa) / (cb / pb), (ta / pa) / (tb / pb))

        rng = random.Random(9105)
        draws = [metrics(rng.choices(values, k=len(values))) for _ in range(10000)]
        item = dict(
            a="-".join(a),
            b="-".join(b),
            wins=wins,
            losses=losses,
            ties=len(pairs) - wins - losses,
            sign_p=sign_test(wins, losses),
            faster_medians=sum(x["median_s"] < y["median_s"] for x, y in pairs),
        )
        for field, estimate, boot in zip(
            ("pass_delta_pp", "cost_ratio", "time_ratio"),
            metrics(values),
            zip(*draws),
            strict=True,
        ):
            ordered = sorted(boot)
            item[field] = round(estimate, 5)
            item[field + "_lo"] = round(ordered[249], 5)
            item[field + "_hi"] = round(ordered[9749], 5)
        results.append(item)
    return results


def plot(summary, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import StrMethodFormatter

    ink, subtle = "#142c3e", "#486276"
    colors = {"ultra": "#225cb2", "direct": "#00766d"}
    fig = plt.figure(figsize=(14, 7.2))
    fig.text(
        0.045,
        0.91,
        "DeepSeek 1214 on 20 historical Python fixes",
        weight="bold",
        size=21,
        color=ink,
    )
    fig.text(
        0.045,
        0.85,
        "FreeHand   /   60 attempts per setting   /   Three repetitions per issue   /   15-minute limit",
        size=12,
        color=subtle,
    )
    fig.text(
        0.045, 0.75, "Verified fixes by deadline", weight="bold", size=14, color=ink
    )
    fig.text(
        0.045,
        0.704,
        "Counts out of 60, sorted by worker time per fix",
        size=10.5,
        color=subtle,
    )
    fig.text(
        0.63, 0.75, "Cost and time per verified fix", weight="bold", size=14, color=ink
    )
    fig.text(0.63, 0.704, "Lower left is faster and cheaper", size=10.5, color=subtle)
    ax = fig.add_axes([0.045, 0.17, 0.505, 0.43])
    ax.set_xlim(0, 10)
    ax.set_ylim(6, 0)
    ax.axis("off")
    columns = [
        (0.06, "Route"),
        (2.15, "Effort"),
        (3.83, "2 min"),
        (4.83, "4 min"),
        (5.83, "8 min"),
        (6.83, "15 min"),
        (8.15, "USD"),
        (9.47, "Sec"),
    ]
    for x, label in columns:
        ax.text(
            x,
            -0.25,
            label,
            ha="left" if x < 3 else "center",
            color=subtle,
            size=10,
            weight="bold",
        )
    panel = fig.add_axes([0.645, 0.216, 0.31, 0.422])
    panel.set_xlabel("Estimated USD", color=ink, labelpad=9)
    panel.set_ylabel("Worker seconds", color=ink, labelpad=9)
    panel.set_axisbelow(True)
    panel.spines[:].set_visible(False)
    panel.tick_params(length=0, pad=6, colors=subtle)
    panel.grid(color="#dde6ed")
    panel.xaxis.set_major_formatter(StrMethodFormatter("${x:.2f}"))
    panel.set_xlim(0, 1.22 * max(float(s["usd_per_pass"]) for s in summary))
    panel.set_ylim(0, 1.2 * max(s["seconds_per_pass"] for s in summary))
    for i, s in enumerate(summary):
        k = s["model"]
        y = i + 0.5
        col = colors[k]
        ax.axhline(i, color="#dae4eb", lw=0.8)
        ax.text(
            0.06, y, NAMES[k], ha="left", va="center", weight="bold", color=col, size=11
        )
        ax.text(2.15, y, s["variant"], ha="left", va="center", color=ink, size=11)
        for j, t in enumerate(exp.DEADLINES):
            n = s[f"by_{t}s"]
            x = columns[j + 2][0]
            ax.add_patch(
                plt.Rectangle(
                    (x - 0.48, i + 0.04),
                    0.96,
                    0.92,
                    facecolor=col,
                    alpha=0.065 + 0.31 * (n / 60) ** 2,
                )
            )
            ax.text(
                x,
                y,
                n,
                ha="center",
                va="center",
                weight="bold" if j == 3 else "normal",
                size=11,
                color=ink,
            )
        ax.text(
            8.15,
            y,
            f"${s['usd_per_pass']:.4f}",
            ha="center",
            va="center",
            color=ink,
            size=11,
        )
        ax.text(
            9.47,
            y,
            f"{s['seconds_per_pass']:.1f}",
            ha="center",
            va="center",
            color=ink,
            size=11,
        )
        xy = (float(s["usd_per_pass"]), s["seconds_per_pass"])
        panel.scatter(*xy, s=115, color=col, ec="white", lw=1.5)
        panel.annotate(
            s["variant"],
            xy,
            xytext=(0, 12),
            textcoords="offset points",
            ha="center",
            weight="bold",
            size=11,
            color=col,
        )
    fig.text(
        0.045,
        0.053,
        "Time and reported token costs include failed attempts. Unreported usage on interrupted calls is excluded.",
        size=10,
        color=subtle,
    )
    fig.savefig(path, dpi=155)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    rows = load(args.data)
    results = aggregate(rows)
    tasks = task_rows(rows)
    for name, records in [
        ("summary", results),
        ("tasks", tasks),
        ("contrasts", contrasts(tasks)),
    ]:
        write_csv(args.data / f"effort-{name}.csv", records)
    if args.plot:
        plot(results, args.data / "effort.png")


if __name__ == "__main__":
    main()
