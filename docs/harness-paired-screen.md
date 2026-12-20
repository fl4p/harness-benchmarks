# Screening candidate repairs with tests, repository history and model reviews

18 December 2026 · [Scores](harness-samples/paired-screen.csv) · [Manifest](harness-samples/paired-screen.json) · [Prior test study](harness-repair-verification.md) · [Earlier review comparison](harness-ensemble.md)

**Keep Astra as the single reviewer when a static review is warranted. Keep the existing regression suite as the acceptance criterion.** Confirming DeepSeek flags with Astra cost more than Astra alone and missed 11 additional failing patches. Running a second reviewer on every patch almost doubled cost. Neither hybrid demonstrated enough value here to change routing.

## What each approach flagged

The sample contains 36 patches that failed hidden checks and 36 that passed. Each row describes a screening decision. Flagging a failing patch can happen for an unrelated reason. A passing patch can still have an untested defect.

| Approach | Failing patches flagged / 36 | Passing patches flagged / 36 | Failure issues flagged / 12 | Unknown | Estimated USD | Median seconds |
|---|---:|---:|---:|---:|---:|---:|
| Independent test from issue | 8 | 2 | 5 | 0 | 0.45 | 124 |
| Independent test with history | 6 | 2 | 3 | 0 | 0.47 | 143 |
| Astra medium | 23 | 15 | 9 | 0 | 4.07 | 18.8 |
| DeepSeek general review | 13 | 8 | 8 | 0 | 3.03 | 34.8 |
| DeepSeek adversarial review | 19 | 9 | 9 | 1 | 3.90 | 39.2 |
| Astra and adversarial DeepSeek | 27 | 18 | 11 | 0 | 7.97 | 39.2 |
| DeepSeek first, Astra confirms | 12 | 8 | 7 | 0 | 4.33 | 38.2 |

The parallel policy flags on either rejection and clears only if both clear. The sequential policy accepts DeepSeek CLEAR and asks Astra for a final decision otherwise. It escalated 21 of 72 cases. Both policies replay the independent decisions, so their costs overlap the individual rows. Parallel time uses the slower session and sequential time sums both. One adversarial review was inconclusive on a failing patch.

The 216 static reviews and 72 completed test writers cost an estimated $11.92 in model usage, plus $0.0125 for one interrupted assignment. Test generation cost is shared across candidates for the same issue. Test times include the writer and first base and candidate executions. They exclude checkout preparation, repeated diagnostic runs, history retrieval and reference evaluation. Host load varied substantially. These timings do not estimate operational throughput.

## What the tests established

Both groups produced 36 scripts. All failed on the original code. **Seven scripts in each group also failed on the upstream fix.** The decisions above use only original and candidate outcomes. Upstream results serve as a separate diagnostic.

| Diagnostic | Issue alone | With history |
|---|---:|---:|
| Scripts passing the upstream fix | 29/36 | 29/36 |
| Failing patches flagged by those scripts | 1/17 | 2/20 |
| Passing patches flagged by those scripts | 1/33 | 0/32 |
| Failing patches flagged on the 28 issues where both scripts passed upstream | 1/17 | 2/17 |

All three flags on failing patches that also distinguished the upstream fix came from **Django 13837**. Both scripts caught an autoreloader invoking `-m pkg.__main__` instead of `-m pkg`. The history group also tried a missing `__file__` attribute and caught another repair. Earlier Django commit `8454f6dea4` explicitly discussed missing `__file__` in the autoreloader. The observation is consistent with helpful retrieval. One stochastic pair cannot establish the cause.

Two examples explain why repeating a red test is insufficient. On Django 12325 both scripts demanded an exception for an ordinary parent relationship that the upstream test explicitly allowed. On pytest 5840 both relied on an internal `normcase` helper absent in the upstream fix. These scripts can reject a correct implementation. On Django 13837 the issue-only script also found a possible untested regression on a passing patch involving directory execution. That deserves separate investigation.

## Did the reviews explain the failures?

I compared the 55 static flags on failing patches with the names of the failed regressions and their historical test diffs. Reviewers saw anonymized claims without model labels. I checked the proposed matches and the incremental findings. Only four reports across three patches described the specific tested behavior under a strict reading. This subjective audit measures overlap with the designated tests. It cannot establish the validity of unrelated concerns.

