"""Public, offline tests for search, ordering and task rendering."""

from collections import Counter
from contextlib import chdir
import itertools
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import location_design as design
import location_search as lex


class LocationDesign(unittest.TestCase):
    def test_schedule(self):
        tasks = [
            f"{repo}__{i}" for repo, n in zip("abcd", (4, 15, 16, 17)) for i in range(n)
        ]
        rows = design.schedule(tasks)
        self.assertEqual(rows, design.schedule(reversed(tasks)))
        self.assertEqual(len(set(map(tuple, rows))), 312)
        self.assertEqual(len(rows), 312)
        for i in range(0, len(rows), 52):
            batch = rows[i : i + 52]
            self.assertCountEqual([t for t, _, _ in batch], tasks)
            self.assertEqual(
                sorted(Counter((a, e) for _, a, e in batch).values()),
                [8, 8, 9, 9, 9, 9],
            )
        for a, b in itertools.combinations(
            itertools.product(design.ARMS, design.EFFORTS), 2
        ):
            self.assertEqual(
                sum(rows.index([t, *a]) < rows.index([t, *b]) for t in tasks), 26
            )
        for i, (t, _, _) in enumerate(rows):
            self.assertNotIn(t, [v[0] for v in rows[i + 1 : i + 9]])
        for bad in (tasks[:-1], tasks + tasks, tasks + tasks * 100, [tasks[0]] * 52):
            with self.assertRaises((ValueError, RuntimeError)):
                design.schedule(bad)

    def test_symbol_and_anchor(self):
        text = "pass\n" * 8 + "def build_tree(x):\n" + "    pass\n" * 9
        files = [("a.py", "print(build_tree(1))"), ("b.py", text), ("c.py", "pass")]
        hits = lex.search("build_tree() should return a tree", files)
        self.assertEqual(
            hits, lex.search("build_tree() should return a tree", reversed(files))
        )
        self.assertEqual([x["path"] for x in hits], ["b.py", "a.py"])
        top = hits[0]
        self.assertEqual((top["start"], top["line"], len(top["lines"])), (5, 9, 9))
        self.assertEqual(top["lines"][4], "def build_tree(x):")
        self.assertEqual(lex.search("the and", files), [])
        self.assertEqual(lex.search("build_tree", []), [])
        self.assertEqual(lex.search("unmatched", files), [])

    def test_boundaries(self):
        files = [
            (f"{i}.py", "term" + "x" * i + "\nterm " + "x" * 500) for i in range(6)
        ]
        hits = lex.search("term", files)
        self.assertEqual(len(hits), 3)
        for hit in hits:
            self.assertEqual(hit["start"], 1)
            self.assertEqual(len(hit["lines"][1]), 180)

    def test_file_selection(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            names = [
                "real.py",
                "docs/real.py",
                "tests/real.py",
                "test_file.py",
                "unit_test.py",
                "link.py",
                "oversize.py",
                "outside/real.py",
            ]
            for name in names[:5]:
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_text("x")
            (root / "link.py").symlink_to("real.py")
            (root / "outside").symlink_to("docs", target_is_directory=True)
            (root / "oversize.py").write_bytes(b"x" * (1024 * 1024 + 1))
            output = "".join(
                f"100644 abc 0\t{n}\0" for n in names + ["../secret.py", ".hidden.py"]
            )
            with (
                patch.object(
                    lex.subprocess, "check_output", return_value=output.encode()
                ),
                chdir(root),
            ):
                self.assertEqual(list(lex.sources()), [("real.py", "x")])


if __name__ == "__main__":
    unittest.main()
