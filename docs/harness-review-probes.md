# When to run a test or ask for another Pi review

17 December 2026 · [Prior effort study](harness-review-precision.md) · [Low review scores](harness-samples/hard-probe.csv) · [High review scores](harness-samples/hard-high.csv) · [Finding ledger](harness-samples/hard-effort-claims.csv) · [Verifier costs](harness-samples/hard-effort-checks.csv) · [Manifest](harness-samples/hard-probe.json)

**Keep low effort for preliminary reviews. Require independent evidence for consequential findings. Keep high as the default for sole or final reviews.** Low produced more directly contradicted claims, particularly in research reviews. Automatically requesting high on the reviewer’s own flag more than doubled the static low bill without catching an additional historical target. For a disputed claim, ask for a focused reproduction against the source. I would leave scratch space available and skip a mandatory probe on every review.

## What did a second review buy?

The low reviewer explicitly requested escalation on **12/16 static** and **11/16 scratch** reviews. The table keeps findings from both passes and counts each target once per input. The first three rows are measured. The remaining rows replay routes using the same independent high answers, charging for every selected call.

| Policy | High calls | Second reviews | Hits / 11 | Alarms | Hits with quiet correction | Est. USD | Sum s |
|---|---:|---:|---:|---:|---:|---:|---:|
| Always high, static | 16 | 0 | 6 | 3 | 3 | 0.4510 | 2,505 |
| Always low, static | 0 | 0 | 7 | 4 | 4 | 0.3309 | 1,602 |
| Always low, scratch | 0 | 0 | 7 | 3 | 4 | 0.3886 | 1,578 |
| Static low, then high on flag | 12 | 12 | 7 | 4 | 4 | 0.7138 | 3,800 |
| Scratch low, then high on flag | 11 | 11 | 7 | 3 | 4 | 0.6932 | 3,335 |
| Static low, then high on flagged firmware | 3 | 3 | 7 | 4 | 4 | 0.4769 | 2,708 |
| Scratch low, then high on flagged firmware | 3 | 3 | 7 | 3 | 4 | 0.5002 | 2,478 |
| High for firmware, static low elsewhere | 4 | 0 | 6 | 4 | 3 | 0.3880 | 2,251 |
| High for firmware, scratch low elsewhere | 4 | 0 | 6 | 3 | 3 | 0.3851 | 2,097 |

**The automatic second pass added no coverage.** High missed the repeated current derating that both low reviewers caught. Replacing the flagged answers with high’s answers lost that catch and yielded 6/11 for all four escalation rules. Directly routing firmware to high saved about 14% against always-high but also missed that defect. Two firmware changes provide little evidence for choosing a model effort by domain.

**Sensitivity.** The slowest high reviewer took 586 seconds on the corrected late-telemetry case, with 45,458 reasoning tokens. Removing both versions of this change leaves all three single-pass strategies at 6/10. The broad escalation rules cost $0.557 and $0.501 for the remaining 14 inputs versus $0.364 always-high. Substituting either of the two earlier native high batches from the [effort](harness-review-precision.md) and [prompt](harness-hard-reviews.md) studies also yielded no additional target on escalation. Those earlier prompts lacked the routing line. Reusing the same cases does not increase the number of independent examples.


## Did scratch tests help?

Both low-effort arms caught **the same seven of eleven targets**. Each missed the raised exponent, the two gutter errors and the unverified axis. Both raised related issues on the corrected grid, title and status cases. Requiring a catch before the fix and silence in that category afterward leaves **four targets each**. The static review also warned about a neighboring panel on the corrected gutter case. Counting only the narrower historical trigger would remove that extra alarm.

| Low review | Hits | Alarms | Est. USD | Sum s | Median s | Bash | Failed tools | Output | Reasoning |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Static | 7/11 | 4 | 0.3309 | 1,602 | 103 | 176 | 5 | 316,747 | 299,460 |
| Scratch | 7/11 | 3 | 0.3886 | 1,578 | 95 | 250 | 30 | 351,978 | 301,552 |

