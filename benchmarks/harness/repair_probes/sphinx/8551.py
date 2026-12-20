import io
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.getcwd())

from sphinx.application import Sphinx


with tempfile.TemporaryDirectory(prefix="sphinx-8551-") as tmp:
    src = Path(tmp)
    (src / "conf.py").write_text("project = 'probe'\n", encoding="utf-8")
    (src / "index.rst").write_text(
        "Probe\n"
        "=====\n"
        "\n"
        ".. py:class:: mod.A\n"
        "\n"
        ".. py:class:: mod.submod.A\n"
        "\n"
        ".. py:currentmodule:: mod.submod\n"
        "\n"
        ".. py:function:: f()\n"
        "\n"
        "   :param A a: BUG\n"
        "   :rtype: A\n",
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

    assert "more than one target found for cross-reference 'A'" not in warnings, (
        f"ambiguous cross-reference warning emitted for A; warnings={warnings!r}"
    )

    html = (outdir / "index.html").read_text(encoding="utf-8")
    # Omit the section's own permalink, keeping actual cross-references.
    html = re.sub(r'<a [^>]*class="headerlink"[^>]*>', "", html)
    hrefs = re.findall(r'href="([^"]+)"', html)
    anchors = [href.split("#", 1)[1] for href in hrefs if "#" in href]
    submod_links = [anchor for anchor in anchors if anchor == "mod.submod.A"]
    base_links = [anchor for anchor in anchors if anchor == "mod.A"]

    assert not base_links, (
        "unqualified A under currentmodule mod.submod resolved to mod.A; "
        f"anchors={anchors!r}, warnings={warnings!r}"
    )
    assert len(submod_links) >= 2, (
        "expected param type and rtype A to link to mod.submod.A; "
        f"anchors={anchors!r}, warnings={warnings!r}"
    )
