"""Export and summarize the paired short-label follow-up using the same trace audit."""

import argparse
import csv
import json
from pathlib import Path

import field_short
import field_report
import field_effects


def summarize(rows):
    spec = (("short_vs_required", "short", "required", "exploratory"),)
    return field_effects.summarize(rows, arms=field_short.ARMS, comparisons_spec=spec)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    field_short.configure()
    rows = field_report.collect(args.root)
    result = summarize(rows)
    with args.csv.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(result, indent=2, allow_nan=False))
