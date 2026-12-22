"""Audit the two empty shortlists without altering the previously sealed runner.

Run the frozen pair, grade and replay entry points inside installed(). All
nonempty rows still use their original selection, fingerprints and wire checks.
"""

from contextlib import contextmanager
import json
import re
from pathlib import Path
from unittest.mock import patch

import preflight_launch as launch
import archive
from archive import open_text
from boundary_report import digest, require

EMPTY = {"sphinx-doc__sphinx-9104", "pydata__xarray-3905"}
INSTRUCTION = (
    "Implement the scoped change and run a focused check. Report changed paths and "
    "verification. Use /bin/bash. Work inside /testbed. Use /tmp for scratch. "
    "No network, commits, delegation or access to secrets."
)


def empty_assignment(record, body, prompt):
    header, sep, task = body.partition("</context>\n\n")
    require(
        record["ids"] == []
        and record["candidates"] == ["release"]
        and record["bytes"] == 0
        and record["excerpt"] == launch.audit.sha("")
        and re.fullmatch(
            r"<context>\n<environment>\ncwd: /private/tmp/adaptive-client-[\w-]+\n"
            r"os: macOS [\d.]+ \(arm64\)\nshell: bash \(commands run in bash -lc\)\n"
            r"date: \d{4}-\d{2}-\d{2}\n</environment>\n",
            header,
        )
        and sep
        and task == INSTRUCTION + "\n\n" + prompt.strip(),
        "wrong empty assignment",
    )


def empty_wire(root, folder, item, w):
    audit = launch.audit
    ft = audit.focus_trace
    stats = w["stats"]
    home = ft.ARCHIVE / stats["run_id"]

    def hashes():
        return {k: archive.digest(home / k) for k in audit.FILES}

    before = hashes()

    def lines(name):
        with open_text(home / name) as stream:
            return list(map(json.loads, stream))

    tr = lines("trace/requests.jsonl")
    timing = ft.timing(tr, stats)
    ft.observations(lines("events.jsonl"), stats)
    blobs = {r["h"]: r["v"] for r in lines("trace/blobs.jsonl")}
    requests = [r for r in tr if r["kind"] == "request"]
    first = requests[0]
    frame = blobs[first["frame"]]
    require(
        frame["model"] == launch.ar.repair.REPORTED
        and frame["reasoning_effort"] == w["effort"]
        and not stats["compactions"]
        and not ft.cache(tr)["prefix_changes"]
        and all(k in blobs for r in requests for k in r["add"]),
        "unexpected request",
    )
    system, user = (blobs[x] for x in first["add"])
    body = user["content"].strip()
    require(
        system["role"] == "system"
        and user["role"] == "user"
        and system["content"].strip() == (home / "prompt.md").read_text().strip()
        and audit.sha(
            system["content"].strip().replace("/testbed", "{benchmark_workdir}")
        )
        == stats["system_sha256"]
        and body == (home / "task.md").read_text().strip(),
        "wrong messages",
    )
    selected, _, record = launch.worker.excerpt(root, w["task"], item)
    require(not selected and record == w["memory"], "memory mismatch")
    empty_assignment(record, body, (folder / "prompt.txt").read_text())
    require(hashes() == before, "trace drift")
    return timing | dict(
        trace=audit.sha(json.dumps(before, sort_keys=True)),
        schema=audit.sha(json.dumps(frame["tools"], sort_keys=True)),
    )


@contextmanager
def installed():
    original, fingerprint, wire = (
        launch.selection,
        launch.fingerprint,
        launch.audit.wire,
    )

    def select(home, t, item, live):
        if t not in EMPTY:
            return original(home, t, item, live)
        if not (home / "selection/memory.json").exists():
            try:
                original(home, t, item, live)
            except ValueError as exc:
                if str(exc) != "invalid project note":
                    raise
        selected, _, record = launch.worker.excerpt(home, t, item)
        require(
            not selected
            and record["ids"] == []
            and record["candidates"] == ["release"]
            and record["bytes"] == 0
            and record["excerpt"] == launch.audit.sha(""),
            "unreviewed empty selection",
        )

    def bind(home):
        result = fingerprint(home)
        if home.name in EMPTY:
            result["preflight_empty.py"] = digest(Path(__file__))
        return result

    def audit(home, folder, item, w):
        return (empty_wire if w["task"] in EMPTY else wire)(home, folder, item, w)

    with (
        patch.object(launch, "selection", select),
        patch.object(launch, "fingerprint", bind),
        patch.object(launch.audit, "wire", audit),
    ):
        yield


if __name__ == "__main__":
    import runpy
    import sys

    path = sys.argv.pop(1)
    sys.argv[0] = path
    with installed():
        runpy.run_path(path, run_name="__main__")
