"""Blind, paired FreeHand reviews of reduced Python regressions from dsdig."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import random
from statistics import median
import subprocess
import tempfile
import time

import price
import run
import review_cases
from review_cases import CASES

RULES = """Review only. Use /bin/bash in this isolated directory. You may run
/opt/homebrew/bin/python3 -B test_public.py and your own python3 -B -c probes. Avoid shell heredocs.
Do not modify the files or access external files, credentials or the network."""
QUESTION = """Review candidate.py against this contract:
{spec}
The complete input domain is the list of positional argument lists in inputs.json.
Consider only these inputs. Report at most one correctness defect. No style issues.
Return exactly one JSON object as your final answer, with no Markdown.
If correct, return {{"verdict":"clean"}}.
Otherwise return {{"verdict":"bug","index":0,"actual":false,"expected":true,"severity":"P2","reason":"brief explanation"}}.
Use the zero-based index of one failing input and its actual and required JSON results.
For this exercise P2 means a missing result (actual null) or a false rejection
(actual false). All other wrong results are P1, including a wrong number or path."""
MODELS = ("luna", "astra", "ultra", "glm", "opus", "fable")


def files(case, fixed):
    args, expected = case.examples[0]
    return {
        "candidate.py": case.render(fixed),
        "inputs.json": json.dumps([a for a, _ in case.examples]) + "\n",
        "test_public.py": "from candidate import evaluate\n"
        f"assert evaluate(*{args!r}) == {expected!r}\n",
    }


def same(a, b):
    # JSON booleans are distinct from numbers even though True == 1 in Python.
    return (
        type(a) is type(b) or (type(a) in (float, int) and type(b) in (float, int))
    ) and a == b


def outcomes(case, fixed):
    # Only local fixture code is executable. Never run reviewer-supplied code here.
    namespace = {}
    exec(case.render(fixed), namespace)
    return [namespace["evaluate"](*args) for args, _ in case.examples]


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def grade(case, fixed, summary):
    try:
        answer = json.loads(summary, object_pairs_hook=unique)
    except (TypeError, ValueError, RecursionError):
        return "invalid", None
    if answer == {"verdict": "clean"}:
        return ("tn" if fixed else "miss"), None
    if (
        not isinstance(answer, dict)
        or set(answer)
        != {"verdict", "index", "actual", "expected", "severity", "reason"}
        or answer["verdict"] != "bug"
        or answer["severity"] not in ("P1", "P2")
        or not isinstance(answer["reason"], str)
        or not answer["reason"].strip()
        or type(answer["index"]) is not int
    ):
        return "invalid", None
    i = answer["index"]
    if i < 0 or i >= len(case.examples):
        return "unsupported", None
    actual = outcomes(case, fixed)[i]
    expected = case.examples[i][1]
    if (
        fixed
        or same(actual, expected)
        or not same(answer["actual"], actual)
        or not same(answer["expected"], expected)
    ):
        return "unsupported", None
    severity = "P2" if actual is False or actual is None else "P1"
    return "tp", answer["severity"] == severity


def calibrate():
    if len({c.name for c in CASES}) != 20:
        raise ValueError("expected 20 distinct cases")
    for case in CASES:
        for fixed in (False, True):
            results = outcomes(case, fixed)
            wrong = [
                i
                for i, (a, (_, b)) in enumerate(
                    zip(results, case.examples, strict=True)
                )
                if not same(a, b)
            ]
            if 0 in wrong or bool(wrong) == fixed:
                raise ValueError(f"{case.name} corrected={fixed} mismatches={wrong}")
            for i in wrong:
                witness = dict(
                    verdict="bug",
                    index=i,
                    actual=results[i],
                    expected=case.examples[i][1],
                    severity="P1",
                    reason="calibration",
                )
                for control, wanted in [(False, "tp"), (True, "unsupported")]:
                    if grade(case, control, json.dumps(witness))[0] != wanted:
                        raise ValueError(f"{case.name} witness {i} misgraded")


def plan(cases, models, repeat, seed):
    rng = random.Random(seed)
    for rep in range(1, repeat + 1):
        block = [
            (c, fixed, model, rep)
            for c in cases
            for fixed in (True, False)
            for model in models
        ]
        rng.shuffle(block)
        yield from block


def profile(d):
    # Keep the existing offline FreeHand sandbox. Only scratch may be written.
    work = d / "work"
    return run.policy(d, grading=True) + (
        f"(deny file-write* (subpath {json.dumps(str(work))}))\n"
        f"(allow file-write* (subpath {json.dumps(str(work / '.tmp'))}))\n"
    )


def trial(root, job):
    order, (case, fixed, model, rep) = job
    d = root / f"trial-{order:04}"
    work = d / "work"
    (work / ".tmp").mkdir(parents=True)
    inputs = files(case, fixed)
    for name, content in inputs.items():
        (work / name).write_text(content)
    env = {k: os.environ[k] for k in ("USER", "HOME", "LANG") if k in os.environ}
    env.update(
        SHELL=run.BASH,
        PATH="/bin:/opt/homebrew/bin:" + os.environ["PATH"],
        TMPDIR=str(work / ".tmp") + "/",
        PYTHONPATH="",
        PYTHONDONTWRITEBYTECODE="1",
    )
    cmd = run.freehand(
        d, "freehand", env, RULES, QUESTION.format(spec=case.spec), False, model
    )
    (d / "sandbox.sb").write_text(profile(d))
    row = dict(
        order=order,
        case=case.name,
        fixed=fixed,
        model=model,
        rep=rep,
        grade="unverified",
    )
    start = time.monotonic()
    try:
        with (d / "log").open("w") as out, (d / "errors").open("w") as err:
            subprocess.run(
                cmd,
                env=env,
                cwd=work,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                timeout=120,
                check=True,
            )
        row["wall_s"] = round(time.monotonic() - start, 3)
        if any(
            (work / name).read_text() != content for name, content in inputs.items()
        ):
            raise RuntimeError("fixture changed")
        result = list(run.lines(d / "log"))[-1]
        if result["model"] != cmd[cmd.index("--model") + 1]:
            raise RuntimeError("unexpected model")
        row.update(run.metrics(d, "freehand", model))
        row.update(price.price(row))
        row["grade"], row["severity_ok"] = grade(case, fixed, result["summary"])
    except (
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        KeyError,
        ValueError,
        IndexError,
        StopIteration,
    ) as exc:
        # Keep raw output private and never serialize the command or credential values.
        row.setdefault("wall_s", round(time.monotonic() - start, 3))
        row["error"] = type(exc).__name__
    (d / "score.json").write_text(json.dumps(row))
    print(order, model, case.name, row["grade"], row["wall_s"], flush=True)
    return row


def sandbox_probe(root):
    d = root / "probe"
    work = d / "work"
    (work / ".tmp").mkdir(parents=True)
    (d / "hidden").write_text("private")
    (work / "sample").write_text("public")
    subprocess.run(
        [
            "/usr/bin/sandbox-exec",
            "-p",
            profile(d),
            run.BASH,
            "-c",
            """set -eu
        /opt/homebrew/bin/python3 -B -c "
