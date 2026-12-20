"""Price normalized harness usage CSVs in USD. See docs/harness-costs.md for assumptions."""

import argparse
import csv
from decimal import Decimal
from pathlib import Path
import sys

# USD per million, 2026-12-16. Ordered as fresh, read, short write, output.
RATES = {
    "luna": (".10", ".01", ".125", ".50"),
    "glm": (".15", ".03", None, ".50"),
    "astra": ("8", ".4", "10", "40"),
    "opus": ("4", ".2", "5", "20"),
    "fable": ("8", ".2", "10", "40"),
    "ultra": (".375", ".0075", None, "1.50"),
    "direct": (".15", ".003", None, ".60"),
    "kimi": ("2", ".2", None, "10"),
}
DEFAULT = Path(__file__).resolve().parents[2] / "docs/harness-samples/usage.csv"


def price(row):
    """inputs includes cached and cache_write. Output includes billable reasoning."""
    model = row["model"]
    fresh, read, write, out = RATES[model]
    if any(row.get(k) in (None, "") for k in ("inputs", "cached", "output")):
        return {"pricing": "missing usage"}
    i, c, o = (int(row[k]) for k in ("inputs", "cached", "output"))
    missing = row.get("cache_write") in (None, "")
    if missing and model in ("opus", "fable"):
        return {"pricing": "missing Anthropic writes"}
    w = 0 if missing else int(row["cache_write"])
    if min(i - c - w, c, w, o) < 0 or i == 0 or (w and write is None):
        raise ValueError(f"Inconsistent {model} usage {(i, c, w, o)}")
    charges = {
        "fresh_usd": (i - c - w) * Decimal(fresh),
        "read_usd": c * Decimal(read),
        "write_usd": w * Decimal(write or 0),
        "output_usd": o * Decimal(out),
    }
    charges["usd"] = sum(charges.values())
    if model in ("astra", "luna"):
        # Sensitivity only. An API request may charge for a write on fresh tokens.
        charges["all_fresh_written_usd"] = charges["usd"] + (i - c - w) * (
            Decimal(write) - Decimal(fresh)
        )
    return dict(
        pricing="assume zero writes" if missing and write else "estimated",
        **{k: format(v / 1_000_000, ".10f") for k, v in charges.items()},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("usage", type=Path, nargs="?", default=DEFAULT)
    args = parser.parse_args()
    with args.usage.open(newline="") as src:
        reader = csv.DictReader(src)
        rows = [{**r, **price(r)} for r in reader]
    if not rows:
        raise ValueError("No trials to price")
    fields = list(dict.fromkeys(key for r in rows for key in r))
    writer = csv.DictWriter(sys.stdout, fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
