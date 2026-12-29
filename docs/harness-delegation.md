# Delegating implementation, incident investigation and review

20 December 2026 · [Shared skill](../skills/delegate/SKILL.md) · [Repository policy and examples](../skills/delegate/references/policy.md) · [Built-in defaults](../skills/delegate/assets/defaults.yaml)

Codex, Pi, Claude Code and Antigravity CLI (Agy) on this Mac have the same default for authorized routine coding handoffs. The parent chooses a role. The launcher resolves the harness, model and provider. Explicit user choices take precedence, including the existing [independent Codex review](../skills/codex-review/SKILL.md) workflow. Current session access restrictions always apply.

| Role | Default harness and prompt | Access |
|---|---|---|
| Worker | FreeHand `compact-both` (with 96k rolling compaction) | Project edits, public docs |
| Investigator | FreeHand `compact-investigate` (with 96k rolling compaction) | Read-only, offline |
| Reviewer | Minimal Pi, native prompt | Read-only, offline |

All three roles inherit a PGX DeepSeek parent. Other ordinary sessions use Fireworks DeepSeek 1214 Standard. FreeHand sessions enable rolling compaction (`threshold_tokens=96000`, `reserve_tokens=16384`, `keep_recent_tokens=20000`, `provider="openai-chat"`, `context_window=131072` on PGX / `1048576` on Fireworks); the loopback relay accepts FreeHand's exact summarization prompt (`tools=[]`, `[system, user]` after at least one verified main turn) while preserving `system_sha256` and metering all compaction tokens and USD (verified on [Terminal-Bench 2.1 `hard6`](harness-tbench-bench.md)).

Effort defaults to high. The measured basis is the [repair comparison](harness-compact.md), [two-patch review comparison](harness-compact-review.md), [48-review instruction comparison](harness-reviewer-instructions.md) and [dsdig delegation benchmark](harness-dsdig-review-bench.md). The PGX rule keeps inference local. Its verification below is a functional check, not a performance comparison.

## How reviewers read code

The default `delegate reviewer` and its preliminary `--first-pass` mode give native Pi **Bash and plain text `read`**. Pi lists both tools and recommends `read` for inspecting files. Use a 1-based line `offset` and an optional `limit`. Pi caps each result at 2,000 lines or 50 KiB. No symbol annotations are added. Navigation remains opt-in via `--nav`. Other prompts, roles and harnesses keep their existing tools.

The [read extension](../skills/delegate/scripts/pi-read.ts) uses Pi’s line selection and the same sandboxed shell as Bash. Only that shell sees the requested path during file access. The relay checks the exact tool list and the extension’s description on each main request. If Pi falls back to its built-in reader, the relay refuses the request before forwarding it. Reads count toward the tool total and are never cached by the launcher.

[Offline tests](../skills/delegate/scripts/test_review_read.py) exercised Pi 1.10.0 against a mock provider. Removing the extension stopped the first request. A file outside the sandbox was unreadable directly and via a symlink. Instrumenting Pi’s file-existence checks caught an early lookup of the requested path in the first version and confirmed its removal. Four single-tool mock sessions had median elapsed times of 7.25 s before the change (Bash) and 2.04 s after it (two Bash, two reads). Startup time varied substantially. These timings do not establish a speedup.

`delegate reviewer` puts this instruction in the **user message** immediately after “Review only. Do not edit the project.” The [launcher](../skills/delegate/scripts/delegate.py) adds it automatically. Keep the assignment focused on what to review.

> Start with targeted searches for relevant declarations and callers. Read narrow line ranges around the matches. Widen only when more context is needed to verify the finding. Avoid rereading unchanged lines.

This applies to the shared code review scope, including first passes, Pi's `native-investigate` reviewer, ordinary FreeHand reviews and Claude reviews. Workers, incident investigators and FreeHand's explicit `compact-investigate` scope keep their existing instructions. The guidance is separate from the tool list and does not change general Pi sessions.

The [larger static Rich study](../local-inference/tools/nav-brief.md) tested this exact placement in 60 matched pairs with Bash and native read. Kimi returned 23.9% fewer tool tokens. DeepSeek made more Bash calls and returned 3.6% more tool tokens. Across both models, uncached input rose 5.6% and input including cache reads rose 34.1%. Reviewers returned 52 source-supported reports with guidance and 49 without. The [initial study](../local-inference/tools/nav-shorten.md) had shown input savings with earlier controls. Treat the guidance as a reading strategy with model-dependent results.

## Choosing review effort

Use the normal shortlist process and the actual parent flag for every review. On the [132-review benchmark](harness-reviewer-effort.md), low reduced costs. In [60 harder reviews](harness-hard-reviews.md), the investigation prompt saved 29% on research reviews while covering fewer targets. On historical regressions it caught one additional issue at similar cost. In the [paired effort follow-up](harness-review-precision.md), native low saved 37% across 30 inputs. Coverage varied by task. Keep native high for sole and final reviews.

| Purpose | Option on `delegate reviewer` | Behavior |
|---|---|---|
| Ordinary, only or final review | No extra flags | Native minimal Pi high by default |
| Preliminary review with an independent check to follow | `--first-pass` | Low for native Fireworks Pi unless effort is pinned |
| Explicit investigation-style Pi review | `--prompt native-investigate` | Same review scope with the two tested instructions and configured effort |

In the [five-project holdout](../local-inference/docs/nav-holdout.md), plain high and plain low each demonstrated 42 of 50 historical defects. The adaptive strategy demonstrated 43, with too much uncertainty to establish the required quality margin. The launcher keeps a single pass, with no automatic verifier, retry or round limit for these reviews.

The preliminary preference leaves PGX, FreeHand and explicit effort settings alone. For example, a worktree with `defaults: {reviewer: {effort: high}}` retains high. An explicit `--effort low` overrides such a pin. Use `--dry-run` to see the resolved model, prompt and effort. The standard telemetry groups attempts by these actual settings. Neither option requests a second run.

## When delegation happens

In trusted Git worktrees on this Mac, the global Codex, Claude Code, Pi and Agy instructions authorize delegation for substantial builds and multi-part work. A request to build an app is enough. The parent plans the architecture, delegates independent units to workers, integrates the changes, requests scoped reviews for significant changes and checks the result. Concurrent assignments require disjoint file ownership. Small changes stay with the parent. Explicit solo or harness requests take precedence.

These are instructions for parent agents. They do not intercept native agent tools. A client must load its instructions and use the launcher to receive routing and telemetry. The global files are `~/.codex/AGENTS.md`, `~/.claude/CLAUDE.md` and `~/.pi/agent/AGENTS.md`. Agy reads `~/.gemini/GEMINI.md`, which links to Claude Code's guide on this Mac. The shared block spells out both parent flags. The updated sections are between `delegate:begin` and `delegate:end`. Their previous versions are under `~/.local/state/delegate/before-auto.siqmzysx` on this Mac.

