"""Summarize cached model turns and their Bash tool calls."""


def _count(value, name, minimum):
    if type(value) is not int or value < minimum:
        raise ValueError(f"invalid {name}")
    return value


def summarize(events, requests, tools):
    """Validate a model/tool event stream and summarize its turns."""
    requests = _count(requests, "requests", 1)
    tools = _count(tools, "tools", 0)
    try:
        iterator = iter(events)
    except TypeError as exc:
        raise ValueError("events must be iterable") from exc

    counts = []
    open_tools = 0
    started = 0
    seen_model = False
    for event in iterator:
        if not isinstance(event, dict) or "type" not in event:
            raise ValueError("malformed event")
        kind = event["type"]
        if kind == "model_call":
            if seen_model:
                if open_tools:
                    raise ValueError("tool unfinished within turn")
                if counts[-1] == 0:
                    raise ValueError("nonfinal turn has no tools")
            else:
                seen_model = True
            counts.append(0)
        elif kind == "tool_start":
            if not seen_model:
                raise ValueError("tool before model call")
            if event.get("name") != "bash":
                raise ValueError("non-bash tool")
            open_tools += 1
            started += 1
            counts[-1] += 1
        elif kind == "tool_end":
            if not seen_model:
                raise ValueError("tool before model call")
            if event.get("name") != "bash":
                raise ValueError("non-bash tool")
            if open_tools == 0:
                raise ValueError("unmatched tool end")
            open_tools -= 1
        # Other event types are ignored.

    if not seen_model:
        raise ValueError("no model response")
    if open_tools:
        raise ValueError("tool unfinished at end")
    if counts[-1]:
        raise ValueError("last turn has tools")
    if len(counts) != requests:
        raise ValueError("model call count mismatch")
    if started != tools:
        raise ValueError("tool count mismatch")

    nonfinal = counts[:-1]
    return dict(
        single_turns=sum(count == 1 for count in nonfinal),
        multi_turns=sum(count > 1 for count in nonfinal),
        opening_calls=counts[0],
        max_calls=max(counts),
        extra_calls=sum(max(count - 1, 0) for count in counts),
    )
