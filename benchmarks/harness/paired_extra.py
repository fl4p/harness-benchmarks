"""Small independent Python packages for localization and refactoring trials."""

from textwrap import dedent

CASES = []


def add(name, group, prompt, source, public, hidden, changes):
    def clean(s):
        return dedent(s).strip() + "\n"

    files = {k + ".py": clean(v) for k, v in source.items()}
    files["test_public.py"] = clean(public)
    CASES.append(
        dict(
            name=name,
            group=group,
            prompt=prompt,
            files=files,
            hidden=clean(hidden),
            gold={k + ".py": clean(v) for k, v in changes.items()},
        )
    )


add(
    "cursor",
    "locate",
    "The feed loses messages at page boundaries when timestamps collide. Fix pagination for unique integer ids. Order by (timestamp, id) ascending, use that pair as the exclusive cursor and return None after the last page. Keep the public API and do not mutate inputs.",
    dict(
        feed="""
        from selection import pending
        from paging import chunk
        def page(rows, size, cursor=None):
            return chunk(pending(rows, cursor), size)
    """,
        selection="""
        def pending(rows, cursor):
            return sorted(r for r in rows if cursor is None or r[0] > cursor[0])
    """,
        paging="""
        def chunk(rows, size):
            items = rows[:size]
            return items, items[-1][:2] if len(rows) > size else None
    """,
    ),
    """
        from feed import page
        assert page([(2,1,'b'),(1,2,'a')],1) == ([(1,2,'a')],(1,2))
    """,
    """
        from feed import page
        rows = [(i//7,23-i,str(i)) for i in reversed(range(23))]
        before = rows[:]
        for size in (1,2,7,9,23,30):
            c = None
            for i in range(0,len(rows),size):
                got,c = page(rows,size,c)
                expected = sorted(rows)[i:i+size]
                assert got == expected
                assert c == (expected[-1][:2] if i+size < len(rows) else None)
        assert page(rows,4,(3,2)) == ([],None)
        assert rows == before
    """,
    dict(
        selection="""
        def pending(rows, cursor):
            return sorted(r for r in rows if cursor is None or r[:2] > cursor)
    """
    ),
)

add(
    "meter-rollover",
    "locate",
    "Daily totals sometimes split the same UTC day when a meter changes offsets. Sum integer counts by UTC calendar date across all ISO 8601 readings with explicit offsets. Preserve chronological keys and the existing output shape.",
    dict(
        report="""
        from readings import decode
        from totals import summarize
        def daily(rows):
            return summarize(map(decode, rows))
    """,
        readings="""
        from datetime import datetime
        def decode(row):
            t, n = row.split(',')
            return datetime.fromisoformat(t), int(n)
    """,
        totals="""
        def summarize(events):
            counts = {}
            for time, n in events:
                day = time.date().isoformat()
                counts[day] = counts.get(day, 0) + n
            return dict(sorted(counts.items()))
    """,
    ),
    """
        from report import daily
        assert daily(['2024-01-02T00:01+00:00,5']) == {'2024-01-02':5}
    """,
    """
        from report import daily
        got = daily(['2024-03-01T04:59+05:00,1','2024-02-29T23:59-01:30,4',
                     '2024-02-29T00:00+00:00,7','2024-01-01T00:00+00:30,-2'])
        assert list(got.items()) == [('2023-12-31',-2),('2024-02-29',8),('2024-03-01',4)]
        assert daily([]) == {}
    """,
    dict(
        readings="""
        from datetime import datetime, timezone
        def decode(row):
            t, n = row.split(',')
            return datetime.fromisoformat(t).astimezone(timezone.utc), int(n)
    """
    ),
)

