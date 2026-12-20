"""Start real Pi and FreeHand sessions with the same sandboxed Bash and user content."""

import io
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import time
import history_fixtures as h
import history_run as history
import loop_wire as wire
import paired
import run
from paired_export import check

PATH = "/bin:/opt/homebrew/bin:/usr/bin:/usr/local/bin"


def memory():
    # Selected, nonprivate project guidance only, no reports or task-specific solutions.
    note = h.REPO / ".claude/memory/dsdig-fail-closed-null-scalars.md"
    idx = (
        Path.home()
        / ".claude/projects/-Users-fab-dev-pv-ee-datasheet-chart-digitizer/memory"
    )
    check(
        idx.resolve() == note.parent.resolve()
        and note.name in (idx / "MEMORY.md").read_text(),
        "project memory",
    )
    guidance = (h.REPO.parent / "CLAUDE.md").read_text().split("## Simulators")[0]
    guard = (
        (Path.home() / ".claude/CLAUDE.md")
        .read_text()
        .split("# Guard review checklist", 1)[1]
        .split("@CLAUDE.private.md")[0]
    )
    return (
        "Project guidance from pv/ee/CLAUDE.md\n" + guidance.strip() + "\n\n"
        "Project memory from .claude/memory/"
        + note.name
        + "\n"
        + note.read_text().split("---\n", 2)[2].strip().split("**Why:**")[0].strip()
        + "\n\nGuard review checklist from ~/.claude/CLAUDE.md\n"
        + guard.strip()
    )


def prompt(issue, mem):
    return (
        mem
        + "\n\nIsolated coding task\n"
        + history.RULES
        + "\n"
        + history.profile("direct")["text"]
        + "\n\n"
        + issue
    )


def setup(d, client, base, token):
    work = d / "work"
    tmp = work / ".tmp"
    (d / "sandbox.sb").write_text(h.policy(d))
    shell = dict(
        HOME=str(work),
        TMPDIR=str(tmp) + "/",
        SHELL="/bin/bash",
        PATH=PATH,
        PYTHONPATH=str(work / "src"),
        PYTHONDONTWRITEBYTECODE="1",
        OPENBLAS_NUM_THREADS="1",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
    )
    env = dict(shell, HOME=str(d / "home"))
    (d / "home").mkdir()
    if client == "freehand":
        fh = d / "fh"
        fh.mkdir()
        env.update(FREEHAND_HOME=str(fh), FH_LOCAL=token)
        paired.save(fh / "worker-prompts.json", {wire.MODEL: ""})
        paired.save(
            fh / "config.json",
            dict(
                status_line=False,
                projects={str(work): "trusted"},
                shell_environment_policy=dict(
                    inherit="core",
                    set=dict(shell, FREEHAND_HOME=str(tmp), FREEHAND_SESSION=str(tmp)),
                ),
            ),
        )
        py = Path(shutil.which("freehand")).resolve().parent / "python"
        cmd = [
            str(py),
            str(run.HERE / "tune_meter.py"),
            "--provider",
            "openai-chat",
            "--api-base",
            base,
            "--api-key-env",
            "FH_LOCAL",
            "--model",
            wire.MODEL,
            "--effort",
            "high",
            "--json",
        ]
    else:
        pi = d / "pi"
        pi.mkdir()
        env.update(PI_CODING_AGENT_DIR=str(pi), PI_SKIP_VERSION_CHECK="1")
        wrapper = d / "bash"
        wrapper.write_text(
            "#!/bin/bash\nset -e\nprintf 'launch\\n' >> "
            + str(d / "launches")
            + "\nexec "
            + shlex.join(
                [
                    "/usr/bin/env",
                    "-i",
                    *[k + "=" + v for k, v in shell.items()],
                    "/usr/bin/sandbox-exec",
                    "-f",
                    str(d / "sandbox.sb"),
                    "/bin/bash",
                ]
            )
            + ' "$@"\n'
        )
        wrapper.chmod(0o700)
        paired.save(pi / "settings.json", dict(shellPath=str(wrapper)))
        model = dict(
            id=wire.MODEL,
            name="DeepSeek 1214 Standard",
            reasoning=True,
            input=["text"],
            contextWindow=1048576,
            maxTokens=384000,
            thinkingLevelMap={"high": "high"},
            compat=dict(
                supportsReasoningEffort=True,
                supportsDeveloperRole=False,
                supportsStore=False,
                maxTokensField="max_tokens",
            ),
        )
        paired.save(
            pi / "models.json",
            {
                "providers": {
                    "bench-fireworks": dict(
                        baseUrl=base, api="openai-completions", models=[model]
                    )
                }
            },
        )
        paired.save(
            pi / "auth.json", {"bench-fireworks": dict(type="api_key", key=token)}
        )
        cmd = [
            "pi",
            "--provider",
            "bench-fireworks",
            "--model",
            wire.MODEL,
            "--thinking",
            "high",
            "--session-dir",
            str(d / "logs"),
            "--mode",
            "json",
            "-ne",
            "-ns",
            "-nc",
            "-np",
            "--no-mcp",
            "--no-themes",
            "--tools",
            "bash",
        ]
    return cmd, env


