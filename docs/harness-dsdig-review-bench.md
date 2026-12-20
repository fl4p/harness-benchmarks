# Pi vs FreeHand on real `dsdig` Codex delegations (reviews + workers)

17 December 2026 · [Review runner](../benchmarks/harness/dsdig_review_bench.py) · [Defect grader](../benchmarks/harness/dsdig_review_grade.py) · [Worker runner](../benchmarks/harness/dsdig_worker_bench.py) · [Worker tasks](../benchmarks/harness/dsdig_worker_tasks.py) · [Multi-file bug-fix runner](../benchmarks/harness/dsdig_multifile_bench.py) · [Multi-tool Pi adapter](../benchmarks/harness/pi_tools_runtime.py)

Raw CSVs:
- [Review n=3 graded CSV (63 trials)](harness-samples/dsdig-review-n3-graded.csv)
- [Review n=1 exploratory CSV incl. `freehand-investigate` (21 trials)](harness-samples/dsdig-review-bench.csv)
- [Review prompt A/B `pi-minimal` vs `pi-bounded` (42 trials)](harness-samples/dsdig-review-ab-bounded.csv)
- [Greenfield worker n=2 graded CSV (36 trials)](harness-samples/dsdig-worker-bench.csv)
- [Multi-file bug-fix worker n=2 graded CSV (20 trials)](harness-samples/dsdig-multifile-bench.csv)

## Executive summary

Across **161 live trials** (160 completed, 1 timeout, 100%-metered completed runs) on Fireworks `accounts/fireworks/models/deepseek-v4p1-flash-1214` (`high` effort, offline sandboxed Bash) drawn from the active `dsdig-chart-geometry` Codex rollout (`rollout-2026-11-28T10-40-57-01a221be-6cee-7b32-b54e-c4beaeb08aa7.jsonl`), **both existing defaults in [defaults.yaml](../skills/delegate/assets/defaults.yaml) (`reviewer: pi-minimal native`, `worker: freehand compact-both`) held up**:

1. **Reviews (63 trials: 7 tasks × 3 arms × 3 rounds) — keep `pi-minimal` (`native`).**
   - At `n=1`, `freehand-compact` looked 23% cheaper than `pi-minimal`, but across `n=3` the raw cost gap narrowed to **3.5%** ($0.6749 vs $0.6991).
   - Meanwhile, **`pi-minimal` achieved higher verified defect recall (54/72 = 75.0% micro, 78.3% macro vs 49/72 = 68.1% / 65.8%)**, **0 verified false positives** (vs 1 each on `freehand-compact` and `pi-tools`), **16% lower total wall time** (3,272 s vs 3,885 s), and the **lowest cost per verified defect (`$0.0129/TP` vs `$0.0138` and `$0.0141`)**.
   - Adding native file tools (`pi-tools`: `read,grep,find,ls,bash`) lowered median latency (88.8 s) and requests (464), but cost **+9.2% more USD ($0.7635)** and **+25% more input tokens (35.63M)** than `pi-minimal`, while still using `bash` for 92% of calls (682 `bash`, 59 `read`, 1 `find`).
2. **Review prompt A/B (`pi-minimal` vs `pi-bounded`, 42 trials) — do not append a bounded-reading rule to `pi-minimal`.**
   - Appending a 3-bullet read-batching/stopping rule (`--append-system-prompt`) trimmed `audit_support` slightly (-18% tools, -8% USD), but **backfired across the 7-task suite**: **+12.4% higher cost** ($0.6988 vs $0.6218), **+60% higher median latency** (144.8 s vs 90.4 s), **lower verified defect recall** (46/72 = 63.9% vs 50/72 = 69.4%), and **+22% worse cost per verified defect** ($0.0152/TP vs $0.0124/TP).
3. **Multi-file bug-fix workers inside the full 833-file `dsdig` repo (20 trials: 5 tasks × 2 arms × 2 rounds) — keep `freehand-compact-both` as the `worker` default.**
   - **`freehand-compact-both`** passed **10/10** with 0 timeouts ($0.0503 total, **$0.0050/pass**), while **`pi-minimal`** passed **9/10** with 1 timeout at 420 s on `atomic_queue_barrier` ($0.0541 across the 9 completed trials, **$0.0060/pass** excluding timeout spend).
   - Across the 9 matched completed pairs, `freehand-compact-both` used **21% fewer tools (63 vs 80, med 6.0 vs 9.0)**, **34% fewer input tokens (673k vs 1.02M)**, **14% fewer output tokens**, and **17% lower cost ($0.0448 vs $0.0541)**.
