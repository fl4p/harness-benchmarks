# Do narrower reads and an earlier stopping point help FreeHand repairs?

18 December 2026 · [High attempts](harness-samples/focus-high.csv) · [High manifest](harness-samples/focus-high.json) · [Low attempts](harness-samples/focus-low.csv) · [Low manifest](harness-samples/focus-low.json) · [Reproduction](#reproduce-the-analysis)

**Keep the stock `compact-both` worker brief.** With both additions, DeepSeek Flash 1214 returned much less text from the first three Bash calls at both efforts. It still made at least as many calls, and the change in estimated cost per verified repair was small and uncertain.

- **High effort** — Both and stock each verified 44 of 52. Estimated cost per pass fell 2.9% (paired 95% interval −22.6% to +20.9%).
- **Low effort** — Both verified 42 against 41 for stock. Estimated cost per pass fell 0.4% (−21.0% to +25.0%). It spent more in total.
- **Practical use** — When a particular command is likely to flood the context, ask for a filtered result. These results give little reason to append a general reading or stopping rule to every repair. Keep the [existing effort and revision guidance](harness-repair-triage.md).

Stock combines the usual repair task with [FreeHand’s existing system prompt](../skills/delegate/assets/compact-both.md). It already asks for the smallest complete change, further reading only to answer a specific question and a focused check. This experiment measures the added value of two reminders in the task brief. Read asks for small, targeted observations. Decide asks the worker to try the likely fix, check it and stop when the evidence is sufficient. Both appends the two reminders. The system prompt stays fixed throughout.

![Cost per verified repair, paired uncertainty and resource use relative to stock at each effort. Read reduces early tool output, while all four cost intervals span zero.](harness-samples/focus.png)

## Results across 312 new attempts

| Effort | Brief | Verified | Recovered / lost vs stock | Est. spend | Cost per pass | Seconds per pass | Median seconds |
|---|---|---:|---:|---:|---:|---:|---:|
| High | Stock | 44/52 | — | $0.904 | 2.055¢ | 117.8 | 80.5 |
| High | Read | 40/52 | 1 / 5 | $1.009 | 2.523¢ | 131.3 | 76.1 |
| High | Decide | 42/52 | 1 / 3 | $0.887 | 2.111¢ | 125.5 | 68.5 |
| High | Both | 44/52 | 2 / 2 | $0.878 | 1.995¢ | 115.5 | 71.3 |
| Low | Stock | 41/52 | — | $0.658 | 1.604¢ | 126.0 | 74.9 |
| Low | Both | 42/52 | 2 / 1 | $0.672 | 1.599¢ | 129.1 | 72.6 |

Each row uses the same 52 issues. The $5.007 estimated total covers all 312 worker attempts. The low repeat tested only the combined change. No individual low-effort variants ran.

## Did the same issue get faster and cheaper?

The shaded quadrant shows cases where the combined brief used less time and cost less. Both changes occurred on **26 of 52 issues at high effort** and **19 of 52 at low effort**. Among those, both patches passed on 20 and 15 issues respectively. At each effort one faster, cheaper attempt lost a previously passing repair.

![Paired time and estimated cost ratios on logarithmic axes, with recoveries and regressions marked separately at each effort.](harness-samples/focus-pairs.png)

The upper right shows the opposite outcome. Both time and spend increased on 18 high-effort and 22 low-effort issues. Each point represents a single pair of attempts. Even on the same repository and model, a general prompt rule gave very different results from issue to issue.

## Why smaller reads saved so little

The worker returned fewer bytes per Bash call but took more turns. I checked the order of the model and tool events in all 312 transcripts. Every model response except the final one launched at least one Bash call. This lets us calculate calls per tool-using turn from the tables by dividing total calls by requests minus 52 final responses per brief.

| Effort, stock → Both | Bytes per Bash result | Bash calls per tool-using turn | Model requests | Input tokens per request, including cached |
|---|---:|---:|---:|---:|
| High | 3,178 → 2,602 | 1.277 → 1.241 | 1,140 → 1,197 | 29,760 → 29,752 |
| Low | 2,881 → 2,577 | 1.233 → 1.181 | 966 → 1,009 | 22,827 → 23,855 |

At low effort, three extra Bash calls came with 43 extra requests. The private event logs show 716 turns with a single Bash call for stock and 788 for Both. At high effort those counts were 811 and 878, and the average request still carried almost exactly the same amount of input. The history included prior messages as well as command results. The experiment measures the total effect of the brief, so it cannot isolate how much time a different batching policy would have saved.

The [next experiment on grouping independent Bash reads](harness-repair-bundles.md) tested separate calls in one response and several commands in one Bash call. Grouping saved model requests. An initial saving per verified repair at low effort did not repeat on the same 16 issues.

The [Bash output experiment](harness-repair-output.md) kept the stock prompt and tested a 6,000-character display limit on complete repairs.

## What changed at high effort

The combined brief cut the bytes returned by the first three tools by **26.8%** (paired 95% interval −39.5% to −10.8%). Across the full session, tool output fell **16.2%** (−28.8% to −3.9%). Workers made 57 more model requests and 32 more Bash calls across the 52 issues. Their total input grew 5%, while the share reported as cached rose from 93.17% to 93.78%. Uncached input fell only 4.4%.

The 2.7¢ total saving across all 52 launches breaks down into 1.53¢ less for uncached input and 1.98¢ less for reasoning, offset by 0.54¢ more for cached input and 0.32¢ more for other output. The median worker time fell from 80.5 to 71.3 seconds. On the same issue, Both was faster on 28 of 52 and cheaper on 32. The summed time per pass changed by −2.0% (−20.0% to +20.7%).

Both recovered Django 15957 and SymPy 18211. It lost Sphinx 8638 and SymPy 14976. Only 11 pairs submitted byte-identical patches. The change in pass rate was 0.0 percentage points (−7.7 to +7.7, exact paired p = 1). The cost per pass rose 2.0% on the original 36 and fell 12.9% on the additional 16. Omitting one repository at a time moved the estimate between −13.0% and +4.7%.

### Which instruction changed behavior?

For each issue I compared the two attempts with an instruction against the two without it, keeping all four together in the bootstrap. These are exploratory averages over the other instruction. Each row still has 52 independent resampling units.

| Instruction | First three tool results, bytes | All tool results, bytes | Bash calls | Reasoning tokens | Cost per pass |
|---|---:|---:|---:|---:|---:|
| Read | −29.3% | −10.6% | +4.5% | −3.6% | +7.9% |
| Decide | +3.0% | −6.5% | −2.1% | −2.4% | −9.9% |

Read reliably changed early output volume (−38.8% to −17.7% in this sample). For Decide, the interval on Bash calls spans −9.7% to +6.3% and the interval on reasoning spans −17.1% to +15.3%. Neither instruction showed a clear improvement in cost per pass. The cost intervals were −12.1% to +32.6% for Read and −26.3% to +8.8% for Decide.

### One long session changed the cost comparison

Read alone returned 12.7% fewer bytes than stock, yet used **30.2% more uncached input**. On Sphinx 9229, the Read worker alone accounted for 982,418 uncached tokens. Requests 59–65 each reported zero cache credit, totaling 718,641 input tokens. The request frame stayed unchanged and each request retained all prior messages. Credit returned on request 66. The records cannot establish why the provider stopped crediting those requests.

Read used 698,647 more uncached tokens than stock across all 52 issues. That difference is smaller than the input on the seven zero-credit requests alone. Some of that input was new, and Read made 92 requests on this issue against 63 for stock. The logs cannot tell us how much input could have been cached.

The primary result keeps the entire issue. Removing the pair as a sensitivity check changes Read’s uncached input difference to −7.1% and its estimated total spend difference to −4.6%. Both workers failed that issue. Without it, Read still cost 2.01¢ per pass against 1.91¢ for stock because it verified four fewer repairs.

The CSV field `zero_reads` lists the request number and input tokens for each zero-credit request after the first. `prefix_changes` counts requests where the frame or message-list field name differs from the first request or the worker retains fewer than all prior items. FreeHand records that field name as `key`. Its value here was `messages`. The [cache follow-up](harness-repair-cache.md) examines session routing separately.

## What repeated at low effort

The first three results shrank 20.4% (−33.1% to −6.5%). Across the session, tool output fell 10.3% (−23.8% to +4.2%). Both made 43 more requests and three more Bash calls. Uncached input fell 5.3%, but reasoning tokens rose 11.1%. Total spend increased 2.1%. The small improvement in cost per pass depended on one extra verified repair.

Both recovered Django 11400 and SymPy 17318 and lost Django 15103. The pass rate rose 1.9 percentage points (−3.8 to +9.6, exact paired p = 1). The combined brief was cheaper on 26 of 52 issues and faster on 23. Time per pass rose 2.4% (−17.7% to +26.4%). Low and high ran in different time windows. In particular, gaps between requests were much longer during the low run. Compare briefs within each effort.

As a check on run-to-run variation, I matched the new stock attempts with the [earlier stock attempts](harness-samples/triage-pairs.csv) on the same 52 issues. Five high-effort outcomes and three low-effort outcomes changed between stock runs. That is comparable to the four and three changes between stock and Both here. The earlier attempts ran separately and do not enter the estimates or intervals.

## Comparison specified before grading

The high-effort experiment crosses two small changes to the task brief. The system prompt stays at FreeHand `compact-both`. The control gets the original issue with the ordinary worker instructions. The other arms append the first sentence group, the second, or both in order.

**Read** asks for smaller observations.

> Locate the relevant symbols first. Read just the matching functions or short ranges. Filter long command output to the relevant lines and failures. Expand only if needed.

**Decide** asks for a concrete stopping point.

> Once you have a likely fix, try it and use a focused check to resolve uncertainty. If the result matches the requirement and the relevant checks pass, finish. Reconsider alternatives only when you find conflicting evidence.

The primary comparison is **both versus stock at high effort**. The primary metric is total model spend divided by verified repairs. Include failed attempts. Report the paired change in verified repairs alongside any cost change. Measure summed client time per verified repair, median client time, model requests, Bash calls, uncached input, output and reasoning. For context volume, measure the UTF-8 bytes returned by the first three tool calls and by all tools. Repeat both versus stock at low effort. The two single changes at high effort help diagnose the mechanism. Any additional single-change runs at low effort are a separate timing block and exploratory.

I chose these prompts after examining earlier studies of the same issues. This is a new set of worker attempts on familiar material. The [original 36](harness-repair-effort.md) and [additional 16](harness-repair-boundary.md) cover Django, pytest, Sphinx and SymPy. No worker receives previous answers, prior submissions, generated checks, grades, memory or the reference patch.

The [runner](../benchmarks/harness/focus_run.py) shuffles issues with a fixed seed and uses randomized Latin squares of four issues for high effort and two for the low comparison. Every issue gets each arm once and every block has one launch per arm per sweep. Up to four clients run concurrently. This balances planned launch positions. Actual start and completion times depend on the queue, host and provider. Keep all submissions frozen before grading each panel in fresh offline guests. Use the same held-out upstream checks and reject test edits.

Resample paired issues 5,000 times with replacement for 95% percentile intervals. Use the exact paired sign test on discordant grades. Look at individual changes, the two task cohorts and results omitting one repository at a time as descriptive checks. These do not replace the primary comparison. A 52-issue run cannot establish that two prompts are equally safe.

## What the measurements include

The route is FreeHand `compact-both` with `fireworks/deepseek-1214` on Standard. The provider reported `accounts/fireworks/models/deepseek-v4p1-flash-1214`. Every worker uses the pinned [delegation runtime](../skills/delegate/scripts/runtime.py) and container adapter from `208da386`. Bash runs inside a fresh checkout with networking disabled. The client limit is 900 seconds.

The [cost calculation](../benchmarks/harness/repair_effort_report.py) uses $0.15 per million uncached input tokens, $0.003 per million cached input tokens and $0.60 per million output tokens. Output includes reasoning. Prices are estimates under this tariff. They exclude container compute, calibration, hidden grading, the review and preparing the benchmark. Each worker counts once, including failed repairs. Cost per pass divides the total spend on a brief by the number of verified repairs.

The [trace reader](../benchmarks/harness/focus_trace.py) sums per-request latency, including provider and transport time. The gaps between responses and the next requests include Bash and local processing. The remaining client time includes startup and shutdown. The logs do not give an exact tool-only or time-to-first-token split. Client seconds exclude guest provisioning and grading. Summing them estimates sequential work even though the experiment ran concurrently. Other workloads shared the provider and host.

Tool volume counts UTF-8 bytes in the event stream after the harness formats each result. The first three results measure early reading and exploration. Repeated bytes count exact duplicate results after the first occurrence within one attempt. Tool bytes, model input tokens and uncached input tokens measure different things. Cache reuse, repeated history, source formatting and tokenization can move these quantities independently.

| Effort | Brief | Requests | Bash calls | Uncached input | Output | Reasoning | Model seconds | Gap seconds |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| High | Stock | 1,140 | 1,389 | 2,316,430 | 769,760 | 545,283 | 3,769 | 1,381 |
| High | Read | 1,157 | 1,430 | 3,015,077 | 772,304 | 548,584 | 3,848 | 1,369 |
| High | Decide | 1,132 | 1,339 | 2,228,790 | 769,302 | 554,956 | 3,881 | 1,356 |
| High | Both | 1,197 | 1,421 | 2,214,368 | 742,131 | 512,324 | 3,731 | 1,317 |
| Low | Stock | 966 | 1,127 | 1,752,197 | 556,817 | 375,460 | 2,874 | 2,217 |
| Low | Both | 1,009 | 1,130 | 1,658,775 | 592,420 | 416,990 | 3,089 | 2,257 |

The high panel ran first. I overlapped its offline grading with the low workers. A concurrent edit to the shared SWE-bench runner stopped the final input checks. I pinned the original matching files in a private directory, verified both manifests and rechecked the saved submissions and grades. No extra worker calls were needed.

## Verification safeguards

1. A missing launch, missing usage, unknown grade, failed infrastructure check or incomplete transcript stops export. A repair must apply, change code, pass both sets of upstream checks and leave test files untouched.
2. Missing or extra work cannot improve a grade. The tests include an omitted tool event, duplicate launches, an inflated pass count, a test edit excluded from the patch and implausible latencies near and far beyond the tolerance.
3. Prior calibration covers both the failing original and the passing reference fix for each issue. I checked the worker route, reported model, effort, prompt, event counts and per-request token sums. The task prefix comparison normalizes the temporary working directory. I also checked the archived request messages against the saved prompts. All 4,626 high and 1,975 low requests preserved the initial system and user messages and shared the same tool definitions. The 104 earlier stock attempts matched their new counterparts on task text, system prompt hash, model and effort.
4. The manifests include code, environment inputs and calibration digests. Private records bind each submission to its patch, worker record and transcript. The [grader](../benchmarks/harness/focus_grade.py) binds grades to the frozen panel and its own code. Offline replay verifies the CSV digest, treatment definitions and paired launch identities.
5. The runner rechecks evidence after grading. I tested a changed freeze record on a disposable copy. It invalidated the saved grade. Five re-exports of the unchanged fixture were byte-identical.
6. Grading used fresh guests. I independently reran the hidden checks on all 28 distinct submissions where stock and an added instruction disagreed on a repair, including the stock side. All 28 verdicts, return codes, pass counts and lists of missing checks matched. The tables use the initial grades. No worker saw grading feedback.
7. I checked 72 archived attempts before applying the new analysis. A transcript and usage check took about 8 ms per record, and validating the patch paths and grade took about 48 ms including the Git subprocess. The [tests](../benchmarks/harness/test_focus.py) reject repeated arm prompts, partial metering, wrong costs and stale tables.
8. An independent reviewer identified two real failure cases. Git could add a checkout prefix to patch paths, and an export could lose the distinction between the briefs. I reproduced both, fixed path extraction and treatment checking, and added regression tests.

## Reproduce the analysis

From the repository root, [the report](../benchmarks/harness/focus_report.py) uses the Python standard library. [The chart](../benchmarks/harness/focus_plot.py) also needs Matplotlib. The live runner tests use the harness dependencies.

```bash
/bin/bash -e -o pipefail <<'BASH'
python3 -SB benchmarks/harness/focus_report.py
python3 -B benchmarks/harness/focus_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_focus*.py'
BASH
```

A new live run incurs charges. It requires Python 3.11 or newer, the [historical environment](harness-historical-repairs.md#reproduce-the-controls), a configured Fireworks account and two private directories. Set `PREVIOUS` to the [boundary study](harness-repair-boundary.md#reproduction) root containing the calibrated, frozen `original` and `fresh` directories. Set `REPAIRS` to the earlier 36-issue repair directory used there. The launcher checks prior evidence before selecting the issues. It starts every new attempt from the original source revision.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
previous=$(cd "${PREVIOUS:?Set PREVIOUS}" && pwd)
source_dir=$(cd "${REPAIRS:?Set REPAIRS}" && pwd)
run=$(mktemp -d)
echo "$run"
mkdir -p "$run/pin"
git archive 5eb3f7cf benchmarks/harness/{historical_suite.py,historical_repairs.json,swebench_bench.py} | tar -xf - -C "$run/pin"
git archive 208da386 skills/delegate benchmarks/harness/swebench_container_runtime.py | tar -xf - -C "$run/pin"
export PYTHONPATH="$run/pin/benchmarks/harness:$PWD/benchmarks/harness"
cd benchmarks/harness
for panel in high low; do
  python3 -B -P -m focus_run "$previous" "$source_dir" "$run/$panel" "$panel" --jobs 4 --live
  python3 -B -P -m focus_grade "$previous" "$source_dir" "$run/$panel" "$panel" \
    --grade --jobs 2 --csv "$run/focus-$panel.csv"
done
python3 -SB -P -m focus_report "$run"/focus-*.csv
python3 -B -P -m focus_plot "$run"/focus-*.csv --out "$run/focus.png"
BASH
```

Keep the private transcript archive on that host. Omit `--live` and `--grade` to check frozen attempts and export existing grades without launching more workers or tests. The compact exports allow numerical reproduction. Rechecking worker inputs, raw request records and patches requires the private evidence.

To reproduce the separate check on run-to-run variation, match the two earlier repair cohorts by issue.

```bash
/bin/bash -e <<'BASH'
cd benchmarks/harness
python3 -SB - <<'PY'
import focus_report as f, triage_report as t
old = {r["task"]: r for r in t.load() if r["cohort"] in ("original", "fresh")}
for effort in ("high", "low"):
    _, rows = f.load(f.DATA / f"focus-{effort}.csv")
    stock = {r["task"]: r for r in rows if r["arm"] == "stock"}
    assert old.keys() == stock.keys()
    print(effort, sum(old[k][effort] != r["passed"] for k, r in stock.items()))
PY
BASH
```
