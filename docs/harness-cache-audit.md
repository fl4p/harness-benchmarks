# Why minimal Pi reused more Astra input

16 December 2026 · [Coding samples](harness-coding-samples.md) · [40 requests](harness-samples/astra-cache.csv) · [Original run totals](harness-samples/python-results.csv)

## Second request reuse

**For short, multi-request Astra coding tasks, the [optional coding profile](../freehand/README.md#short-astra-coding-workers) cut estimated cost per solved task by another 12.0%.** It brought the first cache read forward to request two on every problem. Use the plain profile for single-response work or prompts already above the cache threshold. The longer profile did not show a speed improvement.

The [OpenAI prompt caching guide](https://developers.openai.com/api/docs/guides/prompt-caching) specifies a minimum eligible prefix of 1,024 tokens for Astra. In the first experiment below, the installed adapter preserved the prefix but all 30 opening prompts fell short. Explicit breakpoints still have to meet that minimum.

I reran both profiles with the installed adapter on Astra 6.3 medium through the Codex backend. Each of the 30 Python problems got one attempt per profile in a shuffled 60-attempt batch with ten workers. The [coding instructions](../benchmarks/harness/astra-coding.md) cover targeted reads, preserving existing behavior, testing and concise reporting. Including FreeHand's wrapper, they added an average of 217 tokens to the first request. The only change between arms was this entry in the isolated worker profile. A separate smoke pair is excluded.

| Metric | Plain | Coding profile |
|---|---:|---:|
| Verified tasks | 29/30 | 29/30 |
| First input range | 845–975 | 1,062–1,192 |
| Cache hits on request two | 0/30 | 30/30 |
| Hits on all follow-up requests | 41/76 | 82/82 |
| Total input | 128,462 | 155,600 |
| Cached input | 49,121 (38.2%) | 99,883 (64.2%) |
| Uncached input | 79,341 | 55,717 |
| Output including reasoning | 13,617 | 14,242 |
| Tool calls | 76 | 82 |
| Modeled cost per verified task | $0.04135 | $0.03639 |
| Median elapsed time | 15.41 s | 15.88 s |
| Worker seconds per verified task | 17.16 | 18.61 |

On request two, every coding run reused the entire previous input except three tokens. Across all follow-ups, the profile reused 99,883 tokens out of 102,201 tokens in the immediately preceding inputs (97.7%). This measures reuse relative to the prior request size. The 64.2% figure includes cold first requests and new work on later turns. **Uncached input fell 29.8%** even as total input grew.

The coding profile was cheaper on 29/30 problems (unadjusted two-sided sign test p = 0.000000058). It finished sooner on 11/30 (p = 0.20). Five tasks required more tool calls, and one slow `typed-points` attempt accounted for 35.8 of the 42.0 additional worker seconds. Both arms failed the same `domain-errors` check. The comparison measures the combined effect of guidance and earlier caching. It does not isolate a pure prompt-length effect or establish performance on larger projects.

Costs include failures at [API-equivalent rates](harness-costs.md#rate-card-and-calculation). The backend reported zero writes. Pricing every uncached token as a short write gives $0.04682 and $0.04023 per verified task. These are estimates for the observed tokens, independent of subscription charges. Neither arm used Fireworks.

[Results](harness-samples/profile-results.csv) · [Manifest](harness-samples/profile-manifest.json) · [Reproduction](../benchmarks/harness/README.md#astra-cache-reuse-on-the-second-request)

## Live fix

The [installed Astra adapter](../freehand/astra-prompt-cache.md) now sends the stable framework prompt as the first developer message. A live test shuffled one control and one patched attempt for each of the 30 Python problems, using Astra 6.3 medium on the Codex backend, 10 workers, the same corrected sandbox and no extra search instructions. The two isolated FreeHand packages differed only in `runtime/providers.py`. Each trace was checked for the expected prompt layout, unchanged prefixes and model effort. All submissions were graded and replayed.

| Metric | Original | Patched |
|---|---:|---:|
| Verified attempts | 29/30 | 29/30 |
| Sessions with any cache read | 1/30 | 26/30 |
| Requests with reads | 1/109 | 40/106 |
| Cached / total input | 1,741 / 132,880 | 48,051 / 130,342 |
| Fraction of input reused | 1.31% | 36.87% |
| Mean first input | 879 | 880 |
| Mean output | 454 | 449 |
| Modeled cost per verified task | $0.05498 | $0.04193 |
| Median elapsed time | 15.01 s | 15.61 s |
| Worker seconds per verified task | 16.64 | 16.34 |

**Modeled cost per verified task fell 23.7%.** The patched worker cost less on 28/30 problems (two-sided sign test p = 0.00000087) and finished earlier on 16/30 (p = 0.86). There is no clear latency improvement. Both variants failed the same non-string parser case. The patch first hit on request three for 24 sessions and request four for two. Four sessions saw no hit. No padding or extra tool calls are required.

The [usage CSV](harness-samples/cache-results.csv) retains all 60 attempts. Costs include both failures. The estimate uses [standard OpenAI rates](harness-costs.md#rate-card-and-calculation). The Codex backend reported zero write tokens. Charging every fresh input as a 30-minute write instead would give $0.0640 and $0.0476 per pass. The [manifest](harness-samples/cache-manifest.json) records the shuffle and adapter hashes. The patched hash matches the installed adapter. See [the reproduction notes](../benchmarks/harness/README.md#astra-prompt-cache-comparison).

## Earlier pilot

**Minimal Pi paid for fewer fresh tokens because reuse started two requests earlier and reached almost the whole previous request.** On Astra 6.3 medium, Pi's first input was about 380 tokens larger. On each of its 17 follow-ups the reported cache read equaled the previous input minus three tokens. Plain FreeHand's first cache hit came on request four in all four runs. Its later hits still left 358–360 tokens of the previous input outside the cache on the extension and 358–364 on the repair.

## The economics

Each row averages two passing attempts on one task. The read percentage divides summed cache reads by summed inputs. Fresh input here means total input minus reads. Prices use [OpenAI's standard rates](https://developers.openai.com/api/docs/pricing) of $8 per million fresh input tokens, $0.40 for reads and $40 for output including reasoning. See the write caveat below.

| Task | Harness | First input | Total input | Read % | Fresh input | Output | Mean API equivalent |
|---|---|---:|---:|---:|---:|---:|---:|
| Repair | FreeHand | 872 | 6,581 | 23% | 5,086 | 737 | $0.0707 |
| Repair | Pi minimal | 1,253 | 11,869 | 74% | 3,108 | 817 | $0.0610 |
| Expiry | FreeHand | 966 | 9,766 | 40% | 5,907 | 1,112 | $0.0933 |
| Expiry | Pi minimal | 1,349 | 9,850 | 72% | 2,740 | 1,000 | $0.0647 |

Pi's modeled cost was **14% lower for repair and 31% lower for expiry**. FreeHand finished the repair about seven seconds earlier. The two tasks had different edits, response lengths and tool sequences, and concurrency varied between batches. These runs do not establish an average advantage on unfamiliar repositories.

## Where the cache boundary fell

The [OpenAI prompt caching guide](https://developers.openai.com/api/docs/guides/prompt-caching) describes a 1,024-token minimum eligible prefix. From GPT-6.2 onward, top-level `instructions` follow the input and remain uncached. Under implicit caching the latest user message, last consecutive tool response or end of the initial developer block can form the boundary. A developer status update after a tool response falls beyond that turn's boundary.

- **FreeHand 0.1.3** kept a stable request frame, including a session cache key, in each trace. Each request retained all prior input items. Its Responses adapter put 316–322 stable tokens in top-level `instructions`. After each tool result it appended a developer message with turn, usage and elapsed time. The first status message cost 35 tokens. Earlier status messages remain in history and can be reused later. See the installed `freehand/runtime/providers.py` lines 305–335 and `runtime/agent.py` lines 1593–1595 and 1844.
- **Pi 1.10.0** put its stable instructions in a leading developer message. Its [Codex adapter](../pi/packages/ai/src/api/openai-codex-responses.ts#L573) explicitly describes this cache behavior. The [message conversion](../pi/packages/ai/src/api/openai-responses-shared.ts#L310) and installed JavaScript bundle agree. Pi's request layout is inferred from code. The session logs record usage, without the full outgoing body.

The first repair attempts illustrate the breakpoint.

| Request | FreeHand input | FreeHand read | Pi input | Pi read |
|---|---:|---:|---:|---:|
| 1 | 870 | 0 | 1,252 | 0 |
| 2 | 1,366 | 0 | 1,334 | 1,249 |
| 3 | 1,861 | 0 | 2,094 | 1,331 |
| 4 | 2,554 | 1,503 | 2,600 | 2,091 |
| 5 | — | — | 2,690 | 2,597 |

FreeHand's second input had 1,366 tokens. Subtract 316 instruction tokens, the 35-token trailing status and the observed three-token gap. That leaves **1,012 eligible tokens**, just under 1,024. The other repair attempt gives 1,002 and the two expiry attempts give 869 and 968. All four estimates stay below the threshold even if the three-token gap is ignored. The third input on the first repair gives 1,861 − 316 − 39 − 3 = 1,503, exactly the fourth request's cache read. The status length comes from the response's per-item usage attribution.

As a cross-check, the separate repair run with bounded-search instructions reached 1,384 − 316 − 35 − 3 = 1,030 on request two. Request three read exactly 1,030.

## Original hypothesis

The proposed experiment moved only FreeHand's stable top-level instructions to a leading developer message for Astra. It left the status message and tools unchanged. In a separate comparison, disable `status_line` to isolate its contribution. Use recorded tool results for a fixed replay, then check live task quality because moving instructions may affect model decisions. Keep the existing benchmark baseline intact.

A simple sensitivity calculation holds request counts, token totals, outputs and subsequent hits fixed except for the relocated tokens. The first request still falls below 1,024. Request two would become eligible in all four cases, allowing a new read on request three. Each later read could also absorb the instruction tokens. That would shift about 1,645 tokens per repair and 2,028 per extension from fresh input to reads. At the recorded write rate, the modeled costs would fall to **$0.0582 and $0.0779** respectively. These are hypothetical. Moving the prompt can change tokenization, tool choice and cache behavior.

## Measurement limits

The [runner](../benchmarks/harness/run.py) reconstructs Pi totals by adding ordinary input, reads and writes. The [Pi adapter](../pi/packages/ai/src/api/openai-responses-shared.ts#L676) subtracts reads and writes when recording ordinary input. FreeHand stores inclusive Responses input directly. For the eight runs, all 40 per-request records reconcile to the original input, read and output totals.

Both clients used the ChatGPT Codex backend. FreeHand recorded zero explicit write tokens. Pi recorded zero too, but its adapter also maps an absent write count to zero. The public API lists $10 per million 30-minute writes and $20 for 12-hour writes. If some fresh tokens were actually charged as writes, add $2 or $12 per million of those tokens respectively to the modeled cost. The logs cannot establish subscription charges or exact public API write counts.

The CSV uses the original batch names. Pi rows come from each run's `logs/*.jsonl` assistant usage. FreeHand rows come from `fh/trace/*/requests.jsonl` response usage. The top-level instruction count is taken from each session's initial attribution and carried over only after checking that its request frame remained identical. The column is blank for Pi.
