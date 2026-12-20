"""Rehearse parent-reviewed, fixed project notes through the real shortlist CLI."""

import argparse
from pathlib import Path
import subprocess
import json
import time

import adaptive_controls as controls
import adaptive_features as features
from boundary_report import require, digest
from repair_effort import write_json
import swebench_container_runtime as rt
import memory

NOTES = {
    "django": {
        "test-sqlite": (
            "Running Django tests in the offline checkout",
            "Run a focused module from the repository root with ./tests/runtests.py --settings=test_sqlite --parallel 1 <module>. Test labels omit the tests/ prefix.",
        ),
        "checkout": (
            "Django source and regression tests",
            "This checkout has a single base commit. The Django package under django/ is the one to change. Keep scratch reproductions outside the checkout.",
        ),
        "changelog": (
            "Release note organization",
            "Release notes are organized by version under docs/releases/.",
        ),
    },
    "go": {
        "csv": (
            "CSV reader and writer test conventions",
            "The reader and writer use package csv. The original reader_test.go and writer_test.go exercise existing behavior. Keep the existing exported API compatible.",
        ),
        "toolchain": (
            "Go module tests",
            "This offline module has no external dependencies. The Go executable is /usr/local/go/bin/go. Use a scratch GOCACHE.",
        ),
        "release": (
            "Release archives",
            "Archive names include the operating system and architecture.",
        ),
    },
    "ts": {
        "paths": (
            "TypeScript explorer path utilities",
            "The explorer utility imports its path helper using an explicit .ts extension. It runs under Node with native type stripping.",
        ),
        "strict": (
            "TypeScript module tests",
            "Check both utility files together using tsc --strict --noEmit --target es2022 --module nodenext --allowImportingTsExtensions explorer-paths.ts path.ts.",
        ),
        "desktop": (
            "Desktop UI release",
            "User-facing app builds have separate release notes.",
        ),
    },
}
# Reviewed for these specific assignments. Release notes are irrelevant.
ALLOWED = {
    "django": ("test-sqlite", "checkout"),
    "go": ("csv", "toolchain"),
    "ts": ("paths", "strict"),
}


def brief(i):
    return i["brief"] if "lang" in i else controls.swe.PROMPT_CONTAINER_TMPL.format(**i)


def lookup(project, folder, i):
    lang = i.get("lang", "django")
    folder.mkdir(parents=True, exist_ok=True)
    t = folder / "task.md"
    t.write_text(brief(i))
    start = time.monotonic()
    res = json.loads(
        subprocess.check_output(
            [features.DELEGATE, "memory", "worker", "--task", t], cwd=project
        )
    )
    seconds = round(time.monotonic() - start, 3)
    require(
        res["searched"] == len(NOTES[lang])
        and not res["issues"]
        and all(r["source"] == "checkout" for r in res["candidates"]),
        "unexpected memory",
    )
    names = [Path(r["file"]).stem for r in res["candidates"]]
    ids = [k for k in names if k in ALLOWED[lang]][:2]
    selected = "\n\n".join(NOTES[lang][k][1] for k in ids)
    note = folder / "selection.md"
    note.write_text(selected)
    context = memory.reviewed(note) if selected else ""
    return dict(
        candidates=names,
        ids=ids,
        seconds=seconds,
        brief=digest(t),
        excerpt=digest(note),
        bytes=len(context.encode()),
    )


def prepare(root):
    root.mkdir(exist_ok=True, parents=True)
    rows = {}
    for lang, notes in NOTES.items():
        project = root / ("project-" + lang)
        subprocess.run(["git", "init", "-q", project], check=True)
        place = project / ".claude/memory"
        place.mkdir(exist_ok=True, parents=True)
        for k, (desc, body) in notes.items():
            (place / (k + ".md")).write_text(
                f"---\nname: {k}\ndescription: {desc}\n---\n{body}\n"
            )
    for t, i in (features.cases() | controls.candidates()).items():
        rows[t] = lookup(root / ("project-" + i.get("lang", "django")), root / t, i)
    write_json(
        root / "memory.json",
        dict(
            rows=rows,
            code=digest(Path(__file__)),
            ranker=digest(rt.DELEGATE_SCRIPTS / "memory.py"),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    prepare(p.parse_args().root)
