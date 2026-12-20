import io
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.getcwd())

from sphinx.application import Sphinx


with tempfile.TemporaryDirectory(prefix="sphinx-9229-") as tmp:
    src = Path(tmp)
    (src / "conf.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "project = 'probe'\n"
        "extensions = ['sphinx.ext.autodoc']\n",
        encoding="utf-8",
    )
    (src / "target.py").write_text(
        "from pathlib import Path\n"
        "from typing import Any, Callable, Dict, Union\n"
        "\n"
        "class Config: pass\n"
        "Settings = Config\n"
        '"""SETTINGS_MARKER settings type."""\n\n'
        "ScaffoldOpts = Dict[str, Any]\n"
        '"""SCAFFOLD_OPTIONS_MARKER dictionary with options.\n'
        "\n"
        "Should be treated as immutable.\n"
        '"""\n'
        "\n"
        "FileContents = Union[str, None]\n"
        '"""FILE_CONTENTS_MARKER when content is None.\n'
        "\n"
        "The file should not be written to disk.\n"
        '"""\n'
        "\n"
        "FileOp = Callable[[Path, FileContents, ScaffoldOpts], Union[Path, None]]\n"
        '"""FILE_OP_MARKER signature of file operations::\n'
        "\n"
        "    Callable[[Path, FileContents, ScaffoldOpts], Union[Path, None]]\n"
        '"""\n',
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
    text = app.env.get_doctree("index").astext()

    for marker in (
        "SETTINGS_MARKER",
        "SCAFFOLD_OPTIONS_MARKER",
        "FILE_CONTENTS_MARKER",
        "FILE_OP_MARKER",
    ):
        assert marker in text, (
            f"docstring for type alias with marker {marker!r} was not rendered; "
            f"document text={text!r}, warnings={warnings!r}"
        )

    assert "alias of target.Config" not in text, text
