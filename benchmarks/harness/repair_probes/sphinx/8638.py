import io
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.getcwd())

from sphinx.application import Sphinx


with tempfile.TemporaryDirectory(prefix="sphinx-8638-") as tmp:
    src = Path(tmp)
    pkg = src / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "subA.py").write_text(
        "class Foo:\n"
        '    """A class with an instance variable.\n'
        "\n"
        "    :ivar somename: Description of the instance variable.\n"
        '    """\n'
        "\n"
        "\n"
        "class Bar:\n"
        '    """A class with a class attribute."""\n'
        "\n"
        "    #: Description of the class attribute.\n"
        "    somename = 1\n",
        encoding="utf-8",
    )
    (pkg / "subB.py").write_text(
        'somename = 123\n"""Description of the global variable."""\n',
        encoding="utf-8",
    )
    (src / "conf.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "project = 'probe'\n"
        "extensions = ['sphinx.ext.autodoc']\n",
        encoding="utf-8",
    )
    (src / "index.rst").write_text(
        "Probe\n"
        "=====\n"
        "\n"
        ".. autoclass:: pkg.subA.Foo\n"
        "\n"
        ".. autoclass:: pkg.subA.Bar\n"
        "   :members:\n"
        "\n"
        ".. autodata:: pkg.subB.somename\n",
        encoding="utf-8",
    )

    outdir = src / "_build" / "html"
    status = io.StringIO()
    warning = io.StringIO()
    app = Sphinx(
        srcdir=str(src),
        confdir=str(src),
        outdir=str(outdir),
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
        "Description of the instance variable.",
        "Description of the class attribute.",
        "Description of the global variable.",
    ):
        assert marker in text, (
            f"expected documentation text {marker!r} is missing; "
            f"document text={text!r}, warnings={warnings!r}"
        )

    html = (outdir / "index.html").read_text(encoding="utf-8")
    # Omit the section's own permalink, keeping actual cross-references.
    html = re.sub(r'<a [^>]*class="headerlink"[^>]*>', "", html)
    hrefs = re.findall(r'href="([^"]+)"', html)
    bad_links = [href for href in hrefs if "somename" in href]
    assert not bad_links, (
        "unrelated same-named variables were linked automatically; "
        f"links={bad_links!r}, warnings={warnings!r}"
    )
