"""Recompute the historical dsdig study from anonymized attempt rows."""

import argparse
from collections import Counter
import csv
from decimal import Decimal
from itertools import combinations
import json
from pathlib import Path
import random
from statistics import median

from history_cases import ISSUES
from model_comparison import NAMES, summarize
from paired_export import check
from paired_stats import DATA, sign_test, write_csv
from price import price


def load(data, stem="history", models=NAMES):
    m = json.loads((data / f"{stem}-manifest.json").read_text())
    with (data / f"{stem}.csv").open() as f:
        rows = list(csv.DictReader(f))
    expected = Counter(
        (k, t, str(n)) for k in models for t in ISSUES for n in range(1, 4)
    )
    check(
        Counter((r["model"], r["task"], r["repeat"]) for r in rows) == expected,
        "incomplete matrix",
    )
    check(m["issues"] == ISSUES, "issue mismatch")
    for j, r in zip(m["plan"], rows, strict=True):
        check(all(r[k] == str(v) for k, v in j.items()), "plan mismatch")
        check(Decimal(r["usd"]) == Decimal(price(r)["usd"]), "price mismatch")
        check(
            r["grade"] in ("pass", "fail", "invalid", "timeout"),
            "unverified submission",
        )
        check(
            (r["grade"] == "pass") == (r["public"] == r["hidden"] == "pass"),
            "inconsistent grade",
        )
        check(
            abs(float(r["end_s"]) - float(r["start_s"]) - float(r["wall_s"])) <= 1,
            "clock gap",
        )
    return m, rows


def standard_rows(data, baseline):
    """Keep the original matrix separate. Require the same issues and run settings."""
    import history_run as runner

    m, rows = load(data, "history-standard", runner.STANDARD)
    for key in ("seed", "jobs", "runtime", "timeout", "rules", "issues", "calibration"):
        check(m[key] == baseline[key], f"Standard mismatch in {key}")
    check(
        m["models"] == runner.STANDARD
        and baseline["models"]["ultra"] == runner.run.ULTRA
        and m["settings"] == {"direct": baseline["settings"]["ultra"]}
        and m["settings"]["direct"]["effort"] == "max",
        "route or profile mismatch",
    )
    check(
        baseline["plan"] == runner.schedule(m["seed"])
        and m["plan"] == runner.schedule(m["seed"], standard=True),
        "unmatched schedule",
    )
    # Accept the recorded transition that added --standard, or a fresh matched pair.
    before, after = baseline["hashes"].copy(), m["hashes"].copy()
    versions = before.pop("history_run.py"), after.pop("history_run.py")
    check(
        before == after
        and set(m["hashes"]) == runner.hashes().keys()
        and (
            versions[0] == versions[1]
            or versions
            == (
                "a30fbd955e30fe72bae3766be1b476d6bfaadc9721dd05f7ff9e330bda370460",
                "9df8bda5846ef24f5c8c16e9c4ed3e34385142cd1f70d1a074f8dede17d2ad39",
            )
        ),
        "shared code mismatch",
    )
    for r in rows:
        timeout = r["grade"] == "timeout"
        check(
            (int(r["rc"]) == 124 and float(r["wall_s"]) >= m["timeout"])
            if timeout
            else int(r["rc"]) == 0,
            "unexpected exit",
        )
        errors = sum(
            int(r[k]) for k in ("rejected_429", "server_errors", "stream_errors")
        )
        check(r["incomplete_usage"] == str(timeout or bool(errors)), "usage status")
    return rows


def aggregate(rows, models=NAMES):
    results = []
    for k in models:
        group = [r for r in rows if r["model"] == k]
        s = summarize(k, "history", "base", group)
        count = Counter(r["task"] for r in group if r["grade"] == "pass")
        s.update(
            ever_passed=len(count),
            missing_python=sum(r["missing_python"] == "True" for r in group),
            no_edit=sum(r["changed"] == "0" for r in group),
            multi_file=sum(int(r["changed"] or 0) > 1 for r in group),
            recovered=sum(r["recovered"] == "True" for r in group),
            first_token_s=round(
                sum(float(r["first_s"]) for r in group if r["first_s"]), 3
            ),
            no_first=sum(not r["first_s"] for r in group),
        )
        if "direct" in models:
            s.update(
                timeouts=sum(r["grade"] == "timeout" for r in group),
                server_errors=sum(int(r["server_errors"]) for r in group),
                stream_errors=sum(int(r["stream_errors"]) for r in group),
                rejected_429=sum(int(r["rejected_429"]) for r in group),
            )
            if k == "direct":
                for field in (
                    "successful_model_s",
                    "successful_first_s",
                    "failed_model_s",
                    "retry_gap_s",
                ):
                    s[field] = round(sum(float(r[field]) for r in group), 3)
            elif not s["incomplete_usage"] and not s["no_first"]:
                s.update(
                    successful_model_s=s["model_s"],
                    successful_first_s=s["first_token_s"],
                    failed_model_s=0,
                    retry_gap_s=0,
                )
            if "successful_model_s" in s:
                streaming = s["successful_model_s"] - s["successful_first_s"]
                check(
                    0 < streaming <= s["successful_model_s"], "invalid streaming time"
                )
                s["output_per_stream_s"] = round(s["output"] / streaming, 2)
        results.append(s)
    return sorted(results, key=lambda s: s["usd_per_pass"])


