# Delegate versus solo after verification

20 December 2026 · [Original pilot](harness-parent-solo.md) · [Request costs](harness-samples/parent-replay.csv) · [Paired checks](harness-samples/parent-quality.csv) · [Runner](../benchmarks/harness/parent_replay.py)

**Delegation reduced estimated spend by 41% on four fully metered assignments. Cost per passing result remains unresolved.** Parents accounted for 90% of attributed spend. Both Claude reviews came from one session, and the five cases repeat the pilot roster. Keep the current routing pending independent sessions.

## What changed when we counted the follow-through

I ran five new native solo continuations with the three original clients and compared them with the historical handoffs. I included identifiable parent verification, corrections, outcome recording, retries and final delivery. The broad window also charges every intervening parent response, including unrelated redesign work. Each amount is an API equivalent using the [16 December rate card](harness-costs.md). No subscription bill was measured.

| Task | Attributed delegation | All adjacent work included | Solo measured | Solo warm estimate | Paired checks, delegated / solo |
|---|---:|---:|---:|---:|---|
| Codex media investigation | $0.0946 | $0.2413 | $0.4560 | $0.1571 | Unknown / pass |
| Codex chart edit | $0.2113 | $2.1173 | $0.5426 | $0.1761 | Pass / pass |
| Claude drain review | $0.3572 | $0.3572 | $1.1100 | $0.5132 | Fail / pass |
| Claude retry review | $0.1809 | $0.1809 | $1.3518 | $0.5747 | Fail / pass |
| Pi order books | ≥$0.1026 | ≥$0.1074 | $0.2287 | $0.1619 | Fail / fail |
| **Four fully metered** | **$0.8441** | **$2.8967** | **$3.4604** | **$1.4210** | |

The four metered jobs consumed 3,755,970 attributed tokens with delegation and 2,587,319 solo, a 45% increase. The parent spent $0.2493 preparing, $0.1833 launching, $0.0647 polling, $0.0967 correcting and $0.1679 verifying or recording results. Children cost $0.0822. Adding corrections and verification raises the original $0.5794 to $0.8441. Where one response did several things, its phase is the main activity.

The two Codex windows contain another $2.0526 of mixed work. Assigning 28.1% of that to the handoffs removes the estimated saving. The chart window alone includes $1.9059 of mixed work across the rest of the dashboard redesign. Treat that sensitivity as an upper allocation of observed work. One timed-out Pi launch lacks a final meter or checkpoint. Its two completed reviews and all the parent retries are included. Pi's warm solo estimate changed from $0.0867 in the first trial to $0.1619 here.

The endpoint is the scoped assignment through the last identifiable parent follow-up. For example, the historical drain review includes a repair and tests while the solo reviewer was asked only to assess the diff. The comparison cannot price the subsequent repair a solo parent would choose, or separate every shared verification step. It excludes later deployment, evaluation judges and harness development. There is no randomized live delegation arm.

## Independent checks

A reviewer received randomized answers, the assignment and historical files, without the key or cost data. A separate reviewer assessed the drain case against two specific defects. The pairs were graded after generation. Style, length and truncation can give clues to origin. A pass covers the named criteria only. One failed criterion fails the case. Otherwise any missing evidence leaves it unknown.

- **Drain.** Both identified the path to loading TP3 after a hard stop, though solo questioned intent. Only solo explained why the busy TP2 button disappeared. I ran the archived status method with an eligible mock card. Adding a stop socket changed the actions from `drain, drain_tp3` to `drain, hard_stop`. The repaired version retained all three.
- **Charts.** I applied the solo patch and recovered the historical chart blob `de88a11`. Both passed Node syntax and the four requested node colors plus axis font check. The original blob failed the styling check. Visual parity and interaction coverage remain untested.
- **Media.** Both covered the image admission race. The delivered investigation lost part of the music hook to truncation. I scored the visible answer, leaving that criterion unknown.
- **Retry.** Both understood the module launcher. The judge marked the delegated answer down for treating 150 iterations with two-second sleeps as a 300-second limit. Probe time is additional. Solo recognized probe time but combined mutually exclusive paths in its estimate. Both found no blocking correctness bug. This criterion is sensitive to how much precision the assignment requires.
- **Books.** I combined the two delivered repository reviews. Solo spotted a writer risk missed by the handoffs. The forwarded timestamp advances before processing can throw on a crossed book, so an older valid update can then be rejected. Solo also reversed the direction of reader clock skew. A leading reader increases the computed age and shortens the acceptance window. These are static observations on the archived commits. No live market system was exercised.

**Three pairs had both complete meters and known grades.** Divide total spend on those three by passes, including spending on failures. Delegation passed one for $0.7495 per pass. Solo passed three for $1.0015 each measured or $0.4213 warm. Counting both retry answers as adequate changes delegation to $0.3747 per pass, reversing the warm comparison. This sensitivity and the tiny sample rule out a reliable ranking.

## Reproduce the analysis offline

From the repository root, use Bash. These commands read the anonymous CSVs and run offline fixtures. The report recalculates charges from tokens, preserves missing attempts, and excludes incomplete or unknown pairs from both denominators.

```bash
/bin/bash -eo pipefail <<'SH'
cd benchmarks/harness
python3 -B parent_replay.py report ../../docs/harness-samples/parent-replay.csv \
  --quality ../../docs/harness-samples/parent-quality.csv
python3 -B parent_replay.py report ../../docs/harness-samples/parent-solo.csv --incomplete books
python3 -B -m unittest discover -p 'test_parent_*.py'
SH
```

