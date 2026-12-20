"""Fresh repair and extension cases for the FreeHand prompt experiment."""

import ast
from contextlib import contextmanager
from unittest.mock import patch

import adapted_run as exp
import history_fixtures as h
import history_cases
from paired_export import check

SEED = 9130
CASES = [
    ("legend-cell", "857bf45", "mlcc_vector"),
    ("formula-line", "7a11011", "rds_panel_fail_closed:formula_line"),
    ("power-layout", "3da5ead", "mlcc_vector:every_word_form"),
    ("caption-side", "6e9226d", "finder_caption_side"),
    ("frame-edges", "e43eda3", "gate_charge_plot_box"),
    (
        "current-ticks",
        "ce73432",
        "reverse_leakage_decade_ladder:unicode_superscript|current_prefixes|prefixes_stay|mixed_formats|flipped_exponent|decade_slip",
    ),
    ("cap-rise", "2e2444b", "capacitance_rise_guard"),
    ("celsius", "7caed2d", "temperature_labels:^(?!.*onsemi)"),
]

ISSUES = {
    "legend-cell": "MLCC PDF legend strings can contain terminal control characters and spreadsheet formulas. In mlcc_vector add _cell(text) for CSV and terminal labels. Strip ASCII controls including ESC, then prefix a single quote if the cleaned text starts with =, +, - or @. Preserve ordinary labels. Apply it when emitting legend strings.",
    "formula-line": "Fix rdson_temperature formula detection for RDS(on)=f(Tj) split across subscript baselines. Add _subscript_merged_formula_text(words, bbox) using local Word objects. Group words when vertical overlap is at least half the smaller height. Join each row with spaces from left to right, preserving punctuation. Read rows top to bottom. Make the formula matcher and detection path handle the reconstructed spaced expression.",
    "power-layout": "Fix MLCC logarithmic axis labels in mlcc_vector. In some PDFs 10 and its raised exponent form separate words, separate lines, or adjacent text at the same font size. They must read as powers of ten for both axes including negative exponents. A high baseline is evidence even without a smaller font. Preserve plain decimal words and the existing refusal behavior for ambiguous labels.",
    "caption-side": "A plot without a solid grid can sit above its caption even near the page top. Integrate a finder_caption_side helper into the finder. caption_owns_plot_above(title_bbox, lines, page_width, axis_direction, is_caption_line) should accept explicit above evidence or a nearby same-column numeric tick row just above, except when an earlier caption owns that plot or axis evidence says below. Lines are (text,bbox) pairs. Ignore prose. bound_to_caption_column(bbox, title_bbox, words, half_width, page_width) should recenter a merged side-by-side caption crop on its own caption, keeping its y labels and excluding the neighbor. Words also use (text,bbox). Leave lone captions alone.",
    "frame-edges": "Add gate_charge_plot_box.bind_plot_box_to_rules(gray, box, *, x_ticks_px=None, y_ticks_px=None) returning (corrected_box, binding). Align a gate charge plot box to the outermost served rules on each seated axis. Ticks are (value,pixel) pairs in continuous pixel coordinates, round edges to integers. Clip stacked neighbors and text, extend over missed labels to a continuous frame up to two tick intervals beyond labels, never bridge blank paper. Expand clipped edges to include all rules. binding has changed and x/y entries. Use 'not_seated' for an untouched axis without ticks. Otherwise give lo/hi edge reasons 'bound_to_rule', 'frame_beyond_last_rule' for a retained frame, or 'bound_to_frame_beyond_last_rule' for clipping to it.",
    "current-ticks": "Extend numeric_axis with parse_tick_text(text, quantity=None) and support quantity in fit_numeric_axis. Unicode superscript powers of ten, including negative exponents, should work on any axis. In current_a context only, accept spreadsheet exponents and SI prefixes p,n,u,µ,μ,m with optional trailing A. Return None for invalid, compound or wrong-unit tokens. Mixed valid labels on a decade ladder should give one accurate log10 fit. Preserve RuntimeError diagnostics containing 'monotone' for a reversed ladder and 'untrusted' for inconsistent spacing including a one-decade slip.",
    "cap-rise": "Superjunction Crss can fall then rise slightly. Let mosfet_capacitance.trace_validation_summary accept capacitance_titles_confirmed=False and exempt a rise only if confirmed, fall_before_min_fraction exceeds rise_after_min_fraction and the rise is at most 0.25. In capacitance_validation add fall_then_rise_fractions(pixel_points, plot_height) for robust fall and rise around the minimum, using downward-positive y. Return None for very short traces. Add axis_title_identity.capacitance_titles_confirmed(x,y) returning (bool,reason). Require a VDS axis and capacitance in farads. Reject VDS used only as a condition, bare C, coulombs, temperature and inverse units. Use capacitance_titles_unevaluated for missing text and capacitance_y_title_contradicted for a wrong y title.",
    "celsius": "Unify transfer and diode temperature parsing. Extend transfer_temperature_labels with temperature_labels(words) retaining positions (value_c, prefixed, x0), temperature_values(words) and temperature_values_in_text(text) returning sorted unique Celsius values. Accept Tj/T_J/Tc/T, split signs and degree units, Unicode minus, ℃, ºC, ˚C, o C and deg C, and adjacent labels sharing a °CT token. Keep prefix words inside the box. Refuse unrelated numbers, large gaps and temperatures outside -100..250. Preserve LEGEND_LINE_RE's role group for ', max' through normalize_temperature_text. Use the parser for diode_forward_voltage._temperatures and diode_legend_color.temperatures_from_source_words.",
}

