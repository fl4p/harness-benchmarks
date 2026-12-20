"""Draw the worker comparison with Pillow from the audited, priced table."""

import argparse
import csv
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from paired_stats import DATA, ROUTES, SEARCH, summarize

S = 3
INK = "#132735"
GRAY = "#506574"
MUTED = "#e9eef0"
TEAL = "#00776f"
BLUE = "#4775b4"
AMBER = "#e7ae4b"
LABELS = {
    "ultra": "DeepSeek 1214",
    "astra": "Astra 6.3",
    "freehand-rules": "FreeHand + search",
    "freehand": "FreeHand",
    "codex": "Codex",
    "pi": "Pi minimal",
}


@lru_cache
def font(size, bold):
    for base, name in [
        (
            Path("/System/Library/Fonts/Supplemental"),
            "Arial Bold.ttf" if bold else "Arial.ttf",
        ),
        (
            Path("/usr/share/fonts/truetype/dejavu"),
            "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        ),
    ]:
        if (base / name).is_file():
            return ImageFont.truetype(str(base / name), size * S)
    return ImageFont.load_default(size=size * S)


def draw(rows, path):
    width, height = 1310, 870
    im = Image.new("RGB", (width * S, height * S), "#f5f7f6")
    d = ImageDraw.Draw(im)

    def label(x, y, s, size=17, color=INK, bold=False, anchor="lm"):
        d.text((x * S, y * S), s, font=font(size, bold), fill=color, anchor=anchor)

    def box(x, y, w, h, fill, r=0):
        d.rounded_rectangle(
            (round(x * S), round(y * S), round((x + w) * S), round((y + h) * S)),
            r * S,
            fill,
        )

    label(
        40,
        38,
        "WORKER BENCHMARK     /     30 PYTHON TASKS     /     3 REPEATS     /     16 DEC 2026",
        15,
        TEAL,
        True,
    )
    label(38, 88, "How much did a verified solution cost?", 41, INK, True)
    label(
        40,
        136,
        "Cost includes failed attempts. Time shows the median and 95th percentile across all attempts.",
        21,
        GRAY,
    )
    box(24, 175, width - 48, 530, "white", 14)
    for x, s in [
        (44, "Model"),
        (207, "Harness"),
        (377, "Passed"),
        (489, "API cost per pass (US cents)"),
        (943, "Wall time (seconds)"),
    ]:
        label(x, 209, s, 18, GRAY, True)
    groups = []
    for route in ROUTES + SEARCH:
        sub = [r for r in rows if r["route"] == route]
        summary = summarize(sub)
        groups.append((summary["cost_per_pass"], route, sub, summary))
    maxcost = 100 * max(float(x[0]) for x in groups)
    maxtime = max(x[3]["p95_s"] for x in groups)
    for j, (cost, route, sub, stats) in enumerate(sorted(groups)):
        y = 260 + j * 60
        m, h = route.split("/")
        if j:
            box(44, y - 30, 1207, 1, MUTED)
        label(44, y, LABELS[m], 18, INK, True)
        label(207, y, LABELS[h], 17)
        label(377, y, f"{stats['passed']} / {len(sub)}", 17)
        x = 489
        box(x, y - 10, 315, 20, MUTED)
        for k, col in [
            ("fresh_usd", TEAL),
            ("write_usd", TEAL),
            ("read_usd", AMBER),
            ("output_usd", BLUE),
        ]:
            v = sum(float(r[k]) for r in sub) * 100 / stats["passed"]
            w = v * 315 / maxcost
            if w:
                box(x, y - 10, w, 20, col)
                x += w
        label(888, y, f"{100 * cost:.2f}¢", 18, INK, True, "rm")
        bar = 210 / maxtime
        box(943, y - 2, 210, 4, MUTED)
        box(943, y - 2, stats["p95_s"] * bar, 4, "#9baeb6")
        box(943 + stats["p95_s"] * bar - 1, y - 7, 2, 14, GRAY)
        box(943 + stats["median_s"] * bar - 6, y - 6, 12, 12, INK, 6)
        label(
            1261,
            y,
            f"{stats['median_s']:.1f} / {stats['p95_s']:.1f}",
            17,
            INK,
            True,
            "rm",
        )
    for x, s, c in [
        (489, "Fresh + writes", TEAL),
        (645, "Reads", AMBER),
        (748, "Output", BLUE),
    ]:
        box(x, 668, 12, 12, c)
        label(x + 20, 674, s, 15, GRAY)
    box(943, 668, 12, 12, INK, 6)
    label(965, 674, "Median", 15, GRAY)
    box(1057, 667, 2, 14, GRAY)
    label(1070, 674, "95th percentile", 15, GRAY)
    label(
        40,
        742,
        "DeepSeek used Fireworks Ultrafast at max effort. Astra used the Codex backend at medium effort.",
        18,
        GRAY,
    )
    label(
        40,
        777,
        "USD estimates use published token rates and observed cache reads. Subscription charges may differ.",
        18,
        GRAY,
    )
    label(
        40,
        824,
        "Small, isolated fixtures     /     12 concurrent workers     /     Each submission graded with visible and hidden tests",
        16,
        TEAL,
        True,
    )
    im.resize((width * 2, height * 2), Image.Resampling.LANCZOS).save(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA / "paired-costs.csv")
    parser.add_argument("--image", type=Path, default=DATA / "paired.png")
    args = parser.parse_args()
    with args.data.open() as f:
        draw(list(csv.DictReader(f)), args.image)
