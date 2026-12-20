# Tuning coding harnesses in ~/dev/vibe

**[Startup context and 96 paired repair runs](harness-startup.md)** measured the first request in four CLIs. Replaying shorter global instructions on minimal Pi reduced estimated model cost by 31.9%. Speed gains varied by run order.

**[Documentation tools on 48 FreeHand runs](harness-docs-access.md)** yielded 24/24 passes per mode. One worker consulted the web. The estimated cost difference changed sign on the reversed pass. Use offline mode for private or self-contained work.

**[Delegation defaults and repository rules](harness-delegation.md)** route ordinary workers to compact FreeHand with both decision rules and reviewers to minimal Pi. Both use the same local model when the parent runs PGX DeepSeek. The shared skill is installed for Codex, Claude Code and Pi on this Mac.

**[Compact FreeHand as a reviewer](harness-compact-review.md)** caught the same six planted failures across two changes as minimal Pi and stock FreeHand. Pi averaged 94 seconds and $0.0197 per review, compact FreeHand 132 seconds and $0.0253, stock FreeHand 262 seconds and $0.0478. Both historical references contained additional reproducible defects, leaving the false-alarm rate unknown.

**[Compact FreeHand vs minimal Pi on 480 repairs](harness-compact.md)** found 8% fewer Bash calls for compact FreeHand, with both workers averaging 201 seconds per draft. Pi completed 57/96 verified fixes and compact FreeHand 59/96. Compact plus both decision rules had the lowest observed cost per verified fix ($0.05525, 60/96). No planned cost comparison was conclusive after correction. Use the compact prompt for text repair experiments and retain the general default.

**[What work do parents delegate?](harness-agent-roles.md)** Review or audit accounted for 142 of 207 sampled assignments across local Claude Code, Codex and Pi sessions. Implementation accounted for 34. The repair and reviewer benchmarks measure those roles separately.

