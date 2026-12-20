# Does a second FreeHand reviewer catch what Astra misses?

**Keep Astra as the default.** DeepSeek was the only reviewer to add a defect. The two together found 7 of 10 distinct defects and 12 of 20 repeated targets, up from Astra’s 6 and 11. That one gain cost an estimated $2.71 across 24 additional reviews and occurred in a session that exceeded the requested tool budget. I would test DeepSeek on fresh OCR and calibration patches before making it a routine second pass.

## Results

| FreeHand reviewer and effort | Hits / 20 assigned | Hits / answered targets | Distinct / 10 | Earlier patches hit / 12 | Additional defects | Median seconds | Cost for 24 attempts |
|---|---:|---:|---:|---:|---:|---:|---:|
| GPT-6.3 Astra medium, archived | 11 | 11/20 | 6 | 9 | — | 47.4 | $7.65 |
| DeepSeek V4.1 Flash 1214 Ultrafast max | 7 | 7/20 | 5 | 4 | 1 | 55.9 | $2.71 |
| Claude Opus 5.5 medium | 4 | 4/20 | 2 | 4 | 0 | 93.4 | $8.29 |
| GPT-6 Luna medium | 2 | 2/20 | 1 | 2 | 0 | 19.7 | $0.067 |
| GLM-5.3-Flash high | 2 | 2/16 | 1 | 2 | 0 | 237.0 | ≥$0.77 |

DeepSeek’s second OCR review explained how a second read at the same row can contribute a conflicting value within a tenth of the tick step. Astra missed that defect on both attempts. DeepSeek also missed it the first time. Across both rounds the pair cost $10.36, about 35% more than Astra alone. The extra 24 reviews produced 61 findings, including repeats and unrelated issues. Those would need triage.

| Target | Astra | DeepSeek | Opus | Luna | GLM |
|---|---:|---:|---:|---:|---:|
| Compressed grid spacing | 2 | 0 | 0 | 0 | 0 |
| Conflicting value on occupied OCR row | 0 | 1 | 0 | 0 | 0 |
| Decimal lost before range check | 2 | 2 | 0 | 0 | 2 |
| Single-segment branch missed | 2 | 2 | 2 | 0 | 0 |
| Caption bound to disjoint column | 0 | 0 | 0 | 0 | 0 |
| Sparse labels block valid fills | 2 | 1 | 2 | 0 | 0 |
| Partial overlap despite missing caption center | 0 | 0 | 0 | 0 | 0 |
| Missing initial charge | 2 | 1 | 0 | 2 | 0 |
| Fitted slope understates uncertainty | 1 | 0 | 0 | 0 | 0 |
| Consumed charge or energy error | 0 | 0 | 0 | 0 | 0 |

Counts include both assigned attempts per defect. GLM timed out twice on initial charge and once each on uncertainty and consumed integrals. The remaining seven GLM timeouts were on corrections.

All reviewers missed three defects. The next comparison should test whether a reviewer can reproduce them on small examples, including a caption far outside a panel’s column, a caption whose edge barely overlaps another panel, and a narrow capacitance spike that changes local charge or energy while total charge stays close. Keep those examples hidden when measuring general review, then validate any promising strategy on unused patch families.

## False alarms and instruction following

| Reviewer | Target alarms / answered control targets | Findings on corrections | Findings overall | Timeouts / 24 | Tool calls per attempt | Over 12 calls |
|---|---:|---:|---:|---:|---:|---:|
| Astra | 0/20 | 54 | 107 | 0 | 4–11 | 0 |
| DeepSeek | 0/20 | 33 | 61 | 0 | 8–18 | 4 |
| Opus | 0/20 | 19 | 42 | 0 | 4–13 | 2 |
| Luna | 0/20 | 5 | 12 | 0 | 2–11 | 0 |
| GLM | 0/10 | 0 | 7 | 11 | 8–34 | 20 |

The DeepSeek review that found the occupied row used 13 Bash calls. Calls 3 and 4 inspected the OCR code. Call 13 searched for caption and frame helpers. We cannot know what answer it would have returned at a hard limit. Discarding every review over 12 calls removes the only gain over Astra. Grouped shell instructions count as one tool call.

Some GLM sessions tried to import project code or run numerical checks. The project import failed on missing NumPy, the sandbox blocked temporary file creation, and one reviewer successfully simulated window counts with standard Python. The source hashes stayed unchanged. Eight answers included commentary before a final `CLEAN`. I counted those as clean verdicts. One rambling response proposed two issues without formatting a final list. I counted both as unrelated findings.

**Borderline findings** included a wrong nearby grid without a spacing mechanism, a neighboring chart without a disjoint horizontal column, an initial-charge offset on the integral correction, and rounding just above the corrected integral threshold. None identified the assigned test’s failure mechanism. In particular a 1.00004 tolerance ratio rounded to 1 is different from accepting a large energy error because only the full-scale charge was checked.

