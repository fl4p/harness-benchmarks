"""Small independent Python tasks for the randomized worker benchmark."""

from pathlib import Path
import json
from textwrap import dedent

CASES = []


def script(s):
    return dedent(s).strip() + "\n"


def problem(name, group, title, source, public, hidden, solved, module):
    CASES.append(
        dict(
            name=name,
            group=group,
            prompt=title,
            files={module: script(source), "test_public.py": script(public)},
            hidden=script(hidden),
            gold={module: script(solved)},
        )
    )


# Localized repairs. The worker knows which file to change.
problem(
    "interval-union",
    "fix",
    "Fix merge_intervals in intervals.py. Merge touching and overlapping pairs into sorted [start, end] lists without changing the caller's sequence. Accept unsorted lists of pairs including tuples, empty input and zero-length intervals.",
    (Path(__file__).parent / "repair/intervals.py.txt")
    .read_text()
    .split("class LRUCache")[0],
    """
    from intervals import merge_intervals
    assert merge_intervals([[3,4],[1,3]]) == [[1,4]]
    assert merge_intervals([[1,10],[3,4]]) == [[1,10]]
    """,
    """
    from intervals import merge_intervals as merge
    import itertools
    assert merge([]) == []
    for order in itertools.permutations([(-2,-2), (-4,-1), (0,1), (1,6), (0,0)]):
        a=list(order)
        assert merge(a)==[[-4,-1],[0,6]]
        assert a==list(order)
    a=[[1,4],[2,5]]
    assert merge(a)==[[1,5]] and a==[[1,4],[2,5]]
    """,
    """
    def merge_intervals(intervals):
        out=[]
        for a,b in sorted(map(tuple,intervals)):
            if out and a<=out[-1][1]:
                out[-1][1]=max(out[-1][1],b)
            else:
                out.append([a,b])
        return out
    """,
    "intervals.py",
)

problem(
    "iso-week",
    "fix",
    "Fix reports.py so week_label accepts a datetime.date and returns YYYY-Www using ISO week year and ISO week number, each padded as shown. Keep the existing signature.",
    """
    def week_label(day):
        return day.strftime('%Y-W%W')
    """,
    """
    from reports import week_label
    from datetime import date
    assert week_label(date(2021,1,1)) == '2020-W53'
    """,
    """
    from reports import week_label
    from datetime import date,timedelta
    for yr in (4,1999,2000,2004,2015,2018,2020,2023):
        for i in range(-10,370):
            d=date(yr,1,1)+timedelta(days=i)
            y,w,_=d.isocalendar()
            assert week_label(d)==f'{y:04d}-W{w:02d}'
    """,
    """
    def week_label(day):
        year,week,_=day.isocalendar()
        return f'{year:04d}-W{week:02d}'
    """,
    "reports.py",
)

problem(
    "dotted-config",
    "fix",
    "Fix lookup in options.py. Backslash escapes the next character, so a literal period or backslash can occur inside a key. An unmatched trailing backslash raises ValueError. Preserve empty segments. Return the caller's default on a missing key or non-dict intermediate, and retain falsy values at the leaf.",
    """
    def lookup(options, path, default=None):
        for key in path.split('.'):
            options = options.get(key) or default
        return options
    """,
    r"""
    from options import lookup
    assert lookup({'a.b': {'c': 0}}, r'a\.b.c') == 0
    """,
    r"""
    from options import lookup
    for value in (False,0,'',None,[]):
        assert lookup({'':{'':{'.':value}}},r'..\.','bad') is value
    assert lookup({'a\\': {'b':2}},r'a\\.b') == 2
    assert lookup({'a':3}, 'a.x', 7) == 7
    assert lookup({}, 'missing.deep', 9) == 9
    for p in ('\\','a.b\\'):
        try: lookup({},p)
        except ValueError: pass
        else: raise AssertionError
    """,
    r"""
    def lookup(options, path, default=None):
        fields=['']
        it=iter(path)
        for c in it:
            if c=='.':
                fields.append('')
            elif c=='\\':
                try: fields[-1]+=next(it)
                except StopIteration: raise ValueError
            else:
                fields[-1]+=c
        for k in fields:
            if not isinstance(options,dict) or k not in options:
                return default
            options=options[k]
        return options
    """,
    "options.py",
)

