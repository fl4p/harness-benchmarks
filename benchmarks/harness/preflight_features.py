"""Offline, lightweight task-scope features using only the stdlib.

The extractor intentionally uses small, transparent, deterministic rules.  It
does not read files or talk to the network; it only inspects the supplied
prompt text.
"""

from __future__ import annotations

import posixpath
import re

FEATURE_NAMES = (
    "words",
    "chars",
    "lines",
    "code_lines",
    "paths",
    "dirs",
    "symbols",
    "requirements",
    "error_lines",
    "explicit_tests",
    "broad_terms",
)

_WORD_RE = re.compile(r"\b\w+(?:['’]\w+)*\b")
_FENCE_RE = re.compile(r"(`{3,}|~{3,})(.*)$")
_URL_RE = re.compile(r"(?:https?://|ftp://|www\.)\S+", re.IGNORECASE)

# Common source, test, build, configuration, and documentation file suffixes.
_PATH_EXTENSIONS = frozenset(
    {
        "bash", "bat", "c", "cc", "cfg", "cjs", "clj", "cljc", "cljs",
        "cmd", "cpp", "cs", "css", "cxx", "dart", "erl", "ex", "exs",
        "fish", "fs", "fsx", "go", "h", "hh", "hpp", "hrl", "hs",
        "htm", "html", "ini", "java", "js", "json", "jsx", "kt",
        "kts", "less", "lua", "m", "md", "mjs", "ml", "mli", "mm",
        "php", "pl", "pm", "ps1", "py", "pyi", "pyx", "r", "rb",
        "rst", "rs", "sass", "scala", "scss", "sh", "sql", "svelte",
        "swift", "toml", "ts", "tsx", "txt", "vb", "vue", "xml",
        "yaml", "yml", "zsh",
    }
)
_LOWER_PATH_EXTENSIONS = frozenset(ext.lower() for ext in _PATH_EXTENSIONS)
_EXT_ALTERNATION = "|".join(
    sorted((re.escape(ext) for ext in _PATH_EXTENSIONS), key=len, reverse=True)
)

_PATH_PREFIX = r"(?:~?/|\.{1,2}/)?"
_FILE_PATH_RE = re.compile(
    r"(?<![\w@.-])"
    r"(?P<path>"
    + _PATH_PREFIX
    + r"(?:[\w.-]+/)*[\w.-]+\.(?P<ext>"
    + _EXT_ALTERNATION
    + r"))"
    r"(?![\w-])",
    re.IGNORECASE,
)
_SPECIAL_FILE_RE = re.compile(
    r"(?<![\w@.-])"
    r"(?P<path>"
    + _PATH_PREFIX
    + r"(?:[A-Za-z_.][\w.-]*/)*"
    r"(?:GNUmakefile|Makefile|Dockerfile|Procfile|Gemfile|Rakefile|"
    r"Jenkinsfile|Vagrantfile|Brewfile|Caddyfile))"
    r"(?![\w.-])",
    re.IGNORECASE,
)

_DIR_TOKEN_RE = re.compile(
    r"(?<![\w@.-])"
    r"(?P<dir>"
    r"(?:(?:~?/|\.{1,2}/)?(?:[A-Za-z_.][\w.-]*/)+[\w.-]*"
    r"|(?:~?/|\.{1,2}/)[A-Za-z_.][\w.-]*)"
    r")"
    r"(?![\w.-])"
)
_NON_DIR_TOKENS = frozenset(
    {
        "and/or", "or/and", "either/or", "yes/no", "no/yes", "on/off",
        "off/on", "true/false", "false/true", "read/write", "write/read",
        "input/output", "output/input", "i/o", "w/o", "n/a", "ci/cd",
        "pass/fail", "fail/pass", "start/stop", "stop/start", "tcp/ip",
        "up/down", "left/right", "json/yaml", "yaml/json",
    }
)