## How to read the comparison

Each reviewer got six historical dsdig production patches and their six corrections twice. The six earlier patches contain ten reproduced defects. Four are concentrated in the OCR and stroke recovery patch. Each model therefore had 20 opportunities on earlier versions and 20 corresponding checks on corrections. Repetitions measure consistency, with only ten distinct defects in one project. Some patches overlap.

I reused the 24 FreeHand Astra sessions from the [harness comparison](harness-patch-review.md), including that study’s replacement sessions after host sleep. The other four reviewers ran later on the same fixtures, with a different shuffled order in each of two rounds, six simultaneous clients and a fresh session per assignment. Times reflect provider load at different times. Costs use the [local rate card](harness-costs.md) on recorded usage, including reasoning, cache reads and reported writes. They are API-equivalent estimates. Astra costs cover its scored sessions only.

The [runner](../benchmarks/harness/patch_models.py) repeated the hidden tests before launch. The same ten tests failed by assertion on the earlier versions and passed on the corrections. Source, diff, test outcomes, prompt, grading rubric, rate card and shared runner hashes matched the Astra archive. Reviews ran through FreeHand 0.1.3 with the existing default effort for each route. DeepSeek and GLM used Fireworks, Luna used the Codex subscription route and Opus used the Anthropic subscription shim. The trace checks verify the client’s requests, including model, effort and prompt. They cannot establish how an upstream service routed a request.

I graded the answers as they arrived using the [existing rubric](../benchmarks/harness/patch-grading.md). I saw the patch family, random ID and text without model or version labels. Writing style, time of arrival and code details can suggest an assignment. A single grader made these judgments. I locked grades before joining the results to the model schedule. A hit requires both a concrete trigger and the target behavior. A matching claim on the corresponding correction counts as a target-specific false alarm. Other findings need separate validation and cannot establish overall precision.

The deadline was 240 seconds per assignment. A timeout contributes zero hits to scheduled recall, has no verdict and contributes no observation to the control alarm denominator. I counted only completed calls for cost, so models with timeouts have lower-bound estimates. The median wall time includes timed-out attempts. The prompt requested up to twelve inspection commands and five findings. Only the deadline and the read-only, offline shell sandbox were enforced by the runner.

## Reproduction

Run these commands from the repository root. The first replays the redacted [results](harness-samples/patch-models.csv) using the [manifest](harness-samples/patch-models-manifest.json) and the [Astra archive](harness-samples/patch-review.csv). The second runs the offline unit tests. The third rebuilds the twelve source trees and checks the hidden tests using the dsdig checkout and its Python environment.

```bash
python3 -B benchmarks/harness/patch_models_score.py --report docs/harness-samples/patch-models.csv
python3 -B -m unittest discover -s benchmarks/harness -p 'test_patch_models.py'
python3 -B benchmarks/harness/patch_models.py
```

A fresh live run consumes quota and requires the [macOS model setup](../benchmarks/harness/README.md#model-and-harness-setup). Keep raw logs, session files and grades in the private directory printed by the runner. Set `root` to that directory. If round one stops after client deadlines, the continuation command runs only the unstarted second round. Skip it when both rounds are complete.

```bash
caffeinate -i python3 -B benchmarks/harness/patch_models.py --live
caffeinate -i python3 -B benchmarks/harness/patch_models_continue.py "$root" --live
python3 -B benchmarks/harness/patch_models_score.py --blind "$root"
```

Grade the completed answers in `blind.json` and save the ID mapping as `grades.json`. The [scorer](../benchmarks/harness/patch_models_score.py) repeats the audit before joining the grades and writing the shareable CSV and manifest.

```bash
python3 -B benchmarks/harness/patch_models_score.py --score "$root"
```

## Validation notes

1. A missing assignment, incomplete trace, invalid usage or missing grade stops scoring. The only unanswered status accepted here is a recorded deadline with one outstanding request.
2. Tests reject a single missing row, a missing round, an empty table, duplicates, negative counts, nonfinite durations and substituted prices.
3. The audit verified 1,161 requests across all 96 new sessions, including 11 interrupted calls. The client logs showed diff inspection. The tests were run independently in the dsdig environment.
4. The manifest fingerprints the runner, shared dependencies, scorer, continuation script, fixtures, baseline CSV and scored output. The archived report checks these before recalculating prices and comparisons.
5. The second round used the original schedule after the runner stopped at the first-round timeouts. No failed session was replaced or given a clean grade. Nothing was cached as a verified verdict.
6. Each timeout retains the price of its completed calls and a blank findings field. No cost is inferred for the outstanding call.
7. The ten historical regressions failed on their earlier versions. Synthetic scorecards also exercise duplicate attempts, mislabeled timeouts, an extra repeated hit and a genuinely new defect.
8. The comparison counts matched failures. Changing warning volume alone cannot produce a hit. Rebuilding the blind file took 7.75 seconds and auditing again during the score join took 6.96 seconds.
