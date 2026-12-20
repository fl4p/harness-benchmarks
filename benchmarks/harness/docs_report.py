"""Audit two balanced passes, keeping both repetitions together by task."""

import csv
from itertools import product
import json
from pathlib import Path
import sys
import hashlib

from docs_cases import CASES


def require(test, reason):
    if not test:
        raise ValueError(reason)


def read(folder):
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text())
    require(manifest["unchanged"] is True, "source changed")
    with (folder / "results.csv").open() as f:
        rows = list(csv.DictReader(f))
    require(len(rows) == len(CASES) * 2 == len(manifest["order"]), "missing rows")
    group = {}
    for i, r in enumerate(rows):
        case, web = r["case"], r["web"]
        require(
            [i, case, web] == manifest["order"][i] and int(r["index"]) == i,
            "order mismatch",
        )
        require(r["exit"] == "0" and r["outcome"] in ("passed", "failed"), "ungraded")
        require(
            (case, web) not in group and case in CASES and web in ("offline", "docs"),
            "duplicate or unknown",
        )
        for key in (
            "tools",
            "web_calls",
            "web_errors",
            "web_search",
            "web_fetch",
            "input",
            "output",
            "cached",
            "requests",
            "metered",
            "reasoning",
        ):
            r[key] = int(r[key])
            require(r[key] >= 0, "negative counts")
        for key in ("seconds", "web_seconds", "estimated_usd"):
            r[key] = float(r[key])
        require(
            0 <= r["web_seconds"] <= r["seconds"] and r["seconds"] > 0, "invalid time"
        )
        require(
            0 < r["requests"] == r["metered"]
            and r["cached"] <= r["input"]
            and r["reasoning"] <= r["output"],
            "incomplete usage",
        )
        require(
            r["web_search"] + r["web_fetch"] == r["web_calls"] <= r["tools"]
            and r["web_errors"] <= r["web_calls"]
            and (web == "docs" or r["web_calls"] == 0),
            "web accounting",
        )
        estimate = (r["input"] * 0.15 - r["cached"] * 0.147 + r["output"] * 0.60) / 1e6
        require(abs(r["estimated_usd"] - estimate) < 1e-9, "cost mismatch")
        group[case, web] = r
    return group, manifest


def compare(folders):
    (a, ma), (b, mb) = map(read, folders)
    require(
        [p[1:] for p in ma["order"]] == [p[1:] for p in reversed(mb["order"])],
        "not reversed",
    )
    for path in ("docs_packages.txt", "docs_cases.py"):
        key = "benchmarks/harness/" + path
        require(
            ma["hashes"][key]
            == mb["hashes"][key]
            == hashlib.sha256(Path(__file__).with_name(path).read_bytes()).hexdigest(),
            "fixture drift",
        )
    require(
        len({r["run_id"] for g in (a, b) for r in g.values()}) == 4 * len(CASES),
        "repeated run",
    )
    for case in CASES:
        require(
            len({g[case, w]["brief"] for g in (a, b) for w in ("offline", "docs")})
            == 1,
            "brief mismatch",
        )
    for group in [[a], [b], [a, b]]:
        for web in ("offline", "docs"):
            rows = [g[c, web] for g in group for c in CASES]
            print(
                len(rows),
                web,
                sum(r["outcome"] == "passed" for r in rows),
                "passed",
                {
                    k: round(sum(r[k] for r in rows), 9)
                    for k in (
                        "seconds",
                        "estimated_usd",
                        "tools",
                        "web_calls",
                        "input",
                        "cached",
                        "output",
                        "reasoning",
                        "requests",
                    )
                },
            )
    for metric in ("seconds", "estimated_usd", "tools"):
        diffs = [
            sum(g[c, "docs"][metric] - g[c, "offline"][metric] for g in (a, b))
            for c in CASES
        ]
        count = sum(
            abs(sum(v * s for v, s in zip(diffs, signs))) >= abs(sum(diffs)) - 1e-12
            for signs in product([-1, 1], repeat=len(CASES))
        )
        print(
            metric,
            "docs higher",
            sum(v > 0 for v in diffs),
            "two-sided task sign-flip p",
            count / 2 ** len(CASES),
        )
        for omit in ("omit", None):
            totals = [
                sum(g[c, w][metric] for g in (a, b) for c in CASES if c != omit)
                for w in ("offline", "docs")
            ]
            print("exclude", omit, totals, round(100 * (totals[1] / totals[0] - 1), 2))
    print("held-out cases per arm", sum(len(c[2]) - 1 for c in CASES.values()))


if __name__ == "__main__":
    compare(sys.argv[1:])
