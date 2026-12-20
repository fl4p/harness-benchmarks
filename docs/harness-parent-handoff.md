# What does one fewer parent turn buy?

20 December 2026 · [90 measured runs](harness-samples/parent-handoff.csv) · [Frozen roster and fingerprints](harness-samples/parent-handoff-plan.json) · [Runner](../benchmarks/harness/handoff_trial.py) · [Historical replay](harness-parent-replay.md)

**When the assignment is already written and the allowed memory is known, reuse that brief.** On this suite automatic handoff cut estimated cost by 50.1% versus manual handoff and 49.2% versus solo. Solo finished sooner and consumed fewer total tokens. For Pi, solo took a median 3.09 seconds versus 11.65 seconds for automatic handoff at nearly identical cost.

## Thirty matched assignments

| Path | Passed before verification | Passed after | Parent decisions | Total tokens | API equivalent | Cost per pass | Median time |
|---|---:|---:|---:|---:|---:|---:|---:|
| Solo | 28 | 30 | 60 | 325,283 | $0.81282 | $0.02709 | 8.48 s |
| Manual handoff | 27 | 28 | 60 | 699,362 | $0.82772 | $0.02956 | 18.36 s |
| Automatic handoff | 30 | 30 | 30 | 480,093 | $0.41290 | $0.01376 | 13.86 s |

All 90 runs had complete meters. Costs use the [16 December rates](harness-costs.md) on observed fresh input, cache reads, short writes and output including reasoning. They include unsuccessful submissions. These are modeled costs. The native clients use different billing arrangements.

| Parent and ten assigned tasks each | Solo | Manual | Automatic | Automatic cheaper than solo |
|---|---:|---:|---:|---:|
| Codex Astra 6.3 | $0.55796 | $0.56226 | $0.28070 | 10/10 |
| Claude Opus 5.5 | $0.23703 | $0.23997 | $0.11419 | 10/10 |
| Pi DeepSeek 1214 Ultrafast | $0.01783 | $0.02548 | $0.01801 | 5/10 |

Automatic handoff was cheaper than manual on 30/30 assignments. Resampling whole assignments 10,000 times gave a 95% interval of 47.0–53.0% savings against manual and 46.5–51.5% against solo. Manual cost 1.8% more than solo with an interval spanning 3.2% cheaper to 7.9% dearer. These intervals describe variation among these tasks. Each path ran once per task. Provider variation and differences across projects remain unmeasured.

### Where the savings came from

The manual parent's preparation calls cost $0.40619, accounting for 98% of the $0.41481 difference. Verification cost $0.37378 manual and $0.36515 automatic. Workers cost $0.04775 in either path after rounding. Automatic selection chose 23 excerpts across 18 tasks. Manual selection chose 26 across 22. The experiment bundles note selection with dropping a model turn. It cannot isolate the value of the keyword selector itself.

Automatic handoff used 47.6% more tokens than solo. Its lower price depended on moving the first draft to a cheaper worker and on the parent needing no extra clarification. The solo first drafts alone cost $0.44992. The second parent call cost $0.36290. This benchmark requires a second decision on every solo assignment, even an obvious fix. A real parent that can implement and verify in one call may do better.

### What passed

The same public and hidden tests graded each candidate and final submission. The parent saw only the public status and proposed changes. Two solo drafts with extra prose before JSON were recovered by the second call. Manual handoff repaired two failed candidates. It missed a parser that caught ValueError but let TypeError escape on a null value. A separate valid patch received prose before its JSON approval. The strict parser rejected that response. Counting that patch as accepted raises manual to 29/30 and lowers its cost per pass to $0.02854. The headline retains the rejection.

All 30 automatic candidates already passed before verification. With only 30 small tasks and near-perfect results, these scores cannot establish equivalent quality on longer work, incident diagnosis or independent reviews. The five diagnosis cases produce a structured answer file. There are no live operations.

## Design and limitations

