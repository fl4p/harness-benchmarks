"""Count zero-read follow-up requests and bound their hypothetical value."""

import json


def _integer(value, name):
    if type(value) is int:
        return value
    if not isinstance(value, str):
        raise ValueError(f"invalid {name}")
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"invalid {name}") from None


def _zero_reads(raw, requests, uncached):
    try:
        cold = json.loads(raw)
    except (TypeError, ValueError):
        raise ValueError("invalid zero_reads") from None
    if not isinstance(cold, list):
        raise ValueError("invalid zero_reads")
    seen = set()
    total = 0
    for entry in cold:
        if not isinstance(entry, list) or len(entry) != 2:
            raise ValueError("invalid zero_reads entry")
        turn, size = entry
        if type(turn) is not int or type(size) is not int:
            raise ValueError("invalid zero_reads entry")
        if not 2 <= turn <= requests or size <= 0:
            raise ValueError("invalid zero_reads entry")
        if turn in seen:
            raise ValueError("duplicate zero_reads entry")
        seen.add(turn)
        total += size
    if total > uncached:
        raise ValueError("zero_reads exceed uncached input")
    return cold, total


def exposure(rows):
    """Summarize one group of rows and validate their zero-read records."""
    rows = list(rows)
    if not rows:
        raise ValueError("empty group")
    runs = followups = zero_runs = zeros = zero_input = 0
    for row in rows:
        try:
            requests = _integer(row["requests"], "requests")
            input_tokens = _integer(row["input"], "input")
            cached = _integer(row["cached"], "cached")
            raw = row["zero_reads"]
        except KeyError as exc:
            raise ValueError("missing field") from exc
        if requests < 1 or input_tokens < 0 or not 0 <= cached <= input_tokens:
            raise ValueError("inconsistent counts")
        cold, total = _zero_reads(raw, requests, input_tokens - cached)
        runs += 1
        followups += requests - 1
        zero_runs += bool(cold)
        zeros += len(cold)
        zero_input += total
    return {
        "runs": runs,
        "followups": followups,
        "zero_runs": zero_runs,
        "zeros": zeros,
        "zero_input": zero_input,
        "ceiling_usd": zero_input * 0.147 / 1e6,
    }
