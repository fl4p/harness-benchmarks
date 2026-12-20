# Which decision rule helps FreeHand?

[Decision and direct replication](harness-rules-replication.md)

## Design before launch

Use the same 36 non-Django issues in a fresh 2×2 comparison. Run plain compact, the first paragraph alone (edit), the second alone (group) and both paragraphs. Use three rounds, rotating submission order in blocks of four issues. The first paragraph asks the model to stop reading when it can implement and check a minimal fix. The second asks it to apply related edits together before checking the result. It does not explicitly request multiple Bash calls in a reply.

Estimate each rule's marginal cost effect by pooling the two arms containing it and comparing spend per verified fix against the two arms without it. Preserve all failed attempts in spend. Report the two main effects with 97.5% paired issue-bootstrap intervals to account for the two comparisons. Treat the interaction, both versus plain, changes in pass rate, tool calls and model requests as secondary. Resample whole issues across rounds and arms. Use the same model, effort, recorded date, tools and grader as the [non-Django replication](harness-rules-nondjango.md). This estimates variation on the same issues and adds no new repository coverage.

## Replication on the additional repositories

Before any scored four-way trials on the additional issues, extend the same analysis to 20 issues from the wider screen and nine from the supplement. Use 348 fresh trials for this 29-issue sample. Keep the 36-issue result separate and also estimate effects across the combined 65-issue set, using the same two primary contrasts. The four-way comparisons never reuse rows from the earlier two-arm studies. The extension adds issue coverage, but repeats the underlying problems. The intervals for the extension and combined sets are exploratory.

## Direct replication plan, 06:12 Madrid

The first instruction had a negative marginal cost estimate across the 70-issue extension. Before observing any direct replication outcomes, compare edit-only against compact-both on the 21 non-Django issues in the original harness study. Run three rounds with two fresh arms per issue. The 21 cases have been used in other comparisons but have no overlap with the 70. Keep the parallel plain versus both replication separate and do not reuse its compact-both trials. Primary outcome is estimated spend per pass, including failures, edit-only relative to both, with a paired 95% issue-bootstrap interval and two-sided issue sign-flip test. Secondary outcomes include pass rate and requests. The estimate tests removal of the second paragraph, a different contrast from adding the first paragraph.

## Results on 70 new non-Django issues

**The first paragraph is the promising one.** Including it reduced estimated cost per verified fix by 10.3% in the expanded study. The 97.5% interval runs from 17.2% to 2.6% cheaper. SymPy drives much of this result. The estimate was 17.5% cheaper on its 28 issues and 8.4% more expensive on the eight Sphinx issues. Removing SymPy reduces the saving to 3.3%, with an interval from 10.6% cheaper to 5.5% more expensive. The grouping paragraph has no clear effect on cost.

The [original two-arm comparison](harness-rules-outside-django.md) tested adding both paragraphs together. This experiment separates them. Each row below uses fresh four-way trials. The 65- and 70-issue summaries include the smaller sets and should not be counted as independent replications.

| Sample | Trials | Include the edit rule, cost change (97.5% interval) | Include the grouping rule, cost change (97.5% interval) |
|---|---:|---:|---:|
| [36 SymPy and Sphinx](harness-samples/rules-factor.json) | [432](harness-samples/rules-factor.csv) | −14.0% (−23.0 to −2.6) | +3.8% (−5.1 to +13.8) |
| [29 other issues](harness-samples/rules-factor-wide.json) | [348](harness-samples/rules-factor-wide.csv) | −6.0% (−15.1 to +5.3) | +5.0% (−4.7 to +18.6) |
| [Combined 65](harness-samples/rules-factor-65.json) | 780 | −10.9% (−18.0 to −2.6) | +4.2% (−2.6 to +12.0) |
| [Expanded 70](harness-samples/rules-factor-70.json) | 840 | −10.3% (−17.2 to −2.6) | +3.6% (−2.8 to +11.1) |

The two intervals in each row account for the two main cost contrasts within that sample. The 36-issue result is the primary one. An independent numerical check using 100,000 draws and seed 423790 yielded intervals of −23.0 to −3.0% on 36 issues and −17.1 to −2.7% on 70 for the edit instruction. Extensions are exploratory. Each trial is a fresh attempt, with three rounds per issue. Pass counts include repeated successes on the same task.

| System prompt | Fixes / 210 | Estimated USD | USD per fix | Model requests | Bash calls |
|---|---:|---:|---:|---:|---:|
| Plain | 180 | 2.72884 | 0.01516 | 3,619 | 4,239 |
| Edit only | 186 | 2.41069 | 0.01296 | 3,321 | 3,880 |
| Group only | 181 | 2.71193 | 0.01498 | 3,498 | 4,149 |
| Both | 179 | 2.52514 | 0.01411 | 3,476 | 4,007 |

