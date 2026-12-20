"""Reproduce exploratory prompt contrasts from the exported trial CSVs."""

import argparse
import csv
import json
from pathlib import Path

import field_effects

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples"
FOUR = ("factor", "factor-wide", "pytest", "sklearn")
SAMPLES = {
    "factor-contrasts": (
        FOUR,
        ("both", "edit", "plain"),
        (("edit", "both"), ("edit", "plain")),
    ),
    "direct-91": (FOUR + ("direct",), ("both", "edit"), (("edit", "both"),)),
    "plain-86": (
        ("nondjango", "wide", "extra", "original"),
        ("plain", "both"),
        (("both", "plain"),),
    ),
}


def summarize(sample):
    names, arms, comparisons = SAMPLES[sample]
    rows = []
    for name in names:
        with (DATA / f"rules-{name}.csv").open() as stream:
            rows.extend(r for r in csv.DictReader(stream) if r["arm"] in arms)
    return field_effects.summarize(
        rows,
        arms=arms,
        comparisons_spec=tuple(
            (f"{a}_vs_{b}", a, b, "exploratory") for a, b in comparisons
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", choices=SAMPLES)
    print(json.dumps(summarize(parser.parse_args().sample), indent=2, allow_nan=False))
