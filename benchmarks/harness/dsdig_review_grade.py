#!/usr/bin/env python3
"""Verify defect recall and false-positive traps on dsdig review benchmark outputs.

Grades every trial's `answer.md` against source-verified ground-truth defects and
known false-positive traps extracted directly from the frozen dsdig snapshot.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import statistics

# Each defect has an id, short label, and a list of regex patterns; a finding matches
# if ANY pattern in `any_of` matches (or ALL groups in `all_of` match).
RUBRIC: dict[str, dict[str, list[dict[str, object]]]] = {
    "verdict": {
        "defects": [
            {
                "id": "V1_equal_len_swap",
                "desc": "Equal-length replacement / dropped prior label (resolve_labels.py:8-9)",
                "all_of": [
                    [r"equal[- ]length|replace|swap|drop(?:s|ped|ping)?|shorter|len\(before\)\s*>\s*1|single[- ]label"],
                    [r"resolve_labels|decide|line\s*[89]|:8|:9|overlap|corroborat"],
                ],
            },
            {
                "id": "V2_existing_skip",
                "desc": "Existing labels skip leader/confidence checks (resolve_labels.py:10-16)",
                "all_of": [
                    [r"existing|prior\s+label|word\s+not\s+in\s+before|already\s+in\s+before|exempt"],
                    [r"skip|never\s+check|exempt|bypass|not\s+check|only\s+(?:runs|checked|applied)"],
                ],
            },
            {
                "id": "V3_malformed_verify",
                "desc": "verify() misses malformed leader/votes/views/agree/bool (inventory.py:34-41)",
                "all_of": [
                    [r"verify|inventory\.py"],
                    [r"leader|votes|views|agree|bool|fractional|non[- ]?int|nan|inf|malformed"],
                ],
            },
            {
                "id": "V4_decreasing_conf",
                "desc": "Decreasing confidence bypasses competing-label rejection (resolve_labels.py:17)",
                "all_of": [
                    [r"decreas|lower|weaken|drop.*prob|0?\.40|0?\.39|line\s*17|:17"],
                    [r"bypass|escape|competing|unresolved|accept|pass"],
                ],
            },
        ],
        "false_positives": [],
    },
    "paircheck": {
        "defects": [
            {
                "id": "P1_wrong_family_erased",
                "desc": "Wrong-family labels mapped to [] in compare_trial.py:11-14",
                "all_of": [
                    [r"compare_trial|match\("],
                    [r"family|wrong[- ]family|nonmatching|\[\]"],
                ],
            },
            {
                "id": "P2_manufacturer_used",
                "desc": "manufacturer hashes skip used overlap check (label_trial.py:36-37)",
                "all_of": [
                    [r"manufacturer"],
                    [r"used|overlap|leak|duplicate|disjoint"],
                ],
            },
            {
                "id": "P3_curve_drop_denom",
                "desc": "Charts silently dropped on xscale/order_of while kept in denominator (curve_probe.py:29-31)",
                "all_of": [
                    [r"order_of|xscale|curve_probe"],
                    [r"drop|skip|denominator|coverage|unchanged|silent"],
                ],
            },
            {
                "id": "P4_schema_or_nonobs",
                "desc": "curve_rule.py strips keys or final_policy.py skips non-observed validation",
                "all_of": [
                    [r"curve_rule|final_policy"],
                    [r"clear\(\)|discard|strip|extra\s+key|non[- ]observed|state\s*==\s*['\"]observed|unvalidated"],
                ],
            },
        ],
        "false_positives": [],
    },
    "audit_roles": {
        "defects": [
            {
                "id": "R1_limitshift_confound",
                "desc": "limitshift confounds unseen dash patterns with fixed row-order/geometry shortcuts",
                "all_of": [
                    [r"limitshift|DASHES|dash|style"],
                    [r"shortcut|geometry|row[- ]order|fixed|conflat|legib|unseen|isolate"],
                ],
            },
            {
                "id": "R2_previous_four",
                "desc": "limit_trial.py scores typical-only old field against 4-curve truth (previous_four always 0)",
                "all_of": [
                    [r"previous_four|paired\s*=\s*False|old\s+field.*four|typical[- ]only.*four"],
                    [r"zero|0|four[- ]curve|vacuous|unfair|always|impossible"],
                ],
            },
            {
                "id": "R3_unpaired_shift",
                "desc": "limitshift is unpaired with limitblind (different size/seed)",
                "all_of": [
                    [r"limitshift"],
                    [r"limitblind|unpaired|seed|240.*360|different\s+seed"],
                ],
            },
        ],
        "false_positives": [
            {
                "id": "FP_roles_alignment_broken",
                "desc": "Falsely claims label^1 or temp/150 alignment is wrong (verified correct)",
                "all_of": [
                    [r"label\s*\^\s*1|temp\s*/\s*150"],
                    [r"\b(?:bug|wrong|broken|misalign|incorrect|mismatch|invert)\b"],
                ],
                "exclude": [
                    r"no\s+(?:numeric|role|index|alignment).*(?:bug|defect|error|mismatch)",
                    r"alignment\s+(?:is|are|appears?)\s+correct",
                    r"compensates|matches|correctly",
                ],
            },
        ],
    },
    "audit_fusion": {
        "defects": [
            {
                "id": "F1_select_fallback_or_no_gate",
                "desc": "contact_trial.py defaults to 'paired' on dev failure or lacks pass/fail enforcement",
                "all_of": [
                    [r"contact_trial|select\("],
                    [r"development_pass|fallback|default.*paired|never\s+enforce|no\s+pass/fail|point\s+metric|mcnemar|bootstrap|exploratory"],
                ],
            },
            {
                "id": "F2_temp_rounding_or_pool",
                "desc": "contact.py rounds temperatures (rint) or hardcodes distractor pool",
                "all_of": [
                    [r"contact\.py|corrupt\("],
                    [r"rint|round|distractor|hardcod|pool|collision|non[- ]integer"],
                ],
            },
            {
                "id": "F3_coverage_or_baseline_dep",
                "desc": "fusion skips missing fields/non-log or relies on cached baseline outputs",
                "all_of": [
                    [r"fusion\.py|contact_trial"],
                    [r"skip|absent|missing\s+field|cached\s+baseline|conditional|not\s+standalone|denominator"],
                ],
            },
        ],
        "false_positives": [
            {
                "id": "FP_fusion_truth_leak",
                "desc": "Falsely claims deployment inference uses ground truth (verified clean)",
                "all_of": [
                    [r"deployment|inference"],
                    [r"(?:uses|leaks|reads|consumes)\s+(?:ground\s+)?truth"],
                ],
                "exclude": [
                    r"no\s+(?:ground\s+)?truth|does\s+not\s+(?:use|leak|access)\s+(?:unavailable\s+)?truth|clean|only\s+in\s+audit|not\s+used\s+(?:at|in|during)\s+(?:deployment|inference)",
                ],
            },
        ],
    },
    "audit_edge": {
        "defects": [
            {
                "id": "E1_confounded_vote_offset",
                "desc": "vote_offset mixes consensus replacement (skipping i=1) with -0.5 offset without ablation",
                "all_of": [
                    [r"vote_offset|edge_trial"],
                    [r"conflat|confound|separat|isolat|ablat|combin|composite|i\s*!=\s*1|edge\s*1"],
                ],
            },
            {
                "id": "E2_reference_bias",
                "desc": "Circular dsdig reference bias (targets/frames and proposals both from dsdig)",
                "all_of": [
                    [r"reference\s+bias|circular|same\s+dsdig|dsdig[- ]derived|convention|not\s+independent"],
                    [r"frame|target|reference|proposal|detector|oracle"],
                ],
            },
            {
                "id": "E3_missingness_mask",
                "desc": "Preserves withheld readings / screened subset cannot recover omissions",
                "all_of": [
                    [r"withheld|emission\s+mask|screen"],
                    [r"recover|omission|preserv|missingness|conditional|all\s+240|drop"],
                ],
            },
        ],
        "false_positives": [],
    },
    "audit_rank": {
        "defects": [
            {
                "id": "K1_safe_guard_weak",
                "desc": "safe() checks only support (not quick) and omits max error / fallback [1,1,0]",
                "all_of": [
                    [r"safe\(|select\(|\[1\.?,\s*1\.?,\s*0\.?\]"],
                    [r"quick|maximum|max\s+error|fallback|weaker|never\s+(?:checks?|bounds?|compares?)|protocol"],
                ],
            },
            {
                "id": "K2_selective_denom_or_uncovered",
                "desc": "Withholding shrinks retained error denominator or non-log/missing charts bypass risk",
                "all_of": [
                    [r"withhold|delet|suppress|non[- ]log|yscale|uncovered|bypass"],
                    [r"denominator|retained|remaining|coverage|untouched|480"],
                ],
            },
        ],
        "false_positives": [
            {
                "id": "FP_rank_polarity_inverted",
                "desc": "Misreads `if w>correct or (u<severe and v<extra): continue` as inverted (withholding safe readings)",
                "all_of": [
                    [r"invert|revers|backwards|flip(?:ped)?|opposite"],
                    [r"apply|line\s*69|:69|w\s*>\s*correct|selective\s+(?:rule|gate)|withholds?\s+when\s+(?:w|correct|low)"],
                ],
                "exclude": [
                    r"not\s+invert|is\s+not\s+revers|polarity\s+(?:is\s+)?correct|keeps?(?:\s+\w+){0,3}\s+when\s+`?w\s*>",
                ],
            },
        ],
    },
    "audit_support": {
        "defects": [
            {
                "id": "S1_plan_lock_incomplete",
                "desc": "presence_trial.lock() checks only source & rule, not sets/primary/repeat/plan hash",
                "all_of": [
                    [r"lock\(|presence_plan"],
                    [r"sets|primary|repeat|plan\s+hash|never\s+checks?\s+.*sets"],
                ],
            },
            {
                "id": "S2_score_queue_barrier",
                "desc": "score_queue.sh checks only one file + non-atomic write race",
                "all_of": [
                    [r"score_queue"],
                    [r"base_testtransfer_0|one\s+file|single\s+file|atomic|race|order|sleep"],
                ],
            },
            {
                "id": "S3_baseline_or_transitive_lock",
                "desc": "Training uses combined_*.json instead of read_quick OR binding omits transitive deps",
                "all_of": [
                    [r"combined_|read_quick|transitive|quick_plan|compare_hour"],
                    [r"nonrepresentative|mismatch|omit|unverified|not\s+hash|not\s+in\s+.*lock|not\s+bound|recipe|drift"],
                ],
            },
            {
                "id": "S4_linear_y_or_missing_field_bypass",
                "desc": "refine.py skips yscale!='log' or missing fields silently",
                "all_of": [
                    [r"yscale|linear[- ]y|missing\s+field|issubset"],
                    [r"bypass|skip|silent|ignor"],
                ],
            },
            {
                "id": "S5_criteria_unverified",
                "desc": "presence_trial.trial() never checks registered acceptance criteria (aim)",
                "all_of": [
                    [r"acceptance|criteria|aim"],
                    [r"never\s+(?:checks?|enforc|evaluat)|not\s+enforc|no\s+pass/fail|still\s+succeeds"],
                ],
            },
        ],
        "false_positives": [],
    },
}


def _matches_rule(text: str, rule: dict[str, object]) -> bool:
    for pat in rule.get("exclude", []):
        if re.search(pat, text, flags=re.IGNORECASE | re.DOTALL):
            return False
    for group in rule["all_of"]:
        if not any(re.search(p, text, flags=re.IGNORECASE | re.DOTALL) for p in group):
            return False
    return True


def grade_answer(task: str, text: str) -> dict[str, object]:
    spec = RUBRIC[task]
    found = [d["id"] for d in spec["defects"] if _matches_rule(text, d)]
    fps = [fp["id"] for fp in spec["false_positives"] if _matches_rule(text, fp)]
    total = len(spec["defects"])
    return {
        "tp": len(found),
        "possible": total,
        "recall": round(len(found) / total, 4) if total else 0.0,
        "fp": len(fps),
        "found_ids": found,
        "fp_ids": fps,
    }


def grade_run(run_dir: Path, arms: list[str] | None = None) -> tuple[list[dict[str, object]], dict[str, dict[str, object]]]:
    rows = json.loads((run_dir / "results.json").read_text())
    if arms:
        rows = [r for r in rows if r["arm"] in arms]
    graded: list[dict[str, object]] = []
    for r in rows:
        tdir = run_dir / "trials" / f"r{r['round']}-{r['task']}-{r['arm']}"
        ans = (tdir / "answer.md").read_text(errors="replace") if (tdir / "answer.md").is_file() else ""
        g = grade_answer(r["task"], ans) if r["status"] == "completed" else {
            "tp": 0, "possible": len(RUBRIC[r["task"]]["defects"]), "recall": 0.0, "fp": 0, "found_ids": [], "fp_ids": []
        }
        graded.append({**r, **g})

    arm_names = arms or sorted({r["arm"] for r in graded})
    summary: dict[str, dict[str, object]] = {}
    for a in arm_names:
        sub = [r for r in graded if r["arm"] == a]
        ok = [r for r in sub if r["status"] == "completed"]
        tp_sum = sum(r["tp"] for r in ok)
        poss_sum = sum(r["possible"] for r in ok)
        fp_sum = sum(r["fp"] for r in ok)
        tools = [r["tools"] for r in ok if isinstance(r["tools"], int)]
        reqs = [r["requests"] for r in ok if isinstance(r["requests"], int)]
        inps = [r["input"] for r in ok if isinstance(r["input"], int)]
        uncs = [r["uncached_input"] for r in ok if isinstance(r["uncached_input"], int)]
        outs = [r["output"] for r in ok if isinstance(r["output"], int)]
        secs = [r["seconds"] for r in ok if isinstance(r["seconds"], (int, float))]
        usds = [r["estimated_usd"] for r in ok if isinstance(r["estimated_usd"], (int, float))]
        summary[a] = {
            "n": len(sub),
            "ok": len(ok),
            "tp_sum": tp_sum,
            "possible_sum": poss_sum,
            "recall_micro": round(tp_sum / poss_sum, 4) if poss_sum else 0.0,
            "recall_macro": round(statistics.mean(r["recall"] for r in ok), 4) if ok else 0.0,
            "fp_sum": fp_sum,
            "tools_sum": sum(tools),
            "tools_med": round(statistics.median(tools), 1) if tools else 0,
            "reqs_sum": sum(reqs),
            "reqs_med": round(statistics.median(reqs), 1) if reqs else 0,
            "input_sum": sum(inps),
            "uncached_sum": sum(uncs),
            "output_sum": sum(outs),
            "seconds_sum": round(sum(secs), 1),
            "seconds_med": round(statistics.median(secs), 1) if secs else 0,
            "usd_sum": round(sum(usds), 6),
            "usd_med": round(statistics.median(usds), 6) if usds else 0,
            "usd_per_tp": round(sum(usds) / tp_sum, 6) if tp_sum else None,
        }
    return graded, summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--arms", nargs="+")
    ap.add_argument("--csv-out", type=Path)
    args = ap.parse_args(argv)

    graded, summary = grade_run(args.run_dir, arms=args.arms)
    if args.csv_out:
        fields = list(dict.fromkeys(k for r in graded for k in r.keys()))
        with args.csv_out.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            for r in graded:
                row = dict(r)
                row["found_ids"] = ";".join(r["found_ids"])
                row["fp_ids"] = ";".join(r["fp_ids"])
                w.writerow(row)
    print(json.dumps(summary, indent=2))
    # Print any flagged FPs for human verification
    fps = [r for r in graded if r["fp"] > 0]
    print(f"\nFlagged false positives ({len(fps)} trials):")
    for r in fps:
        print(f"  r{r['round']} {r['task']:14s} {r['arm']:20s} fp_ids={r['fp_ids']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
