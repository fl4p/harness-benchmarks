import io
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.getcwd())

from sphinx.application import Sphinx


def walk(node):
    yield node
    for child in getattr(node, "children", ()):
        yield from walk(child)


with tempfile.TemporaryDirectory(prefix="sphinx-8593-") as tmp:
    src = Path(tmp)
    (src / "conf.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "project = 'probe'\n"
        "extensions = ['sphinx.ext.autodoc']\n",
        encoding="utf-8",
    )
    (src / "target.py").write_text(
        '"""Module docs."""\n\n_foo = None  #: :meta public:\n',
        encoding="utf-8",
    )
    (src / "index.rst").write_text(
        "Probe\n=====\n\n.. automodule:: target\n   :members:\n",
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

    assert any("_foo" in signature for signature in signatures), (
        "variable marked ':meta public:' was not documented; "
        f"signatures={signatures!r}, warnings={warnings!r}"
    )