Adding the first paragraph meant 365 fixes in 420 attempts compared with 361/420 without it. The pass-rate difference was +0.95 percentage points (95% interval −0.95 to +3.10). Most of the saving came from lower spend. The marginal cost estimate was negative in each round, at −10.1%, −4.8% and −16.2%.

[Pairwise estimates](harness-samples/rules-factor-contrasts.json) answer a different question. Edit-only was 14.5% cheaper than plain (95% interval −23.4 to −3.5%) and 8.1% cheaper than the existing two-paragraph prompt (−15.9 to +1.4%). The latter comparison reversed in round three. The cost interaction estimate was +10.1% (−5.5 to +25.4%). The data are compatible with some overlap in what the rules accomplish, but cannot establish it.

### What drove the cost change

The arms with the edit instruction spent less on 42 of 70 issues. Leaving out one issue at a time kept the saving between 8.3% and 11.1%. SymPy accounted for $0.404 of the $0.505 reduction in spend and five additional passes. The other nine repositories combined lost one pass. The three largest spend reductions were SymPy 19040, 18698 and 22456.

The estimate uses the local telemetry rates of $0.15 per million uncached input tokens, $0.003 per million cached input tokens and $0.60 per million output tokens. Across 420 attempts on each side, the edit instruction reduced all three components.

| Token class | Without edit | With edit | Estimated USD saved |
|---|---:|---:|---:|
| Uncached input | 14,819,766 | 13,529,087 | 0.194 |
| Cached input | 162,812,252 | 134,467,512 | 0.085 |
| Output | 4,548,941 | 4,171,778 | 0.226 |

Output and uncached input account for 83% of the observed spend reduction. The estimate does not depend on a higher cache hit rate.

### Observable behavior

[Write markers](harness-samples/rules-factor-behavior.csv) appeared in every trial. The two arms including the first paragraph used 3,825 model requests before the first detected write, compared with 4,058 without it. Afterward the counts were 2,552 and 2,639. The reduction of 320 requests therefore splits into 233 before and 87 after. This differs from the earlier two-arm study, where the saving came entirely after the first apparent edit.

With the grouping rule, 154 of 420 attempts had a second marked write turn, compared with 153/420 without it. The [classifier](../benchmarks/harness/rules_behavior.py) measures commands that look like writes. It cannot reliably identify the first successful source change or tell whether multiple edits were logically related.

### Additional cases and reliability

- [Four pytest cases](harness-samples/rules-pytest-screen.csv) recovered after installing missing Python dependencies in the donor images. [All 48 attempts](harness-samples/rules-pytest.csv) passed, so this extension informs cost more than accuracy.
- The [additional screen](harness-samples/rules-native-candidates.csv) tested 25 other Matplotlib issues and six scikit-learn issues with repeated runtime attempts. None of those Matplotlib cases qualified. Five lacked the necessary Git tree and seven hit a control timeout. One scikit-learn issue qualified with 1.2.2 native extensions. The smoke check found an untracked shared library. Moving it outside the checkout and [rerunning controls](harness-samples/rules-native-screen.csv) preserved both regression checks and 59 preservation checks. [Eleven of 12 attempts](harness-samples/rules-sklearn.csv) passed.
- A [second control run](harness-samples/rules-repeat-controls.csv) verified the other 69 cases again, covering 98 target and 5,201 preservation test IDs. All 840 scored trials were completed and all 13,914 requests were metered. Regrading 247 + 225 + 9 + 12 distinct issue and patch combinations in fresh containers reproduced all 840 verdicts. The [24 scikit-learn corrections](harness-samples/rules-factor-wide-corrections.json) used the same byte-identical baseline subtraction as the two-arm comparison.
- Six incomplete requests or provider errors and one local tool accounting failure were archived and replaced. Removing all seven affected issues leaves a 12.1% marginal saving for the first paragraph (97.5% interval −19.5 to −3.8%). Charging known partial costs to their arms instead gives an 11.1% saving. Six interrupted requests lack prices. Smoke tests including the initial library failure cost about $0.0042 outside the scored trials.
- On SymPy 20428 the model supplied 120000 seconds as a Bash timeout. The tool rejected that argument before launch. The wrapper counted the missing process as an audit failure and discarded the checkout. A separate reconstruction using the logged diff and final line wrap applied, passed 154 preservation tests and failed the regression. The retry also failed. The scored data use the retry. No rejected command was executed.

The [factorial analysis](../benchmarks/harness/rules_factor_effects.py) resamples issues with replacement, including all arms and rounds together, using 10,000 draws. Recreate the 70-issue analysis with Python and the four CSVs in this order, factor, factor-wide, pytest and sklearn, using the --issues 70 option. The 65-issue analysis uses just the first two files. Local snapshots live under /private/tmp/rules-{factor,factor-wide,pytest,native}-1219. The corrected wide export comes from the corrected copy. Keep the original raw data and interrupted attempts separate.