problem(
    "weighted-round",
    "fix",
    "Correct allocate in split.py. Divide a nonnegative integer total proportionally to nonnegative integer weights. Floor each exact quota and give remaining units to largest fractional remainders, breaking ties by original order. Reject negative totals, negative weights, empty weights and all-zero weights with ValueError. Support arbitrary precision.",
    """
    def allocate(total, weights):
        return [round(total*w/sum(weights)) for w in weights]
    """,
    """
    from split import allocate
    assert allocate(2,[1,1,1]) == [1,1,0]
    """,
    """
    from split import allocate
    assert allocate(10,[1,2,3])==[2,3,5]
    assert allocate(0,[0,3])==[0,0]
    assert allocate(2**90+1,[1,1])==[2**89+1,2**89]
    assert allocate(7,[0,3,4,0,3])==[0,2,3,0,2]
    for args in [(1,[]),(1,[0]),(-1,[1]),(3,[4,-1])]:
        try: allocate(*args)
        except ValueError: pass
        else: raise AssertionError
    """,
    """
    def allocate(total,weights):
        s=sum(weights)
        if total<0 or s==0 or any(w<0 for w in weights):
            raise ValueError
        out=[total*w//s for w in weights]
        for i in sorted(range(len(out)), key=lambda i: -(total*weights[i]%s))[:total-sum(out)]:
            out[i]+=1
        return out
    """,
    "split.py",
)

problem(
    "ndjson-feed",
    "fix",
    "Fix feed.py to lazily yield parsed JSON from an iterable of bytes chunks containing UTF-8 lines. Chunk boundaries may split code points. Ignore blank or whitespace-only lines, accept CRLF and a final line without newline. Propagate malformed JSON or UTF-8 errors. Never pull the next chunk before yielding all complete lines from this one.",
    """
    import json
    def records(chunks):
        for chunk in chunks:
            for part in chunk.decode().splitlines():
                yield json.loads(part)
    """,
    r"""
    from feed import records
    assert list(records([b'{"x":', b'3}\n']))==[{'x':3}]
    """,
    r"""
    from feed import records
    import json
    data='  \r\n"å☁"\r\nnull\n42'.encode()
    assert list(records(bytes([b]) for b in data))==['å☁',None,42]
    assert list(records([b'',b'    ']))==[]
    def src():
        yield b'3\n4\n'
        raise AssertionError('eager')
    g=records(src())
    assert next(g)==3 and next(g)==4
    for s,exc in [(b'{',json.JSONDecodeError),(b'"\xff"',UnicodeDecodeError)]:
        try: list(records([s]))
        except exc: pass
        else: raise AssertionError
    """,
    r"""
    import json
    def records(chunks):
        tail=b''
        for chunk in chunks:
            *lines,tail=(tail+chunk).split(b'\n')
            for line in lines:
                if line.strip():
                    yield json.loads(line.decode())
        if tail.strip():
            yield json.loads(tail.decode())
    """,
    "feed.py",
)

# Extend a functioning API. Public tests protect the old contract.
expiry = Path(__file__).parent / "expiry"
problem(
    "cache-ttl",
    "feature",
    (expiry / "task.md").read_text().replace("src/cache.py", "cache.py"),
    (expiry / "cache.py.txt").read_text(),
    """
    from cache import LRUCache
    c=LRUCache(2)
    c.put('a',1)
    c.put('b',2)
    assert c.get('a')==1
    c.put('c',3)
    assert c.get('b',9)==9 and c.get('a')==1
    """,
    (expiry / "extra.py.txt").read_text()
    + "\ntest_deadline()\ntest_reclaim()\ntest_replacement()\ntest_nonpositive()",
    """
    import time
    class LRUCache:
        def __init__(self,capacity,*,clock=time.monotonic):
            self.capacity,self.clock=capacity,clock
            self.data,self.deadlines={},{}
        def _discard(self,k):
            self.data.pop(k,None)
            self.deadlines.pop(k,None)
        def get(self,key,default=None):
            if key in self.deadlines and self.clock()>=self.deadlines[key]:
                self._discard(key)
            if key not in self.data: return default
            self.data[key]=self.data.pop(key)
            return self.data[key]
        def put(self,key,value,*,ttl=None):
            now=self.clock()
            self._discard(key)
            if ttl is not None and ttl<=0: return
            for k,t in list(self.deadlines.items()):
                if now>=t: self._discard(k)
            if ttl is not None: self.deadlines[key]=now+ttl
            self.data[key]=value
            if len(self.data)>self.capacity: self._discard(next(iter(self.data)))
    """,
    "cache.py",
)

