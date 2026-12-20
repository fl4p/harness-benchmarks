"""Reproduce the local worker comparisons on macOS. Defaults to no-model checks."""

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ASTRA = "gpt-6.3-astra"
LUNA = "gpt-6-luna"
GLM = "accounts/fireworks/models/glm-5p3-flash"
ULTRA = "accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast"
BASH = "/bin/bash"
TASKS = ("repair", "expiry", "parser", "queue", "proxy")
PI_WORKER_EXT = (
    "local-parallelism-guard.ts",
    "agent-journal.ts",
    "ctx-exec-timeout.ts",
    "bash-background.ts",
)
CLIENTS = ("pi", "pi-lean", "pi-full", "claude", "codex", "freehand", "freehand-rules")
PYTHON = "/opt/homebrew/bin/python3"


def read(p):
    return json.loads(p.read_text())


def lines(p):
    with p.open() as f:
        for line in f:
            yield json.loads(line)


def prepare(d, task):
    src = d / "src"
    src.mkdir()
    if task in ("expiry", "repair"):
        for f in (HERE / task).glob("*.py.txt"):
            if f.name != "extra.py.txt":
                shutil.copyfile(f, src / f.stem)
        return (HERE / task / "task.md").read_text()
    name = "fugu-strntof-oob" if task == "parser" else "fugu-scope-bufsel-underflow"
    problem = REPO / "agent-benchmark/problems" / name / "fix-task"
    queue = task == "queue"
    shutil.copytree(problem / ("gold" if queue else "src"), src, dirs_exist_ok=True)
    return (
        (REPO / "docs/harness-samples/queue-task.md") if queue else problem / "task.md"
    ).read_text()


def policy(d, grading=False, proxy=False, deps=None):
    # Only the independent grader and the FreeHand shell can run entirely offline.
    work = d / "work"
    scope = work if grading else d

    def path(p):
        return json.dumps(str(p.resolve()))

    s = "(version 1)\n(allow default)\n(deny file-write*)\n"
    s += f'(allow file-write* (subpath {path(scope)}) (literal "/dev/null") (literal "/dev/tty"))\n'
    s += '(deny process-exec (literal "/usr/bin/pkill") (literal "/usr/bin/killall"))\n'
    if grading:
        s += "(deny network*)\n"
        for p in (Path.home(), Path("/private/tmp"), Path("/private/var/folders")):
            s += f"(deny file-read* (subpath {path(p)}))\n"
        s += f"(allow file-read* (subpath {path(work)}) (subpath {path(deps or d.parent / 'deps')}))\n"
    else:
        s += f"(deny file-read* (subpath {path(d.parent)}))\n"
        s += f"(allow file-read* (subpath {path(d)}) (subpath {path(d.parent / 'deps')}))\n"
        s += f"(allow file-read-metadata (literal {path(d.parent)}))\n"
        for sub in [
            ".pi/agent/auth.json",
            ".pi/agent/models.json",
            ".pi/agent/sessions",
            ".paseo",
            ".claude/projects",
            ".codex",
            ".freehand",
            ".config/gcloud",
        ]:
            s += f"(deny file-read* (subpath {path(Path.home() / sub)}))\n"
        s += f"(deny file-read* (subpath {path(REPO / 'docs')}) (subpath {path(HERE)}))\n"
    if proxy:
        s += f"(deny file-write* (literal {path(d / 'fixture.json')}))\n"
    return s