- On Sphinx 8548 Astra and general DeepSeek both described documented instance attributes disappearing under inherited-member filtering on patch `eccd79ff`.
- On Django 13837 adversarial DeepSeek identified the package-name error on `296bf899` as a secondary finding.
- On SymPy 17630 general DeepSeek mentioned adding two zero matrices yielding scalar zero on `a1d7f9a6`. That part matches the test. Its separate import claim is questionable.

**The four additional failing patches flagged by parallel review came from two Django issues.** Three concerns involved abstract field shadowing on 12325. The failing tests covered implicit parent links and reverse clashes. The fourth involved custom manager ordering on 11400. The failing tests called the choices API directly. None of the four reports established the specific hidden failure. The parallel policy also flagged three additional passing patches.

## Design and limitations

I selected distinct completed, test-untouched patches from [432 archived trials](harness-four.md) and verified the bytes against the corresponding SHA-256 values. A seeded shuffle followed by round-robin sampling within each outcome class gave 72 different patches across Django, pytest, Sphinx and SymPy. The 36 failures represent 12 issues and the controls represent 31. The 36 issues overlap prior harness studies. The review sessions and generated tests are fresh. This deliberately balanced sample cannot estimate production prevalence, precision or expected savings. Repeated patches per issue make small differences especially uncertain.

DeepSeek 1214 Standard low in FreeHand generated each script using an offline checkout of the original source with the issue text and no candidate. The history treatment adds up to three bugfix messages reachable from the base revision, ranked by token overlap, and an instruction to derive an applicable boundary rule. This combines retrieval and prompting. It does not isolate a causal effect of either. There were three examples on 35 issues and no context on Django 11999. Empty retrieval can mean no matches or a failed lookup. The cutoff is the source revision, which may postdate issue filing.

Static FreeHand reviewers saw the issue, diff and changed files before modification. They had no runtime or full repository. Astra used medium effort and DeepSeek 1214 Ultrafast used max. Nine DeepSeek sessions exceeded the requested 12 inspection calls. Astra stayed within that budget. No model received hidden tests, grades or another verdict. Operational policies were fixed before scoring. The upstream replay ran alongside the candidate checks, but its result does not enter the decision function.

## Reproduce the analysis

From the repository root, recompute the table with no provider calls.

```bash
/bin/bash -c 'python3 -B benchmarks/harness/paired_report.py docs/harness-samples/paired-screen.csv'
```

A fresh experiment requires the original private four-harness patch archive, the [historical environment](harness-historical-repairs.md), the existing FreeHand setup, Astra access and FIREWORKS_API_KEY. The live steps incur charges. Use an empty private directory under the home directory to keep the read-only reviewer sandbox isolated.

```bash
/bin/bash -eo pipefail <<'BASH'
umask 077
source_run=$(cd "${FOUR_RUN:?Set FOUR_RUN to the archive containing rounds 1 to 3}" && pwd)
root=$(mktemp -d "$HOME/Library/Caches/paired-review-XXXXXXXX")
echo "$root"
cd benchmarks/harness
python3 -B paired_cases.py "$root" "$source_run"
python3 -B paired_design.py "$root" plain --live
python3 -B paired_design.py "$root" history --live
python3 -B paired_review.py "$root" --live
python3 -B paired_replay.py "$root" "$source_run"
python3 -B paired_report.py "$root/results.csv" --export "$root"
BASH
```

The direct replay command uses fresh checkouts. For this run I used [temporary clean images](../benchmarks/harness/paired_snapshot.py) to reduce repeated checkout work after early direct runs timed out under shared load. Each execution still used a fresh offline guest. Direct reruns supplied Django 12155 and 16032 after the snapshot lacked a resolvable Git revision and Django 13837 after a cleanup timeout. A test writer on Django 12155 was repeated after a separate cleanup timeout. The published rows record the selected replay source. No failed attempt counted as a clear decision.

## Verification notes

I checked all 216 review traces, the model routes and the 72 completed writers' usage and script, prompt, answer and worker hashes. Every writer left tracked source unchanged. The final 288 original, candidate and upstream comparisons each agreed across two executions. I verified the unique patch identities and compared a fresh export byte for byte with the first table. The manifest fingerprints the exported data, final analysis sources, prompts and fixtures. Raw answers and runnable patches stay local.

The summary rejects missing, empty and duplicate assignment matrices. It preserves unknown decisions and never infers success from missing evidence. I tested each of those three malformed inputs against the same entry point. Median summary time was 3.2 ms across 20 in-process runs. These checks cover the table structure only. Correctness still depends on the source traces, the upstream diagnostics and the underlying hidden checks.
