# When did the delegate skill save money?

20 December 2026 · [Metered rows and cost scenarios](harness-samples/parent-solo.csv) · [Rate card](harness-costs.md)

**Keep delegation available for substantial Claude reviews. Leave small edits with the parent when the handoff is as expensive as the edit.** Both Claude reviews cost less with delegation even after charging an additional parent turn. The Codex result depends on how much of a mixed turn belongs to the handoff. Pi did better directly in the warm-cache comparison. One direct review found a real bug the delegated review missed.

This is a pilot of five assignments from four conversations. It measures the cost of obtaining a scoped result. It cannot establish the effect on the full user task, quality parity, or a fleet-wide savings rate.

The [follow-up replay](harness-parent-replay.md) includes the private runner, blind checks and costs through verification. Use it for fresh samples.

## Results

The historical columns use recorded parent and child usage. Solo uses newly measured usage. Each fork started cold, which heavily penalizes replay. The last column estimates what the same solo responses would cost if the first request reused context like the original parent. All prices are USD equivalents at the repository’s 16 December rates. Subscription bills and remaining quota cannot be inferred.

| Assignment | Parent | Children | Combined | Solo cold | Solo warm estimate |
|---|---:|---:|---:|---:|---:|
| Codex · investigate TP3 media coordination | 0.0904 | 0.0042 | 0.0946 | 0.4403 | 0.1318 |
| Codex · edit chart colors and type | 0.1710 | 0.0045 | 0.1755 | 0.5469 | 0.1745 |
| Claude · review TP2 to TP3 drain | 0.1640 | 0.0357 | 0.1997 | 1.0073 | 0.4106 |
| Claude · review unload retries and test changes | 0.0719 | 0.0377 | 0.1096 | 1.3196 | 0.5351 |
| Pi · review two order-book commits | 0.0342 | ≥0.0635 | ≥0.0978 | 0.1666 | 0.0867 |
| **Four fully metered assignments** | | | **0.5794** | **3.3142** | **1.2520** |
| **All five, missing one Pi launch** | **0.5315** | **≥0.1457** | **≥0.6772** | **3.4807** | **1.3387** |

The four fully metered assignments cost **54% less** with the focused accounting and estimated warm solo cache. Charging all the adjacent work described below reduces that difference to **14%**. The two Claude jobs in one session explain $0.6364 of the $0.6726 difference across the four. The Codex chart edit tied within a tenth of a cent. The Pi launch that timed out has no usage total, so reporting a precise savings percentage across all five would overstate the evidence.

| Measured path | Model requests | Input including repeats | Cache reads | Of input, cache writes | Output including reasoning | Input + output |
|---|---:|---:|---:|---:|---:|---:|
| Historical parent | 23 | 4,306,803 | 4,273,730 | 7,082 | 6,847 | 4,313,650 |
| Six completed children | 82 | 2,548,108 | 2,249,396 | 0 | 156,906 | 2,705,014 |
| Historical metered subtotal | 105 | 6,854,911 | 6,523,126 | 7,082 | 163,753 | 7,018,664 |
| Solo forks | 27 | 4,358,057 | 3,658,780 | 325,418 | 54,115 | 4,412,172 |

Delegation used at least **59% more tokens** and **3.03× the output tokens**. It moved generation to lower-priced DeepSeek and reduced expensive parent output. Parents still accounted for 78% of recorded delegated dollars. Repeated cache reads count on every request. These totals include repeated context.

## What the agents delivered

