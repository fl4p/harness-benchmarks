"""Grade private history trials in clean sandboxes and verify their metering."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json
import os
from pathlib import Path
import time
import math

import history_fixtures as h
import history_run as runner
from history_cases import CASES, ISSUES
from paired_export import check
from paired_stats import write_csv
from price import price
import run
import tune
import tune_audit


def fixtures(m):
    if "luna_arms" in m:
        import luna_run

        check(
            m["hashes"] == luna_run.hashes() and m["runtime"] == runner.runtime(),
            "Luna runner changed",
        )
        check(
            m["plan"] == luna_run.schedule(m["seed"])
            and m["timeout"] == runner.TIMEOUT
            and m["luna_arms"]
            == dict(efforts=list(luna_run.EFFORTS), python=list(luna_run.PYTHON), shim=luna_run.SHIM),
            "Luna schedule",
        )
        check(
            m["models"] == luna_run.ROUTES and m["settings"] == luna_run.settings(),
            "Luna settings",
        )
    elif "deadlines" in m:
        import effort_run

        check(
            m["hashes"] == effort_run.hashes() and m["runtime"] == runner.runtime(),
            "effort runner changed",
        )
        check(
            m["plan"] == effort_run.schedule(m["seed"])
            and m["deadlines"] == list(effort_run.DEADLINES)
            and m["timeout"] == effort_run.DEADLINES[-1],
            "effort schedule",
        )
        check(
            m["models"] == effort_run.ROUTES and m["settings"] == effort_run.settings(),
            "effort settings",
        )
    else:
        check_baseline(m)
    check(m["issues"] == ISSUES and m["rules"] == runner.RULES, "prompts")
    return bundle_for(m)


def check_baseline(m):
    standard = m["models"] == runner.STANDARD
    models = runner.STANDARD if standard else tune.MODELS
    check(
        m["hashes"] == runner.hashes() and m["runtime"] == runner.runtime(),
        "runner changed",
    )
    check(
        m["plan"] == runner.schedule(m["seed"], standard)
        and m["timeout"] == runner.TIMEOUT,
        "schedule",
    )
    check(
        m["models"] == models
        and m["settings"] == {k: runner.profile(k) for k in models},
        "models",
    )


def bundle_for(m):
    bundle = {}
    for c, (name, rev, sel) in zip(m["calibration"], CASES, strict=True):
        check(c["name"] == name and c["fix"].startswith(rev), "fixture identity")
        files = h.snapshot(c["parent"])
        tests = h.tests(c["fix"], sel)
        check(
            h.fingerprint(files) == c["bad"]["source"]
            and h.fingerprint(tests[0]) == c["tests"],
            "content",
        )
        bundle[name] = (files, tests, c["fixed"])
    return bundle


def collect(work, original):
    submitted = dict(original)
    for name in original:
        path = work / name
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            return None
        if not name.startswith("src/") and path.read_bytes() != original[name]:
            return None
    for p in (work / "src").rglob("*"):
        if p.is_symlink() or (not p.is_dir() and not p.is_file()):
            return None
        if p.suffix == ".py" and p.is_file():
            if p.stat().st_size > 2000000:
                return None
            submitted[p.relative_to(work).as_posix()] = p.read_bytes()
    return submitted


def grade(work, fixture):
    original, hidden, expected = fixture
    files = collect(work, original)
    if files is None:
        return dict(
            grade="invalid",
            public="not_run",
            hidden="not_run",
            changed=None,
            failed_tests="",
            submission="",
        )
    changed = [k for k in files if files[k] != original.get(k)]
    public = h.outcomes(h.execute(files))
    try:
        private = h.outcomes(h.execute(files, hidden))
    except RuntimeError as exc:
        # A patch can break module import before the regression methods run.
        # Reproduce against the intact starter before attributing it to the patch.
        if "E   re.error: bad character range" not in str(exc):
            raise
        check(
            h.outcomes(h.execute(original, hidden)).keys() == expected["hidden"].keys(),
            "starter failed to collect",
        )
        return dict(
            grade="invalid",
            public="pass" if public == expected["public"] else "fail",
            hidden="collection_error",
            changed=len(changed),
            failed_tests="invalid_regular_expression",
            submission=h.fingerprint(files),
        )
    check(
        public.keys() == expected["public"].keys()
        and private.keys() == expected["hidden"].keys(),
        "test coverage",
    )
    a = public == expected["public"]
    b = private == expected["hidden"]
    failures = [k.split("::")[-1] for k, v in private.items() if v != "passed"]
    return dict(
        grade="pass" if a and b else "fail",
        public="pass" if a else "fail",
        hidden="pass" if b else "fail",
        changed=len(changed),
        failed_tests="|".join(failures),
        submission=h.fingerprint(files),
    )


def clock_gap(r):
    gap = r["end_s"] - r["start_s"] - r["wall_s"]
    check(math.isfinite(gap) and gap >= -1 and r["wall_s"] > 0, "invalid elapsed time")
    return gap


def interrupted(d, record):
    """Report partial usage from completed responses separately from ranked attempts."""
    (trace,) = (d / "fh/trace").glob("*/requests.jsonl")
    responses = [e for e in run.lines(trace) if e["kind"] == "response" and e.get("ok")]
    usage = [r["usage"] for r in responses]
    partial = dict(
        record, clock_gap_s=round(clock_gap(record), 3), reported_calls=len(usage)
    )
    if usage:
        partial.update(
            inputs=sum(u["input_tokens"] for u in usage),
            cached=sum(u["input_tokens_details"]["cached_tokens"] for u in usage),
            cache_write=sum(
                u["input_tokens_details"].get("cache_write_tokens", 0) or 0
                for u in usage
            ),
            output=sum(u["output_tokens"] for u in usage),
        )
        partial["reported_calls_usd"] = price(partial)["usd"]
    return partial


def inspect(root, m, j, bundle):
    d = root / f"trial-{j['order']:03d}"
    work = d / "work"
    check((d / "sandbox.sb").read_text() == h.policy(d), "sandbox mismatch")
    check((d / "fh/AGENTS.md").read_text().strip() == runner.RULES, "rules")
    cfg = m["settings"][j.get("effort", j["model"])]
    if "luna_arms" in m:
        # The shim lives in the worker's scratch directory, so confirm it survived the run.
        shim = work / m["luna_arms"]["shim"] / "python"
        if j["python"] == "shim":
            check(
                shim.is_file()
                and not shim.is_symlink()
                and shim.read_bytes() == f'#!/bin/bash\nexec "{h.PY}" "$@"\n'.encode()
                and os.access(shim, os.X_OK),
                "python shim altered",
            )
        else:
            # Only what the worker could run matters: the none arm's PATH never includes the shim directory.
            check(
                not (shim.exists() and os.access(shim, os.X_OK)),
                "unexpected python shim",
            )
    result = run.read(d / "record.json")
    check(clock_gap(result) <= 1, "interrupted worker")
    timeout = result["rc"] == 124
    check(result["rc"] == 0 or timeout, "unfinished worker")
    r, sums = tune_audit.inspect_trace(
        root, m, j, cfg, ISSUES[j["task"]], timeout=timeout, models=m["models"]
    )
    tool_results = [
        e["result"] for e in run.lines(d / "log") if e.get("type") == "tool_end"
    ]
    r.update(
        **sums,
        **(
            dict(
                grade="timeout",
                public="not_run",
                hidden="not_run",
                changed=None,
                failed_tests="",
                submission="",
            )
            if timeout
            else grade(work, bundle[j["task"]])
        ),
        missing_python=any(
            "python: command not found" in text for text in tool_results
        ),
    )
    return {**r, **price(r)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--watch", action="store_true", help="also grade as workers finish"
    )
    parser.add_argument(
        "--recovery", type=Path, help="Directory with the sleep-interrupted jobs rerun"
    )
    args = parser.parse_args()
    root = args.root.resolve()
    m = run.read(root / "manifest.json")
    bundle = fixtures(m)
    todo = {j["order"]: j for j in m["plan"]}
    rows = {}
    replacements = {}
    if args.recovery:
        folder = args.recovery.resolve()
        plan = run.read(folder / "recovery.json")["plan"]
        replacements = {j["order"]: folder for j in plan}
        check(
            plan == [j for j in m["plan"] if j["order"] in replacements],
            "replacement plan",
        )
    excluded = []

    def audit(job):
        try:
            k = job["order"]
            row = inspect(replacements.get(k, root), m, job, bundle)
            row["recovered"] = k in replacements
            return row
        except Exception as e:
            print(
                "audit exception",
                job["order"],
                type(e).__name__,
                str(e)[-180:],
                flush=True,
            )
            return None

    with ThreadPoolExecutor(4) as pool:
        while todo:
            ready = [
                k
                for k in todo
                if (replacements.get(k, root) / f"trial-{k:03d}/record.json").exists()
            ]
            for k in ready:
                d = root / f"trial-{k:03d}"
                original = run.read(d / "record.json")
                check(
                    all(original[key] == val for key, val in todo[k].items()),
                    "source identity",
                )
                check(
                    (clock_gap(original) > 1) == (k in replacements),
                    f"sleep recovery mismatch {k}",
                )
                if k in replacements:
                    excluded.append(interrupted(d, original))
            if not ready:
                if not args.watch:
                    raise ValueError(f"{len(todo)} missing trials")
                time.sleep(5)
                continue
            for k, row in zip(
                ready, pool.map(audit, [todo[k] for k in ready]), strict=True
            ):
                del todo[k]
                if row:
                    rows[k] = row
            print(
                "audited",
                len(rows),
                Counter(r["grade"] for r in rows.values()),
                flush=True,
            )
            (root / "auditing.json").write_text(json.dumps(rows))
    check(
        len(rows) == len(m["plan"]) == len(list(root.glob("trial-*"))),
        "incomplete audit",
    )
    write_csv(root / "history.csv", [rows[k] for k in sorted(rows)])
    if excluded:
        write_csv(root / "interrupted.csv", sorted(excluded, key=lambda r: r["order"]))


if __name__ == "__main__":
    main()
