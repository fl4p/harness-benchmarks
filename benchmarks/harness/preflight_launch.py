"""One randomized low and high start per qualifying task. No revision or feedback."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import time

import adaptive_export as audit
import preflight_controls as controls
import verify2_resume as recovery
from verify2_run import ar, notes, worker, digest, read, require, once, write_json

# The parent checked these offline notes for the two test runners. A matching
# tip is shared by the low and high worker. Do not query another project's notes.
PROJECT = {
    "checkout": (
        "Working tree",
        "Use the checked-out source under /testbed. Put any scratch files in /tmp.",
    ),
    "pytest": (
        "Running tests",
        "Use python -m pytest -q with a focused existing test path from the checkout.",
    ),
    "sympy": (
        "Running tests",
        "Run a focused test file with bin/test -C --verbose from the checkout.",
    ),
    "release": ("Project history", "Release notes describe prior versions."),
}


def register():
    notes.NOTES["django"] = PROJECT
    notes.ALLOWED["django"] = ("checkout", "pytest", "sympy")
    for language, runner in [("pytest", "pytest"), ("sympy", "sympy")]:
        notes.NOTES[language] = {k: PROJECT[k] for k in ("checkout", runner, "release")}
        notes.ALLOWED[language] = ("checkout", runner)


def selection(home, t, i, live):
    folder = home / "selection"
    marker = folder / "memory.json"
    lang = "sympy" if i["repo"] == "sympy/sympy" else "pytest"
    if live and not marker.exists():
        project = home / "project"
        subprocess.run(["git", "init", "-q", project], check=True)
        place = project / ".claude/memory"
        place.mkdir(parents=True, exist_ok=True)
        for k, (title, body) in notes.NOTES[lang].items():
            (place / (k + ".md")).write_text(
                f"---\nname: {k}\ndescription: {title}\n---\n{body}\n"
            )
        row = notes.lookup(project, folder / t, dict(lang=lang, brief=notes.brief(i)))
        write_json(
            marker,
            dict(
                rows={t: row},
                code=digest(Path(notes.__file__)),
                ranker=digest(Path(worker.memory.__file__)),
            ),
        )
    _, _, r = worker.excerpt(home, t, i)
    require(
        r["ids"] and set(r["ids"]) <= set(notes.ALLOWED[lang]), "invalid project note"
    )


def fingerprint(home):
    paths = [
        Path(__file__),
        Path(recovery.__file__),
        Path(recovery.run.__file__),
        Path(audit.__file__),
        Path(audit.focus_trace.__file__),
    ]
    return ar.inputs(home) | {p.name: digest(p) for p in paths}


def pair(root, t, i, arms, live, only_prepare=False):
    home = root / "workers" / t
    ctrl = root / "controls" / (t + ".json")
    if not controls.control(root, t, i, wait=live):
        print("ineligible", t, flush=True)
        return
    if live:
        home.mkdir(parents=True, exist_ok=True)
    selection(home, t, i, live)
    inputs = dict(
        task=t,
        order=arms,
        plan=digest(root / "plan.json"),
        control=digest(ctrl),
        files=fingerprint(home),
    )
    if live:
        once(home / "inputs.json", inputs)
    require(read(home / "inputs.json") == inputs, "inputs changed")
    if only_prepare:
        return
    evidence = {}
    for arm in arms:
        folder = home / arm
        w = recovery.attempt(home, t, i, arm, live=live)
        require(
            w["stats"] == read(folder / "usage.json")
            and w["prompt"] == digest(folder / "prompt.txt"),
            "wrong attempt",
        )
        if w.get("timeout"):
            trace = w["wire"]
        else:
            trace = audit.wire(home, folder, i, w)
        evidence[arm] = dict(
            worker=digest(folder / "worker.json"),
            trace=trace,
            patch=digest(folder / "model.patch"),
            run=w["stats"]["run_id"],
        )
    lo, hi = evidence["low"], evidence["high"]
    require(
        lo["trace"]["schema"] == hi["trace"]["schema"]
        and lo["run"] != hi["run"]
        and (home / "low/prompt.txt").read_bytes()
        == (home / "high/prompt.txt").read_bytes()
        and inputs["files"] == fingerprint(home),
        "unmatched pair",
    )
    result = dict(inputs=digest(home / "inputs.json"), evidence=evidence)
    if live:
        once(home / "submitted.json", result)
    require(read(home / "submitted.json") == result, "changed pair")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("-j", type=int, default=4)
    p.add_argument("--live", action="store_true")
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument(
        "--stop-starting",
        type=float,
        help="Unix time after which no new pairs are started",
    )
    args = p.parse_args()
    register()
    items, order = controls.config(args.root, args.full)

    def job(row):
        t, *arms = row
        if args.stop_starting is not None and time.time() >= args.stop_starting:
            return "deferred", t
        manifest = pair(args.root, t, items[t], arms, args.live, args.prepare)
        return ("ready" if args.prepare else "paired" if manifest else "excluded"), t

    with ThreadPoolExecutor(args.j) as pool:
        for j, (status, t) in enumerate(
            pool.map(job, order[: args.limit], buffersize=args.j), 1
        ):
            print(status, j, t, flush=True)


if __name__ == "__main__":
    main()
