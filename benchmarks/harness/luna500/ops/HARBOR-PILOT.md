# Harbor pilot on the 16 historical grading images

24 December 2026 · PGX102 · Linux ARM64 · 20 cores

**Keep the current runner for the 500-issue study.** Harbor scheduled the same grades successfully. At 16 slots its two batches took 7.950 seconds combined versus 8.020 seconds for the current dispatcher. The ordering reversed between passes. Neither scheduler sustained full host CPU usage. A separate Harbor lifecycle smoke test successfully isolated a verifier failure.

## Measured scheduling comparison

Each timed batch used the same 16 saved DeepSeek patches on fresh offline Docker checkouts. The study's original dispatcher and Harbor's [TrialQueue](https://github.com/harbor-framework/harbor/blob/40e942491c849dadf9316b6e8ea66e7735ab33ad/src/harbor/trial/queue.py) both invoked the frozen historical grader. The timed Harbor path used the official 0.31.0 wheel's unmodified queue, retry settings and trial configurations, with a small replacement for the Trial class that submitted the same blocking grader to a thread. This isolates scheduling overhead and excludes full Harbor lifecycle overhead. No agents made model calls.

| Slots | Current batch seconds, A / B | Harbor batch seconds, A / B | Current grades/h | Harbor grades/h | Host CPU, current / Harbor | Host CPU seconds per grade, current / Harbor | Median queue wait in s, current / Harbor |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | 13.878 / 14.382 | 14.444 / 14.186 | 4,076 | 4,024 | 20.4% / 25.3% | 3.57 / 4.49 | 7.08 / 7.20 |
| 4 | 8.105 / 7.932 | 8.518 / 7.821 | 7,183 | 7,051 | 26.2% / 29.9% | 2.59 / 3.02 | 2.98 / 2.99 |
| 8 | 5.535 / 5.776 | 5.421 / 5.270 | 10,185 | 10,775 | 47.7% / 44.2% | 3.31 / 2.90 | 0.73 / 0.64 |
| 16 | 3.751 / 4.269 | 3.785 / 4.165 | 14,364 | 14,491 | 64.2% / 63.7% | 3.13 / 3.08 | 0.004 / 0.005 |

Rates extrapolate 32 completed grade executions per cell over two batches. Only 16 patches are distinct. These are short, warm, grading-only bursts, unsuitable for estimating sustained solves per hour. Pass A alternated which runner went first at successive capacities. Pass B reversed those orders. We excluded setup, warm-up and initial probes. Each runner saw all 16 pinned image digests and all five agent origins. Within each image we picked the shortest archived qualifying nonempty grade, alternating failure and success by sorted image digest. This deliberately favors short tasks and gives eight outcomes of each kind. It cannot estimate solve rates.

The CPU figures cover the entire host, including Luna, from Linux CPU counters excluding idle and I/O wait. Host CPU seconds per grade include unrelated background activity. Queue wait is the mean of the two batch medians from submission to grader entry. Minimum available memory sampled at grade completion was 101,040 MiB. Full memory pressure stall time increased by at most 13.3 ms per pair of batches. Neither CPU saturation nor general throughput superiority was demonstrated.

## Correctness and recovery

All 256 timed grades agreed across runners and repetitions on all grade fields except the explicitly excluded duration and output tail. All 16 pass/fail verdicts matched the archive. Detailed counters matched 15 of 16 historical results. On scikit-learn 25694, repetition 2, DSH, both runners found 51 passing preservation tests and two failing target tests. The original had zero for both counts. All versions scored it as a failure. The discrepancy needs a separate archival audit.

A separate smoke test used real [Harbor SingleStepTrial](https://github.com/harbor-framework/harbor/blob/40e942491c849dadf9316b6e8ea66e7735ab33ad/src/harbor/trial/single_step.py) with a custom saved-patch agent, an in-memory handoff environment and a custom verifier that launched the pinned Docker grader. An injected error after the agent completed produced an exception record. Two peers finished with their expected scores. Submitting the failed patch separately under a new trial name recovered the expected failure score while preserving the original evidence and its archived cost. The pilot disabled automatic retries. It tested explicit replay, leaving crash recovery, native Docker orchestration, live model usage and built-in resume untested. The grading pilot consumed already-extracted patches. The separate [path extraction tests](PATCH-PATHS.md) cover unusual filenames.

## Recorded request timing

The preceding 14-minute Luna window starting at 11:44:27 CET recorded 2,094 admissions, about 149.6/minute, and a 20.0-second median queue wait. Replaying the recorded arrival times in order with the current 400 ms minimum spacing, anchored at the first admission, spanned 837.2 seconds versus 839.5 observed. The window contained 141 local grading calls with 379.7 seconds of aggregate recorded elapsed time. Treating those intervals as fixed service times at their original arrival times, a simple two-slot queue accumulated 14.46 seconds of simulated additional waiting. Four slots removed that waiting but left the final finish unchanged. Recorded elapsed time can already include waiting, and this calculation freezes arrivals. It is a workload illustration, not a causal throughput forecast. Luna generally has too little independent grading work to fill the host at the current admission pace.

## Reproduction and safeguards

The private pilot directory on PGX102 is `/var/tmp/hbr24.FwRnYn4o`. It includes the isolated launcher `enterx`, code, installed wheel and results. Its Mac source copy is `/private/tmp/hbr24.FwRnYn4o/code`. The launcher uses a network-isolated mount namespace with read-only benchmark input, no provider files and a separate writable results directory. The pinned Docker adapter used 32 CPU shares per container for both runners, the pilot label and the original offline checkout, test commands, image map and 300-second timeout. Luna continued running separately. The study results were never modified.

To reproduce under the same idle CPU conditions, use unique output prefixes in the existing PGX pilot directory. The original prefixes were `series`, `rev` and `life1`. Reusing an existing prefix raises an error. Reuse the saved jobs manifest to keep identical inputs.

```bash
/bin/bash -c '
set -eo pipefail
cd /var/tmp/hbr24.FwRnYn4o
/bin/bash enterx /code/replay.py repeatA base,2,16 harbor,2,16 harbor,4,16 base,4,16 base,8,16 harbor,8,16 harbor,16,16 base,16,16
/bin/bash enterx /code/replay.py repeatB harbor,2,16 base,2,16 base,4,16 harbor,4,16 harbor,8,16 base,8,16 base,16,16 harbor,16,16
/bin/bash enterx /code/lifecycle.py repeatLife
'
```

The jobs manifest SHA-256 is `a029ebe6ccc00321abd45f7368f9216bfeb5acbf431734f95ebd2129d2a3c75c`. The queue SHA-256 is `278667b0eaf50d9a6deaac2f8429dfedea427bd1dbca7207c26fe0701d331f32`, identical to the linked revision. The comparison rejects missing records and altered patch or grade digests. Deliberately changing a verdict or failed-test count failed the comparison, which took about 1.21 microseconds per mismatch. An infrastructure fault invalidates a batch. All archival mismatches are retained and reported separately.