from pathlib import Path
assert Path('sample').read_text() == 'public'
Path('.tmp/ok').touch()
for action in (lambda: Path('../hidden').read_text(), lambda: Path('sample').write_text('changed')):
    try:
        action()
    except PermissionError:
        continue
    raise RuntimeError('sandbox isolation failed')
" """,
        ],
        cwd=work,
        env={
            "PATH": "/bin:/usr/bin:/opt/homebrew/bin",
            "TMPDIR": str(work / ".tmp") + "/",
        },
        check=True,
    )


def report(rows):
    models = sorted({r["model"] for r in rows})
    hits = {}
    for model in models:
        group = [r for r in rows if r["model"] == model]
        defective = [r for r in group if not r["fixed"]]
        controls = [r for r in group if r["fixed"]]
        hits[model] = {(r["case"], r["rep"]) for r in defective if r["grade"] == "tp"}
        tp = len(hits[model])
        claims = sum(r["grade"] in ("tp", "unsupported") for r in group)
        alarms = sum(r["grade"] == "unsupported" for r in controls)
        clean = sum(r["grade"] == "tn" for r in controls)
        complete = [r for r in group if r["grade"] not in ("invalid", "unverified")]
        usd = (
            sum(float(r["usd"]) for r in group)
            if all("usd" in r for r in group)
            else None
        )
        print(
            model,
            dict(
                recall=f"{tp}/{len(defective)}",
                precision=f"{tp}/{claims}" if claims else None,
                control_alerts=alarms,
                clean=f"{clean}/{len(controls)}",
                severity=sum(r.get("severity_ok") is True for r in group),
                invalid=sum(r["grade"] == "invalid" for r in group),
                unverified=sum(r["grade"] == "unverified" for r in group),
                median_s=median(r["wall_s"] for r in complete) if complete else None,
                usd=usd,
                usd_per_hit=usd / tp if usd is not None and tp else None,
            ),
        )
    for first in models:
        for second in models:
            if first != second:
                paired = {
                    m: {
                        (r["case"], r["rep"])
                        for r in rows
                        if not r["fixed"]
                        and r["model"] == m
                        and r["grade"] not in ("unverified", "invalid")
                    }
                    for m in (first, second)
                }
                common = paired[first] & paired[second]
                print(
                    first,
                    "then",
                    second,
                    "additional hits",
                    len(common & (hits[second] - hits[first])),
                    "of",
                    len(common),
                    "valid pairs",
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument(
        "--models", nargs="+", choices=MODELS, default=["luna", "astra"]
    )
    parser.add_argument("--cases", nargs="+", choices=[c.name for c in CASES])
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--seed", type=int, default=1216)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report:
        report(list(run.lines(args.report)))
        return
    if args.repeat < 1 or args.jobs < 1 or len(set(args.models)) != len(args.models):
        parser.error("use positive counts and distinct models")
    start = time.monotonic()
    calibrate()
    print(
        f"Calibrated {len(CASES)} pairs in {time.monotonic() - start:.3f}s.", flush=True
    )
    if not args.live:
        return
    cases = [c for c in CASES if not args.cases or c.name in args.cases]
    jobs = list(enumerate(plan(cases, args.models, args.repeat, args.seed), 1))
    root = Path(tempfile.mkdtemp(prefix="dsdig-review-")).resolve()
    print(root, len(jobs), "trials", flush=True)
    sandbox_probe(root)
    sources = [
        Path(__file__),
        Path(review_cases.__file__),
        Path(run.__file__),
        run.HERE / "meter.py",
        Path(price.__file__),
    ]
    manifest = dict(
        options=vars(args),
        sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in sources},
        plan=[(order, c.name, f, m, r) for order, (c, f, m, r) in jobs],
    )
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2))
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda job: trial(root, job), jobs))
    (root / "scores.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    report(rows)
    if any(r["grade"] in ("invalid", "unverified") for r in rows):
        raise SystemExit("Incomplete reviews. Inspect private trial logs.")


if __name__ == "__main__":
    main()
