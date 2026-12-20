"""Recheck findings from the frozen effort comparison. No live jobs unless requested."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import random
import re
import os

import hard_precision as hp
import hard_reviews as hr


def findings(suite, n, text):
    """Manually inspected boundaries, only for answers matching the committed hashes."""
    text = text.strip()
    if suite == "controls" and n == 15:
        return [text]
    if suite == "studies":
        if n in (3, 4, 13, 14):
            return [
                s.strip()
                for s in re.split(
                    r"(?m)(?=^#{2,3} (?:\d+\. |Nonrepresentative))", text
                )[1:]
            ]
        if n == 15:
            return [next(s for s in text.splitlines() if s.startswith("Limitation in"))]
        if n == 19:
            return text.split("\n\n")
    items = [
        s.strip() for s in text.splitlines() if re.match(r"^(?:(?:\*\*)?\d+\. |\- )", s)
    ]
    if suite == "studies":
        # Favorable checks, including the geometry provenance observation.
        skip = {5: [4], 9: [2], 10: [3]}.get(n, [])
        items = [s for k, s in enumerate(items, 1) if k not in skip]
    return items


def prepare(base, d, split):
    groups = defaultdict(list)
    for suite, plan, verify in [
        ("studies", hr.plan, hr.check_snapshot),
        ("controls", hr.hard_cases.plan, hr.hard_cases.verify),
    ]:
        root = base / suite
        verify(root)
        with (hp.DATA / f"hard-effort-{suite}.csv").open() as f:
            saved = list(csv.DictReader(f))
        for j, r in zip(hr.effort_pair(plan()), saved, strict=True):
            text = (hr.path(root, j) / "answer").read_bytes()
            if hr.digest(text) != r["answer_sha256"] or any(
                str(v) != r[k] for k, v in j.items()
            ):
                raise ValueError("Wrong effort answer")
            n = j["order"]
            parts = findings(suite, n, text.decode())
            if not parts:
                raise ValueError(j)
            key = (
                (suite, n)
                if split or j["task"] == "audit_support"
                else (suite, j["task"], j.get("fixed"))
            )
            for i, part in enumerate(parts, 1):
                groups[key].append((root, j, i, part))
    rng = random.Random(121437 + split)
    packs = list(groups.values())
    rng.shuffle(packs)
    for n, pack in enumerate(packs, 1):
        rng.shuffle(pack)
        dest = d / ("single" if split else "group") / f"{n:02}"
        dest.mkdir(exist_ok=True, parents=True)
        root, j, _, _ = pack[0]
        task = hp.INSTRUCTION + hr.brief(j) + "\n\nAnonymous items:\n"
        index = {}
        for i, (_, a, k, s) in enumerate(pack, 1):
            token = f"C{n:02}{i:02}"
            index[token] = dict(
                suite=a["suite"],
                task=a["task"],
                order=a["order"],
                arm=a["arm"],
                item=k,
                sha256=hr.digest(s.encode()),
            )
            task += f"\n{token}\n{s}\n"
        yield (dest, hr.workspace(root, j), task), index


def export(base, d):
    runs = hr.telemetry.access(strict=True)
    records = {}
    timings = []
    seen = set()
    reasons = {}
    for split in (False, True):
        for n, ((dest, work, task), index) in enumerate(prepare(base, d, split), 1):
            job = dict(arm="native", order=n, stage=dest.parent.name)
            row, key = hr.audit_launch(dest, work, task, job, runs)
            if key in seen:
                raise ValueError("Duplicate launch")
            seen.add(key)
            timings.append(
                dict(**row, items=len(index), task_sha256=hr.digest(task.encode()))
            )
            verdicts = hp.parse_checks((dest / "answer").read_text(), index)
            for token, r in index.items():
                label, evidence = verdicts[token]
                loc = (r["suite"], r["order"], r["item"])
                if not split:
                    records[loc] = dict(id=token, **r, group=label)
                    reasons[token] = [evidence]
                else:
                    prev = records[loc]
                    if any(prev[k] != v for k, v in r.items()):
                        raise ValueError("Mismatched item")
                    prev.update(
                        single=label,
                        second_id=token,
                        verdict=label if label == prev["group"] else "U",
                    )
                    reasons[prev["id"]].append(evidence)
    if any("verdict" not in r for r in records.values()):
        raise ValueError("Missing second pass")
    hp.write_csv(
        d / "hard-effort-claims.csv", sorted(records.values(), key=lambda r: r["id"])
    )
    hp.write_csv(d / "hard-effort-checks.csv", timings)
    (d / "reasons.json").write_text(json.dumps(reasons, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--single", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--export", action="store_true")
    args = parser.parse_args()
    base = args.base.resolve()
    d = args.directory.resolve()
    hr.private_root(d)
    if args.export:
        export(base, d)
        return
    jobs = [j for j, _ in prepare(base, d, args.single)]
    if args.live:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(hp.run, jobs))


if __name__ == "__main__":
    os.umask(0o077)
    main()
