# Pi vs FreeHand on Terminal-Bench 2.1 (168 live ARM64 trials)

18 December 2026 · [Runner](../benchmarks/harness/tbench_bench.py) · [Unit tests](../benchmarks/harness/test_tbench_bench.py) · [DeepSeek `slice8` CSV](harness-samples/tbench21-slice8-n2.csv) · [Astra `slice8` CSV](harness-samples/tbench21-slice8-astra-n2.csv) · [DeepSeek `hard6` CSV](harness-samples/tbench21-hard6-deepseek-n2.csv) · [DeepSeek `hard6` `compact-rolling` CSV](harness-samples/tbench21-hard6-compact-rolling-n2.csv) · [`slice8` batched A/B CSV](harness-samples/tbench21-slice8-batched-ab-n2.csv) · [`hard6` batched A/B CSV](harness-samples/tbench21-hard6-batched-ab-n2.csv)

## Executive summary

Across **168 live trials** (`167/168` completed, `1` timeout with `reward=1.0`, `100%` metered) spanning **14 calibrated native ARM64 tasks** from official `harbor-framework/terminal-bench-2-1`, two model families (**Fireworks DeepSeek 1214 `high`** and **Astra 6.3 `medium` via Codex OAuth**), and five Bash-only harness arms (`pi-minimal`, `freehand-compact-both`, `freehand-stock`, `freehand-compact-rolling`, and the rejected candidate `freehand-compact-batched`):

| Batch | Model / Effort | Tasks | Arms (pass) | Key cost / latency takeaway |
|---|---|---|---|---|
| **1. `slice8` (`n=2`, 32 trials)** | DeepSeek 1214 `high` | 8 medium/hard | `pi-minimal` **13/16** · `freehand-compact-both` **13/16** | Exact tie; `pi-minimal` cheaper ($0.1184 vs $0.1741; **−8.5%** on 11 both-pass pairs) and faster (med 35.3 s vs 43.7 s) |
| **2. `slice8` (`n=2`, 32 trials)** | Astra 6.3 `medium` | 8 medium/hard | `pi-minimal` **12/16** · `freehand-stock` **12/16** | Exact tie replicated on second model family (`12/14` = 85.7% excl. Astra safety refusal on `fix-code-vulnerability`); `pi-minimal` **−9.0%** cheaper ($0.9732 vs $1.0689; cheaper 9/11 both-pass pairs) |
| **3. `hard6` (`n=2`, 36 trials)** | DeepSeek 1214 `high` | 6 hard | `pi-minimal` **12/12** · `freehand-stock` **12/12** · `freehand-compact-both` **11/12** | Nearly identical USD/pass ($0.0351–$0.0369); `pi-minimal` fastest on 4/6 tasks across all 3 arms (5/6 vs `freehand-stock`, med 85.3 s vs 132.3 s / 155.9 s), while **`freehand-stock` rolling compaction fired on both `regex-chess` trials** and cut input tokens nearly in half vs `pi-minimal` (`2.64M` vs `4.93M`) |
| **4. `hard6` (`n=2`, 12 trials)** | DeepSeek 1214 `high` | 6 hard | `freehand-compact-rolling` **10/12** (`11/12` `reward=1.0`, 1 timeout at 900 s) | **Lowest total tools (`157`, med `9.5`), lowest input (`5.13M`, `87.2%` cache), lowest USD (`$0.3298`), and lowest USD/pass (`$0.0330`)** across all 4 `hard6` arms — rolling compaction fired live through `delegate`'s relay on both `regex-chess` trials |
| **5. Paired Bash-batching A/B (`n=2`, 56 trials)** | DeepSeek 1214 `high` | `slice8` (32) + `hard6` (24) | `freehand-compact-rolling` **27/28** (`15/16` + `12/12`) · `freehand-compact-batched` **26/28** (`14/16` + `12/12`) | **Batching rule rejected:** unchanged `freehand-compact-rolling` beat `batched` on `hard6` in **9/12** pairs on both cost (`$0.3138` vs `$0.3793`, `$0.0262/pass`) and speed (med `123.4 s` vs `145.8 s`), and beat `batched` on `slice8` pass rate (`15/16` vs `14/16`) and USD/pass (`$0.0071` vs `$0.0086`) |

