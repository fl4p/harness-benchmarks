# Pi vs FreeHand on SWE-bench Verified (native ARM64 slice)

17 December 2026 · [Runner](../benchmarks/harness/swebench_bench.py) · [In-container runtime](../benchmarks/harness/swebench_container_runtime.py) · [Unit tests](../benchmarks/harness/test_swebench_bench.py) · [Multi-tool Pi adapter](../benchmarks/harness/pi_tools_runtime.py)

Raw CSVs:
- [In-container `highctx5` compaction A/B n=2 CSV (20 trials, 900 s timeout)](harness-samples/swebench-highctx5-compaction-ab-n2.csv)
- [In-container `clean8` n=2 CSV (32 trials, 900 s timeout)](harness-samples/swebench-clean8-container-n2.csv)
- [Host-side `starter6` n=3 CSV (54 trials, 900 s timeout)](harness-samples/swebench-starter6-n3.csv)
- [Host-side `starter6` n=1 exploratory pilot CSV (18 trials, 600 s timeout)](harness-samples/swebench-starter6.csv)

## Executive summary

Across **106 scored trials** (plus an 18-trial pilot) on Fireworks `accounts/fireworks/models/deepseek-v4p1-flash-1214` (`high` effort, offline execution, 900 s timeout, graded inside fresh `--network=none` official ARM64 Podman containers checking 100% of `FAIL_TO_PASS` and `PASS_TO_PASS`), **Pi vs FreeHand stayed close overall and depended on whether workers could run tests inside the container**:

1. **In-container `clean8` (`--in-container`, 32 trials: 8 tasks × 2 arms × 2 rounds, 32/32 completed, 0 timeouts, 100% metered) — `freehand-compact-both` led on resolve rate and $/pass, `pi-minimal` stayed cheaper per draft and faster:**
   - **`freehand-compact-both`** resolved **7/16 (43.8%)** at **$0.0922/pass** ($0.6456 total, 691 tools / med 45.5, 608 reqs, med 182.8 s).
   - **`pi-minimal`** resolved **5/16 (31.3%)** at **$0.1122/pass** ($0.5611 total, -13% spend per draft, 706 tools / med 47.5, 531 reqs, med **146.0 s**).
   - The pass gap came from the 3 newly added tasks (`pytest-dev__pytest-10356` 2/2 vs 0/2; `django__django-11885` 2/2 vs 1/2), whereas on the 5 tasks shared with the host-side run `pi-minimal` led 4/10 vs 3/10 ($0.4045 vs $0.4751).
   - Giving workers real in-container test execution cut median wall time more than **2×** (`357–398 s` host-side → `146–183 s` in-container) and eliminated timeouts (**0/32** vs **9/54** host-side).
2. **Host-side `starter6` (no in-container tests during solve, 54 trials: 6 tasks × 3 arms × 3 rounds) — `pi-minimal` led on resolve rate, cost, and speed on completed pairs:**
   - **Overall (`n=18`/arm):** `pi-minimal` resolved **9/18 (50.0%)** vs `freehand-compact-both` **7/18 (38.9%)** and `pi-4tool` **6/18 (33.3%)**.
   - **Matched 12 `(task, round)` triples where all 3 arms completed (100% fully metered):** `pi-minimal` resolved **8/12** at **$0.4496** (**$0.0562/pass**, 633 tools, 441 reqs, 25.08M input, 341k output, 4,242 s total), beating both **`freehand-compact-both`** (**7/12**, $0.5523, **$0.0789/pass**, +23% USD, +21% requests, +29% output) and **`pi-4tool`** (**5/12**, $0.5196, **$0.1039/pass**, +16% USD).