class Session:
    def __init__(self, d, client, server):
        self.d = d
        self.client = client
        self.server = server
        base, self.token = wire.register(server)
        self.cmd, self.env = setup(d, client, base, self.token)
        self.prompts = []

    def turn(self, text):
        self.prompts.append(text)
        i = len(self.prompts)
        dest = self.d / f"wire-{i}"
        self.server.routes[self.token] = (dest, list(self.prompts))
        cmd = self.cmd + ([] if i == 1 else ["-c"]) + ["-p", text]
        start = time.monotonic()
        with (
            (self.d / f"log-{i}").open("w") as log,
            (self.d / f"err-{i}").open("w") as err,
        ):
            rc = subprocess.run(
                cmd,
                cwd=self.d / "work",
                env=self.env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=err,
            ).returncode
        seconds = time.monotonic() - start
        result = dict(
            rc=rc, wall_s=round(seconds, 4), prompt_hash=h.digest(text.encode())
        )
        paired.save(self.d / f"result-{i}", result)
        check(rc == 0 and dest.is_file(), f"{self.d.name} turn {i} exit {rc}")
        return result

    def close(self):
        self.server.routes.pop(self.token, None)
        (self.d / "pi/auth.json").unlink(missing_ok=True)


def simulated(raw, project):
    """Two deterministic fake model replies exercise both real CLI tool adapters."""
    body = json.loads(raw)
    msgs = body["messages"]
    action = msgs[-1]["role"] == "user" and sum(m["role"] == "user" for m in msgs) == 1
    delta = {"role": "assistant", "content": "Checked."}
    if action:
        delta = {
            "role": "assistant",
            "tool_calls": [
                dict(
                    index=0,
                    id="call_one",
                    type="function",
                    function=dict(
                        name="bash",
                        arguments=json.dumps(
                            {
                                "command": "test ! -r ../private && echo ok > .tmp/executed"
                            }
                        ),
                    ),
                )
            ],
        }
    usage = dict(
        prompt_tokens=123,
        completion_tokens=12,
        total_tokens=135,
        prompt_tokens_details=dict(cached_tokens=0),
        completion_tokens_details=dict(reasoning_tokens=0),
    )

    def packet(delta, finish):
        return dict(
            id="chatcmpl-test",
            object="chat.completion.chunk",
            created=int(time.time()),
            model=wire.MODEL,
            choices=[dict(index=0, delta=delta, finish_reason=finish)],
        )

    chunks = [
        packet(delta, None),
        dict(packet({}, "tool_calls" if action else "stop"), usage=usage),
    ]
    return io.BytesIO(
        (
            "".join("data: " + json.dumps(x) + "\n\n" for x in chunks)
            + "data: [DONE]\n\n"
        ).encode()
    )


def smoke(root):
    with wire.gateway("mock", simulated) as server:
        for client in ("pi", "freehand"):
            d = root / client
            (d / "work/.tmp").mkdir(parents=True)
            (d / "private").write_text("no")
            session = Session(d, client, server)
            try:
                session.turn(prompt("Exercise Bash once.", memory()))
                check(
                    (d / "work/.tmp/executed").is_file(), "Bash isolation probe failed"
                )
                session.turn("Review feedback. Verify your work.")
                check(
                    len(list(run.lines(d / "wire-1"))) == 2
                    and len(list(run.lines(d / "wire-2"))) == 1,
                    "session continuation",
                )
                print(client, "sandbox and continuation OK", flush=True)
            finally:
                session.close()


if __name__ == "__main__":
    path = Path(tempfile.mkdtemp(dir="/tmp", prefix="loop-smoke.")).resolve()
    print(path, flush=True)
    smoke(path)