The warm scenario transfers only excess fresh input on the first solo response to cache reads, matching the first attributed historical request. For Claude it transfers excess first-request short writes. All subsequent requests, outputs and tool costs stay observed. Claude usage is counted once per response ID and the final native aggregate prices the solo run. Codex uses individual response meters checked against completed turns. Pi uses completed turns and the same dated Ultrafast price in both arms. Usage includes repeated reads and reasoning. Partial child meters are separate lower bounds, never successful completions.

## Run a new sample privately

Use a private working directory outside the checkout. The sample command joins local native tool results to strict launcher telemetry, skips benchmarks, excludes IDs seen in multiple files and ranks by seed with one candidate per file per client. It cannot find launches with no result ID. Inspect the surrounding records for failures and unlinked launches. The sample and handoff hints contain private paths and IDs. Keep them local.

```bash
/bin/bash -eo pipefail <<'SH'
umask 077
dir=$(mktemp -d)
echo "$dir"
python3 -B benchmarks/harness/parent_replay.py sample \
  --since 2026-12-20T18:20:00+01:00 --seed dec27 --limit 5 --out "$dir/candidates.json"
SH
```

For each trusted assignment, make a private case JSON. Check the original client, provider, task, accessibility and historical scope before running. The nearby handoff record numbers are suggestions. Set `cut` before the first task-specific preparation, and `end` just past verification or delivery. Use zero-based indices, exclusive ends and the first block per Claude response. Classify attributable parent requests in `phases`. Everything else in the window is charged as mixed. This example uses the media indices with placeholders for private values.

```json
{
  "case": "media",
  "client": "codex",
  "transcript": "/private/path/to/rollout.jsonl",
  "cut": 78,
  "end": 123,
  "runs": ["replace-with-local-run-id"],
  "phases": {"81": "prepare", "86": "launch", "106": "poll"},
  "sources": [{
    "repo": "/private/path/to/local-inference",
    "rev": "f03cd2a",
    "files": ["gb10/acemusic/acemusic-wake-proxy.py", "gb10/imagegen/server.py"]
  }],
  "brief": "Inspect only these two files for where to gate media generation during TP3. Read-only, offline. Report races and minimal hooks."
}
```

- The evaluated windows were media [78,123), charts [65,328), switch [582,618), retry [907,916) and books [651,700). Source revisions and file sets follow the [pilot](harness-parent-solo.md). Retry omitted the prior review at [582,600). The Pi pair used separate subdirectories. The CSV records each phase and the solo response indices relative to the resumed stream.
- Put each repository in `sources`. Set `subdir` and `diff: true` for a commit comparison. For a reviewed uncommitted diff supply a top-level `patch` file against the specified base. Use optional `omit` ranges for earlier complete handoffs and `tree` to pin the dry-run Git tree. For a snapshot edit use `edit: true` on Codex. Claude and Pi are static read-only continuations.
- Include all child IDs. Linked retries are expanded automatically. Put additional retries in both `runs` and `retries`. List IDs recovered solely from telemetry in `unlogged` too. Verify their timing and attribution. Unsupported models and rates require a new adapter. The current clients are Codex Astra 6.3, Claude Opus 5.5 and Pi Fireworks DeepSeek 1214 Ultrafast with Fireworks Standard children. For Claude set `claude_host` to the verified original endpoint hostname. A hostname check cannot establish account equivalence.
- Run `/bin/bash -c 'python3 -B benchmarks/harness/parent_replay.py run "$1"' _ /private/case.json` for an offline preview. Append `--live /private/new-result` **inside the quoted command** to pay for a native continuation. Inspect the resulting private answer and diff. A start file without a summary is an unresolved attempt. Reconcile failures before any retry. The native clients use their installed routes, so verify the same provider and model first. Do not use this for live actions, untrusted tasks or prompts containing secrets.
- The runner creates a temporary Git repository from selected blobs, strips skill references and thinking blocks, forks a new native session and removes temporary copies on exit. Codex uses a private home, Claude a unique temporary project, and Pi a copied session with plugins disabled. Tools and current system prompts can differ from the original. Read-only tools can have wider read access than the selected files. The temporary directory alone provides no OS sandbox. Inspect for unexpected access. Raw prefixes, endpoint data, judge keys and model answers stay out of public artifacts.
- Use `blind DELEGATED.txt SOLO.txt --out NEW_DIR` under the same CLI. Give the judge only `packet.json`, reviewed source, brief and fixed criteria. Save a JSON object mapping both full labels to identical criterion names with values `pass`, `fail` or `unknown`. Use `score NEW_DIR GRADES.json` and record the per-criterion rows as in the paired checks CSV. Keep the mapping private until grading ends. For a trusted regression, `regression ORIGINAL DELEGATED SOLO PROGRAM ARG...` runs the same command in disposable copies. Use exit 1 only for a demonstrated defect, 0 for pass, other statuses for unknown. A control that cannot demonstrate the defect leaves both arms unknown.

## Guard review and calibration

Missing, malformed, duplicate or wrong-model usage fails or remains incomplete. An absent meter, an interrupted request, a poor grade or a failed control cannot improve a result. The offline fixtures exercise near misses, long contaminated inputs, branch selection, escaped Git environment variables, timeouts, missing commands, duplicate responses and incomplete retries. A benign stock Codex sentence about delegating work to the user initially caused rejection. Narrowing that match retained the actual skill reinjection failure. I reprocessed the same metered response without a second paid call.

Each live summary includes a hash of the runner and rate code, a hash of the input records, case and telemetry, and the actual Git tree and revisions. No verdict cache is used. New output directories prevent reusing an old pass. The original 57 pilot rows reproduce at the recorded precision. I also fed the captured native events back through the finished runner offline. All five answers and 91 new usage rows matched. On this Mac a local sampling pass returned 14 candidate files in 3.44 seconds. Repricing and scoring 91 usage rows averaged 0.83 ms over 200 runs. Six chart checks including the negative control took 0.29 seconds.