def task_rows(m, rows, models=NAMES):
    data = []
    for c in m["calibration"]:
        name = c["name"]
        r = dict(
            task=name,
            parent=c["parent"][:7],
            fix=c["fix"][:7],
            tests=len(c["fixed"]["hidden"]),
            failed_before=sum(s == "failed" for s in c["bad"]["hidden"].values()),
        )
        for model in models:
            group = [a for a in rows if a["model"] == model and a["task"] == name]
            r[model] = sum(a["grade"] == "pass" for a in group)
            r[model + "_median_s"] = median(float(a["wall_s"]) for a in group)
        data.append(r)
    return sorted(data, key=lambda r: (-sum(r[k] for k in models), r["task"]))


def route_ratios(rows):
    """Resample whole issues, keeping both routes and all repetitions together."""

    def totals(task, route):
        group = [r for r in rows if r["task"] == task and r["model"] == route]
        check(len(group) == 3, "missing repetition")
        return (
            sum(r["grade"] == "pass" for r in group),
            sum(float(r["usd"]) for r in group),
            sum(float(r["wall_s"]) for r in group),
        )

    def ratios(sample):
        a, cost_a, time_a, b, cost_b, time_b = map(sum, zip(*sample, strict=True))
        check(min(a, b, cost_a, cost_b, time_a, time_b) > 0, "undefined per-pass ratio")
        return (1 - (cost_a / a) / (cost_b / b)) * 100, (time_a / a) / (time_b / b)

    pairs = [totals(task, "direct") + totals(task, "ultra") for task in ISSUES]
    rng = random.Random(9103)
    samples = [ratios(rng.choices(pairs, k=len(pairs))) for _ in range(10000)]
    results = []
    for metric, estimate, values in zip(
        ("standard_savings_pct", "standard_time_multiple"),
        ratios(pairs),
        zip(*samples),
        strict=True,
    ):
        values = sorted(values)
        results.append(
            dict(
                metric=metric, estimate=estimate, lower=values[249], upper=values[9749]
            )
        )
    return results


def contrasts(tasks, models=NAMES):
    rng = random.Random(9102)
    result = []
    for a, b in combinations(models, 2):
        delta = [r[a] - r[b] for r in tasks]
        wins = sum(d > 0 for d in delta)
        losses = sum(d < 0 for d in delta)
        boots = sorted(sum(rng.choices(delta, k=20)) * 100 / 60 for _ in range(10000))
        result.append(
            dict(
                a=a,
                b=b,
                pass_delta_pp=round(100 * sum(delta) / 60, 2),
                lower_pp=round(boots[249], 2),
                upper_pp=round(boots[9749], 2),
                wins=wins,
                losses=losses,
                ties=20 - wins - losses,
                sign_p=sign_test(wins, losses),
                faster_medians=sum(
                    r[a + "_median_s"] < r[b + "_median_s"] for r in tasks
                ),
            )
        )
    return result