3. **Adding native file tools (`pi-4tool`: `read,bash,edit,write`) hurt rather than helped.** DeepSeek still routed **96.3%** of all tool calls through `bash` (`1,084 bash`, `21 read`, `21 edit`, `0 write` across 1,126 calls), while paying extra input tokens, output tokens, and lower resolve rate (6/18 vs 9/18) — matching the earlier `dsdig` review and standalone worker findings in [harness-dsdig-review-bench.md](harness-dsdig-review-bench.md).
4. **In-container `highctx5` rolling-compaction A/B (20 trials: 5 highest-context `clean8` tasks × 2 arms × 2 rounds, 20/20 completed & metered) — zero accuracy loss on 21-file patches and −34.8% input on compacting runs:**
   - Comparing `freehand-compact-both` (no compaction) vs `freehand-compact-rolling` (96k rolling compaction, current `delegate` default): exact pass tie **2/10 vs 2/10** (both arms passed **2/2** on the 21-file `sympy__sympy-13091` patch and hit identical `FAIL_TO_PASS` scores on every single pair).
   - Rolling compaction fired on all 4 trials of the two `>100k` tasks (`django__django-16263` r1/r2 and `sympy__sympy-13091` r1/r2), capping peak prompt size at **87k–96k** (vs **110k–150k** without compaction), cutting input tokens by **−34.8%** (`11.69M` vs `17.93M`; `−53%` on `r2 sympy-13091`: `3.23M` vs `6.89M`), preserving **93.9% KV cache** (vs `96.4%`), and finishing slightly cheaper (`$0.2767` vs `$0.2805`, `−1.4%`).
   - Across all 10 pairs, `freehand-compact-rolling` cut total input `−24.3%` (`20.92M` vs `27.64M`), requests (`467` vs `487`), output (`402k` vs `421k`), and median wall time (`315.8 s` vs `320.9 s`); its higher raw sum USD (`$0.5536` vs `$0.4972`) came solely from a non-compacting (`comp=0`, peak `69.5k`) Fireworks KV-cache eviction streak on `r2 sympy__sympy-16597` (`req 23–29` all `0%` cache = `$0.068` uncached jitter; excluding that pair, `rolling` was `$0.4587` vs `$0.4686`).
5. **Bottom line for production defaults:** Keep the current split defaults (`worker: freehand compact-both` with 96k rolling compaction, `reviewer: pi-minimal native`). When workers actually run a repo's test suite during editing (in-container SWE-bench and `dsdig` multi-file fixes), `freehand-compact-both` matched or beat `pi-minimal` on verified passes and cost per pass; rolling compaction keeps multi-file repo accuracy intact while capping context under 97k; `pi-minimal` remains faster, batches more calls per request (`1.33–1.48` vs `1.14–1.30`), and wins on read-heavy reviews and standalone specs.

---

## Part 1: In-container `clean8` (`n=2`, 32 trials)

Workers executed Bash directly inside per-trial `--network=none` official ARM64 Podman containers at `/testbed` (with `.git` squashed to a single `base` commit and the `testbed` Python 3.9 environment active on `PATH`). `clean8` drops `pylint-dev__pylint-4551` (undocumented internal symbol coupling) and adds `django__django-11885`, `sympy__sympy-16597`, and `pytest-dev__pytest-10356` (all 8 calibrated base-FAIL / gold-PASS).

### Aggregate (16 trials per arm, 100% completed and metered, 0 timeouts)

| Arm | Pass | Completed | P2P reg. | Tools (sum / med) | Reqs (tools/req) | Input (sum) | Uncached | Output (sum) | Sum s (med) | Est. USD | USD / Pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `freehand-compact-both` | **7/16** | 16/16 | 1 | **691** / **45.5** | 608 (1.14) | 30,948,940 | 1,504,566 | 552,709 | 3,152.1 (182.8) | $0.6456 | **$0.0922** |
| `pi-minimal` | 5/16 | 16/16 | 1 | 706 / 47.5 | **531** (**1.33**) | **25,784,796** | **1,362,084** | **472,482** | **3,009.7** (**146.0**) | **$0.5611** | $0.1122 |

Per-round passes: Round 1 (`pi-minimal` 3/8, `freehand` 3/8), Round 2 (`pi-minimal` 2/8, `freehand` 4/8).

### Per-task breakdown (2 rounds)

