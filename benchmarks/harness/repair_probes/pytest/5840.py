# Emulate case folding on a case-sensitive host. The imported path must keep its spelling.
from tempfile import TemporaryDirectory
from pathlib import Path
import py
import _pytest.pathlib as paths
from _pytest.config import PytestPluginManager

with TemporaryDirectory() as tmp:
    case = Path(tmp, "MixedCase")
    case.mkdir()
    target = case / "conftest.py"
    target.write_text("answer = 42\n")
    paths.normcase = lambda value: str(value).lower()
    module = PytestPluginManager()._importconftest(py.path.local(str(target)))
    assert Path(module.__file__).parent.name == "MixedCase"