_DOTTED_RE = re.compile(
    r"(?<![\w.])([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)(?!\w)"
)
_CALL_RE = re.compile(
    r"(?<![\w.])([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\("
)
_DEFINITION_RE = re.compile(
    r"\b(?:def|class|function|func|fn|interface|struct|enum|trait)"
    r"\s+([A-Za-z_]\w*)"
)
_DECORATOR_RE = re.compile(
    r"(?m)^\s*@([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)"
)
_FROM_IMPORT_RE = re.compile(
    r"(?m)^\s*from\s+[A-Za-z_][\w.]*\s+import\s+(.+?)\s*$"
)
_PLAIN_IMPORT_RE = re.compile(r"(?m)^\s*import\s+(.+?)\s*$")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_SIMPLE_IDENT_RE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")

_SYMBOL_KEYWORDS = frozenset(
    {
        "and", "as", "assert", "async", "await", "case", "catch", "class",
        "const", "def", "delete", "do", "elif", "else", "except", "false",
        "finally", "for", "foreach", "from", "function", "if", "import",
        "in", "is", "lambda", "let", "new", "none", "not", "null", "or",
        "private", "protected", "public", "raise", "repeat", "return",
        "self", "sizeof", "static", "super", "switch", "this", "throw",
        "true", "try", "typeof", "undefined", "unless", "until", "using",
        "var", "void", "when", "while", "with", "yield",
    }
)
_DOTTED_IGNORE = frozenset({"e.g", "i.e", "vs", "etc", "a.m", "p.m", "u.s", "u.k"})

_BULLET_RE = re.compile(r"^\s*[-*+]\s+\S")
_NUMBER_RE = re.compile(r"^\s*(?:\d+[.)]|\(\d+\))\s+\S")
_MARKER_ONLY_RE = re.compile(r"[-*+\s]+")

_ERROR_PATTERNS = (
    re.compile(r"^\s*Traceback \(most recent call last\):\s*$"),
    re.compile(r'^\s*File ".*", line \d+(?:, in .*)?\s*$'),
    re.compile(
        r"^\s*(?:(?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*(?:Error|Exception)"
        r"|Error|Exception)(?:\s*:.*)?\s*$"
    ),
    re.compile(r"^\s*(?:error|fatal error|fatal|panic):", re.IGNORECASE),
    re.compile(r"^\s*(?:FAILED|ERROR|FAIL)\b"),
    re.compile(r"^\s*E\s{2,}\S"),
    re.compile(r"^\s*at\s+\S.*:\d+(?::\d+)?\)?\s*$"),
    re.compile(
        r"^\s*[^:\s][^:]*:\d+(?::\d+)?:\s*(?:fatal\s+)?error:",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:command not found|No such file or directory|"
        r"Permission denied|Segmentation fault)\b",
        re.IGNORECASE,
    ),
)

_TEST_DIR_NAMES = frozenset({"test", "tests", "__tests__", "spec", "specs"})
_TEST_NAME_RE = re.compile(r"\b(?:test_[A-Za-z0-9_]+|Test[A-Z][A-Za-z0-9_]*)\b")

_BROAD_TERM_PHRASES = (
    "backwards compatibility",
    "backward compatibility",
    "backwards compatible",
    "backward compatible",
    "backwards-compatible",
    "backward-compatible",
    "back-compat",
    "cross-platform",
    "cross platform",
    "all platforms",
    "all versions",
    "multiple versions",
    "entire codebase",
    "whole codebase",
    "entire repository",
    "whole repository",
    "entire repo",
    "whole repo",
    "across the codebase",
    "across the repository",
    "across the repo",
    "codebase-wide",
    "repo-wide",
    "repository-wide",
    "all files",
    "all modules",
    "all packages",
    "all callers",
    "all usages",
    "all occurrences",
    "all references",
    "all tests",
    "every file",
    "every module",
    "every caller",
    "every test",
    "multiple files",
    "multiple modules",
    "multiple callers",
    "across all",
    "support both",
    "support all",
    "support legacy",
    "still support",
    "continue to support",
    "must support",
    "should support",
    "preserve compatibility",
    "maintain compatibility",
    "keep compatibility",
    "existing behavior",
    "existing behaviour",
    "existing api",
    "non-breaking",
    "drop-in",
    "backwards",
    "backward",
    "compatibility",
    "compatible",
    "legacy",
    "all",
    "every",
    "everything",
    "entire",
    "whole",
    "across",
    "globally",
    "global",
    "everywhere",
    "throughout",
)


