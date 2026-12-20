import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as tmp:
    Path(tmp, "test_issue.py").write_text("""
import logging
def test_logging(caplog):
    logging.warning("old")
    caplog.clear()
    assert caplog.get_records("call") == []
    logging.warning("new")
    assert caplog.get_records("call") == caplog.records
""")
    subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=tmp, check=True)
