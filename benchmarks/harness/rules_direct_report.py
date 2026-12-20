"""Issue-paired estimate for removing the grouping instruction."""

from collections import defaultdict
import csv
from decimal import Decimal
import json
from pathlib import Path
import sys

import field_effects
from field_randomization import probability


CONTROLS = (
    Path(__file__).resolve().parents[2]
    / "docs/harness-samples/rules-original-controls.csv"
)


def summarize(rows):
    with CONTROLS.open() as stream:
        tasks = [
            r["instance_id"] for r in csv.DictReader(stream) if r["verified"] == "True"
        ]
    expected = {
        (t, str(i), a) for t in tasks for i in range(1, 4) for a in ("both", "edit")
    }
    if (
        len(tasks) != 21
        or len(expected) != 126
        or len(rows) != 126
        or {(r["task"], str(r["rep"]), r["arm"]) for r in rows} != expected
        or any(int(r["metered"]) <= 0 or r["metered"] != r["requests"] for r in rows)
    ):
        raise ValueError(
            "Expected 126 fully metered trials on the original non-Django issues"
        )
    result = field_effects.summarize(
        rows,
        arms=("both", "edit"),
        comparisons_spec=(("edit_vs_both", "edit", "both", "primary"),),
    )
    # Total spend and passes don't change under a within-issue arm swap.
    cost = sum(Decimal(r["observed_usd"]) for r in rows)
    passed = sum(int(r["passed"]) for r in rows)
    scores = defaultdict(int)
    for r in rows:
        signed = passed * Decimal(r["observed_usd"]) - cost * int(r["passed"])
        scores[r["task"]] += (1 if r["arm"] == "edit" else -1) * int(signed * 10**9)
    result["cost_swap_p"] = probability(list(scores.values())) if passed else None
    return result


if __name__ == "__main__":
    with Path(sys.argv[1]).open() as stream:
        print(
            json.dumps(
                summarize(list(csv.DictReader(stream))), indent=2, allow_nan=False
            )
        )
