"""Fixed low-effort signals. No test grades, high-attempt data or task names."""

import re


def signals(*, tools, output, reasoning, uncached, files):
    return {
        "many_tools": tools >= 25,
        "long_output": output >= 16_000,
        "large_input": uncached >= 64_000,
        "reasoning_share": reasoning >= 0.75 * output,
        "few_tools": tools < 10,
        "multiple_files": files > 1,
    }


def caveat(answer):
    """Report uncertainty or verification trouble, including benign mentions."""
    return bool(
        re.search(
            r"\b(?:fail(?:ed|ures?|ing|s)?|errors?|unverified|unrelated|pre[- ]existing|"
            r"unable|could(?:n.t| not)|cannot|did(?:n.t| not) run|not (?:run|tested|verified)|"
            r"timed? out|timeouts?|unsure|uncertain)\b",
            answer,
            re.I,
        )
    )
