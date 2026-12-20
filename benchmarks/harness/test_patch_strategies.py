from pathlib import Path
import tempfile
import unittest

import patch_strategies as study
import patch_strategies_score as score
import price


def sample():
    rows = []
    for i, job in enumerate(study.schedule(), 1):
        case, fixed = job["patch"].split("-")
        r = dict(
            order=i,
            status="done",
            model="astra",
            strategy=job["strategy"],
            rep=job["rep"],
            case=case,
            fixed=fixed,
            matches="",
            findings=0,
            wall_s=1,
            calls=2,
            inputs=100,
            cached=0,
            cache_write=0,
            output=5,
            answer_sha256="b" * 64,
            probe_calls=0,
            probe_ok=0,
            changed_calls=0,
        )
        r.update(price.price(r))
        rows.append(r)
    return rows


class StrategyTests(unittest.TestCase):
    def test_blind_prompts(self):
        for prompt in study.PROMPTS.values():
            self.assertIn("change.diff", prompt)
            self.assertIn("at most 12 Bash calls", prompt)
            for p in study.patch_cases.PATCHES:
                self.assertNotIn(p.before, prompt)
                self.assertNotIn(p.after, prompt)
                for target in p.targets:
                    self.assertNotIn(target, prompt)
        self.assertIn(".tmp/probe", study.PROMPTS["executable"])
        self.assertNotIn(".tmp/probe", study.PROMPTS["adversarial"])

    def test_coverage(self):
        rows = sample()
        for r in rows:
            if r["case"] == "recovery" and r["strategy"] == "executable":
                r.update(
                    matches="disjoint decimal" if r["fixed"] == "0" else "decimal",
                    findings=2,
                )
        stats = score.report(rows)
        self.assertEqual(len(stats["general"]["hits"]), 11)
        self.assertEqual(stats["executable"]["added"], ["disjoint"])
        self.assertEqual(
            stats["executable"]["extra"], [(1, "disjoint"), (2, "disjoint")]
        )
        self.assertEqual(
            stats["executable"]["alarms"], [(1, "decimal"), (2, "decimal")]
        )
        self.assertFalse(stats["adversarial"]["hits"])

    def test_broken_rows(self):
        rows = sample()
        for partial in (rows[:-1], rows[:24], [], rows[1:] + rows[-1:]):
            with self.assertRaises(ValueError):
                score.report(partial)
        for key, bad in [
            ("changed_calls", [1, 1000, -1]),
            ("probe_calls", [3, 9999, -1]),
            ("wall_s", [0, -1, float("inf"), float("nan")]),
            ("usd", ["0", "1e9"]),
            ("status", ["unverified", "timeout"]),
            ("calls", [0, -1]),
            ("model", ["luna"]),
        ]:
            for value in bad:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    score.report([dict(rows[0], **{key: value}), *rows[1:]])

    def test_calls_require_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "src").mkdir()
            (work / "src/a.py").write_text(
                "def f():\n    return 3\ndef g():\n    return 4\n"
            )
            (work / "change.diff").write_text(
                "diff --git src/a.py src/a.py\n@@ -1,4 +1,4 @@\n def f():\n-    return 2\n+    return 3\n def g():\n     return 4\n"
            )
            self.assertEqual(score.changed_functions(work), {"a.py:f"})
            for out, n in [
                ("PROBE_OK a.py:f\n[exit 0, 0.1s]", 1),
                ("PROBE_OK a.py:g\n[exit 0, 0.1s]", 0),
                ("PROBE_OK a.py:f\n[exit 1, 0.1s]", 0),
                ("[exit 0, 0.1s]", 0),
                ("PROBE_OK a.py:f", 0),
                ("", 0),
            ]:
                log = [
                    dict(type="tool_start", args=dict(command=".tmp/probe '...'")),
                    dict(type="tool_end", result=out),
                ]
                self.assertEqual(score.probe_stats(log, work)["changed_calls"], n)


if __name__ == "__main__":
    unittest.main()
