# Five harnesses on 500 historical repairs

21 December 2026. Fireworks DeepSeek V4.1 Flash 1214 Ultrafast only, high effort, 900 s per attempt. Compare Bash-only Pi, clean Pi with default tools, compact-both FreeHand, DeepSeek Harness and OpenHands SDK on the same offline source tasks. Use three shuffled, interleaved rounds per issue. Report previously exercised and new issues separately, including repository counts. Choose issues using eligibility and offline controls before model outcomes. No retry for a wrong answer or deadline. Retain all infrastructure failures and their costs separately. Charge known usage of failed scored attempts. Flag missing prices. Show solve rates and cost per solve with paired issue bootstrap intervals. The primary comparison is Bash-only Pi versus FreeHand, with the others reported separately. Prior prices of $0.375 fresh input, $0.0075 cached input and $1.50 output per million are estimates.

## Guard review

1. Missing inputs, failed controls, incomplete plans or unverified model calls cannot establish success. Keep infrastructure failures distinct from graded failures.
2. Reject a wrong route even on the last request. Missing usage never earns a zero bill or complete price.
3. Exercise live tool use in disposable offline containers before scoring. Verify checkout, empty extraction and base/reference outcomes.
4. Bind the roster, plan, adapters, prompts and grading inputs to the run. Compare requested model to the sole permitted router before dispatch. The returned model may name its underlying Flash 1214 model.
5. Keep incomplete attempts separate. Reuse only results for the same frozen inputs and identity.
6. Retain attempts, per-call usage where available, errors and grade evidence. Record any retry and label partial results.
7. Test a wrong model, missing data and invalid controls before launch. Time local checks separately from paid calls.
8. Reject mismatches at the source. Never relabel a Standard request as Ultrafast or accept a missing grade.

## Rollout and measurement

The first five issues are pinned in schedule500.py and form the first 25 scored attempts. No worker outcome is an input to selection. Require 250 previously exercised cases and 250 without prior worker results in the local ledgers. Recheck source, reference repair and clean checkout on every selected issue. Prefer non-Django cases in the fresh pool to improve repository coverage. Exclude duplicate base commits and patches. If either cohort falls short, expand the source pool before completing the roster.

The initial smoke checks passed on all five harnesses. The API reported DeepSeek V4.1 Flash 1214 for the Ultrafast router. The clean Pi adapter used its built-in read, Bash, edit and write tools. All 16 donor environments loaded Pi 1.10.0, Python 3.12.16 and tmux from read-only volumes. A wrong requested model, unpriced usage and changed calibration identity all failed their respective offline tests. On the first run, route verification took about 1 microsecond per call and reading and validating a positive control took 0.27 milliseconds per issue.

## Extended candidate pool

The initial fresh queue contained 479 Django issues out of 487. Before selecting the remaining 495 issues, screen additional SWE-bench candidates from the other repositories using the same offline controls. This changes only the candidate list. Keep the 25 scored attempts, their inputs and the initial manifest intact. Prefer all eligible fresh non-Django cases in the predefined order. Report the resulting imbalance.

Staging review follows the eight points above. Missing manifests, partial attempts or unreadable controls stop staging. Require a strict append of previously unseen IDs, preserving every old row in order, even when only one old field changed. Recompute the original hashes and verify the actual scored block before staging. Bind the extension to its own input digest and keep the original manifest and a record of the transition. A failed stage cannot launch. Record the version change explicitly. Exercise an altered old row and time the validation. The screening extension addresses the small number of new repositories directly.

The extension added 391 candidates including 325 outside Django. An altered prior row was rejected and checking the append took 0.12 ms. Staging and rechecking the first block took 0.44 s. The four offline tests passed again after staging. An artificial 500-issue sample exercised the paired intervals in 0.87 s. The report rejected a missing row and withheld the cost interval on incomplete metering.

## Local run on 21 December 2026

The first five issues produced 17 passes across 25 attempts. The worker calls used the Fireworks Ultrafast router for all five arms. All 399 requests were metered. The estimated $1.0103 excludes smoke tests. These five issues are part of round one and are too few to rank the harnesses.

The local study runs under the ultra500 tmux server. The study session waits for the offline controls, validates the manifest, runs up to eight workers and computes the final report. The reserve session screens extra candidates. The queues session checks for remaining controls after the primary calibration processes exit.

Run the following read-only commands for progress.

```bash
/bin/bash -euo pipefail <<'SH'
r=/private/tmp/ultra500-1221
cd "$r/snapshot/benchmarks/harness/ultra500"
tail -n 4 "$r/expanded/controller.log"
if [[ -f "$r/expanded/full.log" ]]; then tail -n 4 "$r/expanded/full.log"; fi
python3 -B stage/extend.py monitor500
python3 -B stage/extend.py report500
SH
```

During screening the progress script uses the 25-attempt manifest. A full schedule has 7,500 attempts. The report counts completed, graded attempts and excludes smoke calls, pending work and any interruptions. A failed trial stops the launcher for inspection. Keep interrupted work and cost records separately. A HOLD file in the run root stops new scored attempts at the next scheduling check. Do not start a second controller while one is running.

The original manifest stays in `/private/tmp/ultra500-1221/first.json`. The expanded directory holds the transition record, the extended first-block manifest, and eventually the roster, full manifest, results.csv and report.json. The run root is temporary local storage. Keep raw logs private. Archive validated results before cleanup.

## Screening extension and launch recovery

At 01:57 CET selection stopped with 245 eligible fresh issues. Of the 251 fresh issues that passed controls, six were outside the study scope. An additional queue check failed to import rules_wide after the original extras process had already finished all 414 controls. The control directory contained all 1,534 records.

The supplemental screening includes 73 issues with large preservation suites and 72 more candidates, including cases previously excluded because of overlap with *failed* controls. The same 150-second offline checks, exclusions and uniqueness rules apply. Both queues were reproduced exactly from the local data. Appending them took 0.62 s including checking all 25 scored attempts. The original, expanded and study manifests remain separate.

A newer PGX configuration was incompatible with the frozen launcher. The study now uses a process-specific home with links to the existing Fireworks registry, runtime and container settings. No global settings changed. Live smoke tests passed for both Pi-minimal and FreeHand on the same Fireworks Ultrafast route. All four offline tests passed after staging.

For the active study replace `expanded/` with `study/` and `stage/extend.py` with `stage/complete.py` in the progress commands above. The startup script is `study-home.sh` under the temporary run root.

## Vanilla Pi baseline

Vanilla Pi (`pi-stock`) runs Pi 1.10.0 in a clean agent directory with its built-in read, Bash, edit and write tools. Bash-only Pi (`pi-minimal`) runs as a separate arm. Both use the same issue brief, high effort, offline workspace, grading and 900-second limit. Each is scheduled for 1,500 attempts. The five first-block stock traces all advertised exactly those four tools.

The report includes a secondary comparison with vanilla Pi for each arm. Differences are the arm's pass rate and estimated dollars per solve minus vanilla Pi's corresponding values. The 95% intervals resample paired issues with all three attempts kept together. The original comparison with Bash-only Pi remains in the report. An artificial 500-issue example verified the signs and cost denominators in 0.85 s. Missing vanilla Pi metering suppressed the relative cost result.