**Main conclusion:** Once Pi is stripped to minimal Bash-only execution (`pi-minimal`), **Pi and FreeHand tie on pass rate across both model families and both difficulty tiers**, with `pi-minimal` winning on median latency and cost on short/medium trajectories (`<96k` context), while **FreeHand's rolling compaction (`freehand-stock`) visibly pays off on long, high-context trajectories (`regex-chess`, >100k peak context)** — capping peak prompt size under 97k without losing accuracy.

---

## Setup & calibration

- **Dataset:** `harbor-framework/terminal-bench-2-1` (shallow clone at `~/.cache/terminal-bench-2-1`), 14 tasks across 8 categories (`system-administration`, `debugging`, `file-operations`, `security`, `software-engineering`, `mathematics`, `machine-learning`, `data-querying`), all built natively with `podman build --platform linux/arm64`.
- **Verification isolation:** `tests/` is absent from the container during agent execution; only after the worker exits is `tests/` copied into `/tests`, `/tests/test.sh` run in `/app`, and `/logs/verifier/reward.txt` parsed.
- **Calibration (`--calibrate`):** All 14 tasks verified `reward=0.0` untouched and `reward=1.0` after running `solution/solve.sh` on native ARM64 (`2.4–18.8 s` verify time on `slice8`, up to `~227 s` on `regex-chess` → `--verify-timeout 420`). (An initial build inherited a stale local `amd64` `ubuntu:24.04` image where `uvx` segfaulted under QEMU; enforcing `--platform linux/arm64` resolved all Ubuntu tasks cleanly.)
- **Transcript archiving:** Batches 2–5 archived 100% of trial transcripts (`136/136` `events.jsonl`, `108/108` FreeHand `transcript.json` + `trace/requests.jsonl`) under each run's `trials/<trial>/transcript/`.

---

## Batch 1: DeepSeek 1214 (`high`) on `slice8` (`n=2`, 32 trials)

Raw CSV: [tbench21-slice8-n2.csv](harness-samples/tbench21-slice8-n2.csv)

