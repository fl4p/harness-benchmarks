# Which instructions change the first Bash request?

Removing FreeHand’s paragraph about editing the transcript and viewing images showed the largest increase in first responses with multiple Bash calls. The rate rose from **34/256 to 61/256** (+10.5 percentage points, unadjusted 95% interval +3.9 to +17.6). It rose on 19 tasks, fell on five and tied on eight. The direction agreed across the original 24 issues (26 to 44 of 192) and eight additional issues (8 to 17 of 64).

This is a candidate for a full repair trial. The two-sided sign-flip p-value was .008 before correction and .064 after Holm correction across eight tests. No factor cleared the adjusted .05 threshold. Removing the paragraph also saved 160 input tokens with the captured path. The screen cannot distinguish length from meaning, separate image guidance from transcript guidance or establish a change in repair quality, time or total cost.

## Design and interpretation

DeepSeek 1214 Standard high received the same direct-read task and project memory as the adapted FreeHand trial. A real FreeHand first request supplied the environment, Bash schema and API options. The experiment sent 576 requests at concurrency five, all with complete telemetry. It executed no proposed commands. Every response proposed one or two Bash calls.

Each issue received 16 randomized combinations and two separately randomized controls in the same block. Each combination of three factors appeared twice within every issue. Across 32 issues all 256 combinations appeared twice. This balances main effects against two-factor interactions within each issue. Interactions of three or more factors can still influence individual issue contrasts.

The eight digits in [clause_first.csv](clause_first.csv) control these changes from left to right. A 1 enables the change.

| Factor | Off | On |
|---|---|---|
| identity | Stock opening paragraph | Adapted FreeHand coding identity |
| tool | Stock Bash line | Adapted Bash tool block with examples |
| bash | Absent | Use Bash for file operations and edits |
| concise | Absent | Be concise in your responses |
| paths | Absent | Show file paths clearly |
| done | Absent | Reply without a tool when complete |
| transcript | Absent | Stock transcript and image guidance with expanded paths |
| cwd | Absent | System working directory block |

The factorial combinations retain the adapted rules tags. The two controls reproduce the entire stock and adapted prompts, including the stock closing paragraph only in the stock control. The adapted control also appears independently as combination `11111101` on two issues. Control counts were 3/32 stock and 7/32 adapted. They were excluded from the factorial contrasts.

[clause_effects.csv](clause_effects.csv) reports on minus off averages by task. In the controls row this means adapted minus stock. The primary metric `multi` is the fraction with at least two proposed calls. The remaining metrics describe call and token counts. Output includes reasoning. Cached tokens reflect this request ordering. Intervals use 30,000 task bootstrap draws. The exact sign-flip calculation assumes independent, sign-symmetric task contrasts under the null. The 32 issues supply the inference units.

## Reproduce

From the repository root, recompute the table offline with Python and NumPy.

```bash
python3 -B benchmarks/harness/clause_report.py docs/harness-samples/clause_first.csv --out /tmp/clause-replay
```

For a fresh experiment on the benchmark host, `python3 -B benchmarks/harness/clause_run.py` captures the local request and validates the design offline. Add `--live` with `FIREWORKS_API_KEY` in the environment to incur provider charges. Use `--resume ROOT` to reuse a printed private directory. Export a completed experiment with `python3 -B benchmarks/harness/clause_report.py ROOT --out DIR`. [The manifest](clause_manifest.json) records the source and input hashes, seeds and data fingerprint.