- **Media** · Both identified coordination across processes and where generation must be gated. The parent received a truncated investigator response. I did not test a live cutover.
- **Charts** · Both produced the palette change. I checked the solo patch was limited to the requested file, inspected the colors and font, and reran Node syntax and Git whitespace checks. Visual parity was not tested.
- **Switch** · Both identified that a hard stop can still lead to a TP3 load. Solo Claude also found that the status response drops the combined action. I ran the extracted Python `Console.status` method offline with a mocked busy TP2 snapshot, idle ownership, no cutover and a valid wake. With no stop socket it returned `drain, drain_tp3`. With a socket it returned `drain, hard_stop`. This reproduced on the archived pre-fix diff and local-inference `55f0bc8` at [console.py line 880](../local-inference/gateway/dashboard/console.py#L880). The delegated review had cleared that action handling. No dashboard changes were made.
- **Retry** · Both found no blocking correctness error. The child ran a Python comparison for the module launcher. Solo noted smaller concerns including a weak retry assertion.
- **Books** · Both covered both commits eventually. Solo raised a possible clock-skew issue, which remains unverified. The first handoff hit Pi’s 120-second foreground timeout. The background retry could read only the first repository. A second completed review covered the other one. The solo fork had both snapshots available together. The original task therefore measures real orchestration friction as well as model choice.

The six completed children had historical `passed` labels. The missed button defect shows why those labels alone are insufficient to establish equal quality. The sample contains one edit, one investigation and three reviews. No blind reference scoring or repeated trials were performed.

## How I sampled and resumed

I scanned locally available JSONL files modified since shortly before the launcher log began on 16 December, using the December Codex folder, Claude’s shared projects folder and Pi’s sessions folder. I matched 24-character IDs in result or outcome lines against same-parent launcher starts with the benchmark flag false. The scan found 203 distinct Codex IDs in 12 files, 8 Claude IDs in 5 files and 122 Pi IDs in 5 files. These are discovery hits. They include copied results, errors and bulk jobs, and omit results stored outside the parent transcript.

I selected completed assignments with recoverable briefs, usage and historical source. I excluded batch sweeps, ambiguous concurrent assignments and jobs requiring live actions. This favors successful handoffs. I stopped before the first task-specific handoff preparation and kept the conversation to that point. Each native client received a private fork, stripped of the launcher instructions, skill text and calls, plus a bounded continuation asking it to perform the original assignment itself. I carried forward the brief so that a parent that might otherwise skip review was asked to do it. This tests the same assignment. Whether the parent would have chosen it spontaneously remains open.

| CSV case | Parent and fork boundary, zero-based | Source snapshot |
|---|---|---|
| media | Codex Astra 6.3 medium, through record 77 | local-inference `f03cd2a`, two media services |
| charts | Codex Astra 6.3 high, through 64 | local-inference `d2f85f8`, charts.js |
| switch | Claude Opus 5.5, before message group starting 582 | Archived four-file diff applied to `424dc25^` |
| retry | Same Claude session, before group starting 907 | Archived six-file diff applied to `495314f^` |
| books | Pi DeepSeek 1214 Ultrafast high, through 650 | jnb `327c42f80` and cmt `c04615a0` |

I checked the post-apply Git blob prefixes against the archived diff headers. Codex used native exec resume in isolated homes with restricted workspaces. Two preliminary Codex forks reloaded the global delegation policy. I excluded those runs ($1.0187 together) and checked the replacement sessions for reinjection. Claude used safe-mode forked resume with file-reading tools. Pi used a copied session with extensions, skills and MCP disabled and read-only file tools. The review snapshots included the scoped files and diffs. Neither original session nor live checkout was resumed for edits.

The forks retain conversation history but do not reproduce the original wire prompts exactly. Tool availability, paths, system prompts, stripped thinking and review instructions differ. Each of the three review forks tried unavailable Bash once. The new requests include that cost. Claude started with roughly 125k and 164k cache writes versus original contexts of 174k and 240k tokens. Solo comparisons can therefore benefit from shorter prefixes. Earlier shared exploration and Codex skill discovery before the fork are sunk costs here.

## Accounting and sensitivity

- **Historical** · Count parent requests preparing, launching, polling or collecting that job, plus all metered children. Count a mixed-purpose request in full if it does one of those things. Stop once the result is available. The comparison excludes later integration, user follow-ups and most verification. One Pi launch has only a start record. I found no final meter or recoverable child trace for it.
- **Broader window** · Add the CSV’s `extra` rows for intervening work and the next response, including unrelated command batches, screenshots, fixes and outcome recording. This adds $0.5032. Codex moves from $0.2701 to $0.5958 against $0.3063 warm solo. Claude moves from $0.3093 to $0.4773 against $0.9457. This sensitivity deliberately over-attributes some work. Neither window identifies a causal effect.
- **Counters** · Codex uses individual token usage records, checked against completed turns for solo. Claude historical messages count each response ID once even if multiple content blocks repeat its usage. Solo Claude uses the final aggregate with distinct message IDs for request counts. Pi uses assistant usage once per completed model response. Launcher inputs already include cache reads. I checked all six child prices against telemetry. Pi’s local model table overstated Ultrafast costs, so both Pi arms use the [same dated rate card](harness-costs.md).
- **Reproduction** · The CSV contains usage only. `source` is a local zero-based record index in the relevant transcript or replay stream, the result index for child aggregates, or `all` for Claude totals. Compute fresh input as inputs minus cached minus cache_write. Multiply fresh, cached, writes and output by their respective rates and divide by one million. Sum `parent` and `child` for the focused comparison. Include `extra` only for the broader window. Sum `solo` separately.
- **Warm scenario** · Reprice only the first solo request. Keep as many new input tokens as the first historical parent request and treat the excess as cache reads. For Claude match first-request writes using `first_write` and leave ordinary input unchanged. `warm_read_delta` is the number moved. Subsequent requests and outputs stay measured. This changes pricing only. The cache behavior of a real no-skill session is unknown.

I would keep independent checks for consequential reviews, run a small single-file change directly, and prepare one review per accessible repository when a handoff crosses roots. A larger trial should randomize both paths from the same prefix and score the resulting work against independent tests.
