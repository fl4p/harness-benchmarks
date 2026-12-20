import io
import tempfile
from pathlib import Path

from sphinx.application import Sphinx


def main():
    module_source = """#: Documentation for the special attribute.
__special_attr_9180__ = 2

#: Documentation for the regular attribute.
regular_attr_9180 = 2
"""
    index_source = """Special Members
===============

.. automodule:: special_mod_9180
   :members:
   :undoc-members:
   :show-inheritance:
   :private-members:
   :special-members: __special_attr_9180__
"""

    with tempfile.TemporaryDirectory(prefix="sphinx9180_", dir="/tmp") as tmp:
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
        (srcdir / "special_mod_9180.py").write_text(module_source, encoding="utf-8")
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

        assert warnings.strip() == "", "unexpected build warnings:\n%s" % warnings
        assert "__special_attr_9180__" in output, (
            "special attribute was not documented:\n%s" % output
        )
        assert "regular_attr_9180" in output, (
            "regular attribute was not documented:\n%s" % output
        )
        assert "Documentation for the special attribute." in output, (
            "special attribute documentation was not rendered:\n%s" % output
        )

    print("ACCEPT")


if __name__ == "__main__":
    main()
