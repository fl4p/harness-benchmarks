"""OpenHands SDK 1.62.0 raw settings, following HF hlb/data/openhands_run.py."""

import json
import os
import sys

os.environ["OPENHANDS_SUPPRESS_BANNER"] = "1"
os.environ["DEBIAN_FRONTEND"] = "noninteractive"

import openhands.tools  # noqa: F401, E402
from openhands.sdk import Conversation, LLM
from openhands.sdk.settings.model import OpenHandsAgentSettings, ConversationSettings
from openhands.sdk.llm.utils import model_features
from openhands.sdk.tool.defaults import launch_tool_specs


def main(cfg):
    model = "openai/" + cfg["model"]
    model_features.SEND_REASONING_CONTENT_MODELS.append(model)
    llm = LLM(
        usage_id="agent",
        model=model,
        base_url=cfg["base_url"],
        api_key=cfg["api_key"],
        num_retries=0,
        max_input_tokens=1048576,
        max_output_tokens=393216,
        reasoning_effort=cfg["effort"],
        capability_overrides=dict(
            supports_reasoning_effort=True, supports_vision=False
        ),
    )
    raw = OpenHandsAgentSettings(llm=llm)
    settings = raw.model_copy(
        update={"tools": launch_tool_specs(raw.tools, browser_available=False)}
    )
    app = ConversationSettings(agent_settings=settings)
    answer = ""
    tools = 0

    def observe(event):
        nonlocal tools, answer
        kind = type(event).__name__
        if kind == "ActionEvent":
            tools += 1
            if type(event.action).__name__ == "FinishAction":
                answer = event.action.message
        elif kind == "MessageEvent" and event.source == "agent":
            answer = "".join(getattr(c, "text", "") for c in event.llm_message.content)

    c = Conversation(
        agent=settings.create_agent(),
        workspace="/testbed",
        callbacks=[observe],
        persistence_dir="/tmp/oh-events",
        max_iteration_per_run=app.max_iterations,
    )
    c.set_confirmation_policy(app._build_confirmation_policy())
    analyzer = app._build_security_analyzer()
    if analyzer is not None:
        c.set_security_analyzer(analyzer)
    c.send_message(cfg["task"])
    c.run()
    if c.state.execution_status.value != "finished":
        raise RuntimeError(str(c.state.execution_status))
    print("FOUR_RESULT=" + json.dumps(dict(answer=answer, tools=tools)))


if __name__ == "__main__":
    main(json.load(sys.stdin))
