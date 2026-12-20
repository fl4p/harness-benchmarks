"""Standard-library coding exercises on paired numeric outputs from matched-48."""

import json
from pathlib import Path
from textwrap import dedent

DATA = json.loads(Path(__file__).with_name("dsdig.json").read_text())["cases"]
CASES = []


def add(name, prompt, starter, solution, check, edge):
    def source(body):
        return {"curves.py": dedent(body).strip() + "\n"}

    def test(row):
        y = row["axes"]["y"]["limits"]
        x = row["axes"]["x"]["limits"]
        inputs = f"a = {row['a']!r}\nb = {row['b']!r}\nxs = {x!r}\nys = {y!r}\n"
        expected = row.get("normalized", row["metrics"].get(metric.get(name)))
        return inputs + f"expected = {expected!r}\n" + dedent(check).strip() + "\n"

    metric = {
        "capacitance": "query_errors_pct",
        "transfer": "overlap_max_y_span_pct",
        "gate": "x_fraction_covered",
    }
    visible, held = DATA[name]
    CASES.append(
        dict(
            name="dsdig-" + name,
            group="fix",
            prompt="Fix curves.py. "
            + prompt
            + " Points are [x, y] pairs. Return results accurate to 1e-8 absolute. Do not mutate inputs.",
            files={**source(starter), "test_public.py": test(visible)},
            hidden=test(held) + dedent(edge).strip() + "\n",
            gold=source(solution),
        )
    )


add(
    "capacitance",
    "errors(a, b, ys) compares two capacitance traces at 10%, 50%, 90% of b's x domain. "
    "Return a list with the absolute y differences as percentages of the displayed y span ys=[low,high]. "
    "Use piecewise linear interpolation in (x, log10(y)) and the log10 span. "
    "Report None at each query outside a's closed domain. Both traces have strictly increasing x and positive y.",
    """
    def errors(a, b, ys):
        return [100 * abs(u[1]-v[1]) / (ys[1]-ys[0]) for u,v in zip(a,b)][:3]
    """,
    """
    from math import log10

    def value(trace, x):
        for (u,p), (v,q) in zip(trace,trace[1:]):
            if u <= x <= v:
                return log10(p) + (log10(q)-log10(p)) * (x-u)/(v-u)

    def errors(a, b, ys):
        result = []
        for f in (0.1, 0.5, 0.9):
            x = b[0][0] + f * (b[-1][0]-b[0][0])
            y = value(a,x)
            span = log10(ys[1])-log10(ys[0])
            result.append(None if y is None else 100 * abs(y-value(b,x))/span)
        return result
    """,
    """
    from curves import errors
    got = errors(a,b,ys)
    assert isinstance(got,list) and len(got)==3
    assert all(abs(x-y) <= 1e-8 for x,y in zip(got,expected))
    """,
    """
    flat = [[0,10],[10,10]]
    assert errors([[5,10],[6,10]],flat,[1,100]) == [None,0,None]
    got = errors([[1,1],[9,100]],flat,[1,100])
    assert all(abs(u-v)<=1e-8 for u,v in zip(got,[50,0,50])) and len(got)==3
    assert errors([[12,10],[13,10]],flat,[1,100]) == [None]*3
    """,
)

add(
    "gate",
    "coverage(a, b) returns the fraction of the gate-charge reference b's x span also covered by a. "
    "Either trace may run backwards. Collapse consecutive identical points. Raise ValueError for "
    "nonfinite coordinates, fewer than two distinct points, vertical segments or any reversal of x direction. "
    "Validate both traces even if disjoint. Both axes are linear.",
    """
    def coverage(a, b):
        return min(1, len(a)/len(b))
    """,
    """
    import math

    def interval(trace):
        clean = []
        for p in trace:
            if not all(map(math.isfinite,p)):
                raise ValueError
            if not clean or p != clean[-1]:
                clean.append(p)
        if len(clean)<2:
            raise ValueError
        xs = [p[0] for p in clean]
        if xs[0]>xs[-1]:
            xs.reverse()
        if any(x>=y for x,y in zip(xs,xs[1:])):
            raise ValueError
        return xs[0],xs[-1]

    def coverage(a,b):
        l,r = interval(a)
        u,v = interval(b)
        return max(0,min(r,v)-max(l,u))/(v-u)
    """,
    """
    from curves import coverage
    assert abs(coverage(a,b)-expected)<=1e-8
    """,
    """
    ref = [[8,1],[4,2],[4,2],[0,1]]
    assert coverage([[-2,1],[2,1]],ref)==0.25
    assert coverage([[8,0],[1000,1]],ref)==0
    assert coverage(ref,[[2,0],[3,0]])==1
    assert ref == [[8,1],[4,2],[4,2],[0,1]]
    for bad in ([],[[0,1]],[[2,1],[2,1]],[[2,1],[2,2]],[[20,0],[30,1],[22,2]],[[0,1],[1,float('nan')]],[[0,0],[float('inf'),0]]):
        for args in ((bad,ref),(ref,bad)):
            try: coverage(*args)
            except ValueError: continue
            raise AssertionError(args)
    """,
)