- The suite contains five each of small fixes, features, diagnoses, failing-test repairs, fault localization and refactors. Each task had three separate Git snapshots with identical tree and task-prefix hashes. The six possible arm orders each appeared five times. Each client covered ten distinct tasks. Client totals therefore reflect different task mixes.
- The common transcript consists of a controlled task and supplied starter files. This is a new benchmark using [the existing fixtures](../benchmarks/harness/paired.py). It does not resume 30 historical conversations. Native parent decisions run in isolated fresh processes, with the same task prefix supplied again at verification. Client boilerplate, paths and cache state may vary.
- Solo drafts the changed files directly. The manual parent writes a focus tip and chooses up to two reviewed notes in one call. The exact task is already attached. The automatic path forwards the same assignment directly using the opt-in [approved catalog](../skills/delegate/references/options.md#automatic-selection). The first parent call in that path is verification. All paths give the same parent model one independent acceptance or correction opportunity.
- The Codex supervisor launched all 60 workers via the installed benchmark route with offline FreeHand, Fireworks Standard 1214, high effort and compact-both. The native clients supplied the parent decisions. This controls the worker route across clients and does not exercise each client's shell or live Pi extension. Each launch returned one completion event with the exit status and receipt. There were no model polling calls or external notifications in either handoff path.
- Project notes in the disposable repositories were empty. Both worker paths had the same five pre-reviewed, generic project conventions. No raw personal memory was selected automatically. Catalog creation, fixture assembly, calibration and offline audit are outside timed trials. The cost of preparing a new catalog can easily outweigh a one-off saving. The worker instructions explicitly required the Python standard library. The measured native prompts relied on the grading environment for that constraint. I checked the submitted imports, and the runner now states the constraint in every parent prefix.
- Timing includes local memory lookup, launcher startup, test runs, verification and waiting. After one successful pilot, eight independent tasks ran concurrently with arms sequential within a task. Worker costs and parent charge estimates come from the individual meters. Parent decisions count process calls. The inputs include repeated context.

## Reproduce

From the repository root, recompute the statistics without contacting a model.

```bash
/bin/bash -eo pipefail <<'SH'
cd benchmarks/harness
python3 -B handoff_stats.py ../../docs/harness-samples/parent-handoff.csv
python3 -B -m unittest test_handoff_trial test_handoff_stats
SH
```

For a new paid run on the configured Mac, use a fresh private path and the same three native clients. Inspect the pilot output and worker receipt before the full run. The runner refuses to reuse an interrupted launch or proceed with an incomplete pilot. The live study directory contains generated solutions, local paths and run IDs. Only the anonymous CSV and plan belong in the repository.

```bash
/bin/bash -eo pipefail <<'SH'
cd benchmarks/harness
umask 077
study="$(mktemp -d)/study"
echo "$study"
python3 -B handoff_trial.py prepare "$study"
python3 -B handoff_trial.py pilot "$study"
SH
```

After inspection, run `/bin/bash -eo pipefail -c 'cd benchmarks/harness && python3 -B handoff_trial.py run "$1" --jobs 8 && python3 -B handoff_trial.py report "$1"' _ /absolute/path/to/study`. The current runner records the additional telemetry fingerprint and rejects a saved failed pilot. The frozen plan retains the measured introductory text and both versions of the fingerprints. No routing default changed.

## Guard review

1. **Missing evidence.** Absent meters exclude a complete task from matched pricing. All grades remain in the full-roster counts. Invalid and unverified outcomes cannot count as successes.
2. **Monotonicity.** Tests cover malformed responses, missing prices, unsupported providers, mismatched roots, oversized catalogs and combined excerpts over 1,000 tokens. The all-task sensitivity counts invalid outputs as nonpasses.
3. **Preconditions.** All 30 starters failed held-out checks and all reference solutions passed. I tested one decision on each native route and a full three-way pilot before the sweep.
4. **Source of truth.** Fixture, prefix, Git tree and runner hashes tie the comparison to its inputs. I checked all 60 benchmark receipts for route, prompt, completion, memory presence and recorded counts. The offline test reprices every parent phase and child from raw counters.
5. **Persistence.** A started file prevents accidental reuse of a partial attempt. The launcher uses the supplied catalog on each invocation. It does not persist approved content as a project memory.
6. **Provenance.** The catalog requires an explicit external path matching the worktree, provider and role. Its diagnostic contains selected indices. The caller is responsible for approving file contents. The compact result and ordinary hybrid telemetry remain available.
7. **Calibration.** Independent regrading of all initial and final submissions matched the recorded outcomes, including the failed parser and invalid approval. A pilot-resume test rejects a prior error row.
8. **Runtime.** Checking an approved five-note catalog averaged 0.21 ms over 1,000 selections. Regrading and reconciling all 90 runs took 3.94 seconds. The paired summary took 0.20 seconds. The improvement removes one preparation decision and retains the common final check.
