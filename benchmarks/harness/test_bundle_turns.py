import unittest

from bundle_turns import summarize


def call():
    return {"type": "model_call"}


def start(name="bash"):
    return {"type": "tool_start", "name": name, "command": "secret"}


def end(name="bash"):
    return {"type": "tool_end", "name": name, "result": "secret"}


class SummarizeTest(unittest.TestCase):
    def test_valid_turns_and_exact_shape(self):
        events = [
            call(),
            start(),
            end(),
            call(),
            start(),
            start(),
            end(),
            end(),
            call(),
            start(),
            start(),
            start(),
            end(),
            end(),
            end(),
            call(),
            {"type": "note", "text": "ignored"},
        ]
        result = summarize((event for event in events), 4, 6)
        self.assertEqual(
            result,
            dict(
                single_turns=1,
                multi_turns=2,
                opening_calls=1,
                max_calls=3,
                extra_calls=3,
            ),
        )

    def test_single_turn_and_opening_multi(self):
        self.assertEqual(
            summarize([call()], 1, 0),
            dict(
                single_turns=0,
                multi_turns=0,
                opening_calls=0,
                max_calls=0,
                extra_calls=0,
            ),
        )
        self.assertEqual(
            summarize(
                [call(), start(), start(), end(), end(), call()],
                2,
                2,
            ),
            dict(
                single_turns=0,
                multi_turns=1,
                opening_calls=2,
                max_calls=2,
                extra_calls=1,
            ),
        )

    def test_invalid_arguments(self):
        for requests in (0, -1, True, 1.0, "1", None):
            with self.subTest(requests=requests), self.assertRaises(ValueError):
                summarize([call()], requests, 0)
        for tools in (-1, True, 0.0, "0", None):
            with self.subTest(tools=tools), self.assertRaises(ValueError):
                summarize([call()], 1, tools)
        with self.assertRaises(ValueError):
            summarize(None, 1, 0)

    def test_malformed_streams(self):
        cases = {
            "no response": ([], 1, 0),
            "model count mismatch": ([call()], 2, 0),
            "tool count mismatch": ([call(), start(), end(), call()], 2, 2),
            "empty nonfinal turn": ([call(), call()], 2, 0),
            "last turn has tools": ([call(), start(), end()], 1, 1),
            "start before model": ([start(), call()], 1, 1),
            "end before model": ([end(), call()], 1, 0),
            "unmatched end": ([call(), end(), call()], 2, 0),
            "unfinished at next turn": ([call(), start(), call()], 2, 1),
            "unfinished at end": ([call(), start()], 1, 1),
            "cross-turn end": (
                [call(), start(), call(), end(), call()],
                3,
                1,
            ),
            "non-bash start": ([call(), start("read"), call()], 2, 1),
            "non-bash end": (
                [call(), start(), end("read"), call()],
                2,
                1,
            ),
            "non-dict event": ([call(), "bad"], 1, 0),
            "missing type": ([call(), {}], 1, 0),
        }
        for label, (events, requests, tools) in cases.items():
            with self.subTest(label=label), self.assertRaises(ValueError):
                summarize(events, requests, tools)


if __name__ == "__main__":
    unittest.main()
