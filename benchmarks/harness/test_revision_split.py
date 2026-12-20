"""Offline checks for removing hidden tests from a public test module."""

import ast
import textwrap
import unittest

import revision_split


def source(text):
    return textwrap.dedent(text).lstrip("\n").encode()


def test_names(data):
    tree = ast.parse(data)
    return [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_")
    ]


class RevisionSplitTests(unittest.TestCase):
    def test_removes_hidden_functions_keeps_helpers_and_imports(self):
        raw = source(
            """
            import unittest
            from unittest import mock

            LIMIT = 3

            def helper(value):
                return value + 1

            @mock.patch("os.getcwd", return_value="/")
            def test_public():
                assert helper(LIMIT) == 4

            @unittest.skip("hidden")
            def test_hidden():
                result = [
                    helper(i)
                    for i in range(LIMIT)
                ]
                assert result
            """
        )
        result = revision_split.split(
            raw, public={"test_public"}, hidden={"test_hidden"}
        )
        self.assertIsInstance(result, bytes)
        self.assertEqual(test_names(result), ["test_public"])
        tree = ast.parse(result)
        self.assertIn("import unittest", result.decode())
        self.assertIn("from unittest import mock", result.decode())
        self.assertIn("def helper(value):", result.decode())
        self.assertIn("LIMIT = 3", result.decode())
        self.assertIn('@mock.patch("os.getcwd", return_value="/")', result.decode())
        self.assertNotIn("test_hidden", result.decode())
        self.assertNotIn('@unittest.skip("hidden")', result.decode())
        self.assertEqual(
            [n.name for n in tree.body if isinstance(n, ast.FunctionDef)],
            ["helper", "test_public"],
        )

    def test_removes_class_methods_and_keeps_fixtures(self):
        raw = source(
            """
            import unittest

            class TestExample(unittest.TestCase):
                value = 1

                @classmethod
                def setUpClass(cls):
                    cls.ready = True

                def setUp(self):
                    self.item = 2

                def helper(self):
                    return self.item

                def test_public(self):
                    self.assertEqual(self.helper(), 2)

                @unittest.skip("hidden")
                def test_hidden(self):
                    self.assertEqual(self.item, 3)
                    self.assertTrue(True)

                def tearDown(self):
                    self.item = None
            """
        )
        result = revision_split.split(
            raw, public={"test_public"}, hidden={"test_hidden"}
        )
        text = result.decode()
        self.assertEqual(test_names(result), ["test_public"])
        for kept in ("setUpClass", "setUp", "helper", "tearDown", "value = 1"):
            self.assertIn(kept, text)
        self.assertNotIn("test_hidden", text)
        self.assertNotIn('@unittest.skip("hidden")', text)
        compile(result, "public_test.py", "exec")

    def test_empty_class_remains_valid(self):
        raw = source(
            """
            import unittest

            @unittest.skipIf(False, "keep class decorator")
            class TestHidden(unittest.TestCase):
                @unittest.skip("hidden")
                def test_hidden(self):
                    self.assertTrue(True)

            def test_public():
                assert True
            """
        )
        result = revision_split.split(
            raw, public={"test_public"}, hidden={"test_hidden"}
        )
        text = result.decode()
        self.assertIn("class TestHidden(unittest.TestCase):", text)
        self.assertIn('@unittest.skipIf(False, "keep class decorator")', text)
        self.assertIn("pass", text)
        self.assertNotIn("test_hidden", text)
        compile(result, "public_test.py", "exec")
        self.assertEqual(test_names(result), ["test_public"])

    def test_async_hidden_test_removed(self):
        raw = source(
            """
            async def test_public():
                return 1

            @decorator
            async def test_hidden():
                return [
                    x
                    async for x in source()
                ]
            """
        )
        result = revision_split.split(
            raw, public={"test_public"}, hidden={"test_hidden"}
        )
        self.assertEqual(test_names(result), ["test_public"])
        self.assertNotIn(b"@decorator", result)
        self.assertNotIn(b"async for", result)
        compile(result, "public_test.py", "exec")

    def test_rejects_invalid_selections(self):
        raw = source(
            """
            def test_public():
                pass

            def test_hidden():
                pass
            """
        )
        with self.assertRaises(ValueError):
            revision_split.split(raw, set(), {"test_hidden"})
        with self.assertRaises(ValueError):
            revision_split.split(raw, {"test_public"}, set())
        with self.assertRaises(ValueError):
            revision_split.split(raw, {"test_public"}, {"test_public"})
        with self.assertRaises(ValueError):
            revision_split.split(raw, {"test_public", "test_missing"}, {"test_hidden"})
        with self.assertRaises(ValueError):
            revision_split.split(raw, {"test_public"}, {"test_hidden", "test_missing"})

    def test_rejects_duplicate_selected_definitions(self):
        duplicate_public = source(
            """
            def test_public():
                pass

            class TestDuplicates(unittest.TestCase):
                def test_public(self):
                    pass

                def test_hidden(self):
                    pass
            """
        )
        with self.assertRaises(ValueError):
            revision_split.split(
                duplicate_public, {"test_public"}, {"test_hidden"}
            )

        duplicate_hidden = source(
            """
            def test_public():
                pass

            def test_hidden():
                pass

            class TestMore(unittest.TestCase):
                def test_hidden(self):
                    pass
            """
        )
        with self.assertRaises(ValueError):
            revision_split.split(
                duplicate_hidden, {"test_public"}, {"test_hidden"}
            )

    def test_newline_style_preserved(self):
        raw = (
            b"def test_public():\r\n    pass\r\n\r\n"
            b"def test_hidden():\r\n    pass\r\n"
        )
        result = revision_split.split(
            raw, public={"test_public"}, hidden={"test_hidden"}
        )
        self.assertEqual(result, b"def test_public():\r\n    pass\r\n\r\n")


if __name__ == "__main__":
    unittest.main()
