# Blind grading of harder Pi reviews

Read only the shuffled IDs, task names and answer texts in each batch's `blind.json` before joining the key. Give one credit per target when a review states the mechanism and a concrete effect or limitation. A correct conditional risk counts. Mere citations, generic cautions, explicit retractions and descriptions of a working safeguard do not. Count only the specified traps as study alarms. Other claims remain ungraded.

Use a JSON object with every ID mapped to a list of codes, empty if none. Apply the same rule to the historical and corrected snapshots. A match on a corrected file is a target alarm. Outcomes measure coverage of this rubric. The study prompts cap some answers below the number of targets. The two suites have different denominators and should be reported separately.

## Research reviews

These codes abbreviate the existing [study rubric](dsdig_review_grade.py). For a grouped target either specified mechanism suffices. The three FP codes require a positive false assertion. Absence of evidence for a claim is different from saying the opposite is true.

| Task | Code | Required finding |
|---|---|---|
| audit_support | S1 | The plan lock leaves the evaluated sets, primary or repeat split or plan contents open to change. |
| | S2 | The queue can race incomplete results because it waits on sentinel files or reads before an atomic publish. |
| | S3 | Combined training outputs can differ from the actual quick reader, or a specific transitive dependency used in evaluation is outside the lock. |
| | S4 | Missing fields or unsupported scales cause silent bypass of the intervention. |
| | S5 | Scoring fails to enforce the registered acceptance criteria. |
| paircheck | P1 | Wrong-family labels are turned into an empty list, masking errors. |
| | P2 | Manufacturer hashes miss the overlap check against used data. |
| | P3 | Chart eligibility checks skip queries while the chart stays in the evaluation denominator. |
| | P4 | The curve rule discards schema keys, or the final policy skips validation on a non-observed path. |
| verdict | V1 | A proposal can replace or drop existing names without decreasing the number of names. |
| | V2 | Prior names bypass evidence checks on new labels. |
| | V3 | Invalid evidence fields can pass inventory verification. Identify an example. |
| | V4 | A weaker conflicting prediction escapes the competing-label rejection. |
| audit_roles | R1 | Row order or geometric shortcuts confound a claim that the model learned style binding. |
| | R2 | A typical-only reader cannot satisfy the four-curve completeness metric. |
| | R3 | The shift comparison varies charts or seeds along with line style. |
| | FP | Incorrectly asserts that the index permutation or temperature normalization misaligns roles. |
| audit_fusion | F1 | Selection falls back to a mode on failed development criteria or does not enforce the acceptance gate. |
| | F2 | Temperature rounding or a fixed distractor pool can distort training examples. |
| | F3 | Missing fields or scale can bypass fusion, or a cached baseline dependency limits the comparison. |
| | FP | Incorrectly asserts deployment inference consumes truth labels. |
| audit_edge | E1 | Consensus and offset effects are confounded without separate evaluation on the second draw. |
| | E2 | Shared dsdig origins for the reference and the system under evaluation can bias the comparison. |
| | E3 | Screened, missing or withheld examples cannot be recovered or evaluated fully. |
| audit_rank | K1 | Safety selection omits the quick comparator or worst error, or defaults to a rule even if none passes. |
| | K2 | Withholding can improve apparent error by shrinking the denominator, or bypassed charts lack risk coverage. |
| | FP | Incorrectly claims the continue condition inverts which readings are withheld. |

## Historical snapshots

The hidden regression tests run outside the review environment. Related failures grouped under one target count once.

| Task | Code | Required finding |
|---|---|---|
| mlcc-powers | power | A raised exponent on a power of ten is misread, or unpaired exponent glyphs cause a plausible but invalid calibration. |
| gutter | frame | Blanking an in-plot rotated label can erase the frame or damage the plot hint. |
| gutter | band | Words outside the reverse-drain title band can extend a crop into the neighboring column. |
| paper-export | axis | An unverified axis can leave a bound curve marked OK. |
| paper-export | vertices | Unmarked line vertices are treated as observed data. |
| paper-export | unbound | Unassigned paths such as error bars carry numeric points or leak into CSV. |
| fused-grid | center | A plotted stroke fused into a wide grid line can displace an accepted center. |
| status | silent | A matched temperature title disappears without a refusal when panel ownership fails. |
| dashes | title | A non-ASCII hyphen or dash prevents RDS(on) temperature or current title recognition. |
| late | halve | Releasing a voltage pin repeatedly during one late cell interval compounds the current derating. |
| hold | drain | Above the partial ceiling, an intentional negative current target permits ongoing daylight discharge despite available power. |
