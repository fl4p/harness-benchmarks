# Testing Pi-style instructions in FreeHand

16 December 2026 · [Harness guide](harness-tuning.md) · [Earlier Pi prompt experiment](harness-pi-system.md) · [Reproduction](../benchmarks/harness/README.md#freehand-specific-instructions)

**Keep the stock FreeHand prompt as the default.** The adaptation cut estimated spend per attempt by 11.6% and time by 13.4%. It also passed five fewer drafts. Cost per verified fix fell by only 3.9%, with a 95% interval ranging from 17% cheaper to 14% more expensive. The results support using the shorter prompt selectively when speed matters and independent tests catch failures.

| All 32 issues, three repetitions | Stock FreeHand | Adapted | Change |
|---|---:|---:|---:|
| Passed public and hidden tests | 62/96 | 57/96 | −5.2 percentage points |
| Estimated USD per draft | $0.0407 | $0.0359 | −11.6% |
| Mean seconds per draft | 171 | 148 | −13.4% |
| Completed model requests | 1,977 | 1,685 | −14.8% |
| Bash calls | 2,093 | 1,954 | −6.6% |
| Mean output tokens including reasoning | 37,406 | 32,742 | −12.5% |
| Mean reasoning tokens | 28,933 | 25,106 | −13.2% |
| Estimated USD per verified fix | $0.0629 | $0.0605 | −3.9% |
| Worker seconds per verified fix | 265 | 250 | −5.8% |

Across each issue’s three attempts, the adaptation spent less on 27 of 32 issues and took less time on 27 of 32 (two-sided sign test p = 0.00011 for each). The difference in pass rate was inconclusive (95% interval −13.5 to +2.1 percentage points, p = 0.51). So were the differences in cost and time per verified fix (paired p = 0.61 and 0.45). On the 91 fully metered pairs, the adaptation saved 5.6% per verified fix.

**Nine issues never passed with either prompt.** They accounted for $0.226 of the $0.454 in total estimated savings and about half the time saved. The shorter prompt reduced the expense of unsuccessful attempts. All attempts remain in the comparison. The issue chart shows why spending less on an issue can coexist with fewer verified fixes.

![Stock and adapted FreeHand pass counts with changes in estimated spend and time for each issue](harness-samples/adapted.png)

## Did the result carry over to new issues?

The adaptation spent less on all eight new issues (p = 0.0078) and took less time on seven. It saved 15.2% per draft and 13.8% in time per draft. Usage was complete. Stock passed 11/24 and the adaptation passed 10/24. Two fewer successes on frame boundaries outweighed one extra success on Celsius parsing.

Estimated cost per verified fix fell from $0.1029 to $0.0959 (−6.8%, p = 0.77). Worker time per fix fell from 415 to 394 seconds (−5.2%, p = 0.86). The adaptation cost 5% and 12% more per verified fix in the first two rounds and 31% less in the third. Four issues had no passes in either arm. Some bootstrap samples contained no passes, so the new-set ratio intervals are left blank.

## The original 24 issues

The adapted prompt cost less on 44 of 72 paired drafts. By total spend over three attempts, it won 19 of 24 issues (sign test p = 0.0066). It took less time on 20 of 24 issues (p = 0.0015). The [earlier copy of the Pi prompt](harness-pi-system.md) reduced cost per draft by 17.7% relative to its own stock control. The FreeHand-specific adaptation saved 10.1% against its control. The two variants did not compete directly.

| Round | Verified, stock / adapted | Cost per draft | Time per draft | Cost per verified fix |
|---|---:|---:|---:|---:|
| 1 | 17 / 15 | +0.6% | +0.5% | +14.1% |
| 2 | 16 / 16 | −9.1% | −10.4% | −9.1% |
| 3 | 18 / 16 | −21.6% | −28.2% | −11.8% |
| **Combined** | **51 / 47** | **−10.1%** | **−13.2%** | **−2.5%** |

Both prompts passed 43 pairs, stock alone passed eight, the adaptation alone passed four and neither passed 17. On five issues neither prompt ever passed. Those five accounted for $0.105 of the $0.281 reduction in estimated spend. Including every attempt, cost per verified fix fell from $0.0543 to $0.0530 (95% interval for the change −16% to +16%, p = 0.75). Time per verified fix fell from 232 to 219 seconds (p = 0.47).

The first request averaged 1,924 input tokens with stock and 1,733 with the adaptation. The model grouped multiple calls into 19.5% of tool replies with the adaptation, up from 7.7%. It completed 1,262 requests against 1,457 for stock. Bash calls fell only 3.3%, from 1,526 to 1,476. Mean tool execution time stayed near eight seconds per draft in both arms. Fewer model turns and less output accounted for most of the time saving.

Six requests lacked usage and retried with identical request hashes. Four were stock and two used the adaptation. On the 67 pairs with complete usage, the adaptation passed 45 drafts against 48 for stock and cost 4.6% less per verified fix.

## What changed

The [previous trial](harness-pi-system.md) copied Pi’s entire system message, including its identity and documentation. This trial uses [a compact FreeHand-specific message](../benchmarks/harness/adapted_run.py). It asks the assistant to use Bash for file operations and edits, keep responses concise, show paths clearly and end the task with a reply. It includes the working directory. It omits Pi’s documentation and FreeHand’s usual explanation of editable transcripts. There is no new batching instruction.

Both variants ran FreeHand 0.1.3 with the stock Bash definition including command descriptions. The model was DeepSeek 1214 Standard high on Fireworks. Both received the same direct-read user instructions, frozen Claude guidance, smoke tests and sandbox. Neither received a review or an overall deadline. No installed prompts or defaults changed.

## Two samples

Each issue had three pairs of isolated drafts. Within each repetition the runner shuffled tasks and balanced which prompt went first. The two workers in a pair ran sequentially. The original 24 issues used up to 24 concurrent pairs. Eight additional issues used up to eight. Compare variants within each set because difficulty and concurrency differ. The pooled result gives the original set three times as many pairs.

The [eight new issues](../benchmarks/harness/adapted_holdout.py) come from other commits of the same dsdig Python project. They cover legend export, subscript formulas, power-of-ten labels, caption placement, gate-charge plot boundaries, current units, capacitance validation and Celsius labels. Five cases defer selected imports until the test method runs so a missing API on the starter revision produces a test failure during execution. The original assertions remain intact. Three cases have one hidden test method each, limiting how much a pass demonstrates.

The reference revisions passed all 42 selected hidden tests. Every starter failed at least one hidden test, with 41 failures in total. Both revisions of every case passed the same three public smoke tests. Hidden tests stayed outside the workers’ directories.

## Measurement

Cost and worker seconds per verified fix include failed drafts. A pass requires the public and hidden tests to pass in a clean sandbox. The [cost model](harness-costs.md) applies Standard rates to reported token counts. A worker’s elapsed time includes retries. Summed worker seconds measure the effort to serve all drafts, independent of how many ran at once.

The [paired analysis](../benchmarks/harness/trial_consistency.py) groups all three repetitions of each issue. Two-sided tests for cost and time per verified fix swap labels for whole issues. The 95% intervals resample paired issues 10,000 times. Sign tests count which prompt won more issues, excluding ties. These are exploratory comparisons with no multiple-testing correction. The eight new issues provide a small check on generalization within this repository.

Both runners used frozen sources and rechecked prompt and schema hashes at the model boundary. The fresh sample started while 14 of the original pairs were still active. All 192 workers finished and all 3,668 request records were reconciled, including six interrupted requests without usage. Their retries succeeded. Independent grading took 40.4 seconds for the original set and 25.6 seconds for the new set. The [report script](../benchmarks/harness/adapted_report.py) checks runtime and task identity, rejects incomplete assignments and mismatched prompt or tool evidence, and keeps missing usage visible. Tests exercise altered prompts, a thousandfold surplus of assignments and missing cases. No verdict is cached.

[Original drafts](harness-samples/adapted-original.csv) · [New drafts](harness-samples/adapted-new.csv) · [Pooled summary](harness-samples/adapted-combined-summary.csv) · [Paired effects](harness-samples/adapted-combined-effects.csv) · [By repetition](harness-samples/adapted-repetitions.csv) · [Significance and sensitivity](harness-samples/adapted-consistency.csv)
