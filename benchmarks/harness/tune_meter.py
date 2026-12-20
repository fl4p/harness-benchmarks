"""Enable status_line and optional project attribution only in the worker process."""

import os
from pathlib import Path
import runpy

from freehand import session
from freehand.runtime import providers

session.USER_SETTINGS += ("status_line",)

project = os.environ.pop("FH_BENCH_PROJECT", None)
post = providers._post


def tagged(agent, url, headers, body, read_stream):
    if url != "https://api.fireworks.ai/inference/v1/chat/completions":
        raise RuntimeError("Unexpected Fireworks endpoint")
    headers["Fireworks-Annotations"] = "project=" + project
    with (Path(os.environ["FREEHAND_HOME"]) / "annotations").open("a") as out:
        print(project, file=out)
    return post(agent, url, headers, body, read_stream)


if project:
    providers._post = tagged
runpy.run_path(str(Path(__file__).with_name("meter.py")), run_name="__main__")