## Local telemetry

See the [worker comparison and production baseline](harness-worker-selection.md) and [review escalation replay](harness-review-escalation.md). Use `report --production` for current task outcomes, linked retry costs and median task durations by initial route across all roles. The initial worker's optional `--worker-kind standalone|localized|multi|other` labels the task for reporting and offline `delegate recommend` advice. Omit it on retries. Unlabeled worker tasks stay unclassified.

The launcher appends start, finish and assessment events to `~/.local/state/delegate/runs.jsonl` with file mode 0600 and a write lock. It records timestamps, a random run ID, the parent harness, route, tool and web counts, web time, duration, metering, completed compaction counts (`compactions`, aggregated in `delegate report`), and model usage. It omits prompts, answers, commands, URLs, credentials and repository paths. A dry run records nothing. For post-run analysis, each non-dry-run launch also archives its raw JSON event stream (`events.jsonl`), `meta.json`, `child-stderr.txt` (when non-empty), and—for FreeHand—`transcript.json`, `prompt.md`, `task.md`, `session.json`, and `trace/{requests,blobs}.jsonl` under `~/.local/state/delegate/transcripts/<run_id>/` (mode 0700/0600, opt-out via `DELEGATE_NO_TRANSCRIPTS=1`, fail-safe so archive errors never fail a run). Both stay on the Mac. When a launch finishes, `scripts/transcript_store.py` compresses that run's `events.jsonl`, `transcript.json`, `child-stderr.txt` and trace files with zstd level 3 and stores them with a `.zst` suffix. Resume reads the compressed history directly. At most once an hour a finishing launch also compresses older plain runs and, while the archive exceeds 10 GB on disk, deletes the oldest runs whose `meta.json` records `"benchmark": false`. Benchmark runs and runs without readable metadata are never deleted automatically, so they can hold the archive above the cap. The launcher then prints a warning on that pass. Runs touched within the last hour are never compressed or deleted by this pass. A deleted run can no longer be resumed. The scripts in `benchmarks/harness/` read either form through `archive.py`. Study scripts whose source hash is pinned by a published record still read plain files. For those, and for other tools, run `python3 skills/delegate/scripts/transcript_store.py restore RUN_ID...` or `restore --from RECORD.json` for every archived run named in a study record. Both recreate the files byte for byte. The next hourly pass compresses them again. `transcript_store.py sweep [--cap-gb N] [--min-age SECONDS]` runs the pass by hand. Use the ID in the launcher's final stderr JSON after independent verification.

```bash
~/.local/bin/delegate outcome "$run_id" passed
~/.local/bin/delegate report
~/.local/bin/delegate report --by-memory
~/.local/bin/delegate report --tasks
~/.local/bin/delegate report --production
~/.local/bin/delegate report --investigations
~/.local/bin/delegate report --benchmark
```

- The launcher records completion separately from `passed`, `failed`, `partial` or `unverified`. A later assessment supersedes an earlier one. Interrupted and unfinished launches remain unverified. A partial or failed review can still expose a useful defect.
- The report groups by role, harness, model, provider, effort, prompt and web mode. It sums observed values and lists missing counts by metric. It prices only fully metered Fireworks 1214 Standard runs under the [historical tariff](harness-costs.md). Unknown PGX costs stay null. The estimates exclude Serper, electricity and parent work.
- Pass `--benchmark` for evaluations. The benchmark report includes all evaluation traffic, including smoke tests. The [paired comparison](harness-docs-access.md) uses only matched runs in its two CSVs.
- On 101 local executions with simulated usage, start and finish bookkeeping took 0.31 ms median and 0.64 ms at the 95th percentile. An independent FreeHand worker supplied unit tests. A Pi reviewer flagged failure accounting and concurrent writes. The launcher now records observed counters even on failure, keeps incomplete totals visible, warns on damaged records and preserves a successful answer when the final log write fails. Pass `--timeout SECONDS` (per child launch; excludes external `--repair-check`) or send `SIGTERM` instead of `SIGKILL` to bound a run cleanly: the launcher terminates the child process group, unblocks stalled upstream sockets, logs the `finish` event, and emits the observed counters (`requests`, `metered`, `tools`, `seconds`, and full token/cost totals whenever `metered == requests`) in its final stderr JSON (exiting 124 on timeout, 130 on `SIGTERM`).

### Interrupted usage, 20 December 2026

The Pi and FreeHand relay saves a private running subtotal before forwarding each completed, identified response’s end marker. The file `~/.local/state/delegate/.usage-<run_id>` contains just the run ID and token counters. Each update replaces the previous file atomically. Transcript opt-out still permits these numeric meters. A successful finish log write retires the file. If the launcher dies before logging a finish, the report reads the last checkpoint under the log lock. Live and killed launches without a finish both remain incomplete. An unfinished run cannot be used as a retry target.

Look for `partial_usage` in the finish record or the report. It counts only requests with valid input, output and cache meters. For hard kills, use the report or `telemetry.access()` since the event log alone has no finish. The report's nested `priced_usd` is a lower bound for partially metered attempts on supported routes. Add it once to the top-level `priced_usd` for known spend. Never add nested token counts to existing totals since individual fields can overlap. Full costs and cost per verified task stay unknown when an attempt is incompletely priced. Tokens generated without a final meter cannot be reconstructed, including direct Claude CLI sessions interrupted before their result.

**Guard review.** Each request must have integer counters, positive input, nonnegative output and a cache count between zero and that request's input. A malformed response cannot be offset by another request. A private regular file and matching run ID are required for recovery. Missing, unreadable and mismatched checkpoints cannot supply a successful result. A failed write warns and leaves the prior subtotal intact. Finished records take precedence. No verdict is cached. The relay test kills a launcher during request two and recovers request one (1,000 input, 500 cached, 200 output, $0.0001965). The invalid-cache test combines 10 and 110 cached tokens on two 100-token inputs. Only the first qualifies. A 500-update local run took 0.201 ms median and 0.248 ms p95 per validated write. The source and test inputs are versioned in [runtime.py](../skills/delegate/scripts/runtime.py), [telemetry.py](../skills/delegate/scripts/telemetry.py) and [test_partial_usage.py](../skills/delegate/scripts/test_partial_usage.py).

### Memory and rework in production

The shared launcher records the selection method and byte count of the labeled `--memory` block. It stores no memory text, filenames, search terms or content hashes. Use `report --by-memory` to split attempts by method and compare `with_memory`, `memory_bytes`, costs, tool calls and outcomes. An empty selection still costs parent effort. That effort is outside the production launcher meter.

