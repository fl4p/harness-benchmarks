"""Summarize Bash output volume for one worker."""

import re

LIMITS = (4000, 6000, 8000, 12000, 16000, 24000)
FOOTER = re.compile(
    r"(?:^|\n)\[(?:exit -?\d+, \d+(?:\.\d+)?s|killed after \d+(?:\.\d+)?s timeout)\]\Z"
)


def body_text(result):
    match = FOOTER.search(result)
    return result[: match.start()] if match else result


def summarize(results):
    """Return flat integer output metrics for one worker's Bash results."""
    totals = {
        "tools": 0,
        "bytes_total": 0,
        "body_bytes": 0,
        "repeated_bytes": 0,
    }
    for limit in LIMITS:
        totals[f"over_{limit}"] = 0
    for limit in LIMITS:
        totals[f"excess_{limit}"] = 0
    totals["body_chars"] = 0
    seen = set()
    for result in results:
        body = body_text(result)
        raw = body.encode("utf-8")
        chars = len(body)
        totals["tools"] += 1
        totals["bytes_total"] += len(result.encode("utf-8"))
        totals["body_bytes"] += len(raw)
        totals["body_chars"] += chars
        if raw in seen:
            totals["repeated_bytes"] += len(raw)
        else:
            seen.add(raw)
        for limit in LIMITS:
            if chars > limit:
                totals[f"over_{limit}"] += 1
                totals[f"excess_{limit}"] += chars - limit
    return totals
