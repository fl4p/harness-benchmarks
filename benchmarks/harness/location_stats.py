"""Offline relevance counts for candidate source-path localization.

These statistics summarize predictions from a search experiment only.  This
module does not read source files, parse patches, or select source candidates.
"""

_FIELDS = ("task", "ranked", "target")
_COUNT_FIELDS = (
    "tasks",
    "suggested",
    "single",
    "multi",
    "first",
    "any",
    "all",
    "targets",
    "hits",
)


def _validate_paths(value, label, minimum, maximum=None):
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list")
    if len(value) < minimum:
        raise ValueError(f"{label} must contain at least {minimum} path(s)")
    if maximum is not None and len(value) > maximum:
        raise ValueError(f"{label} must contain at most {maximum} paths")
    seen = set()
    for index, path in enumerate(value):
        if not isinstance(path, str) or not path.strip():
            raise ValueError(f"{label}[{index}] must be a nonempty string")
        if path in seen:
            raise ValueError(f"{label} contains duplicate path {path!r}")
        seen.add(path)
    return value


def summarize(records):
    """Validate localization records and return flat integer counts."""
    try:
        iterator = iter(records)
    except TypeError as exc:
        raise ValueError("records must be an iterable of dicts") from exc

    counts = dict.fromkeys(_COUNT_FIELDS, 0)
    tasks = set()
    for index, record in enumerate(iterator):
        if not isinstance(record, dict):
            raise ValueError(f"record {index} must be a dict")
        missing = [field for field in _FIELDS if field not in record]
        if missing:
            raise ValueError(f"record {index} missing fields {missing}")
        task = record["task"]
        if not isinstance(task, str) or not task.strip():
            raise ValueError(f"record {index} task must be a nonempty string")
        if task in tasks:
            raise ValueError(f"duplicate task {task!r}")
        tasks.add(task)

        ranked = _validate_paths(record["ranked"], f"record {index} ranked", 0, 3)
        target = _validate_paths(record["target"], f"record {index} target", 1)
        ranked_set = set(ranked)
        target_set = set(target)
        matched = target_set & ranked_set

        counts["tasks"] += 1
        counts["suggested"] += int(bool(ranked))
        counts["single"] += int(len(target) == 1)
        counts["multi"] += int(len(target) > 1)
        counts["first"] += int(bool(ranked) and ranked[0] in target_set)
        counts["any"] += int(bool(matched))
        counts["all"] += int(target_set <= ranked_set)
        counts["targets"] += len(target)
        counts["hits"] += len(matched)

    if not counts["tasks"]:
        raise ValueError("records must not be empty")
    return counts