| Arm | Pass | Tools (sum / med) | Reqs (tools/req) | Input (sum) | Uncached | Output (sum) | Sum s (med) | Est. USD (med) | USD / Pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pi-minimal` | **13/16** (81.3%) | **149** / 8.0 | **132** (**1.13**) | **1,387,768** | **329,984** | **109,525** | **795.3** (**35.3**) | **$0.1184** (**$0.0049**) | **$0.0091** |
| `freehand-compact-both` | **13/16** (81.3%) | 185 / 8.0 | 172 (1.08) | 2,218,451 | 503,037 | 155,792 | 1,467.3 (43.7) | $0.1741 ($0.0062) | $0.0134 |

- **Paired check:** Round 1 favored `freehand-compact-both` (`8/8` vs `6/8`); Round 2 flipped to `pi-minimal` (`7/8` vs `5/8`). On the **11 pairs where both arms passed**, the cost gap narrows to **8.5%** (`$0.0744` vs `$0.0813`, `pi-minimal` cheaper 6/11) while `pi-minimal` stayed faster (`518 s` / med `28.0 s` vs `881 s` / med `40.5 s`). Two FreeHand tail runs (`r2 db-wal-recovery` 327 s / $0.0534 fail, `r2 sqlite-with-gcov` 421 s / $0.0163 pass) drove most of the aggregate spread.

### Per-task breakdown (`slice8`, DeepSeek 1214 `high`, 2 rounds)

| Task | Difficulty / Category | `pi-minimal` | `freehand-compact-both` |
|---|---|---|---|
| `configure-git-webserver` | hard / sysadmin | 0/2 `[F,F]` (9.5t, 53.8 s, $0.0054) | **1/2** `[P,F]` (14.0t, 112.9 s, $0.0177) |
| `nginx-request-logging` | medium / sysadmin | **2/2** `[P,P]` (5.5t, 21.3 s, $0.0030) | **2/2** `[P,P]` (6.0t, 21.6 s, $0.0035) |
| `sqlite-with-gcov` | medium / sysadmin | **2/2** `[P,P]` (17.0t, **95.7 s**, **$0.0075**) | **2/2** `[P,P]` (27.5t, 263.5 s, $0.0100) |
| `sqlite-db-truncate` | medium / debugging | **2/2** `[P,P]` (7.0t, 35.3 s, $0.0080) | **2/2** `[P,P]` (9.0t, 43.7 s, $0.0081) |
| `db-wal-recovery` | medium / file-ops | 1/2 `[F,P]` (12.0t, 77.9 s, $0.0152) | 1/2 `[P,F]` (14.5t, 174.5 s, $0.0278) |
| `git-leak-recovery` | medium / swe | **2/2** `[P,P]` (9.5t, 13.3 s, $0.0024) | 1/2 `[P,F]` (5.5t, 11.9 s, $0.0020) |
| `fix-code-vulnerability` | hard / security | **2/2** `[P,P]` (6.0t, 12.2 s, **$0.0022**) | **2/2** `[P,P]` (8.0t, 15.1 s, $0.0032) |
| `write-compressor` | hard / swe | **2/2** `[P,P]` (8.0t, 88.2 s, $0.0155) | **2/2** `[P,P]` (8.0t, 90.3 s, $0.0148) |

---

## Batch 2: Astra 6.3 (`medium`) on `slice8` (`n=2`, 32 trials)

Raw CSV: [tbench21-slice8-astra-n2.csv](harness-samples/tbench21-slice8-astra-n2.csv)

| Arm | Pass | Tools (sum / med) | Reqs (tools/req) | Input (sum) | Uncached | Output (sum) | Sum s (med) | Est. USD (med) | USD / Pass | Compactions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pi-minimal` | **12/16** (75.0%) | **53** / 3.5 | **69** (0.77) | **136,620** | 56,900 | **12,152** | 618.4 (**29.7**) | **$0.9732** (**$0.0634**) | **$0.0811** | 0 |
| `freehand-stock` | **12/16** (75.0%) | 56 / 3.5 | 72 (0.78) | 144,722 | **56,331** | 14,573 | **556.7** (32.9) | $1.0689 ($0.0657) | $0.0891 | 0 |

- **Paired check:** `11` both-pass, `1` `pi-minimal`-only (`r1 nginx-request-logging`), `1` `freehand-stock`-only (`r1 configure-git-webserver`), `3` both-fail. On the **11 both-pass pairs**, `pi-minimal` was **8.9% cheaper** (`$0.7149` vs `$0.7846`) and cheaper on **9/11** pairs (`freehand-stock` had lower sum seconds only due to one slow `r2 sqlite-with-gcov` compile/run on `pi-minimal`, 163 s vs 65 s).
- **Transcript-verified failure taxonomy:**
  - **`fix-code-vulnerability` (0/4 across both arms, 0 tool calls, 1 request):** Astra 6.3 issued a safety refusal on all 4 trials (*"I can't independently discover and classify an unspecified vulnerability in the repository"*), identical across `pi-minimal` and `freehand-stock`. Excluding this model-level refusal, both arms scored **12/14 (85.7%)**.
  - **`configure-git-webserver` (1/4):** Passing `r1 freehand-stock` installed `openssh-server` alongside `git` and `nginx`; failing `r1/r2 pi-minimal` skipped `openssh-server` (telling the user *"Once you configure SSH login..."*), causing the verifier's `git clone`/`push` check to fail.
  - **`nginx-request-logging` (3/4):** `r1 freehand-stock` passed 7/8 assertions and failed only `test_log_file_format` (user-agent quoting/field check).
- **Cross-model observation:** Astra 6.3 solved `slice8` in **~3× fewer tool calls** than DeepSeek 1214 (med `3.5` vs `8.0` tools/trial) and **~10× fewer input tokens** (`137k–145k` vs `1.39M–2.22M`), so rolling compaction never approached its 96k threshold (`0` compactions).

### Per-task breakdown (`slice8`, Astra 6.3 `medium`, 2 rounds)

