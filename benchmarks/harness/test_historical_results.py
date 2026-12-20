"""Offline unit tests for benchmarks/harness/historical_results.py."""

from __future__ import annotations

import unittest

import historical_results as hr


class TestHistoricalResults(unittest.TestCase):
    def test_django_outcomes_and_multiline_docstring(self):
        output = (
            "test_ok (app.tests.Case) ... ok\n"
            "test_doc (app.tests.Case)\n"
            "First line of docstring.\n"
            "Second line. ... ok\n"
            "test_fail (app.tests.Case) ... FAIL\n"
            "test_error (app.tests.Case) ... ERROR\n"
            "test_skip (app.tests.Case) ... skipped 'not applicable'\n"
            "\n"
            "======================================================================\n"
            "ERROR: test_error (app.tests.Case)\n"
            "----------------------------------------------------------------------\n"
            "Traceback (most recent call last):\n"
            "    ... ok\n"
        )
        self.assertEqual(
            hr.parse("django/django", output),
            {
                "test_ok (app.tests.Case)": "pass",
                "test_doc (app.tests.Case)": "pass",
                "Second line.": "pass",
                "test_fail (app.tests.Case)": "fail",
                "test_error (app.tests.Case)": "error",
                "test_skip (app.tests.Case)": "skip",
            },
        )

    def test_django_name_is_exact_and_ansi_is_stripped(self):
        output = (
            "\x1b[32mtest_foo (app.tests.Case) ... ok\x1b[0m\n"
            "test_foobar (app.tests.Case) ... FAIL\n"
        )
        parsed = hr.parse("django/django", output)
        self.assertEqual(parsed["test_foo (app.tests.Case)"], "pass")
        self.assertEqual(parsed["test_foobar (app.tests.Case)"], "fail")
        self.assertNotIn("test_foo", parsed)

    def test_pytest_exact_nodeids_parameters_suffixes_and_ansi(self):
        output = (
            "\x1b[32mPASSED tests/test_a.py::test_ok\x1b[0m\n"
            "PASSED tests/test_a.py::test_param[first value]\n"
            "FAILED tests/test_a.py::test_param[a - b] - AssertionError: bad\n"
            "ERROR tests/test_a.py::TestCls::test_setup - RuntimeError: boom - detail\n"
            "SKIPPED tests/test_a.py::test_skipped - optional\n"
            "SKIPPED [1] tests/test_a.py:42: grouped skip without node id\n"
            "PASSED tests/test_a.py::test_ok_extra\n"
        )
        self.assertEqual(
            hr.parse("pytest-dev/pytest", output),
            {
                "tests/test_a.py::test_ok": "pass",
                "tests/test_a.py::test_param[first value]": "pass",
                "tests/test_a.py::test_param[a - b]": "fail",
                "tests/test_a.py::TestCls::test_setup": "error",
                "tests/test_a.py::test_skipped": "skip",
                "tests/test_a.py::test_ok_extra": "pass",
            },
        )

    def test_pytest_sphinx_uses_same_parser(self):
        output = (
            "PASSED tests/test_domain_py.py::test_py_module\n"
            "FAILED tests/test_domain_py.py::test_other - assert False\n"
        )
        parsed = hr.parse("sphinx-doc/sphinx", output)
        self.assertEqual(
            parsed,
            {
                "tests/test_domain_py.py::test_py_module": "pass",
                "tests/test_domain_py.py::test_other": "fail",
            },
        )

    def test_sympy_outcomes_and_prefix_non_match(self):
        output = (
            "test_ok ok\n"
            "test_ok_extra F\n"
            "test_error E\n"
            "test_skip skip\n"
            "\x1b[31mtest_ansi F\x1b[0m\n"
            "test_okay something else\n"
        )
        self.assertEqual(
            hr.parse("sympy/sympy", output),
            {
                "test_ok": "pass",
                "test_ok_extra": "fail",
                "test_error": "error",
                "test_skip": "skip",
                "test_ansi": "fail",
            },
        )

    def test_duplicate_names_are_never_merged_to_pass(self):
        output = (
            "PASSED tests/test_a.py::test_dup\n"
            "FAILED tests/test_a.py::test_dup - AssertionError\n"
            "PASSED tests/test_a.py::test_same_twice\n"
            "PASSED tests/test_a.py::test_same_twice\n"
        )
        self.assertEqual(
            hr.parse("pytest-dev/pytest", output),
            {
                "tests/test_a.py::test_dup": "ambiguous",
                "tests/test_a.py::test_same_twice": "ambiguous",
            },
        )

    def test_django_duplicate_result_is_ambiguous(self):
        output = (
            "test_dup (app.tests.Case) ... ok\ntest_dup (app.tests.Case) ... FAIL\n"
        )
        self.assertEqual(
            hr.parse("django/django", output),
            {"test_dup (app.tests.Case)": "ambiguous"},
        )

    def test_negative_lines_are_ignored(self):
        self.assertEqual(
            hr.parse("pytest-dev/pytest", "PASSED_PREFIX tests/test_a.py::test_x\n"), {}
        )
        self.assertEqual(hr.parse("sympy/sympy", "test_foo failed\n"), {})
        self.assertEqual(
            hr.parse("django/django", "FAIL: test_foo (app.tests.Case)\n"), {}
        )

    def test_unsupported_repo_raises(self):
        with self.assertRaises(ValueError):
            hr.parse("pylint-dev/pylint", "")


if __name__ == "__main__":
    unittest.main()
