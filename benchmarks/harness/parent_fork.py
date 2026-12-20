"""Private, bounded native solo continuations for trusted local assignments."""

from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess as sp
import tempfile
import uuid

from parent_history import MODELS, records, requests, checked_meter, meter

HANDOFF = re.compile(r"\bdelegat(?:e|ed|es|ion|ing)\b", re.I)


def scrub(x):
    if isinstance(x, list):
        return [scrub(y) for y in x]
    if isinstance(x, dict):
        return {k: scrub(v) for k, v in x.items()}
    if not isinstance(x, str) or not HANDOFF.search(x):
        return x
    x = re.sub(
        r"<!-- delegate:begin -->.*?<!-- delegate:end -->|<skill>\s*<name>delegate</name>.*?</skill>",
        "",
        x,
        flags=re.I | re.S,
    )
    # A skill read can share its tool result with unrelated files. Drop the tail conservatively.
    x = re.split(r"(?im)^(?:name: delegate\s*$|# Delegate coding work)", x, maxsplit=1)[
        0
    ]
    return "\n".join(
        "[omitted]" if HANDOFF.search(line) else line for line in x.split("\n")
    )


def lineage(client, rows):
    """Follow the selected branch, retaining parallel Claude tool results."""
    if client == "codex":
        if any(r["type"] == "compacted" for r in rows):
            raise ValueError("Select an uncompacted Codex window")
        return set(range(len(rows)))
    key, parent = ("uuid", "parentUuid") if client == "claude" else ("id", "parentId")
    by_id = {r[key]: i for i, r in enumerate(rows) if key in r}
    tip = max(
        i for i, r in enumerate(rows) if r["type"] in ("assistant", "user", "message")
    )
    chain = set()
    while tip is not None:
        if tip in chain:
            raise ValueError("Cyclic history")
        chain.add(tip)
        ancestor = rows[tip].get(parent)
        tip = by_id[ancestor] if ancestor else None
    if client == "claude":
        tools = {
            b["id"]
            for i in chain
            if rows[i]["type"] == "assistant"
            for b in rows[i]["message"]["content"]
            if b["type"] == "tool_use"
        }
        for i, r in enumerate(rows):
            if (
                r["type"] == "user"
                and isinstance(r["message"]["content"], list)
                and any(b.get("tool_use_id") in tools for b in r["message"]["content"])
            ):
                chain.add(i)
    return chain | {0}


def prefix(case, rows, uid, cwd):
    client = case["client"]
    active = lineage(client, rows[: case["cut"]])
    omit = set()
    for a, b in case.get("omit", []):
        if not 0 < a < b <= case["cut"]:
            raise ValueError("Invalid omission range")
        omit.update(range(a, b))
    out = []
    for i, r in enumerate(rows[: case["cut"]]):
        if i in omit or i not in active:
            continue
        if client == "codex":
            p = r["payload"]
            if i == 0:
                if r["type"] != "session_meta" or p["model_provider"] != "openai":
                    raise ValueError("Wrong Codex route")
                p = dict(
                    p,
                    id=uid,
                    session_id=uid,
                    cwd=str(cwd),
                    runtime_workspace_roots=[str(cwd)],
                )
                p.pop("git", None)
            elif r["type"] != "response_item" or p["type"] not in (
                "message",
                "function_call",
                "function_call_output",
                "custom_tool_call",
                "custom_tool_call_output",
            ):
                continue
            r = dict(r, payload=p, ordinal=len(out))
        elif client == "claude":
            if r["type"] not in ("user", "assistant"):
                continue
            m = dict(r["message"])
            if isinstance(m["content"], list):
                m["content"] = [
                    b
                    for b in m["content"]
                    if b["type"] not in ("thinking", "redacted_thinking")
                ]
                if not m["content"]:
                    continue
            r = dict(
                type=r["type"],
                message=m,
                sessionId=uid,
                uuid=r["uuid"],
                cwd=str(cwd),
                parentUuid=out[-1]["uuid"] if out else None,
                timestamp=r["timestamp"],
                isSidechain=False,
            )
        elif client == "pi":
            if not i:
                if r["type"] != "session":
                    raise ValueError("Missing Pi header")
                r = dict(r, id=uid, cwd=str(cwd))
            elif "parentId" in r:
                r = dict(r, parentId=out[-1]["id"] if len(out) > 1 else None)
            if r["type"] == "message":
                m = dict(r["message"])
                m.pop("toolsAdded", None)
                if m.get("role") == "assistant":
                    m["content"] = [
                        b
                        for b in m["content"]
                        if b["type"] not in ("thinking", "redacted_thinking")
                    ]
                    if not m["content"]:
                        continue
                r = dict(r, message=m)
        out.append(scrub(r))
    if len(out) < 2 or HANDOFF.search(json.dumps(out)):
        raise ValueError("Empty or contaminated prefix")
    return out