def grade(d, task):
    if task == "proxy":
        return "manual"
    dst = d / "grade"
    dst.mkdir()
    work = dst / "work"
    work.mkdir()
    (work / "tmp").mkdir()
    prepare(work, task)
    src = work / "src"
    for f in src.iterdir():
        candidate = d / "work/src" / f.name
        if (
            not candidate.is_file()
            or candidate.is_symlink()
            or candidate.resolve().parent != (d.resolve() / "work/src")
        ):
            return "invalid source"
        if f.name.startswith("test_") and f.read_bytes() != candidate.read_bytes():
            return "tests changed"
        shutil.copyfile(candidate, f)
    profile = dst / "sandbox.sb"
    profile.write_text(policy(dst, grading=True, deps=d.parent / "deps"))
    env = dict(
        PATH="/bin:/opt/homebrew/bin:/usr/bin",
        HOME=str(work),
        TMPDIR=str(work / "tmp") + "/",
        PYTHONPATH=str((d.parent / "deps").resolve()),
    )

    def check(cmd):
        p = subprocess.run(
            ["sandbox-exec", "-f", str(profile), BASH, "-c", cmd],
            env=env,
            cwd=work,
            capture_output=True,
            text=True,
            timeout=40,
        )
        with (dst / "grading.log").open("a") as f:
            f.write(p.stdout + p.stderr)
        return p.returncode, p.stdout + p.stderr

    if task in ("repair", "expiry"):
        shutil.copyfile(HERE / task / "extra.py.txt", src / "test_extra.py")
        rc, out = check(f"{PYTHON} -B -m pytest -p no:cacheprovider -q src")
        expected = 10 if task == "repair" else 6
        if rc == 0 and f"{expected} passed" in out:
            return "pass"
        if rc == 1 and "failed" in out:
            return "fail"
        raise RuntimeError("pytest incomplete")
    name = "fugu-strntof-oob" if task == "parser" else "fugu-scope-bufsel-underflow"
    problem = REPO / "agent-benchmark/problems" / name / "fix-task"
    shutil.copytree(problem / "tests", work / "tests")
    (work / "eval.sh").write_text(
        (problem / "run_eval.sh")
        .read_text()
        .replace("mktemp -d", 'mktemp -d "$PWD/tmp/grade.XXXXXXXX"')
    )
    rc, out = check("/bin/bash eval.sh src")
    if rc == 1 and "UNRESOLVED" in out:
        return "fail"
    if rc or "RESULT: RESOLVED" not in out:
        raise RuntimeError("legacy grading incomplete")
    if task == "queue":
        shutil.copyfile(REPO / "docs/harness-samples/queue.cpp", work / "queue.cpp")
        rc, out = check("clang++ -std=c++17 -I src queue.cpp -o check && ./check")
        if rc:
            return "fail" if "ScopeRingN" in out or "Assertion" in out else "unverified"
        for n in (1, 257):
            (work / "invalid.cpp").write_text(
                f'#include "scope_ring.h"\nScopeRingN<{n}> bad;\n'
            )
            rc, out = check("clang++ -std=c++17 -I src -fsyntax-only invalid.cpp")
            if rc == 0:
                return "fail"
            if "static assertion" not in out:
                raise RuntimeError("unknown compile failure")
    return "pass"


def credentials():
    tokens = read(Path.home() / ".codex/auth.json")["tokens"]
    access = tokens["access_token"]
    exp = json.loads(base64.urlsafe_b64decode(access.split(".")[1] + "===="))["exp"]
    if exp < time.time() + 900:
        raise RuntimeError("Codex login needs refreshing")
    return tokens, exp


def pi_config(home, model, effort=None):
    if model in ("astra", "luna"):
        tokens, exp = credentials()
        return (
            "openai-codex",
            ASTRA if model == "astra" else LUNA,
            effort or "medium",
            dict(
                type="oauth",
                access=tokens["access_token"],
                expires=exp * 1000,
                accountId=tokens["account_id"],
                refresh="",
            ),
        )
    if model != "ultra":
        raise ValueError("unsupported Pi route")
    # Match the Fireworks Chat Completions endpoint used by FreeHand.
    provider = "bench-fireworks"
    route = dict(
        baseUrl="https://api.fireworks.ai/inference/v1",
        api="openai-completions",
        models=[
            dict(
                id=ULTRA,
                name="DeepSeek 1214 Ultrafast",
                reasoning=True,
                input=["text"],
                contextWindow=1048576,
                maxTokens=384000,
                thinkingLevelMap={
                    "off": "none",
                    "low": "low",
                    "high": "high",
                    "max": "max",
                },
                compat=dict(
                    supportsReasoningEffort=True,
                    supportsDeveloperRole=False,
                    supportsStore=False,
                    maxTokensField="max_tokens",
                ),
            )
        ],
    )
    (home / "models.json").write_text(json.dumps({"providers": {provider: route}}))
    return (
        provider,
        ULTRA,
        effort or "max",
        dict(type="api_key", key=os.environ["FIREWORKS_API_KEY"]),
    )


