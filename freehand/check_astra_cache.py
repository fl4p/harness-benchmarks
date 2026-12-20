"""Offline regression checks for FreeHand 0.1.3's Astra Responses adapter."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from freehand.runtime import calltrace, compaction, providers

CODEX = "https://chatgpt.com/backend-api/codex"
PUBLIC = "https://api.openai.com/v1"
MODEL = "gpt-6.3-astra"


class AstraCache(unittest.TestCase):
    def setUp(self):
        self.provider = providers.Responses()
        self.agent = SimpleNamespace(
            cfg=dict(model=MODEL, api_base=CODEX, max_output_tokens=700),
            meta=dict(session_id="ce8901c0-ac3b-4323-9e90-d5edc27166dc"),
            tools=[dict(type="function", name="bash")],
            prompt="Keep the session history intact.\nUse the configured directory.",
            items=[
                self.provider.user([dict(type="input_text", text="Inspect README")])
            ],
            sending=Mock(),
        )

    def test_wire_shape(self):
        for endpoint, auth in [
            (CODEX, "api_key"),
            (PUBLIC, "api_key"),
            (PUBLIC + "/", "chatgpt"),
        ]:
            with self.subTest(endpoint=endpoint, auth=auth):
                a = self.agent
                a.cfg.update(api_base=endpoint, stream=False)
                with patch.object(
                    providers,
                    "_post",
                    return_value={"status": "completed", "output": []},
                ) as post:
                    self.provider.send(a, "test", auth)
                _, url, headers, body, _ = post.call_args.args
                self.assertEqual(url, endpoint.rstrip("/") + "/responses")
                self.assertEqual(body["model"], MODEL)
                self.assertNotIn("instructions", body)
                self.assertEqual(
                    body["input"], [self.provider.note(a.prompt), *a.items]
                )
                self.assertEqual(body["tools"], a.tools)
                self.assertEqual(body["prompt_cache_key"], a.meta["session_id"])
                self.assertEqual(headers["session_id"], a.meta["session_id"])
                self.assertEqual(body["stream"], auth == "chatgpt")
                self.assertEqual(
                    body.get("max_output_tokens"), None if auth == "chatgpt" else 700
                )
                a.sending.assert_called_with(body, "input")

    def test_replay_and_trace(self):
        a = self.agent
        first = self.provider.body(a, False)
        a.items.extend(
            [
                dict(type="reasoning", id="omit", encrypted_content="opaque"),
                dict(type="reasoning", id="cutoff"),
                dict(
                    type="function_call",
                    id="omit",
                    call_id="abc",
                    name="bash",
                    arguments="{}",
                ),
                self.provider.tool_result("abc", "Contents"),
                self.provider.note("[harness] turn 1"),
            ]
        )
        saved = deepcopy(a.items)
        follow = self.provider.body(a, False)
        self.assertEqual(follow["input"][:2], first["input"])
        self.assertEqual(
            follow["input"][2:],
            [
                dict(type="reasoning", encrypted_content="opaque"),
                dict(type="function_call", call_id="abc", name="bash", arguments="{}"),
                *saved[-2:],
            ],
        )
        self.assertEqual(self.provider.body(a, False), follow)
        self.assertEqual(a.items, saved)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            calltrace.Trace(directory).request(first, "input", 1)
            calltrace.Trace(directory).request(follow, "input", 2)
            reader = calltrace.Reader(directory)
            self.assertEqual(reader.requests[2]["keep"], len(first["input"]))
            for index, body in enumerate([first, follow], 1):
                self.assertTrue(reader.check(index))
                self.assertEqual(reader.body(index), body)

    def test_changed_prompt_and_summary(self):
        a = self.agent
        before = self.provider.body(a, False)
        a.prompt = "New instructions"
        a.cfg["prompt_cache_key"] = False
        after = self.provider.body(a, False)
        self.assertNotIn("prompt_cache_key", after)
        self.assertNotEqual(before["input"][0], after["input"][0])
        self.assertEqual(after["input"][0], self.provider.note(a.prompt))
        summary = compaction.SummaryRequest(a)
        summary.items = [
            self.provider.user([dict(type="input_text", text="Summary input")])
        ]
        body = self.provider.body(summary, False)
        self.assertEqual(
            body["input"], [self.provider.note(compaction.SYSTEM), *summary.items]
        )
        self.assertEqual(body["tools"], [])
        self.assertEqual(self.provider.body(a, False), after)

    def test_existing_behavior_elsewhere(self):
        for model, endpoint, accounts in [
            ("gpt-6.2-astra", PUBLIC, {}),
            ("gpt-6.3-astra-test", CODEX, {}),
            (MODEL, "https://api.openai.com.example/v1", {}),
            (MODEL, "https://gateway.example/v1", {}),
            (MODEL, PUBLIC, {"gpt-": "account"}),
            (MODEL, "https://chatgpt.com/backend-api/other", {}),
        ]:
            with self.subTest(model=model, endpoint=endpoint, accounts=accounts):
                a = self.agent
                a.cfg.update(model=model, api_base=endpoint, accounts=accounts)
                body = self.provider.body(a, False)
                self.assertEqual(body["instructions"], a.prompt)
                self.assertEqual(body["input"], a.items)

    def test_empty_prompt(self):
        self.agent.prompt = ""
        body = self.provider.body(self.agent, False)
        self.assertEqual(body["instructions"], "")
        self.assertEqual(body["input"], self.agent.items)


if __name__ == "__main__":
    print(f"Testing {providers.__file__}")
    unittest.main()
