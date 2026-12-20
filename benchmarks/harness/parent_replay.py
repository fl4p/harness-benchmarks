"""Private parent versus solo replay. See docs/harness-parent-replay.md."""

import argparse
import csv
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

from parent_history import discover, historical, records, telemetry
from parent_cost import priced, summarize
from parent_fork import fork
from parent_quality import blind, score, unblind, paired_regression


def dump(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def engine():
    return digest(
        {
            p.name: p.read_text()
            for p in (
                Path(__file__).with_name(k + ".py")
                for k in [
                    "parent_replay",
                    "parent_fork",
                    "parent_history",
                    "parent_cost",
                    "parent_quality",
                    "price",
                ]
            )
        }
    )


def preflight(case, rows, live):
    client = case["client"]
    window = rows[case["cut"] : case["end"]]
    raw = json.dumps(window)
    if not any(k in raw for k in case["runs"]) or any(
        k not in raw and k not in case.get("unlogged", []) for k in case["runs"]
    ):
        raise ValueError("Check launcher IDs against the parent window")
    if client == "codex":
        context = next(
            r["payload"]
            for r in reversed(rows[: case["cut"] + 1])
            if r["type"] == "turn_context"
        )
        effort = context["effort"]
    elif client == "pi":
        effort = next(
            r["message"]["thinkingLevel"]
            for r in window
            if r["type"] == "message" and r["message"].get("role") == "assistant"
        )
    else:
        effort = next(r["effort"] for r in window if r["type"] == "assistant")
        host = urlsplit(
            os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
        ).hostname
        if live and (not host or case.get("claude_host") != host):
            raise ValueError("Confirm the historical Claude route before replay")
    if case.get("effort", effort) != effort:
        raise ValueError("Different historical effort")
    case["effort"] = effort


def account(case, hist, missing, result):
    rows = hist + [
        dict(case=case["case"], arm="solo", source=i, phase="solo", **u)
        for i, u in result["usage"]
    ]
    summary = summarize(rows, {case["case"]} if missing else set())[case["case"]]
    summary.update(missing_attempts=missing, case=case["case"], client=case["client"])
    return priced(
        [dict(r, incomplete=int(not summary["complete"])) for r in rows]
    ), summary


def write_csv(path, rows):
    with path.open("x", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def run(case, out, live):
    rows = list(records(case["transcript"], case["end"]))
    hist, missing = historical(case, rows, telemetry())
    preflight(case, rows, live)
    priced(hist)
    stamp = dict(engine=engine(), inputs=digest([rows, case, hist, missing]))
    if live:
        out.mkdir(mode=0o700)
        dump(out / "started.json", stamp)
    result = fork(case, rows, live)
    if not live:
        return dict(stamp, **result, missing_attempts=missing, history=priced(hist))
    costs, summary = account(case, hist, missing, result)
    (out / "solo.txt").write_text(result["answer"])
    (out / "solo.diff").write_text(result["patch"])
    write_csv(out / "costs.csv", costs)
    dump(
        out / "summary.json",
        dict(
            summary,
            **stamp,
            **{k: result[k] for k in ("tree", "prefix_records", "revisions")},
        ),
    )
    return summary


def report(data, incomplete=(), quality=None):
    excluded = set(incomplete) | {
        r["case"] for r in data if str(r.get("incomplete")) == "1"
    }
    costs = summarize(data, excluded)
    if not costs or excluded - costs.keys():
        raise ValueError("Check replay roster")
    if quality is None:
        return costs
    evidence = {case: {"delegated": {}, "solo": {}} for case in costs}
    for r in quality:
        item = evidence[r["case"]]
        for arm in item:
            if r["criterion"] in item[arm]:
                raise ValueError("Duplicate criterion")
            item[arm][r["criterion"]] = r[arm]
    for case, entry in costs.items():
        entry["quality"] = score(evidence[case])
    complete = [r for r in costs.values() if r["complete"]]
    known = [r for r in complete if "unknown" not in r["quality"].values()]
    totals = {}
    for arm, field in [
        ("delegated", "delegated_usd"),
        ("solo", "solo_usd"),
        ("warm", "warm_usd"),
        ("broad", "broad_usd"),
    ]:
        key = "solo" if arm in ("solo", "warm") else "delegated"
        passed = sum(r["quality"][key] == "pass" for r in known)
        cost = sum(r[field] for r in known)
        totals[arm] = dict(
            known=len(known),
            passed=passed,
            usd=cost,
            usd_per_pass=cost / passed if passed else None,
        )
    return dict(cases=costs, complete=len(complete), by_known_quality=totals)


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    sample = commands.add_parser("sample")
    sample.add_argument("--since", required=True, type=datetime.fromisoformat)
    sample.add_argument("--seed", default="parent-v1")
    sample.add_argument("--limit", type=int, default=5)
    sample.add_argument("--out", type=Path, required=True)
    replay = commands.add_parser("run")
    replay.add_argument("case", type=Path)
    replay.add_argument("--live", type=Path, metavar="NEW_PRIVATE_DIR")
    packet = commands.add_parser("blind")
    packet.add_argument("delegated", type=Path)
    packet.add_argument("solo", type=Path)
    packet.add_argument("--out", type=Path, required=True)
    judge = commands.add_parser("score")
    judge.add_argument("folder", type=Path)
    judge.add_argument("grades", type=Path)
    regression_cli = commands.add_parser("regression")
    regression_cli.add_argument("baseline", type=Path)
    regression_cli.add_argument("delegated", type=Path)
    regression_cli.add_argument("solo", type=Path)
    regression_cli.add_argument("argv", nargs=argparse.REMAINDER)
    summary = commands.add_parser("report")
    summary.add_argument("--quality", type=Path)
    summary.add_argument("csv", type=Path)
    summary.add_argument("--incomplete", action="append", default=[])
    args = cli.parse_args()
    if args.action == "sample":
        if not args.since.tzinfo or args.limit < 1:
            cli.error("Use a timezone and positive sample size")
        result = list(
            discover(telemetry(), args.since.timestamp(), args.seed, args.limit)
        )
        dump(args.out, result)
        print(len(result), "candidates")
        return
    if args.action == "run":
        result = run(json.loads(args.case.read_text()), args.live, bool(args.live))
    elif args.action == "blind":
        packet, key = blind(
            dict(delegated=args.delegated.read_text(), solo=args.solo.read_text())
        )
        args.out.mkdir(mode=0o700)
        dump(args.out / "packet.json", packet)
        dump(args.out / "key.json", key)
        return
    elif args.action == "regression":
        result = paired_regression(args.argv, args.baseline, args.delegated, args.solo)
    elif args.action == "score":
        grades = unblind(
            *(
                json.loads(p.read_text())
                for p in (
                    args.folder / "packet.json",
                    args.folder / "key.json",
                    args.grades,
                )
            )
        )
        result = dict(evidence=grades, quality=score(grades))
    else:
        with args.csv.open(newline="") as f:
            data = list(csv.DictReader(f))
        quality = None
        if args.quality:
            with args.quality.open(newline="") as f:
                quality = list(csv.DictReader(f))
        result = report(data, args.incomplete, quality)
    json.dump(result, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