| Task | Difficulty / Category | `pi-minimal` | `freehand-stock` |
|---|---|---|---|
| `configure-git-webserver` | hard / sysadmin | 0/2 `[F,F]` (4.5t, 48.5 s, $0.0836) | **1/2** `[P,F]` (4.5t, 49.1 s, $0.0886) |
| `db-wal-recovery` | medium / file-ops | **2/2** `[P,P]` (2.5t, 17.8 s, **$0.0422**) | **2/2** `[P,P]` (3.0t, 20.7 s, $0.0494) |
| `fix-code-vulnerability` | hard / security | 0/2 `[F,F]` (0.0t, 6.9 s, $0.0157 — refusal) | 0/2 `[F,F]` (0.0t, 5.5 s, $0.0178 — refusal) |
| `git-leak-recovery` | medium / swe | **2/2** `[P,P]` (4.0t, 36.2 s, **$0.0729**) | **2/2** `[P,P]` (4.5t, 36.8 s, $0.0771) |
| `nginx-request-logging` | medium / sysadmin | **2/2** `[P,P]` (2.0t, 27.0 s, **$0.0603**) | 1/2 `[F,P]` (2.0t, 32.9 s, $0.0680) |
| `sqlite-db-truncate` | medium / debugging | **2/2** `[P,P]` (2.5t, 20.5 s, **$0.0442**) | **2/2** `[P,P]` (3.0t, 20.2 s, $0.0524) |
| `sqlite-with-gcov` | medium / sysadmin | **2/2** `[P,P]` (6.5t, 110.8 s, $0.0730) | **2/2** `[P,P]` (5.5t, **61.9 s**, **$0.0637**) |
| `write-compressor` | hard / swe | **2/2** `[P,P]` (4.5t, 41.6 s, **$0.0947**) | **2/2** `[P,P]` (5.5t, 51.3 s, $0.1175) |

---

## Batch 3: DeepSeek 1214 (`high`) on `hard6` (`n=2`, 36 trials)

Raw CSV: [tbench21-hard6-deepseek-n2.csv](harness-samples/tbench21-hard6-deepseek-n2.csv)