def environment():
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(root, *args, patch=None):
    return sp.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", "-C", str(root), *args],
        input=patch,
        env=environment(),
    )


def snapshot(case, work):
    """Materialize selected committed blobs only. No hooks, checkouts, remotes or original links."""
    git(work, "init", "-q", "--template=")
    revisions = []
    if not case["sources"] or not all(src["files"] for src in case["sources"]):
        raise ValueError("Empty snapshot")
    for src in case["sources"]:
        repo = Path(src["repo"]).resolve()
        rev = (
            git(
                repo,
                "rev-parse",
                "--verify",
                "--end-of-options",
                src["rev"] + "^{commit}",
            )
            .decode()
            .strip()
        )
        revisions.append(rev)
        base = work / src.get("subdir", "")
        for filename in src["files"] + (["diff.txt"] if src.get("diff") else []):
            path = base / filename
            if (
                not path.resolve().is_relative_to(work)
                or ".git" in path.parts
                or path.exists()
            ):
                raise ValueError("Invalid snapshot path")
            path.parent.mkdir(parents=True, exist_ok=True)
            data = (
                git(repo, "diff", "--no-ext-diff", rev + "^", rev, "--", *src["files"])
                if filename == "diff.txt" and src.get("diff")
                else git(repo, "cat-file", "blob", rev + ":" + filename)
            )
            path.write_bytes(data)
    if "patch" in case:
        diff = Path(case["patch"]).read_bytes()
        git(work, "apply", "--whitespace=nowarn", "-", patch=diff)
        for f, h in re.findall(
            rb"(?m)^diff --git a/(.*?) b/[^\n]+\nindex [a-f0-9]+\.\.([a-f0-9]+)", diff
        ):
            if not git(work, "hash-object", "--", f.decode()).startswith(h):
                raise ValueError("Patch mismatch")
        with (work / "diff.txt").open("xb") as stream:
            stream.write(diff)
    if any(p.is_symlink() for p in work.rglob("*")):
        raise ValueError("Unexpected link")
    git(work, "add", "-f", ".")
    tree = git(work, "write-tree").decode().strip()
    git(
        work,
        "-c",
        "user.name=Replay",
        "-c",
        "user.email=replay@localhost",
        "commit",
        "-qm",
        "snapshot",
    )
    return dict(revisions=revisions, tree=tree)


def command(client, uid, base, work, effort, edit):
    provider, model, _ = MODELS[client]
    if client != "codex" and edit:
        raise ValueError("Only Codex supports snapshot edits")
    env = dict(environment(), SHELL="/bin/bash")
    if client == "codex":
        home = base / "codex"
        home.mkdir()
        (home / "auth.json").symlink_to(Path.home() / ".codex/auth.json")
        env["CODEX_HOME"] = str(home)
        now = datetime.now()
        path = (
            home
            / "sessions"
            / now.strftime("%Y/%m/%d")
            / now.strftime(f"rollout-%Y-%m-%dT%H-%M-%S-{uid}.jsonl")
        )
        args = [
            "codex",
            "exec",
            "--ignore-user-config",
            "--disable",
            "multi_agent",
            "--disable",
            "plugins",
            "--disable",
            "memories",
            "-c",
            "project_doc_max_bytes=0",
            "-c",
            'approval_policy="never"',
            "-s",
            "workspace-write" if edit else "read-only",
            "-m",
            model,
            "-c",
            f'model_reasoning_effort="{effort}"',
            "--json",
            "resume",
            "--all",
            uid,
        ]
    elif client == "claude":
        project = re.sub("[^a-zA-Z0-9]", "-", str(work))
        path = Path.home() / ".claude/projects" / project / (uid + ".jsonl")
        args = [
            "claude",
            "--safe-mode",
            "--restricted",
            "--strict-mcp-config",
            "--tools",
            "Read,Grep,Glob",
            "--permission-mode",
            "dontAsk",
            "--model",
            model,
            "--effort",
            effort,
            "-p",
            "--resume",
            uid,
            "--fork-session",
            "--output-format",
            "stream-json",
            "--verbose",
        ]
    else:
        path = base / "fork.jsonl"
        args = [
            "pi",
            "-p",
            "--mode",
            "json",
            "--session",
            str(path),
            "--no-skills",
            "--no-extensions",
            "--no-mcp",
            "--no-context-files",
            "--no-prompt-templates",
            "--no-approve",
            "--tools",
            "read,grep,ls,find",
            "--provider",
            provider,
            "--model",
            model,
            "--thinking",
            effort,
        ]
    return args, path, env


