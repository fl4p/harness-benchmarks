# Should FreeHand omit Bash descriptions?

16 December 2026 · [Harness guide](harness-tuning.md) · [Pi transcript analysis](harness-transcript-analysis.md) · [Reproduction](../benchmarks/harness/README.md#bash-command-descriptions)

**Keep the stock Bash definition.** Dropping the required human-readable label reliably saved 231 input tokens on the first request. The effect on completed repairs was much less clear. The shorter definition saved an estimated 2.9% per verified fix, passed three fewer drafts and produced fewer multi-call responses. Neither the savings nor the correctness difference was conclusive.

## One field, 72 paired repairs

| Metric | Stock | Without descriptions |
|---|---:|---:|
| Passed public and hidden tests | 53/72 | 50/72 |
| Mean first request, input tokens | 1,921 | 1,690 |
| Mean uncached input per draft | 114,632 | 106,737 |
| Mean output including reasoning | 38,356 | 34,934 |
| Mean reasoning tokens | 29,400 | 26,708 |
| Completed model requests | 1,611 | 1,549 |
| Bash calls | 1,859 | 1,649 |
| Calls with a label | 1,859 | 0 |
| Multi-call opening replies | 12/72 | 5/72 |
| Multi-call replies among replies using tools | 241/1,539 (15.7%) | 128/1,477 (8.7%) |
| Mean seconds per draft | 184.2 | 166.4 |
| Estimated USD per draft | 0.0440 | 0.0403 |
| Summed seconds per verified fix | 250.2 | 239.6 |
| Estimated USD per verified fix | 0.0598 | 0.0580 |

Time and cost per verified fix include unsuccessful drafts. Estimates use [Fireworks Standard token rates](harness-costs.md). Three stock streams and one stream without descriptions retried without reporting usage. Timing includes those interruptions. Restricting the comparison to the 68 fully metered pairs gave 53 versus 50 passes, $0.0548 versus $0.0527 and 224 versus 213 seconds per verified fix.

Both versions passed 47 pairs, stock alone passed six, the shorter version alone passed three and both failed 16. The 95% interval for the pass-rate difference spans −9.7 to +1.4 percentage points. The shorter-to-stock ratios were 0.97 for estimated cost per verified fix (0.87–1.10) and 0.96 for time per verified fix (0.85–1.09). These exploratory intervals resample all three repetitions of each issue together, 10,000 times. They cannot capture provider drift, missing usage or generalization to other repositories.

Order mattered in this sample. In the 36 pairs where the shorter version ran first, it averaged 193 seconds against 191 for stock. When it ran second, it averaged 140 seconds against 177. Different tasks and provider conditions could contribute. The trial does not establish a cache or order effect.

## Where the savings came from

![Completed model requests before and after the first apparent edit in the two paired experiments](harness-samples/schema-phases.png)

The [original transcripts](harness-transcript-analysis.md) show that Pi reached its first apparent source edit after 662 model responses across 72 drafts. FreeHand used 914. Pi also needed fewer later edit turns, 110 versus 165.

In the new FreeHand experiment, removing the label reduced pre-edit Bash calls from 1,189 to 977 and pre-edit model turns from 879 to 807. **Later edit turns rose from 146 to 180.** The extra edits offset some of the early savings. The detector identifies write attempts from commands, so it cannot tell planned changes from corrections.

The [earlier opening probes](harness-batching.md) found more batching with Pi's entire Bash definition. The small test of the description field alone gave 4/24 multi-call openings without the field and 1/24 with it. The larger repair experiment reversed that direction. There is no reliable basis for attributing Pi's batching advantage to this field alone.

## Scope and audit

The runner used FreeHand 0.1.3, Fireworks DeepSeek 1214 Standard high, 24 historical dsdig Python bugs and three repetitions. Each repetition shuffled tasks and balanced which variant ran first. Up to 24 pairs ran concurrently. Each pair ran sequentially in fresh directories. Both workers received the same system template, direct-read task prompt, frozen Claude guidance, Bash sandbox, permissions and smoke tests. Status messages were disabled. No review or overall worker deadline was added.

The [isolated worker shim](../benchmarks/harness/schema_meter.py) selected FreeHand's existing command-and-timeout schema for the shorter variant. The tool's own description stayed intact. The activity display ordinarily falls back to the first nonempty command line when a label is absent. That can expose command details in a shared display. Installed files and defaults were left unchanged.

The offline probe exercised both Bash adapters and verified that deleting the description property and its required entry made the schemas identical. The audit matched every request to the assigned schema hash, checked sandbox launches, reconciled transcript counts with reported usage and replayed all 144 submissions in clean sandboxes. Mismatched, missing or surplus request records stop the audit. Tests cover altered timeouts, reordered records, a thousandfold surplus and zero verified fixes. Unreported streams remain flagged. No verdict is cached. The full audit took 51 seconds and the offline summary took 2.5 seconds.

[Trial records](harness-samples/schema.csv) · [Summary](harness-samples/schema-summary.csv) · [Paired effects](harness-samples/schema-effects.csv) · [Manifest](harness-samples/schema-manifest.json)
