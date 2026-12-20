# Does splitting a review into four scopes beat Astra?

18 December 2026 · [Scores](harness-samples/ensemble.csv) · [Run manifest](harness-samples/ensemble-manifest.json) · [Earlier model comparison](harness-patch-models.md)

**Keep Astra medium for general patch review.** On this small historical set the four specialists found the same five defects as the correctness specialist alone. Four generalists matched Astra’s six, cost 45% more and returned 127 findings to triage against Astra’s 53.

| FreeHand configuration | Targets / 10 | Buggy patches with a hit / 6 | Estimated USD, 12 snapshots | Median seconds per snapshot | Raw findings |
|---|---:|---:|---:|---:|---:|
| Astra medium | 6 | 4 | 4.04 | 42.8 | 53 |
| DeepSeek generalist g1 | 4 | 3 | 1.45 | 66.1 | 31 |
| Four DeepSeek generalists | 6 | 4 | 5.87 | 81.3 | 127 |
| Four DeepSeek specialists | 5 | 3 | ≥6.16¹ | 88.7 | 131 |

¹ Completed requests cost an estimated $6.1553 rounded to $6.16. One interrupted request has unknown cost. The entire batch cost about $16.07 plus that request at the [local API rates](harness-costs.md). The single DeepSeek arm reuses g1.

Each group gets credit once per distinct historical defect. The single generalists scored 4, 3, 4 and 3. All four found the lost decimal and the sparse-label bug. Only g2 found the slope issue and only g3 found the conflicting tick row among generalists. The specialists scored 5, 4, 4 and 3.

| Defect | Astra | Generalists | Specialists |
|---|---|---|---|
| Compressed grid spacing | Yes | — | — |
| Conflicting value in occupied row | Yes | g3 | s1, s2, s3 |
| Decimal lost before range check | Yes | All | All |
| Single-segment branch missed | Yes | g1, g3 | All |
| Sparse labels block missing ticks | Yes | All | All |
| Initial charge omitted or offset hidden | Yes | g1, g4 | s1 |
| Fitted slope understates uncertainty | — | g2 | — |
| Disjoint column, partial overlap, consumed integral error | — | — | — |

The groups complement each other in one place. Combining Astra with all four generalists covers seven targets. The seventh comes from a 15-call review. The prompt requested at most 12 commands. Withholding credit for sessions above 12 tool calls leaves Astra at 6, g1 at 4, generalists at 5 and specialists at 4. Astra had zero overages, generalists eight and specialists sixteen. Tool calls are a proxy because a shell invocation can bundle commands.

## Limits and grading

I reused the [six dsdig patch families](../benchmarks/harness/patch_cases.py) from the earlier study. All ten hidden tests failed on the earlier snapshots and passed on their corrections. There was one fresh assignment per slot and snapshot, with overlapping families in one project. This is a pilot and provides little evidence about one-defect differences or other domains.

FreeHand 0.1.3 ran Astra medium and Fireworks DeepSeek 1214 Ultrafast max. Each session got the same static review prompt, diff and source tree. Specialists also received one scope covering correctness, callers and data flow, boundaries, or regression test design. The last scope required tracing a concrete failing case statically. JNB also uses a full reviewer, runs tests and has incident-specific evidence and scopes. This experiment isolates generic scope prompts. It does not evaluate that deployment workflow.

I graded by random ID, family and answer before joining assignments, with independent model review of the [rubric](../benchmarks/harness/patch-grading.md). The text itself can reveal version or focus. I excluded adjacent log-minor grid snapping and integral rounding or offset issues under the earlier grading precedent. I credited a slope report that explicitly described the fitted value understating the horizontal error when the true local derivative was larger. Dropping that borderline hit lowers four generalists to five. Initial-charge credit includes explicit loss of the initial segment or subtraction hiding an absolute offset.

No completed report repeated a target on its correction. The correctness specialist timed out at 240 seconds on the corrected origin case. That group has five fully reviewed corrections. Removing both origin snapshots gives 5, 3, 5 and 4 hits out of nine in table order. There were 107 verdicts across 108 audited sessions. Counts include duplicate and unrelated claims. Overall precision and human verification minutes remain unmeasured. Raw finding counts indicate potential triage work.

Jobs ran in randomized order with two initial route pilots, followed by up to ten concurrent workers. Group latency uses the maximum individual duration for each snapshot, then the median across snapshots. It excludes coordination, queuing and adjudication. This estimates ideal parallel latency. No routing defaults changed.

## Reproduction

From the repository root, summarize the saved scores offline.

```bash
/bin/bash -c 'python3 -B benchmarks/harness/ensemble_summary.py docs/harness-samples/ensemble.csv'
```

For a new paid run use the [local harness setup](../benchmarks/harness/README.md) with Astra credentials and FIREWORKS_API_KEY. Run ensemble_run.py without flags first to replay the fixtures. Add --live for model calls. Keep the printed directory private. A nonzero run requires inspecting the exit codes before scoring. Run ensemble_score.py with the directory to produce blind.json, grade using the linked rubric, then repeat with --grades pointing at the locked JSON. The resulting scores.csv feeds ensemble_summary.py. The published manifest adds versions, pricing and analysis hashes to the private run metadata.

### Data quality checks

Missing results block scoring and a timed-out session remains incomplete even if other reviewers succeed. The score export uses the actual trace, source fingerprint and grade, with no clean fallback or cached verdict. The summary expects the complete assignment table. I verified 108 unique patch and slot pairs, matched all 107 answer hashes and grades and recomputed every priced row. A synthetic NaN cost raised an error. The real timeout contributed duration and completed usage without a clean verdict. Summarizing the CSV took 74 ms including Python startup.