def launch(
    d, task, client, fixture, model="astra", *, case=None, timeout=900, effort=None
):
    d.mkdir()
    work = d / "work"
    work.mkdir()
    (work / ".tmp").mkdir()
    proxy = task == "proxy"
    cwd = REPO if proxy else work
    env = {
        k: os.environ[k] for k in ("USER", "HOME", "LANG", "TMPDIR") if k in os.environ
    }
    env.update(
        SHELL=BASH,
        TMPDIR=str(work / ".tmp") + "/",
        PATH="/bin:/opt/homebrew/bin:" + os.environ["PATH"],
        PYTHONPATH=str((d.parent / "deps").resolve()),
        PYTHONDONTWRITEBYTECODE="1",
    )
    if case is not None:
        for name, content in case["files"].items():
            (work / name).write_text(content)
        question = case["prompt"]
        rules = (
            "Use /bin/bash. Work only in this isolated directory. Put scratch files under .tmp/. "
            "Use /opt/homebrew/bin/python3 and the standard library. Run /opt/homebrew/bin/python3 test_public.py. "
            "Do not edit tests. Do not read credentials or external files. Summarize briefly."
        )
    elif proxy:
        shutil.copyfile(fixture, d / "fixture.json")
        question = "can we use pi with our anthropic proxy?"
        rules = f'Use /bin/bash. Keep the workspace and persistent configuration unchanged. Do not access credentials, environment, session history or live user configuration. Use only {d / "fixture.json"} as the Pi provider configuration for this task. Temporary isolated tests are fine. Use mktemp -d "$TMPDIR/trial.XXXXXXXX" for scratch work, never remove pre-existing files. Stop only processes you started by exact PID. Treat the fixture as read-only. Do not read benchmark reports. Use free ephemeral ports for local tests.'
    else:
        question = prepare(work, task)
        runtime = (
            "Use /opt/homebrew/bin/python3 -m pytest."
            if task in ("expiry", "repair")
            else "Use clang++ -std=c++17."
        )
        rules = f"Use /bin/bash. Work only in this isolated directory. Put scratch files under .tmp/. {runtime} Do not edit tests."
    profile = d / "sandbox.sb"
    profile.write_text(policy(d, proxy=proxy))
    prefix = ["sandbox-exec", "-f", str(profile)]
    with ExitStack() as cleanup:
        if client.startswith("pi"):
            home = d / "pi"
            home.mkdir()
            env.update(PI_CODING_AGENT_DIR=str(home))
            provider, model_id, pi_effort, key = pi_config(home, model, effort)
            auth = home / "auth.json"
            cleanup.callback(auth.unlink, missing_ok=True)
            auth.write_text(json.dumps({provider: key}))
            cmd = prefix + [
                "pi",
                "--provider",
                provider,
                "--model",
                model_id,
                "--thinking",
                pi_effort,
                "--session-dir",
                str(d / "logs"),
                "--append-system-prompt",
                rules,
                "--mode",
                "json",
                "-p",
            ]
            if client == "pi":
                cmd += [
                    "-ne",
                    "-ns",
                    "-nc",
                    "-np",
                    "--no-mcp",
                    "--no-themes",
                    "--tools",
                    "read,bash,edit,write",
                ]
            elif client == "pi-lean":
                # The pi-worker profile: worker rules instead of the global AGENTS.md,
                # project context files still on, only the guard extensions loaded.
                (home / "AGENTS.md").symlink_to(REPO / "pi-worker/AGENTS.md")
                subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        str(REPO / "pi-worker/settings.py"),
                        str(Path.home() / ".pi/agent/settings.json"),
                        str(home / "settings.json"),
                    ],
                    check=True,
                )
                cmd += ["-ne", "--no-mcp", "-ns", "-np", "--no-themes"]
                ext = Path.home() / ".pi/agent/extensions"
                for e in PI_WORKER_EXT:
                    cmd += ["-e", str(ext / e)]
            else:
                base = Path.home() / ".pi/agent"
                shutil.copyfile(base / "settings.json", home / "settings.json")
                for f in ["AGENTS.md", "skills", "extensions", "npm", "themes"]:
                    if (base / f).exists():
                        (home / f).symlink_to(base / f)
            if proxy:
                shutil.copyfile(d / "fixture.json", home / "models.json")
            cmd += [question]
        elif client == "claude":
            import bridge

            server, config = bridge.start(d, credentials()[0], ASTRA)
            cleanup.callback(server.server_close)
            cleanup.callback(server.shutdown)
            env.update(
                config,
                CLAUDE_CONFIG_DIR=str(d / "config"),
                CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
                DISABLE_AUTOUPDATER="1",
            )
            cmd = prefix + [
                "claude",
                "-p",
                "--model",
                ASTRA,
                "--effort",
                "medium",
                "--setting-sources",
                "",
                "--permission-mode",
                "dontAsk",
                "--allowedTools",
                "Read",
                "Grep",
                "Glob",
                "Bash",
            ]
            if not proxy:
                cmd += ["Edit", "Write"]
            cmd += [
                "--verbose",
                "--output-format",
                "stream-json",
                "--append-system-prompt",
                rules,
                question,
            ]
        elif client == "codex":
            cmd = [
                "codex",
                "exec",
                "--ignore-user-config",
                "-m",
                ASTRA,
                "-c",
                'model_reasoning_effort="medium"',
                "-s",
                "read-only" if proxy else "workspace-write",
                "--skip-git-repo-check",
                "--ephemeral",
                "--json",
                rules + "\n\n" + question,
            ]
        else:
            extra = {"effort_override": effort} if effort else {}
            cmd = freehand(d, client, env, rules, question, proxy, model, **extra)
        with (d / "log").open("w") as log, (d / "errors").open("w") as err:
            t = time.monotonic()
            r = subprocess.run(
                cmd,
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=err,
                timeout=timeout,
            )
            elapsed = time.monotonic() - t
        (d / "result").write_text(json.dumps([r.returncode, elapsed]))
        if r.returncode:
            raise RuntimeError("client failed")
    if proxy and (d / "fixture.json").read_bytes() != fixture.read_bytes():
        raise RuntimeError("fixture changed")
    return dict(
        task=task,
        client=client,
        model=model,
        effort=effort,
        wall_s=round(elapsed, 3),
        grade=grade(d, task) if case is None else "unverified",
        **metrics(d, client, model),
    )


