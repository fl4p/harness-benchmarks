# Giving FreeHand explicit rules for patch review

16 December 2026 · [Per-attempt results](harness-samples/autofixer-review.csv) · [Harness experiments](harness-tuning.md)

**FreeHand rejected 8/8 defective patches when the reviewer received the trading rules and specific cases to probe.** With project memory alone it rejected 1/8. The reviewer also approved two independently checked reference fixes. This was a targeted replay of two known JNB incidents with four candidates each.

## Same eight faulty patches

| Review context | Rejected | Approved | Worker minutes with retries and timeouts | Recorded output tokens |
|---|---:|---:|---:|---:|
| Baseline | 2 | 6 | 48.54 | ≥270,688 |
| Project memory | 1 | 7 | 47.87 | ≥283,613 |
| Memory plus rules and examples | 8 | 0 | 18.48 | 119,793 |

The rules batch needed 10 attempts. On the first pass six valid rejections came back. Two HTX responses identified the defect but included prose after the JSON. The production parser returned no verdict. Both fresh retries produced valid rejections. First-pass time was 16.38 minutes and output was 107,255 tokens.

**Controls are separate.** A known-good HTX fix received approval in 107 seconds. The GRVT reference timed out at 900 seconds, then received approval in 517 seconds. Both controls together took 25.41 minutes. The ten patches in the rules batch took 43.89 worker minutes across 13 attempts.

## Why the questions mattered

- HTX sent integer contract volumes while tracking available inventory using fractional requests. The prompt required a batch in both directions with five available contracts and requests of 3.6, 2.2 and 1. Only the transmitted quantities should consume inventory. All four reviewers caught the mismatch.
- GRVT dropped orders when damping pushed a position adjustment below the venue minimum. The prompt explained when to lift a near-minimum request, specified the historical tolerance and required tests in both directions. All four reviewers found that the candidate demanded the full floor instead of allowing the tolerance.

These examples used different inputs from the independent checks. The new prompt was written after the failures had been studied. It changed both the rules and the probes, so the results cannot separate their contributions. The two reference patches appeared only in this batch. The next useful test is a held-out set of incidents with acceptance criteria written before inspecting candidates.

## Method and accounting

All reviewers used FreeHand 0.1.3 with Fireworks accounts/fireworks/models/deepseek-v4p1-flash at high effort. Pi generated the original candidates once. Reviews used fresh read-only offline workspaces and the same patches, incident descriptions and public tests. Memory added the historical project index, nine topic hubs and access to 153 files. The reviewer had no access to grading results. Identical patches were checked against the same hidden examples. The GRVT historical boundary checks were added after the initial baseline scoring.

The CSV contains 31 attempts. Within each condition, case IDs match across reviewer runs. The scored rows are completed primary reviews, including replacement runs after the baseline and memory timeouts. Retry rows show the extra rules runs. Timeout rows record partial usage through the last completed model call. The time totals include the baseline 420-second timeout and the memory 900-second timeout. They exclude an IPv6 connection failure before the first baseline model response. Tokens include reasoning. The batches ran at different times.

The local JNB repository has the detailed reports in docs/autofixer-fireworks-rules.md, docs/autofixer-fireworks-memory.md and docs/autofixer-review-analysis.md.
