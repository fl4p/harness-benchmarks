# Do FreeHand’s two decision rules help on additional repairs?

18 December 2026 · [Trial data](harness-samples/rules-35.csv) · [Paired estimates](harness-samples/rules-35.json) · [Previous schema study](harness-bash-field.md)

**Keep compact-both as the current default.** Adding the two rules reduced observed spend per verified fix by 13.1%, with the same number of fixes. The 95% paired interval ranges from 25.1% cheaper to 1.3% more expensive. A two-sided paired sign-flip test gave p = 0.117. This is encouraging evidence for the existing default, with limited support for generalizing to other repositories.

| Metric | Plain compact | Compact-both |
|---|---:|---:|
| Verified fixes | 95/105 | 95/105 |
| Estimated USD per verified fix | $0.01256 | $0.01091 |
| Total estimated USD | $1.19331 | $1.03686 |
| Model requests | 1,603 | 1,482 |
| Bash calls | 1,887 | 1,709 |
| Replies with multiple calls / tool replies | 377/1,498 | 314/1,377 |
| Total worker seconds per fix | 96.1 | 91.5 |

Both prompts passed 93 pairs and failed eight. Each passed two that the other failed. The interval for the pass-rate difference spans −2.9 to +2.9 percentage points. Total worker time per fix fell by 4.8% (−14.5% to +4.8%). Concurrent jobs and replay during the last round make timing a secondary measure.

## Why the request count fell

The two rules added 56 tokens to every opening request. Across all attempts, they reduced Bash calls by 178. The model also grouped fewer calls together, with 332 calls beyond the first in a reply versus 389 for plain compact. Those 57 fewer grouped calls offset part of the reduction, leaving **121 fewer requests**. Each arm had 105 replies without a tool call. All Bash calls included descriptions.

Total output fell from 909,408 to 804,944 tokens, including a 59,337-token drop in reasoning. Uncached input fell from 3,672,760 to 3,220,396 tokens. More grouping cannot explain this result. The [Pi prompt crossover](harness-bash-field.md#where-the-previous-605-request-gap-came-from) saw both fewer calls and more grouping.

## Where the result varies

| Repository | Plain fixes | Both fixes | Plain USD/fix | Both USD/fix |
|---|---:|---:|---:|---:|
| Django | 65/72 | 64/72 | 0.01207 | 0.00961 |
| SymPy | 27/27 | 27/27 | 0.01162 | 0.01108 |
| Sphinx | 3/6 | 4/6 | 0.03160 | 0.03071 |

Django accounted for $0.16975 of savings, more than the overall $0.15645. Outside Django the two rules got one more Sphinx fix and spent $0.01331 more overall, leaving the pooled cost per fix almost flat (−0.07%). Only two Sphinx issues were included. The next useful evidence would come from additional non-Django issues with room for improvement over the plain prompt.

The two rules cost less in total on 21 of 35 issues. Omitting one issue at a time left estimated savings of 6.2% to 15.8%. In the first two rounds costs per fix fell from $0.01252 to $0.01010 and from $0.01401 to $0.01005. The third round reversed direction, from $0.01119 to $0.01265. Excluding the two previously studied issues left estimated savings of 8.9% (95% interval −17.0% to +0.4% for the cost change).

## Design

Compare FreeHand compact with compact-both on the [35 eligible additional issues](harness-samples/bash-field-candidates.csv). The two extra paragraphs tell the worker when to stop reading and start editing, then to group related edits before running a focused check. The comparison estimates their joint effect. It cannot identify either rule’s individual contribution.

Use three rounds with four concurrent workers. Submit the arms adjacently for each issue and alternate which is submitted first across rounds. The primary outcome is total estimated model spend divided by verified fixes, counting failed attempts in the numerator. Compare both rules against plain compact. Resample whole issues 10,000 times for paired percentile intervals. Track pass rate, tool calls, requests, calls beyond the first in a reply and worker time separately. Time includes checkout, patch extraction and cleanup.

Use FreeHand 0.1.3 and Fireworks DeepSeek 1214 Standard high with a 900-second deadline. Keep the native Bash schema including mandatory descriptions, API options and user wrapper. The relay fixes the wrapper’s scratch directory to /testbed and date to 18 December 2026. It changes the system prompt on the outbound request for the plain arm, preserving subsequent native history. Both arms use a fresh offline Podman checkout and a separate grader. The sample contains 24 Django, nine SymPy and two Sphinx issues. No installed defaults change.

## Guard review

1. Reject missing scheduled trials, inconsistent grades and missing wire or trace evidence. Record any interrupted requests separately.
2. Check hashes throughout the conversation and reject duplicate assignments or changed inputs on resume.
3. Exercise both arms with actual Bash in separate smoke runs and check the first request against the expected complete body.
4. Bind the screen, dataset, runtime, runner, prompts, schema and provider options to a manifest. Compare each saved task with the source issue.
5. Keep partial trial directories for diagnosis. Recompute reports from evidence.
6. Exclude smoke runs from primary estimates and report any infrastructure failures.
7. Test a swapped prompt, missing description requirement, changed options and task, and both one and 1,000 altered later requests.
8. Change only the model-facing instructions between arms and retain the original grader and token rates.

## Overlap sensitivity

During round one, before the complete comparison, a review found two eligible issues in the [earlier worker records](harness-samples/repair-boundary-worker.csv). Retain the planned 35-issue estimate and also repeat it without django__django-15957 and sphinx-doc__sphinx-9602. A scan of the other local sample CSVs at that point found no additional overlaps.


## Reproduction and audit

The [runner](../benchmarks/harness/rules_run.py) adapts the earlier crossover. The [report](../benchmarks/harness/rules_report.py) uses the matching code snapshot and archived worker traces. Raw results are in `/private/tmp/rules-35-1218/paired`. Each of the 70 opening request hashes appeared exactly three times. All 3,085 requests were metered. No timeouts or retries of graded trials occurred. Estimated benchmark spend was $2.23017, plus $0.00075 for the two excluded smoke trials. Prices use the [local token rates](harness-costs.md).

The sign-flip calculation compares pooled spend per fix using the absolute cross-product difference, swapping all three rounds together within an issue. It assumes independent issue-wise exchangeability. The arm order alternated between rounds, and issues shared repositories, so treat this as a sensitivity check. All 107 distinct issue and patch combinations were regraded in clean containers. All 210 verdicts agreed. The wire audit took 0.10 ms for a 21-request trial in the best of five batches of 1,000. Full report generation took 2.05 seconds. Twenty offline tests passed.

```bash
/bin/bash -c 'cd benchmarks/harness && python3 -B -m unittest test_rules test_field test_cross_stats test_cross_wire'
```
