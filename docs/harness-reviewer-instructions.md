# Do investigation instructions improve code review?

17 December 2026 · [48 reviews](harness-samples/reviewer-instructions.csv) · [Manifest](harness-samples/reviewer-instructions.json) · [Reproduction](#reproduce) · [Delegation defaults](harness-delegation.md)

**Keep native minimal Pi as the default for now. The [follow-up](harness-reviewer-effort.md) tests three effort levels and new patches from three repositories.** On this set the extra instructions helped Pi find two more of ten known bugs. Pi used 60 fewer model requests for only seven fewer Bash launches. Those are different savings. The observed cost reduction was smaller and uncertain. FreeHand with the extra instructions also found two more bugs, but cost more than plain FreeHand.

## Results

Each setup reviewed six earlier versions and six corrections. Each setup had ten opportunities to find a known defect and ten corresponding checks for false alarms. Time and cost cover all twelve reviews per setup.

| Setup | Found / 10 | Missed | Earlier patches with a hit / 6 | Target alarms / 10 | Median seconds | Total seconds | Estimated USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Minimal Pi | 3 | 7 | 2 | 0 | 174.3 | 2,307 | 0.434 |
| Minimal Pi + instructions | **5** | 5 | 3 | 0 | 179.4 | 2,098 | 0.397 |
| FreeHand compact | 2 | 8 | 2 | 0 | 184.6 | 2,066 | 0.380 |
| FreeHand compact + instructions | 4 | 6 | 2 | 0 | 172.2 | 2,220 | 0.421 |

The estimated total was **$1.63**. No setup found more than half of the historical targets. Plain FreeHand was cheapest and had the lowest total time. Its advantage over Pi with instructions was about 1.5% in time and 4% in spend, with three fewer targets found. All four setups found the sparse-label bug and the OCR decimal bug. Both enhanced reviewers found the occupied-row defect. Only enhanced Pi identified the lost initial charge. The enhanced Pi findings covered every target found by any other setup, so combining these answers added no known target.

| Setup | Bash launches | Reviews above 12 launches | Requests | Fresh input | Cached input | Output | Reasoning | Findings |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Minimal Pi | 229 | 11 | 190 | 963,004 | 6,625,704 | 449,371 | 424,529 | 30 |
| Minimal Pi + instructions | 222 | 9 | 130 | 908,275 | 4,148,290 | 413,307 | 390,066 | 33 |
| FreeHand compact | 208 | 10 | 197 | 765,618 | 5,985,632 | 411,784 | 384,968 | 34 |
| FreeHand compact + instructions | 219 | 9 | 181 | 910,057 | 7,358,278 | 438,031 | 407,145 | 38 |

Pi's launches per request rose from 1.21 to 1.71. That is consistent with grouping inspections. It cut model requests by 31.6%, Bash launches by 3.1%, output by 8.0% and estimated cost by 8.6%. Most of the input reduction came from already cheap cache reads. Pi with instructions finished sooner on 9 of 12 matched reviews and cost less on 8. Its median time was five seconds higher even though total time fell 9.1%. FreeHand with instructions used 8.1% fewer requests but 5.3% more launches and 10.9% more spend.

**Budget adherence was poor.** Across all arms, 39 of 48 runs exceeded twelve Bash launches. Four of the five enhanced Pi hits occurred in reviews within that budget, compared with none of the three native Pi hits. Dropping expensive runs would change the mix of patches. These are counts of hits observed in shorter reviews, not estimates of what an enforced limit would yield.

### How reliable is the difference?

The strongest signal was Pi's reduction in model requests. Exploratory paired 95% intervals for adding the instructions are below. I grouped each patch with its correction and resampled six families with replacement, enumerating all 46,656 ordered draws. Each value is the ratio of totals minus one. The endpoints are the sorted values at zero-based indices 1,166 and 45,489.

| Change with instructions | Requests | Bash launches | Total time | Estimated cost |
|---|---:|---:|---:|---:|
| Pi | −45% to −16% | −10% to +5% | −24% to +11% | −24% to +9% |
| FreeHand | −25% to +10% | −15% to +30% | −7% to +23% | −7% to +28% |

This measures sensitivity to the sampled families. It cannot estimate repeatability within a single patch. Enhanced Pi was also scheduled later on average, in position 32 of 48 versus 23 for native Pi. Shared load could influence times. The two added Pi hits came from just two families. The next comparison should rotate order within each pair, repeat each review and use new patches from several repositories. Include genuine clean controls and verify additional findings separately.

## What the comparison measures

The [runner](../benchmarks/harness/reviewer_instructions.py) used the same six [historical dsdig patch families](../benchmarks/harness/patch_cases.py) as the [previous full-patch comparison](harness-patch-review.md). In a temporary directory, I rebuilt the two versions in each family from Git and replayed the same ten hidden assertions. All ten failed before their respective repairs and passed after. The agent got the production diff and corresponding source, with no history, tests, memory or network access from Bash. These were static reviews. No changes were made to the dsdig checkout.

Each version got one fresh session per setup. All used Fireworks DeepSeek 1214 Standard high with a common reviewer preamble and the same [static review brief](../benchmarks/harness/patch_review.py). The brief requests up to five findings and at most twelve inspection commands. The client does not enforce those limits. Reported tools are Bash launches checked against tool-start events. A single launch can include several commands. The table counts a run above twelve when it exceeded twelve launches. All runs count toward time, spend and review quality.

The two extra-instruction arms use the two paragraphs after the base prompt in [compact-investigate](../skills/delegate/assets/compact-investigate.md). They suggest batching independent reads, checking direct evidence and stopping equivalent searches if external evidence is missing. Pi appends them to its native prompt. FreeHand uses the extended compact template. The same reviewer preamble stays in all four arms, including the FreeHand experiment. The ordinary launcher can change the task preamble when `compact-investigate` is requested explicitly. The experiment isolates the added system text.

The fixed shuffle uses seed 121421. The first review ran alone as a live check, then up to ten ran concurrently. The provider and host were shared with other work. Elapsed times include queueing within the child, excluding the parent. Sum of child seconds is not batch duration. There was no overall deadline. Prices use the [historical estimate](harness-costs.md) per million tokens of $0.15 fresh input, $0.003 cached and $0.60 output. Input includes cached tokens. Reasoning is included in output.

## What counts as a miss or false alarm

I graded by random ID, family and answer before joining the arm and version. I used the [existing rubric](../benchmarks/harness/patch-grading.md). Repeated identical answers received the same grade. I could see run progress and the text sometimes revealed a version. This is a single-grader evaluation on one project. Four of the ten defects are on one patch and some patches overlap. These are exploratory observations, not independent samples of general review quality.

A hit requires a concrete mechanism and its target failure on the earlier patch. A miss is an unfound target. On a correction, only alleging the same failure counts as a target alarm. Other findings may be valid. This does not measure overall precision. I excluded signed OCR tokens outside the unsigned decimal repair, curvature without the observed-versus-true slope mechanism, and [rounding after the integral check](harness-patch-strategies.md#independent-check-of-a-new-finding).

I credited the initial-charge target only when the answer explicitly connected the first positive voltage to missing charge. Two more reviews identified the origin tolerance calculation alone. Two uncertainty answers discussed slope variation across a curved window without identifying the fitted-versus-true slope error on a straight line. Neither earned that target.

### A real finding on a corrected patch

On the ownership fix, FreeHand with instructions described a second path around the caption-center check. I replayed `test_sibling_recovery_binds_the_grid_over_the_caption_centre` on the historical sources. The caption center is x = 335. With four frames the original patch returns a box spanning x = 92–308. The correction returns x = 302–518 and passes. Remove just the last frame below the caption. The sibling direction is still above, but the closest frame now already agrees with that direction. This skips the recovery branch and its center test. Both revisions return x = 92–308. The counterexample is real on the historical correction. I excluded it from target alarms because the review identified a different path. Counting any overlap claim as an alarm instead would change that arm from zero to one. I did not check the current dsdig revision.

## Reproduce

Run from the vibe worktree on the Mac with the dsdig history and virtual environment installed. The first command prepares and checks the fixtures offline. The live commands incur charges. Keep the private run directory outside the repository. The one-session probe is included in the eventual 48.

```bash
d=$(mktemp -d /private/tmp/reviewer-instructions.XXXXXXXX)
runner=benchmarks/harness/reviewer_instructions.py
python3 -B "$runner" "$d"
python3 -B "$runner" "$d" --live --workers 1 --limit 1
python3 -B "$runner" "$d" --live --workers 10
```

Grade `blind.json` using the linked rubric before opening `key.json`. Save `grades.json` keyed by ID with values of the form `[["decimal", "branch"], 3]`. Export a new result table with the command below.

```bash
python3 -B "$runner" "$d" --grades "$d/grades.json" > "$d/results.csv"
```

## Verification

1. A partial schedule, missing grade, unavailable token count or unmetered request prevents a complete export. No such record is imputed as success.
2. Keep misses, large tool counts, partial work and clean verdicts visible. A zero-tool answer stays in the dataset. Reported findings receive credit only after grading.
3. I verified the macOS sandbox could read its own diff and was denied the plan and an adjacent fixture. All live fixtures were under `/private/tmp`. The client versions were Pi 1.10.0 and FreeHand 0.1.3.
4. The [manifest](harness-samples/reviewer-instructions.json) records revisions, fixture hashes, prompt hashes, client versions, the initial launch script hash and final reproduction sources. The scoring and resume checks were added while the jobs ran. The design, reviewer input and clients stayed fixed. Launch order is in the CSV.
5. The scorer rereads the private answers, shuffled IDs and usage on every export. It checks grades against the family and reconciles each ID with exactly one scheduled review.
6. All review trials are marked as benchmarks. No production log entries or earlier review attempts were substituted. The local CSV contains grades, per-run usage and hashes, with no raw answers.
7. I checked swapped prompts, missing metering, nonfinite seconds, impossible token counts, duplicate IDs, changed fixtures and incomplete scorecards. Rechecking the plan and 12 fixture trees took a median 0.39 s over seven passes on this Mac.
8. An independent reviewer identified a generator passed to a helper that requires a length, exclusion of zero-tool verdicts and potential sibling reads outside private directories. I fixed these and added a full blind-join test. The changes affect the scorer and future launch checks. The recorded reviews used the intended private directory. I matched all 48 finished runs to the launcher log, including role, prompt, reported model, effort, offline access, benchmark status, memory selection and usage. I also checked their normalized system hashes against the earlier [investigation comparison](harness-investigation-cross.md).
