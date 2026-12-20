"""Use an isolated system prompt for one benchmark session."""

import os
from pathlib import Path
import runpy

from freehand import session

session.PROMPT = Path(os.environ.pop("FH_BENCH_PROMPT"))
runpy.run_path(str(Path(__file__).with_name("tune_meter.py")), run_name="__main__")
