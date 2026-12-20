# Where Pi saved time on the dsdig repairs

16 December 2026 · [Paired benchmark](harness-fleet.md) · [Bash batching experiment](harness-batching.md) · [Per-draft counts](harness-samples/transcript-analysis.csv)

**Pi reached its first edit in fewer model turns and used fewer edit attempts overall.** The first pattern explains most of the request gap. What happened after the first edit explains half of the modeled cost gap. This analysis covers the 72 matched pairs before the independent review.

## Where the extra requests went

| Response that produced… | Pi requests | FreeHand requests | Extra FreeHand output tokens | Extra FreeHand cost |
|---|---:|---:|---:|---:|
| Tools before the first apparent source edit | 662 | 914 | 176,317 | $0.228 |
| The first edit | 72 | 72 | 147,997 | $0.084 |
| A later edit | 110 | 165 | 101,125 | $0.124 |
| Other tools after the first edit | 296 | 367 | 152,156 | $0.184 |
| Final answer | 72 | 72 | −4,025 | −$0.001 |
| **Total** | **1,212** | **1,590** | **573,570** | **$0.619** |

Before the first edit, FreeHand made 82 more Bash calls (1,052 vs 970) but needed 252 more completed model responses. Pi grouped more calls per response. Pi took fewer pre-edit turns on 20 of the 24 issues after summing each issue’s three repetitions. FreeHand took fewer on three and one tied.

**The first edit also cost more at the same request count.** FreeHand generated 613,449 reasoning tokens on these responses versus Pi’s 465,121. The remaining output was nearly identical, 144,217 versus 144,548. The provider reports token counts. These do not identify what triggered additional reasoning.

The final source changes covered 130 files for Pi and 134 for FreeHand, counting each draft separately. Pi used 182 apparent edit calls against FreeHand’s 237. Pi mentioned `./check` in the first edit turn 46 times versus 35, and 32 Pi drafts had just one apparent edit call versus 21 for FreeHand. Among 36 pairs where both drafts passed and changed the same number of files, the respective edit counts were 73 and 98. A later write may be planned, a refinement or a repair.

## Three pairs where both drafts passed

| Pair | What the tools show | Pi / FreeHand seconds |
|---|---|---:|
| 60 · status | Each issued 13 Bash calls before editing one file. Pi grouped those calls into 8 responses, FreeHand into 13. Each edited once. | 33 / 57 |
| 21 · recovery | Both changed four files. FreeHand reached editing sooner by turn count (15 vs 18). Pi wrote across the four files and invoked the smoke check in one command. FreeHand used five edit calls and mentioned the smoke check in four calls. | 141 / 315 |
| 30 · exponent | FreeHand grouped 16 pre-edit tool calls into 10 responses. Pi took 16 responses. FreeHand changed one file in two edit calls, Pi two files in three. | 118 / 106 |

## Other explanations

- **Repeated reads.** Pi returned more tool-output text overall (10.78 vs 10.10 million characters). Exact command repeats were rare (2 vs 4). Pi also returned more characters on long lines already seen in previous tool results (626k vs 550k). Different formatting, truncation and overlapping excerpts can escape this measure.
- **Failures.** Pi had 81 nonzero tool exits versus 75 for FreeHand. This includes searches with no matches. Edit commands with nonzero exits went the other way (7 vs 17). A combined command can fail in a test after writing successfully.
- **Outliers.** Omitting both pairs with a FreeHand interrupted stream or killed command still leaves a 35.5-second average draft gap. Across the 42 pairs where both passed, Pi averaged 107.5 seconds and $0.0297 against 145.9 seconds and $0.0375. This subset describes shared successes, not expected performance on new work.

**Next experiment.** Try grouping closely related writes and a focused check once the relevant code is understood. Measure follow-up edits and hidden regressions. The timestamps and tool calls locate the cost but cannot establish that forcing larger edits would save it.

## Reproduction and limits

Run `python3 -B benchmarks/harness/transcript_analysis.py` from the repository root for the offline summary. Add `--root LOOP_DIR` to re-extract from the private run. The [extractor](../benchmarks/harness/transcript_analysis.py) matches tool events to completed responses, verifies starter and draft hashes, and reconciles usage, tool counts, duration and costs against the audited draft records. It uses the replay for pair 34. Extraction took about eight seconds on this Mac. The offline summary takes under a second.

An edit marker requires a write pattern and a source-path reference in the same Bash command. It can miss indirect writes and can count an attempted or unrelated write. All drafts had at least one marker. The duplicate-text comparison counts lines repeated from any earlier result in the draft, once per result. A line must be at least 40 characters long after trimming. The table uses recorded token costs for completed responses. One interrupted FreeHand draft stream had no reported usage. The export excludes command text, tool outputs and reasoning content.
