# Which FreeHand settings help coding workers?

16 December 2026 · [Harness tuning](harness-tuning.md) · [Installed profiles](../freehand/README.md) · [Reproduction](../benchmarks/harness/README.md#worker-tuning-and-independent-problems)

The [four-model comparison](harness-worker-models.md) adds GPT-6 Luna and GLM-5.3-Flash. This page preserves the original two-model study.

**For short, independently tested fixes, use Astra with brief answers and low effort.** On the 15 new problems this cut estimated cost by 11.8% and worker time by 13.3% per verified solution. For DeepSeek 1214 Ultrafast, keep the direct-read guidance and try batching. Leave status messages enabled on both. The global settings are unchanged.

The four batches total 1,305 scored attempts. All 495 attempts on the new problems passed. This limits what the study can tell us about the risk of losing accuracy on difficult production fixes. Neither recommendation reached the target of 15% savings on both outcomes.

![Worker cost and time changes with uncertainty intervals on the new tasks](harness-samples/tune-new.png)

## Results on new problems

Each row covers 15 tasks with three repetitions each. All rows scored 45/45.

| Model | Setting | Est. USD/solve | Worker s/solve | Median s | Calls | Output tokens |
|---|---|---:|---:|---:|---:|---:|
| Astra | Baseline | 0.05209 | 25.17 | 23.50 | 2.40 | 838 |
| Astra | Status off | 0.05245 | 25.49 | 23.20 | 2.47 | 869 |
| Astra | Batch tools | 0.05119 | 24.24 | 23.65 | 2.38 | 814 |
| Astra | Brief answer | 0.04910 | 22.98 | 21.89 | 2.36 | 764 |
| Astra | Low effort | 0.04802 | 23.38 | 21.66 | 2.40 | 754 |
| Astra | **Brief answer + low effort** | **0.04595** | **21.81** | 20.33 | 2.40 | 699 |
| DeepSeek | Baseline | 0.00963 | 7.11 | 6.28 | 3.51 | 4,404 |
| DeepSeek | Status off | 0.01114 | 11.07 | 7.57 | 3.84 | 5,221 |
| DeepSeek | **Batch tools** | **0.00924** | **6.72** | 6.32 | 3.22 | 4,237 |
| DeepSeek | Brief answer | 0.00992 | 7.35 | 5.72 | 3.71 | 4,539 |
| DeepSeek | Batch tools + status off | 0.00899 | 9.41 | 6.05 | 3.38 | 4,124 |

**Astra.** The combined setting cost less on 14 of 15 tasks and finished sooner on 14 of 15, using each task’s three-run totals. The unadjusted two-sided sign test gives p = 0.00098 for each. The 95% paired bootstrap intervals for savings were 8.3–14.5% for modeled cost and 6.6–18.9% for time. Mean output fell by 16.5% at unchanged call count. Reported reasoning fell from 26 to 10 tokens per attempt, which explains only part of the output reduction. The status-off setting had the highest cache share (60.2%) yet cost slightly more than baseline.

**DeepSeek.** Batching alone cost 4.0% less and used 5.6% less worker time. The 95% intervals ranged from 12.3% cheaper to 5.4% more expensive and from 13.1% faster to 3.3% slower. Batching cut mean tool calls from 3.51 to 3.22. The combined setting saved 6.7% in modeled cost but took 32.3% more worker time. Its median was slightly faster, illustrating why total worker time matters for a queue of fixes.

On `ledger-replay`, two workers with status off supplied extremely large decimal exponents in additional checks. Their tool calls each reached the 120-second shell timeout. Both recovered and passed. Removing that problem from every arm as a sensitivity check changes mean seconds to 6.75 baseline, 6.53 batching, 6.51 combined and 8.11 status off. Two events cannot establish that the status setting caused the timeouts.

[Astra data](harness-samples/tune-astra-new.csv) · [Astra manifest](harness-samples/tune-astra-new-manifest.json) · [DeepSeek data](harness-samples/tune-ultra-new.csv) · [DeepSeek manifest](harness-samples/tune-ultra-new-manifest.json)

## Dedicated worker setup

Use the [short-worker profile](../freehand/short-worker-prompts.json) as `worker-prompts.json` in a dedicated FreeHand home with the [local patches](../freehand/README.md) and its normal provider configuration. For an existing profile, merge only the model entries you intend to change. Select `--effort low` for Astra and `--effort max` for Ultrafast. The file selects guidance by exact model ID and leaves effort to the launcher. Start a fresh session. Retain independent grading and escalate problems that fail. These settings were evaluated with the 0.1.3 runner. Keep more demanding tasks on the existing settings until tested.

## What changed

Both models used the installed FreeHand 0.1.3 adapter and non-login Bash. Each model had its own baseline. On Astra 6.3 medium via the Codex backend, the baseline includes the [optional coding profile](../benchmarks/harness/astra-coding.md) that enabled [second-request cache reuse](harness-cache-audit.md#second-request-reuse). On DeepSeek V4.1 Flash 1214 Ultrafast at max effort through Fireworks, it includes the [short direct-read instruction](../freehand/worker-prompts.json). Each model kept its own baseline throughout. Compare settings within each model. These measurements do not establish the performance of a local GB10 deployment.

| Setting | Change from that model’s baseline |
|---|---|
| Status off | Omit the automatic token, cost, time and turn note after tool calls. Keep the framework prompt unchanged. |
| Batch tools | Aim for two Bash calls on simple work. Read related files together, then combine the edit and verification. Allow more calls when needed. |
| Brief answer | Skip progress updates and ask for one short sentence with the change and test outcome. Still report unresolved issues. |
| Low effort | Change Astra’s requested reasoning effort from medium to low. DeepSeek stayed at max. |

The [runner](../benchmarks/harness/tune.py) records the exact profile text and effort in each manifest. The original task instructions already asked for brief summaries. Astra’s base guidance already suggested combining reads and running tests alongside edits. The experiment measures the incremental effect of a stronger instruction.

### Short answers

The **Brief answer** setting adds this instruction to the worker prompt. It leaves FreeHand’s automatic status messages enabled.

> Skip progress updates. Unless asked for detail, finish with one short sentence naming the change and test outcome. State any unresolved issues.

At medium effort on the 15 new problems, Astra used 8.8% fewer output tokens, cost an estimated 5.7% less and took 8.7% less worker time per solve. Both the baseline and brief-answer setting passed 45/45 attempts. DeepSeek took longer and cost more with this instruction, so the [recommended profile](../freehand/short-worker-prompts.json) applies it only to Astra.

## Design and verification

- Each original setting ran on the same 30 [development tasks](harness-paired.md) three times. Within each repetition the runner shuffled all task and setting combinations. For each model I froze a pair of changes from development results before launching its evaluation on the 15 [new problems](../benchmarks/harness/tune_tasks.py). Every setting plus that pair ran three times per new problem. These are fresh sessions with identical starter files per task, an isolated work directory and no access to the hidden tests during generation.
- The [selection rule](../benchmarks/harness/tune_stats.py) prioritizes settings with at least the baseline pass count. Within that group it ranks by the product of relative modeled cost per solve and relative worker seconds per solve, giving equal weight to proportional changes. If either of the top two settings falls short on passes or on the product, the combination is exploratory. A high score on one outcome can mask a regression on the other, so the report shows both.
- The new tasks comprise five bug fixes, five features and five multi-file integrations. They include out-of-order event handling, nested rollback, UTF-16 offsets, concurrent change streams, route matching, byte ranges, session grouping, incremental builds, persistent JSON updates, stock reservations, ledger replay, schema migration, framed UTF-8, atomic renames and daily rollups across timezone changes. They have more interacting requirements than the original tasks. Pass rates indicate how well they separate workers. They are still small Python exercises.
- Each starter failed the hidden checks and its reference solution passed both test sets. The grader rejects missing files and changed public tests. It runs the public and hidden tests in separate fresh sandboxes. A unique completion marker and exit status check help detect a test that never finished. [Trace audit](../benchmarks/harness/tune_audit.py) checks the source hashes, worker setup, model, effort, prompt, status notes, request reconstruction and aggregate token totals before replaying each submission.
- Each worker second is elapsed launch-to-exit time including retries and local tools. Grading and trace auditing happen outside that interval. Cost and worker time per solve include failed attempts in the numerator. Calls and output are per attempt. Reasoning is included once in output. The [price model](harness-costs.md) applies published rates to reported token counts. These numbers do not estimate the marginal cost of a subscription.
- Uncertainty intervals resample paired tasks 5,000 times, preserving all three repetitions within each task. They are descriptive and unadjusted for comparisons. Repetitions on one problem do not count as three independent problems. A wide interval crossing zero leaves the direction uncertain. A perfect score on a small set cannot establish equivalent accuracy in production.

## Excluded setup attempts

An initial smoke check exposed that FreeHand ignores the user-level status setting. I stopped the initial 20-worker Astra batch and excluded it along with all smoke runs. The [isolated meter](../benchmarks/harness/tune_meter.py) now admits the setting in the worker process. It leaves the installed package unchanged. The audit rejected both original status-off smoke traces because the session setting was missing. With the corrected meter, both models’ status-off traces contained zero status notes. Independent inspection and regrading took about 0.11 seconds per smoke submission, outside worker time.

The first version of the metric reader also assumed every transmission had a usage object. The audit treats a successful response without usage as unverified. It retains the full elapsed time of completed workers with prior HTTP 429 or interrupted-stream retries. Failed transmissions without usage have unknown cost. The CSV identifies these attempts through `incomplete_usage`, `rejected_429` and `stream_errors`. Such rows use only the completed responses for token and cost estimates. No failed transmission is counted as a cache hit.

## Development results

Each row covers 90 attempts on 30 problems. The jobs used ten Astra slots and six DeepSeek slots. The two sets ran concurrently for part of the window.

| Model | Setting | Passed | Est. USD/solve | Worker s/solve | Median s | Calls | Output tokens |
|---|---|---:|---:|---:|---:|---:|---:|
| Astra | Baseline | 87 | 0.03668 | 17.83 | 16.48 | 2.73 | 480 |
| Astra | Status off | 88 | 0.03478 | 19.31 | 16.49 | 2.71 | 480 |
| Astra | Batch tools | 87 | 0.03584 | 17.74 | 15.87 | 2.41 | 466 |
| Astra | Brief answer | 87 | 0.03425 | 17.04 | 15.38 | 2.70 | 424 |
| Astra | Low effort | 87 | 0.03420 | 17.40 | 16.02 | 2.63 | 435 |
| DeepSeek | Baseline | 87 | 0.00473 | 3.96 | 3.25 | 3.20 | 1,879 |
| DeepSeek | Status off | 88 | 0.00462 | 4.16 | 2.98 | 3.17 | 1,834 |
| DeepSeek | Batch tools | 88 | 0.00445 | 3.67 | 3.01 | 2.98 | 1,700 |
| DeepSeek | Brief answer | 86 | 0.00495 | 3.95 | 3.18 | 3.22 | 1,870 |

**Astra.** Brief answers and low effort reduced modeled cost by 6.6% and 6.8%. They cost less on 29 and 30 of the 30 tasks respectively. They saved 4.4% and 2.4% of worker time per solve, but both timing intervals included zero. Batching cut calls by 11.8% with little time savings. Removing status notes cut mean uncached input from 1,866 to 1,683 tokens while worker time per solve rose by 8.3%. The selected pair was brief answers with low effort.

**DeepSeek.** Batching alone saved 6.0% of modeled cost and 7.5% of worker time per solve. The intervals include zero. It was the only change to improve both the combined score and pass count. The second-ranked setting, status off, cost less but took longer. Its combination with batching is exploratory.

All 14 Astra failures and 10 of 11 DeepSeek failures came from the same `domain-errors` task with an ambiguous non-string case. The remaining DeepSeek failure was `iso-week` with brief answers. The main table retains all failures. Three Astra submissions recovered after one failed stream each, in the baseline, brief and status-off arms. Their token totals exclude any unreported use during those interruptions.

[Astra data](harness-samples/tune-astra-original.csv) · [Astra manifest](harness-samples/tune-astra-original-manifest.json) · [DeepSeek data](harness-samples/tune-ultra-original.csv) · [DeepSeek manifest](harness-samples/tune-ultra-original-manifest.json)

## Fireworks attribution

All 585 main DeepSeek attempts used the shared account. I tagged every call with a unique project per batch, but the account rejected [project-level usage grouping](https://docs.fireworks.ai/accounts/exporting-usage-and-costs) as Enterprise-only. The provider also required an interactive OIDC sign-in to create a dedicated key. No new key was issued. I isolated measured tokens by benchmark request and checked each attempt against its own FreeHand session totals. Provider dollar attribution remains incomplete.

The [usage cost API](https://docs.fireworks.ai/api-reference/query-usage-costs) returned the following shared Ultrafast subtotals for whole-minute UTC windows on 16 December. Both were evaluated around 01:44 UTC with SELF scope, grouped by API key and model tier, and flagged INCOMPLETE. I excluded other models. The account totals include concurrent workers and can include setup calls.

| Sample | UTC window | Trace estimate | Shared rated USD | Unassigned difference |
|---|---|---:|---:|---:|
| Original | 01:25–01:30 | $1.635792 | $1.749218 | $0.113426 |
| New | 01:33–01:40 | $2.201414 | $2.251079 | $0.049665 |

The account token counts reproduce both rated amounts at the [Ultrafast rates](https://docs.fireworks.ai/serverless/pricing). Ordinary input, cached input and output were 1,744,215 / 11,137,560 / 674,404 and 1,784,722 / 7,208,624 / 1,018,496 respectively. The narrower original-run window of 01:25:35–01:29:35 gave $1.725680. A first read on the new batch ending at 01:39:01 was still changing as usage arrived. These windows are reconciliation checks only. The comparison uses the $3.837206 estimate for the actual benchmark traces.

## Audit checks

I compared the sandbox text against the expected policy and used a real profile from each batch for positive and negative probes. Workers could read their public test. Reads of the fixture source, run manifest, worker configuration and another trial's test were denied. Running the probe against an unmodified starter and independently grading the reference answers checks that the interpreter and tests actually work.

The auditor reads the underlying events on each execution. It caches no verdict. It checks the source and fixture fingerprints in the manifest, compares reconstructed requests with the wire trace and checks reported token sums against the final session event. Missing data or a failed check stops the export. For calibration I changed temporary copies of a valid smoke run. Removing a completed response's usage, setting its cached tokens to −1,000,000, changing the reported model and removing the sandbox events each caused rejection. The intact copy verified in 0.10 seconds. Adding the setting to the in-process user settings list changed the transmitted messages, which the first smoke runs demonstrate cannot be achieved by writing the config file alone.