**[Removing just the editable-context advice](harness-decisions.md#removing-only-the-editable-context-advice)** preserved the image instruction and saved about one model turn per draft. Bash calls averaged 22.61 with stock FreeHand and 22.94 with the deletion. Stock passed 44/64 against 39/64. Estimated cost per verified fix rose 9.2%, with substantial uncertainty. Keep the stock prompt.

**[Which FreeHand instructions matter?](harness-decisions.md)** We screened eight changes and retested the editable-context paragraph across 960 opening replies. We then tested removing that paragraph and adding two new decision rules on 256 full DeepSeek 1214 Standard repairs. None reliably lowered estimated cost per verified fix. Keep the stock default. Only 27 of 256 workers reached 128,000 input tokens on any request. Use [harness-triggered compaction](harness-decisions.md#when-would-workers-need-a-checkpoint) near the model’s context limit.

**[FreeHand-specific adaptation of Pi’s instructions](harness-adapted.md)** reduced estimated spend by 11.6% and time by 13.4% per draft across 32 Python issues. It passed 57 of 96 drafts against stock FreeHand’s 62. The estimated 3.9% saving per verified fix was inconclusive. Keep the stock default.

**[How consistent was Pi’s advantage?](harness-pi-system.md)** Pi cost less on 56 of 72 matched drafts. In a separate trial, using Pi’s system prompt inside FreeHand cut estimated cost per draft by 16–19% and time by about 21% in every round. The variant passed 46/72 against stock FreeHand’s 50/72. Savings per verified fix remain uncertain.

![Cost and time per verified fix across three repetitions of each comparison](harness-samples/repair-consistency.png)

**[Bash descriptions in FreeHand](harness-bash-schema.md)** saved 231 opening tokens when omitted, with little evidence of a benefit per verified fix. Keep the labels. The [transcript audit](harness-transcript-analysis.md) located two sources of Pi’s advantage. Pi took fewer model turns before editing and made fewer follow-up edits.

![Where model request counts differed in the Pi and FreeHand experiments](harness-samples/schema-phases.png)

**[Why Pi batches more calls](harness-batching.md)** traces the opening gap mainly to the Bash definition and system prompt. Both clients waited about 1.36 seconds per request. Across 72 matched repairs, a FreeHand batching instruction cut model requests by 6.6% but increased reported reasoning tokens by 10%. Keep the existing defaults.

**[Pi versus FreeHand with one review](harness-fleet.md)** on 24 historical Python bugs favors minimal Pi with independent tests for routine repairs. Pi passed 47/72 both before and after review. FreeHand moved from 46 to 48, with both gains on one issue. Reviewing every draft raised estimated cost per verified fix by 38–49%. In a separate sweep, 32 FreeHand slots completed 71 verified short tasks per minute.

![FreeHand queue throughput and the cost of one review in Pi and FreeHand](harness-samples/fleet.png)

The [JNB Autofixer replay](harness-autofixer-review.md) tested FreeHand with Fireworks DeepSeek on two trading incidents. Explicit rules and examples raised valid rejections from 1/8 with project memory alone to 8/8 after two format retries. Both reference fixes received approval, one after a timeout.

The [full-patch Astra review comparison](harness-patch-review.md) covers FreeHand, minimal Pi and Codex across 72 reviews. The [small-function review benchmark](harness-review.md) compares Astra and Luna within FreeHand.

Measured 15–16 December 2026 on Fab's Mac. The proxy trials asked **“can we use pi with our anthropic proxy?”** from the same large Git working tree. Times are individual observations. The tests varied in the amount of work each agent chose to do.

**[GPT-6 Luna and GLM-5.3-Flash](harness-worker-models.md)** extend the FreeHand study to four models. The [comparison table](harness-samples/worker-models.csv) reports passes, hidden-test misses, cost, worker time and tool counts across both samples.

![Verified outcomes and costs across four FreeHand models](harness-samples/worker-models.png)

In the separate [dsdig Python sample](harness-worker-models.md#dsdig-python-sample), all four baselines passed all 12 attempts each. DeepSeek averaged 6.21 seconds per solve. Luna had the lowest modeled cost at $0.000843 per solve.

**Use DeepSeek 1214 high with an eight-minute limit.** The [360-trial interleaved comparison](harness-effort.md) favors Ultrafast high for interactive repairs (47/60, $0.094 and 71 worker seconds per verified fix) and Standard high for background jobs (51/60, $0.039 and 168 seconds). High cut cost and worker time per fix by about a third compared with max on both routes. Only one extra fix arrived after eight minutes, on Standard max. The observed pass-rate differences are uncertain.

![Verified fixes by deadline and estimated cost versus time for six DeepSeek settings](harness-samples/effort.png)

The [earlier five-route comparison](harness-history.md) used max effort for DeepSeek. Ultrafast passed 49/60 at $0.139 and 76 worker seconds per verified fix, compared with Astra's 47/60 at $0.308 and 96 seconds. The separate Standard batch saw 12 timeouts at eight minutes. Across all five routes the smoke tests accepted 95 unsuccessful repairs. Keep independent tests.

**[Worker tuning on 45 tasks](harness-worker-tuning.md)** covers 1,305 scored attempts. On 15 new problems, Astra with brief answers and low effort was 11.8% cheaper and 13.3% faster per verified solution. DeepSeek batching showed smaller, uncertain gains. Use the [optional short-worker profile](../freehand/short-worker-prompts.json) for dedicated workers and keep independent tests.

![Changes in cost and worker time on the new problems](harness-samples/tune-new.png)

**[Installed FreeHand tuning](../freehand/README.md)** uses the short direct-read instruction for DeepSeek 1214 Ultrafast and no extra search guidance for Astra. The [60-attempt cache follow-up](harness-cache-audit.md#live-fix) cut Astra’s modeled cost per verified solution by 23.7%, with unchanged pass counts and no clear speed difference. A separate [60-attempt comparison](harness-cache-audit.md#second-request-reuse) found that an [optional Astra coding profile](../freehand/README.md#short-astra-coding-workers) brought reuse forward to the second request on all 30 short tasks and cut modeled cost per solution by another 12.0%. It made six more tool calls and showed no speed gain. The chart below predates both experiments.

**[The 30-task comparison](harness-paired.md)** covers 630 runs across Astra 6.3 and DeepSeek 1214 Ultrafast. Plain FreeHand was faster than minimal Pi on 29/30 Astra tasks. Pi was cheaper on 29/30. The [318 additional FreeHand trials](freehand-search.md) favor a short direct-read instruction for DeepSeek coding work and a plain prompt for Astra. Reserve the full bounded-search guidance for investigations at risk of expensive recursive scans.

![Worker configurations ordered by modeled cost per verified task](harness-samples/paired.png)

[Elapsed time](#elapsed-time-and-verification) · [Tool calls](#tool-calls-by-model-and-harness) · [OpenCode snapshots](#opencode-snapshot-experiment) · [FreeHand timings](#freehand-timing-breakdown) · [FreeHand tokens](#freehand-prefix-and-tokens) · [Other harnesses](#prompt-size-generation-and-time-by-harness) · [Earlier FreeHand study](#earlier-minimal-harness-experiment)

**[Coding samples](harness-coding-samples.md)** now include two Python tasks in addition to the parser repair and queue extension. For Astra 6.3, the four-tool Pi and FreeHand workers both used substantially less input than configured Pi, Codex or Claude Code. The [online evidence review](harness-online-review.md) explains why small timing differences on short tasks are weak evidence for choosing a universal default. The [runner and setup guide](../benchmarks/harness/README.md) include all four tasks.

![Astra coding samples, showing elapsed time and input tokens](harness-samples/python.png)

[API cost estimates](harness-costs.md) cover OpenAI, Anthropic and Fireworks. The [provider audit](harness-provider-costs.md) reconciles Fireworks metering on a shared account. The [cache audit](harness-cache-audit.md) explains why minimal Pi spent less on Astra input than FreeHand in the Python pilot.

## What to change first

1. **For read-only OpenCode investigations in this workspace, try disabling snapshots per invocation.** Keep them enabled when you need OpenCode's file undo. The snapshotter checked the working tree even when the answer required no edits.
2. **Bound broad searches in this workspace.** Start in `claude-subscription-shim`, `pi` and the installed client docs. Search file names first. Exclude dependency trees before traversal. Filtering grep output afterwards still pays for walking those directories.
3. **Offer a small Pi profile for focused tasks.** Start with read, Bash, edit and write, the relevant project instructions and a short list of available skills. Measure which extensions earn their prompt cost on real work. Keep the existing full profile available.
4. **Compare answers at equal verification depth.** Record whether an agent inspected source, exercised a mock, reached a live upstream or actually ran a tool. A live answer of `OK` with tools enabled proves connectivity. For tool execution, require a recorded call and a result the model could not have predicted.

## Bounded search benchmark

**Keep the rules for FreeHand workers that explore large trees.** Every worker given the rules used `rg -l` or a combined flag such as `rg -il`, compared with one of eight controls. The benefit was more consistent for context size than speed. Specify the target service and a test the worker must pass. The original question left three plausible proxies in scope.

![Eight FreeHand pairs with the patched shell. The rules reduced total input in seven pairs. Two native Astra runs in Codex appear separately.](freehand-bounded-search.png)

The seven distinct routes each get one vote in the primary comparison. Percentages are medians of paired changes relative to each control. Each route ran once per condition, with a second pair for Ultrafast after the first fast result. These are exploratory measurements on one question.

| Measure | First pair per route | Including Ultrafast repeat |
|---|---:|---:|
| Total input including cache reads | −26.9% | −33.4% |
| Tool output characters, capped per call | −26.7% | −25.8% |
| Output from calls containing a search command | −13.2% | −20.3% |
| Tool calls | −14.3% | −10.8% |
| Wall time | −1.6% | −15.6% |

**DeepSeek 1214 Ultrafast showed the clearest repeatable improvement.** The two controls took 107.8 and 267.6 seconds. The rules runs took 43.1 and 100.0 seconds. Both covered native forwarding. Input excluding cache reads fell from 210,282 to 169,154 tokens and from 196,311 to 146,356. Two recursive searches accounted for 148.8 seconds of the second control. Its rules counterpart used eight more tools and still finished earlier.

**Lower token totals do not establish lower bills.** Opus used 11.7% fewer total input tokens with the rules, yet input excluding cache reads grew 12.1%. This measure includes cache writes. The [rate-card estimate](harness-costs.md#searching-the-repository) fell from $0.4802 to $0.4673 after accounting for reads, writes and output.

### What the workers verified

| Route | Default search | Search rules |
|---|---|---|
| Astra 6.3 | Installed Pi reached a mock endpoint. No native-path comparison. | Checked source and docs. Local Pi failed loading a theme. No completed smoke test. |
| Opus 5.5 | Tested a plain key and a modified shim copy. Missed the existing native route. | Compared both key modes through the shim and identified native forwarding. |
| Fable 5.2 | Exercised plain-key reshaping and proposed shim changes. | Exercised compatibility settings. Both runs overlooked the OAuth-shaped key route. Neither established live rejection. |
| Kimi K3.1 Pro | Verified installed Pi through the subscription shim with a mock upstream. | Tested the OpenAI-backed proxy instead. Exclude this apparent speedup when choosing a worker for the shim. |
| Gemini 4 Neon | Checked plain, compatibility-adjusted and native requests. | Also tested the shim and identified native forwarding. Claims of live failure exceed the mock evidence. |
| DeepSeek 1214 direct | Tested the farm gateway instead. Trimmed its own transcript during the run. | Found the subscription shim. A tool-loop test hit 120 s, then succeeded after correction. |
| Ultrafast, pair 1 | Tested multiple key modes through a mock upstream. | Tested both modes and a tool round trip with installed Pi. |
| Ultrafast, pair 2 | Tested the shim and discussed how stored OAuth changes routing. | Verified streaming and explained native forwarding in the working tree. |

### Timing and tokens after the Bash fix

[Download the FreeHand measurements](freehand-bounded-search.csv) for per-run prefix lengths, cache reads and writes, truncations, failed tools and timing. Time columns use seconds. **First** sums all waits for first streamed content, including queueing, network and any unstreamed work. **Rest** covers the remaining response handling. **Other** is elapsed time outside model and tool intervals. Provider accounting for reasoning differs. Anthropic reasoning is unavailable and Neon reports thinking separately. Never add the reasoning and output columns across providers.

| FreeHand route | Rules | Requests | Tools | Wall | First | Rest | Bash | Other | First input | Total input | Output | Reasoning |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Astra 6.3 | Off | 8 | 7 | 47.1 | 17.3 | 28.2 | 1.2 | 0.4 | 830 | 31,669 | 1,583 | 24 |
| Astra 6.3 | On | 9 | 8 | 76.8 | 18.9 | 45.8 | 11.5 | 0.5 | 947 | 42,461 | 2,498 | 50 |
| Opus 5.5 | Off | 15 | 14 | 122.1 | 62.7 | 35.6 | 22.8 | 1.0 | 1,563 | 452,409 | 8,257 | — |
| Opus 5.5 | On | 12 | 12 | 85.9 | 51.8 | 28.9 | 4.7 | 0.5 | 1,743 | 399,353 | 6,776 | — |
| Fable 5.2 | Off | 15 | 17 | 124.1 | 58.2 | 38.1 | 27.1 | 0.6 | 1,606 | 521,288 | 8,832 | — |
| Fable 5.2 | On | 17 | 17 | 122.1 | 63.3 | 48.9 | 8.6 | 1.3 | 1,792 | 479,366 | 10,386 | — |
| Kimi K3.1 Pro | Off | 37 | 36 | 356.5 | 82.8 | 260.9 | 12.2 | 0.6 | 1,001 | 2,412,837 | 18,756 | 6,159 |
| Kimi K3.1 Pro | On | 14 | 13 | 150.8 | 25.9 | 122.2 | 2.2 | 0.5 | 1,115 | 494,660 | 7,435 | 2,975 |
| Gemini 4 Neon | Off | 28 | 27 | 337.6 | 288.6 | 38.4 | 10.1 | 0.6 | 987 | 1,912,461 | 6,851 | 15,905 |
| Gemini 4 Neon | On | 26 | 25 | 344.8 | 294.7 | 42.9 | 6.6 | 0.6 | 1,106 | 1,397,091 | 8,160 | 16,357 |
| 1214 direct | Off | 91 | 134 | 279.8 | 116.3 | 145.0 | 17.2 | 1.2 | 1,145 | 10,876,939 | 55,667 | 32,858 |
| 1214 direct | On | 29 | 64 | 278.3 | 41.8 | 102.5 | 133.2 | 0.7 | 1,257 | 4,059,985 | 38,140 | 25,080 |
| 1214 Ultrafast 1 | Off | 41 | 80 | 107.8 | 32.1 | 33.7 | 41.3 | 0.7 | 1,107 | 5,759,772 | 37,650 | 24,132 |
| 1214 Ultrafast 1 | On | 27 | 26 | 43.1 | 17.6 | 20.6 | 4.4 | 0.5 | 1,227 | 1,497,350 | 25,154 | 15,448 |
| 1214 Ultrafast 2 | Off | 41 | 49 | 267.6 | 31.5 | 41.4 | 194.1 | 0.6 | 1,109 | 4,767,975 | 43,288 | 30,867 |
| 1214 Ultrafast 2 | On | 31 | 57 | 100.0 | 22.8 | 29.4 | 47.2 | 0.6 | 1,227 | 2,867,148 | 32,453 | 19,484 |

### Astra across four harnesses

![Astra at medium effort in FreeHand, Pi, Claude Code and Codex](astra-harnesses.png)

**A four-tool Pi worker is competitive with FreeHand.** First input fell from about 15.3k tokens with Pi extensions to 1,252 in both lean runs. Plain FreeHand used 830. The fastest Pi run took 24 seconds and answered from source. The configured runs tried local mocks. None of the ten Astra answers explained how the OAuth-shaped key preserves native forwarding. That limits the use of this task as a speed ranking. See the [graded coding comparison](harness-coding-samples.md) for a common pass criterion.

| Astra 6.3 medium | Requests | Tools | Failed tools | Wall | First | Rest | Tool time | Other | First input | Total input | Cache reads | Output | Reasoning |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pi configured 1 | 9 | 12 | 2 | 59.16 | 21.27 | 27.18 | 1.02 | 9.69 | 15,263 | 165,010 | 144,450 | 1,665 | 0 |
| Pi configured 2 | 12 | 16 | 3 | 87.85 | 41.83 | 33.26 | 1.67 | 11.08 | 15,280 | 249,756 | 225,039 | 2,568 | 14 |
| Pi four tools, setup | 7 | 8 | 1 | 68.64 | 44.84 | 8.25 | 0.16 | 15.38 | 1,252 | 55,046 | 44,608 | 741 | 14 |
| Pi four tools, clean | 6 | 5 | 0 | 24.05 | 10.41 | 11.25 | 0.12 | 2.26 | 1,252 | 43,510 | 33,793 | 638 | 0 |
| Claude Code 1 | 10 | 9 | 2 | 44.12 | 23.76 | 18.49 | 1.19 | 0.68 | 11,925 | 145,327 | 111,736 | 1,098 | 8 |
| Claude Code 2 | 18 | 20 | 1 | 109.77 | 77.40 | 26.07 | 5.52 | 0.78 | 11,926 | 301,633 | 250,457 | 2,028 | 58 |

- **Pi 1.10.0** used the OpenAI Codex provider and a separate agent directory. Configured Pi had 28 tools, 34,743–34,760 system characters, 5,072 recalled characters in the first run and a 23,638-character tool schema. The optional image MCP failed. Some scratchpad calls failed under the sandbox. The first run verified the Pi request against a mock without identifying the intended shim. The second identified the shim and tested streaming against a mock.
- **Pi with four tools** exposed read, Bash, edit and write with extensions, MCP, context files, skills and prompt templates disabled. The system text was 2,888 characters and the schema was 2,969. The first trial retained package settings and installed packages during startup. The first model request began after 13.28 s versus 0.20 s with empty settings. Both answered from source. Waiting for streamed output also differed substantially.
- **Claude Code 2.1.329** ran with a fresh configuration, no settings sources and a temporary loopback adapter. The client warned that it did not recognize the model name. All 28 completed Responses requests reported `gpt-6.3-astra` upstream. The adapter mapped text and tools, set medium effort, buffered the response and replayed it to Claude Code. The translated requests carried 14 tools, 7,443–7,444 system characters and 36,100 schema characters. Both answers relied on source and documentation. These timings include translation and client overhead.
- Times are seconds. First and Rest split the model interval at the first observed streamed content or tool event. For Claude Code this is upstream of the adapter. Tool time merges overlapping intervals. Other includes startup. The [reproduction script](../benchmarks/harness/README.md) records new per-run data. Temporary originals are in `/tmp/astra-pi.FF9XqlZc/{full,full2,lean,lean2,cc,cc2}`.

### Astra in Codex CLI

Both local Codex 0.177.4 runs used `gpt-6.3-astra` at medium effort, `codex exec --ignore-user-config --sandbox read-only` and the same proxy question with a sanitized fixture. FreeHand used its Responses adapter and the Codex endpoint with an account header added in the temporary launcher. Codex used its native instruction stack. Its read-only sandbox and offline checks differ from the FreeHand scratch environment. This is a separate harness comparison.

| Astra medium | Wall s | Tool calls | Tool s | First input | Total input | Cache reads | Output | Reasoning |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| FreeHand default | 47.1 | 7 | 1.2 | 830 | 31,669 | 22,037 | 1,583 | 24 |
| FreeHand with rules | 76.8 | 8 | 11.5 | 947 | 42,461 | 31,202 | 2,498 | 50 |
| Codex, default Bash lookup | 91.7 | 15 | 4.5 | 17,519 | 413,467 | 392,210 | 2,545 | 12 |
| Codex, /bin first | 87.3 | 15 | 1.3 | 17,520 | 375,478 | 357,978 | 2,321 | 45 |

Codex tested Pi and the shim transformation offline in the first run. The second checked URL construction, streaming and tool definitions with an in-memory mock. Neither answer identified the native key distinction. The first CLI resolved Bash to `/opt/local/bin/bash`, so I repeated it with `/bin` first. The tool column counts outer Codex calls, including ones without a shell command. Tool time is the union of call-to-result spans in the rollouts. No matching first-stream timestamps were available. The rollout IDs are `01a27c26-ad98-7f81-93e9-a7da4227d83c` and `01a27c27-8159-7cf0-8a00-c40ad8fde17c`.

### Measurement scope and exclusions

- I ran FreeHand 0.1.3 with a fresh home per worker, one Bash tool, core environment, a sanitized pre-install Pi provider list and the patched shell in both arms. The rules added 503 characters to an existing instruction block, or 112–186 first-input tokens including small differences in paths. The original login-shell results below are historical. The rerun does not isolate a shell-only effect.
- Fireworks served DeepSeek V4.1 Flash 1214 direct and Ultrafast at max, and `accounts/fireworks/models/kimi-k3p1-pro` at medium. Vertex served `google/gemini-4-neon` at high. The subscription shim served `claude-opus-5-5` and `claude-fable-5-2` at medium. Fable 5.2 was the latest Fable in the local model list. Trial pairs overlapped, with possible shared load and cache effects.
- I dropped five exploratory pairs covering direct DeepSeek, Neon, Kimi and two Fable attempts. A Kimi worker changed the shared scratch fixture and a Fable mock encountered busy ports. I reran all four routes with per-session read-only fixture copies and separate port ranges. All eight final copies matched the original byte for byte. The earlier Astra, Opus and Ultrafast trials read their fixtures before the changes. The live Pi configuration was protected from writes.
- One Opus worker used a broad `pkill -f "shim.server"` during cleanup. The other Opus worker's commands returned zero and I found no connection errors in its recorded tool results. I cannot exclude effects on unrelated processes. Later launches blocked `pkill` and `killall` and instructed workers to use exact PIDs.
- The [FreeHand timing definitions](#freehand-timing-breakdown) apply. Tool volume sums journal characters capped at 40,000 per call, before status text or later transcript edits. Search volume counts whole shell calls containing `rg`, `grep` or `find`, including other commands in the same call. It is an estimate. The CSV's `rg_list_or_count_calls` counts calls using list or count flags. Totals cover the outer worker only.
- FreeHand rebuilt all 441 requests in the 16 selected sessions with `freehand trace --verify`. The journals contain 586 tool calls. Temporary evidence is under `/tmp/fh-ab.WFjjgogX/`, indexed by the CSV trial and session columns. Only summary data is stored in this repository.

## Original results before the shell fix

### Elapsed time and verification

![Elapsed time, tool counts and verification outcomes for 17 runs across five harnesses](agent-performance.png)

### Tool calls by model and harness

![Tool calls for the same 17 runs. Opus used 5–17, Neon 20–35 and DeepSeek 1214 used 39–96 across both routes.](agent-tool-calls.png)

FreeHand's two Ultrafast runs illustrate why the counts need context. The first made 50 calls while investigating the wrong proxy. The second made 96 and tested both key paths on the intended shim.

### Run details

The table below covers nine runs. The [FreeHand timing table](#freehand-timing-breakdown) covers the other eight. Both count model-requested tool calls, including failed attempts. A shell pipeline counts as one call. The original Paseo rows stop at the first response. Later CLI runs include startup through process exit.

| Model and route | Harness | Seconds | Tools | Evidence |
|---|---|---:|---:|---|
| DeepSeek 1214 Ultrafast | OpenCode via Paseo | 346 | 48 | Live Sonnet with ordinary dummy key. Missed native forwarding. |
| Neon | Antigravity via Paseo | 118 | 20 | Found native forwarding from source. Configuration and live tests came later. |
| DeepSeek 1214 Ultrafast | Pi | 80 | 39 | Compared request shapes against a mock. Checked live health. |
| DeepSeek 1214 direct, max | Pi | 249 | 57 | Local shim with mock upstream, separate HTTP stub for the gateway API. One 122.2 s model request. |
| DeepSeek 1214 direct, max | OpenCode, snapshots on | 331 | 77 | Mocked both key paths. Live Haiku and Opus returned OK. |
| DeepSeek 1214 direct, max | OpenCode, snapshots off | 254 | 53 | Found native forwarding from source. No end-to-end test. |
| Neon high | Pi via Google Vertex | 316 | 35 | Tested built-in plain, built-in OAuth-shaped and custom plain against a mock. |
| Opus 5.5 medium | Pi | 36 | 5 | Mocked an ordinary dummy key. Missed the native path. |
| Opus 5.5 medium | Claude Code | 233 | 17 | Compared both key paths through a mock. Found native forwarding. |

## OpenCode snapshot experiment

Both direct-model runs used the same OpenCode CLI, directory, model ID, max variant, prompt, instruction text and temporary directory permission rules. Neither logged permission requests. The second run set `snapshot` to false for that process. The traces show the change took effect.

| Measurement | Default | Snapshot off |
|---|---:|---:|
| Wall time | 331 s | 254 s |
| Model turns | 30 | 21 |
| Snapshot events | 60, one distinct tree hash | 0 |
| Median time around intermediate tool turns | 5.656 s (28 turns) | 0.020 s (19 turns) |
| Sum of timing windows across all turns | 172.945 s | 2.936 s |
| Longest tool batch | 2.254 s | 87.335 s |
| Uncached input / cache read | 198k / 3.61M | 147k / 1.77M |
| Validation reached | Mock and live | Source inspection |

**Interpretation.** Elapsed time fell 77 s (23%). The repeat strongly supports a large recurring cost in this working tree. In the installed version the processor tracks a tree at creation, tracks again on step finish and computes a patch. The snapshot-off run spent 87.3, 26.8 and 46.7 s in three search batches alone. The verification depth and number of turns changed. Subtracting the two window sums would overstate what we measured about total task speed.

**Method.** For each assistant message, match the main session's last stream-start log in its time range. Add the delay from message creation to stream start and the interval from the last recorded tool end to message completion. Use only the first interval on the final answer. Exclude the first and final turns from the median. These windows capture other work alongside snapshots. Tool batches span first recorded tool start through last recorded end. Individual OpenCode tool timestamps sometimes covered only the tail of a long command, so compare against permission-evaluation and loop log timestamps too.

For a one-off read-only run with the normal configured model, use this zsh-compatible command. It replaces the inline config variable for the child process. Preserve any other inline options you need.

```sh
OPENCODE_CONFIG_CONTENT='{"snapshot":false}' opencode run 'Summarize the top-level README without editing files.'
```

For a cleaner timing follow-up, alternate on/off runs with the same scripted read-only tool sequence, fixed working tree and the same model endpoint. Keep a separate set of open-ended tasks for evaluating answer quality. Record cold and warm starts, permissions, cache reads, retries, tool time, model time and time to the last verified result.

## Reading the Neon and Opus results

These are client-reported usage aggregates for the outer agents. They exclude separate model calls made by programs under test. Cache read counts accumulate over the session. Tool availability does not tell us how many schema tokens were sent on every request.

| Run | Tools listed at startup | Reported API or model time | Cache read | Cache write | Output |
|---|---:|---:|---:|---:|---:|
| Neon in Pi | 34 | 309 s | 908,901 | 0 | 20,185 |
| Opus in Pi | 34 | 32 s | 197,295 | 46,943 | 3,311 |
| Opus in Claude Code | 60 | 135 s | 1,117,542 | 88,641 | 12,419 |

Pi time sums the duration of recorded assistant responses. Claude Code reports API time in its final result. Providers account for thinking differently. Neither time is a pure decode measurement.

**Neon on Pi** spent 309 s in 16 model requests. The Antigravity run answered much earlier but saved its execution tests for a later user turn. Pi's Neon examined the installed package and compared three mock configurations before answering. It identified a real difference in forwarded fields. Its claim that a plain built-in key necessarily breaks Claude 5.x was too strong. A mock cannot establish live rejection.

**Opus on Pi** spent 32 s in six model requests. It saw its own provider name and explicitly mentioned that clue. Pi sent an ordinary dummy key to the local shim. The mock upstream received the shim's replacement token, the injected identity and Pi's tools. The answer said any non-empty key works and overlooked the difference in forwarded headers. The fastest answer left a compatibility question unanswered.

**Opus in Claude Code** took 233 s, including 135 s of reported API time. It began with a broad recursive search, then compared how Pi's keys changed the upstream request and explained the difference. It temporarily added a provider to the sanitized test file. The restored JSON matched the original sanitized data. Its extra testing and Pi's provider-name clue make this a poor predictor of the speed ratio on other tasks.

## Why the first speed comparison was misleading

The original 346 s OpenCode run included a **120.1 s recursive grep timeout** and external-directory permission prompts. It had already read the shim README. The trace also shows 38 snapshot events, all with the same tree hash. Approximately 54 s elapsed before model streams and 79 s after the last tools across its turns. These timing windows include setup and bookkeeping. The original 80 s Pi run spent 62.4 s inside 25 model requests and did local mock experiments. Neither the 4.3× elapsed ratio nor the difference in answer quality is a stable model property.

Neon had already added the provider. A first Pi run read that entry and took 34 s. It is excluded. The 80 s repeat was directed to a sanitized earlier provider list. Its outer process still had the live registry, but the transcript shows it discovered the shim via the repo and the installed entry never appeared in its tool results. The subsequent direct DeepSeek comparison used an isolated Pi agent directory. Later clients received the same sanitized pre-install provider list as the reference. Pi running Opus necessarily had its own shim provider available to run the test.

The direct Pi delay appeared in request 19, with 1,080 output tokens and no outstanding tool. The transcript does not identify a retry or server cause. Its full 249 s remains in the table. The first isolated launch used an incorrectly formatted environment reference and failed authentication before doing any work. The timed run used Pi's `$FIREWORKS_API_KEY` interpolation. The optional image MCP failed to initialize in some runs. No task needed images.

## What the prompts and actions explain

- **Pi 1.10.0** supplied explicit installed documentation paths for providers and models. Its local instructions recommend sizing searches with `rg -l` or `rg -c`. This question rewards that built-in knowledge. Pi still made substantial detours into the farm gateway.
- **OpenCode 1.18.23** selected its generic DeepSeek fallback template. It encourages extensive searches, batching independent calls and a very short answer. This was reconstructed from the installed executable and local instructions. Dynamic memory and the exact serialized request were not captured. Both clients encourage parallel work. Both found the key distinction on the direct rerun.
- **Transport differs.** Pi used Fireworks Anthropic Messages. OpenCode used the OpenAI-compatible AI SDK adapter. Both direct runs requested max effort. The APIs can account for reasoning and cache hits differently. The direct Pi run reported 138k uncached input and 2.53M cache reads. OpenCode with snapshots reported 198k and 3.61M respectively. Those are sums across turns, including repeated context.
- **Task framing differs.** The CLI reruns added common safety instructions to avoid live credentials, keep configuration unchanged and permit temporary tests. OpenCode CLI serialized the question with surrounding quotes. Some runs overlapped. Compare search and verification decisions using actions visible in the trace. No conclusion depends on reconstructing private reasoning.

## What counts as a correct proxy answer

[Pi's Anthropic request builder](../pi/packages/ai/src/api/anthropic-messages.ts) recognizes the OAuth key marker and supplies the Claude CLI identity, user agent and feature headers. The [shim](../claude-subscription-shim/src/shim/server.py) recognizes that user agent and takes the native path. [Reshaping](../claude-subscription-shim/src/shim/shape.py) with an ordinary dummy key also works for basic prompts but rebuilds headers and individual messages. A separate provider avoids changing direct Anthropic routing. A local mock shows exactly what the local checkout forwards. It cannot establish the deployed revision or billing treatment.

The original Neon follow-up tested Opus successfully. Haiku rejected the requested text as part of recalled memory while exiting zero. [Pi memory](../pi-memory/extensions/claude-memory.ts) can prepend recall to the user turn, and the OAuth path also moves instructions there. That is a plausible explanation pending a controlled replay. Keep a nonce-based tool test separate from instruction-following and connectivity tests.

## FreeHand on the same proxy question

FreeHand 0.1.3 ran the same prompt twice on each route. Pass A used the installed CLI. Pass B timed the same runtime with a temporary Python launcher that timestamped provider sends, the first nonempty streamed content or tool event, and Bash execution. It also put `/bin` first on PATH to select the system Bash explicitly. Trials overlapped, including across passes. Treat each as a sample, not a paired latency benchmark.

Each run had a fresh FreeHand home, one Bash tool, the same sanitized pre-install provider list and a short instruction file. The child shell inherited core environment variables only. macOS sandbox rules denied workspace writes and reads of this report and selected private directories. Agents could see the report's filename. The Fireworks routes used OpenAI Chat at max effort. Neon used Vertex's OpenAI-compatible endpoint at high effort. Opus used Anthropic Messages through the subscription shim at medium effort. The exact first request for each confirms the chosen model, effort and one tool.

### FreeHand task outcomes

| Route | Pass A | Pass B |
|---|---|---|
| DeepSeek 1214 direct | Tested the shim with installed Pi 1.10.0, including a tool round trip. One search timed out after 120 s. | Tested the local Pi 1.8.0 checkout via a temporary copy. Captured a fixture read and tool result. |
| DeepSeek 1214 Ultrafast | Answered for the farm gateway. Its tests did not answer the intended subscription-shim question. | Found the shim and tested both key paths after resolving local checkout dependencies in scratch space. |
| Gemini 4 Neon | Found native forwarding and tested with the mock upstream. | Compared forwarded requests and cache behavior against a mock. |
| Claude Opus 5.5 | Identified native forwarding and captured the request at a mock upstream. | Compared both key modes against the mock. |

**What FreeHand saved.** All eight first inputs fit in 944–1,557 tokens, compared with 19,947–29,833 in the four Pi trials. The four timed repeats spent only 1.3–2.4 s outside the model and Bash. That leaves two larger costs. Both DeepSeek repeats spent most of their time in Bash, including dependency and fixture work. Neon spent 343.8 s waiting for the first streamed content across 30 calls. Opus was fastest in both FreeHand passes and covered the important routing distinction in each.

**What grew.** The second Ultrafast run used 96 Bash calls and accumulated 12.24M input tokens over 73 requests. Of those, 12.00M were cache reads. A smaller fixed prompt helps most when the rest of the session also stays focused. Start with the installed client version and the likely proxy's source, then name the intended proxy explicitly before testing it.

### FreeHand timing breakdown

![FreeHand pass B time by phase, first input ranges and separate shell startup measurements](freehand-timing.png)

The first event differed by route. All 127 timed Fireworks calls began with reasoning content. Opus began with a thinking delta on 10 calls and a tool event on one. Neon began with 29 tool events and one text event. Those differences make the first-event column unsuitable for ranking server prefill speed.

Seconds summed across each session. **First** is time from starting the client send to the first streamed reasoning, answer or tool content. **Rest** is from that point through response handling. Together they account for **Model** within rounding. The first interval includes request construction, network transit, queueing, prompt processing and any hidden work before the provider streams. The server supplied no separate prompt-encoding duration. A long first interval on Vertex can include thinking that was never streamed.

| Trial | Calls | Tools | Wall | Model | First | Rest | Bash | Other | Longest Bash |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1214 A | 40 | 60 | 505.0 | 178.5 | — | — | 326.0 | 0.5 | 120.0 |
| 1214 B | 54 | 77 | 527.9 | 203.6 | 79.8 | 123.8 | 322.8 | 1.5 | 47.0 |
| Neon A | 24 | 23 | 396.0 | 308.4 | — | — | 86.1 | 1.5 | 16.4 |
| Neon B | 30 | 29 | 486.0 | 374.9 | 343.8 | 31.1 | 109.8 | 1.3 | 11.1 |
| Opus A | 16 | 15 | 152.0 | 89.7 | — | — | 60.9 | 1.4 | 21.0 |
| Opus B | 11 | 10 | 134.6 | 76.1 | 55.3 | 20.8 | 56.3 | 2.1 | 16.3 |
| Ultrafast A | 51 | 50 | 235.0 | 81.9 | — | — | 151.2 | 1.9 | 27.8 |
| Ultrafast B | 73 | 96 | 529.2 | 126.8 | 70.9 | 55.9 | 400.1 | 2.4 | 18.9 |

**Other** is elapsed time less model calls and Bash, including process startup, provider setup outside calls, dispatch, tracing and teardown. It estimates overhead outside tools. Pass A uses second-resolution wall clocks, FreeHand request latency and matched journal timestamps. Allow about one second of uncertainty on its residuals. Pass B uses fractional wall times and monotonic intervals from the launcher. No request in either pass reported a transport failure. Shell failures are included.

### FreeHand prefix and tokens

The system string and material before the user's question are counted separately from the compact JSON for the Bash schema. The latter was **1,625 characters** on all eight first requests. The text counts include paths to temporary session context. First input includes the question. Total input sums all requests including cache hits.

| Trial | System chars | Other prefix chars | First input | Total input | Cached input | Output | Reasoning |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1214 A | 1,273 | 627 | 1,092 | 3,469,378 | 3,329,626 | 45,164 | 30,879 |
| 1214 B | 1,275 | 628 | 1,095 | 8,714,258 | 8,472,314 | 45,082 | 28,253 |
| Neon A | 1,269 | 625 | 945 | 1,673,302 | 1,527,050 | 7,784 | 16,937 |
| Neon B | 1,271 | 626 | 944 | 2,367,255 | 2,220,679 | 11,686 | 18,483 |
| Opus A | 1,266 | 625 | 1,557 | 451,047 | 410,532 | 7,355 | — |
| Opus B | 1,268 | 626 | 1,554 | 349,485 | 298,264 | 5,879 | — |
| Ultrafast A | 1,271 | 626 | 1,099 | 4,748,805 | 4,595,036 | 32,442 | 17,693 |
| Ultrafast B | 1,273 | 627 | 1,102 | 12,239,230 | 11,995,510 | 54,011 | 36,189 |

The output and reasoning fields follow each adapter. Fireworks supplies a reasoning breakdown alongside completion tokens. Vertex Chat reported completion and thinking separately, including turns where thinking exceeded the completion count. FreeHand's Anthropic adapter writes a constant zero for reasoning in `runtime/providers.py`, so Opus reasoning is **unknown**. A zero there would be misleading. Do not compare the sum of those two columns across providers.

**Bash time versus harness overhead.** FreeHand launched a login shell for each call during these trials. Under the same sandbox and concurrent load, five empty `/bin/bash -lc ':'` probes took 1.575–2.261 s, median 1.959 s. Five `/bin/bash -c ':'` probes took 0.003–0.008 s, median 0.006 s. The login profile initializes Conda. That experiment measures the whole login path and does not isolate Conda's contribution. Keep shell startup inside tool time. Multiplying the median by the call count and subtracting it would invent a correction.

**Evidence.** Temporary sessions under `/tmp/fh-run.UlxQleVC/` use directories `direct`, `ultra`, `neon` and `opus` for pass A, with a trailing `2` for pass B. The per-call records are `trace/<id>/requests.jsonl`, matching tool events are in `sessions/<id>/log/journal.jsonl`, and pass B has a monotonic `timing` file from `meter.py`. The timing probe saved event types and timestamps only. FreeHand's `trace --verify` rebuilt all 299 requests from the stored traces.

### Bounded searches in FreeHand · 16 December 2026

After these trials, I ported Pi's search and output guidance from `~/.pi/agent/AGENTS.md` to `~/.freehand/AGENTS.md`. The [model-specific profiles](../freehand/README.md) later moved the rule into the wildcard entry of `~/.freehand/worker-prompts.json`. Astra and Ultrafast now have their own settings. The earlier trials below still describe the original configuration.

The rules narrow traversal to likely paths, use `rg -l` or `rg -c` before printing broad matches, then inspect selected files with `rg -n -m 5 -C 2`. The match limit applies per file. Widen searches when needed, select JSON fields with `jq` and preserve exit status when filtering test output.

The installed context builder included the rules once with project instructions enabled or disabled, adding 581 characters here including the wrapper. The [paired trials](#bounded-search-benchmark) appended them to an existing wrapper.

### Local FreeHand fix · 16 December 2026

The [local patch](../freehand/non-login-shell.patch) switches both launchers in the installed FreeHand 0.1.3 from `-lc` to `-c`. With `/bin` first on PATH, median elapsed time for `:` fell from **3,371 ms to 8.5 ms** in `Agent.tool_bash` and **2,504 ms to 6.5 ms** in `inputs.run_shell` (manual `!command`). Each median covers seven local calls through the installed Python methods. The agent tool used the core environment policy. No model ran during this test.

Both paths preserved the working directory, inherited PATH, quoting, pipelines and exit codes. The agent tool also passed environment filtering and timeout checks. Git, rg, Pi and FreeHand resolved as before. Skipping the profile changed `python3` from 3.14 to 3.15 in the test environment. Set PATH before launching FreeHand if a project needs a particular interpreter, or run `/bin/bash -lc '…'` explicitly for a command that needs the profile.

Restart existing FreeHand processes to pick up the fix. A uv reinstall or upgrade can replace it. To reapply from the vibe root on a compatible build, run

```bash
patch_file="$PWD/freehand/non-login-shell.patch"
package_dir="$("$HOME/.local/share/uv/tools/freehand-ai/bin/python" -c 'from pathlib import Path; import freehand; print(Path(freehand.__file__).parent)')"
(cd "$package_dir" && git apply --check "$patch_file" && git apply "$patch_file")
```

## Prompt size, generation and time by harness

**Read the first input as a practical measure of startup size.** It includes tool definitions, framing and the short question. Providers do not return a separate system-only token count. The text columns count Unicode characters locally, before transport-specific wrapping. A dash means unavailable. Repeated inputs across turns are separate from these first-call measurements.

| Earlier trial | System chars | Other prefix chars | Tool schema chars | First input tokens | Output | Reasoning |
|---|---:|---:|---:|---:|---:|---:|
| OpenCode Ultrafast | — | — | — | 30,167 | 6,007 | 2,694 |
| Antigravity Neon | — | — | — | 20,242 | 6,574 | 4,071 |
| Pi Ultrafast | 34,471 | 5,072 | 32,589 | 19,947 | 25,275 | — |
| Pi direct 1214 | 34,566 | 5,072 | 32,651 | 20,039 | 29,542 | — |
| OpenCode direct, snapshots on | — | — | — | 22,799 | 12,508 | 27,044 |
| OpenCode direct, snapshots off | — | — | — | 22,699 | 4,792 | 14,194 |
| Pi Neon | 34,522 | 5,072 | 32,651 | 19,997 | 20,185 | 13,352 |
| Pi Opus | 34,517 | 5,072 | 32,651 | 29,833 | 3,311 | 667 |
| Claude Code Opus | — | — | — | 40,522 | 12,419 | 4,306 |

Pi system lengths sum the stored section strings without join separators. The other prefix is the recalled context recorded alongside the first turn. Tool schema size uses compact JSON from the session's tool list. The OpenCode fallback template alone omits dynamic instructions, so its length would understate the actual prompt. Claude Code recorded first-call usage but no complete system snapshot in this stream.

OpenCode records output and reasoning as separate components of the total. Pi Neon, Pi Opus, Claude Code and Antigravity include reasoning in output when reported. Pi DeepSeek did not record a reasoning split. For the original Antigravity answer, the first 14 generation records in the local conversation database cover steps through 35, before the next user message. The installed CLI's protobuf descriptors identify the usage and duration fields. Its 6,574 output tokens comprise 4,071 thinking and 2,503 response tokens.

### Timing of the earlier runs

| Trial | Model or stream window (s) | Tool time (s) | Other measured time (s) |
|---|---:|---:|---:|
| OpenCode Ultrafast | 30.2 | 187.4 | 132.7 |
| Antigravity Neon | 115.6 | 2.3 | — |
| Pi Ultrafast | 62.4 | 13.3 | 16.3 between requests, including tools |
| Pi direct 1214 | 235.3 | 7.5 | 11.4 between requests, including tools |
| OpenCode direct, snapshots on | 144.6 | 11.9 | 172.9 |
| OpenCode direct, snapshots off | 83.5 | 166.1 | 2.9 |
| Pi Neon | 309.2 | 2.6 | 4.3 between requests, including tools |
| Pi Opus | 32.2 | 1.0 | 1.5 between requests, including tools |
| Claude Code Opus | 134.5 | 98.7 | — |

- **OpenCode.** Model window runs from stream start to the first recorded tool start or final completion. Other time uses the two snapshot timing windows above. Tool batches can overlap generation. For the original run, the database spans 350.5 s, about 4.5 s longer than the Paseo first-answer time. The difference includes bookkeeping after the visible answer.
- **Pi.** Tool time sums individual tool durations, which may overlap. The between-request column includes that work, context preparation and dispatch. It excludes process startup and shutdown. Do not sum all three columns.
- **Claude Code.** Tool time is the union of intervals between emitted tool requests and matching results. These can overlap API time. Subtracting both from wall time would give a misleading residual.
- **Antigravity.** Its 115.6 s splits into 66.4 s to first token and 49.2 s streaming, summed across requests. Tool time merges overlapping tool-step start and completion intervals. These counters came from `gen_metadata` and `steps` in `~/.gemini/antigravity-cli/conversations/f904f22c-948f-4d52-a2cb-22099b3244d1.db`. The other original harness traces did not preserve a comparable first-token split.

## Earlier minimal-harness experiment

The earlier project was **FreeHand**. On 8–10 December the task was to repair interval, LRU and duration code in Python. The model was DeepSeek V4.1 Flash **1017** on shared pgx102. All seven runs passed the same seven tests with tests unchanged. These measurements belong to a different workload and server.

| Harness | Tools exposed | First request tokens, initial sample | Model calls by run | Cumulative prompt tokens by run | Seconds by run |
|---|---:|---:|---|---|---|
| FreeHand | 1 (Bash) | 1,037 | 5 / 3 / 3 | 11.2k / 6.0k / ~6.4k | 38 / 101 / 169 |
| Bare Pi | 4 | 1,535 | 6 / 7 | 20.0k / 23.3k | 174 / 241 |
| Configured Pi | 25 | 17,677 | 6 / 5 | 115.9k / 84.3k | 174 / 197 |

A separate Pi measurement started at 1,442 prefix tokens and added 9,318 for extensions/packages, 4,885 for context and 1,945 for skills, totaling 17,590. In the first configured run, roughly 106k of 116k prompt tokens came from repeating the fixed prefix six times. Cumulative prompt tokens include repeated material and do not establish the cost of uncached prefill.

**The repeatable result was a smaller prompt.** The fastest FreeHand run varied by more than 4× across repeats. FreeHand ran in Docker, Pi ran on the Mac and both initial Pi attempts lost a call because `python` was missing. Shared GPU load varied. A Bash-only harness still needs filesystem isolation and explicit boundaries. Tool count alone does not limit what the shell can do.

**Sampling settings did not explain the speed gap.** A logging proxy captured the requests on 9 December. Both harnesses sent `reasoning_effort: high`. They differed in these fields:

| Field | Pi, bare and configured | FreeHand |
|---|---|---|
| `temperature` / `top_p` | 1 / 1, from `samplingParams` in `~/.pi/agent/models.json` | not sent |
| `max_completion_tokens` | 131072 | not sent |
| `store` | false | not sent |
| `thinking` | not sent | `{"type": "enabled"}` |

The A/B check ran on pgx102 against `127.0.0.1:8101`, so the Mac's network was not in the path. It interleaved four variants three times: Pi's fields, FreeHand's fields, Pi without temperature and FreeHand with temperature 1. All twelve returned the same 352-token answer, consistent with the server's `exact` sampling mode. The server reported 14.2–19.0 tokens/s for eleven requests. The first request reported 12.2 tokens/s and took 125 s. No variant was consistently faster.

The lane unloads after an idle hour (`ttl: 3600` in `ds41-wake.yaml`). A cold start took 52 s on 9 December, so a first request after a quiet hour includes that wait.

**Configured Pi prefix by tool, 10 December.** A one-line prompt measured 15,383 prompt tokens, against 17,590 two days earlier. The tool definitions were about 7.1k tokens and the system prompt about 8.3k. These figures spread the measured total by characters, at about 4 characters per token. Tool sources were matched by name.

| Source | Tools | Approx. tokens |
|---|---|---:|
| Global `AGENTS.md` | system prompt | 4,900 |
| Skills list | system prompt | 2,040 |
| Pi base prompt and extension notes | system prompt | 1,210 |
| `subagent` extension | subagent, bg_wait, contact_supervisor, subagent_supervisor | 1,420 |
| pi-web-access | web_search, fetch_content, get_search_content, source_check | 1,205 |
| pi-intercom | intercom, the largest single tool | 1,100 |
| pi-mcp-adapter | mcp, mcpScript | 1,020 |
| pi-lsp-extension | lsp_diagnostics, lsp_symbols, code_overview, ast_search, code_rewrite | 790 |
| Pi built-ins | read, bash, edit, write | 755 |
| bash-background | bash_background, monitor, background_stop, background_list | 640 |
| pi-antigravity | generate_image | 165 |

**FreeHand 0.1.3 has no delegation tool.** Its only model-facing tool is Bash. The paper lists sub-agent division of work as future work. A model could start `freehand -p` or `pi -p` from Bash itself, but this was not tested. `freehand acp` exposes FreeHand to other clients over ACP.

The local Claude transcript `~/.claude/projects/-Users-fab-dev-vibe/b2dc4b90-5fe3-47aa-ae25-65d026ec09b6.jsonl` records the results at lines 320, 360, 416, 446, 551, 560 and 935. The scratch directory `~/tmp/freehand-test/` held the fixture, the logs and the capture proxy. It was deleted before 16 December. The tables reconstruct the measurements from that transcript.

## Reproducing model selection

Pi already lists Neon under Google Vertex on this Mac. With the existing Google application-default credentials and active gcloud project, this ran successfully in a fresh shell. The Vertex route can have separate billing and quotas from Antigravity.

```sh
GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project)" GOOGLE_CLOUD_LOCATION=global \
  pi --provider google-vertex --model gemini-4-neon --thinking high
```

A separate isolated smoke test recorded a successful Pi `read` call and returned the exact random 24-character hex string from a new file. Antigravity's ADC catalog also listed Neon. The harness comparison uses Vertex in Pi, so backend, effort and harness may all differ from the earlier Antigravity session.

The direct Fireworks model was `accounts/fireworks/models/deepseek-v4p1-flash-1214`. The original pair used `accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast`. Pi used provider `fireworks` and OpenCode used `fireworks-ai`. Opus used `claude-opus-5-5`, Pi `--thinking medium` and Claude Code 2.1.329 `--effort medium`. Both selected the existing subscription shim endpoint. These tests left persistent provider and snapshot settings unchanged.

## Local evidence index

| Run | Session or trace |
|---|---|
| Original OpenCode and Antigravity | Paseo agents `358aec0b-6381-4d7e-8c0a-8487760d198e` and `f6b3f302-42c1-437a-9974-7da93e8f44b8` |
| OpenCode Ultrafast | `ses_d8420762affe7RTQZQYffDPpg2`, log run `72a40232` |
| Pi Ultrafast repeat | `01a27bea-ea4c-7102-8be3-b84bac723194` |
| Pi direct 1214 | `01a27bf1-4738-7097-8b8e-0ec7a064a3e3` |
| OpenCode direct on / off | `ses_d840e964bffetUPq7d6Gi08cx5` / `ses_d8401ed4fffeEJgCUc12vgZ9hw` |
| Pi Neon | `01a27bfe-abc6-7110-b43c-17cf0a347df1` |
| Pi Opus | `01a27c00-d9b1-74f8-a44e-0141f8381b99` |
| Claude Code Opus | `fb238694-51ea-40ff-a43a-643a3840d6cd` (nonpersistent CLI stream) |

OpenCode message and part timestamps are in `~/.local/share/opencode/opencode.db`. The direct runs wrote CLI logs to `/tmp/pi-direct.v5y1bBja/{oc,off}/errors`.

The other traces are temporary. For the Ultrafast Pi repeat, combine `/tmp/pi-trial.2HlQ2Nho/*.jsonl` and `/tmp/pi-trial.2HlQ2Nho/sessions/*/*.jsonl` by timestamp to recover all 39 calls. Direct Pi and Neon traces are under `/tmp/pi-direct.v5y1bBja/{pi2,neon}`. Pi and Claude Code Opus traces were in `/tmp/opus-run.Q0OBaQKo/logs/` and `/tmp/opus-run.Bmm0vcwZ/answer` respectively. Keep raw transcripts private. Earlier tool records contained credentials, so this document retains aggregates and identifiers only.