# Several extensions introduce APIs that do not exist on the starter revision.
# Resolve those imports in the methods that use them so a missing API fails the
# assertion run instead of preventing collection of the entire test module.
DEFER = {
    "finder_caption_side",
    "gate_charge_plot_box",
    "numeric_axis",
    "axis_title_identity",
    "capacitance_validation",
    "transfer_temperature_labels",
}


def regression(rev, selection):
    files, names = h.tests(rev, selection)
    for path, content in files.items():
        if not content:
            continue
        text = content.decode()
        tree = ast.parse(text)
        lines = text.splitlines(keepends=True)
        for node in tree.body:
            if (
                not isinstance(node, ast.ImportFrom)
                or (node.module or "").split(".")[-1] not in DEFER
            ):
                continue
            for idx in range(node.lineno - 1, node.end_lineno):
                lines[idx] = ""
            for fn in ast.walk(tree):
                if not isinstance(fn, ast.FunctionDef) or fn.name not in names:
                    continue
                used = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}
                aliases = [a for a in node.names if (a.asname or a.name) in used]
                if aliases:
                    stmt = ast.unparse(ast.ImportFrom(node.module, aliases, node.level))
                    start = fn.body[0]
                    lines[start.lineno - 1] = (
                        " " * start.col_offset + stmt + "\n" + lines[start.lineno - 1]
                    )
        files[path] = "".join(lines).encode()
    return files, names


_hashes = exp.hashes


def hashes():
    return dict(
        _hashes(),
        **{
            "adapted_holdout.py": h.digest(
                (exp.trial.run.HERE / "adapted_holdout.py").read_bytes()
            )
        },
    )


@contextmanager
def holdout():
    check(
        list(ISSUES) == [name for name, _, _ in CASES] and len(ISSUES) == 8,
        "holdout task list",
    )
    previous = {rev for _, rev, _ in history_cases.CASES + exp.cases.EXTRA}
    check(
        len({rev for _, rev, _ in CASES} - previous) == len(CASES),
        "overlapping revisions",
    )
    with (
        patch.multiple(exp, SEED=SEED, hashes=hashes),
        patch.multiple(exp.cases, ISSUES=ISSUES, EXTRA=CASES, regression=regression),
        patch.object(exp.history, "preflight", return_value=[]),
    ):
        yield


if __name__ == "__main__":
    with holdout():
        exp.main()