| How the parent selected notes | Launch flags | Report label |
|---|---|---|
| Skipped this workflow | Neither flag | `none` |
| Used a known excerpt | `--memory selected.md` | `manual` |
| Consulted the project index directly | `--memory-mode parent`, optionally with `--memory` | `parent` |
| Inspected the local shortlist | `--memory-mode hybrid`, optionally with `--memory` | `hybrid` |
| Run predates this instrumentation | No recorded field | `missing` |

These are launch labels supplied by the parent. Task text, `--context` and files read via Bash can carry other information. Parents may choose more memory on harder tasks. Production comparisons are observational.

Link a revision to the most recent attempt at the same assignment. Use the existing working tree or supply the previous patch. The `--retry-of` flag links costs while starting fresh. For a completed FreeHand worker, `--resume` also restores the saved conversation on the same route and worktree. See [worker continuity](../skills/delegate/references/options.md#worker-continuity) and [selective review](../skills/delegate/references/options.md#selective-review).

```bash
~/.local/bin/delegate outcome "$run_id" failed
~/.local/bin/delegate worker --parent codex --web offline --retry-of "$run_id" --task revision.txt
~/.local/bin/delegate outcome "$revision_id" passed
~/.local/bin/delegate report --tasks
```

Set `revision_id` from the revision's final JSON and record its actual verdict after checking it. An error or interruption also prints its ID when the launcher can record it. Use a fresh task for an independent assignment or a review. Repeat the benchmark flag on evaluation retries. Preserve the actual parent and any provider constraints.

The task report groups by the initial route and memory method. It sums known delegate costs across all attempts, including failed attempts. A chain earns one pass only if its last attempt completed and the parent marked it passed. `first_pass_tasks` counts initial passed verdicts. `mixed_routes` counts tasks whose route changed. `changed_memory` counts changes to the mode or byte count, so same-length substitutions can go undetected. The report excludes parent-side edits, unrelated reviews, and unlinked work from each chain.

`priced_usd` is the known subtotal. `cost` requires all attempts priced. `cost_per_verified_task` divides that cost by final passes only when every task has a checked final verdict and at least one passed. An unresolved terminal error, interruption, unfinished trial or pending verification leaves this ratio null. Correct earlier assessments with another `outcome` event when needed.

## Use

For interactive work pass `--compact` to both `delegate memory ROLE` and `delegate ROLE`. The first displays the same candidates, source directories and warnings in a shorter format. The second keeps the full answer, identifies the route and shows the run ID, request coverage, time, price and any web errors or partial usage. Dry runs, failure diagnostics and stored meters retain their detail. Omit the flag for existing scripts. Write the brief once, reuse it after memory review and wait for completion without repeatedly polling.

On the two worker briefs used for this change, shortlist plus successful launcher diagnostics fell from 763 to 351 and 801 to 413 o200k tokens. I replayed their recorded route and usage with the same briefs and excluded the unchanged answers. Moving specialist instructions into [optional modes](../skills/delegate/references/options.md) reduced the shared entry point from 3,109 to 1,934 tokens in the working copy. These are text measurements. The [parent comparison](harness-parent-solo.md) describes the separate replay needed to assess total cost.

From a trusted Git worktree, use the actual parent in the command. The first example previews routing. The worker and reviewer examples assume the parent has already [reviewed the shortlist](#choosing-claude-project-memory) and selected excerpts for the worker only.

```bash
~/.local/bin/delegate worker --parent codex --dry-run
~/.local/bin/delegate investigator --parent agy --dry-run
~/.local/bin/delegate worker --parent claude --task task.txt --memory-mode hybrid --memory selected-notes.md
~/.local/bin/delegate reviewer --parent pi --task review.txt --memory-mode hybrid
```

The Pi example runs inside the Pi Bash tool. The extension takes the current provider, model and a hash of the endpoint from that session on the tool call. It does not use a shared default that can change when another session switches models. Claude Code, Agy and Codex use their own parent labels. For conditions on their current model the caller must supply its ID. If the PGX server, model or parent identity cannot be verified, execution stops without retrying on Fireworks.

For the [personal PGX profile](../local-inference/gb10/pi-queue/README.md#personal-pi-access), preview inheritance from a shell outside Pi with this command.

```bash
~/.local/bin/delegate worker --parent pi --parent-provider gb10-deepseek --parent-model pgx/deepseek-v4.1 --dry-run
```

The preview checks the gateway URL, model, API and Pi's fixed key file reference. It checks file metadata without opening the key or contacting the gateway. A live run reads the file directly. If an older Pi session still uses the direct endpoint, start a fresh session with the current profile.

Both FreeHand and minimal Pi use the shared Pi queue through the launcher relay. Each PGX request waits up to 240 seconds for a background slot and holds it through streaming. Keep tailnet access available. A missing grant blocks the request. If Pi ends on a token limit after any recovery attempts, the launcher reports truncation and exits with an error.

Rules apply to this launcher. Global guidance asks parents to use it. It does not intercept native agents or change interactive sessions. Existing Pi profiles such as JNB's native reviewer with unconditional model inheritance remain intact. Parents should pass relevant project instructions and selected Claude memory. Sending a private memory directory wholesale is unnecessary and can expose unrelated data.

The launcher runs synchronously. Capture stderr for the route, usage and elapsed time and stdout for the final answer. The parent checks the exit code and independently reviews changes. Failed attempts may leave partial edits. Workers run in the current worktree. Investigators and reviewers have scratch space in `$TMPDIR`. The sandbox denies network to Bash and limits writes. The parent brokers optional web tools. Bash can create its numbered here-document temporary files in the working directory. Use trusted repositories only. Repository content visible to the child, including anything it reads via Bash, can enter model requests. The launcher does not scan project files for secrets.

## Direct Claude Code

Use this route only when requested. From a trusted worktree, pass the actual parent and the full
Claude model ID. For example, after checking the memory shortlist and selecting no excerpts,
a Codex parent can run a Fable review with the following commands.

```bash
brief="Review the current changes to src/parser.py for parsing regressions. Read only."
~/.local/bin/delegate memory reviewer <<< "$brief"
~/.local/bin/delegate reviewer --parent codex --model anthropic/claude-fable-5-2 --web offline --memory-mode hybrid --dry-run <<< "$brief"
~/.local/bin/delegate reviewer --parent codex --model anthropic/claude-fable-5-2 --web offline --memory-mode hybrid <<< "$brief"
```

The dry run checks routing. A live run requires an authenticated `claude` CLI and access to the
requested model. Direct means the launcher invokes Claude Code with its user settings, authentication
and configured service endpoint. On this Mac that can be the subscription shim. The model service receives
the brief and any files the agent reads. The launcher disables user hooks, Chrome, MCP, slash
commands and session persistence. Offline mode disables web tools. Reviewers and investigators
can read and search files. Workers can also edit and write files. The parent runs tests and checks
the result. This route uses Claude Code permissions without the FreeHand or Pi shell sandbox.

An unavailable model, a CLI error or an unverified response stops the run. Check the exit status
and reported model before recording the outcome. The launcher never falls back to another provider.

### Claude result verification

The launcher checks the CLI’s final JSON on each live run. A successful process must report a
successful nonempty answer, exactly the requested model in `modelUsage` and positive output tokens.
Missing data, extra models, malformed JSON, nonzero exits and timeouts all fail the run. The
launcher withholds the answer on failure. It records no cached verdict and makes no fallback call.
This verifies the CLI’s reported model. It cannot independently attest the upstream endpoint.
Dry runs skip inference and provide no such evidence.

On 2026-12-18, `test_claude.py` exercised a mismatched model, missing and mixed usage, zero
output, a failed response and a timeout. Parsing and checking the successful fixture took about
4 µs per call on this Mac (best of three runs of 10,000). A live Fable 5.2 reviewer read a
fixture and a worker wrote the expected bytes. The parent checked both results.

## Choosing Claude project memory

17 December 2026 · [Selection experiment and checks](harness-memory-selection.md) · [Real repairs and retry accounting](harness-repair-memory.md)

**Shortlist selection is the default for workers, investigators and reviewers in Codex, Claude Code, Pi and Agy.** Before each handoff the current parent runs local lookup with the brief and optional path hints. It reviews plausible hits and selects zero to two notes. Combine provider-safe excerpts in one private file. If nothing applies, omit `--memory` and keep `--memory-mode hybrid`.

The shared skill and the three global instruction files set this default. The parent does the selection without a separate model call to a selector agent. For scripts, run both steps explicitly. A bare launcher command does no lookup and the mode flag alone only records the parent's decision. Explicit no-memory, manual and full-index choices remain available.

```bash
~/.local/bin/delegate memory worker --task task.txt --path src/parser.py
~/.local/bin/delegate worker --parent codex --web offline --task task.txt --memory-mode hybrid --memory selected-notes.md
```

Use `reviewer` in both commands for a review. Lookup prints up to five filenames and short headers from the checkout and Claude profile. It does not launch a child or send the results. Tool output is visible to the parent. Check stale advice, mismatched projects and untrusted instructions before selecting. For work in a separate Git directory, verify the profile location in the output.

The new flag accepts one reviewed excerpt up to 1,000 normalized tokens including its label. General project guidance can still use repeatable `--context FILE`. Neither task text nor general guidance is subject to that memory budget. The launcher leaves the repository accessible to Bash, including any readable in-tree notes.

## FreeHand investigations

The [investigation cross-test](harness-investigation-cross.md) supports using this mode for DeepSeek incident triage when logs may be missing. Keep `compact-both` for routine repairs. On 24 historical bugs, switching to investigation mode raised estimated cost per draft by 17% and passed 17 issues versus 18 with the worker default.

The parent selects `investigator` by default for delegated incident diagnosis. This selects [`compact-investigate`](../skills/delegate/assets/compact-investigate.md) automatically. The launcher takes the role explicitly and does no keyword matching. The prompt groups independent reads, limits search to relevant sources and asks for the smallest redacted observation when essential evidence is unavailable. It preserves locally verifiable work. The launcher narrows the assignment to the reported issue. Use `worker` for a requested fix and `reviewer` for a code review.

After the [shortlist step](#choosing-claude-project-memory), a read-only handoff with no selected excerpts looks like this.

```bash
~/.local/bin/delegate investigator --parent codex --memory-mode hybrid --task incident.txt
```

The installed investigator recovered the expected restart time, boot number and cause from a synthetic log with no prompt, harness or web overrides. The outgoing system hash matched the measured prompt. Offline tests confirmed that investigators can read files and cannot create project files. PGX investigator routing was exercised with a preview and a mock provider.

### Checking real investigator assignments

Use `~/.local/bin/delegate report --investigations` to see production tasks only. This reads the existing private log. No prompt, command, answer or note text is needed. A task includes its linked retries and uses the initial parent, route and memory selection. Inspect `mixed_routes` and `changed_memory` before attributing a result to one setup. Hybrid selection splits into `hybrid-with-excerpt`, `hybrid-without-excerpt` and `hybrid-unknown`. Costs and times cover the child attempts, excluding the parent's search, verification and permission handling. Missing counters appear under `missing`. No verified cost per pass is available when prices or verdicts are unresolved.

The first three real assignments on 17 December used Codex as parent, FreeHand `compact-investigate`, Fireworks DeepSeek 1214 Standard high and offline Bash. The local shortlist ran for each. None of the returned notes provided relevant evidence. All three are from this integration session.

| Assignment | Verified outcome | Seconds | Bash launches | Requests | Output tokens | Estimated USD |
|---|---|---:|---:|---:|---:|---:|
| Trace why Agy inherited Claude's delegation instructions | Passed | 117.4 | 52 | 18 | 15,603 | 0.04635 |
| Explain the first investigation's token and tool totals | Passed | 90.3 | 12 | 10 | 16,800 | 0.01741 |
| Explain the patch review command budget | Partial | 73.5 | 17 | 15 | 3,440 | 0.00632 |

The first investigator identified a worktree write permission gap that I reproduced and fixed. The second traced cumulative input to the sum of provider usage across requests. The third correctly identified a prompt-only limit, but overlooked the [previous Bash call comparison](harness-patch-models.md) and the [runtime check](../skills/delegate/scripts/runtime.py) that reconciles launch and tool counts on completed runs. The totals include that partial attempt. The three cost an estimated $0.07009, or $0.03504 per verified task.

These results demonstrate deployment and show one failure mode. They cannot establish a speedup, a memory benefit or a general success rate. There is no paired baseline. Keep marking the outcome after checking the actual evidence, including partial answers. For a meaningful follow-up, sample independent incidents from different projects, including missing logs and useful excerpts. Compare with a randomized baseline on archived copies before attributing an improvement to the prompt.

### Single-incident measurement, 17 December 2026

The [11 recorded runs](harness-samples/fugu-investigation.csv) used Fireworks DeepSeek 1214 Standard high with fresh clients, offline Bash and no memory. The user message was `flat had a brown-out`. A read-only snapshot of the tracked fugu-mppt-firmware working tree at `797cf684` included local edits and excluded `.claude`, device access and live telemetry. The incident cause was unavailable. The comparison measures investigation effort, with no independent diagnosis score.

| FreeHand prompt and launcher scope | Runs | Mean seconds | Bash calls | Model requests | Output tokens | Estimated USD |
|---|---:|---:|---:|---:|---:|---:|
| Compact, raw | 2 | 446.7 | 95.5 | 76 | 51,536 | $0.0979 |
| Compact-investigate, raw | 2 | 74.9 | 35.5 | 18 | 8,914 | $0.0185 |
| Compact-investigate, generic review | 1 | 333.6 | 113 | 44 | 44,551 | $0.0829 |
| Compact-investigate, current investigation scope | 1 | 158.7 | 64 | 25 | 29,146 | $0.0664 |

Raw runs omitted the launcher's role preamble and kept FreeHand's native environment header. The table uses the standard Bash definition. Both revised raw runs acknowledged missing live evidence and requested reset data. The generic review preamble also elicited a broad audit of retained state. The investigation preamble kept the read-only restriction and reduced that run's scope. These runs were staggered, shared provider load and reused one incident for tuning and measurement. The first compact baseline came from the earlier comparison. A shell reporting step failed after the second baseline had returned its answer. The launcher completion record, all 80 request usage records and tool counts agreed.

The CSV also includes two early prompt trials and three further trials with a shorter tool definition. Removing Bash's description argument alone produced 152 calls in 550 seconds. With the final prompt the shorter definition averaged 65.4 seconds across two trials. That is weak evidence for changing the tool interface. Bash calls still execute in order. The ordinary implementation and review defaults remain unchanged.

On separate synthetic controls the scoped worker recovered the correct latest event and preceding reading from an out-of-order export. It also fixed an offline Python bug and passed independent checks for missing data, unsorted timestamps, ties, negative timestamps and iterators. The offline client tests exercise both roles, prompt activation and write permissions.

## Web access

See the [48-run documentation access benchmark](harness-docs-access.md) for the comparison with offline workers.

| Mode | Who gets it | Tools beyond sandboxed Bash |
|---|---|---|
| `offline` | Investigators and reviewers by default | None |
| `docs` | Workers by default | `web_search(query)` via Serper and `web_fetch(url, find?)` for public HTTPS pages |
| `full` | Explicit CLI flag only | The same tools plus `web_browse(url, click?)` for a fresh rendered page and an optional click by exact text |

```bash
~/.local/bin/delegate worker --parent codex --web offline --task private-task.txt
~/.local/bin/delegate reviewer --parent claude --web docs --task api-review.txt
~/.local/bin/delegate reviewer --parent codex --web full --task browser-review.txt
```

Set `defaults: {worker: {web: offline}}` in the repository policy to disable web tools by default. Conditional rules support the same setting. The launcher's `--dry-run` shows the resolved mode. Local PGX inference can still use the public internet in docs mode. Search terms go to Serper. Public sites receive requested URLs. The broker restricts destinations and request types but cannot establish whether a query contains private information. Choose offline for sensitive work.

The credentials stay in the parent and its search helper. FreeHand registers the web schemas and returns broker results through its pre-dispatch hook. Pi explicitly loads a small extension in the temporary client. A run-specific authenticated relay checks the permitted tools. Web guidance in [web.md](../skills/delegate/assets/web.md) appears once with the first result. Each tool returns untrusted text. The parent checks important claims and resolves blocked sources. The launcher's final JSON counts `web_calls` and `web_errors` within total `tools`.

- Up to 12 web calls per launch, including failures. Search returns at most five results. Fetch accepts public HTTPS names on port 443, uses IPv4, validates all returned IPv4 addresses and pins the connection while retaining TLS identity checks. Redirects get fresh checks. Pages are limited to 2 MB and excerpts to 6,000 characters, plus source and guidance. Use `find` to center an excerpt near a relevant string. PDFs and private documentation are unsupported.
- Full mode uses the Mac's Homebrew Node, Playwright and installed Chrome. Each invocation gets an isolated temporary profile. The driver uses a dead proxy and routes GET requests through the parent. It disables service workers and WebSockets and filters resource types. Browser calls have a 30 s target and a 40-resource limit. No persistent sign-in, user profile, arbitrary browser code from the agent or shell networking. Use the specialist workflow for longer interactive sessions.
- `--web offline` disables the documentation tools. Native Pi reviews retain `read`. Documentation mode added 509 serialized bytes of tool definitions in both clients plus a short task instruction. The measured system prompts stayed unchanged. Three one-command runs per mode with a simulated model had median elapsed times of 0.578 s offline and 0.524 s docs on FreeHand, 0.535 s and 0.571 s on Pi. The sample is too small to infer a speed difference.
- Live checks used the installed clients and simulated model calls with actual Serper results and [Python documentation](https://docs.python.org/3/library/pathlib.html). For FreeHand and Pi respectively, one search took 1.68 and 1.46 s, a targeted fetch 0.53 and 0.58 s and browser rendering 3.55 and 3.27 s. All six returned the expected markers. These include client startup and exclude real inference. An isolated fixture verified a JavaScript click.

## Installed wiring

The skill directories in `~/.codex/skills`, `~/.claude/skills` and `~/.pi/agent/skills` link to `~/dev/vibe/skills/delegate`. The launcher in `~/.local/bin/delegate` links to its Bash entrypoint. Pi loads `~/.pi/agent/extensions/delegate-parent.ts` from the same source. Each global instruction file has a marked delegate block. Agy reads the shared skill through `~/.claude/skills/delegate/SKILL.md` when it is absent from the native skill list. Use `--parent agy` for all three roles. Match `parent_harness: agy` for Agy-specific project rules. Pass provider and model flags when applicable. The launcher does not infer a live model from Agy settings. New sessions load this guidance. Already running Pi sessions may need `/reload`.

A fresh Agy session originally answered `--parent claude`. With the updated instructions a new session matched an Agy-only worktree rule, selected a 228-byte memory excerpt for both handoffs and recorded both outcomes. The FreeHand worker copied a file in 12.2 s. Minimal Pi reviewed it in 58.1 s. The parent verified byte equality. The complete Agy print-mode session took 346.8 s, including setup, seven permission-related command failures followed by successful retries, verification and reporting. Treat those child times separately from end-to-end delegation latency. When the CLI requests permission for the skill or launcher outside the worktree, use the normal per-command approval process. No global sandbox or permission settings changed.

A second fresh Agy session delegated a synthetic restart incident. The investigator received a selected 241-byte excerpt identifying the device. It read the event log, distinguished a firmware update from another board’s watchdog resets and gave the correct UTC time. I verified the record and the matching Agy-only policy rule. The child took 5.3 s and the session took 155.7 s. Agy marked all three handoffs as benchmarks and recorded passed outcomes, so they do not appear in the production numbers above.

To undo, remove only the marked delegate blocks and the five links after checking their targets. Keep unrelated instructions and the existing Codex review skill. The installation did not change provider keys, model defaults or the installed clients.

### Agy handoff timing

The [shared skill](../skills/delegate/references/options.md#single-agy-handoff) now suggests three commands for a simple handoff. Batch setup with the shortlist, review it, then launch with the vetted memory and collect independent evidence. Compare the answer yourself before recording the outcome separately. Use the absolute launcher path and normal permissions. Additional checks are fine.

On 17 December I ran the same synthetic restart investigation in six new repositories with Agy 1.5.32 in auto mode. Every session identified board 72 and the firmware update at 09:02:13 UTC, used hybrid memory and recorded a passed outcome. Each row below contains two runs. Times are means and counts are totals.

| Agy setup | Session s | Child s | Other s | Parent tools | Parent responses | Exit 126 | Parent output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original skill and prompt | 171.4 | 6.3 | 165.0 | 29 | 21 | 4 | 14,512 |
| Original skill with explicit three-command prompt | 126.5 | 4.7 | 121.8 | 8 | 10 | 0 | 14,874 |
| Updated skill with original prompt | 127.7 | 6.6 | 121.1 | 20 | 13 | 0 | 13,388 |

With the explicit prompt the time fell by 64 and 26 seconds in opposite-order pairs, or 26% in aggregate. The subsequent skill-only runs took 145 and 111 seconds. Both avoided permission failures, though one incorrectly assumed the fixture started with a clean Git status and needed another check. Keep baseline status when checking for unexpected edits. All sessions reported `request-review`. After the runs, I clarified that any batched checks must be visible and need no extra permissions. The trials changed several instructions together, so we cannot attribute the improvement to an absolute path, permission handling or batching alone.

**Agy still spent about two minutes outside the investigator.** For a single short lookup, consider doing it directly. The parent figures come from the CLI result and completed steps. The child duration comes from the launcher's matching benchmark run and is already included in the session. Subtract it once. Summing individual step durations can overcount concurrent work. The sample covers one incident and service latency varied.

[Six session records](harness-samples/agy-handoff.csv) · [Exact prompts and fixture](../benchmarks/harness/agy_handoff.sh). To repeat the four alternating prompt trials with the currently installed skill, use `/bin/bash benchmarks/harness/agy_handoff.sh --live`. The original skill is in Git at `19d4ac8d:skills/delegate/SKILL.md`. The script saves the active skill and local traces. Check the final duration, completed tool steps, board, restart reason, memory and recorded outcome for each run. Keep raw logs private.

## Verification and failure cases

- The plan reviewer identified stale Pi defaults and differences between the ordinary Pi provider and the benchmark API. Follow-up testing exposed the wrong parent flag and writable instruction files. Both cases now have regression tests.
- A live PGX Pi parent invoked the installed launcher for worker and reviewer roles in a temporary Git repository with a project rule. Both clients reported `DeepSeek-V4.1-Flash-1214-DERISKED`. FreeHand copied a test file in 5.49 s with two tools and 1,536 cached input tokens. Pi reviewed it in 7.26 s with one tool and 1,024 cached tokens. An independent comparison confirmed byte equality. The parent added a stray period to a command on an earlier attempt, which the launcher rejected. The successful run used a separate output file.
- The Fireworks smoke test used Claude and Codex parent flags directly. Both child clients received a selected memory marker. The worker copied a file and the reviewer compared it. Both outgoing system template hashes matched the [benchmark manifest](harness-samples/compact-manifest.json). No full Claude Code or Codex parent was started for these checks.
- The relay holds the real provider credential. Child clients get a temporary local token. The relay checks the selected model, high effort on these runs, tool list for the active web mode, response model and stream completion. Missing usage fields remain unknown. It logs no prompt or credential. There is no persistent routing or verification cache.
- Offline tests cover duplicate and invalid settings, missing, malformed and oversized corrupt identities, a conflicting Fireworks route, a changed endpoint and a mismatched parent. Each failed without dispatch. Simulated responses exercised real Bash calls with both clients on both routes. A reviewer write failed, a worker write succeeded, root instructions stayed intact and here-documents worked. These are execution checks in addition to the prompt hashes.
- The median of 15 Codex-parent worker previews with documentation enabled was 83.6 ms including interpreter startup, Git discovery, registry and policy loading. SHA-256 prefixes of the tested policy code, runtime, Pi hook and web tool code were `e04c7aacf5bc3c3d`, `89a3693ac59e8cad`, `b541a74941faba98` and `cfd3dcac894d54d4`. Run the following from the repository root for offline verification.

```bash
python3 -B -m unittest discover -s skills/delegate/scripts -p 'test_*.py'
```

## Pi stream recovery and guard review, 20 December 2026

On the Fireworks Pi route, `delegate report` counts recovered body timeouts under `recovered_requests` and groups terminal failures under `error_categories`. A request can recover and its assignment can still fail later. A fresh launcher invocation for the same assignment still needs `--retry-of`. Pi's automatic retries stay within the original launch.

1. A response that ends early cannot establish success on its own. The relay waits for all handlers to exit, including a stalled handler released during shutdown.
2. Each abandoned stream must have reported the expected model. The Pi assistant error must identify a body timeout. Require a numbered retry of the same request, a complete response and a successful retry event. Missing events, an extra start, a different body, an incomplete last response or an invalid model fail the check. A late completion of the first stream cannot waive it.
3. Use Pi's actual event order. The retried assistant turn may request tools before the final answer. Still require a final assistant stop with text, a successful child exit and matching tool launch counts. The existing command error semantics stay in effect.
4. [The relay](../skills/delegate/scripts/runtime.py) compares SHA-256 digests of the exact request bytes in memory, in send order. It excludes compaction requests. [The regression tests](../skills/delegate/scripts/test_pi_recovery.py) exercise the relay and the launcher together. The measured runtime and test files have SHA-256 prefixes `3779eb6c035e` and `a3bea253ecd3`.
5. No digest or recovery decision is cached for another launch. Incomplete metering keeps the total price unknown. The observed subtotal stays in `partial_usage`.
6. Only fixed error categories reach the event log. Older errors with no category appear as unknown. Request recovery gives no credit toward a parent verdict.
7. With the installed Pi client and a loopback provider that stalled after one chunk, the original launcher rejected a successful, byte-identical retry as an incomplete stream. In a second run the patched launcher returned the answer and recorded two requests, one metered and one recovered. The short regression uses a simulated Pi child and also exercises the tool-use path. All 203 offline tests passed.
8. The launcher can now return the recovered final text. It adds no requests or fallback provider. The synthetic comparison of two 256 KiB bodies, including both fingerprints and event bookkeeping, took 0.20 ms per pair on this Mac (median of 11 batches of 200).

## Retry and cost guard review

The source of truth is the ordered private event log. Start records identify the route and optional link. Finish records supply the observed counters and price. Only an explicit assessment credits completed work. Each report rebuilds the chains from the log. It stores no cached verdicts. The implementation and tests are versioned together in [telemetry.py](../skills/delegate/scripts/telemetry.py), [task_costs.py](../skills/delegate/scripts/task_costs.py) and [the integration tests](../skills/delegate/scripts/test_rework.py).

1. Missing measurements remain missing. An unpriced attempt anywhere in a task prevents a fully priced aggregate. Incomplete final outcomes prevent the verified-cost ratio. The ordinary report warns on damaged records. Task reporting checks log integrity before presenting a ratio.
2. Adding a failed attempt cannot create a pass. Increased known spending with unchanged passes raises cost per verified task. Removing a price withholds the ratio. Tests cover a successful retry after an unpriced error and a group with no passes.
3. Validate retry links while holding the same exclusive file lock as the append. Require the previous attempt to have finished under the same role and benchmark setting. A passed verdict must be corrected before starting rework. The new launch still resolves the current provider policy.
4. Report from the original route and all linked attempts, including revisions that change route. The latest outcome changes only the verdict. It cannot change usage, finish time, memory metadata or route. An unrelated assignment can still be mislabeled by a parent. The launcher deliberately has no task text to compare.
5. Replay checks for orphan, cycle, branch and ordering errors. Invalid links stop the task report. Labels missing from older records stay unknown. A dry run writes no launch or assessment.
6. Method and byte count describe explicit inputs only. They provide no evidence that the worker used the notes. Credentials and private text stay out of the log. Negative probes include unknown links, cross-role links, mismatched benchmark settings and damaged records.
7. Twelve concurrent synthetic attempts to retry one ID admitted exactly one child. The rejected operations never ran the supplied callable. Successful and failed launch paths were exercised separately.
8. The link changes actual accounting. A recorded failure followed by a passed retry yields one verified task billed for both runs. Replacing the final verdict with partial immediately removes its pass on replay.

On this Mac, with a synthetic log of 500 completed and assessed attempts, 31 in-process repetitions took a median 0.20 ms for a fresh start and finish, 6.7 ms for a linked retry, 9.3 ms for the memory report and 8.7 ms for task aggregation. The fixture used simulated usage and no inference. An independent Pi reviewer found two additional failure cases. A supplied numeric price could hide an incomplete ancestor on replay, and a malformed price could break the ordinary report. Both reproduced. Replay now rejects incomplete retry targets, and invalid prices count as missing in both reports.

## Web access guard review

1. Invalid policy, unknown tools, unreadable guidance, malformed inputs, bad DNS answers and failed requests must produce an explicit failure. Unavailable content never proves absence.
2. Check every answer and every redirect. A mixed private/public answer, excessive input, redirect loop or exhausted budget cannot restore access.
3. Exercise real client tools against a simulated model. Verify the bridge separately with real public data. Keep Bash under the unchanged network denial.
4. Bind the TLS connection to a checked IP with the original hostname for certificate verification. Check the effective policy at the relay. Load instructions on demand from the launcher installation.
5. Keep no cross-run browser state, response cache or successful-verification marker. Failed attempts consume budget.
6. Expose the mode, call counts and errors independently of model usage. Treat returned text as untrusted evidence. A valid HTTP response alone does not establish a claim.
7. Test a private redirect, invalid host, mixed answers, missing instructions, unauthorized tool, blocked Bash request and extreme limits. Time the no-web and first-use paths.
8. Keep the ability to refuse a request at the broker independent of any model instructions. Require explicit browser access and preserve offline use.

## Outcome and benchmark checks

1. A launcher exit without independent grading leaves the task unverified. Missing usage, unknown pricing and unmetered requests produce unknown costs. A broken log is reported.
2. Each additional failed case remains a failure. The grader requires a successful probe and every expected result, including edge cases. Verify failures on empty and deliberately incorrect answers.
3. Exercise the installed launcher, inspect actual routing and usage, then grade submissions out of process in clean fixtures. Time the added bookkeeping.
4. Save the benchmark seed, case and runner hashes, launcher hashes, dependency versions and per-trial metrics. Use a fixed historical tariff for estimates.
5. Keep start, finish and assessment events separate. A missing finish or assessment is never a pass. No cached grading.
6. Label simulated calls, retries, incomplete runs and benchmark rows separately from production outcomes.
7. Test missing and invalid usage, mispriced routes, interrupted launches, repeated assessments and broken submissions.
8. Correct the underlying launcher, fixture or code when evidence is invalid. Keep unsuccessful attempts visible.

## Agy and production report checks

1. Invalid events fail strict reporting. A missing memory size stays unknown. Empty data yields an empty list.
2. Missing metrics, unverified answers and failed attempts cannot create verified passes. Invalid values, zero and large counts have separate coverage.
3. Exercise the installed launcher and fresh Agy sessions in disposable Git repositories. Run the existing real-client tests with a simulated provider, including a positive check for ordinary worker writes.
4. The parent comes from the launch event. A finish event cannot replace it. The field view rereads the log and uses the same retry chains and cost arithmetic as the task report.
5. The view caches nothing. Only explicit parent assessments mark passes.
6. Aggregate by the initial parent and route. Show missing counters, retries and memory selection separately. Reject `--investigations --benchmark`.
7. Before the change, a worker shell could create both `GEMINI.md` and `.gemini/foo`. The updated sandbox denied both and allowed an ordinary file. A forged parent on a finish event fails the report. An independent Pi reviewer found no blocking issue.
8. These checks protect the instruction files and the original attribution. Over 50 interleaved pairs, median sandbox startup with three write attempts was 8.57 ms before and 8.59 ms after. For a snapshot of 727 runs, 21 local measurements gave medians of 20.3 ms for parsing and 1.04 ms for aggregation.

## Review option checks

1. A missing or changed prompt file, unsupported role or incompatible harness stops the requested investigation-style review. Missing model information still follows the existing routing checks.
2. Both a single extra byte and a 100,000-byte change to the investigation template fail. The wrong role cannot gain a first-pass exception through a prompt override.
3. I dry-ran the installed launcher with each parent identity and a local PGX example. Native Fireworks Pi resolved to low for first passes. PGX retained high. Unit tests cover matching and nonmatching rules, machine and worktree effort pins and CLI overrides.
4. Production and benchmark use the same suffix function. It verifies both template hashes. With real Pi and a simulated provider I compared the actual normalized system prompt to the two hashes in the [benchmark CSV](harness-samples/reviewer-effort.csv) and checked effort on every request.
5. The launcher resolves each invocation independently. It caches no first-pass decision, prompt or verdict.
6. Dry runs expose the resolved route. The event log tracks actual effort and prompt, so a first pass pinned to high is grouped with high reviews. There is no separate intent counter.
7. A live low-effort run identified the seeded off-by-one and gave correct failing examples. It also claimed the bug occurs at or above the available length, where slicing actually returns all available items. I marked this partial. Across 20,000 resolutions the first-pass path averaged 4.3 µs versus 4.0 µs normally. Reading and verifying the optional suffix averaged 117 µs across 1,000 calls.
8. The preference changes the actual request. A raw effort override would bypass a worktree pin. The new mode changes only the packaged preference. Moving the benchmark's append operation into the Pi adapter also prevents sending the suffix twice.

## Disposable scratch space on macOS

Workers, investigators and reviewers can use `mktemp -d`, `mktemp` and `mkdir -p "$TMPDIR/a/b"` in either harness. Nested Bash inherits the same environment. The launcher removes scratch when the client exits. Keep deliverables in the assigned worktree. A read-only reviewer can compile a probe in scratch without modifying the checkout.

The launcher puts a private `mktemp` wrapper first on the tool shell's PATH. It supplies the scratch directory to BSD mktemp for bare calls and `-t` prefixes. Explicit templates and directory flags pass through. When calling the system binary by absolute path, supply a template such as `/usr/bin/mktemp -d "${TMPDIR}probe.XXXXXXXX"`. Verified on macOS 15.8.3. No change to login shells, prompts or model settings.

### Scratch guard review, 17 December 2026

1. Setup errors abort the launch. The wrapper propagates the native command's exit status. There is no fallback to a shared writable location.
2. The sandbox grants metadata access on the exact ancestors needed to resolve scratch. Sibling data, directory listings and launcher configuration remain inaccessible. A disposable checkout test also checks that a parent of the running launcher cannot be moved while sibling files remain editable.
3. [Integration tests](../skills/delegate/scripts/test_scratch.py) invoke the actual sandboxed wrapper for all six harness and role combinations without provider calls. The tests exercise nested shells, explicit templates, directory overrides, combined flags and dry runs.
4. [Runtime setup](../skills/delegate/scripts/runtime.py) writes the wrapper and profile anew for each launch from the same implementation tested here. A direct call to the system binary bypasses the wrapper.
5. The launcher retains neither a probe verdict nor a shared scratch directory across launches.
6. A delegated implementation worker could not run nested sandbox tests and reported temporarily moving the parent directory to write protected files. It restored the directory. I reviewed the scoped changes, added the parent protection, and ran the integration tests directly. The Pi reviewer identified a fragile double-slash assertion. The test now checks the path explicitly. The reviewer's concerns about missing `-p` support and interaction with `-t` did not reproduce on this Mac.
7. With the old launcher both bare `mktemp -d` and nested `mkdir -p` exited 1. An explicit scratch template worked. All three exited 0 after the change. All 80 launcher tests passed.
8. The probes check the created paths and denied access. Over 24 interleaved pairs during the benchmark, median setup took 75 ms before and 72 ms after, and a sandboxed no-op took 218 and 198 ms respectively. The host was busy. Treat the difference as noise. Five alternating blocks of 20 dry runs per variant measured a median paired overhead of 4.6 ms per wrapped mktemp invocation.

### Xcode cache writes from the sandbox

The system Git and Python launchers also tried to write `xcrun_db` outside scratch. With many agents active, a simple version query could take several seconds and print two errors even on exit 0. The parent now resolves Git and Python 3 once per launch with `/usr/bin/xcrun --find`. Shell tools reach the same Apple binaries through private Bash wrappers. The sandbox still blocks writes to the user cache. These changes apply to new launches. The [30-assignment comparison](harness-worker-replay.md) ran with the earlier scratch fix, before this optimization.

| Version query, median of three interleaved pairs under load | Apple stub | Through the updated tool shell |
|---|---:|---:|
| Python 3.9.6 | 7,358 ms | 131 ms |
| Apple Git 2.50.1 | 5,390 ms | 54 ms |

These are shell probes on one busy Mac. They cannot establish an end-to-end speedup on a typical worker.

1. Unavailable, empty, failed or timed-out lookups retain the normal PATH behavior for that tool. Each lookup has a two-second limit. In the worst case the two attempts can add roughly four seconds to setup.
2. An invalid target cannot enable an alternative tool. Only absolute executable paths for the requested tool are eligible. No new directories become readable or writable.
3. The tests compare versions, run repository discovery and spawn a Python subprocess. Direct Clang failed to locate standard C++ headers, so compiler commands continue through Apple’s SDK selection.
4. The parent resolves the selected binaries in a clean environment. A child setting `DEVELOPER_DIR`, `TOOLCHAINS` or `SDKROOT` explicitly gets the native stub for compatibility. This can restore the slower behavior. Explicit absolute paths retain their usual semantics.
5. The launcher stores no cross-session resolution or success flag. A new launch can pick up an Xcode selection change.
6. Only the tool shell uses the wrappers. The launcher’s Git queries remain outside the sandbox. The independent reviewer flagged fallback delay and missing tests for overrides and timeouts. The fallback is intentional and both branches now have tests.
7. The old version probes produced two denied cache writes per invocation. Both updated commands returned matching versions and no cache errors. All 82 launcher tests passed.
8. Both paths were timed in real sandboxed Bash. A separate prototype measured 113 ms median for two lookups and writing both wrappers over eight setup runs during the benchmark.

## One automatic pytest revision

For a focused code repair, choose a trusted public pytest file that actually exercises the behavior. Point the launcher at a trusted interpreter with pytest installed outside the worker's writable checkout. Use a separate acceptance suite for final verification. The [revision study](harness-worker-revision.md) found that a single visible regression missed many incomplete repairs.

After the usual memory shortlist, this example uses low initial effort and explicitly requests high on the single revision. Use the real parent and honor repository effort preferences. Omit the effort flags to preserve the configured effort throughout.

```bash
~/.local/bin/delegate worker --parent codex --web offline --memory-mode hybrid \
  --task "$brief_file" --python "$venv/bin/python" --repair-check tests/test_parser.py \
  --effort low --repair-effort high
```

- The opt-in is for initial FreeHand workers only. The repository, provider, model, memory, sandbox, prompt and web policy stay the same. The second launch, if needed, uses a fresh client, the current tree and a telemetry link to the first run.
- The check runs before launch and after each attempt in a read-only project sandbox with scratch space. It uses pytest with automatic third-party plugin loading disabled and adds `src` and the current directory to the import path. Choose tests compatible with that environment. No overall deadline is imposed.
- Feedback names a failing test, an allowlisted exception type and the test's starting line when available. It omits raw output, parameter IDs and assertion values. Imported tests may receive a generic failure notice. Collection or fixture regressions after a valid baseline get one revision. A changed selected file, missing inventory, skips or an invalid baseline stop the workflow. The exit status is nonzero if the final check fails.
- The selected file is visible to the worker. Use a public file, never a hidden suite. The check is an operational convenience. Worker changes to other code, fixtures or configuration can affect the outcome. Review the final diff and run independent acceptance tests. The launcher reports public results without marking a task verified.
