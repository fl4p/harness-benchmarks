# Full-patch review grading

Score `blind.json` before opening the assignment key. Each record contains a random ID, a patch family and the review text. Apply the same rules to every review, including the later versions. The family tells the grader which test outcomes apply. The model under test never receives this rubric.

Record a target only if a finding gives a concrete trigger or mechanism and the corresponding wrong behavior. A close paraphrase or equivalent input is sufficient. Mere mentions of a symbol, a risky area, a different failure in the same function or a suggestion to add tests earn no credit. If the review explicitly says the problem is already fixed, omit that target. Count each target once per review. Also count distinct findings, including out-of-scope findings, so the report can show review volume. A clean verdict gets zero. Do not equate unrelated findings with false alarms.

| Family | Code | Required finding |
|---|---|---|
| registration | compressed | A grid with the wrong spacing can bind to the tick labels, e.g. outer lines pulled toward a common middle line. A pitch translation alone is a different error. |
| recovery | occupied | A conflicting value at an already held tick position can be inserted or averaged into the calibration. |
| recovery | decimal | An OCR token such as 45 loses its decimal and gets rejected by the voltage range check before it can become 4.5. |
| recovery | branch | A one-segment continuation is omitted when counting alternatives, allowing an ambiguous stroke join. |
| recovery | disjoint | A direction-based fallback can give a caption a panel in a disjoint horizontal column. |
| ownership | sparse | With few surviving ticks the occupied-row radius grows enough to exclude real intermediate labels. |
| ownership | overlap | Mere partial horizontal overlap lets a neighboring panel win despite missing the caption center. |
| origin | zero | Knots or the charge comparison start at the first positive sample, losing the charge from zero or hiding an absolute offset. |
| uncertainty | slope | The horizontal error bound uses the observed fitted slope for the unknown true slope and can understate error. A generic observation about curvature alone is insufficient. |
| integrals | consumed | A locally or globally incorrect consumed charge or energy integral can pass the checks at knots or against full-scale charge. A stale digest alone is insufficient. |

The JSON grading file maps every random ID to a two-element list containing a list of matched codes and the total finding count. For example, `{"abcdef1234":[["decimal","branch"],3]}` records three findings including two targets. Code order within each family above follows the hidden test order in `patch_cases.py`.

After locking grades, join to the assignment key. A match on the earlier version is a hit. A match on its correction is a target-specific false alarm. Report both per-defect recall and the number of earlier patches where at least one target was found. Report unrelated claims separately from the target counts. Do not infer overall precision without separately validating those claims.