4. **Single-file greenfield module workers (36 trials: 6 tasks × 3 arms × 2 rounds) — `pi-minimal` wins on standalone single-file specs.**
   - Every arm passed **12/12** on public + held-out tests. **`pi-minimal`** ($0.0441, 42 tools, med 19.8 s) beat both **`pi-4tool`** (`read,bash,edit,write`: $0.0562, +27% USD, 64 tools) and **`freehand-compact-both`** ($0.0749, +70% USD, 60 tools, 2.21× input tokens).

---

## Part 1: Code-review benchmark (`n=3`, 63 trials)

### Setup

- **Tasks:** 7 real `dsdig` Codex review delegations:
  - 3 verbatim multi-turn reviews: `audit_support`, `paircheck`, `verdict`.
  - 4 uncapped versions of single-call reviews (`audit_roles`, `audit_fusion`, `audit_edge`, `audit_rank`) with the parent's artificial `"at most ONE Bash call"` / literal `cat ...` directive removed so each harness chooses its own inspection strategy.
- **Frozen snapshot:** 828 real `.py`, `.sh`, and `*_plan.json` files (6,885.3 KB, `sha256=ffe7a46d220a`, `dsdig-chart-geometry` `HEAD=056bcb776b`) in an isolated temporary Git repository. Excludes `.claude/`, `docs/`, prior `*.review`/`*.route` files, logs, models, images, and held-out labels/scores (`cases.json`, `MANIFEST.json`).
- **Arms:**
  - `pi-minimal`: `~/.local/bin/delegate --benchmark reviewer --harness pi-minimal` (Bash-only, native prompt).
  - `pi-tools`: native Pi (`--tools read,grep,find,ls,bash`) via the identical loopback Fireworks relay, offline `sandbox-exec`, and tariff pricing in [pi_tools_runtime.py](../benchmarks/harness/pi_tools_runtime.py).
  - `freehand-compact`: `~/.local/bin/delegate --benchmark reviewer --harness freehand --prompt compact`. (`delegate` restricts `compact-both` to `worker`.)
- **Defect & false-positive grading:** [dsdig_review_grade.py](../benchmarks/harness/dsdig_review_grade.py) grades every `answer.md` against 24 source-verified defects across the 7 tasks (72 possible across 3 rounds per arm) and 3 verified false-positive traps—most notably `rank_model.py:69` (`if w>correct or (u<severe and v<extra): continue`), where misreading `continue` produces a false claim that the selective gate is inverted. Every flagged false positive was verified by hand.

### Aggregate results (21 trials per arm)

