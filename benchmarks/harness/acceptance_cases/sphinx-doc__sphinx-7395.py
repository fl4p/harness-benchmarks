import io
import tempfile
from html.parser import HTMLParser
from pathlib import Path

from sphinx.application import Sphinx


class _IndexTableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.entries = []
        self._in_index = False
        self._table_depth = 0
        self._li_depth = 0
        self._parts = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "table":
            if self._in_index:
                self._table_depth += 1
            else:
                classes = (dict(attrs).get("class") or "").split()
                if "indextable" in classes:
                    self._in_index = True
                    self._table_depth = 1
        elif self._in_index and tag == "li":
            if self._li_depth == 0:
                self._parts = []
            self._li_depth += 1

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "li" and self._in_index and self._li_depth > 0:
            if self._li_depth == 1:
                text = " ".join(" ".join(self._parts).split())
                if text:
                    self.entries.append(text)
                self._parts = []
            self._li_depth -= 1
        elif tag == "table" and self._in_index:
            self._table_depth -= 1
            if self._table_depth == 0:
                self._in_index = False
                self._li_depth = 0
                self._parts = []

    def handle_data(self, data):
        if self._in_index and self._li_depth > 0:
            self._parts.append(data)


def _max_index_entries(tmp_root, label, rst_text):
    base = tmp_root / label
    srcdir = base / "src"
    outdir = base / "out"
    doctreedir = base / "doctrees"
    srcdir.mkdir(parents=True)
    outdir.mkdir()
    doctreedir.mkdir()
    (srcdir / "conf.py").write_text("project = 'index-unify-7395'\n", encoding="utf-8")
    (srcdir / "index.rst").write_text(rst_text, encoding="utf-8")

    status = io.StringIO()
    warning = io.StringIO()
    app = Sphinx(
        str(srcdir),
        str(srcdir),
        str(outdir),
        str(doctreedir),
        "html",
        status=status,
        warning=warning,
        freshenv=True,
    )
    app.build(force_all=True)
    warnings = "\n".join(
        line
        for line in warning.getvalue().splitlines()
        if "while setting up extension" not in line
    )
    assert warnings.strip() == "", "unexpected build warnings:\n%s" % warnings

    parser = _IndexTableParser()
    parser.feed((outdir / "genindex.html").read_text(encoding="utf-8"))
    parser.close()
    entries = [entry for entry in parser.entries if "max" in entry.lower()]
    assert entries, "no max index entry found in genindex"
    return entries


def main():
    index_only = """Index Builtin
=============

.. index::
   builtin: max
"""
    function_only = """Function Builtin
=================

.. function:: max(iterable, *[, key, default])
"""
    combined = """Combined Builtin
================

.. index::
   builtin: max

.. function:: max(iterable, *[, key, default])
"""

    with tempfile.TemporaryDirectory(prefix="sphinx7395_", dir="/tmp") as tmp:
        root = Path(tmp)
        index_entries = _max_index_entries(root, "index_only", index_only)
        function_entries = _max_index_entries(root, "function_only", function_only)

        assert len(index_entries) == 1, (
            "expected one max entry for index directive, got %r" % (index_entries,)
        )
        assert len(function_entries) == 1, (
            "expected one max entry for function directive, got %r"
            % (function_entries,)
        )
        assert index_entries[0] == function_entries[0], (
            "index and function directives produced different entries: %r != %r"
            % (index_entries[0], function_entries[0])
        )

        combined_entries = _max_index_entries(root, "combined", combined)
        assert len(combined_entries) == 1, (
            "index and function entries were not merged: %r" % (combined_entries,)
        )

    print("ACCEPT")


if __name__ == "__main__":
    main()
