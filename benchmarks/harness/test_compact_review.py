"""Offline sampling, negative calibration and macOS reviewer isolation checks."""

import collections
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import compact_review as review


class CompactReviewTests(unittest.TestCase):
    def test_positions(self):
        plan = review.schedule()
        groups = collections.defaultdict(list)
        self.assertEqual([j["pair"] for j in plan], list(range(1, 13)))
        for j in plan:
            for i, arm in enumerate(j["arms"]):
                groups[j["task"], j["mutant"], arm].append((i, j["repeat"]))
        self.assertEqual(len(groups), 12)
        for group in groups.values():
            self.assertEqual(sorted(x for x, _ in group), [0, 1, 2])
            self.assertEqual(sorted(x for _, x in group), [1, 2, 3])

    def test_wrong_outcome_fails_calibration(self):
        module, text, _ = review.MUTATIONS["cap-rise"]
        files = {f"src/datasheet_chart_digitizer/{module}.py": text.encode()}
        h = review.h
        with (
            patch.object(h, "snapshot", side_effect=lambda _: files.copy()),
            patch.object(h, "tests", return_value=({}, [])),
            patch.object(h, "execute", return_value=[]),
            patch.object(h, "outcomes") as results,
        ):
            for n in (0, 1, 7, 8, 100):
                results.return_value = {str(i): "passed" for i in range(n)}
                with self.assertRaises(ValueError):
                    review.fixture("cap-rise", True)
            results.return_value["2"] = "failed"
            with self.assertRaises(ValueError):
                review.fixture("cap-rise", False)

    @unittest.skipUnless(sys.platform == "darwin", "macOS sandbox")
    def test_sandbox_rejects_source_edit_and_accepts_heredoc(self):
        import subprocess

        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            d = Path(tmp).resolve()
            work = d / "work"
            (work / ".tmp").mkdir(parents=True)
            (work / "source").write_text("unchanged")
            sb = d / "sandbox.sb"
            sb.write_text(review.h.policy(d))
            review.readonly(d)
            script = """set -e
cat > .tmp/sample <<'EOF'
example
EOF
if echo edit > source; then exit 2; fi
if touch sh-thd-123.py; then exit 3; fi
"""
            subprocess.run(
                ["sandbox-exec", "-f", str(sb), "/bin/bash", "-c", script],
                cwd=work,
                check=True,
                capture_output=True,
            )
            self.assertEqual((work / ".tmp/sample").read_text(), "example\n")
            self.assertEqual((work / "source").read_text(), "unchanged")
            sb.write_text("(allow default)")
            with self.assertRaises(ValueError):
                review.readonly(d)