| Arm | Pass | Tools (sum / med) | Reqs (tools/req) | Input (sum) | Uncached | Output (sum) | Sum s (med) | Est. USD (med) | USD / Pass | Compactions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pi-minimal` | **12/12** (100.0%) | 172 / **11.0** | 180 (0.96) | 6,941,414 | 1,172,580 | **390,918** | 2,572.8 (**85.3**) | $0.4277 (**$0.0166**) | $0.0356 | 0 |
| `freehand-compact-both` | 11/12 (91.7%) | **169** / 12.5 | **178** (0.95) | 6,090,689 | **875,899** | 399,133 | **2,519.7** (132.3) | **$0.3865** ($0.0204) | **$0.0351** | 0 |
| `freehand-stock` | **12/12** (100.0%) | 191 / 17.0 | 203 (0.94) | **5,931,976** | 1,077,884 | 443,704 | 2,657.3 (155.9) | $0.4425 ($0.0234) | $0.0369 | **2** |

- **Paired checks:**
  - `pi-minimal` vs `freehand-stock`: **12/12 both-pass**; aggregate USD within **+3.4%** (`$0.4277` vs `$0.4425`), but `pi-minimal` was cheaper in **9/12** pairs and faster on median (`85.3 s` vs `155.9 s`). The entire gap reverses on `regex-chess` alone (`pi-minimal` `$0.2628` vs `freehand-stock` `$0.2036`).
  - `pi-minimal` vs `freehand-compact-both`: **11 both-pass**, `1` `pi-minimal`-only (`r1 sparql-university`, where the container had no local SPARQL runner and `freehand-compact-both` submitted a subtly wrong query blind); on the 11 both-pass pairs, `freehand-compact-both` was **−9.4%** cheaper in sum (`$0.3819` vs `$0.4215`, driven by `regex-chess` and `llm-inference-batching-scheduler`), while `pi-minimal` was cheaper in **6/11** pairs.
  - `freehand-compact-both` vs `freehand-stock`: `freehand-compact-both` was **11.4% cheaper** on the 11 both-pass pairs (`$0.3819` vs `$0.4312`, cheaper 8/11) and faster (both-pass median `142.9 s` vs `165.6 s`; full-arm median `132.3 s` vs `155.9 s`), showing that the compact prompt still saves tokens on `<96k` tasks even though `freehand-stock` gets rolling compaction on long ones.

### Rolling compaction in action: `regex-chess` (all 6 trials passed)

`regex-chess` was the only task in `hard6` whose prompt crossed FreeHand's 96k compaction threshold (`threshold_tokens=96000`, `reserve_tokens=16384`, `keep_recent_tokens=20000`):

| Trial | Arm | Tools | Reqs | Compactions | Peak single-req input | Final req input | Sum input (cache %) | Output | Seconds | Est. USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| r1 | `pi-minimal` | 35 | 36 | 0 | 112,541 | 112,541 | 2,491,037 (82.5%) | 92,109 | 887.7 s | $0.1268 |
| r1 | `freehand-compact-both` | 31 | 32 | 0 | 116,816 | 116,816 | 2,216,797 (83.3%) | 87,899 | **530.9 s** | $0.1138 |
| r1 | `freehand-stock` | 29 | 31 | **1** | **95,576** | **38,427** | **1,413,428** (88.8%) | 89,502 | 646.2 s | **$0.0812** |
| r2 | `pi-minimal` | 30 | 31 | 0 | 141,057 | 141,057 | 2,436,974 (83.6%) | 116,698 | 767.7 s | $0.1360 |
| r2 | `freehand-compact-both` | **14** | **15** | 0 | 101,801 | 101,801 | **986,029** (88.4%) | 96,042 | **615.1 s** | **$0.0775** |
| r2 | `freehand-stock` | 22 | 24 | **1** | **96,829** | **61,321** | 1,230,425 (70.5%) | 108,967 | 636.7 s | $0.1224 |

- In `r1`, `freehand-stock` compacted at `95,576` tokens → dropped to `26,045` on the next turn → finished at `38,427` (`−43%` input tokens and **−36% USD** vs `pi-minimal`, while `pi-minimal` nearly hit the 900 s timeout at `887.7 s`).
- In `r2`, `freehand-stock` compacted at `96,829` tokens → dropped to `41,331` → finished at `61,321` (`−49.5%` sum input tokens vs `pi-minimal`: `1.23M` vs `2.44M`; peak `96.8k` vs `141.1k`, `−31.4%`). Transcript mining of `trace/requests.jsonl` showed the `70.5%` cache rate on `r2` was **not** caused by compaction: Fireworks evicted KV cache on `req 12` (`89k` uncached) and `req 13` (`91k` uncached) *before* compaction fired (`180k` uncached jitter). Compaction itself cost only `4.6k` input (`req 15`), one `41.3k` rebuild (`req 16`), and then immediately returned to `87–99%` cache hits for the remaining 8 turns.
- **Why `pi-minimal` was faster on `<96k` `hard6` tasks (transcript mining across all 36 Batch-3 trials):** `pi-minimal` wrote ~48% larger, more self-contained Bash commands per call (`1,347` chars/tool vs `911` for `freehand-compact-both` and `991` for `freehand-stock`) with lower reasoning share (`76.8%` of output vs `82.0%` / `80.1%`).
- **Compaction accounting bug caught by transcripts:** `tbench_bench.py` originally checked `r.get("purpose") == "compaction"` in `trace/requests.jsonl`, which FreeHand does not emit, silently reporting `compactions=0`. Inspecting `events.jsonl` revealed `{"type": "compaction"}` on both `regex-chess` `freehand-stock` runs; `tbench_bench.py` was fixed (`count_compactions_from_events`) and the `hard6` CSV backfilled from the recorded event streams.

### Batch 4: Combining `compact-both` + 96k rolling compaction (`freehand-compact-rolling`, `hard6` `n=2`, 12 trials)

Raw CSV: [tbench21-hard6-compact-rolling-n2.csv](harness-samples/tbench21-hard6-compact-rolling-n2.csv)

After wiring FreeHand rolling compaction (`threshold_tokens=96000`, `reserve_tokens=16384`, `keep_recent_tokens=20000`, `provider="openai-chat"`, `context_window=1048576` on Fireworks / `131072` on PGX) directly into `skills/delegate/scripts/runtime.py` (`setup()` + strict `Relay` validation of `FREEHAND_COMPACTION_SYSTEM` with `tools=[]` and `[system, user]` after initial `system_sha256`), we ran `freehand-compact-rolling` across all 6 `hard6` tasks (`n=2`, 12 trials, 100% metered, 12/12 transcripts):

| Arm (`hard6`, `n=2`, DeepSeek 1214 `high`) | Pass (`reward=1`) | Tools (sum / med) | Reqs | Input (cache %) | Uncached | Output | Sec (med) | Est. USD | USD / Pass | Compactions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pi-minimal` | **12/12** (12) | 172 / 11.0 | 180 | 6,941,414 (83.1%) | 1,172,580 | 390,918 | **85.3 s** | $0.4277 | $0.0356 | 0 |
| `freehand-compact-both` | 11/12 (11) | 169 / 12.5 | 178 | 6,090,689 (85.6%) | 875,899 | 399,133 | 132.3 s | $0.3865 | $0.0351 | 0 |
| `freehand-stock` | **12/12** (12) | 191 / 17.0 | 203 | 5,931,976 (81.8%) | 1,077,884 | 443,704 | 155.9 s | $0.4425 | $0.0369 | 2 |
| **`freehand-compact-rolling`** | 10/12 (11) | **157 / 9.5** | **166** | **5,127,400 (87.2%)** | **655,918** | **363,362** | 131.8 s | **$0.3298** | **$0.0330** | **2** |

