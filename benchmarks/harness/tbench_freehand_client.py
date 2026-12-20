"""Session-local FreeHand 0.1.3 runner supporting optional custom prompt and Codex Astra auth.

Keep model credentials out of container Bash (credentials live only in this host process
while Bash executes inside Podman via the PATH wrapper).
"""

from __future__ import annotations

import os
from pathlib import Path

from freehand import cli, session
from freehand.runtime import providers

session.USER_SETTINGS += ("status_line",)

prompt_file = os.environ.pop("FREEHAND_PROMPT_FILE", None)
if prompt_file:
    session.PROMPT = Path(prompt_file)
    cli.PROMPT = Path(prompt_file)

account = os.environ.pop("FH_ACCT", None)
if account:
    orig_post = providers._post

    def codex_post(agent, url, headers, body, read_stream):
        if url != "https://chatgpt.com/backend-api/codex/responses":
            raise RuntimeError(f"Unexpected Astra endpoint: {url}")
        headers["ChatGPT-Account-Id"] = account
        headers["Accept"] = "text/event-stream"
        return orig_post(agent, url, headers, body, read_stream)

    providers._post = codex_post

raise SystemExit(cli.main())