The scratch instruction used **42% more tools**, with increases in all eight families (paired p = 0.008). It cost 17% more overall (p = 0.28) and was faster on 10/16 inputs, close to even on summed time (p = 0.85). The 12 Python reviews cost $0.2175 static and $0.2145 with probes. The four C++ firmware reviews cost $0.1134 and $0.1740. These are small, heterogeneous samples.

I checked the Bash commands and outputs after separating tool logs from final answers. All 16 scratch reviews ran at least one synthetic experiment. The 12 Python reviews exercised imported, copied or extracted source, sometimes with stubbed dependencies. Two firmware reviews extracted production functions. The other two used a handwritten Python model or C++ snippets, which can reproduce a mistaken assumption. For example, a C++ snippet produced 10, 5 and 2.5 A across repeated updates. The independent firmware regression confirms the repeated derating. Static reviewers also ran small language checks such as lowercasing Ω. I found no project execution in the static arm.

**A specific source of friction.** Six scratch reviews encountered directory-creation errors in nine tool results. The Mac sandbox allows writes in the assigned directory while restricting access to its ancestors. I reproduced failures with both `mkdir -p "$TMPDIR/root/sub"` and bare `mktemp -d`. Running `cd "$TMPDIR" && mkdir -p local/sub` or `mktemp -d "$TMPDIR/test.XXXXXXXX"` worked. Save the original working directory when a test needs project files. A tool error is a Pi error flag, while the separate scratch and traceback counts use output text and can overlap. A failed subcommand can be masked by a later successful command. These counts do not measure seconds lost.

## Does low effort produce more false positives?

Two same-model checks agreed on 146/175 classifications. They agreed that **9 low claims and 1 high claim were contradicted**. Those occurred in 8/30 low answers and 1/30 high answers. Low also produced fewer unresolved claims. The difference in supported share was inconclusive (p = 0.56). Restricting the denominator to resolved findings would favor high while excluding twice as many high claims. Neither calculation establishes true precision.

| Suite | Effort | Supported | Contradicted | Irrelevant | Unresolved | Total |
|---|---|---:|---:|---:|---:|---:|
| Research | Low | 25 | 7 | 1 | 9 | 42 |
| Research | High | 23 | 1 | 1 | 20 | 45 |
| Historical | Low | 39 | 2 | 0 | 4 | 45 |
| Historical | High | 37 | 0 | 0 | 6 | 43 |
| Both | Low | 64 | 9 | 1 | 13 | 87 |
| Both | High | 60 | 1 | 1 | 26 | 88 |

I checked the ten contradictions against the frozen code. The clearest errors were factual. One low review invented a block at 240 in `range(0, 240, 60)`. Another said the overlap check omitted a dataset that the code explicitly included. A high review confused the horizontal scale filter with the vertical scale used to choose a model.

| Claim IDs | Check against the source |
|---|---|
| C0104 | `read_base.run` ends at block 180. The queue waits for that block. |
| C0304, C0305 | `rank_model.py` owns the cut rule and is hashed. `rank_trial.run` adds the presence development inputs to the overlap check. |
| C1102, C1108 | `infer_curves` accepts linear x and `combine_heights` dispatches by y. A linear-x log-y chart can reach the trained branch. C1108 also correctly describes exclusion of nonlinear x. |
| C1103 | `paired` returns the baseline first and updated labels second. The caller retains the second value. |
| C1604 | The numeric-word boundary matches the documented rule for the left gutter. The proposed layout can leave text unblanked. Whether that is a defect depends on the layout contract. |
| C1704 | On both cited variants the actual current-title regex matched the suffix `On-Resistance vs. Drain Current` in a synthetic check. |
| C2005 | `limit_trial.run` passes false for the previous model’s paired input. `metadata` keeps the two typical slots. |
| C2404 | `read_base.source` calls `lock_curve` and the label lock checks the recipe including the steep generator. |

The pooled contradiction difference was 9.2 percentage points (exploratory paired p = 0.019). The result depends on classification. Treating C1604 as unresolved gives p = 0.038. Also treating C1108 as unresolved gives p = 0.063. Counting contradicted and irrelevant together gives p = 0.051. These comparisons were chosen after inspecting the classifications. I would verify low-effort claims before acting on them, especially in research reviews.

