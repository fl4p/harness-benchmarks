"""Offline pre-issue bugfix history as compact review guidance.

Only commit messages reachable from the issue's ``base_commit`` are read from
the locally pinned SWE-bench image.  Patch and test-patch data are never used.
"""

from __future__ import annotations

import re
import subprocess

MAX_EVIDENCE = 1800
MAX_EXAMPLES = 3
MAX_TITLE = 120
MAX_BEHAVIOR = 220
GIT_LOG_LIMIT = "4000"

STOPWORDS = {
    "about",
    "above",
    "after",
    "again",
    "against",
    "all",
    "also",
    "always",
    "and",
    "another",
    "any",
    "are",
    "args",
    "around",
    "assert",
    "assertion",
    "bad",
    "because",
    "been",
    "before",
    "behavior",
    "behaviour",
    "being",
    "below",
    "between",
    "both",
    "bug",
    "bugs",
    "but",
    "call",
    "called",
    "calls",
    "can",
    "case",
    "cases",
    "cause",
    "caused",
    "causes",
    "class",
    "code",
    "could",
    "current",
    "currently",
    "data",
    "default",
    "did",
    "different",
    "does",
    "done",
    "each",
    "either",
    "else",
    "empty",
    "end",
    "enough",
    "ensure",
    "error",
    "errors",
    "even",
    "ever",
    "every",
    "example",
    "examples",
    "except",
    "exception",
    "exceptions",
    "exist",
    "existing",
    "expected",
    "fails",
    "fail",
    "failed",
    "failing",
    "failure",
    "false",
    "file",
    "files",
    "find",
    "first",
    "fix",
    "fixed",
    "fixes",
    "fixing",
    "following",
    "for",
    "from",
    "function",
    "functions",
    "get",
    "gets",
    "given",
    "good",
    "got",
    "had",
    "has",
    "have",
    "here",
    "how",
    "however",
    "import",
    "input",
    "instance",
    "instead",
    "into",
    "issue",
    "issues",
    "is",
    "it",
    "its",
    "just",
    "kwargs",
    "last",
    "less",
    "like",
    "line",
    "lines",
    "list",
    "look",
    "made",
    "make",
    "makes",
    "making",
    "many",
    "may",
    "maybe",
    "method",
    "methods",
    "might",
    "module",
    "modules",
    "more",
    "most",
    "much",
    "must",
    "new",
    "next",
    "none",
    "not",
    "null",
    "number",
    "objects",
    "old",
    "one",
    "only",
    "open",
    "option",
    "options",
    "or",
    "other",
    "our",
    "out",
    "output",
    "over",
    "own",
    "pass",
    "passed",
    "passes",
    "passing",
    "path",
    "perhaps",
    "please",
    "possible",
    "problem",
    "probably",
    "provide",
    "put",
    "raise",
    "raised",
    "raises",
    "rather",
    "really",
    "reason",
    "remove",
    "removed",
    "report",
    "reported",
    "request",
    "require",
    "required",
    "return",
    "returns",
    "right",
    "run",
    "running",
    "runs",
    "same",
    "say",
    "seem",
    "seems",
    "self",
    "set",
    "sets",
    "setting",
    "should",
    "show",
    "shown",
    "since",
    "some",
    "something",
    "sometimes",
    "still",
    "such",
    "support",
    "supported",
    "sure",
    "test",
    "tested",
    "testing",
    "testcase",
    "tests",
    "than",
    "that",
    "the",
    "their",
    "them",
    "then",
    "there",
    "these",
    "they",
    "thing",
    "things",
    "think",
    "this",
    "those",
    "though",
    "through",
    "time",
    "times",
    "too",
    "true",
    "try",
    "two",
    "under",
    "unexpected",
    "unique",
    "unless",
    "until",
    "up",
    "upon",
    "use",
    "used",
    "user",
    "uses",
    "using",
    "usually",
    "valid",
    "value",
    "values",
    "very",
    "want",
    "was",
    "way",
    "we",
    "well",
    "were",
    "what",
    "when",
    "where",
    "whether",
    "which",
    "while",
    "who",
    "why",
    "will",
    "with",
    "without",
    "work",
    "working",
    "works",
    "would",
    "wrong",
    "yet",
    "you",
    "your",
    "python",
    "py",
    "type",
    "types",
    "version",
    "release",
    "branch",
    "commit",
    "change",
    "changes",
    "changed",
    "add",
    "added",
    "adding",
    "adds",
    "update",
    "updated",
    "updates",
    "updating",
    "allow",
    "allows",
    "allowed",
    "proper",
    "properly",
    "correct",
    "correctly",
    "corrected",
    "corrects",
    "incorrect",
    "incorrectly",
    "prevent",
    "prevents",
    "prevented",
    "avoid",
    "avoids",
    "handle",
    "handles",
    "handled",
    "handling",
    "supporting",
    "supported",
}