def execute(args, env, cwd, timeout):
    with sp.Popen(
        args,
        cwd=cwd,
        env=env,
        stdin=sp.DEVNULL,
        stdout=sp.PIPE,
        stderr=sp.PIPE,
        start_new_session=True,
    ) as proc:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except BaseException as exc:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            if isinstance(exc, sp.TimeoutExpired):
                raise TimeoutError("Native replay timed out, usage unknown") from None
            raise
        if proc.returncode:
            raise RuntimeError(
                f"Native {args[0]} failed ({proc.returncode}), usage unknown"
            )
    return [json.loads(line) for line in stdout.splitlines() if line.strip()]


def read_result(client, events, tail):
    # The stock Codex developer prompt includes generic advice about user handoffs.
    if HANDOFF.search(
        json.dumps([tail, events]).replace("Avoid delegating work to the user", "")
    ):
        raise ValueError("Delegation surfaced during replay")
    if client == "codex":
        usage = [(i, checked_meter(client, m)) for i, m in requests(client, tail)]
        answers = [
            r["payload"]
            for r in tail
            if r["type"] == "response_item" and r["payload"].get("role") == "assistant"
        ]
        answer = (
            "\n".join(b.get("text", "") for b in answers[-1]["content"])
            if answers
            else ""
        )
        finished = [e["usage"] for e in events if e["type"] == "turn.completed"]
        if (
            not finished
            or events[-1]["type"] != "turn.completed"
            or any(
                sum(u[field] for _, u in usage) != sum(e[native] for e in finished)
                for field, native in [
                    ("inputs", "input_tokens"),
                    ("output", "output_tokens"),
                    ("cached", "cached_input_tokens"),
                ]
            )
        ):
            raise ValueError("Missing Codex meter")
    elif client == "claude":
        final = events[-1]
        messages = requests(client, events)
        for _, m in messages:
            checked_meter(client, m)
        if (
            final["type"] != "result"
            or final["is_error"]
            or not messages
            or set(final["modelUsage"]) != {MODELS[client][1]}
        ):
            raise ValueError("Incomplete Claude result")
        total = meter(client, final["usage"])
        total.update(
            requests=len(messages),
            first_write=messages[0][1]["usage"]["cache_creation_input_tokens"],
        )
        usage = [("all", total)]
        answer = final["result"]
    else:
        turns = [
            (i, e["message"]) for i, e in enumerate(events) if e["type"] == "turn_end"
        ]
        usage = [(i, checked_meter(client, m)) for i, m in turns]
        if (
            not turns
            or len({m["responseId"] for _, m in turns}) != len(turns)
            or turns[-1][1]["stopReason"] != "stop"
        ):
            raise ValueError("Incomplete Pi result")
        answer = "\n".join(
            b["text"] for b in turns[-1][1]["content"] if b["type"] == "text"
        )
    if not usage or not answer.strip():
        raise ValueError("Missing answer or usage")
    return answer, usage


def fork(case, rows, live=False, timeout=600):
    client = case["client"]
    uid = str(uuid.uuid4())
    with tempfile.TemporaryDirectory(prefix="solo-") as tmp:
        base = Path(tmp).resolve()
        work = base / "src"
        work.mkdir()
        provenance = snapshot(case, work)
        if "tree" in case and provenance["tree"] != case["tree"]:
            raise ValueError("Snapshot changed since preparation")
        history = prefix(case, rows, uid, work)
        prompt = (
            "Continue here. Do the scoped assignment yourself. No other agents, external actions, or access outside the current snapshot. Use relative paths. For shell commands use /bin/bash with pipefail. Stop after the result.\n"
            + case["brief"]
        )
        if HANDOFF.search(prompt):
            raise ValueError("Check assignment wording")
        effort = case.get("effort", "high")
        if effort not in ("minimal", "low", "medium", "high", "xhigh"):
            raise ValueError("Unknown effort")
        args, path, env = command(
            client, uid, base, work, effort, case.get("edit", False)
        )
        provenance["prefix_records"] = len(history)
        if not live:
            return provenance
        path.parent.mkdir(parents=True, exist_ok=client != "claude", mode=0o700)
        try:
            with path.open("x") as stream:
                for r in history:
                    print(json.dumps(r), file=stream)
            events = execute([*args, prompt], env, work, timeout)
            tail = list(records(path))[len(history) :]
            answer, usage = read_result(client, events, tail)
            git(work, "add", "-f", "-A", ".")
            patch = git(
                work, "diff", "--cached", "--no-ext-diff", provenance["tree"]
            ).decode()
            if patch and not case.get("edit"):
                raise ValueError("Read-only snapshot changed")
            return dict(provenance, answer=answer, patch=patch, usage=usage)
        finally:
            if client == "claude":
                shutil.rmtree(path.parent)
