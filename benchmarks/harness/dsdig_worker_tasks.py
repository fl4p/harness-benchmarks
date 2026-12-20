"""Six real dsdig Codex worker delegations adapted as workspace edit+test tasks.

Each task contains:
  - module: target Python filename in the worktree
  - origin: source location in the dsdig Codex rollout
  - prompt: real dsdig task specification (adapted from --no-tools stdout to workspace edit+test)
  - starter: initial incomplete module in the worktree
  - test_public: visible stdlib unittest file in the worktree
  - test_hidden: held-out stdlib unittest file used only by the independent grader
  - reference: known-good reference implementation used only for offline calibration
"""

from __future__ import annotations

TASKS: dict[str, dict[str, str]] = {
    "role_score": {
        "module": "role_score.py",
        "origin": "out/registered-dec17/roles.txt (Codex rollout L93706)",
        "prompt": (
            "Implement role_score.py with one function score(records, tolerance=0.01) using only the Python stdlib. "
            "Project guidance: unverified research estimates only, reject malformed or ambiguous evidence, no physical conversions, no IO. "
            "Input: nonempty list of dicts with exact keys {'id', 'truth', 'predicted'} where id is a nonempty unique str and truth/predicted are lists. "
            "Entries in each list are 4-item tuples or lists of (temperature: int Celsius in [-150, 350], role: 'typical' or 'maximum', width_percent: int in {25, 50, 75}, height: float or int in [0, 1] from bottom). "
            "Reject bools, NaN/inf, duplicate ids, or duplicate (temp, role, width) keys per list. Allow individually empty lists, but reject zero total truth across records. "
            "Require finite 0 < tolerance < 0.1 (no bools). Full outer join per chart on (temp, role, width). "
            "Return a dict with integer counts: charts, positions (truth), emitted, matched, missing, extras, within (abs err <= tolerance), large (abs err > 0.10), "
            "other_role (large errors where the opposite role at the same temp and width exists in truth and is within tolerance of prediction), "
            "complete (charts with nonempty truth, exact same keys as predicted, and all within tolerance); maximum (max abs error on matched, None if none); "
            "per_chart (list of dicts preserving input order with id and the same per-chart fields except charts and per_chart). "
            "Run `python3 -m unittest test_public.py` to verify your implementation."
        ),
        "starter": (
            '"""Chart role scoring module."""\n\n\n'
            "def score(records, tolerance=0.01):\n"
            "    raise NotImplementedError\n"
        ),
        "test_public": """import unittest
from role_score import score


class PublicRoleScoreTests(unittest.TestCase):
    def test_exact_and_other_role_swap(self):
        recs = [
            {
                "id": "c1",
                "truth": [(25, "typical", 25, 0.2), (25, "maximum", 25, 0.5)],
                "predicted": [(25, "typical", 25, 0.205), (25, "maximum", 25, 0.5)],
            },
            {
                "id": "c2",
                "truth": [(25, "typical", 50, 0.2), (25, "maximum", 50, 0.6)],
                "predicted": [(25, "typical", 50, 0.602)],
            },
        ]
        res = score(recs, tolerance=0.01)
        self.assertEqual(res["charts"], 2)
        self.assertEqual(res["positions"], 4)
        self.assertEqual(res["emitted"], 3)
        self.assertEqual(res["matched"], 3)
        self.assertEqual(res["missing"], 1)
        self.assertEqual(res["extras"], 0)
        self.assertEqual(res["within"], 2)
        self.assertEqual(res["large"], 1)
        self.assertEqual(res["other_role"], 1)
        self.assertEqual(res["complete"], 1)
        self.assertAlmostEqual(res["maximum"], 0.402, places=6)
        self.assertEqual([c["id"] for c in res["per_chart"]], ["c1", "c2"])

    def test_rejects_empty_and_bool(self):
        with self.assertRaises(Exception):
            score([])
        with self.assertRaises(Exception):
            score([{"id": "c1", "truth": [(True, "typical", 25, 0.5)], "predicted": []}])


if __name__ == "__main__":
    unittest.main()
""",
        "test_hidden": """import math
import unittest
from role_score import score


class HiddenRoleScoreTests(unittest.TestCase):
    def test_empty_chart_allowed_when_total_truth_nonzero(self):
        recs = [
            {"id": "a", "truth": [], "predicted": [(25, "typical", 25, 0.5)]},
            {"id": "b", "truth": [(25, "typical", 25, 0.5)], "predicted": []},
        ]
        res = score(recs)
        self.assertEqual(res["charts"], 2)
        self.assertEqual(res["positions"], 1)
        self.assertEqual(res["emitted"], 1)
        self.assertEqual(res["matched"], 0)
        self.assertEqual(res["missing"], 1)
        self.assertEqual(res["extras"], 1)
        self.assertIsNone(res["maximum"])
        self.assertEqual(res["complete"], 0)
        self.assertEqual(int(res["per_chart"][0]["complete"]), 0)

    def test_complete_rejects_extras(self):
        recs = [
            {
                "id": "x",
                "truth": [(125, "maximum", 75, 0.8)],
                "predicted": [(125, "maximum", 75, 0.8), (125, "typical", 75, 0.4)],
            }
        ]
        res = score(recs)
        self.assertEqual(res["within"], 1)
        self.assertEqual(res["extras"], 1)
        self.assertEqual(res["complete"], 0)

    def test_boundary_tolerance_and_large(self):
        recs = [
            {
                "id": "t1",
                "truth": [(-150, "typical", 25, 0.0), (350, "maximum", 75, 1.0)],
                "predicted": [(-150, "typical", 25, 0.01), (350, "maximum", 75, 0.9)],
            }
        ]
        res = score(recs, tolerance=0.01)
        self.assertEqual(res["within"], 1)
        self.assertEqual(res["large"], 0)  # 0.10 is not > 0.10
        self.assertEqual(res["other_role"], 0)

    def test_other_role_requires_large_error_and_opposite_truth(self):
        recs = [
            {
                "id": "o1",
                "truth": [(25, "typical", 50, 0.5), (25, "maximum", 50, 0.55)],
                "predicted": [(25, "typical", 50, 0.55), (25, "maximum", 50, 0.55)],
            }
        ]
        res = score(recs, tolerance=0.01)
        # Error is 0.05 (not > 0.10), so NOT counted in large or other_role.
        self.assertEqual(res["large"], 0)
        self.assertEqual(res["other_role"], 0)

    def test_strict_validation(self):
        valid = [{"id": "c1", "truth": [(25, "typical", 25, 0.5)], "predicted": []}]
        bad_calls = [
            ([], 0.01),
            ([{"id": "c1", "truth": [], "predicted": []}], 0.01),
            (valid, 0.0),
            (valid, 0.1),
            (valid, float("nan")),
            (valid, True),
            ([{"id": "", "truth": [(25, "typical", 25, 0.5)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "typical", 25, 0.5)], "predicted": []},
              {"id": "c1", "truth": [(25, "typical", 50, 0.5)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "typical", 25, 0.5), (25, "typical", 25, 0.6)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25.0, "typical", 25, 0.5)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(351, "typical", 25, 0.5)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(-151, "typical", 25, 0.5)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "min", 25, 0.5)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "typical", 30, 0.5)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "typical", True, 0.5)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "typical", 25, True)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "typical", 25, float("nan"))], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "typical", 25, 1.01)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "typical", 25, -0.01)], "predicted": []}], 0.01),
            ([{"id": "c1", "truth": [(25, "typical", 25, 0.5)], "predicted": [], "extra": 1}], 0.01),
        ]
        for args in bad_calls:
            with self.assertRaises(Exception, msg=f"Should reject {args}"):
                score(*args)


if __name__ == "__main__":
    unittest.main()
""",
        "reference": """import math


def score(records, tolerance=0.01):
    if not isinstance(records, list) or not records:
        raise ValueError("records must be a nonempty list")
    if (
        isinstance(tolerance, bool)
        or not isinstance(tolerance, (int, float))
        or not math.isfinite(tolerance)
        or not (0 < tolerance < 0.1)
    ):
        raise ValueError("invalid tolerance")
    seen_ids = set()
    charts = []
    total_truth = 0
    for rec in records:
        if not isinstance(rec, dict) or set(rec.keys()) != {"id", "truth", "predicted"}:
            raise ValueError("invalid record")
        cid = rec["id"]
        if not isinstance(cid, str) or not cid or cid in seen_ids:
            raise ValueError("invalid id")
        seen_ids.add(cid)
        truth, predicted = rec["truth"], rec["predicted"]
        if not isinstance(truth, list) or not isinstance(predicted, list):
            raise ValueError("truth/predicted must be lists")
        tmap, pmap = {}, {}
        for target, entries in ((tmap, truth), (pmap, predicted)):
            for entry in entries:
                if not isinstance(entry, (tuple, list)) or len(entry) != 4:
                    raise ValueError("invalid entry")
                temp, role, width, height = entry
                if isinstance(temp, bool) or not isinstance(temp, int) or not (-150 <= temp <= 350):
                    raise ValueError("invalid temp")
                if not isinstance(role, str) or role not in ("typical", "maximum"):
                    raise ValueError("invalid role")
                if isinstance(width, bool) or not isinstance(width, int) or width not in (25, 50, 75):
                    raise ValueError("invalid width")
                if (
                    isinstance(height, bool)
                    or not isinstance(height, (int, float))
                    or not math.isfinite(height)
                    or not (0 <= height <= 1)
                ):
                    raise ValueError("invalid height")
                key = (temp, role, width)
                if key in target:
                    raise ValueError("duplicate key")
                target[key] = float(height)
        total_truth += len(tmap)
        charts.append((cid, tmap, pmap))
    if total_truth == 0:
        raise ValueError("zero total truth")
    res = {
        "charts": len(charts),
        "positions": 0,
        "emitted": 0,
        "matched": 0,
        "missing": 0,
        "extras": 0,
        "within": 0,
        "large": 0,
        "other_role": 0,
        "complete": 0,
        "maximum": None,
        "per_chart": [],
    }
    for cid, tmap, pmap in charts:
        positions, emitted = len(tmap), len(pmap)
        matched = missing = within = large = other_role = 0
        maximum = None
        for key, th in tmap.items():
            if key in pmap:
                matched += 1
                ph = pmap[key]
                err = abs(ph - th)
                if err <= tolerance:
                    within += 1
                if err > 0.10:
                    large += 1
                    opp = (key[0], "maximum" if key[1] == "typical" else "typical", key[2])
                    if opp in tmap and abs(ph - tmap[opp]) <= tolerance:
                        other_role += 1
                if maximum is None or err > maximum:
                    maximum = err
            else:
                missing += 1
        extras = sum(1 for k in pmap if k not in tmap)
        complete = 1 if (positions > 0 and extras == 0 and matched == positions and within == positions) else 0
        res["per_chart"].append(
            {
                "id": cid,
                "positions": positions,
                "emitted": emitted,
                "matched": matched,
                "missing": missing,
                "extras": extras,
                "within": within,
                "large": large,
                "other_role": other_role,
                "complete": complete,
                "maximum": maximum,
            }
        )
        res["positions"] += positions
        res["emitted"] += emitted
        res["matched"] += matched
        res["missing"] += missing
        res["extras"] += extras
        res["within"] += within
        res["large"] += large
        res["other_role"] += other_role
        res["complete"] += complete
        if maximum is not None and (res["maximum"] is None or maximum > res["maximum"]):
            res["maximum"] = maximum
    return res
""",
    },
    "span_eval": {
        "module": "span_eval.py",
        "origin": "out/registered-dec17/span.txt (Codex rollout L93706)",
        "prompt": (
            "Implement span_eval.py with function evaluate(rows) using only the Python stdlib (no IO, no dependencies). "
            "rows is a nonempty list of dicts with exact keys {'id', 'outer', 'ticks', 'estimate'}. "
            "id is a nonempty unique str. outer and ticks are 4-number pixel rectangles [left, top, right, bottom] in common image coordinates with strictly positive width and height. "
            "ticks is the true span between extreme labeled ticks and must lie inside outer within 0.1 pixel (renderer rounding). "
            "estimate is a predicted ticks rectangle in image coordinates (strictly positive width/height, allowed to exceed outer) or None for unavailable. "
            "Reject malformed rows, nonfinite numbers, bools, or numeric overflow. "
            "For both 'outer' baseline and 'estimate', compare each edge against ticks divided by the corresponding outer width or height; max over the 4 edges is the chart error. "
            "Return a nested dict keyed by 'all', 'extended', and 'flush' subsets, where 'extended' = charts with outer error > 0.02 and 'flush' = remainder. "
            "Each subset maps 'outer' and 'estimate' to {'n', 'available', 'within' (<= 0.01), 'large' (> 0.10), 'worst' (fraction or None), 'mean' (fraction or None)} over available entries. "
            "None estimates count in n but never in available/within/large/worst/mean. "
            "Run `python3 -m unittest test_public.py` to verify your implementation."
        ),
        "starter": (
            '"""Chart tick-span evaluator."""\n\n\n'
            "def evaluate(rows):\n"
            "    raise NotImplementedError\n"
        ),
        "test_public": """import unittest
from span_eval import evaluate


class PublicSpanEvalTests(unittest.TestCase):
    def test_subsets_and_none_estimate(self):
        rows = [
            {
                "id": "flush1",
                "outer": [0, 0, 100, 100],
                "ticks": [1, 0, 99, 100],  # outer err = 0.01 <= 0.02 -> flush
                "estimate": [1.5, 0, 99, 100],  # err = 0.005 <= 0.01 -> within
            },
            {
                "id": "ext1",
                "outer": [0, 0, 100, 100],
                "ticks": [5, 0, 95, 100],  # outer err = 0.05 > 0.02 -> extended
                "estimate": None,
            },
        ]
        res = evaluate(rows)
        self.assertEqual(res["all"]["outer"]["n"], 2)
        self.assertEqual(res["all"]["estimate"]["n"], 2)
        self.assertEqual(res["all"]["estimate"]["available"], 1)
        self.assertEqual(res["all"]["estimate"]["within"], 1)
        self.assertEqual(res["extended"]["outer"]["n"], 1)
        self.assertEqual(res["extended"]["estimate"]["available"], 0)
        self.assertIsNone(res["extended"]["estimate"]["worst"])
        self.assertIsNone(res["extended"]["estimate"]["mean"])
        self.assertEqual(res["flush"]["outer"]["n"], 1)
        self.assertAlmostEqual(res["flush"]["estimate"]["mean"], 0.005, places=6)

    def test_rejects_ticks_outside_outer(self):
        with self.assertRaises(Exception):
            evaluate([{"id": "bad", "outer": [10, 10, 100, 100], "ticks": [9.5, 10, 100, 100], "estimate": None}])


if __name__ == "__main__":
    unittest.main()
""",
        "test_hidden": """import unittest
from span_eval import evaluate


class HiddenSpanEvalTests(unittest.TestCase):
    def test_rounding_tolerance_and_estimate_exceeding_outer(self):
        rows = [
            {
                "id": "r1",
                "outer": [10, 20, 110, 220],  # w=100, h=200
                "ticks": [9.95, 19.95, 110.05, 220.05],  # within 0.1px rounding
                "estimate": [0, 20, 110, 220],  # exceeds outer, err = 9.95/100 = 0.0995 (not > 0.10)
            },
            {
                "id": "r2",
                "outer": [0, 0, 200, 100],  # w=200, h=100
                "ticks": [0, 5, 200, 95],  # outer err = 5/100 = 0.05 -> extended
                "estimate": [0, 20, 200, 95],  # err = 15/100 = 0.15 -> large
            },
        ]
        res = evaluate(rows)
        self.assertEqual(res["flush"]["outer"]["n"], 1)
        self.assertEqual(res["flush"]["estimate"]["large"], 0)
        self.assertEqual(res["extended"]["estimate"]["large"], 1)
        self.assertAlmostEqual(res["all"]["estimate"]["worst"], 0.15, places=6)
        self.assertAlmostEqual(res["all"]["estimate"]["mean"], (0.0995 + 0.15) / 2, places=6)

    def test_exact_boundary_2pct_is_flush(self):
        rows = [
            {
                "id": "b2",
                "outer": [0, 0, 100, 100],
                "ticks": [2, 0, 100, 100],  # err == 0.02 -> flush (not > 2%)
                "estimate": [1, 0, 100, 100],  # err == 0.01 -> within
            }
        ]
        res = evaluate(rows)
        self.assertEqual(res["extended"]["outer"]["n"], 0)
        self.assertEqual(res["flush"]["outer"]["n"], 1)
        self.assertEqual(res["flush"]["estimate"]["within"], 1)

    def test_strict_validation(self):
        bad = [
            [],
            [{"id": "", "outer": [0, 0, 10, 10], "ticks": [0, 0, 10, 10], "estimate": None}],
            [{"id": "a", "outer": [0, 0, 10, 10], "ticks": [0, 0, 10, 10], "estimate": None},
             {"id": "a", "outer": [0, 0, 10, 10], "ticks": [0, 0, 10, 10], "estimate": None}],
            [{"id": "a", "outer": [10, 0, 10, 10], "ticks": [10, 0, 10, 10], "estimate": None}],
            [{"id": "a", "outer": [0, 0, 10, 10], "ticks": [0, 0, 10, 10], "estimate": [5, 5, 5, 10]}],
            [{"id": "a", "outer": [True, 0, 10, 10], "ticks": [1, 0, 10, 10], "estimate": None}],
            [{"id": "a", "outer": [0, 0, float("inf"), 10], "ticks": [0, 0, 10, 10], "estimate": None}],
            [{"id": "a", "outer": [0, 0, 10**400, 10], "ticks": [0, 0, 10, 10], "estimate": None}],
            [{"id": "a", "outer": [0, 0, 10, 10], "ticks": [0, 0, 10, 10], "estimate": None, "extra": 1}],
        ]
        for rows in bad:
            with self.assertRaises(Exception, msg=f"Should reject {rows}"):
                evaluate(rows)


if __name__ == "__main__":
    unittest.main()
""",
        "reference": """import math

_REQUIRED = {"id", "outer", "ticks", "estimate"}


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError("invalid number")
    try:
        x = float(v)
    except (OverflowError, ValueError):
        raise ValueError("overflow")
    if not math.isfinite(x):
        raise ValueError("nonfinite")
    return x


def _rect(v):
    if not isinstance(v, (list, tuple)) or len(v) != 4:
        raise ValueError("malformed rect")
    p = [_num(x) for x in v]
    w, h = p[2] - p[0], p[3] - p[1]
    if not (math.isfinite(w) and math.isfinite(h) and w > 0.0 and h > 0.0):
        raise ValueError("invalid dims")
    return tuple(p), w, h


def _err(rect, ticks, ow, oh):
    vals = [
        abs(rect[0] - ticks[0]) / ow,
        abs(rect[1] - ticks[1]) / oh,
        abs(rect[2] - ticks[2]) / ow,
        abs(rect[3] - ticks[3]) / oh,
    ]
    if not all(math.isfinite(v) for v in vals):
        raise ValueError("overflow")
    return max(vals)


def _stats(vals):
    avail = [v for v in vals if v is not None]
    return {
        "n": len(vals),
        "available": len(avail),
        "within": sum(1 for v in avail if v <= 0.01),
        "large": sum(1 for v in avail if v > 0.10),
        "worst": max(avail) if avail else None,
        "mean": (sum(avail) / len(avail)) if avail else None,
    }


def evaluate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty rows")
    seen = set()
    recs = []
    for row in rows:
        if not isinstance(row, dict) or set(row.keys()) != _REQUIRED:
            raise ValueError("bad row")
        rid = row["id"]
        if not isinstance(rid, str) or not rid or rid in seen:
            raise ValueError("bad id")
        seen.add(rid)
        outer, ow, oh = _rect(row["outer"])
        ticks, _, _ = _rect(row["ticks"])
        if not (
            ticks[0] >= outer[0] - 0.1
            and ticks[1] >= outer[1] - 0.1
            and ticks[2] <= outer[2] + 0.1
            and ticks[3] <= outer[3] + 0.1
        ):
            raise ValueError("ticks outside outer")
        oerr = _err(outer, ticks, ow, oh)
        eerr = None if row["estimate"] is None else _err(_rect(row["estimate"])[0], ticks, ow, oh)
        recs.append((oerr, eerr))
    subsets = {
        "all": recs,
        "extended": [r for r in recs if r[0] > 0.02],
        "flush": [r for r in recs if r[0] <= 0.02],
    }
    return {
        k: {"outer": _stats([r[0] for r in v]), "estimate": _stats([r[1] for r in v])}
        for k, v in subsets.items()
    }
""",
    },
    "risk_features": {
        "module": "risk_features.py",
        "origin": "out/registered-dec17/rank_worker.txt (Codex rollout L96154)",
        "prompt": (
            "Implement risk_features.py with function features(q, a, z, c, group) using only the Python stdlib (no IO, no dependencies). "
            "Project guidance: normalized unverified chart locations, no physical conversions. "
            "q is a dict with width_percent in (25, 50, 75), trace (str), height_fraction (finite float/int in [0, 1]) representing emitted height. "
            "a, z, c are three independent geometry predictions for this point; each dict has y, peak, mad, support (all finite in [0, 1]) and inverse (either None or finite in [0, 1]). "
            "group is a nonempty list of all emitted q dicts for the same chart, including q. "
            "Return a fixed-length list of <= 40 finite Python floats to detect severe errors without source identity, truth, or leakage. "
            "Include cross-model agreement with emitted q, log-scaled distance to inverse and other models, confidence and dispersion, proximity to another trace at the same width, "
            "monotonicity on the same trace (expect increasing y with x, not a hard rule), and edge proximity. "
            "Validate arguments strictly (reject bools, NaN/inf, out-of-range values, missing keys, duplicate (trace, width_percent) keys in group, or q not present in group). "
            "Output must be completely deterministic regardless of group ordering. "
            "Run `python3 -m unittest test_public.py` to verify your implementation."
        ),
        "starter": (
            '"""Compact ML risk features for chart reading predictions."""\n\n\n'
            "def features(q, a, z, c, group):\n"
            "    raise NotImplementedError\n"
        ),
        "test_public": """import math
import unittest
from risk_features import features


class PublicRiskFeaturesTests(unittest.TestCase):
    def test_contract_and_order_invariance(self):
        q1 = {"width_percent": 25, "trace": "Tj=25C", "height_fraction": 0.30}
        q2 = {"width_percent": 50, "trace": "Tj=25C", "height_fraction": 0.55}
        q3 = {"width_percent": 25, "trace": "Tj=150C", "height_fraction": 0.40}
        a = {"y": 0.31, "peak": 0.9, "mad": 0.02, "support": 0.85, "inverse": 0.30}
        z = {"y": 0.29, "peak": 0.88, "mad": 0.03, "support": 0.80, "inverse": None}
        c = {"y": 0.30, "peak": 0.92, "mad": 0.01, "support": 0.90, "inverse": 0.31}
        f1 = features(q1, a, z, c, [q1, q2, q3])
        f2 = features(q1, a, z, c, [q3, q2, q1])
        self.assertIsInstance(f1, list)
        self.assertTrue(1 <= len(f1) <= 40)
        self.assertTrue(all(isinstance(v, float) and math.isfinite(v) for v in f1))
        self.assertEqual(f1, f2)

    def test_rejects_missing_q_or_duplicate_group(self):
        q1 = {"width_percent": 25, "trace": "t", "height_fraction": 0.3}
        q2 = {"width_percent": 50, "trace": "t", "height_fraction": 0.5}
        m = {"y": 0.3, "peak": 0.9, "mad": 0.01, "support": 0.9, "inverse": None}
        with self.assertRaises(Exception):
            features(q1, m, m, m, [q2])
        with self.assertRaises(Exception):
            features(q1, m, m, m, [q1, {"width_percent": 25, "trace": "t", "height_fraction": 0.4}])


if __name__ == "__main__":
    unittest.main()
""",
        "test_hidden": """import itertools
import math
import unittest
from risk_features import features


class HiddenRiskFeaturesTests(unittest.TestCase):
    def _base(self):
        q1 = {"width_percent": 25, "trace": "A", "height_fraction": 0.20}
        q2 = {"width_percent": 50, "trace": "A", "height_fraction": 0.50}
        q3 = {"width_percent": 75, "trace": "A", "height_fraction": 0.80}
        q4 = {"width_percent": 50, "trace": "B", "height_fraction": 0.55}
        m1 = {"y": 0.50, "peak": 0.95, "mad": 0.01, "support": 0.90, "inverse": 0.50}
        m2 = {"y": 0.51, "peak": 0.92, "mad": 0.02, "support": 0.88, "inverse": 0.51}
        m3 = {"y": 0.49, "peak": 0.90, "mad": 0.02, "support": 0.85, "inverse": None}
        return q1, q2, q3, q4, m1, m2, m3

    def test_fixed_length_and_all_permutations(self):
        q1, q2, q3, q4, m1, m2, m3 = self._base()
        ref = features(q2, m1, m2, m3, [q1, q2, q3, q4])
        for perm in itertools.permutations([q1, q2, q3, q4]):
            self.assertEqual(features(q2, m1, m2, m3, list(perm)), ref)
        # Single-element group with all inverse=None must keep exact same vector length
        m_none = {"y": 0.5, "peak": 0.5, "mad": 0.1, "support": 0.0, "inverse": None}
        single = features(q2, m_none, m_none, m_none, [q2])
        self.assertEqual(len(single), len(ref))
        self.assertTrue(all(isinstance(v, float) and math.isfinite(v) for v in single))

    def test_signal_sensitivity(self):
        q1, q2, q3, q4, m1, m2, m3 = self._base()
        base = features(q2, m1, m2, m3, [q1, q2, q3, q4])
        # Disagreement with emitted q changes features
        m_bad = dict(m1, y=0.95)
        self.assertNotEqual(base, features(q2, m_bad, m2, m3, [q1, q2, q3, q4]))
        # Inverse discrepancy changes features
        m_inv = dict(m1, inverse=0.95)
        self.assertNotEqual(base, features(q2, m_inv, m2, m3, [q1, q2, q3, q4]))
        # Monotonicity violation changes features
        q3_drop = {"width_percent": 75, "trace": "A", "height_fraction": 0.10}
        self.assertNotEqual(base, features(q2, m1, m2, m3, [q1, q2, q3_drop, q4]))
        # Nearby other trace changes features
        q4_far = {"width_percent": 50, "trace": "B", "height_fraction": 0.99}
        self.assertNotEqual(base, features(q2, m1, m2, m3, [q1, q2, q3, q4_far]))

    def test_strict_validation(self):
        q1, q2, _, _, m1, m2, m3 = self._base()
        bad_cases = [
            (dict(q1, width_percent=30), m1, m2, m3, [dict(q1, width_percent=30)]),
            (dict(q1, width_percent=True), m1, m2, m3, [dict(q1, width_percent=True)]),
            (dict(q1, height_fraction=1.1), m1, m2, m3, [dict(q1, height_fraction=1.1)]),
            (dict(q1, height_fraction=float("nan")), m1, m2, m3, [dict(q1, height_fraction=float("nan"))]),
            (dict(q1, height_fraction=True), m1, m2, m3, [dict(q1, height_fraction=True)]),
            (q1, dict(m1, y=-0.1), m2, m3, [q1]),
            (q1, dict(m1, inverse=1.5), m2, m3, [q1]),
            (q1, dict(m1, support=False), m2, m3, [q1]),
            (q1, m1, m2, m3, []),
            (q1, m1, m2, m3, [q2]),
        ]
        for args in bad_cases:
            with self.assertRaises(Exception, msg=f"Should reject {args}"):
                features(*args)


if __name__ == "__main__":
    unittest.main()
""",
        "reference": """import math


def _n(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        raise ValueError("bad number")
    return float(v)


def _u(v):
    x = _n(v)
    if not (0.0 <= x <= 1.0):
        raise ValueError("out of unit interval")
    return x


def _q(d):
    if not isinstance(d, dict):
        raise ValueError("bad q")
    w = _n(d["width_percent"])
    t = d["trace"]
    h = _u(d["height_fraction"])
    if w not in (25.0, 50.0, 75.0) or not isinstance(t, str):
        raise ValueError("bad q fields")
    return w, t, h


def _m(d):
    if not isinstance(d, dict):
        raise ValueError("bad model")
    y, p, md, s = _u(d["y"]), _u(d["peak"]), _u(d["mad"]), _u(d["support"])
    iv = None if d["inverse"] is None else _u(d["inverse"])
    return y, p, md, s, iv


def features(q, a, z, c, group):
    qw, qt, qh = _q(q)
    ms = [_m(a), _m(z), _m(c)]
    if not isinstance(group, list) or not group:
        raise ValueError("bad group")
    g, seen = [], set()
    for it in group:
        w, t, h = _q(it)
        if (w, t) in seen:
            raise ValueError("duplicate key")
        seen.add((w, t))
        g.append((w, t, h))
    if (qw, qt, qh) not in g:
        raise ValueError("q not in group")
    g.sort()
    ys = [m[0] for m in ms]
    ps = [m[1] for m in ms]
    ds = [m[2] for m in ms]
    ss = [m[3] for m in ms]
    ivs = [m[4] for m in ms]
    dy = [abs(y - qh) for y in ys]
    lq = [math.log1p(d) for d in dy]
    pair = [math.log1p(abs(ys[i] - ys[j])) for i in range(3) for j in range(i + 1, 3)]
    sent = math.log1p(1.0)
    lix = [math.log1p(abs(v - qh)) for v in ivs if v is not None]
    sw = [h for w, t, h in g if w == qw and t != qt]
    nwd = min((abs(h - qh) for h in sw), default=1.0)
    left = [h for w, t, h in g if t == qt and w < qw]
    right = [h for w, t, h in g if t == qt and w > qw]
    lv = max(0.0, max(left) - qh) if left else 0.0
    rv = max(0.0, qh - min(right)) if right else 0.0
    edge = min(qh, 1.0 - qh)
    return [
        float(v)
        for v in (
            qw / 100.0,
            qh,
            sum(dy) / 3.0,
            max(dy),
            sum(lq) / 3.0,
            max(ys) - min(ys),
            sum(pair) / 3.0,
            len(lix) / 3.0,
            (sum(lix) / len(lix)) if lix else sent,
            max(lix) if lix else sent,
            sum(ss) / 3.0,
            min(ss),
            sum(ds) / 3.0,
            max(ds),
            sum(ps) / 3.0,
            min(ps),
            nwd,
            float(len(sw)),
            max(lv, rv),
            lv + rv,
            edge,
        )
    ]
""",
    },
    "expand": {
        "module": "expand.py",
        "origin": "out/trace-sign-dec16/expand.py (Codex rollout L90313)",
        "prompt": (
            "Implement expand.py with function propose(names, probs, detections, box) using only the Python stdlib (no IO). "
            "Goal: recover at most one missing temperature label from a chart. "
            "Inputs: names = sorted strictly increasing unique list of 1..4 finite native signed numbers in [-200, 300]; "
            "probs = list of 4 finite floats in [0, 1] for 1, 2, 3, 4 traces summing to 1 within 1e-5; "
            "detections = list of dicts with keys {'value', 'score', 'x', 'y', 'scale'} where value in [-200, 300], score in [0, 1], x,y >= 0 finite, scale > 0 finite glyph width; "
            "box = [x0, y0, x1, y1] finite nonnegative pixel region with x0 < x1 and y0 < y1. Reject booleans and malformed inputs by raising ValueError. "
            "Return list equal to names unless len(names) < 4, probs[len(names)] >= 0.95 (count predictor for len(names)+1), AND exact consensus holds. "
            "Consensus: consider in-box detections (x0 <= x <= x1 and y0 <= y <= y1) with score >= 0.97. Their values must be unique, include all existing names, and include exactly one new signed value. "
            "The new value may not be the opposite (-n) of any existing name, must have score >= 0.995, and must be strictly further than 2 * max(new.scale, d.scale) Euclidean distance from every other detection in detections. "
            "Reject if any other in-box detection (even with lower score) has the same magnitude abs(d.value) == abs(new.value). "
            "When accepted, return the sorted list of names + [new_value]. Never hard-code any temperature prior. "
            "Run `python3 -m unittest test_public.py` to verify your implementation."
        ),
        "starter": (
            '"""Missing-temperature label proposal."""\n\n\n'
            "def propose(names, probs, detections, box):\n"
            "    raise NotImplementedError\n"
        ),
        "test_public": """import unittest
from expand import propose


class PublicExpandTests(unittest.TestCase):
    def test_valid_expansion_and_low_prob_noop(self):
        probs = [0.0, 0.0, 0.98, 0.02]
        box = [0, 0, 300, 100]
        dets = [
            {"value": 10, "score": 1.0, "x": 10, "y": 10, "scale": 2},
            {"value": 20, "score": 1.0, "x": 100, "y": 10, "scale": 2},
            {"value": 30, "score": 0.999, "x": 200, "y": 10, "scale": 2},
        ]
        self.assertEqual(propose([10, 20], probs, dets, box), [10, 20, 30])
        self.assertEqual(propose([10, 20], [0.0, 0.0, 0.94, 0.06], dets, box), [10, 20])

    def test_rejects_malformed(self):
        probs = [0.0, 0.0, 1.0, 0.0]
        box = [0, 0, 100, 100]
        with self.assertRaises(Exception):
            propose([True], probs, [], box)
        with self.assertRaises(Exception):
            propose([20, 10], probs, [], box)


if __name__ == "__main__":
    unittest.main()
""",
        "test_hidden": """import unittest
from expand import propose


class HiddenExpandTests(unittest.TestCase):
    def setUp(self):
        self.P = [0.0, 0.0, 1.0, 0.0]
        self.B = [0, 0, 300, 100]
        self.D = [
            {"value": 10, "score": 1.0, "x": 10, "y": 10, "scale": 2},
            {"value": 20, "score": 1.0, "x": 100, "y": 10, "scale": 2},
            {"value": 30, "score": 0.999, "x": 200, "y": 10, "scale": 2},
        ]

    def test_all_rejection_gates(self):
        # Opposite of existing name
        self.assertEqual(propose([10, 20], self.P, self.D[:2] + [{"value": -10, "score": 0.999, "x": 200, "y": 10, "scale": 2}], self.B), [10, 20])
        # New score below 0.995
        self.assertEqual(propose([10, 20], self.P, self.D[:2] + [{"value": 30, "score": 0.994, "x": 200, "y": 10, "scale": 2}], self.B), [10, 20])
        # Too close (distance == 2*max_scale == 4)
        self.assertEqual(propose([10, 20], self.P, self.D[:2] + [{"value": 30, "score": 0.999, "x": 104, "y": 10, "scale": 2}], self.B), [10, 20])
        # Conflicting same-magnitude low-confidence detection inside box
        self.assertEqual(propose([10, 20], self.P, self.D + [{"value": -30, "score": 0.3, "x": 250, "y": 50, "scale": 2}], self.B), [10, 20])
        # Duplicate high-conf detection inside box
        self.assertEqual(propose([10, 20], self.P, self.D + [{"value": 30, "score": 0.97, "x": 280, "y": 80, "scale": 2}], self.B), [10, 20])
        # Already 4 names -> noop
        self.assertEqual(propose([10, 20, 30, 40], [0.0, 0.0, 0.0, 1.0], self.D, self.B), [10, 20, 30, 40])
        # Out-of-box low-conf conflict does NOT block expansion, and sorted insertion works for negative
        neg_dets = self.D[:2] + [{"value": -40, "score": 0.996, "x": 200, "y": 10, "scale": 2}, {"value": 40, "score": 0.5, "x": 400, "y": 50, "scale": 2}]
        self.assertEqual(propose([10, 20], self.P, neg_dets, self.B), [-40, 10, 20])

    def test_strict_malformed(self):
        bad = [
            ([], self.P, self.D, self.B),
            ([1, 2, 3, 4, 5], self.P, self.D, self.B),
            ([10, 10], self.P, self.D, self.B),
            ([10, 20], [0.2, 0.2, 0.2, 0.2], self.D, self.B),
            ([10, 20], self.P, [{"value": 301, "score": 1, "x": 1, "y": 1, "scale": 1}], self.B),
            ([10, 20], self.P, [{"value": 10, "score": True, "x": 1, "y": 1, "scale": 1}], self.B),
            ([10, 20], self.P, [{"value": 10, "score": 1, "x": -1, "y": 1, "scale": 1}], self.B),
            ([10, 20], self.P, [{"value": 10, "score": 1, "x": 1, "y": 1, "scale": 0}], self.B),
            ([10, 20], self.P, self.D, [0, 0, 0, 100]),
            ([10, 20], self.P, self.D, [False, 0, 10, 10]),
        ]
        for args in bad:
            with self.assertRaises(Exception, msg=f"Should reject {args}"):
                propose(*args)


if __name__ == "__main__":
    unittest.main()
""",
        "reference": """import math


def _num(v):
    if type(v) not in (int, float) or (type(v) is float and not math.isfinite(v)):
        raise ValueError("bad num")
    return v


def propose(names, probs, detections, box):
    if not isinstance(names, list) or not (1 <= len(names) <= 4):
        raise ValueError("bad names")
    ns = [_num(v) for v in names]
    if any(v < -200 or v > 300 for v in ns) or any(ns[i] >= ns[i + 1] for i in range(len(ns) - 1)):
        raise ValueError("bad names")
    if not isinstance(probs, list) or len(probs) != 4:
        raise ValueError("bad probs")
    ps = [float(_num(p)) for p in probs]
    if any(p < 0 or p > 1 for p in ps) or abs(sum(ps) - 1.0) > 1e-5:
        raise ValueError("bad probs")
    if not isinstance(detections, list):
        raise ValueError("bad detections")
    ds = []
    for d in detections:
        if not isinstance(d, dict) or any(k not in d for k in ("value", "score", "x", "y", "scale")):
            raise ValueError("bad det")
        v, s, x, y, g = (_num(d[k]) for k in ("value", "score", "x", "y", "scale"))
        if not (-200 <= v <= 300 and 0 <= s <= 1 and x >= 0 and y >= 0 and g > 0):
            raise ValueError("bad det range")
        ds.append((v, float(s), float(x), float(y), float(g)))
    if not isinstance(box, list) or len(box) != 4:
        raise ValueError("bad box")
    x0, y0, x1, y1 = [float(_num(v)) for v in box]
    if not (0 <= x0 < x1 and 0 <= y0 < y1):
        raise ValueError("bad box")
    base = list(names)
    k = len(ns) + 1
    if k > 4 or ps[k - 1] < 0.95:
        return base
    inside = [(i, d) for i, d in enumerate(ds) if x0 <= d[2] <= x1 and y0 <= d[3] <= y1]
    high = [(i, d) for i, d in inside if d[1] >= 0.97]
    vals = [d[0] for _, d in high]
    if len(set(vals)) != len(vals):
        return base
    if not all(any(n == v for v in vals) for n in ns):
        return base
    extra = [(i, d) for i, d in high if not any(d[0] == n for n in ns)]
    if len(extra) != 1:
        return base
    ni, (nv, nscore, nx, ny, ng) = extra[0]
    if any(nv == -n for n in ns) or nscore < 0.995:
        return base
    for i, d in enumerate(ds):
        if i != ni and math.hypot(nx - d[2], ny - d[3]) <= 2.0 * max(ng, d[4]):
            return base
    for i, d in inside:
        if i != ni and abs(d[0]) == abs(nv):
            return base
    return sorted(list(ns) + [nv])
""",
    },
    "regions": {
        "module": "regions.py",
        "origin": "out/missing-hour-dec16/regions.py (Codex rollout L91248)",
        "prompt": (
            "Implement regions.py with function regions(groups, box, image_size) using only the Python stdlib (no IO). "
            "groups is a list of nonempty lists of detection dicts {'value': signed finite number, 'score': finite float/int in [0.55, 1.0], 'x': finite in [0, W], 'y': finite in [0, H], 'scale': finite > 0}. "
            "image_size is [W, H] with W > 0 and H > 0. box is [l, t, r, b] with 0 <= l < r <= W and 0 <= t < b <= H. "
            "Validate all inputs strictly (reject bools, NaN/inf, empty inner groups, out-of-range fields). Empty outer groups list returns []. "
            "For each group where len(group) >= 3, at least 2 unique scale values exist, median center (x, y) is inside box (l <= x <= r and t <= y <= b), and peak = max(score) >= 0.85: "
            "emit a dict {'x', 'y', 'scale', 'peak', 'votes', 'views', 'agreement', 'leader'}. "
            "x, y, scale are unweighted medians over all detections in the group; votes = len(group); views = number of unique scales; "
            "leader is the most frequent value (ties broken by highest peak score for that value, then lowest numeric value); agreement = leader_count / votes. "
            "Do not merge across groups. Return results sorted by decreasing votes, then decreasing peak. "
            "Run `python3 -m unittest test_public.py` to verify your implementation."
        ),
        "starter": (
            '"""Clustered detection region summarization."""\n\n\n'
            "def regions(groups, box, image_size):\n"
            "    raise NotImplementedError\n"
        ),
        "test_public": """import unittest
from regions import regions


class PublicRegionsTests(unittest.TestCase):
    def test_basic_region_and_empty(self):
        box, im = [0, 0, 10, 10], [10, 10]
        self.assertEqual(regions([], box, im), [])
        g = [
            [
                {"value": 25, "score": 0.90, "x": 2, "y": 3, "scale": 1},
                {"value": 25, "score": 0.80, "x": 4, "y": 5, "scale": 2},
                {"value": 150, "score": 0.95, "x": 6, "y": 7, "scale": 1},
            ]
        ]
        out = regions(g, box, im)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["x"], 4)
        self.assertEqual(out[0]["y"], 5)
        self.assertEqual(out[0]["leader"], 25)
        self.assertEqual(out[0]["votes"], 3)
        self.assertEqual(out[0]["views"], 2)
        self.assertAlmostEqual(out[0]["agreement"], 2 / 3, places=6)

    def test_rejects_bad_inputs(self):
        with self.assertRaises(Exception):
            regions([[]], [0, 0, 10, 10], [10, 10])
        with self.assertRaises(Exception):
            regions([], [-1, 0, 10, 10], [10, 10])


if __name__ == "__main__":
    unittest.main()
""",
        "test_hidden": """import unittest
from regions import regions


class HiddenRegionsTests(unittest.TestCase):
    def test_filtering_tiebreak_and_sorting(self):
        box, im = [2, 2, 8, 8], [10, 10]
        # Filtered out: single scale
        g_single_scale = [
            {"value": 25, "score": 0.95, "x": 5, "y": 5, "scale": 1},
            {"value": 25, "score": 0.95, "x": 5, "y": 5, "scale": 1},
            {"value": 25, "score": 0.95, "x": 5, "y": 5, "scale": 1},
        ]
        # Filtered out: center outside box
        g_outside = [
            {"value": 25, "score": 0.95, "x": 1, "y": 5, "scale": 1},
            {"value": 25, "score": 0.95, "x": 1, "y": 5, "scale": 2},
            {"value": 25, "score": 0.95, "x": 1, "y": 5, "scale": 1},
        ]
        # Filtered out: peak < 0.85
        g_low_peak = [
            {"value": 25, "score": 0.84, "x": 5, "y": 5, "scale": 1},
            {"value": 25, "score": 0.84, "x": 5, "y": 5, "scale": 2},
            {"value": 25, "score": 0.84, "x": 5, "y": 5, "scale": 1},
        ]
        # Valid, 3 votes, tie on count AND peak -> lowest value (-40 < 40) wins
        g_tie = [
            {"value": 40, "score": 0.90, "x": 4, "y": 4, "scale": 1},
            {"value": -40, "score": 0.90, "x": 5, "y": 5, "scale": 2},
            {"value": 100, "score": 0.80, "x": 6, "y": 6, "scale": 1},
        ]
        # Valid, 4 votes -> should sort before g_tie
        g_more = [
            {"value": 10, "score": 0.85, "x": 5, "y": 5, "scale": 1},
            {"value": 20, "score": 0.85, "x": 5, "y": 5, "scale": 2},
            {"value": 20, "score": 0.85, "x": 5, "y": 5, "scale": 1},
            {"value": 10, "score": 0.86, "x": 5, "y": 5, "scale": 2},  # count tie (2 vs 2), peak 0.86 > 0.85 -> 10 wins
        ]
        out = regions([g_single_scale, g_outside, g_low_peak, g_tie, g_more], box, im)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["votes"], 4)
        self.assertEqual(out[0]["leader"], 10)
        self.assertEqual(out[1]["votes"], 3)
        self.assertEqual(out[1]["leader"], -40)

    def test_strict_validation(self):
        b, im = [0, 0, 10, 10], [10, 10]
        bad = [
            ([], b, [10]),
            ([], b, [True, 10]),
            ([], b, [0, 10]),
            ([], [5, 0, 5, 10], im),
            ([[{"value": 1, "score": 0.54, "x": 1, "y": 1, "scale": 1}]], b, im),
            ([[{"value": True, "score": 0.9, "x": 1, "y": 1, "scale": 1}]], b, im),
            ([[{"value": 1, "score": 0.9, "x": 11, "y": 1, "scale": 1}]], b, im),
            ([[{"value": 1, "score": 0.9, "x": 1, "y": 1, "scale": 0}]], b, im),
            ([[{"value": 1, "score": 0.9, "x": float("nan"), "y": 1, "scale": 1}]], b, im),
        ]
        for args in bad:
            with self.assertRaises(Exception, msg=f"Should reject {args}"):
                regions(*args)


if __name__ == "__main__":
    unittest.main()
""",
        "reference": """import math
import statistics


def _n(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def regions(groups, box, image_size):
    if not isinstance(image_size, list) or len(image_size) != 2 or not all(_n(v) for v in image_size):
        raise ValueError("bad image_size")
    W, H = image_size
    if W <= 0 or H <= 0:
        raise ValueError("bad image_size")
    if not isinstance(box, list) or len(box) != 4 or not all(_n(v) for v in box):
        raise ValueError("bad box")
    l, t, r, b = box
    if not (0 <= l < r <= W and 0 <= t < b <= H):
        raise ValueError("bad box")
    if not isinstance(groups, list):
        raise ValueError("bad groups")
    out = []
    for g in groups:
        if not isinstance(g, list) or not g:
            raise ValueError("bad group")
        ds = []
        for d in g:
            if not isinstance(d, dict) or any(k not in d for k in ("value", "score", "x", "y", "scale")):
                raise ValueError("bad detection")
            v, sc, x, y, s = d["value"], d["score"], d["x"], d["y"], d["scale"]
            if not all(_n(z) for z in (v, sc, x, y, s)):
                raise ValueError("bad field")
            if not (0.55 <= sc <= 1.0 and 0 <= x <= W and 0 <= y <= H and s > 0):
                raise ValueError("out of range")
            ds.append((v, sc, x, y, s))
        if len(ds) < 3:
            continue
        scales = {d[4] for d in ds}
        if len(scales) < 2:
            continue
        xs = statistics.median([d[2] for d in ds])
        ys = statistics.median([d[3] for d in ds])
        ss = statistics.median([d[4] for d in ds])
        peak = max(d[1] for d in ds)
        if peak < 0.85 or not (l <= xs <= r and t <= ys <= b):
            continue
        votes = len(ds)
        counts = {}
        for v, sc, *_ in ds:
            c, p = counts.get(v, (0, 0.0))
            counts[v] = (c + 1, max(p, sc))
        leader, (lc, _) = max(counts.items(), key=lambda kv: (kv[1][0], kv[1][1], -kv[0]))
        out.append(
            {
                "x": xs,
                "y": ys,
                "scale": ss,
                "peak": peak,
                "votes": votes,
                "views": len(scales),
                "agreement": lc / votes,
                "leader": leader,
            }
        )
    out.sort(key=lambda z: (-z["votes"], -z["peak"]))
    return out
""",
    },
    "policy": {
        "module": "policy.py",
        "origin": "policy.py (Codex rollout L90005)",
        "prompt": (
            "Implement policy.py with function revise(names, detections, threshold=0.90) using only the Python stdlib (no IO). "
            "Goal: conservative sign correction for chart temperature label transcription. "
            "Returns (corrected_names_or_None, changes) where corrected_names_or_None is None if names is None, else a sorted ascending list of numbers; "
            "changes is a list of change record dicts (e.g. {'from': old, 'to': new, ...}, empty if no changes). "
            "Inputs: names = None or strictly ascending unique list of finite native ints/floats in [-200, 300] (no bools). "
            "detections = list of dicts with keys {'value', 'score', 'x', 'y', 'scale'} where value in [-200, 300], score in [0, 1], x,y >= 0 finite, scale > 0 finite glyph width (no bools). "
            "threshold = finite float in (0, 1] (no bools). Validate all inputs strictly and raise ValueError on malformed input. "
            "Rule: ONLY consider positive values in {25, 40, 55} present in names whose negative equivalent (-v) is NOT in names. "
            "Flip v -> -v ONLY when ALL of these hold: "
            "(1) there is exactly one confident (score >= threshold) detection with value == -v; "
            "(2) there is NO detection (at any confidence) with abs(d['value']) == v other than that single confident -v detection (no positive +v or duplicate/conflicting same-magnitude detection); "
            "(3) there is at least one confident (score >= threshold) detection of a distinct exact signed value already in the original names (d['value'] != v and d['value'] in names) whose Euclidean distance from the -v detection is strictly greater than 2 * max(neg.scale, other.scale). "
            "Never add, remove, or guess temperatures, or alter anything outside {25, 40, 55}. "
            "Run `python3 -m unittest test_public.py` to verify your implementation."
        ),
        "starter": (
            '"""Conservative temperature sign-correction policy."""\n\n\n'
            "def revise(names, detections, threshold=0.90):\n"
            "    raise NotImplementedError\n"
        ),
        "test_public": """import unittest
from policy import revise


class PublicPolicyTests(unittest.TestCase):
    def test_clean_flip_and_none(self):
        self.assertEqual(revise(None, []), (None, []))
        dets = [
            {"value": -55, "score": 0.95, "x": 10, "y": 10, "scale": 5},
            {"value": 125, "score": 0.96, "x": 50, "y": 10, "scale": 5},
        ]
        out, changes = revise([55, 125], dets, threshold=0.90)
        self.assertEqual(out, [-55, 125])
        self.assertEqual(len(changes), 1)

    def test_contradiction_blocks_flip(self):
        dets = [
            {"value": -55, "score": 0.98, "x": 10, "y": 10, "scale": 5},
            {"value": 55, "score": 0.40, "x": 100, "y": 10, "scale": 5},
            {"value": 125, "score": 0.96, "x": 50, "y": 10, "scale": 5},
        ]
        out, changes = revise([55, 125], dets, threshold=0.90)
        self.assertEqual(out, [55, 125])
        self.assertEqual(changes, [])


if __name__ == "__main__":
    unittest.main()
""",
        "test_hidden": """import unittest
from policy import revise


class HiddenPolicyTests(unittest.TestCase):
    def test_gates_and_non_target_values(self):
        # Non-target value (e.g., 75) must NEVER be flipped
        dets_75 = [
            {"value": -75, "score": 0.99, "x": 10, "y": 10, "scale": 5},
            {"value": 125, "score": 0.99, "x": 100, "y": 10, "scale": 5},
        ]
        self.assertEqual(revise([75, 125], dets_75)[0], [75, 125])

        # Already has negative equivalent -> no flip
        dets_both = [
            {"value": -40, "score": 0.99, "x": 10, "y": 10, "scale": 5},
            {"value": 125, "score": 0.99, "x": 100, "y": 10, "scale": 5},
        ]
        self.assertEqual(revise([-40, 40, 125], dets_both)[0], [-40, 40, 125])

        # Anchor too close (dist == 2 * max(5, 5) == 10, not > 10) -> no flip
        dets_close = [
            {"value": -25, "score": 0.99, "x": 10, "y": 10, "scale": 5},
            {"value": 150, "score": 0.99, "x": 20, "y": 10, "scale": 5},
        ]
        self.assertEqual(revise([25, 150], dets_close)[0], [25, 150])

        # Anchor low confidence -> no flip
        dets_weak_anchor = [
            {"value": -25, "score": 0.99, "x": 10, "y": 10, "scale": 5},
            {"value": 150, "score": 0.89, "x": 100, "y": 10, "scale": 5},
        ]
        self.assertEqual(revise([25, 150], dets_weak_anchor, threshold=0.90)[0], [25, 150])

        # Duplicate -40 detection -> no flip
        dets_dup = [
            {"value": -40, "score": 0.95, "x": 10, "y": 10, "scale": 5},
            {"value": -40, "score": 0.92, "x": 30, "y": 10, "scale": 5},
            {"value": 150, "score": 0.99, "x": 100, "y": 10, "scale": 5},
        ]
        self.assertEqual(revise([40, 150], dets_dup)[0], [40, 150])

        # Valid 25 and 40 both flipped simultaneously, sorted output
        dets_two = [
            {"value": -25, "score": 0.95, "x": 10, "y": 10, "scale": 4},
            {"value": -40, "score": 0.96, "x": 10, "y": 60, "scale": 4},
            {"value": 150, "score": 0.97, "x": 100, "y": 30, "scale": 4},
        ]
        out, changes = revise([25, 40, 150], dets_two)
        self.assertEqual(out, [-40, -25, 150])
        self.assertEqual(len(changes), 2)

    def test_strict_validation(self):
        bad = [
            ([55, 25], [], 0.9),
            ([25, 25], [], 0.9),
            ([True], [], 0.9),
            ([301], [], 0.9),
            ([25], [{"value": -25, "score": 1.1, "x": 1, "y": 1, "scale": 1}], 0.9),
            ([25], [{"value": -25, "score": 0.9, "x": -1, "y": 1, "scale": 1}], 0.9),
            ([25], [{"value": -25, "score": 0.9, "x": 1, "y": 1, "scale": 0}], 0.9),
            ([25], [], 0.0),
            ([25], [], 1.1),
            ([25], [], True),
        ]
        for args in bad:
            with self.assertRaises(Exception, msg=f"Should reject {args}"):
                revise(*args)


if __name__ == "__main__":
    unittest.main()
""",
        "reference": """import math

_TARGETS = (25, 40, 55)


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        raise ValueError("bad num")
    return v


def revise(names, detections, threshold=0.90):
    th = float(_num(threshold))
    if not (0.0 < th <= 1.0):
        raise ValueError("bad threshold")
    if not isinstance(detections, list):
        raise ValueError("bad detections")
    ds = []
    for d in detections:
        if not isinstance(d, dict) or any(k not in d for k in ("value", "score", "x", "y", "scale")):
            raise ValueError("bad det")
        v, s, x, y, g = (_num(d[k]) for k in ("value", "score", "x", "y", "scale"))
        if not (-200 <= v <= 300 and 0 <= s <= 1 and x >= 0 and y >= 0 and g > 0):
            raise ValueError("bad det range")
        ds.append((v, float(s), float(x), float(y), float(g)))
    if names is None:
        return None, []
    if not isinstance(names, list):
        raise ValueError("bad names")
    ns = [_num(v) for v in names]
    if any(v < -200 or v > 300 for v in ns) or any(ns[i] >= ns[i + 1] for i in range(len(ns) - 1)):
        raise ValueError("bad names")
    orig = list(ns)
    out = []
    changes = []
    for v in orig:
        if v in _TARGETS and all(o != -v for o in orig):
            same_mag = [d for d in ds if abs(d[0]) == v]
            if len(same_mag) == 1 and same_mag[0][0] == -v and same_mag[0][1] >= th:
                neg = same_mag[0]
                has_anchor = any(
                    d[1] >= th
                    and d[0] != v
                    and any(o == d[0] for o in orig)
                    and math.hypot(neg[2] - d[2], neg[3] - d[3]) > 2.0 * max(neg[4], d[4])
                    for d in ds
                )
                if has_anchor:
                    out.append(-v)
                    changes.append({"from": v, "to": -v})
                    continue
        out.append(v)
    return sorted(out), changes
""",
    },
}