problem(
    "matrix-axes",
    "feature",
    "Extend transpose in table.py. Without a fill keyword, keep truncation to the shortest row. With fill=<any value>, pad to the longest row, including when fill is None. A new keyword-only strict=True rejects unequal lengths with ValueError. Providing both strict=True and fill is an error. Support one-shot generators for the rows and each row. Always return a list of lists.",
    """
    def transpose(rows):
        return list(map(list,zip(*rows)))
    """,
    """
    from table import transpose
    assert transpose([[1,2],[3]])==[[1,3]]
    """,
    """
    from table import transpose as t
    marker=object()
    assert t((iter(a) for a in [[1,2],[],[3]]),fill=marker)==[[1,marker,3],[2,marker,marker]]
    assert t([[1],[]],fill=None)==[[1,None]]
    assert t([],strict=True)==[]
    assert t([[3],[4]],strict=True)==[[3,4]]
    for args,kwargs in [([[1],[]],{'strict':True}),([],{'strict':True,'fill':None})]:
        try: t(args,**kwargs)
        except ValueError: pass
        else: raise AssertionError
    """,
    """
    import itertools
    _ABSENT=object()
    def transpose(rows,*,fill=_ABSENT,strict=False):
        if fill is not _ABSENT:
            if strict: raise ValueError
            return list(map(list,itertools.zip_longest(*rows,fillvalue=fill)))
        return list(map(list,zip(*rows,strict=strict)))
    """,
    "table.py",
)

problem(
    "event-unsubscribe",
    "feature",
    "Change Bus.subscribe in events.py to return an idempotent zero-argument unsubscribe function for just that registration, including duplicate callbacks. Each emit takes a snapshot of its registrations in insertion order. Removing or adding listeners during dispatch affects subsequent emits, including nested emits, and cannot change the active iteration. Keep exceptions propagating.",
    """
    class Bus:
        def __init__(self):
            self.handlers = []
        def subscribe(self, handler):
            self.handlers.append(handler)
        def emit(self, event):
            for handler in self.handlers:
                handler(event)
    """,
    """
    from events import Bus
    b=Bus()
    seen=[]
    b.subscribe(seen.append)
    b.emit(3)
    assert seen==[3]
    """,
    """
    from events import Bus
    b=Bus()
    seen=[]
    def first(n):
        seen.append(n)
        if n==1:
            stop()
            b.subscribe(lambda a:seen.append(100*a))
            b.emit(2)
    b.subscribe(first)
    def later(n): seen.append(n*10)
    stop=b.subscribe(later)
    other=b.subscribe(later)
    b.emit(1)
    assert seen==[1,2,20,200,10,10]
    stop()
    other()
    b.emit(3)
    assert seen[-2:]==[3,300]
    b.subscribe(lambda _:1/0)
    try: b.emit(0)
    except ZeroDivisionError: pass
    else: raise AssertionError
    """,
    """
    class Bus:
        def __init__(self):
            self.handlers={}
        def subscribe(self,handler):
            marker=object()
            self.handlers[marker]=handler
            def stop(): self.handlers.pop(marker,None)
            return stop
        def emit(self,event):
            for handler in list(self.handlers.values()):
                handler(event)
    """,
    "events.py",
)