add(
    "settings-fallback",
    "locate",
    "User overrides to disable notifications or clear tags disappear in the report. Resolve each named field from the highest-priority layer that has a non-None value. The last layer has highest priority. Preserve falsey values and defaults, without modifying input.",
    dict(
        report="""
        from preferences import resolve
        from defaults import DEFAULTS
        def options(*layers):
            return {k:resolve(k, [DEFAULTS, *layers]) for k in DEFAULTS}
    """,
        defaults="DEFAULTS = dict(notify=True, tags=['news'], limit=20, label='Home')",
        preferences="""
        def resolve(key, layers):
            for layer in reversed(layers):
                if layer.get(key):
                    return layer[key]
    """,
    ),
    """
        from report import options
        assert options({'limit':7}, {'limit':12})['limit'] == 12
    """,
    """
        from report import options
        a = dict(notify=False,tags=[],limit=0,label='')
        b = dict(limit=None, other=1, tags=None)
        assert options(a,b) == dict(notify=False,tags=[],limit=0,label='')
        assert options(a,{'notify':True})['notify'] is True
        assert options({},b) == dict(notify=True, tags=['news'], limit=20,label='Home')
        assert b == dict(limit=None, other=1, tags=None) and a['tags'] == []
    """,
    dict(
        preferences="""
        def resolve(key, layers):
            for layer in reversed(layers):
                if layer.get(key) is not None:
                    return layer[key]
    """
    ),
)

add(
    "utf8-stream",
    "locate",
    "The record reader fails for some network chunk boundaries. Accept any iterable of byte chunks, decode UTF-8 strictly across chunks, count nonempty newline-separated records after trimming, and keep the last unterminated record. Invalid or incomplete UTF-8 must raise UnicodeDecodeError.",
    dict(
        reader="""
        from stream import text
        from records import counts
        def ingest(chunks):
            return counts(text(chunks))
    """,
        stream="""
        def text(chunks):
            return ''.join(chunk.decode() for chunk in chunks)
    """,
        records="""
        from collections import Counter
        def counts(s):
            return dict(Counter(line.strip() for line in s.split('\\n') if line.strip()))
    """,
    ),
    """
        from reader import ingest
        assert ingest([b'a\\nb',b'b']) == {'a':1,'bb':1}
    """,
    """
        from reader import ingest
        raw = ' λ\\r\\n\\n🐚\\nλ\\né'.encode()
        for i in range(len(raw)+1):
            assert ingest(iter([raw[:i],b'',raw[i:]])) == {'λ':2,'🐚':1,'é':1}
        assert ingest([]) == {}
        for bad in [bytes([195]),bytes([255,10])]:
            try:
                ingest([b'ok',bad])
            except UnicodeDecodeError:
                continue
            raise AssertionError
    """,
    dict(
        stream="""
        def text(chunks):
            return b''.join(chunks).decode()
    """
    ),
)

add(
    "ticket-order",
    "locate",
    "Tied jobs are sometimes dispatched alphabetically or crash with dictionary payloads. Dispatch highest numeric priority first, breaking ties by original submission order. Support one-shot iterables and preserve payload objects.",
    dict(
        dispatch="""
        from priority import ranked
        from jobs import pack
        def dispatch(entries):
            return [item for _,item in ranked(pack(entries))]
    """,
        jobs="""
        def pack(entries):
            for entry in entries:
                yield entry['priority'], entry['payload']
    """,
        priority="""
        def ranked(jobs):
            return sorted(jobs, reverse=True)
    """,
    ),
    """
        from dispatch import dispatch
        assert dispatch([dict(priority=1,payload='b'),dict(priority=2,payload='a')]) == ['a','b']
    """,
    """
        from dispatch import dispatch
        assert dispatch(dict(priority=0,payload=x) for x in 'abca') == list('abca')
        items = [dict(priority=p,payload={'i':i}) for i,p in enumerate([-3,4,0,4,-3])]
        got = dispatch(iter(items))
        assert len(got) == 5
        assert all(got[i] is items[j]['payload'] for i,j in enumerate([1,3,2,0,4]))
        assert dispatch([]) == []
    """,
    dict(
        priority="""
        def ranked(jobs):
            return sorted(jobs, key=lambda x:x[0], reverse=True)
    """
    ),
)