add(
    "transfer",
    "peak(a, b, ys) compares two transistor transfer curves. Return the maximum absolute difference "
    "anywhere on their shared x interval as a percentage of the displayed y span ys=[low,high]. "
    "Use continuous piecewise linear interpolation on linear axes. Inputs have strictly increasing x. "
    "Return None when the overlap has zero or negative length. Never extrapolate.",
    """
    def peak(a,b,ys):
        return max(abs(u[1]-v[1]) for u,v in zip(a,b))*100/(ys[1]-ys[0])
    """,
    """
    def at(trace,x):
        for (u,p),(v,q) in zip(trace,trace[1:]):
            if u<=x<=v:
                return p+(q-p)*(x-u)/(v-u)

    def peak(a,b,ys):
        lo = max(a[0][0],b[0][0])
        hi = min(a[-1][0],b[-1][0])
        if lo>=hi:
            return None
        xs = {x for line in (a,b) for x,y in line if lo<=x<=hi}
        return max(abs(at(a,x)-at(b,x)) for x in xs)*100/(ys[1]-ys[0])
    """,
    """
    from curves import peak
    assert abs(peak(a,b,ys)-expected)<=1e-8
    """,
    """
    line = [[0,0],[10,10]]
    spike = [[3,3],[3.001,8.001],[6,6]]
    for u,v in ((line,spike),(spike,line)):
        assert abs(peak(u,v,[-10,10])-25)<=1e-8
    assert peak(line,[[10,1],[11,1]],ys) is None
    assert peak(line,[[100,1],[110,2]],ys) is None
    assert peak(line,[[5,5],[15,5]],[-10,10])==25
    """,
)

add(
    "diode",
    "normalize(points, xs, ys) prepares a body-diode trace for interpolation. "
    "Map each coordinate linearly using its [low,high] axis limits, without clipping. "
    "Collapse consecutive duplicate points, reverse a descending trace, and return a list of pairs "
    "in strictly increasing x order. Raise ValueError on nonfinite inputs, non-increasing axis limits, "
    "fewer than two distinct points, vertical segments, or a change of x direction.",
    """
    def normalize(points,xs,ys):
        return sorted((x/xs[1],y/ys[1]) for x,y in points)
    """,
    """
    import math

    def normalize(points,xs,ys):
        for limits in (xs,ys):
            if not all(map(math.isfinite,limits)) or limits[0]>=limits[1]:
                raise ValueError
        result = []
        for x,y in points:
            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError
            p = ((x-xs[0])/(xs[1]-xs[0]),(y-ys[0])/(ys[1]-ys[0]))
            if not result or p!=result[-1]:
                result.append(p)
        if len(result)<2:
            raise ValueError
        if result[0][0]>result[-1][0]:
            result.reverse()
        if any(u[0]>=v[0] for u,v in zip(result,result[1:])):
            raise ValueError
        return result
    """,
    """
    from curves import normalize
    def check(points,xs,ys,want):
        got = normalize(points,xs,ys)
        assert isinstance(got,list) and len(got)==len(want)
        for p,q in zip(got,want):
            assert len(p)==2 and all(abs(x-y)<=1e-8 for x,y in zip(p,q))
    check(a,xs,ys,expected)
    """,
    """
    points = [[8,1],[8,1],[2,5],[0,5]]
    check(points,[2,6],[1,3],[[-.5,2],[0,2],[1.5,0]])
    assert points == [[8,1],[8,1],[2,5],[0,5]]
    for bad in ([],[[1,2],[1,2]],[[1,2],[1,3]],[[0,0],[4,0],[1,0]],[[1,0],[2,float('inf')]]):
        try: normalize(bad,xs,ys)
        except ValueError: continue
        raise AssertionError(bad)
    for limits in ([2,2],[2,1],[0,float('nan')]):
        for args in ((limits,ys),(xs,limits)):
            try: normalize(a,*args)
            except ValueError: continue
            raise AssertionError(args)
    """,
)
