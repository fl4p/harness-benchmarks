# What a verified coding task costs

16 December 2026 · [Harness tuning](harness-tuning.md) · [Cache audit](harness-cache-audit.md) · [Pilot usage](harness-samples/usage.csv) · [Itemized pilot estimates](harness-samples/costs.csv)

These are **USD estimates at public API rates**. The Astra, Luna and Claude runs used subscription routes. Token equivalents cannot establish incremental subscription charges, credits consumed or the remaining quota. Fireworks totals use the listed serverless tier. No invoice or account-specific discount was available.

The [larger worker comparison](harness-paired.md) cost an estimated $19.83 for the original 450 attempts, below the $31.31 pilot projection. Adding the 180 FreeHand search attempts brought the estimate to $24.98.

The [FreeHand follow-ups](freehand-search.md) added 48 repository lookups for $1.29 and 270 interleaved coding attempts for $7.65. Together the four new batches used **$33.92 in modeled API costs across 948 attempts**, split between OpenAI ($31.90) and Fireworks ($2.02). The earlier pilot below is separate. Anthropic was in the pilot only.

The [provider audit](harness-provider-costs.md) found $2.73968 of rated Fireworks Ultrafast usage during the shared window. Other agents were active. The recorded benchmark accounts for an estimated $2.02416. The remaining $0.71552 cannot be assigned to any specific run.

## Pilot results

The table uses the [two Python coding tasks](harness-coding-samples.md). Each cell averages the one or two successful runs with a given configuration. The last column weights the two tasks equally. The four Pi setup failures and two interrupted Claude Code requests have no usable token totals. Their costs remain unknown.

| Model | Harness | Repair | Expiry | Mean per task |
|---|---|---:|---:|---:|
| DeepSeek 1214 Ultrafast | FreeHand | $0.0049 | $0.0163 | $0.0106 |
| Astra 6.3 | Pi minimal | $0.0610 | $0.0647 | $0.0629 |
| Opus 5.5 | FreeHand | $0.0630 | $0.0710 | $0.0670 |
| Astra 6.3 | FreeHand | $0.0707 | $0.0933 | $0.0820 |
| Astra 6.3 | Codex | $0.1843 | $0.1793 | $0.1818 |
| Astra 6.3 | Pi configured | $0.1933 | $0.1986 | $0.1960 |
| Astra 6.3 | Claude Code with adapter | $0.3840 | $0.2525 | $0.3183 |

**Why the smaller Astra prompt cost more.** Pi's first call used roughly 380 more tokens, then reused nearly the entire prior input on its second call. FreeHand first got a cache hit on call four. The [request-level audit](harness-cache-audit.md) identifies how message order and the cache threshold interact. Pricing every fresh Astra input as a 30-minute write would move the means to $0.0687 for Pi, $0.0930 for FreeHand and $0.2042 for Codex.

**Budget extrapolation from those two tasks.** For 90 trials per route the three Astra routes would total $29.40. Applying the same FreeHand DeepSeek usage to both DeepSeek routes would add $1.91. That gives about **$31.31 for 450 attempts** under the pilot assumptions. The task mix, output length and reuse can all change in the larger experiment.

The [C++ tasks](harness-coding-samples.md#freehand-on-two-c-coding-tasks) required more work. For the parser and queue, plain FreeHand cost $0.0101 and $0.0203 on Ultrafast, versus $0.0640 and $0.1128 on Opus. With bounded search, the Ultrafast queue run reached $0.0432 even though it finished sooner.

## Searching the repository

These are separate, ungraded attempts on the [proxy question](harness-tuning.md#bounded-search-benchmark). The search rules changed which evidence workers collected. A lower price can accompany a less complete answer.

| FreeHand route | Without rules | With rules |
|---|---:|---:|
| DeepSeek 1214 direct | $0.1205 | $0.0687 |
| DeepSeek 1214 Ultrafast, pair 1 | $0.1770 | $0.1111 |
| DeepSeek 1214 Ultrafast, pair 2 | $0.1728 | $0.1240 |
| Astra 6.3 | $0.1492 | $0.2025 |
| Opus 5.5 | $0.4802 | $0.4673 |
| Fable 5.2 | $0.9516 | $0.9899 |
| Kimi K3.1 Pro | $0.8514 | $0.2734 |

The pilot CSV covers 35 passing Python and C++ runs and 28 proxy investigations with usable counters, plus six unpriced starts. The 63 priced attempts sum to $12.73. This subset excludes Vertex, older trials with incomplete cache splits and any separate model calls launched by workers.

## Rate card and calculation

Standard global API rates in USD per million tokens, checked 16 December 2026. Fireworks lists the 1214 router under Ultra-fast Preview. The local Pi configuration uses the older 1017 rates and would overstate the 1214 Ultrafast estimates by 3.2×.

| Provider and model | Ordinary input | Cache read | Short write | Output |
|---|---:|---:|---:|---:|
| [OpenAI GPT-6 Luna](https://developers.openai.com/api/docs/pricing) | $0.10 | $0.01 | $0.125 | $0.50 |
| [Fireworks GLM 5.3 Flash](https://docs.fireworks.ai/serverless/pricing) | $0.15 | $0.03 | — | $0.50 |
| [OpenAI Astra 6.3](https://developers.openai.com/api/docs/pricing) | $8 | $0.40 | $10 | $40 |
| [Anthropic Opus 5.5](https://platform.claude.com/docs/en/about-claude/pricing) | $4 | $0.20 | $5 | $20 |
| [Anthropic Fable 5.2](https://platform.claude.com/docs/en/about-claude/pricing) | $8 | $0.20 | $10 | $40 |
| [Fireworks DeepSeek V4.1 Flash 1214](https://docs.fireworks.ai/serverless/pricing) | $0.15 | $0.003 | — | $0.60 |
| [Fireworks 1214 Ultrafast](https://docs.fireworks.ai/serverless/pricing) | $0.375 | $0.0075 | — | $1.50 |
| [Fireworks Kimi K3.1 Pro](https://docs.fireworks.ai/serverless/pricing) | $2 | $0.20 | — | $10 |

- Subtract reads and writes from inclusive input. Multiply each of ordinary input, reads, writes and output by its rate and divide the sum by one million. Reasoning in the reported output is charged once. Local tool time has no separate token rate.
- FreeHand's normalized Anthropic counters include cache creation in total input. The original traces supply the separate writes. The adapter requests ephemeral caching, modeled at five minutes. One-hour writes would cost $8 for Opus and $16 for Fable.
- For Astra and Luna, use recorded writes where available and assume zero if unavailable. Pi can map missing writes to zero. The [OpenAI cache guide](https://developers.openai.com/api/docs/guides/prompt-caching) documents separate 30-minute and 12-hour writes. The sensitivity column assumes every fresh token is a 30-minute write. The trials did not request 12-hour retention.
- No batch, regional, priority, long-context or enterprise adjustments are applied. Cumulative session input can exceed a million across many short requests.

Regenerate the per-attempt table from the repository root with [price.py](../benchmarks/harness/price.py).

```bash
python3 -B benchmarks/harness/price.py > docs/harness-samples/costs.csv
```

The script also accepts a CSV path. It expects normalized inclusive inputs, cached reads, cache writes and output. Missing usage stays unpriced. Unknown models or inconsistent token counts stop pricing.