add(
    "shared-labels",
    "refactor",
    "Move the duplicated slug algorithm into labels.slug(text) and have both existing entry points call that function at runtime, including after labels.slug is replaced. Preserve existing behavior including Unicode case folding, whitespace and punctuation.",
    dict(
        labels="# Shared label formatting",
        routes="""
        def path(title):
            return '/p/' + '-'.join(title.casefold().split())
    """,
        catalog="""
        def keys(titles):
            return ['-'.join(t.casefold().split()) for t in titles]
    """,
    ),
    """
        from catalog import keys
        from routes import path
        assert path(" Why Now ") == '/p/why-now'
        assert keys(['a b','C']) == ['a-b','c']
    """,
    """
        import catalog, labels, routes
        for s in ('','  Straße!  ','x\\ty Z','---','Ω'):
            want = '-'.join(s.casefold().split())
            assert labels.slug(s) == want
            assert routes.path(s) == '/p/'+want and catalog.keys(iter([s,s])) == [want,want]
        labels.slug = lambda s: '['+s+']'
        assert routes.path(' T ') == '/p/[ T ]'
        assert catalog.keys(['Q',' R']) == ['[Q]','[ R]']
    """,
    dict(
        labels="""
        def slug(text):
            return '-'.join(text.casefold().split())
    """,
        routes="""
        import labels
        def path(title):
            return '/p/' + labels.slug(title)
    """,
        catalog="""
        import labels
        def keys(titles):
            return [labels.slug(t) for t in titles]
    """,
    ),
)

add(
    "typed-points",
    "refactor",
    "Change points.parse to return a frozen dataclass points.Point with int fields x and y instead of a pair. Update both consumers to accept objects with x/y attributes, without tuple access. Preserve formatting and distance results.",
    dict(
        points="""
        def parse(s):
            a,b = s.split(',')
            return int(a),int(b)
    """,
        metric="""
        def distance(a,b):
            return abs(a[0]-b[0])+abs(a[1]-b[1])
    """,
        display="""
        def label(point):
            return '%d:%d' % point
    """,
    ),
    """
        from points import parse
        from display import label
        from metric import distance
        assert label(parse('3,4')) == '3:4'
        assert distance(parse('0,0'),parse('3,4')) == 7
    """,
    """
        from types import SimpleNamespace
        import dataclasses, points, metric, display
        p = points.parse(' -5, 6 ')
        assert dataclasses.is_dataclass(p) and isinstance(p, points.Point)
        assert p == points.Point(x=-5, y=6) and p.__dataclass_params__.frozen
        q = SimpleNamespace(x=2,y=-8)
        assert display.label(q) == '2:-8' and metric.distance(q,p) == 21
        assert len({p,points.parse('-5,6')}) == 1
    """,
    dict(
        points="""
        from dataclasses import dataclass
        @dataclass(frozen=True)
        class Point:
            x: int
            y: int
        def parse(s):
            a,b = s.split(',')
            return Point(int(a),int(b))
    """,
        metric="""
        def distance(a,b):
            return abs(a.x-b.x)+abs(a.y-b.y)
    """,
        display="""
        def label(point):
            return '%d:%d' % (point.x,point.y)
    """,
    ),
)

add(
    "inject-store",
    "refactor",
    "Remove reliance on global storage when a store is supplied. Add keyword-only store=None to both save and recent. Accept any mutable mapping including empty dictionaries and keep the original global behavior when omitted or None. Preserve insertion order and overwrite behavior.",
    dict(
        storage="DATA = {}",
        writer="""
        from storage import DATA
        def save(key, value):
            DATA[key] = value
    """,
        views="""
        from storage import DATA
        def recent(n):
            return list(DATA.values())[-n:] if n > 0 else []
    """,
    ),
    """
        from writer import save
        from views import recent
        save('x',1)
        assert recent(1) == [1]
    """,
    """
        from collections import UserDict
        from inspect import signature, Parameter
        from writer import save
        from views import recent
        for fn in (save,recent):
            assert signature(fn).parameters['store'].kind == Parameter.KEYWORD_ONLY
        store = UserDict()
        save('z',0,store=None)
        for k,v in [('a',3),('b',4),('a',1)]:
            save(k,v,store=store)
        assert store == {'a':1,'b':4}
        assert recent(3,store=store) == [1,4] and recent(1,store=store) == [4]
        assert recent(0,store=store) == [] and recent(2,store={}) == []
        assert recent(1,store=None) == [0] and recent(1) == [0]
    """,
    dict(
        writer="""
        from storage import DATA
        def save(key, value, *, store=None):
            (DATA if store is None else store)[key] = value
    """,
        views="""
        from storage import DATA
        def recent(n, *, store=None):
            data = DATA if store is None else store
            return list(data.values())[-n:] if n > 0 else []
    """,
    ),
)