problem(
    "nested-render",
    "feature",
    "Extend render(template, values) in render.py to support ${name:-fallback} placeholders, with arbitrary nesting inside fallback. Use fallback only when the key is missing or its value is None. Never expand placeholder text obtained from values. Valid names contain one or more ASCII letters, digits or underscores. Preserve the existing empty string for missing simple names. Raise ValueError on an invalid name or unclosed placeholder. Treat other characters literally.",
    r"""
    import re
    def render(template, values):
        return re.sub(r'\$\{(\w+)\}',lambda m: str(values.get(m[1],'')),template)
    """,
    """
    from render import render
    assert render('hello ${name}!',{'name':'john'})=='hello john!'
    assert render('${missing}',{})==''
    """,
    """
    from render import render as r
    assert r('x${a:-${b:-${c:-42}}?}!',{'b':None,'c':0})=='x0?!'
    assert r('${a:-b} ${a:-c}',{'a':''})==' '
    assert r('${a:-b}',{'a':'${b}'})=='${b}'
    assert r('${a:-${a:-a}}',{})=='a'
    assert r('$a}${12_}',{'12_':False})=='$a}False'
    for s in ('${a:-${b}','${}','${x-y}','${ñ}'):
        try: r(s,{})
        except ValueError: pass
        else: raise AssertionError
    """,
    r"""
    import re
    def render(template,values):
        def step(i,nested):
            out=''
            while i<len(template):
                if template.startswith('${',i):
                    m=re.match(r'\$\{([a-zA-Z0-9_]+)(:-|\})',template[i:])
                    if not m: raise ValueError
                    i+=m.end()
                    alt=''
                    if m[2]==':-': alt,i=step(i,True)
                    x=values.get(m[1])
                    out+=alt if x is None else str(x)
                elif nested and template[i]=='}':
                    return out,i+1
                else:
                    out+=template[i]
                    i+=1
            if nested: raise ValueError
            return out,i
        return step(0,False)[0]
    """,
    "render.py",
)

problem(
    "graph-layers",
    "feature",
    "Add layers(deps) to plan.py for a mapping from job names to iterables of prerequisite names. Return a list of execution waves, each a sorted list of every job ready at the start of that wave. Include prerequisites missing as keys, deduplicate repeated edges, support generator values, and raise ValueError for any cycle. Keep ready unchanged.",
    """
    def ready(deps,done):
        return sorted(k for k,req in deps.items() if k not in done and set(req)<=done)
    """,
    """
    from plan import ready
    assert ready({'a':[],'b':['a']},set())==['a']
    """,
    """
    from plan import layers
    assert layers({})==[]
    assert layers({'a':iter(['y','y','x']),'f':['a','x'],'b':['x'],'t':[]})==[['t','x','y'],['a','b'],['f']]
    for graph in ({'a':['a']},{'a':['b'],'b':['a'],'x':[]}):
        try: layers(graph)
        except ValueError: pass
        else: raise AssertionError
    """,
    """
    def ready(deps,done):
        return sorted(k for k,req in deps.items() if k not in done and set(req)<=done)
    def layers(deps):
        g={k:set(v) for k,v in deps.items()}
        for name in set().union(*g.values()):
            g.setdefault(name,set())
        out=[]
        done=set()
        while len(done)<len(g):
            wave=ready(g,done)
            if not wave: raise ValueError
            done.update(wave)
            out.append(wave)
        return out
    """,
    "plan.py",
)


# Reproduce an incident and identify the first incorrect computation.
def diagnose(name, symptom, source, public, culprit, observed, expected):
    answer = dict(culprit=culprit, observed=observed, expected=expected)
    prompt = (
        symptom
        + " Investigate and explain the cause, leaving all source files untouched. "
        'Write answer.json as an object with exactly three keys. Set "culprit" to the basename '
        'including .py with the first incorrect calculation, "observed" to the actual return '
        'value of incident(), and "expected" to the intended return value. Use JSON values.'
    )
    files = {k + ".py": script(v) for k, v in source.items()}
    files["test_public.py"] = script(public)
    hidden = script(f"""
        import json
        from pathlib import Path
        from app import incident
        assert incident()=={observed!r}
        assert Path('answer.json').is_file()
        answer=json.loads(Path('answer.json').read_text())
        assert answer=={answer!r}
    """)
    CASES.append(
        dict(
            name=name,
            group="diagnose",
            prompt=prompt,
            files=files,
            hidden=hidden,
            gold={"answer.json": json.dumps(answer)},
        )
    )


