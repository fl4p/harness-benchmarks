"""Strip hidden test definitions from a historical pytest/unittest module."""

import ast

__all__ = ["split"]


def _collect_tests(tree):
    tests = []
    by_name = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                tests.append(node)
                by_name.setdefault(node.name, []).append(node)
    return tests, by_name


def split(source: bytes, public: set[str], hidden: set[str]) -> bytes:
    """Return source bytes with all non-public test_* definitions removed."""
    if not isinstance(source, bytes):
        raise TypeError("source must be bytes")
    public = set(public)
    hidden = set(hidden)
    if not public or not hidden:
        raise ValueError("public and hidden selections must both be non-empty")
    overlap = public & hidden
    if overlap:
        names = ", ".join(sorted(overlap))
        raise ValueError(f"overlapping public and hidden tests: {names}")

    tree = ast.parse(source)
    tests, by_name = _collect_tests(tree)
    for name in sorted(public | hidden):
        found = by_name.get(name, [])
        if not found:
            raise ValueError(f"selected test not found: {name}")
        if len(found) > 1:
            raise ValueError(f"selected test defined more than once: {name}")

    remove = [node for node in tests if node.name not in public]
    if not remove:
        return source
    removed_ids = {id(node) for node in remove}

    intervals = []
    for node in remove:
        start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        intervals.append((start, node.end_lineno))
    intervals.sort()
    merged = []
    for start, end in intervals:
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    lines = source.splitlines(keepends=True)
    deleted = [False] * len(lines)
    for start, end in merged:
        for line_no in range(start, min(end, len(lines)) + 1):
            deleted[line_no - 1] = True

    def removed_line(line_no):
        return any(start <= line_no <= end for start, end in merged)

    inserts = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or removed_line(node.lineno):
            continue
        if any(id(stmt) not in removed_ids for stmt in node.body):
            continue
        first = node.body[0]
        first_line = lines[first.lineno - 1]
        indent = first_line[: len(first_line) - len(first_line.lstrip(b" \t"))]
        newline = b"\r\n" if first_line.endswith(b"\r\n") else b"\n"
        inserts.setdefault(first.lineno, []).append(indent + b"pass" + newline)

    out = []
    for line_no, line in enumerate(lines, 1):
        out.extend(inserts.get(line_no, ()))
        if not deleted[line_no - 1]:
            out.append(line)
    result = b"".join(out)
    ast.parse(result)
    return result
