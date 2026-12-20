"""Synthetic unit tests for the offline task-scope feature extractor."""

import unittest

try:
    from .preflight_features import FEATURE_NAMES, extract
except ImportError:  # unittest discovery adds benchmarks/harness to sys.path
    from preflight_features import FEATURE_NAMES, extract


class PreflightFeaturesTests(unittest.TestCase):
    def test_contract_order_types_and_empty_validation(self):
        features = extract("Fix the parser bug.")
        self.assertEqual(tuple(features), FEATURE_NAMES)
        self.assertEqual(
            list(features),
            [
                "words",
                "chars",
                "lines",
                "code_lines",
                "paths",
                "dirs",
                "symbols",
                "requirements",
                "error_lines",
                "explicit_tests",
                "broad_terms",
            ],
        )
        for value in features.values():
            self.assertIs(type(value), int)
            self.assertGreaterEqual(value, 0)
        for empty in ("", "   \n\t\n"):
            with self.assertRaises(ValueError):
                extract(empty)
        with self.assertRaises(TypeError):
            extract(None)  # type: ignore[arg-type]

    def test_short_prose(self):
        text = "Fix the parser bug."
        features = extract(text)
        self.assertEqual(features["words"], 4)
        self.assertEqual(features["chars"], len(text))
        self.assertEqual(features["lines"], 1)
        for key in (
            "code_lines",
            "paths",
            "dirs",
            "symbols",
            "requirements",
            "error_lines",
            "explicit_tests",
            "broad_terms",
        ):
            self.assertEqual(features[key], 0, key)

    def test_markdown_fences_indentation_and_requirements(self):
        text = "\n".join(
            [
                "# Plan",
                "- Add extract() helper",
                "1. Update parser",
                "```python",
                "def extract(text):",
                "    return text",
                "",
                "# comment inside fence",
                "```",
                "    indented_code = True",
            ]
        )
        features = extract(text)
        self.assertEqual(features["lines"], 10)
        self.assertEqual(features["code_lines"], 4)
        self.assertEqual(features["requirements"], 2)
        self.assertEqual(features["symbols"], 1)
        self.assertEqual(features["paths"], 0)
        self.assertEqual(features["dirs"], 0)
        self.assertEqual(features["error_lines"], 0)
        self.assertEqual(features["explicit_tests"], 0)
        self.assertEqual(features["broad_terms"], 0)

    def test_paths_dirs_duplicates_and_shell_paths(self):
        text = "\n".join(
            [
                "Update `src/pkg/parser.py`, ./src/pkg/parser.py, and tests/test_parser.py.",
                "Also check scripts/build.sh and src/pkg/parser.py again.",
                "Run `cd src/pkg && ./scripts/build.sh`.",
                "Directories: `src/pkg/`, `./scripts/`, and `src/pkg`.",
            ]
        )
        features = extract(text)
        self.assertEqual(features["lines"], 4)
        self.assertEqual(features["paths"], 3)
        self.assertEqual(features["dirs"], 3)
        self.assertEqual(features["explicit_tests"], 1)
        self.assertEqual(features["symbols"], 0)
        self.assertEqual(features["requirements"], 0)
        self.assertEqual(features["error_lines"], 0)
        self.assertEqual(features["broad_terms"], 0)

    def test_symbols_from_snippets_dotted_names_and_calls(self):
        text = "\n".join(
            [
                'Use `extract` and call os.path.join("a", "b").',
                "```python",
                "class Parser:",
                "    def parse_items(self, value):",
                "        return helper.run(value)",
                "```",
                "Also use `Parser.parse_items()` and `pkg.mod.func(x)`.",
            ]
        )
        features = extract(text)
        self.assertEqual(features["paths"], 0)
        self.assertEqual(features["dirs"], 0)
        self.assertEqual(features["code_lines"], 3)
        self.assertEqual(features["symbols"], 7)
        self.assertEqual(features["explicit_tests"], 0)
        self.assertEqual(features["broad_terms"], 0)

    def test_traceback_and_error_lines(self):
        text = "\n".join(
            [
                "Traceback (most recent call last):",
                '  File "src/demo.py", line 12, in run',
                "    value = parse(data)",
                "ValueError: bad input",
                "FAILED tests/test_demo.py",
            ]
        )
        features = extract(text)
        self.assertEqual(features["lines"], 5)
        self.assertEqual(features["code_lines"], 1)
        self.assertEqual(features["paths"], 2)
        self.assertEqual(features["dirs"], 2)
        self.assertEqual(features["symbols"], 1)
        self.assertEqual(features["error_lines"], 4)
        self.assertEqual(features["explicit_tests"], 1)
        self.assertEqual(features["requirements"], 0)
        self.assertEqual(features["broad_terms"], 0)

    def test_explicit_test_names_and_path_deduplicate(self):
        text = (
            "Update tests/test_parser.py and add test_parse_value, "
            "test_parse_empty, and test_parse_value again."
        )
        features = extract(text)
        self.assertEqual(features["paths"], 1)
        self.assertEqual(features["dirs"], 1)
        self.assertEqual(features["explicit_tests"], 3)
        self.assertEqual(features["symbols"], 0)

    def test_broad_terms_count_explicit_phrases(self):
        text = (
            "Keep backwards compatibility, support both old and new APIs, "
            "and update all files across the repository."
        )
        self.assertEqual(extract(text)["broad_terms"], 4)
        self.assertEqual(extract("Keep backward-compatible behavior.")["broad_terms"], 1)


if __name__ == "__main__":
    unittest.main()
