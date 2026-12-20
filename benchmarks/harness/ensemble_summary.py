#!/usr/bin/env python3
"""Summarize offline ensemble review scores from a CSV file."""

import argparse
import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

COLUMNS = (
    "patch",
    "slot",
    "seconds",
    "cost",
    "hits",
    "claims",
    "false_claims",
    "ok",
)
SLOTS = ("astra", "g1", "g2", "g3", "g4", "s1", "s2", "s3", "s4")
GROUPS = (
    ("astra", ("astra",)),
    ("g1", ("g1",)),
    ("union g1..g4", ("g1", "g2", "g3", "g4")),
    ("union s1..s4", ("s1", "s2", "s3", "s4")),
)


def _decimal(value, label):
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError):
        raise ValueError(f"{label} must be a nonnegative finite number") from None
    if not number.is_finite() or number < 0:
        raise ValueError(f"{label} must be a nonnegative finite number")
    return number


def _count(value, label, allow_empty=False):
    if allow_empty and value == "":
        return 0
    if not value.isdigit():
        raise ValueError(f"{label} must be a nonnegative integer")
    return int(value)


def load_rows(path):
    with Path(path).open(newline="", encoding="utf-8") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames is None or any(
            column not in reader.fieldnames for column in COLUMNS
        ):
            raise ValueError(f"CSV header must include: {', '.join(COLUMNS)}")
        rows = []
        for line, raw in enumerate(reader, 2):
            if raw is None or any(raw.get(column) is None for column in COLUMNS):
                raise ValueError(f"line {line}: missing required column value")
            patch = raw["patch"].strip()
            slot = raw["slot"].strip()
            if not patch or not patch.endswith(("-0", "-1")):
                raise ValueError(f"line {line}: patch must end in -0 or -1")
            if slot not in SLOTS:
                raise ValueError(f"line {line}: unknown slot {slot!r}")
            seconds = _decimal(raw["seconds"].strip(), f"line {line}: seconds")
            cost = _decimal(raw["cost"].strip(), f"line {line}: cost")
            hits = tuple(raw["hits"].split())
            ok_text = raw["ok"].strip()
            if ok_text not in ("0", "1"):
                raise ValueError(f"line {line}: ok must be 0 or 1")
            ok = ok_text == "1"
            claims = _count(
                raw["claims"].strip(), f"line {line}: claims", allow_empty=not ok
            )
            false_claims = _count(
                raw["false_claims"].strip(),
                f"line {line}: false_claims",
                allow_empty=not ok,
            )
            rows.append(
                {
                    "patch": patch,
                    "slot": slot,
                    "seconds": seconds,
                    "cost": cost,
                    "hits": hits,
                    "claims": claims,
                    "false_claims": false_claims,
                    "ok": ok,
                }
            )
    if not rows:
        raise ValueError("CSV contains no data rows")
    return rows


def summarize(rows):
    """Summarize each reported group.

    Incomplete rows still contribute elapsed time and cost, but never count as
    clean results or contribute target hits, alarms or claims.
    """
    summaries = {}
    for label, slots in GROUPS:
        selected = [row for row in rows if row["slot"] in slots]
        buggy_hits = set()
        corrected_alarms = set()
        patch_seconds = {}
        cost = Decimal(0)
        claims = 0
        false_claims = 0
        incomplete = 0
        for row in selected:
            patch = row["patch"]
            cost += row["cost"]
            patch_seconds[patch] = max(
                patch_seconds.get(patch, Decimal(0)), row["seconds"]
            )
            if not row["ok"]:
                incomplete += 1
                continue
            claims += row["claims"]
            false_claims += row["false_claims"]
            bucket = buggy_hits if patch.endswith("-0") else corrected_alarms
            bucket.update((patch, target) for target in row["hits"])
        summaries[label] = {
            "hits": len(buggy_hits),
            "alarms": len(corrected_alarms),
            "cost": cost,
            "seconds": sum(patch_seconds.values(), Decimal(0)),
            "claims": claims,
            "false_claims": false_claims,
            "incomplete": incomplete,
        }
    return summaries


def _format_decimal(value):
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def render(summaries):
    headers = (
        "group",
        "hits",
        "alarms",
        "cost",
        "ideal_seconds",
        "claims",
        "false_claims",
        "incomplete",
    )
    lines = ["\t".join(headers)]
    for label, _ in GROUPS:
        metrics = summaries[label]
        lines.append(
            "\t".join(
                (
                    label,
                    str(metrics["hits"]),
                    str(metrics["alarms"]),
                    _format_decimal(metrics["cost"]),
                    _format_decimal(metrics["seconds"]),
                    str(metrics["claims"]),
                    str(metrics["false_claims"]),
                    str(metrics["incomplete"]),
                )
            )
        )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="score CSV path")
    args = parser.parse_args(argv)
    rows = load_rows(args.csv)
    print(render(summarize(rows)))


if __name__ == "__main__":
    main()
