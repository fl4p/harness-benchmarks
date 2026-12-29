import unittest

import salient_trim as st


def log(n, errors=()):
    return "".join(
        ("E       AssertionError: boom %d\n" % i) if i in errors else ("progress line %04d ok\n" % i)
        for i in range(n)
    )


class CompactTest(unittest.TestCase):
    def test_short_output_unchanged(self):
        body = log(10, {5})
        self.assertEqual(st.compact(body), (body, None))

    def test_middle_error_kept_with_line_number(self):
        body = log(2000, {1000})
        text, kept = st.compact(body)
        self.assertLessEqual(len(text), st.LIMIT + 400)
        self.assertIn("1001: E       AssertionError: boom 1000", text)
        self.assertIn(1000, kept)
        self.assertIn("1 of 1 error-like lines kept", text)
        self.assertTrue(text.startswith("progress line 0000 ok\n"))
        self.assertTrue(text.endswith("progress line 1999 ok\n"))

    def test_plain_drops_middle_error(self):
        body = log(2000, {1000})
        text, kept = st.compact(body, salient=0)
        self.assertNotIn("boom 1000", text)
        self.assertNotIn(1000, kept)

    def test_budget_caps_error_lines(self):
        body = log(3000, set(range(500, 2500, 2)))
        text, _ = st.compact(body)
        self.assertLessEqual(len(text), st.LIMIT + 600)
        self.assertRegex(text, r"\d+ of 1000 error-like lines kept")

    def test_single_huge_line(self):
        text, kept = st.compact("x" * 20000)
        self.assertLessEqual(len(text), st.LIMIT + 40)
        self.assertEqual(kept, set())

    def test_short_body_keeps_visible_first_line(self):
        text, kept = st.compact("Error: boom\n" + "x" * 20000 + "\n")
        self.assertTrue(text.startswith("Error: boom\n"))
        self.assertEqual(kept, {0})

    def test_long_lines_fall_back_to_characters(self):
        for body in (("y" * 5000 + "\n") * 10, "a\n" * 3000 + "z" * 30000):
            text, _ = st.compact(body)
            self.assertGreater(len(text), st.LIMIT - 100)
            self.assertTrue(text.endswith(body[-100:]))

    def test_dense_errors_stay_within_limit(self):
        for n, step in ((5000, 4), (200000, 7)):
            body = "".join(
                ("FAILED t%d\n" % i) if i % step == 0 else ("line %d\n" % i)
                for i in range(n)
            )
            self.assertLessEqual(len(st.compact(body)[0]), st.LIMIT)

    def test_bare_carriage_return_keeps_numbering(self):
        body = "".join("step %d\rdone %d\n" % (i, i) for i in range(3000))
        body = body.replace("step 1500\rdone 1500\n", "FAILED x\n")
        text, kept = st.compact(body)
        self.assertIn("1501: FAILED x", text)
        self.assertIn(1500, kept)


class KindTest(unittest.TestCase):
    def test_kinds(self):
        cases = {
            "sed -n '1,80p' django/db/models/query.py": "inspect",
            "cd /repo && grep -rn foo src | head -50": "inspect",
            "git show HEAD --stat": "inspect",
            "python -m pytest tests/test_x.py -x 2>&1 | tail -40": "run",
            "cd /repo && timeout 120 ./runtests.py queries": "run",
            "PYTHONPATH=. python3 -c 'print(1)'": "run",
            "git apply fix.patch": "run",
            "git --no-pager diff": "inspect",
            "git -C /repo log -5": "inspect",
            "for f in a.py b.py; do cat $f; done": "inspect",
            "find . -name '*.py' | xargs grep foo": "inspect",
            "timeout 5m cat x": "inspect",
            "cat f &>/dev/null": "inspect",
            "cat f 2>&1 >/dev/null": "inspect",
            "sed -i 's/a/b/' x.py": "run",
            "echo x > f.py": "run",
            "find . -name '*.py' -exec python {} \\;": "run",
            "cat <<'EOF' > f.py\nx\nEOF": "unknown",
            "echo 'unterminated": "unknown",
        }
        for command, kind in cases.items():
            self.assertEqual(st.command_kind(command), kind, command)


if __name__ == "__main__":
    unittest.main()
