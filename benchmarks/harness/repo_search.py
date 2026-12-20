"""Matched FreeHand source-location checks on a read-only Pi snapshot."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import io
import json
import os
from pathlib import Path
import random
import re
import subprocess
import tarfile
import tempfile
import time

import run
from paired_stats import write_csv
from price import price

REV = "9da0416f2bb5bb217549391033a19f4a1671c787"
AI = "ai/src/"
CORE = "coding-agent/src/core/"
MCP = "mcp/src/"
CODE = "codemode/src/"
# Prompt text is separate from the grader. Values are checked against the pinned source.
TASKS = {
    "limits": (
        "What is the default number of results for the find tool, the default grep result count, and the maximum characters per grep match line?",
        (CORE + "tools/find", "DEFAULT_LIMIT", 1000),
        (CORE + "tools/grep", "DEFAULT_LIMIT", 100),
        (CORE + "tools/truncate", "GREP_MAX_LINE_LENGTH", 500),
    ),
    "warm": (
        "Find the maximum overall prompt warming age in ms, maximum idle warming age in ms, and the maximum OpenAI prompt cache key length.",
        (AI + "cache-warming", "CACHE_WARMING_MAX_AGE_MS", 3600000),
        (AI + "cache-warming", "CACHE_WARMING_MAX_IDLE_AGE_MS", 1800000),
        (AI + "api/openai-prompt-cache", "OPENAI_PROMPT_CACHE_KEY_MAX_LENGTH", 64),
    ),
    "websocket": (
        "For the OpenAI Codex Responses transport, find the default WebSocket connect timeout, session socket cache TTL and session socket maximum age, all in ms.",
        (
            AI + "api/openai-codex-responses",
            "DEFAULT_WEBSOCKET_CONNECT_TIMEOUT_MS",
            15000,
        ),
        (AI + "api/openai-codex-responses", "SESSION_WEBSOCKET_CACHE_TTL_MS", 300000),
        (AI + "api/openai-codex-responses", "SESSION_WEBSOCKET_MAX_AGE_MS", 2700000),
    ),
    "mcp": (
        "For the MCP package find the default client request timeout in ms, maximum list pages, and the byte limit on MCP tool output.",
        (MCP + "client", "DEFAULT_REQUEST_TIMEOUT_MS", 30000),
        (MCP + "client", "MAX_LIST_PAGES", 1000),
        (MCP + "output-limit", "MCP_OUTPUT_MAX_BYTES", 20480),
    ),
    "exec": (
        "Find the coding agent core exec delay before force killing in ms, the Bash tool structured output byte cap, and the count of Bash preview lines in the UI renderer.",
        (CORE + "exec", "FORCE_KILL_DELAY_MS", 5000),
        (CORE + "tools/bash", "STRUCTURED_OUTPUT_MAX_BYTES", 1048576),
        (CORE + "tools/renderers/bash", "BASH_PREVIEW_LINES", 5),
    ),
    "session": (
        "When loading session lists, what are the concurrency caps on session info loads and discovery loads, and the session header read buffer size in bytes?",
        (CORE + "session-manager", "MAX_CONCURRENT_SESSION_INFO_LOADS", 10),
        (CORE + "session-manager", "MAX_CONCURRENT_SESSION_DISCOVERY_LOADS", 64),
        (CORE + "session-manager", "SESSION_HEADER_READ_BUFFER_SIZE", 4096),
    ),
    "packages": (
        "Find the package manager's network timeout in ms, its captured output tail length in characters and the remote catalog provider refresh interval in ms.",
        (CORE + "package-manager", "NETWORK_TIMEOUT_MS", 10000),
        (CORE + "package-manager", "CAPTURED_OUTPUT_TAIL_CHARS", 8000),
        (
            CORE + "remote-catalog-provider",
            "REMOTE_CATALOG_REFRESH_INTERVAL_MS",
            14400000,
        ),
    ),
    "declarations": (
        "For codemode find the default input schema size cap in characters for declarations, the default remote memory limit in bytes for Cloudflare, and the inline runtime stack size limit in bytes.",
        (CODE + "declarations", "DEFAULT_INPUT_SCHEMA_MAX_CHARS", 16000),
        (CODE + "cloudflare", "DEFAULT_REMOTE_MEMORY_LIMIT_BYTES", 33554432),
        (CODE + "runtime/inline", "INLINE_MAX_STACK_SIZE", 262144),
    ),
    "providers": (
        "Find the Mistral provider's tool call ID length, the Bedrock diagnostic value character cap and the maximum number of images in OpenAI Decisions.",
        (AI + "api/mistral-conversations", "MISTRAL_TOOL_CALL_ID_LENGTH", 9),
        (AI + "api/bedrock-converse-stream", "MAX_BEDROCK_DIAGNOSTIC_VALUE_CHARS", 200),
        (AI + "api/openai-decisions", "MAX_IMAGES", 128),
    ),
    "estimation": (
        "In the AI package find the estimated character count per image, the fixed context safety token margin in simple options, and the minimum reserved answer tokens in that same module.",
        (AI + "utils/estimate", "ESTIMATED_IMAGE_CHARS", 4800),
        (AI + "api/simple-options", "CONTEXT_SAFETY_TOKENS", 4096),
        (AI + "api/simple-options", "MIN_ANSWER_TOKENS", 1024),
    ),
    "transport": (
        "In MCP transport code find the streamable HTTP reconnect maximum retry count, stdio stdin close grace in ms and default maximum transport message size in bytes.",
        (MCP + "transports/streamable-http", "DEFAULT_RECONNECT_MAX_RETRIES", 5),
        (MCP + "transports/stdio", "STDIN_CLOSE_GRACE_MS", 500),
        (MCP + "transports/transport", "DEFAULT_MAX_MESSAGE_BYTES", 16777216),
    ),
    "logs": (
        "In coding agent code find the maximum crash record count, skill description character limit and MCP extension log size limit in bytes.",
        (CORE + "crash-log", "MAX_CRASH_RECORDS", 5),
        (CORE + "skills", "MAX_DESCRIPTION_LENGTH", 1024),
        ("coding-agent/src/extensions/mcp/log", "MAX_LOG_BYTES", 5242880),
    ),
}

RULES = (
    "Use /bin/bash. Work only in this isolated directory. Inspect the read-only packages/ TypeScript snapshot. "
    "Write answer.json as an ordered array of three [path, constant, value] arrays in question order. "
    "Use definition paths starting packages/ and ending .ts, exact constant names and evaluated JSON numbers. "
    "Keep other files unchanged and summarize briefly."
)


def gold(task):
    return [["packages/" + p + ".ts", k, v] for p, k, v in TASKS[task][1:]]


def snapshot(root):
    paths = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", REV, "packages"],
        cwd=run.REPO / "pi",
        text=True,
    ).splitlines()
    paths = [
        s
        for s in paths
        if re.fullmatch(r"packages/[a-z-]+/src/[A-Za-z0-9._/-]+\.ts", s)
    ]
    blob = subprocess.check_output(
        ["git", "archive", REV, "--", *paths], cwd=run.REPO / "pi"
    )
    with tarfile.open(fileobj=io.BytesIO(blob)) as archive:
        for entry in archive:
            if entry.isfile() and entry.name in paths:
                dest = root / entry.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.extractfile(entry).read())
    for task in TASKS:
        for f, k, value in gold(task):
            match = re.search(
                r"\bconst " + k + r" = ([0-9_ *]+);", (root / f).read_text()
            )
            if not match:
                raise ValueError(f"{k} missing in {f}")
            from math import prod

            if prod(int(i) for i in match[1].split("*")) != value:
                raise ValueError(f"Mismatched target {k}")
    print(len(paths), "TypeScript files, 36 verified constants", flush=True)


def trial(root, job):
    record = dict(job, grade="unverified", start_s=time.time())
    d = root / f"trial-{job['order']:03d}"
    work = d / "work"
    (work / ".tmp").mkdir(parents=True)
    subprocess.run(
        ["/bin/cp", "-cR", root / "deps/packages", work / "packages"], check=True
    )
    env = {k: os.environ[k] for k in ("USER", "HOME", "LANG") if k in os.environ}
    env.update(
        SHELL="/bin/bash",
        TMPDIR=str(work / ".tmp") + "/",
        PATH="/bin:/opt/homebrew/bin:" + os.environ["PATH"],
        PYTHONPATH=str(root / "deps"),
        PYTHONDONTWRITEBYTECODE="1",
    )
    client = job["client"]
    model = job["model"]
    question = TASKS[job["task"]][0]
    start = time.monotonic()
    try:
        cmd = run.freehand(d, client, env, RULES, question, False, model)
        with (d / "sandbox.sb").open("a") as profile:
            profile.write(
                f"(deny file-write* (subpath {json.dumps(str(work / 'packages'))}))\n"
            )
            profile.write(
                f"(allow file-read-metadata (literal {json.dumps(str(d))}))\n"
            )
        with (d / "log").open("w") as log, (d / "errors").open("w") as errors:
            start = time.monotonic()
            subprocess.run(
                cmd,
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=errors,
                timeout=180,
                check=True,
            )
            record["wall_s"] = round(time.monotonic() - start, 3)
        record.update(run.metrics(d, client, model))
        (session,) = (d / "fh/sessions").iterdir()
        prompt = (session / "task.md").read_text()
        if (
            question not in prompt
            or RULES not in prompt
            or prompt.count((run.HERE / "search.md").read_text().strip())
            != int(client == "freehand-rules")
        ):
            raise ValueError("Wrong task or condition")
        record.update(price(record))
        try:
            actual = run.read(work / "answer.json")
        except (FileNotFoundError, json.JSONDecodeError):
            actual = None
        expected = gold(job["task"])
        record["correct"] = (
            sum(x == y for x, y in zip(actual, expected))
            if isinstance(actual, list)
            else 0
        )
        record["grade"] = "pass" if actual == expected else "fail"
    except Exception as e:
        record["error"] = type(e).__name__
        record.setdefault("wall_s", round(time.monotonic() - start, 3))
    record["end_s"] = time.time()
    (d / "record.json").write_text(json.dumps(record))
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    jobs = [
        dict(task=t, model=m, client=h)
        for t in TASKS
        for m in ("ultra", "astra")
        for h in ("freehand", "freehand-rules")
    ]
    random.Random(20261216).shuffle(jobs)
    jobs = [dict(j, order=i) for i, j in enumerate(jobs, 1)]
    if not args.live:
        with tempfile.TemporaryDirectory() as tmp:
            snapshot(Path(tmp))
        return
    run.credentials()
    if not os.environ.get("FIREWORKS_API_KEY"):
        raise RuntimeError("Missing Fireworks key")
    root = Path(tempfile.mkdtemp(prefix="harness-repo.", dir="/tmp")).resolve()
    print(root, flush=True)
    snapshot(root / "deps")
    files = [
        Path(__file__),
        Path(run.__file__),
        run.HERE / "meter.py",
        run.HERE / "search.md",
        run.HERE / "price.py",
    ]
    (root / "manifest.json").write_text(
        json.dumps(
            dict(
                commit=REV,
                jobs=jobs,
                sha256={
                    p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files
                },
            ),
            indent=2,
        )
    )
    with ThreadPoolExecutor(12) as pool:
        results = []
        for f in as_completed([pool.submit(trial, root, j) for j in jobs]):
            results.append(f.result())
            if len(results) % 8 == 0:
                print(
                    len(results), Counter(row["grade"] for row in results), flush=True
                )
    write_csv(root / "repo-results.csv", sorted(results, key=lambda r: r["order"]))


if __name__ == "__main__":
    main()
