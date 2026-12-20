"""Pure summary of paired Pi second-review decisions on flagged issues.

Each row describes one task: ``initial`` and ``revised`` are the verified
outcomes of the original and saved targeted patches, while ``standard`` and
``evidence`` are the review decisions (``flag``, ``clear`` or ``unknown``)
under each policy.  Only a ``flag`` routes the task to ``revised``; any other
decision keeps ``initial``.  The module performs no resampling or I/O.
"""

from repair_effort_stats import exact_p

POLICIES = ("standard", "evidence")
DECISIONS = ("flag", "clear", "unknown")
FIELDS = ("task", "initial", "revised", "standard", "evidence")


def _validate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a nonempty list of dicts")
    seen = set()
    clean = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{index}] must be a dict")
        missing = [field for field in FIELDS if field not in row]
        if missing:
            raise ValueError(f"rows[{index}] missing fields {missing}")
        task = row["task"]
        if not isinstance(task, str) or not task.strip():
            raise ValueError(f"rows[{index}][task] must be a nonempty string")
        if task in seen:
            raise ValueError(f"duplicate task {task!r}")
        seen.add(task)
        for field in ("initial", "revised"):
            if type(row[field]) is not bool:
                raise ValueError(f"rows[{index}][{field}] must be a bool")
        for policy in POLICIES:
            if row[policy] not in DECISIONS:
                raise ValueError(f"rows[{index}][{policy}] must be one of {DECISIONS}")
        clean.append(
            (
                task,
                row["initial"],
                row["revised"],
                row["standard"],
                row["evidence"],
            )
        )
    return clean


def _paired(evidence, standard):
    gains = sum(e and not s for e, s in zip(evidence, standard))
    losses = sum(s and not e for e, s in zip(evidence, standard))
    return {"gains": gains, "losses": losses, "p_exact": exact_p(gains, losses)}


def summarize(rows):
    """Return per-policy counts and paired evidence-vs-standard comparisons."""
    clean = _validate(rows)
    policies = {}
    for policy in POLICIES:
        flags = 0
        unknowns = 0
        flagged_initial_failures = 0
        flagged_initial_passes = 0
        recoveries = 0
        regressions = 0
        missed_possible_recoveries = 0
        final_passes = 0
        for _, initial, revised, standard, evidence in clean:
            decision = standard if policy == "standard" else evidence
            flagged = decision == "flag"
            if flagged:
                flags += 1
                if initial:
                    flagged_initial_passes += 1
                else:
                    flagged_initial_failures += 1
            if decision == "unknown":
                unknowns += 1
            final = revised if flagged else initial
            if final and not initial:
                recoveries += 1
            if initial and not final:
                regressions += 1
            if not initial and revised and not flagged:
                missed_possible_recoveries += 1
            if final:
                final_passes += 1
        policies[policy] = {
            "flags": flags,
            "unknowns": unknowns,
            "flagged_initial_failures": flagged_initial_failures,
            "flagged_initial_passes": flagged_initial_passes,
            "recoveries": recoveries,
            "regressions": regressions,
            "missed_possible_recoveries": missed_possible_recoveries,
            "final_passes": final_passes,
        }

    standard_flags = []
    evidence_flags = []
    standard_final = []
    evidence_final = []
    for _, initial, revised, standard, evidence in clean:
        s_flagged = standard == "flag"
        e_flagged = evidence == "flag"
        standard_flags.append(s_flagged)
        evidence_flags.append(e_flagged)
        standard_final.append(revised if s_flagged else initial)
        evidence_final.append(revised if e_flagged else initial)

    return {
        "policies": policies,
        "comparisons": {
            "accepted_flags": _paired(evidence_flags, standard_flags),
            "final_passes": _paired(evidence_final, standard_final),
        },
    }
