# Local FreeHand 0.1.3 worker settings

16 December 2026 · [Prompt comparison](../docs/freehand-search.md) · [Astra live results](../docs/harness-cache-audit.md#live-fix) · [Provider patch, checks and rollback](astra-prompt-cache.md)

## Active behavior

The installed uv tool reads [worker-prompts.json](worker-prompts.json) from `~/.freehand/` or the explicit `FREEHAND_HOME`. A new session chooses an exact model ID when it assembles the first user message. A terminal model change before the first task takes effect. Resuming a conversation or switching after the first message preserves the original user context. Start a fresh session to change that context. The Responses cache fix selects its request layout on each call.

| Model ID | Additional search guidance |
|---|---|
| `gpt-6.3-astra` | None. The stable framework prompt goes into a leading developer message on the official Codex and OpenAI Responses endpoints. |
| `accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast` | Read known paths together. Use one scoped listing when paths are unknown. |
| All other models, including direct 1214 | Retain the previous bounded-search text. The direct and Ultrafast routes have different IDs. |

The old user file contained exactly [the benchmark rule](../benchmarks/harness/search.md). Its text is now the fallback in the profile file. The original and Python files are backed up in `~/.freehand/.before-worker-prompts.GcOKJvRL/`. The profile does not select a model, endpoint, credential or reasoning level. The configured default remains Claude Sonnet 5.5. Future user-level `AGENTS.md` text and trusted project instructions still load separately. A temporary benchmark home with no profile keeps the original behavior. A malformed profile raises a settings error rather than silently selecting a different prompt.

## Trying the DeepSeek decision rules

The [decision experiment](../docs/harness-decisions.md) has a [one-task launcher](decision_worker.py). Run it from the project directory with `FIREWORKS_API_KEY` set. This example tests the rule about when to edit.

```bash
"$HOME/.local/share/uv/tools/freehand-ai/bin/python" -I -B "$HOME/dev/vibe/freehand/decision_worker.py" --edit -p 'Fix the failing parser test and check the change.'
```

Use any combination of `--edit` (start editing once the cause and check are clear), `--group` (apply related edits before checking) and `--omit-context` (drop the transcript and image paragraph for text workers). Omit all three to use the stock system message. Removing the paragraph changes only the instructions. It leaves transcript permissions and compaction settings alone.

The launcher creates a fresh session with DeepSeek 1214 Standard, high reasoning and the status line off. It checks the stock and selected system messages against the [measured hashes](../docs/harness-samples/decision-manifest.json) and leaves the installation untouched. Local project trust, guidance, search profile and normal execution permissions still apply. The experiment used an isolated sandbox, frozen memory and a fixed direct-read instruction. Use the [benchmark runner](../benchmarks/harness/README.md#decision-instructions-in-freehand) for that setup. Run [the offline test](check_decision_worker.py) with the same Python interpreter to check all eight messages without making a provider request.

## Verification and reinstall

The [prompt selector](worker-prompts.patch) covers CLI, terminal and web session creation. The [offline checks](check_worker_prompts.py) exercise the actual CLI task assembly with network dispatch replaced, alternate profiles, unknown IDs, shared guidance, project trust and malformed JSON. Both an Astra and a DeepSeek live worker passed the UTF-8 streaming task after installation. The Astra smoke test reported 2,420 reads out of 5,025 input tokens. It first hit on request three.

A uv upgrade or reinstall may overwrite the Python patches. Existing processes need to reload the code. These commands apply to version 0.1.3 from the repository root. Reapply [the non-login shell patch](../docs/harness-tuning.md#freehand-on-the-same-proxy-question) and [the Astra provider patch](astra-prompt-cache.md) separately when missing. The worker installer checks that the original file exactly matches the benchmark instruction before moving it. It also accepts a previously installed matching profile. It stops on local changes instead of overwriting them.

```bash
/bin/bash freehand/install-worker-prompts.sh
"$HOME/.local/share/uv/tools/freehand-ai/bin/python" -I -B freehand/check_worker_prompts.py
"$HOME/.local/share/uv/tools/freehand-ai/bin/python" -I -B freehand/check_astra_cache.py
```

To return to one shared search style while retaining the selector, remove the two model-specific keys and keep the wildcard in the profile file. To revert the selector itself, restore the original user file from backup only if no new user instructions exist, archive the profile outside the active path and reverse `worker-prompts.patch` after checking for intervening edits. This leaves the separate cache and Bash fixes in place.

## Short fixes with independent tests

The [optional profile for short fixes](short-worker-prompts.json) contains the exact guidance tested in the [45-task study](../docs/harness-worker-tuning.md). For a dedicated worker with this file as its `worker-prompts.json`, use Astra at `--effort low` or Fireworks Ultrafast at `--effort max`. The latter adds batching and has weaker evidence. Keep status messages enabled. This profile is separate from the installed defaults. The earlier coding-only profile below is the Astra baseline for that study.

## Short Astra coding workers

For a dedicated worker that usually starts just below 1,024 tokens and makes several requests, the [coding profile](../benchmarks/harness/astra-coding.md) can bring cache reuse forward to the second request. See the [paired experiment](../docs/harness-cache-audit.md#second-request-reuse). The first request pays for all the extra guidance. A single-response task cannot recover that cost through a follow-up, and a prompt already over the threshold can qualify without it. The general Astra profile remains empty.

To create the measured profile in an isolated worker home, run this from the repo root with `FREEHAND_HOME` pointing to the existing dedicated directory. It creates a new file and refuses to replace an existing profile. For workers with a profile already, the only setting used by this experiment is the `gpt-6.3-astra` entry. The worker needs its own normal provider setup.

```bash
python3 - <<'PY'
import json, os
from pathlib import Path
home = Path(os.environ["FREEHAND_HOME"]).expanduser().resolve(strict=True)
if home == (Path.home() / ".freehand").resolve():
    raise SystemExit("Select a dedicated worker home")
text = Path("benchmarks/harness/astra-coding.md").read_text().strip()
with (home / "worker-prompts.json").open("x") as f:
    json.dump({"gpt-6.3-astra": text}, f, indent=2)
    f.write("\n")
PY
```