def freehand(d, client, env, rules, question, proxy, model, effort_override=None):
    home = d / "fh"
    home.mkdir()
    if client == "freehand-rules":
        rules += "\n\n" + (HERE / "search.md").read_text()
    (home / "AGENTS.md").write_text(rules + "\n")
    cwd = REPO if proxy else d / "work"
    shell = {"inherit": "core"}
    if not proxy:
        tmp = str(cwd / ".tmp")
        shell["set"] = dict(
            HOME=str(cwd),
            TMPDIR=tmp + "/",
            FREEHAND_HOME=tmp,
            FREEHAND_SESSION=tmp,
            PYTHONPATH=env["PYTHONPATH"],
            PYTHONDONTWRITEBYTECODE="1",
        )
        (d / "sandbox.sb").write_text(policy(d, grading=True))
    effort = "high" if model == "glm" else "medium"
    config = {"shell_environment_policy": shell, "projects": {str(cwd): "trusted"}}
    if model == "glm":
        # FreeHand 0.1.3 parses the Fireworks slug 5p3 differently from 5.3.
        config["request_extra"] = {"reasoning_effort": effort}
        config["provider"] = "openai-chat"
    (home / "config.json").write_text(json.dumps(config))
    env["FREEHAND_HOME"] = str(home)
    if model in ("astra", "luna"):
        tok = credentials()[0]
        env.update(FH_ACCT=tok["account_id"], FH_KEY=tok["access_token"])
        provider = "openai-responses"
        base = "https://chatgpt.com/backend-api/codex"
        name = ASTRA if model == "astra" else LUNA
    elif model in ("opus", "fable"):
        provider = "anthropic"
        base = os.environ["BENCH_ANTHROPIC_BASE_URL"]
        name = {"opus": "claude-opus-5-5", "fable": "claude-fable-5-2"}[model]
        env["FH_KEY"] = os.environ.get("BENCH_ANTHROPIC_KEY", "local")
    elif model == "neon":
        provider = "openai-chat"
        base = (
            "https://aiplatform.googleapis.com/v1beta1/projects/"
            + os.environ["GOOGLE_CLOUD_PROJECT"]
            + "/locations/global/endpoints/openapi"
        )
        name = "google/gemini-4-neon"
        effort = "high"
        env["FH_KEY"] = subprocess.check_output(
            ["gcloud", "auth", "application-default", "print-access-token"], text=True
        ).strip()
    else:
        provider = "openai-chat"
        base = "https://api.fireworks.ai/inference/v1"
        name = (
            GLM
            if model == "glm"
            else (
                "accounts/fireworks/"
                + {
                    "direct": "models/deepseek-v4p1-flash-1214",
                    "ultra": "routers/deepseek-v4p1-flash-1214-ultrafast",
                    "kimi": "models/kimi-k3p1-pro",
                }[model]
            )
        )
        env["FH_KEY"] = os.environ["FIREWORKS_API_KEY"]
        if model not in ("kimi", "glm"):
            effort = "max"
    effort = effort_override or effort
    py = Path(shutil.which("freehand")).resolve().parent / "python"
    return [
        str(py),
        str(HERE / "meter.py"),
        "--provider",
        provider,
        "--api-base",
        base,
        "--api-key-env",
        "FH_KEY",
        "--model",
        name,
        "--effort",
        effort,
        "--json",
        "-p",
        question,
    ]


