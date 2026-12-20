# FreeHand decision rules outside Django

19 December 2026 · [Trials](harness-samples/rules-nondjango.csv) · [Paired estimates](harness-samples/rules-nondjango.json)

**The two rules gave a small, uncertain saving on this sample.** Compact-both cost 5.2% less per verified fix, with a 95% paired interval from 16.0% cheaper to 9.0% more expensive. The two-sided sign-flip p-value was 0.448. Removing the two issues affected by interrupted streams reduced the saving to 2.2%.

| Metric | Plain compact | Compact-both |
|---|---:|---:|
| Verified fixes | 94/108 | 97/108 |
| Estimated total USD | 1.74302 | 1.70429 |
| Estimated USD per verified fix | 0.01854 | 0.01757 |
| Model requests | 1,975 | 1,950 |
| Bash calls | 2,283 | 2,235 |
| Additional calls grouped in a tool reply | 416 | 393 |
| Worker seconds per fix | 120.6 | 118.7 |

The two rules matched all 94 plain successes. Both failed 11 pairs. The three extra successes were concentrated on SymPy 18698 twice and 15017 once. SymPy went from 70 to 73 passes in 84 trials per arm and cost per fix fell by 7.2%. Sphinx passed all 24 trials in each arm and cost per fix rose by 3.1%. Across all attempts, 48 fewer Bash calls and 23 fewer calls grouped into existing replies left 25 fewer requests.

The effect changed across rounds. Compact-both spent less in rounds one and two and more in round three. With just two repositories and three extra fixes concentrated on two issues, this does not establish a general advantage outside Django.

## Design

Replicate the [earlier comparison](harness-rules-35.md) on additional issues. Compare the plain compact system prompt with compact-both, which adds two rules about when to edit and when to test. Use three rounds, both prompts on each issue and four concurrent workers. Alternate the first submitted arm across rounds. Keep the same FreeHand Bash tool with required descriptions, normalized environment header, model and high effort, 900-second deadline and historical grader. Primary outcome is total estimated spend including failed attempts divided by verified fixes. Use a paired issue bootstrap with 10,000 draws and an issue-level two-sided sign-flip sensitivity check. Keep these results separate from the previous 35 issues.

## Selection

Exclude the previous historical repairs, the nine earlier benchmark tasks, runtime image tasks and IDs appearing in existing local harness sample CSVs. The local dataset had 77 remaining candidates across SymPy, Sphinx and pytest. Screen 75 with usable patches, supported test commands and nonempty disjoint test groups. Use each issue's exact source commit with the nearest available pinned runtime version for its repository. Dependencies can differ from the original environment. Each control ran offline with a 150-second limit.

[Control results](harness-samples/rules-nondjango-screen.csv) identified 36 eligible issues with 37 target and 1,375 preservation checks. On unmodified source all target checks failed and all preservation checks passed. The reference patches passed all checks. The remaining 39 cases failed at least one control, including cases with incomplete test-name matches. No pytest case qualified. These results cover 28 SymPy and eight Sphinx repairs, with no evidence about performance on other repositories.

## Guard review

1. An empty selection or missing source data interrupts the run. Only rows with successful calibration enter the schedule.
2. Reject duplicate tasks and control evidence inconsistent with the source dataset.
3. Exercise both arms on actual Bash in separate smoke tests and grade in clean offline containers.
4. Bind the screen, source data, commits, code and prompt options to the run manifest and check request hashes.
5. Preserve partial attempts for diagnosis. Audit the full plan before exporting.
6. Keep failed controls visible, identify the borrowed runtime version and separate smoke costs.
7. Test a failed reference command, incorrect control counts, duplicate pairs and 1,000 duplicates.
8. Preserve the same grading criteria and model-facing contrast as the prior study.

## Audit

All 3,925 requests in the 216 completed trials were metered. Every Bash call carried a description. Independent grading of 138 distinct issue and patch combinations matched all 216 verdicts. The [runner and exporter](../benchmarks/harness/rules_nondjango.py) use the earlier comparison’s snapshot, retained under `/private/tmp/non-django-1218`. The two smoke tests cost $0.00083. The audited export took 2.13 seconds. The 22 focused tests passed.

Two compact-both runs in round two experienced a provider connection reset and an incomplete stream. The affected issues were SymPy 21847 and 22456. Both partial attempts were archived and replaced. Their 58 metered calls added $0.10775 outside the main comparison and two interrupted calls have unknown prices. Including this known overhead gives at least $1.81205 for compact-both, or $0.01868 per verified fix, slightly more than plain. Excluding only the two affected round pairs gives a 3.6% saving. Excluding all rounds on both issues gives the 2.2% estimate above. Shared load and interruptions limit timing comparisons.