- **Best of both worlds on token & dollar efficiency:** `freehand-compact-rolling` achieved the **lowest total tools (`157`, med `9.5`), lowest requests (`166`), lowest total input (`5.13M`, `−26.1%` vs `pi-minimal`), lowest uncached input (`656k`, `−44.1%` vs `pi-minimal`), highest cache hit rate (`87.2%`), lowest output (`363k`), lowest total USD (`$0.3298`, `−22.9%` vs `pi-minimal` and `−25.5%` vs `freehand-stock`), and lowest USD/pass (`$0.0330`)** across all 4 arms.
- **Live relay compaction verified on both `regex-chess` trials:**
  - `r1`: peak `95,366` → compacted at req 19 (`9,112` in) → `42,199` → finished `78,354` (`1.47M` sum, `87.4%` cache, `$0.0934`, `system_sha256` preserved); produced a passing solution (`reward=1.0`) right as its final self-test hit the 900 s timeout (`status=timeout`).
  - `r2`: peak `90,514` → compacted at req 23 (`18,579` in) → `52,726` → finished `79,012` (`1.78M` sum, `89.3%` cache, `$0.0833`, `passed=True` in `653.4 s`).
- Per-task `freehand-compact-rolling`: `circuit-fibsqrt` `2/2` (`5.0t`, `145.5 s`, `$0.0230`), `feal-differential-cryptanalysis` `2/2` (`5.5t`, `110.1 s`, `$0.0102`), `llm-inference-batching-scheduler` `2/2` (`16.5t`, `189.6 s`, `$0.0250`), `password-recovery` `2/2` (`19.5t`, `90.8 s`, `$0.0137`), `regex-chess` `1/2` `[T(rew=1),P]` (`27.5t`, `776.7 s`, `$0.0883`, `2 comp`), `sparql-university` `1/2` `[F,P]` (`4.5t`, `30.1 s`, `$0.0047`).

### Per-task breakdown (`hard6`, DeepSeek 1214 `high`, 2 rounds)

