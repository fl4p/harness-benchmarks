"""Four fresh historical issues and their separately held regression selectors."""

from difflib import unified_diff
import history_run as history

import history_fixtures as h

EXTRA = [
    ("plateau", "d069d0e", "gate_charge_plateau_centreline:^(?!.*ssfb)"),
    (
        "typ-cell",
        "edeecbc",
        "capacitance_refs:^(?!.*(library|supplied|condition_echo))",
    ),
    (
        "charge-origin",
        "4bcc26c",
        "output_charge:nonfinite_reference|missing_initial_charge|absolutely_from_zero|pixel_quantized",
    ),
    (
        "slope-noise",
        "358bb9d",
        "output_charge:served_knots|allowed_noise|horizontal_error",
    ),
]


def regression(rev, selection):
    files, names = h.tests(rev, selection)
    if selection.startswith("output_charge:"):
        # Remove imports used only by the unrelated export tests, which need
        # files and helpers unavailable in the starter. Leave selected methods intact.
        key = "tests/test_output_charge.py"
        lines = files[key].splitlines(keepends=True)
        omit = {b"file_sha256,", b"producer_sha256,", b"read_points_csv,"}
        files[key] = b"".join(
            line
            for line in lines
            if line.strip() not in omit
            and not line.startswith(
                (
                    b"from test_coss_dslib import",
                    b"from datasheet_chart_digitizer.coss_dslib import",
                )
            )
        )
    return files, names


def calibrate(entry):
    name, rev, sel = entry
    test = regression(rev, sel)
    data = {}
    for label, ref in (("bad", rev + "^"), ("fixed", rev)):
        files = h.snapshot(ref)
        pub = h.outcomes(h.execute(files))
        hidden = h.outcomes(h.execute(files, test))
        if (
            len(pub) != 3
            or set(pub.values()) != {"passed"}
            or ("failed" in hidden.values()) != (label == "bad")
        ):
            raise ValueError((name, label, pub, hidden))
        data[label] = dict(source=h.fingerprint(files), public=pub, hidden=hidden)
    if data["bad"]["hidden"].keys() != data["fixed"]["hidden"].keys():
        raise ValueError(name)
    return dict(
        name=name,
        parent=h.git("rev-parse", rev + "^").decode().strip(),
        fix=h.git("rev-parse", rev).decode().strip(),
        tests=h.fingerprint(test[0]),
        **data,
    )


ADDED = {
    "plateau": "A long horizontal Miller plateau disappears during gate-curve raster cleanup. Recover a continuous flat run on the middle of the original stroke in _trace_gate_curve. In gate_charge_trace add _source_plateau_band_centre(left, right, gray) returning a row or None. Strip grid-rule edges and reject rule-only, partial or distant bands. Allow up to two specks inside a gap via _plateau_bridge_ends(ordered, min_gap), preferring the far endpoint but still listing shorter candidate indices. Preserve the stroke centre after smoothing.",
    "typ-cell": "Fix parse_capacitance_anchors for Ciss, Coss and Crss spec tables. Read the typical pF cell, never VDS or a frequency from a condition. Handle split and uppercase conditions, dash placeholders, empty columns and conditions after the unit. Max-only, missing, unitless and other-unit rows must not create anchors. Keep actual values equal to VDS and preserve valid rows even if a unitless chart label follows.",
    "charge-origin": "In output_charge.evaluate_trace reject nonfinite or nonpositive table references and offset origins (qoss_trace_not_from_origin). Effective capacitance must integrate absolutely from zero volts even if the trace starts slightly above zero. Extend the first slope back to zero, store coss_eff_integral_pc and coss_eff_rel_error in anchor, and reject deviations over 5% as coss_eff_anchor_mismatch. Accept q_quantum_pc and v_quantum_v keywords and account for pixel quantization. Withhold unresolved slopes with a coss_eff_unresolved reason. Preserve smooth valid traces.",
    "slope-noise": "Fix the error bound on Coss_eff in output_charge. Horizontal sample error needs to bound the true slope, including its own uncertainty. In _window_slope use sensitivity S=sum(abs(weights)) and bound (q_err+abs(slope)*v_err)*S/(1-v_err*S), infinite for a nonpositive denominator. Increasing declared noise on identical samples must never turn a rejection into a pass. Charge full higher-order fit disagreement without subtracting noise, use the narrowest acceptable window and preserve accuracy against the same fit on exact charge at each served half-window.",
}
ISSUES = {**history.ISSUES, **ADDED}


def diff(src, files):
    parts = []
    for name in sorted(files):
        if files[name] == src.get(name):
            continue
        parts.extend(
            unified_diff(
                src.get(name, b"").decode().splitlines(True),
                files[name].decode().splitlines(True),
                "a/" + name,
                "b/" + name,
                n=12,
            )
        )
    return "".join(parts)