The 26 grouped checks cost $0.623 and 2,516 summed seconds. The 60 per-answer checks cost $0.925 and 3,667 seconds. These were evaluation expenses. Checking every finding twice would erase the low-effort savings.

## Design

These are offline code reviews with paid model inference. I used the same minimal Pi native system prompt, DeepSeek 1214 Standard via Fireworks, read-only Bash, no memory and no tools with network access. No production settings changed. Estimates use $0.15 per million uncached input tokens, $0.003 cached and $0.60 output including reasoning. Seconds sum individual calls including startup and tools. Clients overlapped. Timings reflect provider load and concurrency. The modeled routes add serial times and exclude the cost of reconciling multiple answers.

**Scratch tests.** For each [historical change](../benchmarks/harness/hard_cases.py), two fresh low reviewers examined the earlier snapshot and two examined the correction. I reversed submission order between revisions. Both arms had the same sandbox and access to a partial production snapshot. One brief requested inspection only. The other requested a synthetic reproduction where feasible, permitting Python or C++ snippets in scratch space. Neither received the hidden tests, revision labels, a diff or project data. I reran the hidden Python and C++ tests outside both arms. Their results matched the original calibration. I graded shuffled answer texts without the assignment key. Prior trace inspection and test descriptions can make some answers recognizable. The [rubric](../benchmarks/harness/hard-grading.md) includes the same broad marker category as the [previous study](harness-review-precision.md). A target alarm counts a matching report on a correction even if a related problem remains. The stricter score requires an earlier hit and no matching alarm. It tests discrimination of the change, not total bug count.

**Precision.** I used the previous effort study's 30 low and 30 high reviews on identical inputs. These are separate from the scratch comparison. I split out top-level adverse findings from the pinned answers, preserving each support-audit section as a unit and omitting favorable checks. A finding can include several mechanisms. Repeats count since each takes time to check. Two fresh high sessions checked each finding against the same source, without effort labels. One pass grouped by task and snapshot except for long support reviews. The other grouped by answer. Item order and identifiers changed. Both used the [same classification instructions](../benchmarks/harness/hard_precision.py). I counted a finding as supported, contradicted or irrelevant only on agreement. Any disagreement or unresolved judgment counted as unresolved. These are same-model estimates. Correlated errors and missing context limit the interpretation of agreement.

**Routing.** Both low briefs requested a separate final line. Important unresolved consequences, physical damage or silent data corruption warranted ESCALATE. Everything else warranted ROUTINE. An unrecognized answer routes as ESCALATE. I chose the following comparisons after seeing frequent escalation flags and before grading the high comparison. The broad rule follows the flag on all snapshots. The narrower rule follows it only for firmware. Direct routing sends firmware straight to high and the remaining snapshots to low. These domain rules are exploratory. Two firmware changes cannot establish a general safety policy.

A fresh high reviewer received the static task for each snapshot, independent of the low answer and its decision. Replaying a route can therefore reuse those same high answers as the always-high comparison. It charges for both passes on every escalation. A replacement policy uses only the last answer. A union policy retains every distinct target and alarm from either pass, consistent with the [earlier replay](harness-review-escalation.md). This is an independent second review. A targeted follow-up with the first answer in context would be a different experiment.

Paired two-sided tests swap whole task families, keeping repetitions and revisions together. For precision, I recompute the difference in pooled support fractions after every swap. For the scratch study, I compare paired family totals. The samples share projects, and these exploratory tests involve multiple comparisons.

## Reproduction

The following analysis uses committed CSVs and makes no paid calls.

```bash
/bin/bash <<'BASH'
set -eo pipefail
for metric in S F FR; do
  python3 -B benchmarks/harness/hard_claim_summary.py docs/harness-samples/hard-effort-claims.csv --contrast "$metric"
done
python3 -B benchmarks/harness/hard_escalation.py
python3 -B benchmarks/harness/hard_escalation.py --omit late
python3 -B benchmarks/harness/hard_escalation.py --prior effort
python3 -B benchmarks/harness/hard_escalation.py --prior original
BASH
```