| Arm | OK | Verified TP / 72 (Micro / Macro) | Verified FP | Tools (sum / med) | Reqs (sum / med) | Input (sum) | Uncached | Output (sum) | Sec (sum / med) | Est. USD (sum / med) | Est. USD / TP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pi-minimal` | 21/21 | **54 / 72 (75.0% / 78.3%)** | **0** | 749 / 30 | 470 / 22 | 28,510,524 | 1,759,160 | **591,615** | **3,272.1** / 121.6 | $0.6991 / $0.0253 | **$0.0129** |
| `pi-tools` | 21/21 | **54 / 72 (75.0% / 73.3%)** | 1 | 742 / 26 | **464 / 18** | 35,632,766 | 1,903,790 | 627,963 | 3,714.4 / **88.8** | $0.7635 / **$0.0216** | $0.0141 |
| `freehand-compact` | 21/21 | 49 / 72 (68.1% / 65.8%) | 1 | **605 / 23** | 506 / 22 | **26,979,688** | **1,424,568** | 640,841 | 3,885.1 / 119.6 | **$0.6749** / **$0.0216** | $0.0138 |

*Verified false positives (2 of 63 trials):* `r1 audit_rank` (`freehand-compact`) and `r3 audit_rank` (`pi-tools`) both misread `continue` on `rank_model.py:69` and falsely reported an inverted selective gate.

### Per-task means across 3 rounds

| Task | Arm | Mean tools | Mean reqs | Mean input | Mean uncached | Mean output | Mean sec | Mean USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `audit_support` | `pi-minimal` | 96.3 | **49.7** | 5,891,477 | 254,889 | 95,710 | **461.3** | $0.1126 |
| `audit_support` | `pi-tools` | 114.0 | 54.0 | 8,079,841 | 316,294 | 101,543 | 616.4 | $0.1317 |
| `audit_support` | `freehand-compact` | **85.0** | 52.0 | **4,981,717** | **209,525** | **87,737** | 525.0 | **$0.0984** |
| `paircheck` | `pi-minimal` | 4.0 | 5.0 | 26,525 | 14,368 | **11,494** | **64.2** | **$0.0091** |
| `paircheck` | `pi-tools` | 6.7 | 4.3 | 34,821 | 18,979 | 15,689 | 78.0 | $0.0123 |
| `paircheck` | `freehand-compact` | **3.3** | **3.3** | **11,713** | **8,337** | 39,738 | 196.1 | $0.0251 |
| `verdict` | `pi-minimal` | **1.7** | **2.7** | **9,621** | **7,165** | **5,041** | **42.7** | **$0.0041** |
| `verdict` | `pi-tools` | 4.7 | 3.7 | 27,051 | 15,140 | 9,301 | 49.8 | $0.0079 |
| `verdict` | `freehand-compact` | 2.3 | 3.0 | 12,121 | 7,966 | 8,172 | 44.9 | $0.0061 |
| `audit_roles` | `pi-minimal` | **32.0** | 22.3 | **669,442** | **65,636** | **17,754** | **112.5** | **$0.0223** |
| `audit_roles` | `pi-tools` | 32.7 | **19.7** | 841,822 | 75,473 | 18,268 | 123.6 | $0.0246 |
| `audit_roles` | `freehand-compact` | 32.3 | 33.3 | 1,265,036 | 70,702 | 26,788 | 191.5 | $0.0303 |
| `audit_fusion` | `pi-minimal` | 36.0 | 25.3 | 985,019 | 91,221 | 30,012 | 184.7 | $0.0344 |
| `audit_fusion` | `pi-tools` | 35.0 | 31.7 | 1,512,234 | 94,812 | 36,735 | 199.5 | $0.0405 |
| `audit_fusion` | `freehand-compact` | **24.7** | **23.3** | **715,977** | **52,353** | **14,904** | **94.2** | **$0.0188** |
| `audit_edge` | `pi-minimal` | 39.7 | 24.3 | 1,026,256 | 86,090 | **12,300** | **83.9** | $0.0231 |
| `audit_edge` | `pi-tools` | 32.3 | **22.3** | 937,249 | 66,805 | 13,762 | 89.8 | $0.0209 |
| `audit_edge` | `freehand-compact` | **27.7** | 27.7 | **884,766** | **58,080** | 15,683 | 114.9 | **$0.0206** |
| `audit_rank` | `pi-minimal` | 40.0 | 27.3 | 895,168 | 67,018 | 24,894 | 141.4 | $0.0275 |
| `audit_rank` | `pi-tools` | **22.0** | **19.0** | **444,571** | **47,094** | **14,023** | **81.0** | **$0.0167** |
| `audit_rank` | `freehand-compact` | 26.3 | 26.0 | 1,121,899 | 67,894 | 20,591 | 128.4 | $0.0257 |

*Note on `freehand-investigate` (tested in Round 1 only; see [dsdig-review-bench.csv](harness-samples/dsdig-review-bench.csv)):* `compact-investigate` is tuned for missing-evidence incident triage (like the fugu brown-out) and was dropped after Round 1 because it expanded to 221 tools / 9.57M input tokens / $0.2172 (including 104 tools / 6.53M input on `audit_support`), worse than `freehand-compact` ($0.1735 in Round 1).

---

## Part 2: Worker benchmark (`n=2`, 36 trials)

### Setup

- **Tasks:** 6 pure-stdlib standalone modules from the `dsdig` Codex rollout (`role_score`, `span_eval`, `risk_features`, `expand`, `regions`, `policy`), each initialized in a fresh isolated Git worktree with a failing starter stub and visible `test_public.py`.
- **Independent grading:** After each worker exits, ONLY the submitted module is copied into a fresh directory with the original `test_public.py` and held-out `test_hidden.py` (testing strict validation of bools, NaN/inf, overflow, duplicates, boundary tolerances, tie-breaks, and permutation invariance). Calibration verified all 6 starter stubs fail and all 6 reference solutions pass both suites.
- **Arms:**
  - `pi-minimal`: `delegate --benchmark worker --harness pi-minimal` (Bash-only).
  - `pi-4tool`: native Pi with `read,bash,edit,write` via [pi_tools_runtime.py](../benchmarks/harness/pi_tools_runtime.py).
  - `freehand-compact-both`: `delegate --benchmark worker --harness freehand --prompt compact-both` (current production `worker` default).

### Aggregate results (12 trials per arm)

| Arm | Pass (Pub+Hid) | Tools (sum / med) | Reqs (sum) | Input (sum) | Uncached | Output (sum) | Sec (sum / med) | Est. USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `pi-minimal` | **12/12** | **42 / 3.0** | **50** | **185,365** | **79,299** | **53,163** | **260.3 / 19.8** | **$0.0441** |
| `pi-4tool` | **12/12** | 64 / 5.5 | 64 | 319,910 | 107,560 | 65,709 | 393.4 / 30.8 | $0.0562 |
| `freehand-compact-both` | **12/12** | 60 / 4.5 | 69 | 410,419 | 130,029 | 90,923 | 455.5 / 35.7 | $0.0749 |

`pi-4tool` tool breakdown across 12 trials: `43 bash`, `14 read`, `6 write`, `1 edit`.

### Per-task means across 2 rounds

| Task | Arm | Pass | Mean tools | Mean reqs | Mean input | Mean output | Mean sec | Mean USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `role_score` | `pi-minimal` | 2/2 | **3.5** | **3.5** | **11,750** | **3,879** | **16.8** | **$0.0032** |
| `role_score` | `pi-4tool` | 2/2 | 5.5 | 6.0 | 27,197 | 5,228 | 30.8 | $0.0044 |
| `role_score` | `freehand-compact-both` | 2/2 | 5.0 | 6.0 | 40,697 | 9,100 | 44.6 | $0.0073 |
| `span_eval` | `pi-minimal` | 2/2 | **3.0** | **3.5** | **10,564** | **4,786** | **19.8** | **$0.0039** |
| `span_eval` | `pi-4tool` | 2/2 | 5.0 | 5.5 | 27,339 | 5,082 | 52.2 | $0.0044 |
| `span_eval` | `freehand-compact-both` | 2/2 | 3.5 | 4.5 | 21,159 | 6,088 | 29.9 | $0.0050 |
| `risk_features` | `pi-minimal` | 2/2 | **4.0** | **5.0** | **27,410** | **7,360** | **38.0** | **$0.0060** |
| `risk_features` | `pi-4tool` | 2/2 | 5.5 | **5.0** | 35,715 | 9,595 | 45.1 | $0.0078 |
| `risk_features` | `freehand-compact-both` | 2/2 | 6.5 | 6.0 | 57,411 | 15,278 | 64.7 | $0.0123 |
| `expand` | `pi-minimal` | 2/2 | **3.5** | **4.5** | **18,013** | **4,198** | **21.8** | **$0.0035** |
| `expand` | `pi-4tool` | 2/2 | 6.0 | 6.0 | 33,197 | 5,921 | 34.2 | $0.0051 |
| `expand` | `freehand-compact-both` | 2/2 | 6.5 | 7.5 | 44,220 | 7,079 | 39.1 | $0.0060 |
| `regions` | `pi-minimal` | 2/2 | **3.5** | **4.0** | **11,232** | 2,802 | **14.0** | $0.0025 |
| `regions` | `pi-4tool` | 2/2 | 4.5 | 4.5 | 15,640 | **2,561** | 14.7 | **$0.0024** |
| `regions` | `freehand-compact-both` | 2/2 | 5.0 | 6.0 | 24,015 | 4,342 | 25.1 | $0.0038 |
| `policy` | `pi-minimal` | 2/2 | **3.5** | **4.5** | **13,714** | **3,557** | **19.7** | **$0.0030** |
| `policy` | `pi-4tool` | 2/2 | 5.5 | 5.0 | 20,866 | 4,468 | **19.7** | $0.0040 |
| `policy` | `freehand-compact-both` | 2/2 | **3.5** | **4.5** | 17,708 | 3,573 | 24.3 | $0.0032 |

## Part 3: Multi-file `dsdig` bug-fix workers (`n=2`, 20 trials)

### Setup

- **Environment:** Every trial starts from a full clone of the 833-file frozen `dsdig-chart-geometry` Git snapshot (`sha256=21f185a0c2ca`) so workers navigate real cross-module dependencies across `src/datasheet_chart_digitizer/` and `out/`.
- **Tasks (5 multi-file bug fixes, all verified baseline-fail on unmodified snapshot):**
  1. `atomic_queue_barrier`: atomic exclusive `save()` in `out/registered-dec17/study.py` + 8-primary/4-repeat JSON-validating `wait_blocks()` in `out/registered-dec17/score_queue.sh` (from `audit_support` finding #3).
  2. `dash_folding_across_parsers`: route `charge_units.py`, `transfer_temperature_labels.py`, and `finder_caption_side.py` through `text_dashes.normalize_dashes`.
  3. `paired_and_namescore_contract`: reject whitespace-only IDs/strings and expose denominator totals across `out/trace-sign-dec16/paired.py` and `out/missing-hour-dec16/namescore.py`.
  4. `served_axis_guard_fail_closed`: reject duplicate ticks and fail closed on empty `checks` in `served_axis_guard.py` + add `NumericAxis.pixel()` inverse in `numeric_axis.py`.
  5. `sign_policies_strict_validation`: fix `threshold <= 0` and detection bounds in `signed_policy.py` + strict key validation and tuple `box` support in `expand.py`.

### Aggregate results (10 trials per arm; plus 9 matched completed pairs)

| Slice / Arm | Pass | Tools (sum / med) | Reqs | Input (sum) | Uncached | Output (sum) | Sec (sum / med) | Est. USD | USD / pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All 10 — `pi-minimal` | 9/10 *(1 timeout)* | 80 / 9.0 | 86 | 1,018,084 | 155,480 | 46,934 | 1,174.2 / 116.6 | $0.0541 *(9 metered)* | $0.0060+ |
| All 10 — `freehand-compact-both` | **10/10** | **76 / 6.5** | **80** | **769,401** | **140,471** | **45,610** | **1,274.8 / 114.8** | **$0.0503** *(all 10)* | **$0.0050** |
| Matched 9 — `pi-minimal` | 9/9 | 80 / 9.0 | 86 | 1,018,084 | 155,480 | 46,934 | 1,174.2 / 116.6 | $0.0541 | $0.0060 |
| Matched 9 — `freehand-compact-both` | 9/9 | **63 / 6.0** | **69** | **672,774** | **126,770** | **40,255** | **1,156.6 / 111.3** | **$0.0448** | **$0.0050** |

### Per-task means (completed trials)

| Task | Arm | Pass | Mean tools | Mean reqs | Mean input | Mean output | Mean sec | Mean USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `atomic_queue_barrier` | `pi-minimal` | 1/2 *(1 timeout)* | 23.0 | 24.0 | 403,751 | 15,455 | 270.5 | $0.0163 |
| `atomic_queue_barrier` | `freehand-compact-both` | **2/2** | **13.5** | **13.0** | **154,313** | **8,842** | **176.0** | **$0.0085** |
| `dash_folding_across_parsers` | `pi-minimal` | 2/2 | 8.5 | 9.5 | 96,433 | 4,930 | **102.8** | $0.0054 |
| `dash_folding_across_parsers` | `freehand-compact-both` | 2/2 | **5.5** | **5.5** | **49,500** | **3,354** | 120.2 | **$0.0042** |
| `paired_and_namescore_contract` | `pi-minimal` | 2/2 | 7.5 | 8.5 | 95,654 | 4,160 | 132.1 | $0.0057 |
| `paired_and_namescore_contract` | `freehand-compact-both` | 2/2 | **6.5** | **7.5** | **67,644** | **3,732** | **121.8** | **$0.0046** |
| `served_axis_guard_fail_closed` | `pi-minimal` | 2/2 | 10.0 | 9.5 | 98,517 | 4,689 | **115.0** | $0.0054 |
| `served_axis_guard_fail_closed` | `freehand-compact-both` | 2/2 | **8.5** | **9.0** | **84,464** | **4,322** | 126.4 | **$0.0049** |
| `sign_policies_strict_validation` | `pi-minimal` | 2/2 | **2.5** | **3.5** | **16,562** | **1,961** | 102.0 | **$0.0024** |
| `sign_policies_strict_validation` | `freehand-compact-both` | 2/2 | 4.0 | 5.0 | 28,780 | 2,554 | **93.0** | $0.0030 |

---

## Part 4: Review prompt A/B — `pi-minimal` vs `pi-bounded` (`n=3`, 42 trials)

Fresh interleaved A/B on the 7 `dsdig` reviews (`seed=20261219`, 21 trials per arm) testing whether appending a 3-bullet read-batching & stopping rule (`--append-system-prompt`) tames `audit_support`'s tool count without hurting recall.

| Arm | OK | Verified TP / 72 (Micro / Macro) | Verified FP | Tools (sum / med) | Reqs (sum / med) | Input (sum) | Uncached | Output (sum) | Sec (sum / med) | Est. USD | **$/TP** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pi-minimal` | 21/21 | **50 / 72 (69.4% / 68.1%)** | 1 *(r3 `audit_roles`)* | 686 / 30 | 479 / 24 | **25,924,093** | **1,510,609** | **536,650** | **3,122.4 / 90.4** | **$0.6218** | **$0.0124** |
| `pi-bounded` | 21/21 | 46 / 72 (63.9% / 62.5%) | **0** | **663** / 30 | **476 / 22** | 27,186,145 | 1,770,091 | 595,057 | 3,442.9 / 144.8 | $0.6988 | $0.0152 |

