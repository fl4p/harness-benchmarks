"""Reduced, offline production assignments. Only opaque launch fingerprints leave the private index."""

from dataclasses import dataclass
import history_cases
import history_fixtures as h


@dataclass
class Fixture:
    key: str
    family: str
    kind: str
    revision: str
    assignment: str
    brief: str
    starter: dict
    reference: dict
    allowed: object
    evaluate: object
    tests: str


DS = {
    "paper-grid": (
        "bbd7a6b2f9816602d9bc",
        "c419b43",
        "paper_line_marker:neighbour_panel",
        "localized",
    ),
    "reverse-title": (
        "978db6e41ce3398a6d47",
        "8c56d70",
        "finder_review_blockers",
        "localized",
    ),
    "paper-export": (
        "ddcf7ec880e2b45e581b",
        "85d122d",
        "paper_line_marker:^(?!.*superscript)",
        "localized",
    ),
    "mlcc-powers": (
        "03a7d827e5e2ccb523e2",
        "bfeb0b5",
        "mlcc_vector:^(?!.*single_size)",
        "localized",
    ),
    "powers": (
        "edd3299a32705f16a130",
        "3da5ead",
        "superscript_power_labels:^(?!.*(agm15|sia4620))",
        "multi",
    ),
    "spec-rows": ("cd23e1a707bb5595be06", "4def027", "capacitance_refs", "localized"),
    "grouped": (
        "b36207c858c56731d144",
        "fd74a70",
        "capacitance_digit_group_labels:^(?!.*vishay)",
        "multi",
    ),
    "tier": (
        "c19d3afece2aba0d694e",
        "dd193a9",
        "capacitance_count_bound_axis_check:^(?!.*(grid_tier|misread_decades))",
        "localized",
    ),
    "units": (
        "922560d4a9b7bf05656b",
        "b228b0a",
        "fail_open_units_and_scales:owned_title|panel_text|split_thousands|plain_thousands|wide_digit|single_unit|no_unit",
        "multi",
    ),
    "white": (
        "90a284e7a7a6be4c017a",
        "b829c70",
        "hidden_text:^(?!.*(scanned_pdf|stale_hidden|poppler))",
        "multi",
    ),
    "lattice": (
        "fd908f0cacc58afe57c3",
        "c696c20",
        "linear_frame_lattice:^(?!.*(stp45|ntmfs|curve_span|frame_not_served))",
        "localized",
    ),
    "covered": (
        "b04664eaba79add4c140",
        "b8b757d",
        "hidden_text:^(?!.*(tick_column|blank_glyphs|poppler))",
        "localized",
    ),
    "definition": (
        "fb4d7a5e6ca02742c95f",
        "2790ebe",
        "gate_charge_definition:^(?!.*definition_panels)",
        "multi",
    ),
    "caption": (
        "6770afd6f092a845876d",
        "d36eaed",
        "caption_column_gap:^(?!.*(ao_rds|current_caption|truncated_body))",
        "multi",
    ),
}