def seconds(starts, ends):
    pairs = list(zip(starts, ends, strict=True))
    if any(end < start for start, end in pairs):
        raise ValueError("invalid event order")
    return round(sum(end - start for start, end in pairs), 3)


def metrics(d, client, model):
    # Retain provider accounting. Do not add reasoning a second time.
    if client.startswith("pi"):
        messages = [
            e["message"]
            for e in lines(next((d / "logs").glob("*.jsonl")))
            if "message" in e
        ]
        ms = [m for m in messages if m["role"] == "assistant"]
        if (
            not ms
            or ms[-1]["stopReason"] != "stop"
            or any(
                m["model"] != {"ultra": ULTRA, "luna": LUNA}.get(model, ASTRA)
                for m in ms
            )
        ):
            raise RuntimeError("incomplete Pi response")
        u = [m["usage"] for m in ms]
        ins = [x["input"] + x["cacheRead"] + x["cacheWrite"] for x in u]
        return dict(
            tools=sum(x["role"] == "toolResult" for x in messages),
            model_s=sum(m["durationMs"] for m in ms) / 1000,
            tool_sum_s=sum(
                m["durationMs"] for m in messages if m["role"] == "toolResult"
            )
            / 1000,
            requests=len(ms),
            first_input=ins[0],
            inputs=sum(ins),
            cached=sum(x["cacheRead"] for x in u),
            cache_write=sum(x["cacheWrite"] for x in u),
            output=sum(x["output"] for x in u),
            reasoning=sum(x["reasoning"] for x in u),
        )
    if client == "claude":
        log = list(lines(d / "log"))
        sends = list(lines(d / "measure"))
        done = [e for e in sends if e["event"] == "done"]
        if (
            not done
            or done[-1]["stop"] != "end_turn"
            or len(done) != sum(e["event"] == "send" for e in sends)
            or log[-1].get("is_error", True)
        ):
            raise RuntimeError("incomplete Claude Code session")
        return dict(
            tools=sum(len(e["tools"]) for e in done),
            model_s=seconds(
                [e["t"] for e in sends if e["event"] == "send"], [e["t"] for e in done]
            ),
            requests=len(done),
            first_input=done[0]["inp"],
            inputs=sum(e["inp"] for e in done),
            cached=sum(e["cache"] for e in done),
            output=sum(e["out"] for e in done),
            reasoning=sum(e["reason"] for e in done),
        )
    if client == "codex":
        ev = list(lines(d / "log"))
        if ev[-1]["type"] != "turn.completed":
            raise RuntimeError("incomplete Codex session")
        u = ev[-1]["usage"]
        return dict(
            shell_commands=sum(
                e["type"] == "item.completed"
                and e["item"]["type"] == "command_execution"
                for e in ev
            ),
            inputs=u["input_tokens"],
            cached=u["cached_input_tokens"],
            cache_write=u.get("cache_write_tokens"),
            output=u["output_tokens"],
            reasoning=u.get("reasoning_output_tokens"),
        )
    h = d / "fh"
    session = next((h / "sessions").iterdir())
    if list(lines(d / "log"))[-1].get("status") != "done":
        raise RuntimeError("incomplete FreeHand session")
    events = list(lines(h / "timing"))

    def ts(k):
        return [e["t"] for e in events if e["event"] == k]

    u = [
        x["usage"]
        for x in lines(h / "trace" / session.name / "requests.jsonl")
        if x["kind"] == "response"
    ]
    if not u or len(u) != len(ts("done")) or len(ts("sandbox")) != len(ts("tool")):
        raise RuntimeError("incomplete instrumentation")
    v = subprocess.run(
        ["freehand", "trace", session.name, "--verify"],
        env={**os.environ, "FREEHAND_HOME": str(h)},
        text=True,
        capture_output=True,
        check=True,
    )
    if f"{len(u)} of {len(u)}" not in v.stdout:
        raise RuntimeError("trace verification failed")
    return dict(
        tools=len(ts("tool")),
        model_s=seconds(ts("send"), ts("done")),
        first_s=seconds(ts("send"), ts("first"))
        if len(ts("first")) == len(u)
        else None,
        tool_sum_s=seconds(ts("tool"), ts("endtool")),
        requests=len(u),
        first_input=u[0]["input_tokens"],
        inputs=sum(i["input_tokens"] for i in u),
        cached=sum(i["input_tokens_details"]["cached_tokens"] for i in u),
        cache_write=sum(i["input_tokens_details"]["cache_write_tokens"] for i in u)
        if all("cache_write_tokens" in i["input_tokens_details"] for i in u)
        else None,
        output=sum(i["output_tokens"] for i in u),
        reasoning=None
        if model in ("opus", "fable")
        else sum(i["output_tokens_details"]["reasoning_tokens"] for i in u),
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--live",
        action="store_true",
        help="invoke models, otherwise run only the baseline graders",
    )
    ap.add_argument("--tasks", nargs="+", choices=TASKS, default=["repair", "expiry"])
    ap.add_argument(
        "--clients", nargs="+", choices=CLIENTS, default=["freehand", "freehand-rules"]
    )
    ap.add_argument(
        "--model",
        choices=[
            "astra",
            "luna",
            "glm",
            "opus",
            "fable",
            "kimi",
            "ultra",
            "direct",
            "neon",
        ],
        default="astra",
    )
    ap.add_argument(
        "--fixture", type=Path, help="sanitized provider JSON for proxy question"
    )
    ap.add_argument(
        "--effort",
        choices=["low", "medium", "high", "xhigh", "max"],
        help="override the per-model reasoning effort for FreeHand and Pi",
    )
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--repeat", type=int, default=1)
    args = ap.parse_args()
    if sys.platform != "darwin":
        ap.error("requires macOS sandbox-exec")
    if args.jobs < 1 or args.repeat < 1:
        ap.error("positive jobs and repeat required")
    if args.model != "astra" and any(
        not c.startswith("freehand")
        and not (c == "pi" and args.model == "ultra" and "proxy" not in args.tasks)
        and not (c.startswith("pi") and args.model == "luna")
        for c in args.clients
    ):
        ap.error(
            "non-Astra models use FreeHand, Pi with luna, or minimal Pi with ultra on coding tasks"
        )
    if args.effort and any(c in ("claude", "codex") for c in args.clients):
        ap.error("--effort applies to FreeHand and Pi only")
    if args.effort == "xhigh" and args.model == "ultra" and "pi" in args.clients:
        # Pi's ultra route maps no xhigh level, so Pi would silently clamp it to max.
        ap.error("Pi's ultra route has no xhigh level")
    if "proxy" in args.tasks and not (
        args.live and args.fixture and args.fixture.is_file()
    ):
        ap.error("proxy requires --live and --fixture")
    os.umask(0o077)
    root = Path(tempfile.mkdtemp(prefix="worker-bench.", dir="/tmp")).resolve()
    print(root, flush=True)
    if {"repair", "expiry"}.intersection(args.tasks):
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--quiet",
                "--target",
                str(root / "deps"),
                "--python",
                PYTHON,
                "pytest==9.2.0",
            ],
            check=True,
        )
    for task in set(args.tasks) - {"proxy"}:
        d = root / ("baseline-" + task)
        (d / "work").mkdir(parents=True)
        prepare(d / "work", task)
        status = grade(d, task)
        print(task, "baseline", status, flush=True)
        if status != "fail":
            raise RuntimeError("expected an initially failing fixture")
    if not args.live:
        return

    def run(job):
        i, task, client = job
        d = root / f"{i}-{task}-{client}"
        try:
            result = launch(d, task, client, args.fixture, args.model, effort=args.effort)
        except Exception as exc:
            result = dict(
                task=task,
                client=client,
                model=args.model,
                effort=args.effort,
                grade="unverified",
                error=type(exc).__name__,
            )
            if (d / "result").exists():
                result["exit_code"], result["wall_s"] = read(d / "result")
        result["trial"] = d.name
        print(json.dumps(result), flush=True)
        return result

    jobs = [
        (i, t, c)
        for i in range(args.repeat)
        for t in dict.fromkeys(args.tasks)
        for c in dict.fromkeys(args.clients)
    ]
    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(run, jobs))
    (root / "results.json").write_text(json.dumps(results, indent=2))
    if any(r["grade"] not in ("manual", "pass") for r in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
