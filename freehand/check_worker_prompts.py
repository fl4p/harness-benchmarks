"""Offline checks for the installed FreeHand session and CLI prompt selection."""

import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase, main
from unittest.mock import patch

from freehand import cli, session, ui

PROFILE = Path(__file__).with_name("worker-prompts.json")
ASTRA = "gpt-6.3-astra"
ULTRA = "accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast"
OTHER = "claude-sonnet-5-5"


class PromptSelection(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        env = patch.dict(os.environ, {"FREEHAND_HOME": str(home), "FH_FAKE": "offline"})
        env.start()
        self.addCleanup(env.stop)
        self.work = home / "work"
        self.work.mkdir()
        self.home = home
        self.options = home / PROFILE.name
        self.options.write_bytes(PROFILE.read_bytes())
        self.variants = json.loads(self.options.read_text())

    def test_cli_sessions(self):
        def capture(d, **kwargs):
            tasks.append((d / "task.md").read_text())
            return 0, ""

        tasks = []
        with patch.object(ui, "run_headless", side_effect=capture):
            for m, provider, expected in [
                (ULTRA, "openai-chat", ULTRA),
                (ASTRA, "openai-responses", ASTRA),
                (OTHER, "anthropic", "*"),
                (ULTRA + "-extra", "openai-chat", "*"),
            ]:
                self.assertEqual(
                    cli.run_print(
                        "Check the output.",
                        self.work,
                        dict(
                            model=m,
                            provider=provider,
                            api_key_env="FH_FAKE",
                            api_base="https://example.invalid/v1",
                        ),
                    ),
                    0,
                )
                for key in ("*", ULTRA):
                    self.assertEqual(
                        tasks[-1].count(self.variants[key]), int(key == expected)
                    )
                self.assertIn("Check the output.", tasks[-1])
        self.assertEqual(len(tasks), 4)

    def test_shared_and_project(self):
        (self.home / "AGENTS.md").write_text("shared note")
        (self.work / "AGENTS.md").write_text("local note")
        for model in (ASTRA, ULTRA, OTHER):
            for trust in (True, False):
                text = session.context_block(self.work, model=model, project=trust)
                self.assertEqual(text.count("shared note"), 1)
                self.assertEqual(text.count("local note"), int(trust))
        self.options.unlink()
        self.assertNotIn(
            self.variants[ULTRA], session.context_block(self.work, model=ULTRA)
        )

    def test_bad_file(self):
        for bad in ["[]", "null", "{", '{"*":4}']:
            self.options.write_text(bad)
            with self.assertRaises(ValueError):
                session.context_block(self.work, model=ULTRA)


if __name__ == "__main__":
    main()