| Task | `pi-minimal` | `freehand-compact-both` |
|---|---|---|
| `pytest-dev__pytest-10356` (`1-4h`, 36L) | 0/2 `[F, F]` (21.5 tools, 83.5 s, $0.0173) | **2/2** `[P, P]` (**11.5 tools**, **33.4 s**, **$0.0060**) |
| `django__django-11885` (`1-4h`, 127L) | 1/2 `[P, F(1/1, p2p 41/43)]` ($0.0262) | **2/2** `[P, P]` ($0.0436) |
| `pytest-dev__pytest-5787` (`1-4h`, 204L) | **2/2** `[P, P]` (18.5 tools, 52.6 s, $0.0138) | **2/2** `[P, P]` (**13.0 tools**, **49.3 s**, **$0.0131**) |
| `sympy__sympy-13091` (21 files) | **2/2** `[P, P]` (57.0 tools, **167.6 s**, **$0.0444**) | 1/2 `[F(2/2, p2p 88/89), P]` (57.0 tools, 221.6 s, $0.0508) |
| `django__django-16263` (`1-4h`, 4 files) | 0/2 `[F(2/3), F(2/3)]` ($0.0630) | 0/2 `[F(2/3), F(2/3)]` ($0.0783) |
| `sphinx-doc__sphinx-9461` (`1-4h`, 3 files) | 0/2 `[F(2/3), F(2/3)]` ($0.0401) | 0/2 `[F(2/3), F(2/3)]` ($0.0455) |
| `sphinx-doc__sphinx-7590` (`>4h`, 3 files) | 0/2 `[F(0/1), F(0/1)]` ($0.0410) | 0/2 `[F(0/1), F(0/1)]` ($0.0498) |
| `sympy__sympy-16597` (`1-4h`, 6 files) | 0/2 `[F(0/3), F(0/3)]` ($0.0348) | 0/2 `[F(0/3), F(0/3)]` ($0.0357) |

---

## Part 2: Host-side `starter6` (`n=3`, 54 trials)

### Setup & calibration

- **Tasks (`starter6`):** 6 pure-Python `SWE-bench_Verified` instances with native `sweb.eval.arm64.*` Docker Hub images (no Rosetta emulation; grading takes 0.8–4.3 s per patch):
  - `django__django-16263` (`1-4 hours`, 4-file gold patch, 3 F2P / 100 P2P)
  - `sympy__sympy-13091` (`15 min - 1 hour`, 21-file gold patch, 2 F2P / 89 P2P)
  - `pytest-dev__pytest-5787` (`1-4 hours`, 204-line gold patch, 2 F2P / 123 P2P)
  - `sphinx-doc__sphinx-9461` (`1-4 hours`, 3-file gold patch, 3 F2P / 59 P2P)
  - `pylint-dev__pylint-4551` (`1-4 hours`, 4-file gold patch, 10 F2P / 0 P2P)
  - `sphinx-doc__sphinx-7590` (`>4 hours`, 3-file gold patch, 1 F2P / 24 P2P)
- **Zero history leakage:** `/testbed` is extracted without `.git` from each official container into a single-commit Git repo, then APFS-cloned per trial.
- **Calibration (`--calibrate`):** Verified all 6 instances FAIL with an empty patch (`0` F2P passed) and PASS 100% of F2P + P2P tests with the gold patch.
- **Interruption note:** A Paseo restart interrupted the `n=3` run at 45/54 completed+timed-out trials; `--resume` was updated to preserve prior `timeout` verdicts (no retry bias) and ran only the final 9 trials of round 3.

---

## Results (`n=3`, 54 trials)

### Overall (all 18 trials per arm)

*Token, request, tool, and USD sums below cover completed trials only (plus 1 partially metered `pi-4tool` timeout of $0.0155 excluded from the completed-only row below). Unbilled spend on timed-out runs is not included.*

| Arm | Pass | Completed | Timeouts | P2P reg. | Tools (sum / med) | Reqs (tools/req) | Input (sum) | Output (sum) | Med sec | Completed USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pi-minimal` | **9/18** | 14 | 4 | **0** | 734 / 56.5 | 496 (1.48) | 28,004,449 | 388,528 | 357.4 | $0.5144 |
| `freehand-compact-both` | 7/18 | **16** | **2** | 2 | 902 / **47.5** | 694 (1.30) | 37,281,510 | 617,527 | 398.2 | $0.7458 |
| `pi-4tool` | 6/18 | 15 | 3 | 2 | 923 / 55.0 | 615 (**1.50**) | 37,811,151 | 521,505 | **346.4** | $0.6609 |

### Matched completed triples (12 `(task, round)` triples where all 3 arms completed; 100% metered)

| Arm | Pass | Tools | Reqs (tools/req) | Input | Uncached | Output | Sum s (med) | Est. USD | USD / Pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pi-minimal` | **8/12** | **633** | **441** (1.44) | **25,081,005** | **1,153,823** | **341,291** | **4,242.0** (**357.4**) | **$0.4496** | **$0.0562** |
| `freehand-compact-both` | 7/12 | 725 | 534 (1.36) | 30,839,374 | 1,327,192 | 441,163 | 4,855.4 (370.5) | $0.5523 | $0.0789 |
| `pi-4tool` | 5/12 | 744 | 499 (**1.49**) | 31,363,033 | 1,249,119 | 403,125 | 4,452.0 (359.5) | $0.5196 | $0.1039 |

