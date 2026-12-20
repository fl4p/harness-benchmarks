"""Run one headless DeepSeek 1214 Standard task with opt-in system instructions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from freehand import cli, session


MANIFEST = (
    Path(__file__).resolve().parents[1] / "docs/harness-samples/decision-manifest.json"
)
MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1214"


def prompt(stock, m, omit_context, edit, group):
    """Rebuild a measured template from the installed prompt and archived rules."""
    if (
        m["model"] != MODEL
        or m["effort"] != "high"
        or m["factors"][0] != "transcript"
        or sha256(stock.encode()).hexdigest() != m["system"]["000"]
    ):
        raise ValueError(
            "The installed FreeHand prompt or experiment differs from the measured baseline"
        )
    flags = (omit_context, edit, group)
    if omit_context:
        intro, tools, _, finish = stock.split("\n\n")
        stock = "\n\n".join((intro, tools, finish))
    for on, rule in zip(flags[1:], m["factors"][1:], strict=True):
        if on:
            stock += "\n\n" + rule
    arm = "".join(str(int(on)) for on in flags)
    if sha256(stock.encode()).hexdigest() != m["system"][arm]:
        raise ValueError("Unrecognized decision prompt")
    return stock


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--edit",
        action="store_true",
        help="limit extra exploration once the fix and check are clear",
    )
    parser.add_argument(
        "--group",
        action="store_true",
        help="group related edits before the focused check",
    )
    parser.add_argument(
        "--omit-context",
        action="store_true",
        help="omit transcript and image guidance for text tasks",
    )
    parser.add_argument("--json", action="store_true")
    parser.add_argument("-p", required=True, help="task or - to read stdin")
    args = parser.parse_args(argv)
    m = json.loads(MANIFEST.read_text())
    text = prompt(
        session.PROMPT.read_text(), m, args.omit_context, args.edit, args.group
    )
    overrides = dict(
        model=MODEL,
        provider="openai-chat",
        reasoning_effort="high",
        status_line=False,
        api_base="https://api.fireworks.ai/inference/v1",
        api_key_env="FIREWORKS_API_KEY",
    )
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "prompt.md"
        path.write_text(text)
        with patch.object(session, "PROMPT", path):
            return cli.run_print(args.p, Path.cwd(), overrides, as_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
