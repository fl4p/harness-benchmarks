"""Focused tests for the offline test-progress candidate filter."""

import unittest

import trim_diagnostics as td


class TrimDiagnostics(unittest.TestCase):
    def test_substitutions_in_directory(self):
        body = "tests/test_file.py::test_substitution PASSED\n" * 10
        for directory in ['"$(cat file)"', chr(96) + "pwd" + chr(96), '"a\nb"']:
            self.assertEqual(td.trim(f"cd {directory} && pytest", body), body)

    def test_warn_once(self):
        prefix = "FAIL assertion\n======== warnings summary ========\n"
        warning = "test.py:35\n  /path/to/test.py:35: DeprecationWarning: deprecated\n    bad()"
        suffix = "\n\n-- Docs: https://docs.pytest.org/example\n1 failed"
        text = prefix + warning + suffix
        seen = set()
        self.assertEqual(td.repeats("pytest", text, seen), text)
        again = td.repeats("pytest", text, seen)
        self.assertEqual(again, prefix + "[previous warning block repeated]" + suffix)
        for cmd, body in [
            ("pytest", text.replace("35", "36")),
            ("pytest", prefix + warning),
            ("cat log", text),
            ("pytest | cat", text),
            ("pytest", text + text),
        ]:
            self.assertEqual(td.repeats(cmd, body, seen), body)

    def test_pytest_long_run_is_summarized(self):
        source = "+    return compute_value(x)\n"
        progress = [
            f"tests/test_math.py::test_case_{i} PASSED [ {i * 10:>3}%]\n"
            for i in range(1, 11)
        ]
        body = (
            source
            + "".join(progress)
            + "tests/test_math.py::test_bad FAILED [100%]\n"
            + "E       assert 1 == 2\n"
            + "tests/test_math.py:12: AssertionError\n"
            + "1 failed, 10 passed in 0.21s\n"
        )
        trimmed = td.trim("python -m pytest -v tests/test_math.py", body)
        self.assertIn(source, trimmed)
        self.assertIn(progress[0], trimmed)
        self.assertIn(progress[1], trimmed)
        self.assertIn(progress[-2], trimmed)
        self.assertIn(progress[-1], trimmed)
        self.assertNotIn(progress[2], trimmed)
        self.assertNotIn(progress[-3], trimmed)
        self.assertIn(
            "[trim_diagnostics: omitted 6 successful test progress lines]\n",
            trimmed,
        )
        self.assertIn("tests/test_math.py::test_bad FAILED [100%]\n", trimmed)
        self.assertIn("tests/test_math.py:12: AssertionError\n", trimmed)
        self.assertIn("1 failed, 10 passed in 0.21s\n", trimmed)
        self.assertTrue(trimmed.endswith("1 failed, 10 passed in 0.21s\n"))

    def test_unittest_and_django_verbose_ok_are_summarized(self):
        progress = [
            "test_alpha (tests.test_app.AppTests) ... ok\n",
            "test_beta (tests.test_app.AppTests) ... ok\n",
            "test_gamma (tests.test_app.AppTests) ... ok\n",
            "test_delta (tests.test_app.AppTests) ... ok\n",
            "test_epsilon (tests.test_app.AppTests) ... ok\n",
            "test_zeta (tests.test_app.AppTests) ... ok\n",
            "test_eta (tests.test_app.AppTests) ... ok\n",
            "test_theta (tests.test_app.AppTests) ... ok\n",
        ]
        body = (
            "System check identified no issues (0 silenced).\n"
            + "".join(progress)
            + "test_skip (tests.test_app.AppTests) ... skipped 'reason'\n"
            + "test_fail (tests.test_app.AppTests) ... FAIL\n"
            + "----------------------------------------------------------------------\n"
            + "Ran 10 tests in 0.123s\n\nOK (skipped=1)\n"
        )
        trimmed = td.trim("python tests/runtests.py --verbosity 2", body)
        self.assertIn(
            "[trim_diagnostics: omitted 4 successful test progress lines]\n", trimmed
        )
        for line in progress[:2] + progress[-2:]:
            self.assertIn(line, trimmed)
        self.assertNotIn(progress[2], trimmed)
        self.assertNotIn(progress[-3], trimmed)
        self.assertIn("System check identified no issues (0 silenced).\n", trimmed)
        self.assertIn(
            "test_skip (tests.test_app.AppTests) ... skipped 'reason'\n", trimmed
        )
        self.assertIn("test_fail (tests.test_app.AppTests) ... FAIL\n", trimmed)
        self.assertIn("Ran 10 tests in 0.123s\n\nOK (skipped=1)\n", trimmed)

    def test_short_runs_and_mixed_diagnostics_are_unchanged(self):
        four = "".join(
            f"tests/test_x.py::test_{i} PASSED [ {i}0%]\n" for i in range(1, 5)
        )
        five = "".join(
            f"tests/test_x.py::test_{i} PASSED [ {i}0%]\n" for i in range(1, 6)
        )
        for body in (four, five):
            self.assertEqual(td.trim("pytest -v", body), body)

        body = (
            "tests/test_x.py::test_a PASSED [ 10%]\n"
            "tests/test_x.py::test_b PASSED [ 20%]\n"
            "tests/test_x.py::test_c PASSED [ 30%]\n"
            "  warning: skipped diagnostics line  \n"
            "tests/test_x.py::test_d PASSED [ 40%]\n"
            "tests/test_x.py::test_e PASSED [ 50%]\n"
            "tests/test_x.py::test_f PASSED [ 60%]\n"
            "tests/test_x.py::test_g PASSED [ 70%]\n"
            "tests/test_x.py::test_h SKIPPED [ 80%]\n"
            "tests/test_x.py::test_i FAILED [ 90%]\n"
            "tests/test_x.py::test_j PASSED [100%]\n"
            "3 passed, 1 skipped, 1 failed in 0.10s\n"
        )
        self.assertEqual(td.trim("pytest -v", body), body)

    def test_non_direct_commands_are_unchanged(self):
        body = "".join(
            f"tests/test_x.py::test_{i} PASSED [ {i}0%]\n" for i in range(1, 11)
        )
        commands = [
            "",
            "cat tests/test_x.py",
            "head -100 tests/test_x.py",
            "sed -n '1,120p' tests/test_x.py",
            "pytest -v tests | tee /tmp/out.log",
            "pytest -v tests; echo done",
            "pytest -v tests && echo done",
            "python -m pytest -v tests && echo done",
            "python - <<'PY'\nprint('hi')\nPY",
            "python -c 'print(1)'",
            "python -m compileall .",
            "python runtests.py && echo done",
            "make test",
            "cd /tmp && cat tests/test_x.py",
            "cd /tmp && pytest -v tests | cat",
            "cd /tmp && cd /var && pytest -v",
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(td.trim(command, body), body)

    def test_allowed_command_forms(self):
        body = "".join(
            f"tests/test_x.py::test_{i} PASSED [ {i}0%]\n" for i in range(1, 9)
        )
        expected = td.trim("pytest -v", body)
        self.assertIn("omitted 4 successful test progress lines", expected)
        commands = [
            "pytest -v tests/test_x.py",
            " python -m pytest -v ",
            "python3 -m pytest -q",
            "python runtests.py",
            "python3 tests/runtests.py --verbosity 2",
            "python -m unittest -v tests.test_x",
            "cd project && pytest -v tests",
            "cd '/tmp/my project' && python -m pytest -v",
            'cd "/tmp/my project" && python -m pytest -v',
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(td.trim(command, body), expected)

    def test_idempotent_no_expansion_and_line_endings(self):
        progress = [
            f"tests/test_long_name.py::test_very_descriptive_case_{i} PASSED [ {i * 5:>3}%]"
            for i in range(1, 21)
        ]
        body = "\r\n".join(progress + ["20 passed in 0.50s"]) + "\r\n"
        once = td.trim("cd repo && python -m pytest -v", body)
        twice = td.trim("cd repo && python -m pytest -v", once)
        self.assertEqual(once, twice)
        self.assertLess(len(once), len(body))
        self.assertIn("\r\n", once)
        self.assertNotIn("\n\n", once.replace("\r\n", "\n"))
        self.assertEqual(once.count("\r\n"), 2 + 2 + 1 + 1)
        self.assertEqual(
            once.splitlines()[2],
            "[trim_diagnostics: omitted 16 successful test progress lines]",
        )

    def test_very_short_progress_lines_do_not_expand(self):
        body = "".join("a::b PASSED\n" for _ in range(8))
        self.assertEqual(td.trim("pytest", body), body)

    def test_trailing_newline_and_whitespace_preserved(self):
        body = (
            "   leading whitespace kept  \n"
            "tests/test_w.py::test_a PASSED [ 10%]\n"
            "tests/test_w.py::test_b PASSED [ 20%]\n"
            "tests/test_w.py::test_c PASSED [ 30%]\n"
            "tests/test_w.py::test_d PASSED [ 40%]\n"
            "tests/test_w.py::test_e PASSED [ 50%]\n"
            "tests/test_w.py::test_f PASSED [ 60%]\n"
            "\tindented diagnostic\t\n"
            "no trailing newline"
        )
        trimmed = td.trim("pytest -v", body)
        self.assertTrue(trimmed.startswith("   leading whitespace kept  \n"))
        self.assertIn("\tindented diagnostic\t\n", trimmed)
        self.assertTrue(trimmed.endswith("no trailing newline"))
        self.assertIn("omitted 2 successful test progress lines", trimmed)


if __name__ == "__main__":
    unittest.main()
