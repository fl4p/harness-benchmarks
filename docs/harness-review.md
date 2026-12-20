# Reviewing Python changes from dsdig

16 December 2026 · [Coding benchmarks](harness-tuning.md) · [Per-attempt scores](harness-samples/review-scores.jsonl) · [Trial order and source hashes](harness-samples/review-manifest.json)

**Astra found all 20 defects in all three repetitions. Luna found 19 at least once and 16 every time.** I would use Astra for a single review when a missed defect matters more than cost. Luna was much cheaper. Adding Luna after Astra found no additional defects and raised four additional false alarms.

| Reviewer at medium effort | Verified hits | Precision | False alarms on controls | Median time | Estimated total | Cost per hit |
|---|---:|---:|---:|---:|---:|---:|
| GPT-6.3 Astra | 60/60 | 60/66 (90.9%) | 6/60 | 6.12 s | $1.8898 | $0.03150 |
| GPT-6 Luna | 54/60 | 54/64 (84.4%) | 8/60 | 7.85 s | $0.0390 | $0.00072 |

The 60 defective attempts per model cover **20 distinct defects**. Repeating each case three times measures consistency. Astra reached the ceiling for recall on these small functions, so the sample gives limited evidence about harder reviews. Both models assigned the requested severity to every confirmed finding.

## What changed the result

- **Stroke joining** accounted for three of Luna’s six missed findings. All three times, Luna accepted the defective version and objected to the correction. Astra also objected to the correction every time. The contract says only unambiguous continuations can join. A one-segment stroke cannot be joined, but in dsdig it still creates ambiguity at the junction. The wording allows a different interpretation. Excluding this pair after inspecting the results leaves Astra at 57/57 hits with three false alarms and Luna at 54/57 with five.
- **Absolute charge** accounted for Astra’s other three false alarms. The corrected code checks absolute charge from zero volts. The reviewer wanted to subtract the initial diagram charge, which would hide an offset.
- **Counterexample quality** mattered twice for Luna. On the split symbol case, it reported an incorrect output for a passing input. On the panel rules case, it described the count error correctly in prose but supplied booleans in the numeric result fields. Luna’s remaining miss was a clean verdict on a grid check that evaluated zero ticks.
- **A second independent reviewer** would have added six verified hits across four cases if Astra followed Luna. Accepting any alert from either model would have flagged 10 of 60 controls. Running both cost an estimated $1.93. This is a replay of independent decisions, with no model seeing the other’s review.

All 240 attempts and 560 provider calls passed the [trace audit](../benchmarks/harness/review_audit.py). Trial 49 initially had an unverified result. FreeHand rejected a 100,000-second tool timeout before launching Bash and Luna retried with a valid timeout. The audit verified the rejection and subsequent launches and recovered the original answer and usage. No trials were replaced. A single Luna setup check ran before the measured batch and is excluded.

## What the reviewer saw

Each fresh FreeHand 0.1.3 session received a contract, one Python function, one passing smoke test and a finite list of allowed inputs. The reviewer could run Python in an offline Bash sandbox. The candidate files were read-only and the session could write scratch files under `.tmp`. The two versions of each case had the same instructions and inputs. Neither version included the other implementation, Git history, commit message, expected outputs beyond the smoke test or a case label.

The [20 pairs](../benchmarks/harness/review_cases.py) reduce defects documented in the local `datasheet-chart-digitizer` history to small functions. They cover 100 distinct example rows across the 20 contracts. Representative fixes include `13d1569` for recovering missing OCR ticks, `4def027` for locating a table value after a split symbol and `358bb9d` for bounding slope error. Some reductions isolate one part of a larger fix. This measures review under a stated contract with candidate inputs supplied. It leaves open how well an agent can discover a defect in a full repository, generate a trigger unaided or improve a coding worker’s patch.

## Scoring

A reviewer can return clean or make one claim. A confirmed claim identifies a failing input by index and gives both the actual and required output. The grader runs the local implementation and compares the answer to an independent table of expected results. A wrong index or output counts as an unsupported claim, even when the prose sounds plausible. The explanation is required but its quality is unscored.

- **Recall** counts verified findings over all defective attempts. **Precision** counts verified findings over all well-formed bug claims, including claims on controls.
- **False alarms** count claims on corrected versions. Invalid replies and unverified attempts are reported separately and never earn credit for a clean review.
- **Severity** measures compliance with a simplified rubric. P2 denotes a missing result or a false rejection. Other errors are P1. This does not measure real-world impact assessment.
- **Incremental recall** counts additional verified findings on the same defective case and repetition. Each reviewer worked independently. Pairing is retrospective.
- **Cost per hit** divides all estimated spend, including controls and misses, by verified findings. The [local rate card](harness-costs.md) estimates API-equivalent spend. The clients used a subscription. Median latency covers the client process under shared load.

## Reproduce

From the repository root, calibrate the pairs and run the offline tests with Python 3.11 or newer.

```bash
python3 -B benchmarks/harness/review.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_review.py'
python3 -B benchmarks/harness/review.py --report docs/harness-samples/review-scores.jsonl
```

The live command consumes quota and requires the macOS [FreeHand setup](../benchmarks/harness/README.md#model-and-harness-setup). It runs three shuffled blocks of 80 trials with six concurrent sessions. Set the shell variable `root` to the private directory printed by the live command for the audit. If the runner reports incomplete instrumentation, the audit can distinguish a documented pre-launch rejection from an unexplained gap. Keep that directory private.

```bash
python3 -B benchmarks/harness/review.py --live --models luna astra --repeat 3 --seed 1216 --jobs 6
python3 -B benchmarks/harness/review_audit.py "$root"
```

The live runner accepts a subset with `--cases slope-bound stroke-join`. The trace audit supports Luna and Astra. The archived score file can reproduce the aggregate figures. Full verification requires the original private traces.

## Grader checks

1. A missing result, malformed JSON, duplicate key or incomplete trace cannot earn a clean verdict.
2. Calibration exercises near misses, the singularity and the far tail of the slope bound. A negative index, oversized index or type mismatch never earns a hit.
3. The live preflight verifies Python execution, scratch writes, denied reads outside the fixture and denied candidate writes. The audit checks the model, effort, prompt, sessions, tool launches and usage against the trace.
4. The manifest fingerprints the fixture generator, runner, meter and pricing code. The audit reconstructs the schedule, compares the actual files and replays grading.
5. The grader has no result cache. The audit writes a separate file after checking the whole batch and retains the initial records.
6. A rejected Bash call requires the matching tool response and timing sequence. An unexplained missing launch fails the audit.
7. Every defective function must fail at least one hidden expectation while passing the public smoke test. Every corrected version must match every expected output. The same witness must lose credit on the control.
8. The score depends on the observed output. Changing a warning or severity label alone cannot turn an incorrect result into a confirmed finding.

Local timing over three sets of 100 calls gave about 5.9 ms per full calibration and 0.077 ms per single witness check, using the fastest set mean. The full 240-session audit took 3.17 seconds. Removing a sandbox launch event from a copy of trial 49 caused the audit to fail as expected.
