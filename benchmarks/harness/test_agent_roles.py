"""Small synthetic transcripts for role-sampling coverage, without local sessions."""

from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest

import agent_roles as roles


class RoleSample(unittest.TestCase):
    def events(self, harness, *records):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "parent.jsonl"
            lines = [
                json.dumps({"timestamp": "2026-11-15T10:00:00Z", **record})
                for record in records
            ]
            p.write_text("\n".join(lines))
            return list(roles.launches(harness, p, Counter()))

    def test_claude_confirmation(self):
        call = dict(
            type="tool_use",
            name="Agent",
            id="a",
            input=dict(prompt="sample assignment"),
        )
        sent = dict(message=dict(role="assistant", content=[call]))
        ack = dict(
            message=dict(
                role="user", content=[dict(type="tool_result", tool_use_id="a")]
            ),
            toolUseResult=dict(status="async_launched", agentId="child"),
        )
        self.assertEqual(len(self.events("Claude", sent, ack)), 1)
        for bad in [
            dict(sent, isSidechain=True),
            dict(sent, timestamp="2026-12-16T00:00:00Z"),
        ]:
            self.assertFalse(self.events("Claude", bad, ack))
        self.assertFalse(self.events("Claude", sent, dict(ack, toolUseResult={})))
        self.assertFalse(self.events("Claude", sent))

    def test_codex_roots_only(self):
        root = dict(type="session_meta", payload=dict(source="exec"))
        args = json.dumps(dict(task_name="example", message="test"))
        call = dict(
            type="response_item",
            payload=dict(
                type="function_call", name="spawn_agent", call_id="b", arguments=args
            ),
        )
        ack = dict(
            type="response_item",
            payload=dict(
                type="function_call_output",
                call_id="b",
                output=json.dumps(dict(task_name="/root/example")),
            ),
        )
        self.assertEqual(len(self.events("Codex", root, call, ack)), 1)
        for bad in [
            dict(parent_thread_id="parent"),
            dict(forked_from_id="parent"),
            dict(source={"subagent": {}}),
        ]:
            self.assertFalse(
                self.events(
                    "Codex", dict(root, payload=dict(root["payload"], **bad)), call, ack
                )
            )
        self.assertFalse(
            self.events(
                "Codex",
                root,
                call,
                dict(ack, payload=dict(ack["payload"], output="aborted")),
            )
        )

    def test_pi_rejects_status_error_and_workflow(self):
        args = dict(agent="reviewer", task="test")

        def sent(a):
            call = dict(type="toolCall", id="c", name="subagent", arguments=a)
            return dict(message=dict(role="assistant", content=[call]))

        ack = dict(
            message=dict(
                role="toolResult",
                toolCallId="c",
                isError=False,
                details=dict(mode="single", runId="run"),
            )
        )
        self.assertEqual(len(self.events("Pi", sent(args), ack)), 1)
        for bad in [dict(args, action="status"), dict(args, workflow=True)]:
            self.assertFalse(self.events("Pi", sent(bad), ack))
        self.assertFalse(
            self.events(
                "Pi", sent(args), dict(message=dict(ack["message"], isError=True))
            )
        )

    def test_recount(self):
        records = [
            dict(
                harness=h,
                launch_key=roles.key(h, "one"),
                sample="primary",
                role="review",
            )
            for h in roles.HARNESSES
        ]
        extra = dict(
            harness="Codex",
            launch_key=roles.key("Codex", "two"),
            sample="extra",
            role="implementation",
        )
        tables, _ = roles.recount(records + [extra])
        self.assertEqual(tables["Codex expanded"]["implementation"], 1)
        self.assertEqual(tables["Codex"]["implementation"], 0)
        for bad in [
            [],
            records[:-1],
            records * 2,
            records * 1000,
            records + [dict(extra, role="unrecognized")],
        ]:
            with self.assertRaises(ValueError):
                roles.recount(bad)


if __name__ == "__main__":
    unittest.main()
