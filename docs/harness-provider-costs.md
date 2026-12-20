# Which costs came from providers?

16 December 2026 · [Rate-card estimates](harness-costs.md) · [Worker comparison](harness-paired.md)

**Fireworks returned a rated dollar subtotal for the benchmark window.** None of the saved FreeHand responses supplied a dollar amount that could be attributed directly to a trial. Keep the per-trial prices as estimates. The provider report can verify the rates and help reconcile usage, but other activity can share the same billing dimensions.

## Fireworks reconciliation

I queried the [Fireworks usage cost API](https://docs.fireworks.ai/api-reference/query-usage-costs) with `SELF` scope and product `SERVERLESS_INFERENCE`. The time interval ran from 00:44:30 inclusive to 01:01:40 exclusive, UTC on December 16. The 1214 Ultrafast row was the same when grouped by model and model tier, and by API key and model tier. The second query was evaluated at 01:10:25 UTC. The response reported **`attributionCompleteness: INCOMPLETE`**. Both queries returned all pages. No account identifiers, API key identifiers or authentication material are included here.

| DeepSeek V4.1 Flash 1214 Ultrafast | Ordinary input | Cache reads | Output | USD |
|---|---:|---:|---:|---:|
| Benchmark usage, priced locally | 2,238,736 | 2,910,110 | 775,207 | 2.024162325 |
| Provider window, rated subtotal | 2,737,816 | 37,989,630 | 952,053 | 2.739682725 |
| Difference, unattributed | 499,080 | 35,079,520 | 176,846 | 0.715520400 |

The benchmark row sums all 429 Ultrafast attempts across the [original](harness-samples/paired-results.csv), [search](harness-samples/search-results.csv), [lookup](harness-samples/repo-results.csv) and [interleaved](harness-samples/focused-results.csv) batches. This includes failed attempts. The other 519 attempts used Astra. The separate earlier proxy study falls outside this interval.

The provider row uses two independent read-only reports.

- [Grouped costs](https://docs.fireworks.ai/api-reference/query-usage-costs) returned a 1214 Ultrafast `rows[].subtotal` with `currencyCode=USD`, `units=2` and `nanos=739682725`. Add units to nanos divided by one billion. Use the matching row since the top-level subtotal includes other tiers.
- [Metered usage](https://docs.fireworks.ai/accounts/exporting-usage-and-costs) from `GET /v1/accounts/{account_id}/billingUsage` for the same time range, grouped by model and API key, returned one 1214 key row. This is an account-level usage report. Its `uncachedPromptTokens`, `cachedPromptTokens` and `completionTokens` at the [published Ultrafast rates](https://docs.fireworks.ai/serverless/pricing) of $0.375, $0.0075 and $1.50 per million reproduce the SELF subtotal to the nanodollar. Its `costNanoUsd` field was zero. Treating that field as the price would falsely imply free inference.

**Fab confirmed that other agents were using Fireworks during the window.** The $0.71552 difference remains unassigned. No verified link between requests and billing records identifies any individual worker’s share. A separate installed DeepSeek smoke trial around 01:09 UTC fell outside the window. Keep $2.02416 as the trial estimate and use the broader $2.73968 to check the rate calculation. A rated subtotal can include usage covered by credits and may differ from invoice charges after adjustments.

For a future run, isolate the benchmark on a dedicated key with no concurrent use. Save UTC start and end times, model, route, key identifier and provider request IDs where available. Retrieve `POST /v1/accounts/{account_id}/usageCosts:query` after metering settles, group by `API_KEY` and `MODEL_TIER`, and record pagination, evaluation time and attribution status. Reconcile against token totals before assigning the batch a provider price. The API offers a session filter, but these archives have no verified link from the FreeHand session to that filter.

When workers must share a key, send a unique [Fireworks usage annotation](https://docs.fireworks.ai/accounts/exporting-usage-and-costs) such as `Fireworks-Annotations: project=bench-run-017` on every serverless call in that session. Fireworks records annotations on all plans. Grouping or filtering `billingUsage` by `annotations.project` requires Enterprise. This separates metered tokens for local pricing. The rated cost query above groups by key and tier, so a shared key still leaves the provider dollar subtotal shared.

## What the clients recorded

I checked the four batches above plus the 16 selected [proxy comparisons](freehand-bounded-search.csv). Of 964 starts, 694 used FreeHand, 180 used Pi and 90 used native Codex. The local FreeHand numbers come from response `usage` in `trace/*/requests.jsonl`, checked against `model_call` records in `sessions/*/log/journal.jsonl`. All response counts matched the archived trial rows.

| FreeHand route | Sessions | Responses | Saved usage with dollar amount | Journal entries with local price |
|---|---:|---:|---:|---:|
| Astra via Codex | 341 | 1,218 | 0 | 0 |
| Fireworks DeepSeek 1214 Ultrafast | 343 | 1,631 | 0 | 0 |
| Fireworks DeepSeek 1214 direct | 2 | 120 | 0 | 0 |
| Fireworks Kimi K3.1 Pro | 2 | 51 | 0 | 0 |
| Anthropic Opus 5.5 via shim | 2 | 27 | 0 | 27 |
| Anthropic Fable 5.2 via shim | 2 | 32 | 0 | 32 |
| Vertex Neon | 2 | 54 | 0 | 54 |
| **Total** | **694** | **3,133** | **0** | **113** |

- **FreeHand 0.1.3.** In the installed package, `runtime/providers.py` maps numeric Chat Completions `usage.cost` into `cost_usd` when present. Its Anthropic adapter retains normalized token fields. In `runtime/agent.py`, `Agent.account` prioritizes configured, bundled and locally cached rates ahead of a reported amount. A journal `cost_usd` therefore can be local math. Missing prices can leave a zero accumulator with `cost_known=false`. The archived records lack raw response headers. This audit cannot rule out fields discarded by an adapter or proxy. The [local Anthropic shim](../claude-subscription-shim/src/shim/server.py) also limits forwarded headers.
- **Pi.** All 872 assistant usage records contained a cost object. Its [Responses](../pi/packages/ai/src/api/openai-responses-shared.ts) and [Chat Completions](../pi/packages/ai/src/api/openai-completions.ts) adapters calculate those amounts locally for these routes. The 442 Astra entries totaled $3.405044. The 430 Fireworks entries totaled zero even though the same trials priced at $0.31450 on the public rate card.
- **Codex.** The 90 native `turn.completed` records exposed usage counters without a reported price. All Astra comparisons used the ChatGPT backend. The [Codex plan guide](https://developers.openai.com/codex/pricing) distinguishes included allowance, credits and eligible paid usage. A list-price equivalent cannot identify the funding source.

## Other billing paths

| Provider | Where to obtain the provider amount | What this benchmark can establish |
|---|---|---|
| OpenAI API | [Organization Costs](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs/) exposes `GET /v1/organization/costs` and `results[].amount.value` with currency. Group by project or API key. | This is an API organization report. The Codex subscription route needs its own plan and usage records. |
| Anthropic | Eligible Console and Enterprise organizations can use the [Usage and Cost Analytics API](https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api). On `GET /v1/organizations/analytics/cost`, divide `cost.amount` and `cost.list_amount` by 100 for dollars. The former reflects discounts before credits. | These workers used a subscription shim. No organization billing match was established. [Claude SDK cost fields](https://code.claude.com/docs/en/agent-sdk/cost-tracking) also use client estimates. |
| Google Vertex | [Google Cloud billing labels and exports](https://docs.cloud.google.com/gemini/platform/models/capabilities/add-labels-to-api-calls) can separate workloads on supported calls. Check that the chosen endpoint forwards labels before relying on them. | The Vertex OpenAI-compatible requests yielded normalized usage. No matching billing export was consulted. |

For FreeHand tuning, keep `estimated_usd`, `provider_rated_usd` and any credit or invoice quantities separate, each with its own scope. Leave unknown amounts empty. For the 1,491 FreeHand Ultrafast requests in the four new batches, none of the stored outbound bodies carried `prompt_cache_key`, `user` or `session_id`. Fireworks [documents](https://docs.fireworks.ai/api-reference/post-chatcompletions) `prompt_cache_key` for session affinity. Testing a stable key per worker could affect cache reuse. It is not evidence of billing attribution.
