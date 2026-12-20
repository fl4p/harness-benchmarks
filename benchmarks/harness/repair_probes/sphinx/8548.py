"""Check the inherited member lookup in autodoc, before HTML rendering."""

import sys
import tempfile
from pathlib import Path

from sphinx.ext.autodoc.importer import get_class_members

with tempfile.TemporaryDirectory() as tmp:
    sys.path.insert(0, tmp)
    src = Path(tmp)
    (src / "target.py").write_text(
        "class Base:\n"
        '    """Base class."""\n'
        "\n"
        "    def __init__(self):\n"
        "        #: Documentation for inherited attribute.\n"
        "        self.inherited_attr = 1\n"
        "\n"
        "\n"
        "class Child(Base):\n"
        '    """Child class."""\n',
        encoding="utf-8",
    )

    from target import Child

    member = get_class_members(Child, ["Child"], getattr).get("inherited_attr")
    assert member is not None, "Missing inherited instance attribute"
    assert (
        member.docstring or ""
    ).strip() == "Documentation for inherited attribute.", member.docstring
