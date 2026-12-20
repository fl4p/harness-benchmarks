# How much review effort pays off?

17 December 2026 · [Original comparison](harness-hard-reviews.md) · [Research CSV](harness-samples/hard-effort-studies.csv) · [Historical CSV](harness-samples/hard-effort-controls.csv) · [Claim ledger](harness-samples/hard-precision.csv) · [Extra findings and evidence](harness-samples/hard-extras.csv) · [Verification time](harness-samples/hard-checks.csv) · [Manifest](harness-samples/hard-followup.json) · [Follow-up on scratch tests, precision and escalation](harness-review-probes.md)

**Use native Pi low for preliminary reviews with an independent check to follow. Keep native high for sole and final reviews.** On 30 paired inputs, low cost 37% less and took 33% less summed time. The direction of the coverage difference depended on the task. No setting reliably found every important issue. For consequential claims, the most useful follow-up was to check a concrete trigger against code or a test.

Two separate measurements inform this recommendation. The effort comparison used **60 new reviews**. The precision check examined **the previous 60 reviews**, all at high effort. It cannot tell us whether low produces more false alarms. No routing defaults changed.

## Low versus high on the harder reviews

Both arms used minimal Pi with the native prompt, DeepSeek 1214 Standard via Fireworks, read-only Bash, offline tools and no injected memory. Each job started fresh. The prompts and input snapshots were identical within each pair. The [original target rubric](../benchmarks/harness/hard-grading.md) and submission order were reused, replacing the investigation arm with native low. The high baselines were freshly run. I graded shuffled answers without the effort or revision labels, then joined the key. Task names and answer wording remained visible.

| Suite | Effort | Target hits | Alarms | Est. USD | USD/hit | Sum s | Median s | Bash | Requests | Reasoning tokens |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Research | High | 27/48 | 0 | 0.5491 | 0.02034 | 2,773 | 141.1 | 590 | 328 | 381,762 |
| Research | Low | 24/48 | 0 | 0.2967 | 0.01236 | 1,754 | 88.6 | 352 | 293 | 199,645 |
| Historical | High | 6/11 | 1 | 0.3960 | 0.06601 | 1,939 | 106.7 | 160 | 135 | 406,028 |
| Historical | Low | 7/11 | 2 | 0.3004 | 0.04292 | 1,400 | 71.7 | 158 | 156 | 259,025 |

Low was cheaper on **24/30** inputs and faster on **26/30**. The two suites together cost $0.9452 at high versus $0.5971 at low. The historical jobs show why Bash counts alone are a weak cost proxy. Low made nearly as many tool calls, made more model requests and spent 36% fewer reasoning tokens.

**Research.** Seven multi-file studies each ran twice per setting, reversing submission order. Low saved 46% of cost and 37% of time. High caught the unlocked evaluation population on both support-policy reviews. Low missed it both times. Excluding that one long study leaves a 19–19 tie on 38 opportunities at $0.297 high versus $0.171 low. Across the two repetitions high covered 17/24 unique targets and low covered 15/24. Low led 13–12 in round one, then trailed 11–15. The earlier native high arm got 36/48 on the same research briefs. That nine-hit swing exceeds the three-hit gap here.

The original regex grader scored 33 versus 29. Blind grading required an explained failure or limitation. For example, a speculative axis-gate mismatch without the evaluation-denominator consequence did not earn the paired-coverage point. I credited a mixed vote/offset treatment as a confound and gave credit for the primary queue-order risk even when the answer also proposed an incorrect final repeat block. Treat a one-hit difference cautiously.

**Historical changes.** Six Python changes and two C++ changes each had one earlier and one corrected snapshot. Low saved 24% of cost and 28% of time. Its sole additional hit traced repeated current derating during delayed cell telemetry in Fugu. Both prompts raised a related panel-refusal issue on the correction, and low also flagged a merged-grid variant. Requiring a hit on the earlier version and silence on that category after correction leaves **5/11 each**. The broad marker category credits misindexed exported samples as in the original comparison. Excluding it leaves 5/10 high and 6/10 low. A related risk on the correction may be valid. This score measures discrimination of the historical change.

