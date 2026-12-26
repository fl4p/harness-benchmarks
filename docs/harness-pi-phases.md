# Would switching effort after exploration pay off?

21 December 2026 · [Paired study](harness-deepseek-effort.md) · [Per-call counts](harness-samples/pi-phases.csv) · [Analysis](../benchmarks/harness/pi_phases.py)

**Skip the paid crossover for now.** Switching to high after the first command batch beyond inspection projects 3.3% lower spend. Even waiting through the first apparent edit projects only 5.3%. Both fall well below the proposed 15% saving per verified repair if success counts hold steady.

## What we can estimate

We have two complete paths per issue, one always high and one always low. To approximate a switch, replace the cost of the opening calls on the high path with the cost of the corresponding opening on the low path. Keep the remaining high path and its outcome fixed. This is a screening estimate. A real switch could change the diagnosis, later calls, cache hits and success rate in either direction. No mixed run was observed.

| Use low through | High prefix USD | Low prefix USD | Projected saving relative to full high spend | Paired 95% interval |
|---|---:|---:|---:|---:|
| Five calls | 0.1847 | 0.1745 | 0.8% | −0.4 to 2.2% |
| First batch beyond inspection | 0.2609 | 0.2211 | 3.3% | −2.0 to 8.5% |
| First detected edit | 0.5902 | 0.5256 | 5.3% | 0.1 to 11.0% |

A decision can use only past commands. The triggering call therefore runs at low effort. If no trigger occurs, the prefix covers the whole attempt. Waiting through an edit risks doing the difficult implementation at low effort. With interrupted and timed-out pairs removed (54 pairs), the two command-based estimates become 5.7% and 6.1%. On the 31 pairs where both solved the issue they become 7.6% and 11.3%. Conditioning on success is descriptive only.

## Where the spend went

| Action ending the response | High calls | Low calls | High reasoning tokens | Low reasoning tokens | High USD | Low USD |
|---|---:|---:|---:|---:|---:|---:|
| Inspection or unclassified | 716 | 597 | 400,320 | 319,336 | 0.6144 | 0.4885 |
| Probe or setup | 233 | 196 | 155,558 | 106,855 | 0.2246 | 0.1656 |
| Edit | 196 | 161 | 181,373 | 119,392 | 0.2570 | 0.1863 |
| Verification | 132 | 112 | 42,008 | 26,409 | 0.0928 | 0.0707 |
| No command | 58 | 59 | 9,850 | 9,891 | 0.0320 | 0.0282 |

Inspection spans the entire run. High averaged $0.000858 per inspection call and low $0.000818. Multiplying the 119 extra calls by the midpoint of the two prices accounts for 79% of the inspection spend gap. This is an accounting decomposition. We cannot infer which calls were dispensable.

Command patterns assign one label per response, prioritizing edits, verification and probes over inspection. Mixed batches, temporary scripts and unusual shell syntax can be misclassified. Diagnosis can occur in any category. The five-call estimate avoids these labels entirely.

## Reproduction

The export covers 2,460 responses from 59 fully metered minimal Pi pairs on Fireworks DeepSeek Flash 1214. Sphinx 9997 lacks complete high usage. I reconciled request counts and uncached, cached, output and reasoning tokens for each included trial against the paired CSV. Prices per million are $0.15 uncached, $0.003 cached and $0.60 output including reasoning. The denominator is $1.22085276 high spend across all 59 issues. Intervals resample paired issues 20,000 times with seed 20261221. They capture task composition only and ignore repository clustering. The full low versus high spend interval differs from the original cost-per-pass interval because the latter resamples pass counts too.

Run `/bin/bash -c 'python3 benchmarks/harness/pi_phases.py'` with NumPy from the repository root. Each row gives high then low totals in calls, reasoning tokens and billionths of a dollar, followed by the percentage saving and interval. Passing the original live directory as an argument instead exports CSV using private archived Pi events. The CSV omits prompts, commands and model text.
