"""Offline unit tests for benchmarks/harness/swebench_bench.py."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

import swebench_bench as sb


class TestSweBenchHelpers(unittest.TestCase):
    def test_image_for_instance(self):
        self.assertEqual(
            sb.image_for_instance("django__django-16263"),
            "docker.io/swebench/sweb.eval.arm64.django_1776_django-16263:latest",
        )
        self.assertEqual(
            sb.image_for_instance("PyTest-Dev__PyTest-5787", arch="x86_64"),
            "docker.io/swebench/sweb.eval.x86_64.pytest-dev_1776_pytest-5787:latest",
        )

    def test_build_test_command(self):
        self.assertEqual(
            sb.build_test_command("django/django", ["tests/aggregation/tests.py"]),
            "./tests/runtests.py --verbosity 2 --settings=test_sqlite --parallel 1 aggregation.tests",
        )
        self.assertEqual(
            sb.build_test_command(
                "sphinx-doc/sphinx",
                [
                    "tests/roots/test-ext-autodoc/target/properties.py",
                    "tests/test_domain_py.py",
                    "tests/test_ext_autodoc_autoproperty.py",
                ],
            ),
            "pytest -rA tests/test_domain_py.py tests/test_ext_autodoc_autoproperty.py",
        )
        self.assertIn(
            "bin/test -C --verbose sympy/core/tests/test_basic.py",
            sb.build_test_command("sympy/sympy", ["sympy/core/tests/test_basic.py"]),
        )

    def test_count_test_passes_django_sympy_pytest(self):
        django_out = (
            "test_a (agg.tests.T) ... ok\n"
            "test_b (agg.tests.T) ... FAIL\n"
            "test_c (agg.tests.T)\n"
            "Docstring here. ... ok\n"
        )
        n, miss = sb.count_test_passes(
            "django/django",
            django_out,
            ["test_a (agg.tests.T)", "test_b (agg.tests.T)", "test_c (agg.tests.T)"],
        )
        self.assertEqual(n, 2)
        self.assertEqual(miss, ["test_b (agg.tests.T)"])

        sympy_out = "test_equality ok\ntest_comparisons_with_unknown_type F\n"
        n, miss = sb.count_test_passes(
            "sympy/sympy",
            sympy_out,
            ["test_equality", "test_comparisons_with_unknown_type"],
        )
        self.assertEqual(n, 1)
        self.assertEqual(miss, ["test_comparisons_with_unknown_type"])

        pytest_out = (
            "PASSED tests/unittest_pyreverse_writer.py::test_get_annotation_annassign[a: int = 1-int]\n"
            "FAILED tests/unittest_pyreverse_writer.py::test_infer_node_1\n"
        )
        n, miss = sb.count_test_passes(
            "pylint-dev/pylint",
            pytest_out,
            [
                "tests/unittest_pyreverse_writer.py::test_get_annotation_annassign[a:",
                "tests/unittest_pyreverse_writer.py::test_infer_node_1",
            ],
        )
        self.assertEqual(n, 1)
        self.assertEqual(miss, ["tests/unittest_pyreverse_writer.py::test_infer_node_1"])

    def test_extract_model_patch_excludes_tests_and_flags_modification(self):
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            env = {"PATH": "/usr/bin:/bin:/opt/homebrew/bin", "HOME": str(wd)}
            subprocess.run(["git", "init", "-q"], cwd=wd, env=env, check=True)
            subprocess.run(["git", "config", "user.email", "t@local"], cwd=wd, env=env, check=True)
            subprocess.run(["git", "config", "user.name", "t"], cwd=wd, env=env, check=True)
            (wd / "pkg").mkdir()
            (wd / "tests").mkdir()
            (wd / "pkg/mod.py").write_text("x = 1\n")
            (wd / "tests/test_mod.py").write_text("assert True\n")
            subprocess.run(["git", "add", "-A"], cwd=wd, env=env, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=wd, env=env, check=True)

            (wd / "pkg/mod.py").write_text("x = 2\n")
            (wd / "pkg/new_helper.py").write_text("y = 3\n")
            (wd / "tests/test_mod.py").write_text("assert False\n")

            patch, changed, tests_mod = sb.extract_model_patch(wd, ["tests/test_mod.py"])
            self.assertTrue(tests_mod)
            self.assertIn("pkg/mod.py", changed)
            self.assertIn("pkg/new_helper.py", changed)
            self.assertIn("pkg/mod.py", patch)
            self.assertIn("pkg/new_helper.py", patch)
            self.assertNotIn("tests/test_mod.py", patch)

    def test_as_text_handles_bytes_str_none(self):
        self.assertEqual(sb._as_text(None), "")
        self.assertEqual(sb._as_text("abc"), "abc")
        self.assertEqual(sb._as_text(b"hello \xff"), "hello \ufffd")

    def test_resolve_tasks_and_schedule_deterministic(self):
        self.assertEqual(len(sb.resolve_tasks(["starter6"])), 6)
        self.assertEqual(len(sb.resolve_tasks(["clean8"])), 8)
        self.assertNotIn("pylint-dev__pylint-4551", sb.resolve_tasks(["clean8"]))
        self.assertEqual(len(sb.resolve_tasks(["all9"])), 9)
        s1 = sb.make_schedule(["t1", "t2"], ["pi-minimal", "freehand-compact-both"], 2, 42)
        s2 = sb.make_schedule(["t1", "t2"], ["pi-minimal", "freehand-compact-both"], 2, 42)
        self.assertEqual(s1, s2)
        self.assertEqual(len(s1), 8)


if __name__ == "__main__":
    unittest.main()
