"""Debugging fixtures with visible failures and separate regression cases."""

from textwrap import dedent

CASES = []


def case(name, module, contract, source, public, hidden, solved):
    def code(text):
        return dedent(text).strip() + "\n"

    CASES.append(
        dict(
            name=name,
            group="tests",
            prompt="Diagnose and fix the failing test in production code. " + contract,
            files={module: code(source), "test_public.py": code(public)},
            hidden=code(hidden),
            gold={module: code(solved)},
        )
    )


case(
    "split-bill",
    "bill.py",
    "Allocate nonnegative integer cents equally to a positive number of people. Assign any residual cents to the earliest people first. Support arbitrary precision.",
    """
    def shares(cents,people):
        return [round(cents/people)] * people
    """,
    """
    from bill import shares
    assert shares(120,3) == [40,40,40]
    assert shares(100,3) == [34,33,33]
    """,
    """
    from bill import shares
    for p in (1,2,7,23):
        for c in (0,1,6,13,257,10**70+9):
            result = shares(c,p)
            assert type(result) is list and len(result) == p
            assert all(type(i) is int for i in result)
            assert sum(result) == c and result == sorted(result,reverse=True)
            assert max(result)-min(result) <= 1
    """,
    """
    def shares(cents,people):
        q,r = divmod(cents,people)
        return [q+1]*r + [q]*(people-r)
    """,
)

case(
    "cycle-walk",
    "graph.py",
    "Return reachable nodes in breadth-first order, including start, following each adjacency list in order. Nodes are hashable and edges may repeat or form cycles. Do not mutate the graph.",
    """
    def walk(edges,start):
        todo,visited = [start], []
        while todo:
            x = todo.pop(0)
            visited.append(x)
            todo.extend(y for y in edges.get(x,[]) if y not in visited)
        return visited
    """,
    """
    from graph import walk
    assert walk({'a':['b','c'],'b':['d'],'c':['d']},'a') == list('abcd')
    """,
    """
    from graph import walk
    from copy import deepcopy
    edges = {1:[2,2,1,3],2:[4,3],3:[1,5,4],5:[1,2,6],9:[8]}
    original = deepcopy(edges)
    assert walk(edges,1) == [1,2,3,4,5,6]
    assert walk(edges,9) == [9,8] and walk({},None) == [None]
    assert edges == original
    """,
    """
    def walk(edges,start):
        order,seen = [start],{start}
        for node in order:
            for n in edges.get(node,[]):
                if n not in seen:
                    seen.add(n)
                    order.append(n)
        return order
    """,
)

case(
    "csv-comments",
    "contacts.py",
    "Load a CSV string without a header into lists of fields. Support quoted commas, embedded newlines and escaped double quotes. Drop empty records and records whose decoded first field starts with #. Preserve whitespace and empty fields.",
    """
    def read(text):
        return [s.split(',') for s in text.splitlines() if s and not s.startswith('#')]
    """,
    """
    from contacts import read
    assert read('a,b') == [['a','b']]
    assert read('"Bob, Jim",1') == [['Bob, Jim','1']]
    """,
    r"""
    from contacts import read
    assert read('a,"b""c",\r\n\r\n"#ignore",3\r\n') == [['a','b"c','']]
    assert read('"a\n#b", q\n,\n""\n') == [['a\n#b',' q'],['',''],['']]
    assert read('') == []
    """,
    """
    import csv,io
    def read(text):
        return [row for row in csv.reader(io.StringIO(text,newline='')) if row and not row[0].startswith('#')]
    """,
)

case(
    "retry-errors",
    "client.py",
    "Call the operation at most attempts times (positive integer). Retry only TimeoutError. Return any successful value immediately, even None. On exhaustion propagate the last exception unchanged.",
    """
    def send(op,attempts):
        for i in range(attempts):
            try:
                result = op()
                if result:
                    return result
            except OSError:
                continue
        return None
    """,
    """
    from client import send
    calls = []
    def action():
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError()
        return 0
    assert send(action,4) == 0
    assert len(calls) == 2
    """,
    """
    from client import send
    for n in (1,3,10):
        for cls,expected in [(TimeoutError,n),(PermissionError,1),(ValueError,1)]:
            failures = []
            def fail():
                failures.append(cls(len(failures)))
                raise failures[-1]
            try:
                send(fail,n)
            except cls as exc:
                assert len(failures) == expected and exc is failures[-1]
            else:
                raise AssertionError
    for value in (None,False,{},''):
        assert send(iter([value,1]).__next__,2) is value
    """,
    """
    def send(op,attempts):
        for i in range(attempts):
            try:
                return op()
            except TimeoutError:
                if i == attempts-1:
                    raise
    """,
)

case(
    "version-rank",
    "releases.py",
    "Return the greatest version string from an iterable or None for empty. Inputs are MAJOR.MINOR.PATCH with an optional -rcN suffix. Compare decimal components numerically, preferring final releases over candidates of the same version.",
    """
    def newest(tags):
        return max(tags,default=None)
    """,
    """
    from releases import newest
    assert newest(['2.10.0','2.3.8']) == '2.10.0'
    """,
    """
    from releases import newest
    import itertools
    ordered = ['0.0.0','0.0.2-rc2','0.0.2-rc10','0.0.2','0.0.11-rc1','0.1.0','9.0.0','10.0.0-rc0']
    for a,b in itertools.combinations(ordered,2):
        assert newest(iter([b,a])) == newest([a,b]) == b
    assert newest(iter(())) is None
    """,
    """
    def newest(tags):
        def key(tag):
            v,sep,n = tag.partition('-rc')
            return tuple(map(int,v.split('.'))),not sep,int(n or 0)
        return max(tags,key=key,default=None)
    """,
)
