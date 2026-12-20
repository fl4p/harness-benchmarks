# Cacheable FreeHand prompts for Astra 6.3

16 December 2026 · [Patch](astra-prompt-cache.patch) · [Offline checks](check_astra_cache.py) · [Original cache audit](../docs/harness-cache-audit.md)

FreeHand 0.1.3 sent its stable task instructions in the Responses API's top-level `instructions` field. [OpenAI's prompt caching guide](https://developers.openai.com/api/docs/guides/prompt-caching) explains that GPT-6.2 and later place this field after the conversation and charge the uncached input rate on every request. The patch sends the same text as the first developer message. This follows the [Pi adapter](../pi/packages/ai/src/api/openai-codex-responses.ts#L573).

The change applies only to the exact deployed model `gpt-6.3-astra` on `https://api.openai.com/v1` or `https://chatgpt.com/backend-api/codex`. An empty prompt, another model or a custom gateway keeps its original request format. FreeHand's OpenAI Chat Completions and Anthropic adapters stay untouched. The patch does not change authentication, session keys, retention settings, status messages, tool definitions or the transcript file. It inserts the message into a fresh copy of the input on each send. Changes to the prompt take effect on the next send. The position of this developer message relative to later messages has changed, which can affect model behavior.

The service still decides whether it can reuse an eligible prefix. Very short prompts and changing prefixes can miss. The patch does not pad prompts to reach the 1,024-token minimum. It adds no local cache and does not infer a hit when usage is unavailable.

## Installation and verification

The installed uv tool was patched on 16 December. Existing long-running processes need to reload the Python code before they use the change. To verify the current installation from the repository root, run

```bash
py="$HOME/.local/share/uv/tools/freehand-ai/bin/python"
"$py" -I -B freehand/check_astra_cache.py
```

A uv upgrade or reinstall can replace the adapter. To reapply to an unmodified 0.1.3 installation, check the installed version and use the exact patch from this directory. The script below saves a private backup, checks that the patch applies, runs the checks and prints the backup path. If FreeHand changes upstream, inspect its current request format before applying any older patch.

```bash
/bin/bash <<'BASH'
set -euo pipefail
tool="$HOME/.local/share/uv/tools/freehand-ai"
py="$tool/bin/python"
test "$("$py" -I -c 'from importlib.metadata import version; print(version("freehand-ai"))')" = 0.1.3
pkg="$("$py" -I -c 'from pathlib import Path; import freehand; print(Path(freehand.__file__).parent)')"
patch_file="$PWD/freehand/astra-prompt-cache.patch"
"$HOME/dev/bin/who-touched" "$pkg/runtime/providers.py" --since 2h
(cd "$pkg" && git apply --check "$patch_file")
backup="$(mktemp -d "$tool/.before-astra-cache.XXXXXXXX")"
cp -p "$pkg/runtime/providers.py" "$backup/providers.py"
printf 'Backup saved to %s\n' "$backup/providers.py"
(cd "$pkg" && git apply "$patch_file")
"$py" -I -B freehand/check_astra_cache.py
BASH
```

To remove just the local change, check for intervening edits and use the reverse patch. Run from the repository root.

```bash
/bin/bash <<'BASH'
set -euo pipefail
py="$HOME/.local/share/uv/tools/freehand-ai/bin/python"
pkg="$("$py" -I -c 'from pathlib import Path; import freehand; print(Path(freehand.__file__).parent)')"
patch_file="$PWD/freehand/astra-prompt-cache.patch"
"$HOME/dev/bin/who-touched" "$pkg/runtime/providers.py" --since 2h
(cd "$pkg" && git apply --reverse --check "$patch_file" && git apply --reverse "$patch_file")
BASH
```

## Validation

- The [offline suite](check_astra_cache.py) failed on the original adapter and passed on both the isolated candidate and installed copy. It exercises mocked HTTP sends, session affinity, omitted reasoning fragments, tool results, retries, trace reconstruction, changes of prompt, summary requests and untouched routes. It checks wire structure only. It does not assert an upstream hit.
- I verified the stored request hashes in the [original experiment](../docs/harness-paired.md) and reconstructed all 324 requests from 90 plain FreeHand Astra sessions through the original adapter. In the patched adapter, the new first developer message held the original instructions exactly once. All remaining input items and other fields were unchanged. All 234 follow-ups retained the entire prior input as their prefix.
- Across seven samples of 150 passes over those 324 requests, the original and installed adapters took about 1.03 and 1.27 microseconds per request respectively to construct the body. The additional 0.24 microseconds excludes serialization and network time.
- The SHA-256 of `runtime/providers.py` before installation was `78b5ef0335d8b1052f2a098c72a83d5b04db60815c6e8fb74a222c3d062817c2`. Both installed and isolated patched copies were `1e76c8e359d3fa04a79ae2b5aebe2a8a402df46b77c7f059462e7398a3d2b968`. The patch itself was `079a0e253aca5ddb08c5b07fb0acd9ec5c2ad081f368acfa1eee25927937af7e`.