def _compile_phrase_regex(phrases: tuple[str, ...]) -> re.Pattern[str]:
    escaped_parts = []
    for phrase in sorted(set(phrases), key=lambda item: (-len(item), item)):
        escaped_parts.append(
            "".join(r"\s+" if char.isspace() else re.escape(char) for char in phrase)
        )
    return re.compile(r"(?<!\w)(?:" + "|".join(escaped_parts) + r")(?!\w)", re.IGNORECASE)


_BROAD_TERM_RE = _compile_phrase_regex(_BROAD_TERM_PHRASES)


def _iter_fence_lines(lines: list[str]):
    fence_char = None
    fence_len = 0
    for line in lines:
        stripped = line.lstrip()
        match = _FENCE_RE.match(stripped)
        if match:
            marker, rest = match.group(1), match.group(2)
            if fence_char is None:
                fence_char = marker[0]
                fence_len = len(marker)
                yield line, True, True
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not rest.strip():
                fence_char = None
                fence_len = 0
                yield line, True, True
                continue
            yield line, True, False
            continue
        yield line, fence_char is not None, False


def _fenced_code_text(lines: list[str]) -> str:
    return "\n".join(
        line
        for line, in_fence, is_delimiter in _iter_fence_lines(lines)
        if in_fence and not is_delimiter
    )


def _count_code_lines(lines: list[str]) -> int:
    count = 0
    for line, in_fence, is_delimiter in _iter_fence_lines(lines):
        if is_delimiter or not line.strip():
            continue
        if in_fence or line.startswith(("    ", "\t")):
            count += 1
    return count


def _mask_urls(text: str) -> str:
    return _URL_RE.sub(lambda match: " " * len(match.group(0)), text)


def _normalize_path(raw: str) -> str:
    normalized = posixpath.normpath(raw)
    if normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _find_path_records(search_text: str) -> list[tuple[int, int, str]]:
    records: list[tuple[int, int, str]] = []
    for regex in (_FILE_PATH_RE, _SPECIAL_FILE_RE):
        for match in regex.finditer(search_text):
            normalized = _normalize_path(match.group("path"))
            if normalized not in {"", ".", "..", "/"}:
                records.append((match.start(), match.end(), normalized))
    records.sort(key=lambda item: item[0])
    return records