`pi-bounded` trimmed `audit_support` (78.7 vs 96.3 mean tools, $0.0904 vs $0.0979), but expanded on `audit_edge` (49.0 vs 27.3 tools, $0.0371 vs $0.0160) and `audit_roles` (26.0 vs 17.7 tools, $0.0263 vs $0.0142), hurting both overall cost (+12.4%) and defect recall (-5.5 pp).

---

## Takeaways & recommendations

1. **Keep both production defaults in [defaults.yaml](../skills/delegate/assets/defaults.yaml):**
   - `reviewer: pi-minimal` (`native`): highest verified defect recall (75% in Part 1, 69% in Part 4) and lowest cost per verified defect ($0.0124–$0.0129/TP). Do not append `pi-bounded`.
   - `worker: freehand` (`compact-both`): 10/10 pass rate, 0 timeouts, -21% tools, -34% input tokens, and -17% USD vs `pi-minimal` on real multi-file edits inside the 833-file `dsdig` repo.
2. **Don't enable Pi's extra file tools (`read`/`grep`/`write`/`edit`) for Fireworks DeepSeek 1214 delegations.** On both reviews and greenfield workers, adding built-in file tools increased total input tokens (+25% / +73%) and USD (+9% / +27%) without improving recall or pass rate.
3. **Workload split nuance:** For isolated, single-file greenfield specs with no repo navigation (`role_score`, `span_eval`, etc.), `pi-minimal` was 41% cheaper than `freehand-compact-both` ($0.0441 vs $0.0749). For multi-file edits inside a real repository, `freehand-compact-both`'s edit/check batching rules pay off clearly.

