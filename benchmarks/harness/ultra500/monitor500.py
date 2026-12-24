"""Decide eligibility from controls only. Never select on worker outcomes."""

from collections import Counter
import argparse
import json
import re
import time
from pool import ROOT, four
from schedule500 import FIRST, load, verified, inputs


def eligible_order(first, extra):
    # Use previously studied issues across all repositories, then reserves.
    archive = [k for k, x in (first | extra).items() if x["cohort"] == "archive"]
    # Give new non-Django issues priority to improve diversity.
    new = [k for k, x in (first | extra).items() if x["cohort"] == "new"]
    return archive, sorted(new, key=lambda k: k.startswith("django__"))


def select(rows, lists, images):
    chosen = FIRST.copy()
    for cohort, ids in zip(("archive", "new"), lists, strict=True):
        count = sum(rows[k]["cohort"] == cohort for k in chosen)
        for k in ids:
            if count >= 250:
                break
            x = rows[k]
            if k in chosen or images[x["image"]] != 0:
                continue
            if re.search(
                r"(?i)\b(crypt\w*|auth\w*|password\w*|login\w*|logout\w*|sessions?\w*|cookie\w*|elliptic|discrete log|primality|factoring|factorization|lattice|csrf|decrypt\w*|cipher\w*|denial of service|ssrf|rce)\b",
                x["problem_statement"].splitlines()[0],
            ):
                continue
            ok = verified(x)
            if ok is None:
                return None
            if ok and all(
                rows[t]["problem_statement"] != x["problem_statement"] for t in chosen
            ):
                chosen.append(k)
                count += 1
        if count < 250:
            raise ValueError(f"Only {count} eligible {cohort} issues")
    for k in chosen:
        if images[rows[k]["image"]] or not verified(rows[k]):
            raise ValueError(k)
    for field in ("base_commit", "patch", "test_patch", "problem_statement"):
        if len({rows[k][field] for k in chosen}) != 500:
            raise ValueError(field)
    return chosen


def counts(rows):
    results = Counter()
    for p in (ROOT / "controls").glob("*/control.json"):
        k = p.parent.name
        results[rows[k]["cohort"], json.loads(p.read_text())["ok"]] += 1
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait", action="store_true")
    args = parser.parse_args()
    first, extra = load()
    rows = first | extra
    order = eligible_order(first, extra)
    while True:
        print(time.ctime(), counts(rows), flush=True)
        if (ROOT / "HOLD").exists():
            raise SystemExit("paused")
        if (ROOT / "images.json").exists():
            roster = select(rows, order, json.loads((ROOT / "images.json").read_text()))
            if roster:
                if inputs() != json.loads((ROOT / "first.json").read_text())["hashes"]:
                    raise ValueError("input drift")
                print(Counter((rows[k]["cohort"], rows[k]["repo"]) for k in roster))
                if args.wait:
                    dest = ROOT / "roster.json"
                    if dest.exists() and json.loads(dest.read_text()) != roster:
                        raise ValueError("roster drift")
                    if not dest.exists():
                        four.write(dest, roster)
                break
        if not args.wait:
            break
        time.sleep(120)