def _mask_spans(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in spans:
        for index in range(max(0, start), min(len(chars), end)):
            chars[index] = " "
    return "".join(chars)


def _mask_paths(text: str) -> str:
    search_text = _mask_urls(text)
    records = _find_path_records(search_text)
    return _mask_spans(search_text, [(start, end) for start, end, _ in records])


def _find_dirs(
    search_text: str,
    path_records: list[tuple[int, int, str]],
) -> set[str]:
    dirs: set[str] = set()
    for _, _, path in path_records:
        directory = posixpath.dirname(path)
        if directory and directory not in {".", "..", "/", "~"}:
            dirs.add(directory)

    masked = _mask_spans(
        search_text, [(start, end) for start, end, _ in path_records]
    )
    for match in _DIR_TOKEN_RE.finditer(masked):
        raw = match.group("dir")
        normalized = _normalize_path(raw)
        if normalized in {"", ".", "..", "/", "~"}:
            continue
        if normalized.lower() in _NON_DIR_TOKENS:
            continue
        base = posixpath.basename(normalized)
        if "." in base and not raw.endswith("/"):
            _, ext = base.rsplit(".", 1)
            if ext.lower() in _LOWER_PATH_EXTENSIONS:
                continue
        dirs.add(normalized)
    return dirs


def _add_symbol(symbols: set[str], name: str) -> None:
    if not name:
        return
    lowered = name.lower()
    if lowered in _SYMBOL_KEYWORDS or lowered in _DOTTED_IGNORE:
        return
    if "." in name:
        leaf = name.rsplit(".", 1)[1].lower()
        if leaf in _LOWER_PATH_EXTENSIONS:
            return
    symbols.add(name)


def _add_import_names(symbols: set[str], tail: str) -> None:
    tail = tail.strip()
    if tail.startswith("(") and tail.endswith(")"):
        tail = tail[1:-1]
    for part in tail.split(","):
        tokens = part.strip().split()
        if not tokens or tokens[0] == "*":
            continue
        if _SIMPLE_IDENT_RE.fullmatch(tokens[0]):
            _add_symbol(symbols, tokens[0])


def _find_symbols(text: str, lines: list[str], search_text: str, path_records: list[tuple[int, int, str]]) -> set[str]:
    symbols: set[str] = set()
    masked = _mask_spans(
        search_text, [(start, end) for start, end, _ in path_records]
    )

    for match in _DOTTED_RE.finditer(masked):
        _add_symbol(symbols, match.group(1))
    for match in _CALL_RE.finditer(masked):
        _add_symbol(symbols, match.group(1))

    inline_contents: list[str] = []
    for match in _INLINE_CODE_RE.finditer(masked):
        content = match.group(1).strip()
        if not content:
            continue
        inline_contents.append(content)
        candidate = content[1:] if content.startswith("@") else content
        if _SIMPLE_IDENT_RE.fullmatch(candidate):
            _add_symbol(symbols, candidate)

    fenced = _mask_paths(_fenced_code_text(lines))
    code_text = "\n".join(part for part in (fenced, *inline_contents) if part)

    for match in _DEFINITION_RE.finditer(code_text):
        _add_symbol(symbols, match.group(1))
    for match in _DECORATOR_RE.finditer(code_text):
        _add_symbol(symbols, match.group(1))
    for match in _FROM_IMPORT_RE.finditer(code_text):
        _add_import_names(symbols, match.group(1))
    for match in _PLAIN_IMPORT_RE.finditer(code_text):
        _add_import_names(symbols, match.group(1))
    return symbols


def _count_requirements(lines: list[str]) -> int:
    count = 0
    for line, in_fence, is_delimiter in _iter_fence_lines(lines):
        if in_fence or is_delimiter:
            continue
        if _NUMBER_RE.match(line):
            count += 1
            continue
        if _BULLET_RE.match(line) and not _MARKER_ONLY_RE.fullmatch(line.strip()):
            count += 1
    return count


def _is_error_line(line: str) -> bool:
    return any(pattern.search(line) for pattern in _ERROR_PATTERNS)


def _is_test_path(path: str) -> bool:
    parts = [
        part
        for part in path.replace("\\", "/").split("/")
        if part not in {"", ".", "..", "~"}
    ]
    if not parts:
        return False
    if any(part.lower() in _TEST_DIR_NAMES for part in parts[:-1]):
        return True
    base = parts[-1]
    if "." not in base:
        return False
    stem, _ = base.rsplit(".", 1)
    lowered_stem = stem.lower()
    if lowered_stem == "test" or lowered_stem.startswith("test_"):
        return True
    if lowered_stem.endswith(("_test", "_spec", ".test", ".spec")):
        return True
    if re.match(r"^Test[A-Z][A-Za-z0-9_]*$", stem):
        return True
    if stem.endswith("Test") and len(stem) > 4:
        return True
    return False


def _count_explicit_tests(
    search_text: str,
    path_records: list[tuple[int, int, str]],
) -> int:
    refs: set[str] = set()
    for _, _, path in path_records:
        if _is_test_path(path):
            refs.add(path)
    masked = _mask_spans(
        search_text, [(start, end) for start, end, _ in path_records]
    )
    for match in _TEST_NAME_RE.finditer(masked):
        refs.add(match.group(0))
    return len(refs)


def extract(text: str) -> dict[str, int]:
    """Return a small ordered feature vector for a nonempty task prompt.

    Raises ValueError when ``text`` is empty or contains only whitespace.
    """

    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text.strip():
        raise ValueError("text must be non-empty")

    lines = text.splitlines()
    search_text = _mask_urls(text)
    path_records = _find_path_records(search_text)
    path_set = {path for _, _, path in path_records}

    return {
        "words": len(_WORD_RE.findall(text)),
        "chars": len(text),
        "lines": len(lines),
        "code_lines": _count_code_lines(lines),
        "paths": len(path_set),
        "dirs": len(_find_dirs(search_text, path_records)),
        "symbols": len(_find_symbols(text, lines, search_text, path_records)),
        "requirements": _count_requirements(lines),
        "error_lines": sum(1 for line in lines if _is_error_line(line)),
        "explicit_tests": _count_explicit_tests(search_text, path_records),
        "broad_terms": len(_BROAD_TERM_RE.findall(text)),
    }