TOKEN_RE = re.compile(r"[a-z0-9_]+")
AUTHOR_TRAILER_RE = re.compile(
    r"(?i)^\s*(?:signed-off-by|co-authored-by|authored-by|author|authors|"
    r"reviewed-by|acked-by|tested-by|reported-by|suggested-by|helped-by|"
    r"cc|change-id|git-svn-id|svn-id|patch-by|written-by)\s*:"
)
REF_ONLY_RE = re.compile(
    r"(?i)^\s*(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?|refs?|references?|see)"
    r"\s*:?\s*(?:#\d+|GH-\d+|https?://\S+)\s*$"
)
EMAIL_RE = re.compile(r"<[^>]*@[^>]*>")
AUTHOR_LINE_RE = re.compile(r"(?i)^\s*(?:thanks|special\s+thanks)\s+to\b")
NOISE_SUBJECT_RE = re.compile(
    r"""(?ix)^\s*(?:
        merge\b | revert\b |
        (?:bump|release|tag|version)\b |
        (?:prepare|update|bump)\s+(?:for\s+)?(?:release|version)\b |
        (?:docs?|documentation)\b | (?:add|update|fix)\s+docs?\b |
        (?:fix\s+)?typo\b | spelling\b | whitespace\b |
        (?:code\s+)?style\b | lint\b | formatting\b | pep\s*8\b |
        (?:add|remove|update|fix|refactor|clean\s+up)\s+(?:failing\s+)?tests?\b |
        tests?\b | ci\b | build\b | deps?\b | dependabot\b |
        (?:add|remove|update)\s+(?:changelog|news|release\s+notes)\b |
        translation(?:s)?\b | i18n\b
    )"""
)
NOISE_WORD_RE = re.compile(
    r"(?i)\b(?:typo|typos|whitespace|reformat|pre-commit|changelog|"
    r"release\s+notes|merge\s+branch)\b"
)
BUGFIX_RE = re.compile(
    r"(?i)\b(?:fix(?:e[sd]|ing)?|bug(?:fix)?|regression|incorrect(?:ly)?|"
    r"wrong(?:ly)?|crash(?:es|ed|ing)?|broken|prevent(?:s|ed|ing)?|"
    r"correct(?:s|ed|ing)?|handle(?:s|d|ing)?|avoid(?:s|ed|ing)?|"
    r"fail(?:s|ed|ing|ure)?|error|exception|issue|broken|no\s+longer)\b"
)


def _tokens(text: str, extra_stop: set[str] | None = None) -> set[str]:
    stop = STOPWORDS | (extra_stop or set())
    out: set[str] = set()
    for raw in TOKEN_RE.findall((text or "").lower()):
        if len(raw) < 3 or raw.isdigit():
            continue
        pieces = [raw] + [p for p in raw.split("_") if p != raw and len(p) >= 3]
        for piece in pieces:
            if piece not in stop and not piece.isdigit():
                out.add(piece)
    return out


def _clean_body(body: str) -> list[str]:
    lines: list[str] = []
    for raw in (body or "").splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if (
            not line
            or AUTHOR_TRAILER_RE.match(line)
            or AUTHOR_LINE_RE.match(line)
            or REF_ONLY_RE.match(line)
        ):
            continue
        line = EMAIL_RE.sub("", line).strip(" -*\t")
        if line:
            lines.append(line)
    return lines


