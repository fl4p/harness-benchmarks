"""Offline checks for trial allocation and literal path accounting."""

from collections import defaultdict
import unittest

from scope_mentions import mentions
import scope_repeat
import scope_run


class ScopeDesignTests(unittest.TestCase):
    def test_schedule(self):
        issues = [str(i) for i in range(11)]
        for runner, rounds in ((scope_run, 1), (scope_repeat, 3)):
            plan = list(runner.schedule(issues))
            self.assertEqual(plan, list(runner.schedule(reversed(issues))))
            self.assertEqual(len(plan), rounds * len(issues) * 2)
            order = defaultdict(list)
            for i in range(0, len(plan), 2):
                first, second = plan[i : i + 2]
                self.assertEqual(first[:2], second[:2])
                self.assertEqual({first[2], second[2]}, {"both", "scope"})
                order[first[1]].append((first[0], first[2]))
            self.assertEqual(set(order), set(issues))
            for sequence in order.values():
                self.assertEqual([r for r, _ in sequence], list(range(1, rounds + 1)))
                for a, b in zip(sequence, sequence[1:]):
                    self.assertNotEqual(a[1], b[1])

    def test_paths_and_write_boundary(self):
        events = [
            {"type": "model_call"},
            {"type": "tool_start", "args": {"command": "cat lib/a.py lib/a.py"}},
            {"type": "tool_end", "result": "see lib/b.py"},
            {"type": "model_call"},
            {"type": "tool_start", "args": {"command": "echo x > lib/b.py"}},
            {"type": "tool_start", "args": {"command": "cat lib/c.py"}},
        ]
        paths = {"lib/a.py", "lib/b.py", "lib/c.py"}
        self.assertEqual(
            mentions(events, paths),
            (2, 3, 2, paths, {"lib/a.py"}, {"lib/b.py"}),
        )
        self.assertEqual(
            mentions(events[:3], paths),
            (1, 1, None, {"lib/a.py"}, {"lib/a.py"}, {"lib/b.py"}),
        )
