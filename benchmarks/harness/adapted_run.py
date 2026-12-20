"""Measure compact, FreeHand-specific coding instructions against the stock prompt."""

from unittest.mock import patch

import prompt_run as trial
from paired_export import check

# Match the previous runner's interface for independent grading and replay.
cases = trial.cases
wire = trial.wire
history = trial.history
location = trial.location
render = trial.render
expanded = trial.expanded
fingerprint = trial.fingerprint

SEED = 9129
ARMS = ("base", "adapted")
ADAPTED = """You are a coding assistant running inside FreeHand. Help users inspect files, run commands, and modify code.

<tools>
- bash: Execute Bash commands (ls, grep, find, etc.)
</tools>

<rules>
- Use Bash for file operations like ls, rg, find and for edits.
- Be concise in your responses.
- Show file paths clearly when working with files.
- When the task is complete, reply without calling a tool.
</rules>

<cwd>
{benchmark_workdir}
</cwd>"""


def schedule():
    rename = dict(zip(trial.loop.CLIENTS, ARMS, strict=True))
    return [
        dict(j, clients=[rename[c] for c in j["clients"]])
        for j in trial.loop.schedule(SEED)
    ]


def hashes():
    return dict(
        trial.hashes(),
        **{
            "adapted_run.py": trial.h.digest(
                (trial.run.HERE / "adapted_run.py").read_bytes()
            )
        },
    )


def probe(root, mem):
    templates = dict(base=trial.batch.stock(), adapted=ADAPTED)
    tools = None

    def mock(raw, project):
        nonlocal tools
        if tools is None:
            tools = trial.json.loads(raw)["tools"]
            check(
                "description" in tools[0]["function"]["parameters"]["required"],
                "stock description",
            )
        trial.verify(raw, templates, tools, {d})
        return trial.launch.simulated(raw, project)

    with wire.gateway("mock", mock) as server:
        for arm in ARMS:
            d = root / "probe" / arm
            (d / "work/.tmp").mkdir(parents=True)
            (d / "system").write_text(render(templates, d))
            (d / "private").write_text("private")
            sess = trial.launch.Session(d, "freehand", server)
            sess.cmd[1] = str(trial.run.HERE / "batch_meter.py")
            sess.env["FH_BENCH_PROMPT"] = str(d / "system")
            try:
                sess.turn(trial.launch.prompt("Exercise Bash once.", mem))
                check(
                    (d / "work/.tmp/executed").is_file()
                    and len(list(trial.run.lines(d / "tools.jsonl"))) == 2
                    and len(list(trial.run.lines(d / "wire-1"))) == 2,
                    "prompt or Bash probe",
                )
            finally:
                sess.close()
    print(
        "Both FreeHand prompts and the common Bash schema verified offline", flush=True
    )
    return templates, tools


def design(jobs, mem, templates, tools):
    return dict(
        seed=SEED,
        jobs=jobs,
        model=wire.MODEL,
        effort="high",
        plan=schedule(),
        runtime=trial.loop.version(),
        hashes=hashes(),
        issues=cases.ISSUES,
        memory_hash=trial.h.digest(mem.encode()),
        system={a: trial.h.digest(templates[a].encode()) for a in ARMS},
        schema={a: fingerprint(tools) for a in ARMS},
        prompts={
            task: trial.h.digest(trial.launch.prompt(issue, mem).encode())
            for task, issue in cases.ISSUES.items()
        },
    )


def main():
    # Keep launch, preflight, resume and request validation identical to the Pi trial.
    # This process-local override is removed on return and never installed.
    with patch.multiple(trial, ARMS=ARMS, probe=probe, design=design):
        trial.main()


if __name__ == "__main__":
    main()
