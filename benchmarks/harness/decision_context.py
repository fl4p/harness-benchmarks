"""Measure peak prompt sizes from audited FreeHand runs, without retaining content."""

import argparse
import csv
from pathlib import Path
import statistics

import decision_run as exp
import paired
from paired_export import check
from paired_stats import DATA, write_csv
import prompt_report
import run


def measure(root, row):
    d = exp.location(root, {"pair": int(row["pair"])}) / row["arm"]
    (session,) = (d / "fh/sessions").iterdir()
    meta = run.read(session / ".state/meta.json")
    cfg = run.read(session / "config.json")
    tokens = [r["usage"]["prompt_tokens"] for r in run.lines(d / "wire-1")]
    check(
        meta["status"] == "done"
        and tokens
        and len(tokens) == int(row["requests"])
        and all(type(n) is int and n > 0 for n in tokens)
        and sum(tokens) == int(row["inputs"]) == meta["input_tokens"]
        and tokens[-1] == meta["last_context_tokens"]
        and tokens[0] == int(row["first_input"])
        and not int(row["missing"]),
        "incomplete prompt usage",
    )
    check(
        cfg.get("compaction") is None
        and cfg.get("context_window") is None
        and type(meta["transcript_edits"]) is int
        and meta["transcript_edits"] >= 0,
        "different context settings",
    )
    return dict(
        pair=row["pair"],
        arm=row["arm"],
        peak=max(tokens),
        transcript_edits=meta["transcript_edits"],
    )


def fingerprints(data):
    files = [
        Path(__file__),
        data / "decision-manifest.json",
        data / "decision-context.csv",
    ]
    return {p.name: exp.h.digest(p.read_bytes()) for p in files}


def main(data, raw):
    rows = prompt_report.load(data, exp, "decision")
    path = data / "decision-context.csv"
    provenance = data / "decision-context-manifest.json"
    if raw:
        write_csv(path, [measure(data, row) for row in rows])
    else:
        check(run.read(provenance) == fingerprints(data), "stale context export")
    with path.open() as src:
        sizes = list(csv.DictReader(src))
    peaks = []
    for row, obs in zip(rows, sizes, strict=True):
        peak = int(obs["peak"])
        check(
            (row["pair"], row["arm"]) == (obs["pair"], obs["arm"])
            and int(row["first_input"]) <= peak <= int(row["inputs"])
            and int(row["requests"]) * peak >= int(row["inputs"])
            and int(obs["transcript_edits"]) >= 0,
            "inconsistent context row",
        )
        peaks.append(peak)
    if raw:
        paired.save(provenance, fingerprints(data))
    print(
        "Workers", len(peaks), "edits", sum(int(r["transcript_edits"]) for r in sizes)
    )
    print("Median", statistics.median(peaks), "max", max(peaks))
    for threshold in (64000, 128000, 160000, 200000, 256000):
        print(threshold, sum(n >= threshold for n in peaks))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--audit", type=Path, help="directory after decision_report --audit"
    )
    args = parser.parse_args()
    with exp.combined():
        main(args.audit or DATA, args.audit is not None)
