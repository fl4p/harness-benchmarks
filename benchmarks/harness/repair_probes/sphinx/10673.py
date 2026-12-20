import io
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.getcwd())

from sphinx.application import Sphinx


with tempfile.TemporaryDirectory(prefix="sphinx-10673-") as tmp:
    src = Path(tmp)
    (src / "conf.py").write_text("project = 'probe'\n", encoding="utf-8")
    (src / "index.rst").write_text(
        "Probe\n"
        "=====\n"
        "\n"
        ".. toctree::\n"
        "   :maxdepth: 1\n"
        "\n"
        "   genindex\n"
        "   modindex\n"
        "   search\n",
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

    for name in ("genindex", "modindex", "search"):
        message = f"toctree contains reference to nonexisting document '{name}'"
        assert message not in warnings, (
            f"generated document {name!r} was rejected by toctree; warnings={warnings!r}"
        )