**Uncertainty.** Two-sided exact sign flips of paired family totals give p = 0.016 for research cost and time, 0.016 for historical cost and 0.008 for historical time. For hits the values are 0.69 and 1.00. Small samples, multiple comparisons and shared sources make these exploratory. Equal quality is unproven. There were up to eight research clients and five historical clients, with other verification jobs running concurrently. Summed seconds include startup, model time and tools. Provider load and concurrency can affect them. Estimates use the [same token prices](harness-hard-reviews.md#what-changed-in-these-reviews) as before.

## What was in the extra findings?

Of 181 top-level findings, 92 discussed a category credited or flagged in the original answer. The other **89 findings in 45 answers** are the focus here. The unit is a reported finding. Repeated reports count because each takes time to check. One finding may cover several mechanisms, so these counts cannot be added to target hits or interpreted as unique defects.

| Original suite | Prompt at high | Extra findings | Supported | Contradicted | Irrelevant | Unresolved | Verification s | Est. USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Research | Native | 14 | 8 | 0 | 3 | 3 | 655 | 0.177 |
| Research | Investigate | 17 | 7 | 4 | 3 | 3 | 305 | 0.082 |
| Historical | Native | 29 | 19 | 0 | 1 | 9 | 528 | 0.136 |
| Historical | Investigate | 29 | 22 | 0 | 1 | 6 | 379 | 0.106 |
| Total | Both | 89 | 56 | 4 | 8 | 21 | 1,867 | 0.501 |

I counted an actionable fault or material study limitation with a supported trigger as supported. A contradicted claim conflicts with the code. An irrelevant claim can be true but outside the requested path. Unresolved covers mixed claims, missing caller evidence or uncertain impact. By this standard **63% of extra findings were supported**. The share among resolved findings was 56/68, or 82%. Dropping the unresolved cases can overstate precision. Native had 27/43 supported and investigate 29/46. The four contradicted extras all came from investigation-style research reviews. The small set, repeated issues and shared grader prevent a general precision ranking.

### What the checks cost

A fresh high-effort Pi verifier checked just the extras from each original answer, with the original code and scope. The 45 checks took 31.1 summed agent minutes and 620 Bash calls. Median time was 29.1 seconds per checked answer. This would add 25% of the original 7,379 seconds and 27% of the original $1.868. These are **measured agent verification costs**. Human checking time and the original parent's attention were never recorded.

- Seven checks contained only contradicted or irrelevant findings. They took 243 seconds and $0.066. Counting the full duration of every check with at least one such finding gives 416 seconds and $0.112 across 11 checks. The time attributable to individual findings in a mixed check is unknown.
- Twelve checks had no supported finding, including unresolved cases. They took 443 seconds and $0.123. An unresolved risk can still deserve investigation.
- The apparent prompt difference in verification time is sensitive to long calls. The three longest native checks alone took 446 seconds of the 499-second gap. Verification time describes this particular workload.

### How the findings were checked

I split the original frozen answers into top-level adverse findings, including methodological limitations, and excluded favorable summaries and one CLEAN answer. I inspected the special cases and text left outside the extracted items. The [splitter](../benchmarks/harness/hard_precision.py) is specific to those answer hashes. The [topic mapping](../benchmarks/harness/hard-matches.txt) joins one or more items to each original rubric code. The resulting union for every answer matches its blind grade.

A separate verifier first examined all 181 anonymized items in 26 batches. The batches grouped the same task and snapshot, with each long support answer separate. The verifier saw the original assignment and findings, without the arm, previous score or correction label. It marked 142 supported, 6 contradicted, 11 irrelevant and 22 unresolved. This cost $0.663 and 2,426 agent seconds for the entire classification exercise. Those batches share inspection work across answers. Only the separate 45 extra-only calls above supply per-answer time.

The two passes agreed on 77/89 extra classifications, including 66 joint support votes. They used fresh sessions of the same model, so correlated errors are possible. I adjudicated the extras from the evidence, inspecting disputed mechanisms and testing selected claims. The [89 decisions](harness-samples/hard-extras.csv) include a short basis for each. I retained uncertainty when the local fault did not establish the reported downstream effect. I revised 11 unanimous votes and accepted one disputed finding as supported. The original reviewer outputs and verifier explanations remain private.

- **Supported beyond the targets.** On the historical vector fixture, the original unit helper returned no match for Ω after lowercasing and gave both MOhm and mOhm the milli factor. The linear calibration helper returned 100 for an identity mapping at 2. These are observations on pinned snapshots.
- **Contradicted.** The claim that calibration dropped 120 charts overlooked the second conditional in `contact_trial.samples`. With synthetic loaders, 480 + 240 + 120 returned 840 IDs. The alleged missing overlap check in `rank_model.select` calls `study.disjoint` on a combined list. A duplicate in the second list raised the expected error. These isolated function probes used synthetic inputs without executing an extraction.
- **A verifier can miss a real defect.** The first verifier rejected C2404 on the assumption that output could never exceed the active current limit. The earlier host regression had already measured a 10 A cap falling to 2.5 A after two releases. I kept the original target hit. This example is outside the 89 extras and illustrates the limits of an automated precision score.

## Reproduction and safeguards

Recompute both comparisons from the committed CSVs without credentials or network access.

```bash
/bin/bash <<'BASH'
set -euo pipefail
for suite in studies controls; do
  python3 -B benchmarks/harness/hard_review_summary.py --effort-pair \
    "docs/harness-samples/hard-effort-$suite.csv"
done
python3 -B benchmarks/harness/hard_precision_summary.py
BASH
```

The live experiment requires the private original launch directory, the local source histories and the environment described in the [original reproduction notes](harness-hard-reviews.md#reproduction). The commands below start paid jobs sequentially. In this experiment the four batches overlapped. Each pass uses a fresh reviewer per job. The original snapshots were copied locally and rechecked against their fingerprints.

```bash
/bin/bash <<'BASH'
set -euo pipefail
umask 077
ulimit -c 0
: "${ORIGINAL:?Set ORIGINAL to the private original hard-review directory}"
d=$(mktemp -d "$HOME/.local/state/delegate/review-followup.XXXXXXXX")
echo "$d"
mkdir "$d/studies" "$d/controls"
cp -R "$ORIGINAL/work" "$ORIGINAL/snapshot.json" "$d/studies/"
cp -R "$ORIGINAL/controls/cases" "$ORIGINAL/controls/calibration.json" "$d/controls/"
run=benchmarks/harness/hard_reviews.py
verify=benchmarks/harness/hard_precision.py
python3 -B "$run" "$d/studies" --effort-pair --live --workers 8
python3 -B "$run" "$d/controls" --effort-pair --controls --live --workers 5
python3 -B "$verify" "$ORIGINAL" "$d" --live --workers 6
python3 -B "$verify" "$ORIGINAL" "$d" --extras --live --workers 7
python3 -B "$verify" "$ORIGINAL" "$d" --export
BASH
```

Grade each effort suite's `blind.json` against the rubric before opening its key. Save `grades.json` mapping every ID to an array of codes. Use the same effort commands with `--grades "$d/studies/grades.json"` or `--grades "$d/controls/grades.json"` in place of `--live`, redirecting stdout to separate CSVs. Set `d` to the printed path in the new Bash shell. Independent adjudication uses the private `reasons.json`, the answers and code. The resulting evidence ledger is a judgment, so rerunning verification can change it.

**Integrity checks.** I matched all 131 distinct benchmark launches to the log, including provider, model, route, effort, prompt, memory setting, token accounting and price. All four exports regenerated byte for byte. The [manifest](harness-samples/hard-followup.json) binds the sources, assignments, original evidence and exports. The $2.71 estimated total covers the 60 fresh reviews and 71 verifier jobs. Development, independent code review and parent work are excluded.

The exporter rejects incomplete launches or unmatched grades. It rechecks completed jobs on resume. I changed a token count by one and to ten billion and swapped the configured effort. All mutations failed verification. Tests also reject omitted, malformed, duplicated or substituted verdict IDs. Record checks averaged about 90–160 microseconds over 1,000 calls per suite with telemetry in memory. Auditing the two verifier passes took about 6.3 seconds including source checks.

A code reviewer raised concerns about dropped continuation lines, special-case splitting and per-answer attribution. Inspection of the frozen texts found one finding in each of the three whole-answer exceptions. The other excluded text comprised headings, caveats, summaries and positive checks. I kept shared batch time separate and made both verifier commands use the same parent directory. I also corrected a summary bug that consumed an iterator before summing dollars and added a regression test for it.
