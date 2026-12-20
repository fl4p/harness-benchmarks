"""Eight small stdlib coding tasks for paired startup benchmarks.

Each entry maps a short snake_case name to (source, contract, examples).
The first example is public; the rest are withheld.
"""

CASES = {
    "merge_intervals": (
        '''def solve(value):
    intervals = sorted(
        (item[0], item[1]) for item in value if item[1] >= item[0]
    )
    merged = []
    for start, end in intervals:
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged
''',
        """Given a list of [start, end] integer interval pairs, ignore pairs with end < start. Merge intervals when the next start is <= the current end. Return sorted merged [start, end] lists without mutating the input.""",
        [
            ([[1, 3], [2, 6], [8, 10]], [[1, 6], [8, 10]]),
            ([], []),
            ([[5, 5]], [[5, 5]]),
            ([[3, 1], [2, 2]], [[2, 2]]),
            ([[1, 4], [4, 7]], [[1, 7]]),
            ([[5, 6], [1, 3], [3, 5]], [[1, 6]]),
            ([[0, 2], [1, 1], [2, 4]], [[0, 4]]),
            ([[8, 10], [2, 5], [4, 7], [15, 15]], [[2, 7], [8, 10], [15, 15]]),
        ],
    ),
    "parse_query": (
        '''from urllib.parse import parse_qsl


def solve(value):
    query = value[1:] if value.startswith("?") else value
    result = {}
    for key, val in parse_qsl(query):
        result.setdefault(key, []).append(val)
    return result
''',
        """Parse a query string with an optional leading '?', using '&' as the pair separator. Decode UTF-8 percent escapes and '+' as space. Return a dict mapping each key to a list of its decoded values in input order, preserving blank values, valueless keys, and repeated keys. Return {} for empty input.""",
        [
            (
                "a=1&a=2&b=hello+world",
                {"a": ["1", "2"], "b": ["hello world"]},
            ),
            ("", {}),
            ("?x=&x=2&y", {"x": ["", "2"], "y": [""]}),
            (
                "a=%E2%9C%93&a=%2B&b=a+b",
                {"a": ["✓", "+"], "b": ["a b"]},
            ),
            (
                "=v&empty=&=%20",
                {"": ["v", " "], "empty": [""]},
            ),
            (
                "k=v%26x%3Dy&k=2",
                {"k": ["v&x=y", "2"]},
            ),
            (
                "a=1&flag&a=3",
                {"a": ["1", "3"], "flag": [""]},
            ),
            (
                "?x=1&y=%E2%9C%93",
                {"x": ["1"], "y": ["✓"]},
            ),
        ],
    ),
    "sliding_max": (
        '''def solve(value):
    window = value["window"]
    values = value["values"]
    if len(values) < window:
        return []
    current = max(values[:window])
    out = [current]
    for index in range(window, len(values)):
        current = max(current, values[index])
        out.append(current)
    return out
''',
        """Input is a dict with a positive integer window and a list values of integers. Return a list with the maximum of every contiguous window of exactly window values, in order. Return [] when len(values) < window.""",
        [
            (
                {"window": 3, "values": [1, 3, 2, 5, 4, 0]},
                [3, 5, 5, 5],
            ),
            ({"window": 1, "values": [4, -1, 2]}, [4, -1, 2]),
            ({"window": 4, "values": [1, 2]}, []),
            (
                {"window": 3, "values": [-5, -2, -8, -1]},
                [-2, -1],
            ),
            (
                {"window": 2, "values": [0, 0, 1, 0, 0]},
                [0, 1, 1, 0],
            ),
            ({"window": 5, "values": [7, 7, 7, 7, 7]}, [7]),
            (
                {"window": 3, "values": [9, 1, 2, 8, 3, 10]},
                [9, 8, 8, 10],
            ),
            ({"window": 2, "values": []}, []),
        ],
    ),
    "dedupe_events": (
        '''def solve(value):
    chosen = {}
    order = []
    for event in value:
        key = event["id"]
        if key not in chosen:
            order.append(key)
            chosen[key] = event
        elif event["ts"] > chosen[key]["ts"]:
            chosen[key] = event
    return [dict(chosen[key]) for key in order]
''',
        """Given a list of event dicts with keys id (str), ts (int), and value (any JSON value), return one dict per unique id in order of the id's first appearance. For each id keep the event with the greatest ts; when timestamps tie, keep the later event in the input. Return new dicts with the same keys.""",
        [
            (
                [
                    {"id": "a", "ts": 1, "value": 10},
                    {"id": "a", "ts": 3, "value": 12},
                    {"id": "b", "ts": 2, "value": 20},
                ],
                [
                    {"id": "a", "ts": 3, "value": 12},
                    {"id": "b", "ts": 2, "value": 20},
                ],
            ),
            ([], []),
            (
                [
                    {"id": "a", "ts": 1, "value": 10},
                    {"id": "a", "ts": 1, "value": 11},
                ],
                [{"id": "a", "ts": 1, "value": 11}],
            ),
            (
                [
                    {"id": "x", "ts": 5, "value": 1},
                    {"id": "y", "ts": 2, "value": 2},
                    {"id": "x", "ts": 3, "value": 3},
                ],
                [
                    {"id": "x", "ts": 5, "value": 1},
                    {"id": "y", "ts": 2, "value": 2},
                ],
            ),
            (
                [
                    {"id": "b", "ts": -1, "value": 0},
                    {"id": "b", "ts": 0, "value": 9},
                ],
                [{"id": "b", "ts": 0, "value": 9}],
            ),
            (
                [
                    {"id": "a", "ts": 2, "value": 1},
                    {"id": "b", "ts": 2, "value": 2},
                    {"id": "a", "ts": 2, "value": 3},
                ],
                [
                    {"id": "a", "ts": 2, "value": 3},
                    {"id": "b", "ts": 2, "value": 2},
                ],
            ),
            (
                [
                    {"id": "k", "ts": 4, "value": "old"},
                    {"id": "k", "ts": 1, "value": "new"},
                    {"id": "k", "ts": 4, "value": "tie"},
                ],
                [{"id": "k", "ts": 4, "value": "tie"}],
            ),
        ],
    ),
    "parse_duration": (
        r'''import re

_UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def solve(value):
    if not isinstance(value, str) or not value:
        return None
    parts = re.findall(r"(\d+)([dhms])", value)
    rebuilt = "".join(f"{num}{unit}" for num, unit in parts)
    if rebuilt != value:
        return None
    return sum(int(num) * _UNITS[unit] for num, unit in parts)
''',
        """Parse a nonempty duration string made of one or more <ASCII digits><unit> segments with units d, h, m, and s (seconds 86400, 3600, 60, 1). Units must be strictly descending in the order d, h, m, s and must not repeat. Return the total integer seconds, or None for any invalid input. Spaces, signs, and missing units are invalid.""",
        [
            ("1h30m", 5400),
            ("0s", 0),
            ("2d1h5s", 176405),
            ("1m60s", 120),
            ("01h02m", 3720),
            ("1h1h", None),
            ("1m1h", None),
            ("1h 2m", None),
            ("", None),
            ("90", None),
            ("١s", None),
            ("1h２s", None),
            ("1s\n", None),
            ("2d1h60m90s", 180090),
            ("4m1s1h", None),
        ],
    ),
    "rank_scores": (
        '''def solve(value):
    ordered = sorted(value, key=lambda item: -item[1])
    return [name for name, score in ordered]
''',
        """Given a list of [name, score] pairs with unique string names and integer scores, return the names ordered by score descending, breaking ties by name ascending in Unicode code point order.""",
        [
            ([["alice", 7], ["bob", 10]], ["bob", "alice"]),
            ([], []),
            ([["b", 5], ["a", 5]], ["a", "b"]),
            ([["a", -1], ["b", 0], ["c", -2]], ["b", "a", "c"]),
            ([["z", 3], ["ä", 3], ["A", 3]], ["A", "z", "ä"]),
            (
                [["x", 1], ["y", 2], ["z", 1], ["a", 2]],
                ["a", "y", "x", "z"],
            ),
            (
                [["m", 0], ["a", 0], ["Z", 0], ["z", 0]],
                ["Z", "a", "m", "z"],
            ),
            ([["solo", -5]], ["solo"]),
        ],
    ),
    "lower_bound": (
        '''def solve(value):
    items = value["items"]
    targets = value["targets"]
    out = []
    for target in targets:
        found = len(items)
        for index, item in enumerate(items):
            if item > target:
                found = index
                break
        out.append(found)
    return out
''',
        """Input is a dict with items (a list of integers sorted nondecreasing) and targets (a list of integers). Return a list giving, for each target in order, the smallest index i such that items[i] >= target, or len(items) if no such index exists.""",
        [
            ({"items": [1, 4, 7], "targets": [3, 10]}, [1, 3]),
            ({"items": [], "targets": [-1, 0]}, [0, 0]),
            (
                {"items": [2, 2, 5], "targets": [2, 1, 5, 6]},
                [0, 0, 2, 3],
            ),
            (
                {"items": [-5, -5, -1], "targets": [-6, -5, -1, 0]},
                [0, 0, 2, 3],
            ),
            ({"items": [3, 4], "targets": [3, 3, 3]}, [0, 0, 0]),
            (
                {"items": [1, 3, 5, 7], "targets": [0, 1, 2, 6, 8]},
                [0, 0, 1, 3, 4],
            ),
            ({"items": [5], "targets": []}, []),
            (
                {"items": [1, 3, 3, 8], "targets": [3, 4, 8, 9]},
                [1, 3, 3, 4],
            ),
        ],
    ),
    "deep_merge": (
        '''def solve(value):
    base = value["base"]
    patch = value["patch"]
    result = dict(base)
    result.update(patch)
    return result
''',
        """Input is a dict with JSON objects base and patch. Return a new object formed by merging patch into base: when both values for a key are objects, merge them recursively; otherwise the patch value replaces the base value. Keep keys that exist only in base. Lists and null are replaced, not merged. Do not mutate either input.""",
        [
            (
                {"base": {"a": 1, "b": 2}, "patch": {"b": 3, "c": 4}},
                {"a": 1, "b": 3, "c": 4},
            ),
            ({"base": {}, "patch": {}}, {}),
            (
                {
                    "base": {"a": {"b": 1, "c": 2}},
                    "patch": {"a": {"c": 9, "d": 4}},
                },
                {"a": {"b": 1, "c": 9, "d": 4}},
            ),
            (
                {"base": {"a": [1, 2], "b": 0}, "patch": {"a": [3], "b": None}},
                {"a": [3], "b": None},
            ),
            (
                {"base": {"a": {"x": 1}}, "patch": {"a": 5}},
                {"a": 5},
            ),
            (
                {"base": {"a": 5}, "patch": {"a": {"x": 1}}},
                {"a": {"x": 1}},
            ),
            (
                {"base": {"a": {"b": 1}}, "patch": {"a": {}}},
                {"a": {"b": 1}},
            ),
            (
                {
                    "base": {"a": {"b": 1}, "c": 2},
                    "patch": {"a": {"b": 2}, "d": {"e": 3}},
                },
                {"a": {"b": 2}, "c": 2, "d": {"e": 3}},
            ),
        ],
    ),
}
