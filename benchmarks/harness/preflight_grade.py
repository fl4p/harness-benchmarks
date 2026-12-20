"""Audit the sealed pair and run held-out tests in two fresh checkouts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import time

import preflight_launch as launch
from preflight_controls import config, control, hs, pinned
from preflight_data import DATA, PANEL, read_csv, sha, write, require, digest
from boundary_report import read


def frame_hash(run):
    folder = launch.audit.focus_trace.ARCHIVE / run
    task = (folder / "task.md").read_text()
    clean, n = re.subn(
        r"^cwd: /private/tmp/adaptive-client-[\w-]+$", "cwd: {client}", task, flags=re.M
    )
    require(n == 1, "unexpected environment header")
    return sha(clean), digest(folder / "prompt.md")


def verdict(i, invalid, result):
    if invalid:
        require(result is None, "invalid patch cannot be tested")
        return "invalid"
    require(
        result and not result["empty_patch"] and result["grade_seconds"] >= 0,
        "missing grade",
    )
    f, p = len(i["fail_to_pass"]), len(i["pass_to_pass"])
    require(
        result["f2p_total"] == f > 0 and result["p2p_total"] == p > 0, "grade inventory"
    )
    if result["infrastructure_error"] or result["returncode"] in (
        124,
        125,
        126,
        127,
        137,
    ):
        require(not result["passed"], "bad unavailable result")
        return "unavailable"
    ok = bool(
        result["apply_ok"]
        and result["returncode"] == 0
        and result["f2p_passed"] == f
        and result["p2p_passed"] == p
        and not result["f2p_failed"]
        and not result["missing_f2p"]
        and not result["missing_p2p"]
    )
    require(result["passed"] == ok, "inconsistent hidden result")
    return "pass" if ok else "fail"


def grade(root, item, order, live):
    t, *arms = order
    home = root / "workers" / t
    if not control(root, t, item, wait=live):
        return None
    submission = home / "submitted.json"
    while live and not submission.exists():
        if (root / "finished").exists():
            return None
        time.sleep(5)
    manifest = launch.pair(root, t, item, arms, False)
    evidence = manifest["evidence"]
    frames = {frame_hash(v["run"]) for v in evidence.values()}
    require(len(frames) == 1, "unmatched assignment or system prompt")
    task, system = frames.pop()
    result = dict(
        task=t,
        repo=item["repo"],
        round=1,
        first=arms[0],
        opening=task,
        system=system,
        submitted=digest(submission),
    )
    for arm in arms:
        folder = home / arm
        w = read(folder / "worker.json")
        patch = (folder / "model.patch").read_bytes()
        bad = w["invalid"] or not patch.strip()
        link = dict(
            submitted=result["submitted"],
            run=evidence[arm]["run"],
            effort=arm,
            task=t,
            patch=digest(folder / "model.patch"),
            grader=digest(Path(__file__)),
        )
        path = folder / "grade.json"
        if live and not path.exists():
            trial = None if bad else hs.grade(item, patch.decode(), 300)
            pinned(path, dict(link=link, result=trial, state=verdict(item, bad, trial)))
        stored = read(path)
        v = stored["result"]
        state = verdict(item, bad, v)
        require(stored["link"] == link and stored["state"] == state, "stale grade")
        s = w["stats"]
        trace = evidence[arm]["trace"]
        fields = dict(
            run=s["run_id"],
            passed=int(state == "pass"),
            state=state,
            patch=w["patch"],
            grade=digest(path),
            test_edit=int(w["invalid"] and not w.get("timeout")),
            timeout=int(bool(w.get("timeout"))),
            missing=trace.get("missing", 0),
            usd=trace.get("known_usd", s["estimated_usd"]),
            s=s["seconds"],
            elapsed=w["elapsed"],
            started=w["started"],
            model_s=trace["model_s"],
            gap_s=trace["gap_s"],
            grade_s=v["grade_seconds"] if v else 0,
            trace=trace["trace"],
            **{
                k: s[k]
                for k in ("input", "cached", "output", "reasoning", "tools", "requests")
            },
        )
        fields.update(trace.get("counts", {}))
        result.update({arm + "_" + k: v for k, v in fields.items()})
        result["selection_s"] = w["memory"]["seconds"]
        result["selection"] = w["memory"]["excerpt"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("full", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("-j", type=int, default=1)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    launch.register()
    items, order = config(args.root, args.full)
    chosen = order[: args.limit]
    plan = {r["task"]: r for r in read_csv(DATA / PANEL) if not r["exclude"]}

    def job(row):
        pair = grade(args.root, items[row[0]], row, args.live)
        if pair:
            pair.update(
                {
                    k: v
                    for k, v in plan[row[0]].items()
                    if k.endswith(("_arm", "_score", "_cutoff"))
                }
            )
        return pair

    with ThreadPoolExecutor(args.j) as pool:
        results = []
        for j, r in enumerate(pool.map(job, chosen), 1):
            print(j, chosen[j - 1][0], "graded" if r else "omitted", flush=True)
            if r:
                results.append(r)
    if args.export:
        require(len(results) == len(chosen), "incomplete grade batch")
        write(args.export, results)


if __name__ == "__main__":
    main()
