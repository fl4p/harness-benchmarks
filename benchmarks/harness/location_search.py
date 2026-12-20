"""Small, query-specific lexical search. Runs inside an offline Python checkout."""

import collections
import json
import math
from pathlib import Path
import re
import subprocess
import sys

WORD = re.compile(r"[A-Za-z_][A-Za-z_0-9]{2,}")
DEF = re.compile(r"\s*(?:async\s+)?(?:class|def)\s+(\w+)")
STOP = set(
    """
and are but can could does for from has have how import into its not now out
please should that the their there these this was when where which will with would
you your python none true false self return def class else then what want using
use test tests example like expected actual error issue code file line git repo
""".split()
)


def sources():
    files = subprocess.check_output(["git", "ls-files", "-s", "-z", "--", "*.py"])
    for entry in files.split(b"\0"):
        if not entry.startswith((b"100644 ", b"100755 ")):
            continue
        name = entry.split(b"\t", 1)[1].decode("utf8")
        if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_./-]*\.py", name):
            continue
        path = Path(name)
        if set(path.parts) & {
            "..",
            "test",
            "tests",
            "testing",
            "doc",
            "docs",
            "examples",
            "migrations",
        }:
            continue
        if path.name.startswith("test_") or path.name.endswith("_test.py"):
            continue
        if (
            not path.is_file()
            or path.is_symlink()
            or any(p.is_symlink() for p in path.parents)
        ):
            continue
        if path.stat().st_size <= 1024 * 1024:
            yield name, path.read_bytes().decode("utf8", "replace")


def search(query, files):
    """Rank files by term frequency, rarity and exact symbol mentions."""
    words = WORD.findall(query)
    terms = collections.Counter(w.lower() for w in words if w.lower() not in STOP)
    code = {w.lower() for w in words if "_" in w or any(c.isupper() for c in w[1:])}
    code.update(w.lower() for w in re.findall(r"([A-Za-z_][A-Za-z_0-9]{2,})\(", query))
    if not terms:
        return []
    freq = collections.Counter()
    docs = []
    size = 0
    count = 0
    for name, text in files:
        count += 1
        size += len(text)
        tf = collections.Counter(terms.keys() & set(WORD.findall(name.lower())))
        found = []
        declared = set()
        for i, line in enumerate(text.splitlines(), 1):
            matches = terms.keys() & set(WORD.findall(line.lower()))
            if not matches:
                continue
            decl = DEF.match(line)
            symbol = decl.group(1).lower() if decl else ""
            if symbol in matches:
                declared.add(symbol)
            tf.update(matches)
            found.append((i, sorted(matches), symbol))
        if found:
            freq.update(tf.keys())
            docs.append((name, text, tf, declared, found))
    if not docs:
        return []
    avg = size / count
    weights = {
        k: math.log((count + 1) / (n + 0.5))
        * (1 + math.log(min(terms[k], 6)))
        * (2 if k in code else 1)
        for k, n in freq.items()
    }
    ranked = []
    for name, text, tf, declared, found in docs:
        norm = 1.2 * (0.5 + 0.5 * len(text) / avg)
        score = sum(
            weights[w] * (2.2 * tf[w] / (tf[w] + norm) + 1.8 * (w in declared))
            for w in sorted(tf)
        )
        anchor = max(
            found, key=lambda x: sum(weights[w] * (3 if w == x[2] else 1) for w in x[1])
        )
        ranked.append((-score, name, anchor[0], text))
    result = []
    for _, name, line, text in sorted(ranked)[:3]:
        start = max(1, line - 4)
        snippet = [s[:180] for s in text.splitlines()[start - 1 : line + 4]]
        result.append(dict(path=name, line=line, start=start, lines=snippet))
    return result


if __name__ == "__main__":
    print(json.dumps(search(sys.stdin.read(), sources()), ensure_ascii=True))