def _clip(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 3].rstrip()
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut + "..."


def _parse_log(output: str):
    for record in output.split("\x1e"):
        record = record.strip("\r\n")
        if not record:
            continue
        fields = record.split("\x1f", 2)
        if len(fields) < 2:
            continue
        sha = fields[0].strip()
        subject = re.sub(r"\s+", " ", fields[1]).strip()
        body = fields[2] if len(fields) > 2 else ""
        if sha and subject:
            yield sha.lower(), subject, body


def _behavior(lines: list[str], matched: set[str], extra_stop: set[str]) -> str:
    for line in lines:
        if _tokens(line, extra_stop) & matched:
            return _clip(line, MAX_BEHAVIOR)
    return _clip(lines[0], MAX_BEHAVIOR) if lines else ""


def _build(candidates, extra_stop: set[str]) -> str:
    header = "Pre-issue bugfix history (review guidance):"
    lines = [header]
    remaining = MAX_EVIDENCE - len(header) - 1
    for sha, subject, body_lines, matched in candidates:
        title = _clip(subject, MAX_TITLE)
        behavior = _behavior(body_lines, matched, extra_stop)
        bullet = f"- {sha[:10]} {title}"
        if behavior:
            bullet += f": {behavior}"
        if len(bullet) > remaining:
            if remaining < 24:
                break
            bullet = _clip(bullet, remaining)
            if not bullet:
                break
        lines.append(bullet)
        remaining -= len(bullet) + 1
        if len(lines) - 1 >= MAX_EXAMPLES or remaining < 24:
            break
    return "\n".join(lines) if len(lines) > 1 else ""


def evidence(inst: dict) -> str:
    """Return concise relevant pre-issue bugfix examples, or ``""``."""

    problem = inst.get("problem_statement") or ""
    base = str(inst.get("base_commit") or "").strip()
    image = str(inst.get("image") or "").strip()
    if not problem or not image or image.startswith("-"):
        return ""
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", base):
        return ""

    repo_parts = {
        t
        for t in TOKEN_RE.findall(str(inst.get("repo") or "").lower())
        if len(t) >= 3 and t not in STOPWORDS
    }
    extra_stop = STOPWORDS | repo_parts
    problem_tokens = _tokens(problem, extra_stop)
    if not problem_tokens:
        return ""

    cmd = [
        "podman",
        "run",
        "--rm",
        "--pull=never",
        "--network=none",
        "--entrypoint",
        "git",
        "-w",
        "/testbed",
        image,
        "log",
        "--no-merges",
        f"--max-count={GIT_LOG_LIMIT}",
        "--format=%H%x1f%s%x1f%b%x1e",
        base,
    ]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            errors="replace",
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if proc.returncode != 0:
        return ""
    output = proc.stdout or ""
    if isinstance(output, bytes):
        output = output.decode("utf-8", "replace")

    ranked = []
    for sha, subject, body in _parse_log(output):
        if NOISE_SUBJECT_RE.match(subject) or NOISE_WORD_RE.search(subject):
            continue
        body_lines = _clean_body(body)
        body_text = " ".join(body_lines)
        if not BUGFIX_RE.search(f"{subject} {body_text}"):
            continue
        subject_tokens = _tokens(subject, extra_stop)
        body_tokens = set()
        for line in body_lines:
            body_tokens.update(_tokens(line, extra_stop))
        matched = problem_tokens & (subject_tokens | body_tokens)
        if not matched:
            continue
        score = sum(4 if t in subject_tokens else 1 for t in matched)
        if score < 3:
            continue
        ranked.append((-score, sha, subject, body_lines, matched))
    if not ranked:
        return ""

    ranked.sort(key=lambda row: (row[0], row[1]))
    return _build(
        [
            (sha, subject, body_lines, matched)
            for _, sha, subject, body_lines, matched in ranked
        ],
        extra_stop,
    )
