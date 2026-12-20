# Does the transcript paragraph change opening behavior on stock FreeHand?

The [first screen](clause_first.md) identified a paragraph with two distinct instructions. A fresh experiment kept the rest of the stock prompt intact and independently varied the text about managing the transcript and the last sentence about viewing images. Each of the 32 issues received all four conditions three times. No proposed commands ran.

| Transcript advice | Image sentence | Variant | Responses with multiple Bash calls |
|---|---|---|---:|
| Present | Present | `11` (stock) | 5/96 |
| Present | Absent | `10` | 11/96 |
| Absent | Present | `01` | 6/96 |
| Absent | Absent | `00` | 11/96 |

**Removing the paragraph increased the observed rate by 6.25 percentage points**, with a 95% task-bootstrap interval from −2.08 to +14.58 and two-sided p = .244. Eight tasks increased, four decreased and 20 tied. This agrees in direction with the screen, but the result is inconclusive.

Averaged over the other instruction, dropping the transcript advice changed the rate by +0.52 points (Holm p = 1.00). Dropping the image sentence changed it by +5.73 points (Holm p = .237). The image sentence looks more promising to investigate, though neither secondary effect passed the prespecified threshold. These edits also change prompt length and the number of transcript paths. The shorter prompt saved 160 input tokens on this frame, including 101 for transcript advice and 59 for image guidance. Uncached input showed no clear improvement.

## Design and verification

The [manifest](clause_split_manifest.json) records the analysis specified before dispatch. The primary comparison was removing the whole paragraph. The two secondary tests used Holm correction. Each effect averages within task before combining the 32 task contrasts. Tests use exact two-sided sign flips under task-level sign symmetry, and intervals use 30,000 task bootstrap draws. The three repetitions supply more observations on the same issues.

Each round shuffled all issues. The 96 blocks of four conditions used all 24 orderings four times in random order. All 384 requests completed, with peak concurrency three and no retries. The runner verified the exact stock prompt and the exact paragraph deletion from variant `100` of `decision_run.py`. The user prompt, project memory, Bash schema and DeepSeek 1214 Standard high settings matched the initial screen.

Recompute [the estimates](clause_split_effects.csv) from [public data](clause_split.csv) using Python and NumPy from the repository root.

```bash
python3 -B benchmarks/harness/clause_split_report.py docs/harness-samples/clause_split.csv --out /tmp/clause-split-replay
```

On the benchmark host, `python3 -B benchmarks/harness/clause_tests.py` runs the offline checks. The `clause_split.py` runner supports the same offline and paid invocation as `clause_run.py`. Pass the private run directory to `clause_split_report.py` to audit and export new results.
