import io
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.getcwd())

from sphinx.application import Sphinx


def walk(node):
    yield node
    for child in getattr(node, "children", ()):
        yield from walk(child)


with tempfile.TemporaryDirectory(prefix="sphinx-7757-") as tmp:
    src = Path(tmp)
    (src / "conf.py").write_text("project = 'probe'\n", encoding="utf-8")
    (src / "index.rst").write_text(
        "Probe\n=====\n\n.. py:function:: foo(a, b=0, /, c=1)\n",
        encoding="utf-8",
    )

    status = io.StringIO()
    warning = io.StringIO()
    app = Sphinx(
        srcdir=str(src),
        confdir=str(src),
        outdir=str(src / "_build" / "html"),
        doctreedir=str(src / "_build" / "doctrees"),
        buildername="html",
        status=status,
        warning=warning,
        freshenv=True,
    )
    app.build()
    warnings = warning.getvalue()
    doctree = app.env.get_doctree("index")
    signatures = [
        node.astext()
        for node in walk(doctree)
        if getattr(node, "tagname", None) == "desc_signature"
    ]
    joined = "\n".join(signatures)

    assert re.search(r"foo\s*\(", joined), (
        f"function signature missing; signatures={signatures!r}, warnings={warnings!r}"
    )
    assert re.search(r"\bb\s*=\s*0\b", joined), (
        "default value for positional-only argument b=0 is missing; "
        f"signatures={signatures!r}, warnings={warnings!r}"
    )
    assert re.search(r"\bc\s*=\s*1\b", joined), (
        "default value for c=1 is missing; "
        f"signatures={signatures!r}, warnings={warnings!r}"
    )