The replay prints replacement and union rows. A trailing plus means union. The clean column counts hits with a quiet correction. The estimated $2.72 experiment cost covers 32 low reviews, 16 high reviews and 86 verifier calls. Replayed policies reuse those reviews. The earlier 60 answers, development, independent script review and parent work are excluded.

The live version requires the same Mac, delegate setup, local Git histories and private input directories as the [effort comparison](harness-review-precision.md#reproduction-and-safeguards). Use the directory containing the earlier `studies` and `controls` folders as `EFFORT`. Only the precision rerun needs the original answers. The following commands make paid calls. The two precision batches and low comparison overlapped here. The pilot ran on the first two low jobs. To recalibrate from scratch, run `hard_reviews.py` on an empty private directory with `--controls` and no `--live` and use the resulting cases and calibration for both review stages.

```bash
/bin/bash <<'BASH'
set -eo pipefail
umask 077
ulimit -c 0
: "${EFFORT:?Private original effort directory required}"
d=$(mktemp -d "$HOME/.local/state/delegate/probe.XXXXXXXX")
echo "$d"
mkdir "$d/pair" "$d/high"
for stage in pair high; do
  cp -R "$EFFORT/controls/cases" "$EFFORT/controls/calibration.json" "$d/$stage/"
done
p=benchmarks/harness/hard_probe.py
v=benchmarks/harness/hard_effort_claims.py
python3 -B "$p" "$d/pair" --live --limit 2
python3 -B "$p" "$d/pair" --live --workers 7
python3 -B "$v" "$EFFORT" "$d" --live --workers 5
python3 -B "$v" "$EFFORT" "$d" --live --single --workers 6
python3 -B "$v" "$EFFORT" "$d" --export
python3 -B "$p" "$d/high" --high --live --workers 6
BASH
```

Grade each shuffled `blind.json` before joining the key. Map every ID to an array of target codes in the corresponding `grades.json`. Replace `--live` in the two full review commands with `--grades "$d/pair/grades.json"` or `--grades "$d/high/grades.json"` and redirect stdout to separate CSVs. The answer text may reveal that a reviewer ran a probe. All prompts, source snippets, tool logs and answers stay private. The support judgments and target codes require review when using other answers.

### Checks and limits

1. An incomplete transcript, missing claim verdict or invalid task assignment interrupts the export. An unrecognized routing flag cannot silently authorize a low-only decision under the broad rule.
2. Missing, reversed, duplicated and mismatched tool events are rejected, including a 100-fold duplication. The replay rejects incomplete paired inputs and nonfinite costs.
3. I tested Python and compiled C++ in the reviewer sandbox, then independently reran the hidden pre/post regressions. Cases match the pinned source bytes.
4. The manifest records hashes of the benchmark code and exports. Each review row binds its answer and private tool log. The precision splitter requires matching answer digests and assignments from the earlier study.
5. Existing incomplete runs halt resumption. Disagreements remain unresolved. No verifier result is cached as a clean review.
6. Assignment, provider, effort, prompt, charged tokens and price are checked against the local launch records. Measured calls and replay totals are separate. SHA-256 digests document provenance. They cannot certify the truth of a finding.
7. I checked the event-order failure before fixing it, tested known-bad histories and exercised the malformed rows in the offline tests.
8. The event check now matches each completion to a pending Bash call. This changes acceptance of malformed traces. It leaves the reviewer sandbox and model instructions in production unchanged.

I measured a median of about 3.6 ms per tool log for parsing and checking all 32 low runs five times with bytes in memory. An independent reviewer examined the scripts. Two of its repository-wide searches ran beyond the relevant directories, so I stopped those searches and let the review continue. Those commands were outside the timed benchmark.

The reviewer identified two real edge cases. A compliant CLEAN answer followed by its routing flag could be graded as a hit. Identically named tasks in separate suites would have been swapped together. Both regression tests failed on the initial implementation. The grader now checks the first line and the permutation uses both suite and task. Checking a short flagged answer averaged 0.22 microseconds over a million iterations. Computing a complete 15-family contrast took 0.13–0.16 seconds here. The earlier 60 effort scores and the new 32 low scores regenerated byte for byte. Task names in these suites do not collide.
