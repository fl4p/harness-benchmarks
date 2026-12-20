"""Private, read-only coverage diagnostic. Print counts only, never task text or IDs."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import textwrap

from preflight_data import DATA, extract, require
from preflight_fit import predict
from preflight_report import historical

CUTOFF = datetime.fromisoformat("2026-12-20T10:29:57+00:00").timestamp()
START = "\n\nImplement the scoped change and run a focused check. Report changed paths and verification. "
END = ", commits, delegation or access to secrets.\n\n"
SCOPE = (
    START
    + "Use /bin/bash. Work inside the repository. Use $TMPDIR for scratch. No network"
    + END
)


def read_assignment(path, project, web):
    try:
        if not path.is_file() or path.is_symlink() or path.parent.is_symlink():
            return "missing", None
        with path.open() as f:
            if (f.readline(), f.readline()) != ("<context>\n", "<environment>\n"):
                return "unknown_header", None
            cwd = f.readline()
            if not cwd.startswith("cwd: /"):
                return "unknown_header", None
            if cwd != f"cwd: {project}\n":
                return "elsewhere", None
            if web != "offline":
                return "unmatched", None
            body = f.read()
    except (OSError, UnicodeError):
        # A file exception can carry a private run ID and absolute path.
        return "missing", None
    before, marker, brief = body.partition(SCOPE)
    if (
        not marker
        or not brief.strip()
        or before.find("</environment>") < 0
        or before.find("</context>") < before.find("</environment>")
        or body.count(START) != 1
        or body.count(END) != 1
    ):
        return "unmatched", None
    return None, brief.strip()


def assignments(state, project):
    """Only score complete, unambiguous briefs from the original offline template."""
    counts = dict(eligible=0, missing=0, unknown_header=0, elsewhere=0, unmatched=0)
    seen = set()
    texts = []
    with (state / "runs.jsonl").open() as journal:
        for line in journal:
            x = json.loads(line)
            if not (
                x.get("event") == "start"
                and x.get("benchmark") is False
                and x.get("role") == "worker"
                and x.get("harness") == "freehand"
                and x.get("prompt") == "compact-both"
                and not x.get("retry_of")
                and x["at"] < CUTOFF
            ):
                continue
            key = x["run_id"]
            require(
                re.fullmatch("[0-9a-f]{24}", key) and key not in seen, "invalid start"
            )
            seen.add(key)
            counts["eligible"] += 1
            path = state / "transcripts" / key / "task.md"
            error, text = read_assignment(path, project, x.get("web"))
            if error:
                counts[error] += 1
            else:
                texts.append(text)
    require(texts, "no matching assignments")
    return counts | dict(matched=len(texts)), list(dict.fromkeys(texts))


def variations(brief):
    words = " ".join(brief.split())
    yield "original", brief
    yield "one_line", words
    for width in (50, 72, 100):
        yield (
            f"wrap_{width}",
            textwrap.fill(words, width, break_long_words=False, break_on_hyphens=False),
        )


def coverage(training, texts):
    rows = []
    groups = {"one_line": [], "multiline": [], "all": []}
    for i, brief in enumerate(texts):
        groups["all"].append(i)
        groups["one_line" if len(brief.splitlines()) == 1 else "multiline"].append(i)
        for style, version in variations(brief):
            rows.append(dict(task=(i, style), **extract(version)))
    scores = predict(training, rows, False)
    out = {}
    for group, ids in groups.items():
        if not ids:
            continue
        summary = out[group] = dict(n=len(ids))
        for rule in ("gain_arm", "difficulty_arm"):
            summary[rule] = {}
            baseline = {i for i in ids if scores[i, "original"][rule] == "low"}
            for style, _ in variations("example"):
                low = {i for i in ids if scores[i, style][rule] == "low"}
                summary[rule][style] = dict(
                    low=len(low),
                    to_low=len(low - baseline),
                    to_high=len(baseline - low),
                )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("state", type=Path)
    p.add_argument("project", type=Path)
    a = p.parse_args()
    counts, texts = assignments(a.state, a.project.resolve())
    _, training = historical(DATA)
    print(
        json.dumps(dict(selection=counts, distinct=coverage(training, texts)), indent=2)
    )
