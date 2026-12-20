"""Known-bad controls for the diagnostic patch replay."""

import unittest

from effort_artifacts import corrected

GENERATED = b"""diff --git a/sklearn/a.pyx b/sklearn/a.pyx
new file mode 100644
--- /dev/null
+++ b/sklearn/a.pyx
@@ -0,0 +1 @@
+from_template
"""
SOURCE = b"""diff --git a/sklearn/a.py b/sklearn/a.py
--- a/sklearn/a.py
+++ b/sklearn/a.py
@@ -1 +1 @@
-old
+fix
"""


class Artifacts(unittest.TestCase):
    def test_exact_only(self):
        for before in (SOURCE + GENERATED, GENERATED + SOURCE):
            self.assertEqual(corrected(GENERATED, before), (SOURCE, 1))
        self.assertEqual(corrected(GENERATED, SOURCE), (SOURCE, 0))
        for delta in [b"y", b"y" * 1000000]:
            changed = GENERATED.replace(b"from_template", b"from_template" + delta)
            self.assertEqual(
                corrected(GENERATED, changed + SOURCE), (changed + SOURCE, 0)
            )

    def test_unknown_baseline(self):
        for bad in (
            b"",
            SOURCE,
            GENERATED.replace(b".pyx", b".py"),
            GENERATED + SOURCE,
        ):
            with self.assertRaises(ValueError):
                corrected(bad, GENERATED + SOURCE)
