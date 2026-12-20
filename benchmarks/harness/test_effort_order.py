"""Offline checks for paired low/high effort scheduling."""

import itertools
import os
from pathlib import Path
import random
import subprocess
import sys
import unittest

import effort_order as eo

TASKS = [
    "alpha__1",
    "alpha__2",
    "alpha__3",
    "beta__1",
    "beta__2",
    "beta__3",
    "beta__4",
    "beta__5",
    "gamma__1",
    "delta__1",
    "delta__2",
]


class EffortOrderTests(unittest.TestCase):
    def test_two_sweeps_and_pairs(self):
        plan = eo.schedule(TASKS, seed=7)
        self.assertEqual(len(plan), 2 * len(TASKS))
        self.assertEqual(len(plan[0]), 2)
        self.assertTrue(all(isinstance(row, list) for row in plan))
        first, second = plan[: len(TASKS)], plan[len(TASKS) :]
        self.assertEqual([row[0] for row in first], [row[0] for row in second])
        self.assertEqual(
            {row[0] for row in first},
            set(TASKS),
        )
        for (task, effort), (task2, effort2) in zip(first, second):
            self.assertEqual(task, task2)
            self.assertEqual({effort, effort2}, {eo.LOW, eo.HIGH})
        pairs = {}
        for index, (task, effort) in enumerate(plan):
            pairs.setdefault(task, []).append((effort, index))
        for attempts in pairs.values():
            self.assertEqual({effort for effort, _ in attempts}, {eo.LOW, eo.HIGH})
            self.assertEqual(len(attempts), 2)
            self.assertGreaterEqual(abs(attempts[0][1] - attempts[1][1]), len(TASKS))

    def test_seed_reproducibility_and_later_seed_differs(self):
        self.assertEqual(eo.schedule(TASKS, seed=3), eo.schedule(TASKS, seed=3))
        self.assertEqual(
            eo.schedule(TASKS),
            eo.schedule(TASKS, seed=190321),
        )
        outputs = {repr(eo.schedule(TASKS, seed=seed)) for seed in range(20)}
        self.assertGreater(len(outputs), 1)

    def test_permutations_give_identical_plan(self):
        baseline = eo.schedule(TASKS, seed=11)
        rng = random.Random(99)
        for _ in range(20):
            shuffled = list(TASKS)
            rng.shuffle(shuffled)
            self.assertEqual(eo.schedule(shuffled, seed=11), baseline)
        self.assertEqual(eo.schedule(reversed(TASKS), seed=11), baseline)
        self.assertEqual(eo.schedule(iter(TASKS), seed=11), baseline)

    def test_hash_seed_independent(self):
        root = Path(__file__).resolve().parent
        code = (
            "import effort_order as eo; "
            "print(eo.schedule(['r__1', 'r__2', 'q__3'], seed=5))"
        )
        outputs = []
        for hash_seed in ("0", "1", "12345"):
            env = dict(os.environ, PYTHONHASHSEED=hash_seed)
            result = subprocess.run(
                [sys.executable, "-c", code],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            outputs.append(result.stdout)
        self.assertEqual(len(set(outputs)), 1)

    def test_counterbalanced_globally_and_within_repos(self):
        for seed in range(50):
            plan = eo.schedule(TASKS, seed=seed)
            first = plan[: len(TASKS)]
            for repo in sorted({task.split("__")[0] for task in TASKS}):
                efforts = [
                    effort for task, effort in first if task.startswith(f"{repo}__")
                ]
                self.assertLessEqual(
                    abs(efforts.count(eo.LOW) - efforts.count(eo.HIGH)), 1
                )
            total_low = sum(effort == eo.LOW for _, effort in first)
            self.assertLessEqual(abs(total_low - (len(TASKS) - total_low)), 1)

    def test_odd_cohorts_and_uneven_repo_sizes(self):
        tasks = [f"small__{i}" for i in range(1, 4)]
        tasks += [f"large__{i}" for i in range(1, 12)]
        tasks += [
            "solo__1",
            "pair__1",
            "pair__2",
            "triple__1",
            "triple__2",
            "triple__3",
        ]
        seen_patterns = set()
        for seed in range(50):
            plan = eo.schedule(tasks, seed=seed)
            first = plan[: len(tasks)]
            for repo in ("small", "large", "solo", "pair", "triple"):
                efforts = [e for t, e in first if t.startswith(f"{repo}__")]
                self.assertLessEqual(
                    abs(efforts.count(eo.LOW) - efforts.count(eo.HIGH)), 1
                )
            low = sum(e == eo.LOW for _, e in first)
            high = len(first) - low
            self.assertLessEqual(abs(low - high), 1)
            seen_patterns.add(tuple(plan[i][1] for i in range(len(tasks))))
        self.assertGreater(len(seen_patterns), 1)

    def test_two_task_case(self):
        for seed in range(10):
            plan = eo.schedule(["only__1", "only__2"], seed=seed)
            self.assertEqual(len(plan), 4)
            first, second = plan[:2], plan[2:]
            self.assertEqual(sorted(t for t, _ in first), ["only__1", "only__2"])
            self.assertEqual(sum(e == eo.LOW for _, e in first), 1)
            self.assertEqual(
                [row[0] for row in second],
                [row[0] for row in first],
            )
            for (task, effort), (task2, effort2) in zip(first, second):
                self.assertEqual(task, task2)
                self.assertEqual({effort, effort2}, {eo.LOW, eo.HIGH})
        plans = {
            repr(eo.schedule(["only__1", "only__2"], seed=seed)) for seed in range(20)
        }
        self.assertGreater(len(plans), 1)

    def test_invalid_ids_rejected(self):
        invalid = [
            "",
            " ",
            "noseparator",
            "__issue",
            "repo__",
            "repo__issue__extra",
            " repo__issue",
            "repo__issue ",
            "repo__ issue",
            "repo__is sue",
            "repo\n__issue",
            123,
            None,
        ]
        for bad in invalid:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                eo.schedule([bad, "ok__1"])
        with self.assertRaises(ValueError):
            eo.schedule("ab")

    def test_duplicates_rejected(self):
        with self.assertRaises(ValueError):
            eo.schedule(["repo__1", "repo__1"])
        with self.assertRaises(ValueError):
            eo.schedule(["repo__1", "repo__2", "other__1", "repo__1"])

    def test_fewer_than_two_tasks_rejected(self):
        with self.assertRaises(ValueError):
            eo.schedule([])
        with self.assertRaises(ValueError):
            eo.schedule(["repo__1"])
        with self.assertRaises(ValueError):
            eo.schedule(iter(["repo__1"]))

    def test_all_balanced_assignments_cover_counts(self):
        tasks = [f"r{i}__t{j}" for i in range(4) for j in range(i % 2 + 1)]
        for seed in range(20):
            plan = eo.schedule(tasks, seed=seed)
            low = sum(e == eo.LOW for _, e in plan[: len(tasks)])
            self.assertLessEqual(abs(low - (len(tasks) - low)), 1)
            self.assertEqual(
                sorted(set(t for t, _ in plan)),
                sorted(tasks),
            )
        # Sanity check that the helper accepts all combinations of small sizes.
        for sizes in itertools.product(range(1, 5), repeat=3):
            cohort = [f"r{i}__t{j}" for i, n in enumerate(sizes) for j in range(n)]
            plan = eo.schedule(cohort, seed=1)
            first = plan[: len(cohort)]
            low = sum(e == eo.LOW for _, e in first)
            self.assertLessEqual(abs(low - (len(cohort) - low)), 1)
            for i in range(3):
                efforts = [e for t, e in first if t.startswith(f"r{i}__")]
                self.assertLessEqual(
                    abs(efforts.count(eo.LOW) - efforts.count(eo.HIGH)), 1
                )


if __name__ == "__main__":
    unittest.main()
