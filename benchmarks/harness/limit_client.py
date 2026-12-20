"""Private benchmark client wrapper. No changes to the installed FreeHand."""

import hashlib
import json
from pathlib import Path
import runpy
import sys


def instrument(agent, limit, evidence):
    original = agent.truncate_middle

    def render(text, stock, path):
        if stock != 40000 or limit not in (6000, 40000):
            raise RuntimeError("unexpected tool limit")
        # A Bash process in the guest cannot access the host's transcript path.
        shown = original(text, limit, path if limit == stock else None)
        body = shown.rstrip("\n") if shown.strip() else ""
        with evidence.open("a") as out:
            print(
                json.dumps(
                    dict(
                        limit=limit,
                        chars=len(text),
                        body=hashlib.sha256(body.encode()).hexdigest(),
                    )
                ),
                file=out,
            )
        return shown

    agent.truncate_middle = render


if __name__ == "__main__":
    from freehand.runtime import agent

    _, limit, evidence, *args = sys.argv
    sys.argv = args
    instrument(agent, int(limit), Path(evidence))
    runpy.run_path(args[0], run_name="__main__")
