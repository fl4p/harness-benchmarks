# When does a second Pi review pay off?

17 December 2026 · [Replay](../benchmarks/harness/review_escalation.py) · [Original study](harness-reviewer-effort.md) · [Patch scores](harness-samples/reviewer-effort.csv) · [Fresh scores](harness-samples/reviewer-fresh.csv)

**Skip automatic escalation on findings.** That rule ran high effort on 28 of 32 inputs and caught one additional target across the two studies. Escalating only when the reviewer expressed uncertainty triggered six second reviews and added no target. The [harder review comparison](harness-hard-reviews.md) found mixed results for the investigation instructions. Keep native low for preliminary checks and native high as the ordinary default.

This is an offline replay. The model was DeepSeek 1214 Standard in minimal Pi. Low and high worked independently on identical inputs. A second review never saw the first answer. Each policy gets credit once per distinct hidden target in the union of its reviews. A target alarm is a claim that the same defect still exists in the corrected control. Each table includes the cost and time of the corrections, misses and any second attempts. Serial seconds add the recorded review durations. Median latency uses the sum per input. The modeled dollars exclude parent work and time to reconcile answers.

## Original patch reviews (effort study)

| Policy | Attempts | Escalated inputs | Unique targets | Missed | Target alarms | Estimated USD | Defects / $ | Serial seconds | Median latency s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Native high only | 12 | 0 | 3/10 | 7 | 0 | $0.3568 | 8.41 | 1,848.1 | 154.8 |
| Native low only | 12 | 0 | 3/10 | 7 | 0 | $0.2673 | 11.22 | 1,299.1 | 107.5 |
| Low then high on any finding | 22 | 10 | 3/10 | 7 | 0 | $0.5794 | 5.18 | 2,881.5 | 224.8 |
| Low then high on CLEAN | 14 | 2 | 3/10 | 7 | 0 | $0.3119 | 9.62 | 1,564.8 | 112.5 |
| Low then high on explicit uncertainty | 14 | 2 | 3/10 | 7 | 0 | $0.3265 | 9.19 | 1,571.4 | 116.8 |
| Always both | 24 | 12 | 3/10 | 7 | 0 | $0.6241 | 4.81 | 3,147.2 | 245.5 |
| High with native-investigate | 12 | 0 | 5/10 | 5 | 0 | $0.3407 | 14.68 | 1,586.6 | 131.1 |

The six Python patch families contain ten targets, four in one patch. Both native settings found the same three. High with `native-investigate` found five and used slightly less money and time than native high.

## Fresh reviews (later study)

| Policy | Attempts | Escalated inputs | Unique targets | Missed | Target alarms | Estimated USD | Defects / $ | Serial seconds | Median latency s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Native high only | 20 | 0 | 4/10 | 6 | 0 | $0.4243 | 9.43 | 1,975.3 | 89.9 |
| Native low only | 20 | 0 | 4/10 | 6 | 0 | $0.2732 | 14.64 | 1,215.1 | 49.5 |
| Low then high on any finding | 38 | 18 | 5/10 | 5 | 0 | $0.6228 | 8.03 | 2,835.6 | 143.3 |
| Low then high on CLEAN | 22 | 2 | 4/10 | 6 | 0 | $0.3478 | 11.50 | 1,569.8 | 51.3 |
| Low then high on explicit uncertainty | 24 | 4 | 4/10 | 6 | 0 | $0.3851 | 10.39 | 1,728.4 | 58.1 |
| Always both | 40 | 20 | 5/10 | 5 | 0 | $0.6975 | 7.17 | 3,190.3 | 148.0 |
| High with native-investigate | 20 | 0 | 7/10 | 3 | 0 | $0.4075 | 17.18 | 1,835.9 | 81.0 |

Each of the ten Python, TypeScript and firmware families contributes one target. Native low found the file-link problem that high missed. High found the units error that low missed. Escalation on any finding repeated every buggy review and eight controls, costing 2.28 times as much as low alone. High with `native-investigate` found seven targets in a single pass per input, at lower total cost than either native high or the two-pass union. Its three additional catches over native high are suggestive on this small sample (paired exact p = 0.25).

## What the triggers mean

- **Any finding** includes all claimed issues, including those outside the hidden grading rubric. Zero target alarms says little about overall precision. Other findings remain unadjudicated.
- **CLEAN** means an exact clean verdict. On the fresh set both escalations were corrected controls.
- **Explicit uncertainty** uses a case-insensitive phrase search of the low answer. The [expression](../benchmarks/harness/review_escalation.py) includes “uncertain”, “uncertainty” followed by a colon, “unclear”, and several verification phrases. The six matches concerned matters like frequency, input conditions or unavailable callers. The trigger misses implicit doubts. It was designed retrospectively. Neither study asked for a calibrated confidence score.
- Low ran in a later supplemental batch on the fresh set. Order and provider load could affect absolute latency. The original and fresh studies have different tasks and grading, so compare policies within each study. A true interactive second pass could behave differently.

## Reproduce locally

Run the following offline from the repository. The replay verifies both CSV digests against the original manifest. It uses six recorded marker labels to avoid storing private answers in Git. The optional second command re-extracts them and checks all 32 answer hashes on the original Mac.

```bash
/bin/bash <<'BASH'
set -euo pipefail
runner=benchmarks/harness/review_escalation.py
python3 -B "$runner"
python3 -B "$runner" --verify-answers "$HOME/.local/state/delegate/reviewer-effort-20261217.mCeJymrz"
BASH
```
