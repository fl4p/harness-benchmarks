import io
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.getcwd())

from sphinx.application import Sphinx


def build_html(src):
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
    return app, warning.getvalue()


def walk(node):
    yield node
    for child in getattr(node, "children", ()):
        yield from walk(child)


with tempfile.TemporaryDirectory(prefix="sphinx-7748-") as tmp:
    src = Path(tmp)
    (src / "conf.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "project = 'probe'\n"
        "extensions = ['sphinx.ext.autodoc']\n"
        "autodoc_docstring_signature = True\n",
        encoding="utf-8",
    )
    # The wrapper supplies a backslash continuation between overloads.
    (src / "target.py").write_text(
        "class Overloaded:\n    def method(self, *args):\n        'method(a) -> int\\\\\\nmethod(a, b) -> int\\n\\nBody.'\n"
    )
    (src / "index.rst").write_text(
        "Probe\n=====\n\n.. autoclass:: target.Overloaded\n   :members:\n",
        encoding="utf-8",
    )

    app, warnings = build_html(src)
    doctree = app.env.get_doctree("index")
    signatures = [
        node.astext()
        for node in walk(doctree)
        if getattr(node, "tagname", None) == "desc_signature"
    ]
    joined = "\n".join(signatures)

    assert re.search(r"method\s*\(\s*a\s*\)", joined), (
        "docstring signature 'method(a)' is missing; "
        f"signatures={signatures!r}, warnings={warnings!r}"
    )
    assert re.search(r"method\s*\(\s*a\s*,\s*b\s*\)", joined), (
        "second docstring signature 'method(a, b)' is missing; "
        f"signatures={signatures!r}, warnings={warnings!r}"
    )
