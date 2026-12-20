"""Regrade the reconstructed assignments and bind each exact system prompt."""

import argparse
from pathlib import Path
from boundary_report import digest, require
from focus_trace import ARCHIVE
import preflight_data as data
import preflight_rounds as rounds


def bind(rows, base):
    system = None
    openings = {}
    for row in rows:
        key = row["task"]
        root = base if int(row["round"]) == 1 else base / ("round-" + str(row["round"]))
        for arm in ("low", "high"):
            prompt = ARCHIVE / row[arm + "_run"] / "prompt.md"
            row[arm + "_system"] = digest(prompt)
            work = str(root / "runs" / key / arm / "work")
            text = prompt.read_text()
            require(
                text.count(work) == 1 and f"<cwd>\n{work}\n</cwd>" in text,
                "unexpected system directory",
            )
            normalized = data.sha(text.replace(work, "{work}"))
            if system is None:
                system = normalized
            opening = row[arm + "_opening"]
            require(
                system == normalized and openings.setdefault(key, opening) == opening,
                "field prompt drift",
            )
        row["normalized_system"] = system
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rounds", type=int, choices=(1, 2, 3), default=3)
    a = p.parse_args()
    base = rounds.native.private_base(a.base)
    require(
        rounds.read(base / "repetitions.json")
        == dict(
            code=digest(Path(rounds.__file__)), manifest=digest(base / "manifest.json")
        ),
        "changed repetition plan",
    )
    rows = [
        r
        for n in range(1, a.rounds + 1)
        for r in rounds.run(base, n, 1, False, True, None)
    ]
    data.write(a.out, bind(rows, base))