add(
    "lazy-export",
    "refactor",
    "Make both stages of the export pipeline lazy single-pass iterators. Calling normalize or export must not consume input, and each next() may read only as far as the next nonblank result. Preserve trimming, skipped blanks, one-based numbering and text format.",
    dict(
        cleaner="""
        def normalize(lines):
            return [line.strip() for line in lines if line.strip()]
    """,
        exporter="""
        from cleaner import normalize
        def export(lines):
            return [f'{i}. {s}' for i,s in enumerate(normalize(lines),1)]
    """,
    ),
    """
        from exporter import export
        assert list(export([' a ','','b'])) == ['1. a','2. b']
    """,
    """
        from cleaner import normalize
        from exporter import export
        for fn,pair in [(normalize,['x','y']), (export,['1. x','2. y'])]:
            seen = []
            def records():
                for x in ['  ','x',' y ']:
                    seen.append(x)
                    yield x
                raise RuntimeError('end')
            it = fn(records())
            assert not seen and iter(it) is it
            assert next(it) == pair[0] and len(seen) == 2
            assert next(it) == pair[1] and len(seen) == 3
            try:
                next(it)
            except RuntimeError as err:
                assert str(err) == 'end'
            else:
                raise AssertionError
            assert list(fn(['',' '])) == []
    """,
    dict(
        cleaner="""
        def normalize(lines):
            return (line.strip() for line in lines if line.strip())
    """,
        exporter="""
        from cleaner import normalize
        def export(lines):
            return (f'{i}. {s}' for i,s in enumerate(normalize(lines),1))
    """,
    ),
)

add(
    "domain-errors",
    "refactor",
    "Unify the two parsers' domain errors. Define errors.ParseError(ValueError) with .field and .raw and raise it for invalid decimal integers, chaining the original conversion error. Use fields 'count' and 'port' respectively. In batch.load skip only ParseError, propagating missing keys and unrelated errors. Preserve valid outputs.",
    dict(
        errors="# Public exceptions",
        counts="""
        def count(s):
            return int(s,10)
    """,
        ports="""
        def port(s):
            return int(s,10)
    """,
        batch="""
        from counts import count
        from ports import port
        def load(rows):
            out = []
            for row in rows:
                try:
                    out.append((count(row['count']),port(row['port'])))
                except Exception:
                    pass
            return out
    """,
    ),
    """
        from batch import load
        assert load([dict(count='2',port='80'),dict(count='a',port='1')]) == [(2,80)]
    """,
    """
        from counts import count
        from ports import port
        from errors import ParseError
        from batch import load
        assert issubclass(ParseError, ValueError)
        for key,fn in [('count',count),('port',port)]:
            assert fn(' -12 ') == -12
            for value in ('0xF', '', None):
                try:
                    fn(value)
                except ParseError as e:
                    assert e.field == key and e.raw == value
                    assert isinstance(e.__cause__,(TypeError,ValueError))
                else:
                    raise AssertionError
        assert load([dict(count='0',port='a'),dict(count='2',port='8')]) == [(2,8)]
        class Broken:
            def __getitem__(self,k):
                raise ValueError('bad row')
        for row,err in [({},KeyError),(Broken(),ValueError)]:
            try:
                load([row])
            except err:
                continue
            raise AssertionError
    """,
    dict(
        errors="""
        class ParseError(ValueError):
            def __init__(self,field,raw):
                self.field, self.raw = field, raw
                super().__init__(field,raw)
        def decimal(field,s):
            try:
                return int(s,10)
            except (TypeError,ValueError) as e:
                raise ParseError(field,s) from e
    """,
        counts="""
        from errors import decimal
        def count(s):
            return decimal('count',s)
    """,
        ports="""
        from errors import decimal
        def port(s):
            return decimal('port',s)
    """,
        batch="""
        from counts import count
        from ports import port
        from errors import ParseError
        def load(rows):
            out = []
            for row in rows:
                try:
                    out.append((count(row['count']),port(row['port'])))
                except ParseError:
                    pass
            return out
    """,
    ),
)
