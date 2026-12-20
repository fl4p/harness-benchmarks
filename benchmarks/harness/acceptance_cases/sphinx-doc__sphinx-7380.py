import io
import tempfile
from pathlib import Path

from sphinx.application import Sphinx


def main():
    source = r"""C++ Template Parentheses
========================

.. cpp:class:: template <std::integer_sequence<bool, (static_cast<void>(Bs), false)>> foo

   Parenthesized static_cast expression in a template argument.

.. cpp:class:: template <std::integer_sequence<bool, (void(Bs), false)>> bar

   Parenthesized C-style cast expression in a template argument.

.. cpp:class:: template <std::integer_sequence<bool, (Bs, false)>> baz

   Parenthesized comma expression in a template argument.
"""

    with tempfile.TemporaryDirectory(prefix="sphinx7380_", dir="/tmp") as tmp:
        root = Path(tmp)
        srcdir = root / "src"
        outdir = root / "out"
        doctreedir = root / "doctrees"
        srcdir.mkdir()
        outdir.mkdir()
        doctreedir.mkdir()
        (srcdir / "conf.py").write_text(
            "project = 'cpp-parentheses-7380'\n", encoding="utf-8"
        )
        (srcdir / "index.rst").write_text(source, encoding="utf-8")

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
        warnings = "\n".join(
            line
            for line in warning.getvalue().splitlines()
            if "while setting up extension" not in line
        )
        output = (outdir / "index.txt").read_text(encoding="utf-8")

        assert warnings.strip() == "", "unexpected build warnings:\n%s" % warnings
        for name in ("foo", "bar", "baz"):
            assert name in output, "missing documented C++ class %r:\n%s" % (
                name,
                output,
            )
        assert "integer_sequence" in output, (
            "template expression was not rendered:\n%s" % output
        )
        assert "static_cast" in output, (
            "static_cast expression was not rendered:\n%s" % output
        )

    print("ACCEPT")


if __name__ == "__main__":
    main()
