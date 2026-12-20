# Results across all three rounds

[Study design, limitations and revision check](../harness-repair-memory.md) · [Graded drafts](repair-memory.csv) · [Fixture and selection records](repair-memory-manifest.json)

216 first drafts on 24 historical bugs with 101 hidden regression tests. Each bug has 3 attempts per arm.

![Verified repairs, estimated cost and issue grid](repair-memory.png)

## Estimated cost per verified repair

| Method | Passed | Unique bugs fixed at least once | Worker only | With selection | Seconds per fix |
|---|---:|---:|---:|---:|---:|
| No memory | 52/72 | 19/24 | $0.05290 | $0.05290 | 439.6 |
| Full index | 52/72 | 19/24 | $0.05267 | $0.05541 | 451.7 |
| Shortlist | 50/72 | 19/24 | $0.05583 | $0.05767 | 478.9 |

Costs include failed drafts and one full selector charge per assignment. Time includes the worker and any selector. Dashes indicate missing prices or no passes.

## Paired comparisons

| Change | Cost per fix | 95% issue interval | Holm p | Pass rate change | New passes / lost passes |
|---|---:|---:|---:|---:|---:|
| No memory → Full index | +4.7% | -9.7% to +23.2% | 1.000 | +0.0 pp | 5 / 5 |
| No memory → Shortlist | +9.0% | -4.0% to +25.0% | 0.666 | -2.8 pp | 3 / 5 |
| Full index → Shortlist | +4.1% | -8.7% to +19.9% | 1.000 | -2.8 pp | 5 / 7 |

Negative cost changes favor the second method. Intervals resample whole issues. The three cost tests use Holm correction. Pass rate changes are percentage points.

All drafts and selector decisions have complete price data. The matched complete-meter analysis includes every issue.

## Worker activity per draft

| Method | Input | Cached subset | Output | Reasoning subset | Model requests | Bash calls | Seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| No memory | 951,704 | 833,168 | 29,881 | 22,388 | 20.8 | 22.7 | 317.5 |
| Full index | 878,071 | 756,429 | 29,209 | 21,772 | 20.7 | 22.4 | 311.6 |
| Shortlist | 941,744 | 821,698 | 30,494 | 23,196 | 19.8 | 22.3 | 321.4 |

## What drives the cost per draft

The table uses all attempts, including failures. Uncached input costs 50 times as much per token as cached input at the modeled rates.

| Method | Uncached tokens | Worker USD | Selection USD | Total USD |
|---|---:|---:|---:|---:|
| No memory | 118,537 | $0.03821 | $0.00000 | $0.03821 |
| Full index | 121,642 | $0.03804 | $0.00198 | $0.04002 |
| Shortlist | 120,046 | $0.03877 | $0.00128 | $0.04005 |

## Consistency

All drafts passed on 12 issues. Results varied on 7. No draft passed on 5 (charge-origin, fused-grid, plateau, slope-noise, spec-rows).

Each cell shows passes and estimated USD per verified repair, including selection. The last two rows compare issues where the two selectors supplied identical or different text. These groups are descriptive.

| Sample | No memory | Full index | Shortlist |
|---|---:|---:|---:|
| Round 1 | 18/24 · $0.05126 | 17/24 · $0.05994 | 16/24 · $0.06220 |
| Round 2 | 17/24 · $0.05464 | 19/24 · $0.05022 | 17/24 · $0.05715 |
| Round 3 | 17/24 · $0.05291 | 16/24 · $0.05676 | 17/24 · $0.05392 |
| Identical excerpts | 27/36 · $0.04464 | 26/36 · $0.04788 | 26/36 · $0.05106 |
| Different excerpts | 25/36 · $0.06183 | 26/36 · $0.06294 | 24/36 · $0.06483 |

## Where selection diverged

Of 36 full-index picks, both selectors chose 24. The shortlist omitted 7 before the model decided. The model skipped 5 others it could see and added 5 different picks. These counts measure agreement. Neither selector had an answer key.

Full-index picks outside the top five

| Issue | Note ID |
|---|---|
| classify | f04bc97b |
| dashes | d90ef24b |
| mlcc-powers | 20f5575b |
| plateau | 01a3450c |
| recovery | 6cbba666 |
| sibling | 34ec5db5 |
| stacked | 01a3450c |
