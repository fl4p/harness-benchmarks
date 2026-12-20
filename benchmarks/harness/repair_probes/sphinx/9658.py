import io
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.getcwd())

from sphinx.application import Sphinx


with tempfile.TemporaryDirectory(prefix="sphinx-9658-") as tmp:
    src = Path(tmp)
    (src / "conf.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "project = 'probe'\n"
        "extensions = ['sphinx.ext.autodoc']\n"
        "autodoc_mock_imports = ['torch', 'torch.nn']\n",
        encoding="utf-8",
    )
    (src / "target.py").write_text(
        "import torch.nn\n"
        "\n"
        "class DeepKernel(torch.nn.Module):\n"
        '    """DeepKernel docs."""\n',
        encoding="utf-8",
    )
    (src / "index.rst").write_text(
        "Probe\n=====\n\n.. autoclass:: target.DeepKernel\n   :show-inheritance:\n",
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

    assert re.search(r"Bases:\s*torch\.nn\.\s*Module", text), (
        "mocked base class is not displayed as torch.nn.Module; "
        f"document text={text!r}, warnings={warnings!r}"
    )