def plot(summary, tasks, path, models=NAMES):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.ticker import FuncFormatter, NullLocator

    ink = "#182d38"
    gray = "#4c6172"
    names = {"ultra": "DeepSeek", "luna": "Luna", "glm": "GLM", "astra": "Astra"}
    extended = "direct" in models
    if extended:
        names.update(ultra="Ultrafast", direct="Standard")
    colors = {
        "direct": "#ab365c",
        "ultra": "#2d5aaf",
        "astra": "#8a439d",
        "luna": "#006c70",
        "glm": "#a54b04",
    }
    order = [s["model"] for s in summary]
    fig = plt.figure(figsize=(15 if extended else 13, 8.35))
    fig.text(
        0.035,
        0.935,
        "FreeHand on 20 historical dsdig fixes",
        weight="bold",
        size=21,
        color=ink,
    )
    fig.text(
        0.035,
        0.887,
        "DeepSeek 1214 Standard ran separately. Each route had three attempts per issue and an eight-minute limit per attempt."
        if extended
        else "Three attempts per issue and model. All attempts count toward time and cost per verified fix.",
        size=12,
        color=gray,
    )
    ax = fig.add_axes([0.164, 0.111, 0.276, 0.665])
    fig.text(0.035, 0.82, "Passes out of three", weight="bold", size=13, color=ink)
    ax.imshow(
        [[t[k] for k in order] for t in tasks],
        cmap=ListedColormap(["#f6ebe5", "#cce7e6", "#6aaea9", "#006c70"]),
        vmin=0,
        vmax=3,
        aspect="auto",
    )
    ax.set_xticks(range(len(order)), [names[k] for k in order])
    ax.set_yticks(range(20), [t["task"] for t in tasks])
    ax.xaxis.tick_top()
    ax.tick_params(length=0, pad=6, colors=ink, labelsize=10)
    ax.spines[:].set_visible(False)
    for i, t in enumerate(tasks):
        for j, k in enumerate(order):
            ax.text(
                j,
                i,
                str(t[k]),
                ha="center",
                va="center",
                color="white" if t[k] == 3 else ink,
                fontsize=10,
                weight="bold",
            )
        ax.axhline(i + 0.5, color="white", lw=1.6)
    for j in range(len(order) - 1):
        ax.axvline(j + 0.5, color="white", lw=1.6)
    fig.text(
        0.537,
        0.82,
        "Cost and worker time per verified fix",
        weight="bold",
        size=13,
        color=ink,
    )
    panel = fig.add_axes([0.56, 0.405, 0.395, 0.36])
    panel.set_xscale("log")
    if extended:
        panel.set_xticks([0.01, 0.02, 0.05, 0.1, 0.2, 0.5])
    panel.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"${x:g}"))
    panel.xaxis.set_minor_locator(NullLocator())
    panel.set_xlabel("Estimated API cost (USD, log scale)", labelpad=9, color=ink)
    panel.set_ylabel("Worker seconds", labelpad=5, color=ink)
    panel.tick_params(colors=gray, length=0, pad=5)
    panel.spines[:].set_visible(False)
    panel.grid(color="#e0e8ec")
    panel.set_axisbelow(True)
    panel.set_xlim(
        float(summary[0]["usd_per_pass"]) * 0.5,
        float(summary[-1]["usd_per_pass"]) * 1.95,
    )
    panel.set_ylim(0, max(s["seconds_per_pass"] for s in summary) * 1.24)
    for s in summary:
        k = s["model"]
        xy = (float(s["usd_per_pass"]), s["seconds_per_pass"])
        panel.scatter(*xy, s=118, color=colors[k], ec="white", lw=1.6)
        panel.annotate(
            names[k],
            xy,
            xytext=(-24, -4) if extended and k == "glm" else (0, 12),
            textcoords="offset points",
            ha="center",
            weight="bold",
            size=11,
            color=colors[k],
        )
    for x, label in zip(
        [0.525, 0.751, 0.854, 0.957], ["Model", "Verified", "USD / fix", "Sec / fix"]
    ):
        fig.text(
            x,
            0.279,
            label,
            weight="bold",
            size=10,
            color=gray,
            ha="left" if label == "Model" else "right",
        )
    for i, s in enumerate(summary):
        y = 0.24 - (0.037 if extended else 0.043) * i
        k = s["model"]
        fig.text(0.525, y, models[k], color=colors[k], weight="bold", size=10)
        for x, value in zip(
            [0.751, 0.854, 0.957],
            [
                f"{s['passed']}/60",
                f"${s['usd_per_pass']:.4f}",
                f"{s['seconds_per_pass']:.1f}",
            ],
        ):
            fig.text(x, y, value, color=ink, size=11, ha="right")
    fig.text(
        0.035,
        0.041,
        "All attempts contribute time and reported cost. Missing usage on failed or unfinished requests is excluded. Lower left is faster and cheaper."
        if extended
        else "Models ordered by cost per fix. Tasks ordered by total passes. Lower left on the scatter plot is faster and cheaper.",
        size=10,
        color=gray,
    )
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--plot", action="store_true")
    parser.add_argument(
        "--standard",
        action="store_true",
        help="include the separate 1214 Standard batch",
    )
    args = parser.parse_args()
    m, rows = load(args.data)
    models = NAMES
    stem = "history"
    if args.standard:
        rows.extend(standard_rows(args.data, m))
        models = {"direct": "DeepSeek 1214 Standard", **NAMES}
        stem = "history-combined"
        write_csv(args.data / "history-route-ratios.csv", route_ratios(rows))
    summary = aggregate(rows, models)
    tasks = task_rows(m, rows, models)
    for name, records in [
        ("summary", summary),
        ("tasks", tasks),
        ("contrasts", contrasts(tasks, models)),
    ]:
        write_csv(args.data / f"{stem}-{name}.csv", records)
    if args.plot:
        plot(summary, tasks, args.data / f"{stem}.png", models)


if __name__ == "__main__":
    main()
