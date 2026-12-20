import io
import tempfile
from pathlib import Path

from sphinx.application import Sphinx


def main():
    module_source = '''"""Coverage test module."""


def documented_target_7760():
    """A documented function."""


def missing_target_7760():
    pass
'''
    index_source = """Coverage Test
=============

.. automodule:: coverage_mod_7760
   :members:
"""

    with tempfile.TemporaryDirectory(prefix="sphinx7760_", dir="/tmp") as tmp:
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
            "extensions = ['sphinx.ext.autodoc', 'sphinx.ext.coverage']\n"
            "coverage_show_missing_items = True\n" % str(srcdir),
            encoding="utf-8",
        )
        (srcdir / "coverage_mod_7760.py").write_text(module_source, encoding="utf-8")
        (srcdir / "index.rst").write_text(index_source, encoding="utf-8")

        warning = io.StringIO()
        app = Sphinx(
            str(srcdir),
            str(srcdir),
            str(outdir),
            str(doctreedir),
            "coverage",
            status=None,
            warning=warning,
            freshenv=True,
        )
        app.build(force_all=True)
        warnings = warning.getvalue()

        reports = list(outdir.glob("*.txt"))
        assert reports, "coverage builder did not write a text report"
        report_text = "\n".join(
            report.read_text(encoding="utf-8") for report in reports
        )
        assert "missing_target_7760" in report_text, (
            "fixture did not produce missing coverage:\n%s" % report_text
        )

        assert "missing_target_7760" in warnings, warnings

    print("ACCEPT")


if __name__ == "__main__":
    main()
