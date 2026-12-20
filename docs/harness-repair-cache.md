# Does session affinity help FreeHand on Fireworks?

18 December 2026 · [Repair history](harness-samples/affinity-history.json) · [Paired probe](harness-samples/affinity.csv) · [Reproduction](#reproduction)

**Keep the current relay without a session header.** In 32 matched pairs of synthetic conversations, sending `x-session-affinity` increased uncached input by 18.1% and estimated cost by 16.5%. The median change in uncached input was zero. A few sessions with poor reuse made the header expensive. This is a reason to keep the default, with limited evidence about other times or real repair outcomes.

![Cache credit on follow-up requests in five repair panels and the effect of a session header on uncached input in paired conversations](harness-samples/affinity.png)

## What the relay actually sent

The [prompt study](harness-repair-focus.md) and [Bash grouping study](harness-repair-bundles.md) ran FreeHand compact-both on DeepSeek 1214 Standard. I previously described the trace field `key` as a cache key. It names the field holding the message list, here `messages`. I corrected those reports. The recorded usage and grades are unchanged.

All five manifests identify the same relay, `skills/delegate/scripts/runtime.py` from commit `208da386`. Its outbound request supplied authorization and content type. It did not supply `x-session-affinity`. All 656 archived conversations used bodies without `prompt_cache_key` or `user` at the top level. Every follow-up retained all prior message items and the request frame. This rules out a client history rewrite in these traces. It cannot establish how the provider rendered the prompt or routed individual requests.

[Fireworks documents](https://docs.fireworks.ai/guides/prompt-caching) automatic prefix reuse and optional session routing. The live test uses a unique random header value per conversation, held constant across its six requests. It leaves the control header absent.

## How large was the historical opportunity?

The 656 attempts include repeated work on the same 52 issues. Their estimated model spend was **$10.326**. Across 12,480 follow-ups, 107 requests in 73 workers reported zero cached tokens. Repricing **all** 1,781,239 input tokens on those requests as cached would save at most **$0.262 (2.54%)**. That deliberately generous bound includes new text that had never been sent before. One [Sphinx session](harness-repair-focus.md#one-long-session-changed-the-cost-comparison) contributed 718,641 of those tokens.

Most requests with less credit than usual still received some credit. On 4,890 follow-ups the cached count fell exactly 129 tokens below the preceding input length. On another 4,785 it fell exactly 130 tokens below. I used the latter as a reference and computed `max(0, previous input − 130 − current cached)` for each follow-up. This diagnostic ignores any potential reuse of the previous output.

| Observed cached count, classified in order | Follow-ups | Tokens below reference | Hypothetical discount |
|---|---:|---:|---:|
| Zero | 107 | 1,572,998 | $0.231 |
| Within 130 tokens of the preceding input | 9,675 | 0 | $0 |
| A multiple of 2,048 minus 128 | 1,967 | 1,859,255 | $0.273 |
| Exactly 670 | 292 | 625,011 | $0.092 |
| An older input minus 129 or 130¹ | 427 | 944,330 | $0.139 |
| Other positive credit | 12 | 221,042 | $0.032 |
| **Total** | **12,480** | **5,222,636** | **$0.768** |

¹ Exactly 129 or 130 tokens below any earlier input preceding the immediately previous request. These are numerical patterns. They do not identify a server, cache layout, eviction or expiry mechanism.

Matching that reference everywhere would cut the estimated cost by **7.43%** at the [study rates](harness-repair-bundles.md#what-changed). Partial hits account for $0.536 of this amount. **The zero-credit scenarios overlap.** The $0.768 already includes $0.231 for zero-credit requests. Neither calculation predicts how much the harness can recover.

The historical traces store FreeHand's normalized usage. The chat adapter records zero if both cache counters are missing. Those records alone cannot distinguish an omitted counter from a reported zero. The live probe below requires an explicit cached-token count.

There was little evidence for adding a delay or a keepalive. Credit was zero on 97 of 10,218 follow-ups sent less than two seconds after the preceding response, and 10 of 2,262 after longer gaps. Those groups differ in several ways, including which commands ran. The earlier low-effort study had 89.3% of follow-ups within 130 tokens. The later low-effort panel had 48.6% and the repeat had 43.4%. Effort alone cannot explain this variation.

## Paired session test

Between 21:58 and 22:04 UTC the two arms each sent 192 requests, including 160 follow-ups. Each arm used 1,119,552 input tokens. The input lengths matched in every pair. The [observations](harness-samples/affinity.csv) include 16 high-effort and 16 low-effort pairs.

| Across all conversations | Plain | With session header | Change (paired 95% interval) |
|---|---:|---:|---:|
| Uncached input tokens | 422,640 | 499,160 | +18.1% (+3.6% to +34.7%) |
| Estimated spend | $0.0682 | $0.0795 | +16.5% (+3.3% to +31.6%) |
| Summed time to first text | 220.3 s | 243.5 s | +10.5% (−3.9% to +29.6%) |
| Summed request duration | 245.6 s | 268.6 s | +9.4% (−3.9% to +27.0%) |
| Follow-ups within 130 tokens | 81 | 82 | — |
| Follow-ups with zero credit | 23 | 31 | — |

The header saved uncached input in 13 pairs, used more in 15 and tied in four. Its biggest saving was 4,874 tokens. Its biggest increase was 18,560. Excluding that pair leaves a 14.1% increase in uncached input and a 12.9% increase in estimated spend. Removing the slowest pair by combined request duration cuts the time increase to 2.4%. Neither time interval rules out a speedup.

The [analysis](../benchmarks/harness/affinity_report.py) uses 5,000 paired bootstrap draws, resampling whole conversations together within each effort. Estimated cost rose 19.2% at high effort and 13.7% at low. Both separate intervals include zero. The pooled percentage compares total spend across the evenly split sample in this one time window. Adjacent pairs can share provider conditions, so the interval may understate variation across windows. The two exclusions above are descriptive checks made after seeing the results.

The [probe](../benchmarks/harness/affinity_probe.py) sends synthetic logs directly through the Fireworks chat endpoint using a fresh HTTPS connection on each request. It uses no private prompts or patches. Each pair gets the same generated text and scripted assistant history except for distinct random IDs at the start to prevent cross-conversation reuse. The actual generated reply is discarded. The two conversations run concurrently, with 0.4 seconds between turns in each. Four-pair blocks balance high and low effort and submission order. A separate four-pair pilot checked the stream and is excluded.

Each request allows 24 output tokens. The experiment measures routing under repeated, growing input. It cannot measure repair quality, effects of Bash tools, real reasoning lengths or end-to-end worker speed. Time to first text includes connection setup and ends on the first nonempty reasoning or answer fragment. Total request time ends at stream completion and excludes the between-turn sleeps. Estimates use $0.15 per million uncached input tokens, $0.003 per million cached tokens and $0.60 per million output tokens. No invoices were used.

## Reproduction

The following commands run offline from the repository root. The chart needs Matplotlib.

```bash
/bin/bash -e -o pipefail <<'BASH'
python3 -SB benchmarks/harness/affinity_history.py
python3 -SB benchmarks/harness/affinity_report.py
python3 -B benchmarks/harness/affinity_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_affinity.py'
python3 -B -m unittest discover -s benchmarks/harness -p 'test_cache_exposure.py'
BASH
```

[Public replay](../benchmarks/harness/affinity_history.py) uses the five existing CSVs and manifests. The [archived summary](harness-samples/affinity-history.json) additionally contains the partial-credit counts and gap analysis. Recomputing those requires the private study directories and local transcript archive. Pass `--private "$FOCUS" "$BUNDLE"` to the history script with the two study roots. The original requests and messages stay private.

A fresh paid probe requires the delegate launcher’s Fireworks configuration and PyYAML. Use a new output file. The report expects the same seed and pair count as the probe.

```bash
/bin/bash -e -o pipefail <<'BASH'
dir=$(mktemp -d)
echo "$dir"
python3 -B benchmarks/harness/affinity_probe.py "$dir/observations.csv" --live
python3 -SB benchmarks/harness/affinity_report.py "$dir/observations.csv"
BASH
```

### Checks and limitations

1. Missing pairs, incomplete streams, empty input groups and invalid counts stop analysis. A partial CSV remains available for diagnosis.
2. Tests cover negative, just-over-limit and extreme counts. The paired test also rejects first-turn credit on these fresh histories and credit above the previous input.
3. I verified the live endpoint returned the requested model, usage and streamed text. Each pair must have identical growing input lengths.
4. The history replay checks input CSV digests and the pinned relay fingerprint recorded in the manifests. Private replay checks frozen records, request traces and frame content against their digests. The public aggregates alone cannot establish what the provider received.
5. Replay computes results from scratch. It never writes a successful verification marker. The probe creates a fresh output file and refuses to overwrite a previous one.
6. Synthetic traffic, public CSV replay and private trace analysis have separate scopes. The paid probe did not launch repair workers.
7. An independent reviewer identified that a fully cached synthetic conversation could produce an undefined ratio. A regression test now rejects that input. The public history replay averaged about 4 ms over 20 runs in one process. Private replay took 1.7 seconds including startup on this Mac.
8. The arithmetic checks preserve all recorded observations. They neither assign cache credit to a missing observation nor alter the relay.
