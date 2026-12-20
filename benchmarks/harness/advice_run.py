"""Full repair crossover for removing only the advice on editing history."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import secrets
import tempfile
from unittest.mock import patch

import clause_split
import decision_run as trial
import history_fixtures as h
import paired
import prompt_run as harness
from paired_export import check
from paired_stats import DATA
import run

SEED = 9135
ARMS = ("base", "trim")
ISSUES, cases, wire = trial.ISSUES, trial.cases, trial.wire
location, expanded, render = trial.location, trial.expanded, trial.render
combined = trial.combined
PREREG = dict(
    primary="Estimated total USD per pass, trim / base, both rounds including failures",
    method="Two-sided whole-issue label swaps at 0.05, 10000 paired issue resamples for 95% intervals",
    secondary="Pass counts, Bash calls, model turns, timing, output, prompt usage and batching are exploratory",
    contrast="Drop the four transcript-management sentences, keep the image sentence",
)


def schedule():
    rng = random.Random(SEED)
    tasks = list(ISSUES)
    rng.shuffle(tasks)
    first = set(tasks[: len(tasks) // 2])
    plan = []
    for r in range(2):
        rng.shuffle(tasks)
        for task in tasks:
            order = ARMS if (task in first) != bool(r) else ARMS[::-1]
            plan.append(
                dict(pair=len(plan) + 1, task=task, repeat=r + 1, clients=list(order))
            )
    return plan


def templates(stock):
    split = clause_split.systems(stock)
    start = stock.index("Your editable context is stored in {transcript_path}.")
    end = stock.index("To view an image,", start)
    check(
        split["01"] == stock[:start] + stock[end:] and split["11"] == stock,
        "unexpected deletion",
    )
    return dict(base=stock, trim=split["01"])


def probe(root, mem):
    # Reuse the calibrated two-arm FreeHand probe, with equal-length directory names.
    messages = templates(harness.batch.stock())
    tools = None

    def mock(raw, project):
        nonlocal tools
        if tools is None:
            tools = json.loads(raw)["tools"]
        harness.verify(raw, messages, tools, {d})
        return harness.launch.simulated(raw, project)

    with wire.gateway("mock", mock) as server:
        for arm in ARMS:
            d = root / "probe" / arm
            (d / "work/.tmp").mkdir(parents=True)
            (d / "system").write_text(render(messages, d))
            (d / "private").write_text("private")
            sess = harness.launch.Session(d, "freehand", server)
            sess.cmd[1] = str(run.HERE / "batch_meter.py")
            sess.env["FH_BENCH_PROMPT"] = str(d / "system")
            try:
                sess.turn(harness.launch.prompt("Exercise Bash once.", mem))
                check(
                    (d / "work/.tmp/executed").is_file()
                    and all(
                        len(list(run.lines(d / name))) == 2
                        for name in ("tools.jsonl", "wire-1")
                    ),
                    "Bash probe",
                )
            finally:
                sess.close()
    return messages, tools


def hashes():
    return {
        **trial.hashes(),
        **{
            p.name: h.digest(p.read_bytes())
            for p in (Path(__file__), Path(clause_split.__file__))
        },
    }


def design(jobs, mem, templates, tools):
    with patch.multiple(
        trial.compact, ARMS=ARMS, SEED=SEED, hashes=hashes, schedule=schedule
    ):
        return dict(
            trial.compact.design(jobs, mem, templates, tools), preregistration=PREREG
        )


def verify(m):
    ref = run.read(DATA / "decision-manifest.json")
    check(
        all(
            m[k] == ref[k]
            for k in (
                "calibration",
                "runtime",
                "model",
                "effort",
                "issues",
                "prompts",
                "memory_hash",
            )
        ),
        "reference drift",
    )
    check(
        m["system"]["base"] == ref["system"]["000"]
        and m["system"]
        == {
            k: h.digest(v.encode()) for k, v in templates(harness.batch.stock()).items()
        },
        "system drift",
    )
    check(m["schema"] == dict.fromkeys(ARMS, ref["schema"]["000"]), "tool drift")
    check(
        m["preregistration"] == PREREG
        and m["seed"] == SEED
        and m["plan"] == schedule(),
        "design drift",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=24)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    root = (
        args.resume or Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-advice."))
    ).resolve()
    print(root, flush=True)
    mem = (root / "memory").read_text() if args.resume else harness.launch.memory()
    messages, tools = probe(root / ("check-" + secrets.token_hex(4)), mem)
    expected = design(args.jobs, mem, messages, tools)
    if args.resume:
        m = run.read(root / "manifest.json")
        check(all(m[k] == v for k, v in expected.items()), "changed configuration")
    else:
        cal = harness.history.preflight()
        with ThreadPoolExecutor(4) as pool:
            cal += list(pool.map(cases.calibrate, trial.EXTRA))
        m = dict(expected, calibration=cal, project="fhbench-" + secrets.token_hex(6))
        paired.save(root / "manifest.json", m)
        (root / "memory").write_text(mem)
    verify(m)
    print("Both system prompts, Bash and all 32 issues verified", flush=True)
    if args.live:
        trial.launch(root, m, mem, messages, tools)


if __name__ == "__main__":
    with combined():
        main()
