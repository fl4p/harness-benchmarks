"""Public contract and smoke example followed by held-out JSON examples."""

CASES = {
    "wheel": (
        "packaging",
        """Parse a wheel filename with packaging 26.4 strict compressed tag order. Invalid names or unsorted tag components return None. Otherwise return [normalized distribution, version string, sorted expanded tag strings].""",
        [
            ("Demo-2.0-py3-none-any.whl", ["demo", "2.0", ["py3-none-any"]]),
            ("Zed_Pkg-2.0-2f-py3.py2-none-any.whl", None),
            (
                "Zed_Pkg-2.0-2f-py2.py3-none-any.whl",
                ["zed-pkg", "2.0", ["py2-none-any", "py3-none-any"]],
            ),
            ("bad.whl", None),
            ("oops-invalid-py3-none-any.whl", None),
        ],
    ),
    "versions": (
        "packaging",
        """Given version strings return canonicalized PEP 440 strings in original order, retaining every release segment including trailing zeros. Return None at invalid positions. Use packaging's version validation and canonicalization APIs.""",
        [
            (["1.0.0", "oops"], ["1.0.0", None]),
            (
                ["V2.0a", "01.0.00+My_build", "2.0-4"],
                ["2.0a0", "1.0.0+my.build", "2.0.post4"],
            ),
            ([], []),
            (["1!1.00.0", "1.0.dev"], ["1!1.0.0", "1.0.dev0"]),
        ],
    ),
    "aliases": (
        "pydantic",
        """Use a Pydantic BaseModel with validation aliases. Read strict integer id from uid then user.id then id, in that priority including invalid values, ignoring unrelated keys. On validation failure return None. Dump by serialization alias as {'userId': integer}.""",
        [
            ({"uid": 3}, {"userId": 3}),
            ({"user": {"id": 2}, "id": 4}, {"userId": 2}),
            ({"id": "8"}, None),
            ({"uid": True, "id": 2}, None),
            ({"id": 0, "other": 3}, {"userId": 0}),
            ({}, None),
        ],
    ),
    "omit": (
        "pydantic",
        """Use Pydantic field-level conditional serialization and model_dump. Input has required name (str), count (nonnegative strict int, default 0), active (bool default false). Ignore extra keys. Omit only count when zero, including explicit zero. Return None on validation error.""",
        [
            ({"name": "A"}, {"name": "A", "active": False}),
            ({"name": "B", "count": 0, "active": True}, {"name": "B", "active": True}),
            (
                {"name": "X", "count": 1, "ignore": 4},
                {"name": "X", "count": 1, "active": False},
            ),
            ({"name": "C", "count": -1}, None),
            ({"name": "C", "count": "1"}, None),
        ],
    ),
    "asof": (
        "polars",
        """Use Polars join_asof. Input is [events,quotes], both nonempty lists of dicts with symbol s and integer time t, quotes also have price p. Return the price for each event in original order from latest strictly earlier quote for its symbol within 3 ticks inclusive, else None. Inputs unsorted. No duplicate (s,t) among quotes.""",
        [
            ([[dict(s="a", t=3)], [dict(s="a", t=1, p=20)]], [20]),
            (
                [
                    [dict(s=s, t=t) for s, t in zip("aabaaa", [5, 4, 8, 2, 7, 3])],
                    [
                        dict(s="a", t=4, p=1),
                        dict(s="b", t=5, p=5),
                        dict(s="a", t=2, p=7),
                    ],
                ],
                [1, 7, 5, None, 1, 7],
            ),
            (
                [[dict(s="b", t=4), dict(s="a", t=8)], [dict(s="a", t=3, p=5)]],
                [None, None],
            ),
        ],
    ),
    "unpivot": (
        "polars",
        """Use Polars unpivot on a list of dicts with equal keys. Keep key id, transform all others into columns metric and value. Drop null values. Return list of dicts sorted by id then metric. Return [] for empty input or no metrics.""",
        [
            ([dict(id=1, x=2)], [dict(id=1, metric="x", value=2)]),
            ([], []),
            ([dict(id=9)], []),
            (
                [dict(id=3, b=None, a=0), dict(id=1, b=1, a=3)],
                [
                    dict(id=1, metric="a", value=3),
                    dict(id=1, metric="b", value=1),
                    dict(id=3, metric="a", value=0),
                ],
            ),
        ],
    ),
    "struct": (
        "msgspec",
        """Use a msgspec Struct and its JSON codec. Decode an input JSON string with required camelCase userId (int), optional isAdmin (bool, default false), reject unknown keys and wrong types. Return the re-encoded string using camelCase in that order, omitting defaults. Invalid input returns None.""",
        [
            ('{"userId":3}', '{"userId":3}'),
            ('{"userId":1,"isAdmin":false}', '{"userId":1}'),
            ('{"isAdmin":true,"userId":8}', '{"userId":8,"isAdmin":true}'),
            ('{"userId":"1"}', None),
            ('{"userId":1,"x":1}', None),
            ("bad", None),
        ],
    ),
    "tagged": (
        "msgspec",
        """Use msgspec JSON decoding with a tagged union of Structs distinguished by op. Input is JSON text. For op add require strict integer x and return x+1. For op echo require string s and return s. Return None on malformed or invalid input. Ignore extra fields.""",
        [
            ('{"op":"add","x":2}', 3),
            ('{"op":"echo","s":"abc","extra":3}', "abc"),
            ('{"op":"add","x":true}', None),
            ('{"op":"drop"}', None),
            ("{}", None),
            ("bad", None),
        ],
    ),
    "assignment": (
        "attrs",
        """Use a mutable attrs class for a port with conversion to int and validation of inclusive range 1..65535 at creation and on assignment. Input is nonempty list of integers or integer strings. First item initializes, others update. For an invalid initial value return None. Otherwise return each successive stored value, keeping previous on invalid update.""",
        [
            (["1", 2], [1, 2]),
            ([0, 2], None),
            (["65535", 65536, "5", 0, -1], [65535, 65535, 5, 5, 5]),
            ([1, "3"], [1, 3]),
        ],
    ),
    "evolve": (
        "attrs",
        """Use attrs.define with frozen=True and attrs.evolve. A record stores _id with constructor alias key, and a name string. Given [key,name,list of constructor keyword update dicts], return [id,name] snapshots starting with the original and applying cumulative updates, skipping an entire update on unknown constructor argument. No type conversion necessary.""",
        [
            ([1, "a", [{"name": "b"}]], [[1, "a"], [1, "b"]]),
            (
                [
                    3,
                    "z",
                    [{"key": 4}, {"_id": 5}, {"name": "f", "no": 1}, {"name": "t"}],
                ],
                [[3, "z"], [4, "z"], [4, "t"]],
            ),
            ([9, "a", []], [[9, "a"]]),
        ],
    ),
    "windows": (
        "more_itertools",
        """Use more_itertools.windowed to process a list into lists of width 3, stride 2, padding short final windows with None. Local API reference: windowed(seq, n, fillvalue=None, step=1) yields exactly the required windows as tuples. Convert to lists.""",
        [
            ([1, 2, 3], [[1, 2, 3]]),
            ([], []),
            ([1], [[1, None, None]]),
            ([1, 2, 3, 4], [[1, 2, 3], [3, 4, None]]),
            ([1, 2, 3, 4, 5], [[1, 2, 3], [3, 4, 5]]),
        ],
    ),
    "split": (
        "more_itertools",
        """Split a list of integers on zeros with more_itertools. Preserve empty groups and yield each separator as a one-item group. Return list of lists. Local API reference: split_at(iterable, pred, maxsplit=-1, keep_separator=False) yields groups, including empty groups. keep_separator=True also yields each delimiter as a separate list.""",
        [
            ([1, 0, 2], [[1], [0], [2]]),
            ([], [[]]),
            ([0, 0], [[], [0], [], [0], []]),
            ([2, 0], [[2], [0], []]),
            ([3], [[3]]),
        ],
    ),
}
