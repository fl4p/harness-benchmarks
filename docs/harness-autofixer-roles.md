# Autofixer agent roles and next experiment

16 December 2026 · [Review benchmark](harness-autofixer-review.md) · [Attempt data](harness-samples/autofixer-review.csv)

## Current roles

The JNB Autofixer implements five model roles in `apps/autofix/`. These are responsibilities in the workflow. A single incident can involve several independent review sessions.

| Role | When it runs | Decision or output |
|---|---|---|
| Health checker | Daily, when automated triage flags suspicious behavior | Investigates silent failures such as a persistent position gap and can open an incident. |
| Fixer | On an assigned incident or after failed verification or review | Diagnoses the cause, writes the patch and regression tests, and supplies a verification probe. Up to three rounds are available. |
| Pre-deployment reviewer | After the orchestrator verifies the candidate | Reviews the patch and evidence. Separate passes cover tests, permissions and order handling where applicable. Missing verdicts block deployment. |
| Trading watcher | After deployment and restart | Checks live behavior. Can trigger rollback, flag an unrelated problem or request more observation. |
| Post-deployment reviewer | Normally 24 hours after deployment | Checks for recurrence and regressions, then recommends keeping the fix, following up or reverting. |

The watchdog detects recurring crashes and schedules work. The orchestrator enforces scope, independently runs probes and tests, checks the exact revision, deploys and handles rollback. The broker limits access to live systems. These components run deterministic code. The manual judge command lets an operator resolve an inconclusive post-deployment review.

## Proposed roles

| Role | Responsibility | When to try it |
|---|---|---|
| **Independent test designer** | Derive acceptance criteria and private regression cases from incident evidence and trusted pre-fix code before seeing a candidate. | First experiment. |
| Investigator | Reproduce the failure, trace the causal path and identify evidence that distinguishes competing explanations. | When diagnosis dominates repair time or fixes repeatedly address only symptoms. |
| Historian | Retrieve relevant incidents, prior decisions and domain rules with source revisions and dates. Flag conflicts and obsolete guidance. | When the project memory index alone leaves important context undiscovered. |

## Why start with test design?

On eight faulty patches from two incidents, FreeHand rejected one with project memory alone and all eight with explicit trading rules and worked examples after two format retries. Both reference fixes received approval, one after a timeout. HTX needed inventory accounting in transmitted whole contracts. GRVT needed the permitted tolerance near the minimum order size and limits on crossing zero.

The examples were written after examining the misses. The open question is whether an agent can derive equally useful criteria before seeing a patch. Pi wrote the patches and FreeHand reviewed them, so this experiment cannot rank the two harnesses for review.

## Next experiment

1. Select new historical incidents with faulty candidates and independently verified reference fixes. Freeze the evidence available before each fix.
2. Give the designer the incident, pre-fix code, relevant callers and historical documentation. Withhold later commits, candidate patches and grading results.
3. Ask for source-backed rules, public examples, private executable checks and explicit uncertainties. Validate the checks against the original failure and reference fix. Record inconclusive checks separately.
4. Give the same blinded candidates to reviewers with and without the public criteria. Keep private checks outside the reviewer workspace. Match model, effort, tools and timeout. Vary only the review brief.
5. Count detected defects, missed defects, rejected good fixes, malformed verdicts and timeouts separately. Include design time, retries and token usage. Keep existing deployment checks in force.

This is an offline experiment proposal. No new role or production change has been enabled.
