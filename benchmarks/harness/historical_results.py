"""Strict offline parser for historical SWE-bench test runner output.

The parser deliberately maps exact reported test identities to normalized
outcomes.  It never matches test names by prefix, and duplicate reports for the
same identity are marked ``ambiguous`` rather than being merged into a pass.
"""

from __future__ import annotations

import re

# Strip ANSI CSI/OSC/escape sequences before line-oriented parsing.
_ANSI_RE = re.compile(
    r"\x1b(?:"
    r"\[[0-?]*[ -/]*[@-~]"
    r"|\][^\x07\x1b]*(?:\x07|\x1b\\)"
    r"|[PX^_].*?\x1b\\"
    r"|[@-Z\\-_]"
    r")",
    re.DOTALL,
)

_DJANGO_NAME = r"test\S*\s+\([^)]+\)"
_DJANGO_DIRECT_RE = re.compile(
    rf"^(?P<name>{_DJANGO_NAME})\s+\.\.\.\s+(?P<status>.*?)\s*$"
)
_DJANGO_PENDING_RE = re.compile(rf"^(?P<name>{_DJANGO_NAME})\s*$")
_DJANGO_STATUS = r"(?:ok|FAIL(?:ED)?|ERROR|skip(?:ped)?(?:\s+.*)?|expected failure|unexpected success)"
_DJANGO_CONT_RE = re.compile(rf"\.\.\.\s+(?P<status>{_DJANGO_STATUS})\s*$")
_DJANGO_SUMMARY_RE = re.compile(r"^={3,}$")

_PYTEST_RE = re.compile(r"^(?P<status>PASSED|FAILED|ERROR|SKIPPED)\s+(?P<rest>.+?)\s*$")
_PYTEST_STATUS = {
    "PASSED": "pass",
    "FAILED": "fail",
    "ERROR": "error",
    "SKIPPED": "skip",
}

_SYMPY_RE = re.compile(r"^(?P<name>\S+)\s+(?P<status>ok|F|E|skip)\s*$")
_SYMPY_STATUS = {"ok": "pass", "F": "fail", "E": "error", "skip": "skip"}

_SUPPORTED_REPOS = {
    "django/django",
    "sympy/sympy",
    "pytest-dev/pytest",
    "sphinx-doc/sphinx",
}


def _strip_ansi(output: str) -> str:
    text = _ANSI_RE.sub("", output)
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _record(results: dict[str, str], name: str, status: str) -> None:
    """Record one exact test identity; any duplicate becomes ambiguous."""
    name = name.strip()
    if not name:
        return
    if name in results:
        results[name] = "ambiguous"
    else:
        results[name] = status


def _django_status(raw: str) -> str:
    status = raw.strip()
    if status == "ok":
        return "pass"
    if status in ("FAIL", "FAILED"):
        return "fail"
    if status == "ERROR":
        return "error"
    if status.startswith("skip"):
        return "skip"
    if status == "expected failure":
        return "skip"
    if status == "unexpected success":
        return "fail"
    return "ambiguous"


def _parse_django(output: str) -> dict[str, str]:
    results: dict[str, str] = {}
    pending: str | None = None

    for raw_line in output.split("\n"):
        line = raw_line.rstrip()
        stripped = line.strip()

        # Django/unittest trailing failure and error reports start here.  Do not
        # parse the "ERROR: test_x (...)" summary entries as fresh results.
        if _DJANGO_SUMMARY_RE.match(stripped):
            break

        direct = _DJANGO_DIRECT_RE.match(line)
        if direct:
            pending = None
            _record(
                results,
                direct.group("name"),
                _django_status(direct.group("status")),
            )
            continue

        header = _DJANGO_PENDING_RE.match(line)
        if header:
            pending = header.group("name")
            continue

        if pending is not None:
            cont = _DJANGO_CONT_RE.search(line)
            if cont:
                # Some Verified identities use unittest's short description.
                status = _django_status(cont.group("status"))
                _record(results, pending, status)
                _record(results, line[: cont.start()], status)
                pending = None
            elif stripped and not stripped.startswith(("ERROR:", "FAIL:")):
                # A multi-line docstring may occupy several lines before the
                # final "... status" marker.
                continue

    return results


def _split_nodeid(rest: str) -> str | None:
    """Extract the exact pytest node id, dropping an optional ' - text' suffix."""
    depth = 0
    end = len(rest)
    i = 0
    while i < len(rest):
        ch = rest[i]
        if ch == "[":
            depth += 1
        elif ch == "]" and depth > 0:
            depth -= 1
        elif depth == 0 and rest.startswith(" - ", i):
            end = i
            break
        i += 1

    nodeid = rest[:end].strip()
    # Grouped pytest skip summaries use ``[1] path:line: reason`` and do not
    # carry an exact node id.  Requiring ``::`` also rejects arbitrary prose.
    if not nodeid or nodeid.startswith("[") or "::" not in nodeid:
        return None
    return nodeid


def _parse_pytest(output: str) -> dict[str, str]:
    results: dict[str, str] = {}
    for raw_line in output.split("\n"):
        match = _PYTEST_RE.match(raw_line.strip())
        if not match:
            continue
        nodeid = _split_nodeid(match.group("rest"))
        if nodeid is None:
            continue
        _record(results, nodeid, _PYTEST_STATUS[match.group("status")])
    return results


def _parse_sympy(output: str) -> dict[str, str]:
    results: dict[str, str] = {}
    for raw_line in output.split("\n"):
        match = _SYMPY_RE.match(raw_line.strip())
        if not match:
            continue
        _record(results, match.group("name"), _SYMPY_STATUS[match.group("status")])
    return results


def parse(repo: str, output: str) -> dict[str, str]:
    """Parse runner output into exact test name -> normalized outcome.

    Supported repos are ``django/django``, ``sympy/sympy``,
    ``pytest-dev/pytest``, and ``sphinx-doc/sphinx``.  Outcomes are one of
    ``pass``, ``fail``, ``error``, ``skip``, or ``ambiguous``.
    """
    if repo not in _SUPPORTED_REPOS:
        raise ValueError(f"Unsupported repo for historical result parsing: {repo}")

    clean = _strip_ansi(output)
    if repo == "django/django":
        return _parse_django(clean)
    if repo == "sympy/sympy":
        return _parse_sympy(clean)
    return _parse_pytest(clean)
