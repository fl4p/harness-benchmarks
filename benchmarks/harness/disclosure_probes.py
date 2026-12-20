"""Reproduce the six shared misses and a separate reviewer-proposed regression."""

import argparse
from pathlib import Path

from disclosure_run import SECOND, cases, r, select, tree

SHARED = ("model", "table", "sides", "endpoints", "ceiling", "rectangles")


def archived(base):
    for key in SHARED:
        f = cases.fixture(key)
        for effort in ("low", "high"):
            files = tree(base / "followup" / key / effort / "work")
            del files[SECOND]
            failures = [n for n, ok in f.evaluate(files).items() if not ok]
            print(key, effort, [n.split("::")[-1] for n in failures], flush=True)
            # Diagnostic counterfactuals on disposable in-memory source only.
            if key == "model":
                module = "numeric_axis"
                old = b"    if model not in ("
                new = b'    if model == "log10": model = "log"\n' + old
            elif key == "endpoints":
                module = "capacitance_validation"
                old = b"if furthest - end >"
                new = b"if round(furthest - end, 12) >"
            else:
                continue
            path = "src/datasheet_chart_digitizer/" + module + ".py"
            if files[path].count(old) != 1:
                raise ValueError(f"Different archived patch {key} {effort}")
            files[path] = files[path].replace(old, new)
            print("  after probe", f.evaluate(files), flush=True)


POSITIONAL = b"""
from tests.test_followup import trace_validation_summary, _diagnostics

def test_positional_support():
    summary = trace_validation_summary(
        _diagnostics(ciss_span=0.98, coss_span=0.98, crss_span=0.98),
        "raster", [], {},
        {"applicable": True, "trace_support": {"Ciss": {"material_source_absent_runs": 1}}},
    )
    assert "Ciss_source_ink_absent_run" in summary["reasons"]
"""


def positional(base):
    from disclosure_run import source_files

    f = cases.fixture("endpoints")
    versions = {"starter": f.starter, "reference": f.reference}
    for path in ("upfront/first", "revision", "delayed/first"):
        versions[path] = source_files(tree(base / "endpoints" / path / "work"))
    for label, files in versions.items():
        files = {**files, SECOND: select(base, "endpoints")[1]}
        spec = ({"tests/test_positional.py": POSITIONAL}, ["test_positional_support"])
        print(label, r.h.outcomes(r.h.execute(files, spec)), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=Path)
    ap.add_argument("disclosure", type=Path)
    args = ap.parse_args()
    archived(args.archive.resolve())
    positional(args.disclosure.resolve())
