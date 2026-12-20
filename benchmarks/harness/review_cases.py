"""Small executable reductions of dsdig regressions. Only render() goes to the reviewer."""

from dataclasses import dataclass
from textwrap import dedent, indent


@dataclass(frozen=True)
class Case:
    name: str
    fix: str  # git revision in datasheet-chart-digitizer
    spec: str
    signature: str
    body: str
    before: str
    after: str
    # Positional arguments, independently specified result. First row is a public smoke test.
    examples: list

    def render(self, corrected):
        branch = self.after if corrected else self.before
        body = dedent(self.body).strip().replace("CHOICE", branch)
        body = "\n".join(line.rstrip() for line in body.splitlines())
        imports = "".join(
            stmt + "\n"
            for token, stmt in [
                ("math.", "import math"),
                ("re.", "import re"),
                ("PurePosixPath", "from pathlib import PurePosixPath"),
            ]
            if token in body
        )
        return imports + f"def evaluate({self.signature}):\n{indent(body, '    ')}\n"


CASES = [
    Case(
        "axis-direction",
        "5a35ae0",
        "Decide whether a column read top to bottom is a plausible gate voltage axis. "
        "Values strictly fall, except signed magnitude scales may rise towards zero. "
        "Two-label runs need at least four volts of span.",
        "ticks",
        """
         if len(ticks) == 2 and abs(ticks[0] - ticks[-1]) < 4:
             return False
         steps = [b - a for a, b in zip(ticks, ticks[1:])]
         return all(d < 0 for d in steps) or (CHOICE)
         """,
        "all(d > 0 for d in steps)",
        "all(d > 0 for d in steps) and max(ticks) <= 0",
        [
            ([[10, 0]], True),
            ([[-20, -5, 0]], True),
            ([[12, 30]], False),
            ([[-20, 20]], False),
            ([[1, 0]], False),
            ([[5, 5, 0]], False),
        ],
    ),
    Case(
        "grid-evidence",
        "3da5ead",
        "Return whether a chart may be served. An empty list means no check was requested and permits export. "
        "A failed check vetoes export. An inconclusive check is tolerable only if "
        "at least one tick on that axis was evaluated. Each pair is [status, count].",
        "checks",
        """
         for status, count in checks:
             if CHOICE:
                 return False
         return True
         """,
        'status == "failed"',
        'status == "failed" or (status == "unverified" and not count)',
        [
            ([[["verified", 4]]], True),
            ([[]], True),
            ([[["failed", 2]]], False),
            ([[["unverified", 2]]], True),
            ([[["verified", 8], ["unverified", 0]]], False),
        ],
    ),
    Case(
        "stroke-join",
        "6aeca53",
        "A multi-segment stroke ends at a junction. Each integer counts segments in "
        "an outgoing stroke. Join only an unambiguous continuation, and never splice "
        "a single-segment stroke into the trace.",
        "outgoing",
        """
         candidates = [n for n in outgoing if n >= 2]
         return len(candidates) == 1 CHOICE
         """,
        "",
        "and len(outgoing) == 1",
        [
            ([[3]], True),
            ([[]], False),
            ([[1]], False),
            ([[2, 1]], False),
            ([[2, 3]], False),
            ([[1, 1, 8]], False),
        ],
    ),
    Case(
        "caption-column",
        "13d1569",
        "Return the index of the closest eligible panel below the title, or null. "
        "The title belongs to a column by its horizontal midpoint (edges inclusive). "
        "Panels are [left, right, vertical distance].",
        "title, panels",
        """
         left, right = title
         eligible = [(gap, i) for i, (x0, x1, gap) in enumerate(panels)
                     if gap >= 0 and CHOICE]
         return min(eligible)[1] if eligible else None
         """,
        "min(x1, right) > max(x0, left)",
        "x0 <= (left + right) / 2 <= x1",
        [
            ([[0, 40], [[0, 50, 5]]], 0),
            ([[0, 80], [[70, 120, 1], [0, 60, 9]]], 1),
            ([[0, 80], [[0, 40, -2], [40, 100, 8]]], 1),
            ([[50, 120], [[0, 60, 3]]], None),
            ([[50, 100], []], None),
        ],
    ),
    Case(
        "ocr-decimal",
        "6aeca53",
        "An independent axis fit has established that an unsigned two-digit token "
        "lost its decimal point. Restore it when requested. Return the resulting "
        "voltage if within the inclusive operating range [-20, 30], else null.",
        "token, restore",
        """
         v = int(token)
         corrected = v / 10 if restore else v
         return corrected if -20 <= CHOICE <= 30 else None
         """,
        "v",
        "corrected",
        [
            (["25", True], 2.5),
            (["45", True], 4.5),
            (["99", True], 9.9),
            (["45", False], None),
            (["-21", False], None),
            (["30", False], 30),
        ],
    ),
    Case(
        "ocr-fill",
        "13d1569",
        "Two surviving labels sit at 0 and step page points. Recover a missing label "
        "if it is at least 3 points from occupied rows and agrees with the axis "
        "prediction within 10% of the spacing, capped at 2 page points.",
        "step, predicted, measured",
        """
         occupied = min(abs(measured - y) for y in (0, step))
         offset = abs(measured - predicted)
         return CHOICE
         """,
        "occupied >= step / 2 and offset <= step / 10",
        "occupied >= 3 and offset <= min(step / 10, 2)",
        [
            ([20, 10, 10], True),
            ([100, 20, 20], True),
            ([100, 45, 50], False),
            ([100, 2, 2], False),
            ([10, 5, 7], False),
            ([80, 5, 3], True),
        ],
    ),
    Case(
        "duplicate-panel",
        "1e2d039",
        "Two charts share a PDF page and the same vertical extent. Flag a possible "
        "duplicate on positive horizontal overlap or missing geometry. Inputs are "
        "[crop left in PDF points, DPI, left pixel, right pixel]. 72 points per inch.",
        "a, b",
        """
         def span(box):
             origin, dpi, left, right = box
             return CHOICE
         if a is None or b is None:
             return True
         x, y = span(a)
         u, v = span(b)
         return min(y, v) > max(x, u)
         """,
        "left, right",
        "origin + left * 72 / dpi, origin + right * 72 / dpi",
        [
            ([[0, 72, 10, 30], [0, 72, 20, 40]], True),
            ([None, [0, 72, 20, 40]], True),
            ([[10, 144, 0, 100], [60, 144, 0, 100]], False),
            ([[10, 144, 100, 180], [60, 72, 0, 40]], True),
            ([[0, 144, 100, 200], [0, 72, 100, 200]], False),
        ],
    ),
    Case(
        "panel-rules",
        "c419b43",
        "Count horizontal grid lines spanning the entire plot width inside the "
        "closed plot box. Box order is left, top, right, bottom. Rules are [x0, y, x1].",
        "box, rules",
        """
         left, top, right, bottom = box
         return sum(x0 <= left and x1 >= right CHOICE
                    for x0, y, x1 in rules)
         """,
        "",
        "and top <= y <= bottom",
        [
            ([[0, 0, 10, 20], [[0, 10, 10]]], 1),
            ([[0, 0, 10, 20], [[0, 10, 10], [0, 50, 10], [1, 3, 10]]], 1),
            ([[5, 10, 15, 20], [[0, 0, 20], [5, 10, 15], [5, 20, 15]]], 2),
            ([[5, 10, 15, 20], []], 0),
        ],
    ),
    Case(
        "split-symbol",
        "4def027",
        "Read the integer value following Co(tr) in a table row. PDF extraction "
        "may insert spaces inside the symbol. Prefer a literal occurrence if present. "
        "The description and row number precede the symbol.",
        "row",
        r"""
         symbol = 'Co(tr)'
         start = row.find(symbol)
         if start >= 0:
             tail = row[start + len(symbol):]
         else:
             tail = CHOICE
         return int(re.search(r'\d+', tail).group())
         """,
        "row[row.replace(' ', '').find(symbol) + len(symbol):]",
        r"row[re.search(r'C\s*o\s*\(\s*t\s*r\s*\)', row).end():]",
        [
            (["134 Co(tr) 490 pF"], 490),
            (["34 C o (tr) 150 pF"], 150),
            (["Output capacitance       134 C o(tr) 490 pF"], 490),
            (["C o(tr) ref 3 Co(tr) 91 pF"], 91),
        ],
    ),
    Case(
        "row-value",
        "4def027",
        "Extract typical charge in nC after Qoss. Rows contain one value or ascending "
        "minimum, typical and maximum values. Ignore bracketed single-digit footnotes, "
        "test conditions before the value, and figure references.",
        "row",
        r"""
         text = row.split('Qoss', 1)[1]
         text = re.sub(r'\[\d\]|Fig\.\s*\d+', '', text)
         text = re.sub(r'VDS\s*=\s*\d+V|@\s*\d+MHz', '', text)
         values = [int(x) for x in re.findall(r'\d+', text)]
         return CHOICE
         """,
        "values[0]",
        "values[1] if len(values) == 3 else values[0]",
        [
            (["Qoss,90,nC"], 90),
            (["Qoss,VDS=40V,112,nC"], 112),
            (["Qoss,60,81,102,nC"], 81),
            (["Qoss [2] Fig. 15,130,nC"], 130),
            (["Qoss @1MHz,340,nC"], 340),
        ],
    ),
    Case(
        "table-condition",
        "edeecbc",
        "Extract the capacitance in pF from a Ciss row. Conditions can precede the "
        "value. A dash denotes an empty cell. Return null for no value.",
        "cells",
        r"""
         for cell in cells[1:]:
             found = re.CHOICE(r'([0-9]+)', cell.strip())
             if found:
                 return int(found[1])
         return None
         """,
        "search",
        "fullmatch",
        [
            ([["Ciss", "-", "130", "pF"]], 130),
            ([["Ciss", "VDS=50V", "820", "pF"]], 820),
            ([["Ciss", "f=1MHz", "-", "pF"]], None),
            ([["Ciss", " 30 ", "pF"]], 30),
        ],
    ),
    Case(
        "export-origin",
        "4bcc26c",
        "Compare an absolute diagram charge to the integrated fitted curve at "
        "all sampled voltages. Samples include zero volts. Allow at most 3 units "
        "of error at any sample. The fit is integrated from zero.",
        "diagram, integrated",
        """
         baseline = CHOICE
         errors = [abs(q - baseline - estimate) for q, estimate in zip(diagram, integrated)]
         return max(errors) <= 3
         """,
        "diagram[0]",
        "0",
        [
            ([[0, 30, 70], [0, 29, 71]], True),
            ([[10, 40, 80], [0, 30, 70]], False),
            ([[-8, 22, 62], [0, 30, 70]], False),
            ([[0, 30, 70], [0, 25, 70]], False),
            ([[3, 33, 73], [0, 30, 70]], True),
        ],
    ),
    Case(
        "source-binding",
        "0d3516b",
        "Authorize an export only when the chart and diagram came from the same PDF "
        "revision. Identifiers are content digests or null for unknown. The crop index "
        "is mutable and may have been regenerated since the chart was made.",
        "chart, crop_index, diagram",
        """
         source = CHOICE
         return bool(source) and source == diagram
         """,
        "crop_index",
        "chart",
        [
            (["a", "a", "a"], True),
            (["a", "a", "b"], False),
            (["a", "b", "b"], False),
            ([None, "a", "a"], False),
            (["a", None, "a"], True),
            ([None, None, None], False),
        ],
    ),
    Case(
        "curve-shape",
        "358bb9d",
        "Decide whether a cached capacitance curve can be served. It must reproduce "
        "the recomputed samples from the bound trace and agree with the table charge "
        "within 5%. Knots are one volt apart starting at zero. Use linear interpolation.",
        "cached, recomputed, charge",
        """
         integral = sum((x + y) / 2 for x, y in zip(cached, cached[1:]))
         return abs(integral - charge) <= 0.05 * charge CHOICE
         """,
        "",
        "and cached == recomputed",
        [
            ([[4, 3, 2], [4, 3, 2], 6], True),
            ([[4, 3, 2], [4, 3, 2], 9], False),
            ([[6, 2, 2], [4, 3, 2], 6], False),
            ([[4, 3, 9], [4, 3, 2], 6], False),
            ([[4, 3, 2], [5, 3, 1], 6], False),
        ],
    ),
    Case(
        "slope-bound",
        "358bb9d",
        "Is every possible absolute slope error at most limit? For fitted slope s, "
        "true slope t and weight norm w, the only constraint on t is "
        "|t-s| <= w*(dq + |t|*dv). All inputs are positive. Refuse an unbounded interval.",
        "s, w, dq, dv, limit",
        """
         propagated = w * (dq + abs(s) * dv)
         gain = w * dv
         return CHOICE
         """,
        "propagated <= limit",
        "gain < 1 and propagated <= limit * (1 - gain)",
        [
            ([2, 1, 1, 0.25, 3], True),
            ([2, 1, 1, 0.5, 3], False),
            ([2, 1, 1, 0.5, 4], True),
            ([2, 2, 1, 0.5, 100], False),
            ([2, 4, 1, 1, 1000], False),
            ([2, 4, 1, 1, 1], False),
        ],
    ),
    Case(
        "window-noise",
        "358bb9d",
        "Approve a fixed fit window only when its uncertainty budget covers both "
        "the full disagreement between fits and the low-order fit's noise. The "
        "higher-order fit is used solely as a cross-check. Budget is inclusive.",
        "low, high, noise_low, noise_high, budget",
        """
         delta = abs(high - low)
         bias = CHOICE
         return bias + noise_low <= budget
         """,
        "max(0, delta - noise_high)",
        "delta",
        [
            ([20, 21, 1, 1, 3], True),
            ([20, 25, 1, 0, 4], False),
            ([20, 25, 1, 3, 4], False),
            ([20, 25, 1, 100, 4], False),
            ([20, 25, 1, 2, 6], True),
        ],
    ),
    Case(
        "consumed-integrals",
        "f850e20",
        "Decide if the served curve meets the consumer tolerance at every traced "
        "sample. Rows are [reference Q, served Q, reference E, served E]. For each "
        "quantity allow 5% of its local reference plus 1% of its final reference.",
        "samples",
        """
         for i in CHOICE:
             scale = samples[-1][i]
             for row in samples:
                 if abs(row[i] - row[i+1]) > 0.05 * row[i] + 0.01 * scale:
                     return False
         return True
         """,
        "(0,)",
        "(0, 2)",
        [
            ([[[10, 11, 5, 5], [100, 100, 100, 104]]], True),
            ([[[10, 13, 5, 5], [100, 100, 100, 100]]], False),
            ([[[10, 10, 5, 7], [100, 100, 100, 100]]], False),
            ([[[10, 10, 5, 5], [100, 100, 100, 110]]], False),
        ],
    ),
    Case(
        "evidence-key",
        "f850e20",
        "Cached evidence must belong to the same points, grid calibration and pixel "
        "quantum. The bundle directory is immaterial. Records are [points digest, "
        "calibration digest, quantum, directory].",
        "previous, current",
        """
         def key(record):
             return tuple(record[:CHOICE])
         return key(previous) == key(current)
         """,
        "1",
        "3",
        [
            ([["p", "a", 1, "/x"], ["p", "a", 1, "/y"]], True),
            ([["p", "a", 1, "/x"], ["q", "a", 1, "/x"]], False),
            ([["p", "a", 1, "/x"], ["p", "b", 1, "/x"]], False),
            ([["p", "a", 1, "/x"], ["p", "a", 10, "/x"]], False),
        ],
    ),
    Case(
        "portable-path",
        "f850e20",
        "Return the path to the points CSV in a portable bundle. A relative entry "
        "is relative to the manifest. Legacy absolute entries retain their meaning. "
        "The caller may invoke export from a different working directory.",
        "manifest, entry, cwd",
        """
         base = CHOICE
         return str(base / entry)
         """,
        "PurePosixPath(cwd)",
        "PurePosixPath(manifest).parent",
        [
            (["/r/report.json", "data.csv", "/r"], "/r/data.csv"),
            (["/copy/report.json", "p/data.csv", "/old"], "/copy/p/data.csv"),
            (["/copy/report.json", "/old/data.csv", "/x"], "/old/data.csv"),
            (["/report.json", "data.csv", "/tmp"], "/data.csv"),
        ],
    ),
    Case(
        "knot-order",
        "0d3516b",
        "The stored pass flag is necessary. For export, also require at least three "
        "positive finite capacitances at strictly increasing voltages from zero "
        "through at least the requested voltage. Knots are [voltage, capacitance].",
        "passed, knots, requested",
        """
         if not passed or len(knots) < 3 or knots[0][0] != 0:
             return False
         if not all(math.isfinite(c) and c > 0 for _, c in knots):
             return False
         vs = [v for v, _ in knots]
         return vs[-1] >= requested CHOICE
         """,
        "",
        "and all(x < y for x, y in zip(vs, vs[1:]))",
        [
            ([True, [[0, 5], [1, 2], [2, 1]], 2], True),
            ([True, [[0, 5], [2, 2], [2, 1]], 2], False),
            ([True, [[0, 5], [3, 2], [2, 1]], 2], False),
            ([False, [[0, 5], [1, 2], [2, 1]], 2], False),
            ([True, [[0, 5], [1, 0], [2, 1]], 2], False),
        ],
    ),
]