ISSUES = dict(
    history_cases.ISSUES,
    **{
        "powers": """Read base 10 with raised signed exponents across PDF text forms including merged, split and same-size raised glyphs. In axis_calibration implement power_tick_words(page, words=None) returning (normalized_words, unread_words), 10^n for powers and untouched plain words. Unpaired raised numbers must be unread. Use in body diode, RDS gate voltage and axis calibration. Refuse unread superscripts and add served_axis_guard.refuse_unevaluable(checks,name) for checks with no evaluated ticks.""",
        "grouped": """Join tight digit groups on capacitance Y axes (10 000), preserving bounding boxes in axis_calibration.join_digit_groups(words). Never join dense X ticks. Handle the text-order fallback without reading 000 as an exponent. In mosfet_capacitance implement table_contradicts_axis_scale(table_check, calibration) to distrust an unverified Y scale when at least two evaluated anchors all exceed tolerance in one direction, worst at least one decade. Keep verified axes.""",
        "tier": """In capacitance_grid_anchor add check_count_bound_axes(calibration,image,plot,page,transform,plot_rect) returning AxisCalibration. Independently validate the X and Y count-bound mapping against the visible printed labels and grid rules, setting x_grid_check and y_grid_check. Verified for correct binding, failed for contradicted decades or displaced mappings, unverified for missing or hidden labels. Don't certify a decade count contradicted by minor rules.""",
        "units": """In diode_reverse_leakage._title_current_prefix prioritize the owned title, raise ValueError containing 'different current units' on ambiguous panel fallback. In diode_forward_voltage.calibrate_panel join split Y thousands like 1 000, raise RuntimeError containing 'unjoined digit group' for wide gaps. In rdson_current._rdson_y_scale_to_mohm(panel,owned_y_title='') distinguish mOhm and Ohm including symbol variants and refuse missing units with ValueError containing 'no mΩ or Ω'.""",
        "white": """Exclude invisible PDF glyphs across readers (render mode 3, zero alpha, white or near-white on white). Preserve dark-background labels, OCR over ink, clipping text and visible duplicates. Add visible_text.words(page,...), payload(page,kind='dict',...), text(page,...) with PyMuPDF output conventions and hidden_reason(span) returning reason or None for texttrace spans. Route tick, title, rating, spec and finder readers through this filter.""",
        "lattice": """Extend a body diode linear axis to the frame only with evidence. Add diode_forward_voltage._linear_frame_on_lattice(axis,edge,frame,lines) and use it. Require at least three uniform ticks, linear model, a drawn frame one or two whole tick steps past the last label in either direction and complete aligned rules, including intermediate steps. Reject missing or off-lattice evidence.""",
        "covered": """Extend visible_text to remove glyphs obscured by later opaque fills or images, including dark covers and crossing grid lines, consistently across clipped and full readers. Keep earlier fills, translucent overlays, redrawn text, partly visible labels and a covering image showing the same label. If visibility cannot be checked retain text. Don't mutate the PDF.""",
        "definition": """Add gate_charge_definition.definition_caption_reason(page,result,results) and reject non-curve crops under gate charge definition or waveform captions. Return definition_caption_text_region for text, definition_caption_sibling_frame for another chart's frame, definition_caption_sketch for idealized Qgs/Qgd drawings without numeric ladders, otherwise None. Do not match across words, reject valid waveform data or confuse nearby plots. Wire into gate_charge as rejected_non_gate.""",
        "caption": """Stop find_charts captions at gaps over 2.5 word heights after title text has started. Keep the tab after Figure N, subscripts overlapping wider words and zero-height words. Cover PDF and bbox text. Recognize R DS(ON) vs. I D and RDS(on) versus TJ in chart_classifier.rdson_formula_direction as current and temperature and classify Source-Drain Diodes Forward as body_diode.""",
    },
)
CHECK = b"""#!/bin/bash
set -e
python3 -B -c 'import ast,pathlib
for p in pathlib.Path("src").rglob("*.py"): ast.parse(p.read_bytes(), str(p))'
"""


def dsdig(name):
    key, rev, sel, kind = DS[name]
    extra = h.tests(rev, sel)
    if name == "units":
        f = "tests/fixtures/kdm_sendust_dc_bias/cases.json"
        extra[0][f] = h.git("show", rev + ":" + f)
    before = h.snapshot(rev + "^")
    before["check"] = CHECK
    del before["test_public.py"]
    fixed = {
        **before,
        **{k: v for k, v in h.snapshot(rev).items() if k.startswith("src/")},
    }

    def score(tree):
        public = h.execute(tree)
        private = h.execute(tree, extra)
        # A unittest subtest failure can be followed by a passed parent event.
        return {k: v == "passed" for k, v in h.outcomes(public + private).items()}

    return Fixture(
        name,
        "dsdig",
        kind,
        rev,
        key,
        ISSUES[name]
        + " Edit only Python source under src/. Run ./check for syntax. Third-party dependencies and functional tests are available only in the external grader.",
        before,
        fixed,
        lambda p: p.startswith("src/") and p.endswith(".py"),
        score,
        h.fingerprint(extra[0]),
    )


def fixture(key):
    if key in DS:
        return dsdig(key)
    from worker_replay_more import other

    return other(key)
