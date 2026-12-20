"""Conservatively trim repetitive successful test progress from Bash output.

Only direct test commands are eligible; every other command returns its body
unchanged. Long consecutive runs of explicitly successful verbose test lines
are replaced by a synthetic summary while keeping two lines at each end.
"""

import re
import shlex

MIN_RUN = 6
KEEP_EACH_END = 2

_CD_PREFIX = re.compile(
    r"""^cd[ \t]+(?:"[\w./ -]+"|'[\w./ -]+'|[\w./-]+)[ \t]+&&[ \t]+(.+)$"""
)
_FORBIDDEN = re.compile(r"[;|&<>`$\\\r\n]")
_PYTHON = re.compile(r"python(?:3(?:\.\d+)?)?")

_UNITTEST_OK = re.compile(
    r"^[ \t]*test\S*[ \t]+\([^()\n]+\)[ \t]+\.\.\.[ \t]+ok[ \t]*$"
)
_PYTEST_PASSED = re.compile(
    r"^\S[^:\s]*\.py::\S+[ \t]+PASSED(?:[ \t]+\[ *\d+%\])?[ \t]*$"
)


def _direct_test_command(command):
    """Return True only for conservative direct test invocations."""
    if not isinstance(command, str):
        return False
    text = command.strip()
    if not text:
        return False

    match = _CD_PREFIX.match(text)
    if match:
        text = match.group(1).strip()
    if not text or _FORBIDDEN.search(text):
        return False

    try:
        tokens = shlex.split(text, comments=False, posix=True)
    except ValueError:
        return False
    if not tokens:
        return False

    head = tokens[0]
    if head == "pytest":
        return True
    if not _PYTHON.fullmatch(head):
        return False
    if len(tokens) >= 3 and tokens[1] == "-m":
        return tokens[2] in ("pytest", "unittest")
    if len(tokens) >= 2:
        return tokens[1] in ("runtests.py", "tests/runtests.py")
    return False


def _progress(line):
    content = line.rstrip("\r\n")
    return bool(_UNITTEST_OK.match(content) or _PYTEST_PASSED.match(content))


def _ending(line):
    if line.endswith("\r\n"):
        return "\r\n"
    if line.endswith("\n"):
        return "\n"
    return ""


def trim(command: str, body: str) -> str:
    """Return body with long successful test progress runs summarized."""
    if not _direct_test_command(command):
        return body

    lines = body.splitlines(keepends=True)
    if not lines:
        return body

    out = []
    index = 0
    total = len(lines)
    while index < total:
        if not _progress(lines[index]):
            out.append(lines[index])
            index += 1
            continue

        end = index + 1
        while end < total and _progress(lines[end]):
            end += 1

        run = end - index
        if run < MIN_RUN:
            out.extend(lines[index:end])
            index = end
            continue

        omitted = run - 2 * KEEP_EACH_END
        summary = (
            f"[trim_diagnostics: omitted {omitted} successful test progress lines]"
        )
        newline = _ending(lines[index]) or "\n"
        omitted_length = sum(
            len(line) for line in lines[index + KEEP_EACH_END : end - KEEP_EACH_END]
        )
        if len(summary) + len(newline) <= omitted_length:
            out.extend(lines[index : index + KEEP_EACH_END])
            out.append(summary + newline)
            out.extend(lines[end - KEEP_EACH_END : end])
        else:
            out.extend(lines[index:end])
        index = end

    return "".join(out)


_HEADER = re.compile(r"^=+ warnings summary =+\n", re.M)
_WARNING = re.compile(r"^  [^\n]+:\d+: [\w.]*Warning: ", re.M)


def repeats(command, body, seen):
    """Keep the first exact pytest warning block per worker. Only full sections."""
    header = _HEADER.search(body)
    if (
        not header
        or not _direct_test_command(command)
        or _HEADER.search(body, header.end())
    ):
        return body
    end = body.find("\n-- Docs: https://docs.pytest.org/", header.end())
    if end == -1:
        return body
    if body[end - 1] == "\n":
        end -= 1
    blocks = body[header.end() : end].split("\n\n")
    shown = []
    for block in blocks:
        if _WARNING.search(block) and not re.search(r"^={3,}", block, re.M):
            if block in seen:
                marker = "[previous warning block repeated]"
                if len(marker) < len(block):
                    block = marker
            else:
                seen.add(block)
        shown.append(block)
    return body[: header.end()] + "\n\n".join(shown) + body[end:]