Per-round passes: Round 1 (`pi-minimal` 3/6, `freehand` 3/6, `pi-4tool` 2/6), Round 2 (`2/6`, `1/6`, `1/6`), Round 3 (`4/6`, `3/6`, `3/6`).

### Per-task breakdown (3 rounds)

| Task | `pi-minimal` | `pi-4tool` | `freehand-compact-both` |
|---|---|---|---|
| `sympy__sympy-13091` (21 files) | **3/3** `[P,P,P]` ($0.0444 mean) | **3/3** `[P,P,P]` ($0.0535) | 2/3 `[P,T,P]` ($0.0612) |
| `pytest-dev__pytest-5787` (204L) | **3/3** `[P,P,P]` ($0.0139) | 1/3 `[F(2/2),F(2/2),P]` ($0.0171) | 2/3 `[F(2/2),P,P]` ($0.0193) |
| `sphinx-doc__sphinx-7590` (`>4h`) | **2/3** `[P,F,P]` ($0.0349) | 0/3 `[F,F,F]` ($0.0397) | 1/3 `[P,F,F]` ($0.0453) |
| `sphinx-doc__sphinx-9461` (3 files) | 1/3 `[F(2/3),F(2/3),P]` ($0.0450) | **2/3** `[P,F(2/3),P]` ($0.0546) | **2/3** `[P,F(2/3),P]` ($0.0549) |
| `django__django-16263` (4 files) | 0/3 `[F(2/3),T,T]` | 0/3 `[F(2/3),T,T]` | 0/3 `[F(2/3),T,F(2/3)]` |
| `pylint-dev__pylint-4551` (4 files) | 0/3 `[F(0/10),T,T]` | 0/3 `[T,F(0/10),F(0/10)]` | 0/3 `[F(0/10),F(0/10),F(0/10)]` |

### Failure-mode notes

- **`pytest-dev__pytest-5787` regressions:** All 3 non-passing attempts (`pi-4tool` r1/r2, `freehand` r1) passed `2/2` `FAIL_TO_PASS` but broke 1/123 `PASS_TO_PASS` (`test_deserialization_failure`). `pi-minimal` passed `3/3` cleanly with zero regressions.
- **`pylint-dev__pylint-4551` internal-symbol coupling:** Every `n=3` non-empty patch failed at pytest collection with `ImportError: cannot import name 'get_annotation' from 'pylint.pyreverse.utils'`, an internal helper name asserted directly by `test_patch` but unnamed in the issue text (in the `n=1` pilot, two runs happened to name that helper `get_annotation` and passed 10/10).
- **`django__django-16263` semantic edge case:** Every completed patch (and 2 timed-out partial patches) passed 2/3 F2P and 100/100 P2P, consistently missing `test_unreferenced_aggregate_annotation_pruned` (subquery wrapping requirement).

---

## Part 3: In-container `highctx5` rolling-compaction A/B (`n=2`, 20 trials)

Raw CSV: [swebench-highctx5-compaction-ab-n2.csv](harness-samples/swebench-highctx5-compaction-ab-n2.csv) · Full transcripts archived in `~/.local/state/delegate/transcripts/<run_id>/` (`20/20`).

To test whether FreeHand's 96k rolling compaction hurts multi-file repository accuracy (unlike single-file `regex-chess` in Terminal-Bench), we ran a paired interleaved A/B of `freehand-compact-both` (compaction off) vs `freehand-compact-rolling` (96k threshold, 16k reserve, 20k keep-recent) across the 5 highest-context `clean8` tasks (`sympy__sympy-13091`, `django__django-16263`, `sphinx-doc__sphinx-9461`, `sphinx-doc__sphinx-7590`, `sympy__sympy-16597`):

