"""Only the schema experiment's short-lived CLI process imports this shim."""

import os
from pathlib import Path
import runpy

from freehand.runtime import agent

if os.environ.pop("FH_SCHEMA_ARM") == "lean":
    agent.tool_specs = agent._tool_specs
runpy.run_path(str(Path(__file__).with_name("tune_meter.py")), run_name="__main__")