| Task | Category | `pi-minimal` | `freehand-compact-both` | `freehand-stock` |
|---|---|---|---|---|
| `circuit-fibsqrt` | swe | **2/2** `[P,P]` (8.0t, **127.8 s**, **$0.0219**) | **2/2** `[P,P]` (6.0t, 185.8 s, $0.0230) | **2/2** `[P,P]` (11.5t, 171.7 s, $0.0297) |
| `feal-differential-cryptanalysis` | math | **2/2** `[P,P]` (5.5t, **48.9 s**, **$0.0079**) | **2/2** `[P,P]` (19.5t, 173.4 s, $0.0328) | **2/2** `[P,P]` (12.0t, 138.2 s, $0.0214) |
| `llm-inference-batching-scheduler` | ml | **2/2** `[P,P]` (20.0t, **199.1 s**, $0.0352) | **2/2** `[P,P]` (13.5t, 208.8 s, **$0.0182**) | **2/2** `[P,P]` (18.0t, 237.3 s, $0.0372) |
| `password-recovery` | security | **2/2** `[P,P]` (14.5t, **51.9 s**, **$0.0111**) | **2/2** `[P,P]` (18.0t, 93.1 s, $0.0181) | **2/2** `[P,P]` (20.5t, 96.0 s, $0.0213) |
| `regex-chess` | swe | **2/2** `[P,P]` (32.5t, 827.7 s, $0.1314) | **2/2** `[P,P]` (22.5t, **573.0 s**, **$0.0956**) | **2/2** `[P,P]` (25.5t, 641.5 s, $0.1018, **2 comp**) |
| `sparql-university` | data | **2/2** `[P,P]` (5.5t, 31.1 s, $0.0064) | 1/2 `[F,P]` (5.0t, **25.8 s**, **$0.0055**) | **2/2** `[P,P]` (8.0t, 43.9 s, $0.0099) |

---

## Batch 5: Paired Bash-batching prompt A/B (`slice8` + `hard6`, 56 trials)

Raw CSVs: [tbench21-slice8-batched-ab-n2.csv](harness-samples/tbench21-slice8-batched-ab-n2.csv) · [tbench21-hard6-batched-ab-n2.csv](harness-samples/tbench21-hard6-batched-ab-n2.csv)

Motivated by Batch-3 transcript mining (`pi-minimal` emitted ~48% longer commands per Bash call than FreeHand), we ran a clean single-variable interleaved A/B comparing unchanged `freehand-compact-rolling` (`compact-both.md` + 96k compaction) against `freehand-compact-batched` (identical except one `<rules>` line: *"Combine independent shell checks, file reads, or edit-and-test steps into one Bash command instead of one small command per turn."*):

| Suite | Arm | Pass | Tools (sum / med, avg chars) | Reqs | Input (cache %) | Output | Sum s (med) | Est. USD (med) | USD / Pass | Compactions |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`slice8` (`n=2`, 32 trials)** | **`freehand-compact-rolling`** | **15/16** (93.8%) | 157 / **7.0** (375 ch) | 165 | 2,272,350 (88.8%) | **105,007** | 1,360.1 (39.9 s) | **$0.1072** ($0.0051) | **$0.0071** | 0 |
| `slice8` (`n=2`, 32 trials) | `freehand-compact-batched` | 14/16 (87.5%) | **155** / 8.0 (409 ch) | **163** | **1,719,891** (84.6%) | 128,426 | **1,064.0** (**33.6 s**) | $0.1211 (**$0.0041**) | $0.0086 | 0 |
| **`hard6` (`n=2`, 24 trials)** | **`freehand-compact-rolling`** | **12/12** (100.0%) | **149 / 10.5** (1,021 ch) | **143** | **4,061,293** (85.6%) | **359,555** | **2,324.2** (**123.4 s**) | **$0.3138** (**$0.0164**) | **$0.0262** | **1** |
| `hard6` (`n=2`, 24 trials) | `freehand-compact-batched` | **12/12** (100.0%) | 169 / 12.5 (1,062 ch) | 175 | 5,935,768 (87.6%) | 422,551 | 2,822.7 (145.8 s) | $0.3793 ($0.0269) | $0.0316 | 3 |

