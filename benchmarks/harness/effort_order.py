"""Order paired low/high effort sweeps for benchmark tasks."""

import random

LOW = "low"
HIGH = "high"
DEFAULT_SEED = 190321


def _repo(task):
    if not isinstance(task, str):
        raise ValueError(f"invalid task ID: {task!r}")
    if not task or any(char.isspace() for char in task):
        raise ValueError(f"invalid task ID: {task!r}")
    parts = task.split("__")
    if len(parts) != 2 or not all(parts):
        raise ValueError(f"invalid task ID: {task!r}")
    return parts[0]


def _validate(tasks):
    if isinstance(tasks, (str, bytes)):
        raise ValueError("tasks must be an iterable of task IDs")
    try:
        items = list(tasks)
    except TypeError as exc:
        raise ValueError("tasks must be an iterable of task IDs") from exc
    seen = set()
    for task in items:
        _repo(task)
        if task in seen:
            raise ValueError(f"duplicate task ID: {task!r}")
        seen.add(task)
    if len(items) < 2:
        raise ValueError("at least two tasks are required")
    return items


def schedule(tasks, seed=DEFAULT_SEED):
    """Return two paired sweeps of [task, effort] runs, balanced by repo."""
    items = _validate(tasks)
    rng = random.Random(seed)
    ordered = sorted(items)
    rng.shuffle(ordered)

    by_repo = {}
    for task in ordered:
        by_repo.setdefault(_repo(task), []).append(task)
    repos = sorted(by_repo)

    odd_repos = [repo for repo in repos if len(by_repo[repo]) % 2]
    low_starts = set()
    if odd_repos:
        count = len(odd_repos) // 2
        if len(odd_repos) % 2:
            count += rng.randint(0, 1)
        rng.shuffle(odd_repos)
        low_starts = set(odd_repos[:count])

    starts = {}
    for repo in repos:
        if len(by_repo[repo]) % 2:
            starts[repo] = LOW if repo in low_starts else HIGH
        else:
            starts[repo] = LOW if rng.randint(0, 1) else HIGH

    first = []
    for repo in repos:
        effort = starts[repo]
        for task in by_repo[repo]:
            first.append([task, effort])
            effort = HIGH if effort == LOW else LOW

    rng.shuffle(first)
    second = [[task, HIGH if effort == LOW else LOW] for task, effort in first]
    return first + second