diagnose(
    "tariff-step",
    "A tariff is charged at the last rate at or before each integer timestamp. Investigate the wrong total at a tariff boundary.",
    dict(
        app="""
    from billing import bill
    def incident():
        return bill([(0,2),(4,7),(8,11)],[(2,3),(4,2),(8,1),(9,2)])
    """,
        billing="""
    from rates import index
    def bill(table, samples):
        return sum(table[index(table,t)][1]*q for t,q in samples)
    """,
        rates="""
    from bisect import bisect_left
    def index(table,t):
        return max(0,bisect_left([k for k,_ in table],t)-1)
    """,
    ),
    "from billing import bill\nassert bill([(0,2),(3,4)],[(1,2)])==4",
    "rates.py",
    39,
    53,
)

diagnose(
    "shared-lines",
    "Each invoice must contain just its own lines and preserve earlier snapshots. Investigate cross-invoice contamination.",
    dict(
        app="""
    from invoices import build
    def incident():
        a=build('A',[3,1])
        b=build('B',[2])
        return [a['items'],b['items']]
    """,
        invoices="""
    from templates import fresh
    def build(key,counts):
        row=fresh()
        row['id']=key
        row['items'].extend(counts)
        return row
    """,
        templates="""
    SAMPLE={'id':None,'items':[]}
    def fresh():
        return SAMPLE.copy()
    """,
    ),
    "from invoices import build\nassert build('A',[1])['items']==[1]",
    "templates.py",
    [[3, 1, 2], [3, 1, 2]],
    [[3, 1], [2]],
)

diagnose(
    "bucket-zone",
    "Packets must be grouped into UTC hours using their embedded offset. Investigate wrong bucket assignments.",
    dict(
        app="""
    from buckets import group
    def incident():
        return group(['2025-03-01T04:55+05:00','2025-02-28T23:15+00:00','2025-03-01T00:01-01:00'])
    """,
        buckets="""
    from convert import stamp
    def group(events):
        out={}
        for value in events:
            key=stamp(value).strftime('%Y%m%d%H')
            out[key]=out.get(key,0)+1
        return out
    """,
        convert="""
    from datetime import UTC, datetime
    def stamp(value):
        return datetime.fromisoformat(value).replace(tzinfo=UTC)
    """,
    ),
    "from buckets import group\nassert group(['2025-01-01T09:10+00:00'])=={'2025010109':1}",
    "convert.py",
    {"2025030104": 1, "2025022823": 1, "2025030100": 1},
    {"2025022823": 2, "2025030101": 1},
)

diagnose(
    "skipped-retry",
    "The scheduler must drop all jobs already at or above the retry cap, then retry each remaining job once in input order. Investigate extra jobs.",
    dict(
        app="""
    from scheduler import step
    def incident():
        return step([('a',3),('b',4),('c',1),('d',3),('e',3)],3)
    """,
        scheduler="""
    from jobs import prune
    def step(pairs,cap):
        batch=list(pairs)
        prune(batch,cap)
        return [name for name,count in batch]
    """,
        jobs="""
    def prune(batch,cap):
        for item in batch:
            if item[1]>=cap:
                batch.remove(item)
    """,
    ),
    "from scheduler import step\nassert step([('a',2),('b',3)],3)==['a']",
    "jobs.py",
    ["b", "c", "e"],
    ["c"],
)

diagnose(
    "late-capture",
    "A reporting system creates one converter per multiplier. Each must multiply by its own factor. Investigate identical outputs.",
    dict(
        app="""
    from calc import convert
    def incident():
        return convert([2,4,7],9)
    """,
        calc="""
    from registry import build
    def convert(keys,value):
        fns=build(keys)
        return [fns[k](value) for k in keys]
    """,
        registry="""
    def build(keys):
        functions={}
        for key in keys:
            functions[key]=lambda value: key*value
        return functions
    """,
    ),
    "from calc import convert\nassert convert([9],2)==[18]",
    "registry.py",
    [63, 63, 63],
    [18, 36, 63],
)