| Arm (all 10 pairs) | Pass | Tools (sum / med) | Reqs | Input (cache %) | Uncached | Output | Sum s (med) | Est. USD | Compactions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `freehand-compact-both` | 2/10 | **552** / 52.5 | 487 | 27,637,940 (96.0%) | **1,099,646** | 421,057 | **3,036 s** (320.9 s) | **$0.4972** | 0 |
| `freehand-compact-rolling` | 2/10 | 554 / **51.5** | **467** | **20,920,980** (91.9%) | 1,697,622 | **402,087** | 3,167 s (**315.8 s**) | $0.5536 | **4** |

### The 4 pairs where compaction actually fired (`django-16263` r1/r2, `sympy-13091` r1/r2)

| Trial | Arm | Pass (`f2p`) | Comp. | Reqs | Peak req in | Sum input (cache %) | Output | Est. USD |
|---|---|---|---:|---:|---:|---:|---:|---:|
| r1 `sympy-13091` (21 files) | `compact-both` | **True** (2/2) | 0 | 42 | 109,726 | 2,709,843 (95.8%) | 41,482 | $0.0499 |
| r1 `sympy-13091` (21 files) | `compact-rolling` | **True** (2/2) | **1** | 49 | **87,464** | **2,260,246** (92.8%) | 38,228 | $0.0538 |
| r2 `sympy-13091` (21 files) | `compact-both` | **True** (2/2) | 0 | 80 | 149,933 | 6,886,972 (97.7%) | 53,098 | $0.0762 |
| r2 `sympy-13091` (21 files) | `compact-rolling` | **True** (2/2) | **1** | **66** | **96,405** | **3,225,914** (94.8%) | **44,899** | **$0.0615** |
| r1 `django-16263` | `compact-both` | False (2/3) | 0 | 69 | 115,994 | 3,954,728 (96.9%) | 56,563 | $0.0641 |
| r1 `django-16263` | `compact-rolling` | False (2/3) | **1** | **65** | **94,956** | **2,739,233** (93.4%) | 70,824 | $0.0773 |
| r2 `django-16263` | `compact-both` | False (2/3) | 0 | 62 | 146,523 | 4,376,835 (94.7%) | 71,775 | $0.0903 |
| r2 `django-16263` | `compact-rolling` | False (2/3) | **1** | 68 | **90,943** | **3,465,905** (94.1%) | 72,402 | **$0.0841** |

- **Key economic nuance:** On Fireworks DeepSeek 1214, cached input (`$0.003/1M`) is **50× cheaper** than uncached input (`$0.15/1M`). Cutting `6.24M` cached input tokens across the 4 compacting runs saved `~$0.019`, roughly offsetting the `~88k` extra uncached tokens spent on the 4 compaction calls + 4 one-turn cache rebuilds (`~$0.013`, net `$0.2767` vs `$0.2805` = `−1.4%`). Compaction's biggest value on SWE-bench is keeping multi-file patches **under 97k peak context** (protecting 128k local servers like PGX and saving substantially more USD on providers with 2×–10× cache discounts) **with zero accuracy regression** (`2/2` on 21-file `sympy-13091`).

---

## Exploratory `n=1` pilot (18 trials, 600 s timeout)

Earlier pilot ([swebench-starter6.csv](harness-samples/swebench-starter6.csv)) with 600 s timeout: `pi-minimal` 4/6 (1 timeout on `django-16263`, $0.2019 across 5 completed), `pi-4tool` 4/6 ($0.2540 across 6), `freehand-compact-both` 3/6 ($0.2627 across 6). As in `n=3`, `pi-4tool` used `bash` for 96.7% of calls (327/338).

## Reproduce

```bash
python3 -B -m unittest benchmarks/harness/test_swebench_bench.py -v
python3 -B benchmarks/harness/swebench_bench.py --calibrate --tasks clean8
python3 -B benchmarks/harness/swebench_bench.py --live --in-container --tasks clean8 \
  --arms pi-minimal freehand-compact-both --repeat 2 --jobs 2 --timeout 900
```