- **Decision: reject the Bash-batching rule and keep `skills/delegate/assets/compact-both.md` untouched.**
  - On `hard6` (`12/12` both-pass), unchanged `freehand-compact-rolling` beat `batched` in **9/12 pairs on cost** (`$0.3138` vs `$0.3793`, `batched` `+20.8%`) and **9/12 pairs on speed** (`2,324 s` vs `2,823 s`), using fewer tools (`149` vs `169`), fewer requests (`143` vs `175`), and fewer compactions (`1` vs `3`).
  - On `slice8`, `batched` dropped a pass (`14/16` vs `15/16`, failing `r2 db-wal-recovery` at `$0.0329`), raised median tools (`8.0` vs `7.0`), and raised USD/pass by `+21%` (`$0.0086` vs `$0.0071`), while tying `7/14` on both-pass speed (`batched`'s lower both-pass spend `$0.0740` vs `$0.1001` was driven by one `r1 db-wal-recovery` 52-tool pass on `rolling`).
  - **Headline confirmation of the new `delegate` default:** across all 28 trials of Batch 5 (`slice8` + `hard6`), production `freehand-compact-rolling` scored **27/28 (96.4%)** at `$0.0071/pass` on `slice8` and `$0.0262/pass` on `hard6`.

---

## Cross-benchmark takeaways (with SWE-bench & `dsdig`)

Combining these 168 Terminal-Bench 2.1 trials with our [in-container SWE-bench Verified (`clean8`) benchmark](harness-swebench-bench.md) and `dsdig` benchmarks:

1. **Minimal Bash-only Pi (`pi-minimal`) matches FreeHand on accuracy across Terminal-Bench 2.1 (`pi-minimal` `37/44` = 84.1% across all 3 batches vs `freehand-stock` `24/28` = 85.7%, `freehand-compact-both` `24/28` = 85.7%, and `freehand-compact-rolling` `10/12` [`11/12` `reward=1.0`] on `hard6`) and stays fastest on short/medium runs (`<96k` context).** Earlier FreeHand-vs-Pi comparisons that favored FreeHand by a wide margin were largely measuring stock/configured Pi overhead (extensions, skills, 4-tool prompting) rather than an inherent Pi runtime penalty.
2. **Combining `compact-both` + 96k rolling compaction (`freehand-compact-rolling`, now default in `delegate`) delivers the lowest overall spend (`$0.0330/pass` on `hard6`)** by pairing compact-prompt savings on `<96k` turns with rolling-compaction caps on `>96k` trajectories (`regex-chess`: peak `90–95k` vs `pi-minimal`'s `113–141k`, `87–89%` cache preserved through compaction).
3. **Model choice still dominates harness choice by an order of magnitude:** Astra 6.3 (`medium`) used `~3×` fewer tools and `~10×` fewer input tokens than DeepSeek 1214 (`high`) on `slice8` — at `~8×` higher USD/pass (`$0.081–$0.089` vs `$0.009–$0.013`) — and introduced a model-level refusal (`fix-code-vulnerability`) that neither harness could change.

---

## Reproduce

```bash
PYTHONPATH=benchmarks/harness python3 -B -m unittest benchmarks/harness/test_tbench_bench.py -v
python3 -B benchmarks/harness/tbench_bench.py --build --calibrate --tasks slice8 hard6

# Batch 1: DeepSeek 1214 on slice8
python3 -B benchmarks/harness/tbench_bench.py --live --tasks slice8 \
  --arms pi-minimal freehand-compact-both --model fireworks/deepseek-1214 --effort high \
  --repeat 2 --jobs 2 --timeout 900 --verify-timeout 300

# Batch 2: Astra 6.3 on slice8
python3 -B benchmarks/harness/tbench_bench.py --live --tasks slice8 \
  --arms pi-minimal freehand-stock --model astra --effort medium \
  --repeat 2 --jobs 1 --timeout 900 --verify-timeout 300

# Batch 3: DeepSeek 1214 on hard6 (including freehand-stock rolling compaction)
python3 -B benchmarks/harness/tbench_bench.py --live --tasks hard6 \
  --arms pi-minimal freehand-compact-both freehand-stock --model fireworks/deepseek-1214 --effort high \
  --repeat 2 --jobs 2 --timeout 900 --verify-timeout 420
```
