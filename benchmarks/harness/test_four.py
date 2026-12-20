import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import four_run as run
import four_native as native


class TestFour(unittest.TestCase):
    def test_paired(self):
        from four_report import paired

        rows = [
            dict(
                rep=r,
                task=t,
                arm=a,
                passed=True,
                estimated_usd=1 if a == run.ARMS[0] else 2,
            )
            for r, t, a in run.schedule(range(4))
        ]
        result = paired(rows, draws=100)
        self.assertEqual(result["dsh"]["pi_savings_ci"], (50, 50))
        self.assertEqual(result["dsh"]["diff_pp_ci"], (0, 0))
        self.assertEqual(result["openhands"]["all_three"], 4)
        with self.assertRaises(ValueError):
            paired(rows[:-1], draws=100)

    def test_schedule(self):
        plan = list(run.schedule(range(36)))
        self.assertEqual(len(plan), 432)
        self.assertEqual(len(set(plan)), 432)
        for i in range(0, 432, 4):
            self.assertEqual({x[2] for x in plan[i : i + 4]}, set(run.ARMS))
            self.assertEqual(len({x[1] for x in plan[i : i + 4]}), 4)

    def test_disqualify(self):
        for status, tests, diff in [
            ("timeout", False, "patch"),
            ("completed", True, "patch"),
            ("completed", False, " "),
            ("error", False, "patch"),
        ]:
            self.assertFalse(run.grade({}, diff, tests, status)["passed"])

    def call(self, packets):
        m = SimpleNamespace(stats={"requests": 0}, usages=[])
        data = dict(
            model=run.MODEL,
            stream=True,
            messages=[dict(content="system")],
            reasoning_effort="low",
        )
        with (
            patch.object(native.http.client, "HTTPSConnection") as conn,
            patch.object(native.ssl, "create_default_context"),
        ):
            resp = conn.return_value.getresponse.return_value
            resp.status = 200
            resp.__iter__.return_value = iter(packets)
            native.forward(
                data,
                dict(model=run.MODEL, effort="high"),
                ("https://example.invalid/v1", "dummy"),
                io.BytesIO(),
                m,
            )
            self.assertEqual(
                json.loads(conn.return_value.request.call_args.args[2])[
                    "reasoning_effort"
                ],
                "high",
            )
        return m

    def test_meter(self):
        pkt = (
            b"data: "
            + json.dumps(dict(model=run.MODEL, usage={"prompt_tokens": 12})).encode()
            + b"\n"
        )
        end = b"data: [DONE]\n"
        self.assertEqual(len(self.call([pkt, end]).usages), 1)
        for seq in (
            [pkt],
            [end],
            [b'data: {"model":"wrong"}\n', end],
            [b"data: invalid\n"],
            [pkt, b'data: {"error":"bad"}\n', end],
        ):
            with self.assertRaises(ValueError):
                self.call(seq)


if __name__ == "__main__":
    unittest.main()
