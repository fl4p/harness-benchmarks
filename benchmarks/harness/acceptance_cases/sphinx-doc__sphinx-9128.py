import io
import tempfile
from pathlib import Path

from sphinx.application import Sphinx


def main():
    module_source = "from io import StringIO\n"
    index_source = """Aliased Object
==============

.. autoclass:: alias_mod_9128.StringIO

.. autoclass:: io.StringIO
"""

    with tempfile.TemporaryDirectory(prefix="sphinx9128_", dir="/tmp") as tmp:
        root = Path(tmp)
        srcdir = root / "src"
        outdir = root / "out"
        doctreedir = root / "doctrees"
        srcdir.mkdir()
        outdir.mkdir()
        doctreedir.mkdir()
        (srcdir / "conf.py").write_text(
            "import sys\n"
            "sys.path.insert(0, %r)\n"
            "extensions = ['sphinx.ext.autodoc']\n" % str(srcdir),
            encoding="utf-8",
        )
        (srcdir / "alias_mod_9128.py").write_text(module_source, encoding="utf-8")
        (srcdir / "index.rst").write_text(index_source, encoding="utf-8")

        status = io.StringIO()
        warning = io.StringIO()
        app = Sphinx(
            str(srcdir),
            str(srcdir),
            str(outdir),
            str(doctreedir),
            "text",
            status=status,
            warning=warning,
            freshenv=True,
        )
        app.build(force_all=True)
        warnings = warning.getvalue()
        output = (outdir / "index.txt").read_text(encoding="utf-8")

        assert warnings.strip() == "", (
            "unexpected duplicate warning for aliased object:\n%s" % warnings
        )
        assert "StringIO" in output, "aliased object was not documented:\n%s" % output

    print("ACCEPT")


if __name__ == "__main__":
    main()
