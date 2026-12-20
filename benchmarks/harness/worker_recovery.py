"""Paired worker recovery experiment. A fresh client and isolated tree per launch."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import subprocess
import time

import worker_replay as r

KEYS = [k for k in r.TASKS if not k.startswith("page-")]
PATCH = ("feedback", "review", "revision")
SEED = 121418


def route(stage):
    if stage == "review":
        return dict(r.route("pi-high"), role="reviewer")
    return r.route("fh-low" if stage in ("low", "blind-low") else "fh-high")


def source(stage):
    if stage.startswith("blind-") or stage == "low-feedback":
        return "low"
    if stage in (*PATCH, "repeat"):
        return "high"
    return None


def tree(work):
    return {
        p.relative_to(work).as_posix(): p.read_bytes()
        for p in work.rglob("*")
        if ".git" not in p.relative_to(work).parts
        and p.is_file()
        and not p.is_symlink()
    }


def inputs(base, f, stage):
    root = base / "runs" / f.key
    prompt = r.prompt(f)
    files = f.starter
    meta = dict(route=route(stage))
    if source(stage):
        parent = root / source(stage)
        verdict = r.load(parent / "verdict")
        if verdict["passed"]:
            raise ValueError("No retry on success")
        meta["parent"] = r.load(parent / "stats")["run_id"]
    if stage in PATCH or stage == "low-feedback":
        files = tree(parent / "work")
        if r.h.fingerprint(files) != verdict["source"]:
            raise ValueError("Failed patch changed")
        symptom = r.load(base / "symptoms.json")[f.key]
        if symptom["source"] != verdict["source"] or not symptom["message"].strip():
            raise ValueError("Unmatched symptom")
        context = (
            "\nThe current tree contains a failed attempt. External check feedback: "
            + symptom["message"]
        )
        if stage == "review":
            prompt = (
                r.delegate.task_scope("reviewer", "native")
                + " Use /bin/bash offline. Review the current implementation against this assignment. "
                + f.brief
                + context
                + "\nGive a short actionable review for the next worker."
            )
        else:
            prompt += (
                context
                + "\nRevise this implementation to meet the original requirements and verify."
            )
            if stage == "revision":
                prompt += (
                    "\nAdvisory review, check before applying:\n"
                    + (root / "review" / "answer").read_text()
                )
                meta["review"] = r.load(root / "review" / "stats")["run_id"]
    meta.update(task=r.h.digest(prompt.encode()), initial=r.h.fingerprint(files))
    return files, prompt, meta


def launch(base, f, stage, checks):
    out = base / "runs" / f.key / stage
    work = out / "work"
    files, prompt, meta = inputs(base, f, stage)
    cfg = meta["route"]
    if not (out / "stats").exists():
        con = r.routing.connection(
            cfg, {}, r.load(Path.home() / ".pi/agent/models.json")
        )
        out.mkdir(parents=True)
        work.mkdir()
        r.h.write(work, files)
        subprocess.run(["/usr/bin/git", "init", "-q"], cwd=work, check=True)
        r.save(out / "launch", dict(meta, start=time.time()))
        stats = {}
        try:
            answer, stats = r.telemetry.execute(
                lambda: r.runtime.run(cfg, con, work, work, prompt, stats),
                cfg,
                "codex",
                True,
                stats,
            )
            (out / "answer").write_text(answer)
        finally:
            r.save(out / "stats", stats)
    stats = r.load(out / "stats")
    if (
        not meta.items() <= r.load(out / "launch").items()
        or not (out / "answer").read_text().strip()
        or stats.get("estimated_usd") is None
        or stats.get("reported_model") != cfg["model"]
        or stats.get("metered") != stats.get("requests")
        or not stats.get("metered")
    ):
        raise ValueError(f"Unverified launch {out}")
    if not (out / "verdict").exists():
        if stage == "review":
            if tree(work) != files:
                raise ValueError("Reviewer modified files")
            result = dict(passed=None, reason="review")
        else:
            result = r.grade(f, work, checks)
            if result["reason"] == "unverified" or not result.get("source"):
                raise ValueError((out, result))
        r.save(out / "verdict", result)
        print(f.key, stage, stats["seconds"], result["passed"], flush=True)


def schedule(base, keys, phase):
    rng = random.Random(SEED)
    keys = list(keys)
    rng.shuffle(keys)
    for i, k in enumerate(keys):
        if phase == "first":
            stages = ["high", "low"][:: 1 if i % 2 else -1]
        else:
            stages = []
            for first, retries in (
                ("low", ["blind-low", "blind-high"]),
                ("high", ["repeat", "feedback", "review"]),
            ):
                if not r.load(base / "runs" / k / first / "verdict")["passed"]:
                    stages.extend(retries)
            rng.shuffle(stages)
        for stage in stages:
            yield k, stage


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("phase", choices=["first", "retry"])
    parser.add_argument("tasks", nargs="*", choices=None)
    parser.add_argument("-j", type=int, default=4)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    base = args.base.resolve()
    keys = args.tasks or KEYS
    if not set(keys) <= set(KEYS) or len(keys) != len(set(keys)):
        parser.error("Unknown or duplicate assignment")
    jobs = list(schedule(base, keys, args.phase))
    if not args.live:
        print(jobs)
        return

    def trial(job):
        k, stage = job
        f = r.cases.fixture(k)
        checks = r.load(base / (k + ".checks"))
        r.validate(f, checks)
        launch(base, f, stage, checks)
        if stage == "review":
            launch(base, f, "revision", checks)

    with ThreadPoolExecutor(args.j) as pool:
        list(pool.map(trial, jobs))


if __name__ == "__main__":
    main()
