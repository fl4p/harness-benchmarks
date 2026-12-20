"""Show the paired effects of search prompts as changes from plain FreeHand."""

import csv
from PIL import Image, ImageDraw
from paired_plot import S, TEAL, INK, GRAY, font
from paired_stats import DATA


def draw():
    with (DATA / "prompt-summary.csv").open() as f:
        rows = {
            (r["study"], r["group"], r["model"], r["variant"]): r
            for r in csv.DictReader(f)
        }
    img = Image.new("RGB", (1210 * S, 700 * S), "#f6f7f5")
    d = ImageDraw.Draw(img)

    def label(x, y, s, pt=18, col=INK, bold=False, anchor="lm"):
        d.text((x * S, y * S), s, fill=col, font=font(pt, bold), anchor=anchor)

    def box(x, y, w, h, fill):
        d.rectangle((x * S, y * S, (x + w) * S, (y + h) * S), fill=fill)

    label(
        35,
        38,
        "FREEHAND     /     INTERLEAVED PROMPTS     /     16 DEC 2026",
        15,
        TEAL,
        True,
    )
    label(34, 84, "What changed when we added instructions?", 38, INK, True)
    label(
        35,
        126,
        "Relative to plain FreeHand on the same tasks. Negative values mean fewer resources per passing task.",
        19,
        GRAY,
    )
    box(20, 162, 1170, 462, "white")
    cols = [
        ("seconds_per_pass", "Worker time"),
        ("cost_per_pass", "API cost"),
        ("calls", "Tool calls"),
    ]
    for x, h in [
        (40, "Workload"),
        (282, "Model"),
        (435, "Instruction"),
        (586, "Worker time"),
        (789, "API cost"),
        (987, "Tool calls"),
    ]:
        label(x, 192, h, 17, GRAY, True)
    for i, (study, group, task) in enumerate(
        [
            ("focused", "named", "Known file"),
            ("focused", "locate", "Locate a bug"),
            ("repo", "all", "Source lookup"),
        ]
    ):
        y = 236 + 152 * i
        if i:
            box(40, y - 24, 1125, 1, "#e2e8e7")
        label(40, y, task, 19, INK, True)
        label(
            40,
            y + 28,
            ["10 tasks × 3 runs", "5 tasks × 3 runs", "12 tasks × 1 run"][i],
            16,
            GRAY,
        )
        for model in ["ultra", "astra"]:
            label(282, y, {"ultra": "DeepSeek", "astra": "Astra"}[model], 17, INK, True)
            base = rows[study, group, model, "plain"]
            for variant in ["search"] if study == "repo" else ["search", "direct"]:
                trial = rows[study, group, model, variant]
                label(
                    435, y, {"search": "Bounded", "direct": "Direct read"}[variant], 17
                )
                for k, (field, _) in enumerate(cols):

                    def value(r):
                        if field == "calls":
                            return (
                                float(r["mean_tools"])
                                * int(r["attempts"])
                                / int(r["passed"])
                            )
                        return float(r[field])

                    percent = (value(trial) / value(base) - 1) * 100
                    color = TEAL if percent < 0 else "#b24a26" if percent > 0 else GRAY
                    x = 640 + 200 * k
                    w = percent * 1.65
                    box(x - 1, y - 12, 2, 24, "#a4b3b5")
                    if abs(w) > 0.1:
                        box(x + min(w, 0), y - 6, abs(w), 12, color)
                    label(
                        x + 129,
                        y,
                        f"{percent:+.1f}%" if abs(percent) >= 0.05 else "0%",
                        17,
                        color,
                        True,
                        "rm",
                    )
                y += 34
    label(
        38,
        661,
        "DeepSeek V4.1 Flash 1214 Ultrafast at max effort    /    Astra 6.3 at medium effort    /    Offline Bash tools",
        17,
        GRAY,
    )
    img.resize((2420, 1400), Image.Resampling.LANCZOS).save(DATA / "prompts.png")


if __name__ == "__main__":
    draw()
