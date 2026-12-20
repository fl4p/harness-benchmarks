import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as tmp:
    Path(tmp, "test_issue.py").write_text("""
import pytest
@pytest.mark.parametrize('data', [b'Hello World'])
def test_data(data):
    assert isinstance(data, bytes)
""")
    subprocess.run(
        [sys.executable, "-bb", "-m", "pytest", "--setup-show", "-q"],
        cwd=tmp,
        check=True,
    )