## Reproduce

```bash
# Offline unit, mock-provider, rubric, and calibration tests (10 tests)
python3 -B -m unittest discover -s benchmarks/harness -p 'test_dsdig_*_bench.py' -v

# Part 1: Live review benchmark (7 tasks x 3 arms x 3 rounds)
python3 -B benchmarks/harness/dsdig_review_bench.py --live --arms pi-minimal pi-tools freehand-compact --repeat 3 --jobs 6 --timeout 720 --seed 20261217

# Part 2: Live single-file greenfield worker benchmark (6 tasks x 3 arms x 2 rounds)
python3 -B benchmarks/harness/dsdig_worker_bench.py --live --repeat 2 --jobs 6 --timeout 300 --seed 20261218

# Part 3: Live multi-file dsdig bug-fix benchmark (5 tasks x 2 arms x 2 rounds)
python3 -B benchmarks/harness/dsdig_multifile_bench.py --live --repeat 2 --jobs 6 --timeout 420 --seed 20261220

# Part 4: Live review prompt A/B (7 tasks x 2 arms x 3 rounds)
python3 -B benchmarks/harness/dsdig_review_bench.py --live --arms pi-minimal pi-bounded --repeat 3 --jobs 6 --timeout 720 --seed 20261219

# Grade review answers against the source-verified defect rubric
python3 -B benchmarks/harness/dsdig_review_grade.py /path/to/run_dir --arms pi-minimal pi-bounded
```
