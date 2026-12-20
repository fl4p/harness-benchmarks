"""Fresh tasks for comparing frozen worker settings. Nothing here is copied into worker homes except files and prompt."""

from textwrap import dedent

CASES = []


def add(name, group, prompt, source, public, hidden, solution):
    def clean(s):
        return dedent(s).strip() + "\n"

    def module(s):
        return {k + ".py": clean(v) for k, v in s.items()}

    files = module(source)
    files["test_public.py"] = clean(public)
    CASES.append(
        dict(
            name=name,
            group=group,
            prompt=prompt,
            files=files,
            hidden=clean(hidden),
            gold=module(solution),
        )
    )


add(
    "watermark",
    "fix",
    "Fix Stream.push and finish in reorder.py. Each push(time, payload) queues an event then returns a list of all queued pairs through max_time_seen - lag inclusive in time order, FIFO for ties. Reject a timestamp at or below the PREVIOUS watermark with ValueError without changing state. Times are integers (possibly negative), lag nonnegative, payloads need not compare. finish drains everything, is idempotent and resets for reuse.",
    dict(
        reorder="""
        class Stream:
            def __init__(self,lag):
                self.lag=lag
                self.events=[]
            def push(self,t,payload):
                self.events.append((t,payload))
                self.events.sort()
                return [p for p in self.events if p[0]<t-self.lag]
            def finish(self):
                return self.events
    """
    ),
    """
        from reorder import Stream
        s=Stream(3)
        assert s.push(2,'a')==[]
        assert s.finish()==[(2,'a')]
    """,
    """
        from reorder import Stream
        s=Stream(4)
        assert s.push(-4,{})==s.push(-6,{'b':2})==s.push(-6,{})==[]
        assert s.push(-2,3)==[(-6,{'b':2}),(-6,{})]
        for t in [-8,-6]:
            try: s.push(t,1)
            except ValueError: pass
            else: assert False
        assert s.push(-3,4)==[]
        assert s.push(1,0)==[(-4,{}),(-3,4)]
        assert s.finish()==[(-2,3),(1,0)] and s.finish()==[]
        assert s.push(-100,None)==[]
        assert Stream(0).push(0,False)==[(0,False)]
    """,
    dict(
        reorder="""
        class Stream:
            def __init__(self,lag):
                self.lag=lag
                self.events=[]
                self.bound=None
            def push(self,t,payload):
                if self.bound is not None and t<=self.bound: raise ValueError
                self.events.append((t,payload))
                self.events.sort(key=lambda x:x[0])
                self.bound=self.events[-1][0]-self.lag
                out=[p for p in self.events if p[0]<=self.bound]
                del self.events[:len(out)]
                return out
            def finish(self):
                out,self.events,self.bound=self.events,[],None
                return out
    """
    ),
)

add(
    "nested-rollback",
    "fix",
    "Fix Store.transaction in kv.py. A successful nested transaction merges into its parent. On any BaseException restore the exact dictionary contents from entry, including in-place changes to nested JSON values, then re-raise. Keep the identity of store.data and yield the store. A caught inner rollback must allow further outer edits. Independent instances must not interfere.",
    dict(
        kv="""
        from contextlib import contextmanager
        class Store:
            def __init__(self):
                self.data={}
            @contextmanager
            def transaction(self):
                self.backup=dict(self.data)
                try: yield self
                except Exception:
                    self.data=self.backup
                    raise
    """
    ),
    """
        from kv import Store
        s=Store()
        with s.transaction() as t: t.data['key']=4
        assert s.data=={'key':4}
    """,
    """
        from kv import Store
        class Stop(BaseException): pass
        s,u=Store(),Store()
        d=s.data
        d['x']=[{'a':0}]
        try:
            with s.transaction() as t:
                assert t is s
                d['x'][0]['a']=1
                with s.transaction(): d['y']=2
                with u.transaction(): u.data['a']=3
                raise Stop
        except Stop: pass
        else: assert False
        assert d is s.data and d=={'x':[{'a':0}]} and u.data=={'a':3}
        with s.transaction():
            d['y']=6
            try:
                with s.transaction():
                    d.clear()
                    raise ValueError
            except ValueError: pass
            d['z']=7
        assert d=={'x':[{'a':0}],'y':6,'z':7} and d is s.data
    """,
    dict(
        kv="""
        from contextlib import contextmanager
        from copy import deepcopy
        class Store:
            def __init__(self):
                self.data={}
            @contextmanager
            def transaction(self):
                old=deepcopy(self.data)
                try: yield self
                except BaseException:
                    self.data.clear()
                    self.data.update(old)
                    raise
    """
    ),
)

add(
    "utf16-edit",
    "fix",
    "Fix apply(text, edits) in patcher.py. Edits are an iterable of (start,end,replacement), with half-open offsets measured in UTF-16 code units in the ORIGINAL Unicode string (no unpaired surrogates). Accept arbitrary order, touching ranges and repeated insertions at the same offset in supplied order. Reject invalid bounds, offsets inside surrogate pairs, overlapping nonempty ranges and insertions strictly inside a replaced range with ValueError. Insertions at a range start precede its replacement, at its end follow it.",
    dict(
        patcher="""
        def apply(text,edits):
            for a,b,r in edits:
                text=text[:a]+r+text[b:]
            return text
    """
    ),
    """
        from patcher import apply
        assert apply('abc',[(1,2,'x')])=='axc'
    """,
    """
        from patcher import apply
        t='x🪴yz'
        assert apply(t,iter([(3,4,'R'),(1,3,'!'),(1,1,'b'),(3,3,'a'),(1,1,'A'),(5,5,'?')]))=='xbA!aRz?'
        assert apply('',[(0,0,'α')])=='α'
        for edits in [[(0,2,'')],[(2,2,'')],[(1,6,'')],[(-1,0,'')],[(3,1,'')],[(1,4,''),(3,3,'x')],[(3,5,''),(0,4,'')],[(0,1,''),(0,1,'')]]:
            try: apply(t,edits)
            except ValueError: pass
            else: assert False
    """,
    dict(
        patcher="""
        def apply(text,edits):
            offsets={0:0}
            n=0
            for i,c in enumerate(text,1):
                n+=1+(ord(c)>65535)
                offsets[n]=i
            out=[]
            cursor=0
            for a,b,r in sorted(edits,key=lambda x:x[:2]):
                if a<cursor or b<a or a not in offsets or b not in offsets: raise ValueError
                out.extend([text[offsets[cursor]:offsets[a]],r])
                cursor=b
            return ''.join(out)+text[offsets[cursor]:]
    """
    ),
)

add(
    "merge-tombstones",
    "fix",
    "Repair materialize in views.py. Combine a base dict and any number of iterable change streams ordered by integer revision within each stream. Changes are (revision,key,value); last write per key wins by revision, then higher stream index, then later position. DELETE is an identity sentinel, while None and falsey values are data. Optional keyword until is an inclusive revision limit. For each stream stop at its first later item without fetching another. Return an independent deep copy without mutating inputs.",
    dict(
        views="""
        DELETE=object()
        def materialize(base,*streams,until=None):
            data=dict(base)
            for stream in streams:
                for rev,k,v in stream:
                    if v: data[k]=v
                    else: data.pop(k,None)
            return data
    """
    ),
    """
        from views import materialize
        assert materialize({},[(1,'x',2)])=={'x':2}
    """,
    """
        from views import materialize,DELETE
        def seq():
            yield 1,'b',None
            yield 5,'a',DELETE
            yield 5,'d',9
            yield 8,'a',True
            raise AssertionError
        x={'a':1,'k':[]}
        y=[(2,'a',2),(5,'b',0),(5,'d',False),(5,'d',[])]
        z=materialize(x,seq(),iter(y),until=5)
        assert z=={'k':[],'b':0,'d':[]}
        z['k'].append(1); z['d'].append(1)
        assert x=={'a':1,'k':[]} and y[-1][-1]==[]
        assert materialize({},[(0,'a',None),(0,'b',DELETE)],until=0)=={'a':None}
        assert materialize({},[(8,'a',1)],[(7,'a',2)])=={'a':1}
    """,
    dict(
        views="""
        from copy import deepcopy
        DELETE=object()
        def materialize(base,*streams,until=None):
            data=dict(base)
            last={}
            for stream in streams:
                for rev,k,v in stream:
                    if until is not None and rev>until: break
                    if k in last and last[k]>rev: continue
                    last[k]=rev
                    if v is DELETE: data.pop(k,None)
                    else: data[k]=v
            return deepcopy(data)
    """
    ),
)

add(
    "glob-router",
    "fix",
    "Fix the route matcher. Paths and patterns have one or more nonempty slash-separated components, no leading slash. A whole component * matches one component, ** matches zero or more, everything else is literal. Support multiple ** anywhere. Pick the matching route with the most literal components, breaking ties by fewer ** then earlier registration. Return its value (including None), or raise KeyError(path) if none. Rules can be a generator.",
    dict(
        routes="""
        from patterns import matches
        def lookup(rules,path):
            return next(v for p,v in rules if matches(p,path))
    """,
        patterns="""
        from fnmatch import fnmatch
        def matches(pattern,path): return fnmatch(path,pattern)
    """,
    ),
    """
        from routes import lookup
        assert lookup([('a/*',3)],'a/b')==3
    """,
    """
        from routes import lookup
        from patterns import matches
        assert matches('**/z/**/b/**','z/b')
        assert matches('**/z/**/b/**','a/z/y/z/b/q/r')
        assert not matches('a/*','a/b/c') and not matches('a/?','a/b')
        rules=[('**',4),('**/b/**',1),('a/*',2),('*/b',3),('a/b',None)]
        assert lookup(iter(rules),'a/b') is None
        assert lookup(rules[:-1],'a/b')==2
        assert lookup(rules,'x/b/z')==1
        try: lookup([('a*',1)],'ab')
        except KeyError as e: assert e.args==('ab',)
        else: assert False
    """,
    dict(
        routes="""
        from patterns import matches
        def lookup(rules,path):
            def score(pair):
                bits=pair[0].split('/')
                return sum(x not in ('*','**') for x in bits),-bits.count('**')
            best=max(((p,v) for p,v in rules if matches(p,path)),key=score,default=None)
            if best is None: raise KeyError(path)
            return best[1]
    """,
        patterns="""
        from functools import cache
        def matches(pattern,path):
            a,b=pattern.split('/'),path.split('/')
            @cache
            def visit(i,j):
                if i==len(a): return j==len(b)
                if a[i]=='**': return visit(i+1,j) or (j<len(b) and visit(i,j+1))
                return j<len(b) and a[i] in ('*',b[j]) and visit(i+1,j+1)
            return visit(0,0)
    """,
    ),
)

add(
    "range-list",
    "feature",
    "Extend parse in ranges.py from single byte ranges to comma-separated ranges. Keep the existing parse(header,size) API and return sorted, coalesced half-open spans including adjacent merges. Require 'bytes=' followed by one or more items N-M, N- or -N with ASCII nonnegative digits only; allow spaces and tabs around items. Reject any malformed item, reversed bounds or negative size with ValueError. Clip to size, ignore valid unsatisfiable ranges including -0. Do not expand individual bytes.",
    dict(
        ranges="""
        def parse(header,size):
            a,b=header.removeprefix('bytes=').split('-')
            return [(int(a),int(b)+1)]
    """
    ),
    """
        from ranges import parse
        assert parse('bytes=2-4',8)==[(2,5)]
    """,
    """
        from ranges import parse
        assert parse('bytes=  8- , -2, 0-0,1-3, 5-6, -0, 40-42',10)==[(0,4),(5,7),(8,10)]
        assert parse('bytes=0-, -8',0)==[]
        assert parse('bytes=-999,1-3',5)==[(0,5)]
        assert parse('bytes=1-9,3-4,9-20,21-22',10**15)==[(1,23)]
        for s in ['1-2','bytes=2-1','bytes=-','bytes=','bytes=0-1,','bytes=+1-','bytes=0-2,3 -5','bytes=１-2','bytes=8-5','bytes=1-2,0-3x']:
            try: parse(s,5)
            except ValueError: pass
            else: assert False
        try: parse('bytes=-5',-1)
        except ValueError: pass
        else: assert False
    """,
    dict(
        ranges="""
        import re
        def parse(header,size):
            if size<0 or not header.startswith('bytes='): raise ValueError
            spans=[]
            for item in header[6:].split(','):
                m=re.fullmatch('([0-9]*)-([0-9]*)',item.strip(' \t'))
                if not m or not any(m.groups()): raise ValueError
                a,b=m.groups()
                if a and b and int(a)>int(b):raise ValueError
                start=int(a) if a else max(0,size-int(b))
                stop=min(size,int(b)+1) if a and b else size
                if start<stop:spans.append((start,stop))
            out=[]
            for a,b in sorted(spans):
                if out and out[-1][1]>=a: out[-1]=(out[-1][0],max(out[-1][1],b))
                else: out.append((a,b))
            return out
    """
    ),
)

add(
    "session-blocks",
    "feature",
    "Implement sessions(events,gap) in groups.py. Input is a one-shot iterable of (time,user) sorted by integer time, users are strings. Per user, consecutive events belong to one session when the gap is <= gap. Return a generator yielding (user,first,last,count). Before processing each event at t emit sessions whose last time + gap < t, in order of last time then user name. Flush remaining sessions in that order at EOF. Reject negative gap or decreasing times with ValueError. Do not consume a later event before yielding all sessions expired by the current event.",
    dict(
        groups="""
        def sessions(events,gap):
            for t,user in events:
                yield user,t,t,1
    """
    ),
    """
        from groups import sessions
        assert list(sessions([(1,'x')],0))==[('x',1,1,1)]
    """,
    """
        from groups import sessions
        def stream():
            yield from [(0,'z'),(0,'b'),(0,'a'),(1,'z'),(2,'z'),(3,'a')]
            raise AssertionError
        it=sessions(stream(),2)
        assert next(it)==('a',0,0,1) and next(it)==('b',0,0,1)
        assert list(sessions(iter([(0,'b'),(1,'a'),(2,'b'),(4,'b'),(9,'a')]),2))==[('a',1,1,1),('b',0,4,3),('a',9,9,1)]
        assert list(sessions([(0,'c'),(0,'c')],0))==[('c',0,0,2)]
        for e,g in [([], -1),([(9,'a'),(8,'b')],1)]:
            try: list(sessions(e,g))
            except ValueError: pass
            else: assert False
    """,
    dict(
        groups="""
        def sessions(events,gap):
            if gap<0: raise ValueError
            active={}
            def expire(t):
                for last,key in sorted((v[1],k) for k,v in active.items() if t is None or v[1]+gap<t):
                    yield (key,*active.pop(key))
            prev=None
            for t,user in events:
                if prev is not None and t<prev: raise ValueError
                prev=t
                yield from expire(t)
                start,_,n=active.get(user,(t,t,0))
                active[user]=(start,t,n+1)
            yield from expire(None)
    """
    ),
)

add(
    "rebuild-plan",
    "feature",
    "Add plan(deps,changed) to builds.py. deps maps every target string to a list of prerequisite target names. changed is an iterable. Rebuild only changed targets and all their transitive dependents. Return a list of parallel waves, each a sorted list of all remaining affected targets whose affected prerequisites were finished in earlier waves. Raise KeyError for unknown changed targets or dependencies anywhere. Raise ValueError on an affected cycle, ignore cycles entirely outside the affected set. Preserve inputs and the direct function.",
    dict(
        builds="""
        def direct(deps,name):
            return sorted(t for t,needs in deps.items() if name in needs)
    """
    ),
    """
        from builds import direct
        assert direct({'b':['a'],'a':[]},'a')==['b']
    """,
    """
        import builds as b
        d={'c':['a','b','b'],'a':[],'b':['a'],'d':['a'],'e':['d','c'],'x':['x']}
        assert b.plan(d,iter(['b','b']))==[['b'],['c'],['e']]
        assert b.plan(d,[])==[]
        assert b.plan(d,['d','a'])==[['a'],['b','d'],['c'],['e']]
        assert d['c']==['a','b','b'] and b.direct(d,'a')==['b','c','d']
        for graph,targets,error in [(d,['x'],ValueError),(d,['q'],KeyError),({'a':['bad'],'b':[]},['b'],KeyError),({'a':['b'],'b':['a','c'],'c':[]},['c'],ValueError)]:
            try: b.plan(graph,targets)
            except error: pass
            else: assert False
    """,
    dict(
        builds="""
        def direct(deps,name):
            return sorted(t for t,needs in deps.items() if name in needs)
        def plan(deps,changed):
            pending=set(changed)
            for x in pending.union(*deps.values()):deps[x]
            q=list(pending)
            while q:
                for x in direct(deps,q.pop()):
                    if x not in pending: pending.add(x);q.append(x)
            out=[]
            while pending:
                wave=sorted(x for x in pending if not pending.intersection(deps[x]))
                if not wave: raise ValueError
                pending.difference_update(wave)
                out.append(wave)
            return out
    """
    ),
)

add(
    "pointer-list",
    "feature",
    "Implement persistent replace(doc, path, value) in tree.py for JSON data. Empty path replaces root. Otherwise require a leading /, split on / preserving empty keys and decode ~0 as ~ and ~1 as / exactly once. Reject other tilde escapes with ValueError. Dict keys must exist (KeyError). List segments must be canonical ASCII decimal indices (0 or no leading zero, malformed ValueError, out of range IndexError). Traversing a scalar raises TypeError. Copy only containers on the path, sharing untouched objects by identity. Do not mutate inputs.",
    dict(
        tree="""
        def replace(doc,path,value):
            doc[path]=value
            return doc
    """
    ),
    """
        import tree
        assert callable(tree.replace)
    """,
    """
        from tree import replace
        a={'a/b':[{'~1':{'':1}},[]],'s':{}}
        r=replace(a,'/a~1b/0/~01/',2)
        assert r['a/b'][0]['~1']['']==2 and a['a/b'][0]['~1']['']==1
        assert r['s'] is a['s'] and r['a/b'][1] is a['a/b'][1]
        assert replace(a,'',None) is None
        assert replace({'01':2},'/01',3)=={'01':3}
        for path,err in [('x',ValueError),('/~',ValueError),('/~2',ValueError),('/a~1b/-1',ValueError),('/a~1b/01',ValueError),('/a~1b/١',ValueError),('/a~1b/2',IndexError),('/missing',KeyError),('/a~1b/0/~01//x',TypeError)]:
            try: replace(a,path,3)
            except err: pass
            else: assert False
    """,
    dict(
        tree="""
        import re
        def replace(doc,path,value):
            if not path: return value
            if not path.startswith('/') or re.search('~(?![01])',path):raise ValueError
            part,sep,rest=path[1:].partition('/')
            part=part.replace('~1','/').replace('~0','~')
            if isinstance(doc,list):
                if not re.fullmatch('0|[1-9][0-9]*',part):raise ValueError
                part=int(part)
            elif not isinstance(doc,dict):raise TypeError
            out=doc.copy()
            out[part]=replace(doc[part],sep+rest,value)
            return out
    """
    ),
)

add(
    "stock-bundle",
    "feature",
    "Add reserve(stock, recipes, order) to stock.py. Dicts hold integer quantities; recipes map bundle names to dicts of components, which may themselves be bundles. Recursively expand the order into leaf totals. Ignore zero entries, reject negative quantities encountered during expansion and reachable recipe cycles with ValueError. Empty recipes consume nothing. Missing leaf stock counts as zero. Return False without changing stock on any shortage. On success decrement leaf stock in place, keep zero balances and return True. Errors must leave all inputs intact. Preserve count().",
    dict(
        stock="""
        def count(stock,sku):
            return stock.get(sku,0)
    """
    ),
    """
        from stock import count
        assert count({},'x')==0
    """,
    """
        import stock as s
        r={'kit':{'pair':2,'x':1},'pair':{'x':2,'y':1},'a':{'b':1},'b':{'a':1},'empty':{}}
        d={'x':7,'y':3}
        assert s.reserve(d,r,{'kit':1,'pair':1,'x':1}) is False and d=={'x':7,'y':3}
        assert s.reserve(d,r,{'missing':1}) is False
        for o in [{'kit':1,'a':1},{'x':1,'z':-1}]:
            try:s.reserve(d,r,o)
            except ValueError:pass
            else:assert False
            assert d=={'x':7,'y':3}
        assert s.reserve(d,r,{'kit':1,'pair':1,'empty':3,'a':0}) is True
        assert d=={'x':0,'y':0} and r['kit']=={'pair':2,'x':1}
        assert s.count(d,'x')==0
    """,
    dict(
        stock="""
        def count(stock,sku):
            return stock.get(sku,0)
        def reserve(stock,recipes,order):
            needs={}
            def walk(items,f,path):
                for k,v in items.items():
                    if not v: continue
                    if v<0 or k in path:raise ValueError
                    if k in recipes:walk(recipes[k],f*v,path|{k})
                    else:needs[k]=needs.get(k,0)+f*v
            walk(order,1,set())
            if any(stock.get(k,0)<v for k,v in needs.items()):return False
            for k,v in needs.items():stock[k]-=v
            return True
    """
    ),
)

add(
    "ledger-replay",
    "integration",
    "Fix ledger replay end-to-end. replay(lines) receives a one-shot iterable of JSON strings. Skip blank lines. Each entry has id, account and decimal-string amount. Deduplicate by id before rounding. Reused ids with different account or numerically different amount raise ValueError. Sum exact decimals per account and round only the final total to cents using half-even. Return a dict of fixed two-decimal strings, normalize negative zero to '0.00'. Reject nonfinite amounts as ValueError. Keep CSV export in sorted account order with correct escaping and LF row endings, no header.",
    dict(
        ledger="""
        import json
        from money import amount
        def replay(lines):
            totals={}
            for line in lines:
                row=json.loads(line)
                k=row['account']
                totals[k]=totals.get(k,0)+amount(row['amount'])
            return {k:str(x) for k,x in totals.items()}
    """,
        money="""
        def amount(s): return round(float(s),2)
    """,
        report="""
        from ledger import replay
        def export(lines):
            return ''.join(k+','+v+'\\n' for k,v in replay(lines).items())
    """,
    ),
    """
        from ledger import replay
        assert replay([])=={}
    """,
    """
        import json
        from ledger import replay
        from report import export
        def line(i,k,v):return json.dumps(dict(id=i,account=k,amount=v))
        rows=[' ',line(1,'z','.005'),line(2,'z','.005'),line(1,'z','0.0050'),line(3,'a,b','-.001'),line(4,'b','1.225'),line(5,'c','1.235')]
        assert replay(iter(rows))=={'a,b':'0.00','z':'0.01','b':'1.22','c':'1.24'}
        assert export(rows)=='"a,b",0.00\\nb,1.22\\nc,1.24\\nz,0.01\\n'
        for extra in [line(1,'q','.005'),line(1,'z','.0049'),line(8,'n','NaN'),line(9,'n','Infinity')]:
            try:replay(rows+[extra])
            except ValueError:pass
            else:assert False
    """,
    dict(
        ledger="""
        import json
        from decimal import Decimal, ROUND_HALF_EVEN
        from money import amount
        def replay(lines):
            totals={}
            seen={}
            for line in lines:
                if not line.strip():continue
                row=json.loads(line)
                i,k,v=row['id'],row['account'],amount(row['amount'])
                if i in seen:
                    if seen[i]!=(k,v):raise ValueError
                    continue
                seen[i]=k,v
                totals[k]=totals.get(k,0)+v
            return {k:str(x.quantize(Decimal('.01'),rounding=ROUND_HALF_EVEN) or Decimal('0.00')) for k,x in totals.items()}
    """,
        money="""
        from decimal import Decimal
        def amount(s):
            v=Decimal(s)
            if not v.is_finite():raise ValueError
            return v
    """,
        report="""
        import csv,io
        from ledger import replay
        def export(lines):
            out=io.StringIO()
            csv.writer(out,lineterminator='\\n').writerows(sorted(replay(lines).items()))
            return out.getvalue()
    """,
    ),
)

add(
    "schema-upgrade",
    "integration",
    "Upgrade the settings API in config_api.py. load(raw) accepts a JSON string with an object. Absent version or integer 1 uses legacy top-level host and port. Migrate those to endpoint.host and endpoint.port in version 2. Reject a legacy endpoint, unsupported versions, or non-object endpoint with ValueError. Both versions default missing host to 'local' and port to 80. Require nonempty string host, integer port 1..65535 and integer version, excluding booleans. Preserve unknown fields at both levels. dump(obj) must apply the same conversion and validation without mutation and return compact JSON with sorted keys.",
    dict(
        config_api="""
        import json
        from migration import upgrade
        from validate import check
        def load(raw):
            cfg=upgrade(json.loads(raw))
            check(cfg)
            return cfg
        def dump(obj):return json.dumps(obj)
    """,
        migration="""
        def upgrade(obj):
            obj['version']=2
            return obj
    """,
        validate="""
        def check(cfg): pass
    """,
    ),
    """
        from config_api import load
        assert load('{}')['version']==2
    """,
    """
        import json
        from config_api import load,dump
        a={'port':91,'opaque':[1]}
        raw=dump(a)
        assert raw=='{"endpoint":{"host":"local","port":91},"opaque":[1],"version":2}' and 'version' not in a
        assert dump(load(raw))==raw
        assert load('{"version":2,"endpoint":{"host":"h","tls":true}}')['endpoint']=={'host':'h','tls':True,'port':80}
        for v in [True,1.0,3,None]:
            try:load(json.dumps({'version':v}))
            except ValueError:pass
            else:assert False
        for bad in [[],{'port':0},{'host':''},{'port':True},{'port':65536},{'endpoint':{}},{'version':2,'endpoint':None},{'version':2,'endpoint':{'port':2.0}}]:
            for f,x in [(load,json.dumps(bad)),(dump,bad)]:
                try:f(x)
                except ValueError:pass
                else:assert False
    """,
    dict(
        config_api="""
        import json
        from migration import upgrade
        from validate import check
        def load(raw):
            cfg=upgrade(json.loads(raw))
            check(cfg)
            return cfg
        def dump(obj):
            cfg=upgrade(obj)
            check(cfg)
            return json.dumps(cfg,sort_keys=True,separators=(',',':'))
    """,
        migration="""
        from copy import deepcopy
        def upgrade(obj):
            if not isinstance(obj,dict):raise ValueError
            cfg=deepcopy(obj)
            v=cfg.get('version',1)
            if type(v)!=int or v not in (1,2): raise ValueError
            if v==1:
                if 'endpoint' in cfg:raise ValueError
                cfg['endpoint']={k:cfg.pop(k) for k in ('host','port') if k in cfg}
            cfg['version']=2
            ep=cfg.setdefault('endpoint',{})
            if not isinstance(ep,dict):raise ValueError
            ep.setdefault('host','local')
            ep.setdefault('port',80)
            return cfg
    """,
        validate="""
        def check(cfg):
            h,p=cfg['endpoint']['host'],cfg['endpoint']['port']
            if not isinstance(h,str) or not h or type(p)!=int or not 1<=p<=65535:raise ValueError
    """,
    ),
)

add(
    "frame-decoder",
    "integration",
    "Make wire.pack and Decoder in wire.py interoperate. Each frame has a two-byte UNSIGNED big-endian byte length followed by that many UTF-8 bytes. pack accepts text, rejects payloads above 65535 bytes with ValueError. Decoder.feed(bytes) returns a list of newly complete strings. Accept arbitrary chunking, empty strings, multiple frames and split UTF-8. finish() returns None for a clean boundary and raises EOFError on any incomplete header or payload, resetting either way. Propagate UnicodeDecodeError on a complete invalid payload and discard the entire buffered input on that error so the decoder can be reused.",
    dict(
        wire="""
        from encoding import pack
        from reader import Decoder
    """,
        encoding="""
        def pack(text):return len(text).to_bytes(2,'big')+text.encode()
    """,
        reader="""
        class Decoder:
            def feed(self,data):
                return [data[2:].decode()]
            def finish(self):pass
    """,
    ),
    """
        from wire import pack,Decoder
        assert Decoder().feed(pack('a'))==['a']
    """,
    """
        from wire import pack,Decoder
        assert pack('𝄞')==bytes([0,4])+'𝄞'.encode()
        assert pack('A'*65535)[:2]==bytes([255,255])
        try:pack('ü'*32768)
        except ValueError:pass
        else:assert False
        d=Decoder()
        text=['','𝄞','bc','']
        raw=b''.join(map(pack,text))
        for i in range(len(raw)+1):
            assert d.feed(raw[:i])+d.feed(raw[i:])==text and d.finish() is None
        for raw in [bytes([0]),bytes([0,4,0])]:
            assert d.feed(raw)==[]
            try:d.finish()
            except EOFError:pass
            else:assert False
        try:d.feed(bytes([0,1,255,0,1,97]))
        except UnicodeDecodeError:pass
        else:assert False
        assert d.feed(pack('done'))==['done']
    """,
    dict(
        encoding="""
        def pack(text):
            data=text.encode()
            if len(data)>65535:raise ValueError
            return len(data).to_bytes(2,'big')+data
    """,
        reader="""
        class Decoder:
            def __init__(self):self.buf=bytearray()
            def feed(self,data):
                self.buf.extend(data)
                out=[]
                while len(self.buf)>=2:
                    n=int.from_bytes(self.buf[:2],'big')+2
                    if n>len(self.buf):break
                    try:out.append(self.buf[2:n].decode())
                    except UnicodeDecodeError:
                        self.buf.clear()
                        raise
                    del self.buf[:n]
                return out
            def finish(self):
                if self.buf:
                    self.buf.clear()
                    raise EOFError
    """,
    ),
)

add(
    "catalog-rename",
    "integration",
    "Implement Catalog.rename(mapping) for simultaneous renames of string ids including swaps and chains, preserving item order, values and duplicates in link lists. Each item is a dict with id, links (list of ids), and optional unrelated JSON metadata. Rewrite ids and all links exactly once, never change metadata. Require known source ids (KeyError), nonempty string target ids and no duplicate final ids (ValueError). Invalid calls must leave catalog and lookup unchanged. Constructor must not alias caller data. Keep find and items consistent, with find returning the actual item or raising KeyError.",
    dict(
        catalog="""
        from indexer import index
        class Catalog:
            def __init__(self,items):
                self.items=list(items)
                self.by_id=index(self.items)
            def find(self,key):
                return self.by_id[key]
            def rename(self,mapping):
                for a,b in mapping.items():self.find(a)['id']=b
    """,
        indexer="""
        def index(items):
            return {row['id']:row for row in items}
    """,
    ),
    """
        from catalog import Catalog
        assert Catalog([{'id':'x','links':[]}]).find('x')['id']=='x'
    """,
    """
        from catalog import Catalog
        from copy import deepcopy
        rows=[{'id':'a','links':['a','b','b'],'meta':['a']},{'id':'b','links':['c']},{'id':'c','links':[]}]
        orig=deepcopy(rows)
        c=Catalog(rows)
        c.rename({'a':'b','b':'a'})
        assert c.find('b') is c.items[0] and c.find('b')['links']==['b','a','a']
        assert c.items[0]['meta']==['a'] and rows==orig
        c.rename({'b':'a','a':'z'})
        assert [x['id'] for x in c.items]==['a','z','c']
        assert c.find('a')['links']==['a','z','z']
        c.find('a')['meta'].append(4)
        assert rows==orig
        before=deepcopy(c.items)
        for mapping,error in [({'z':'x','q':'z'},KeyError),({'a':'c'},ValueError),({'z':'k','c':'k'},ValueError),({'z':''},ValueError),({'z':42},ValueError)]:
            try:c.rename(mapping)
            except error:pass
            else:assert False
            assert c.items==before and all(c.find(x['id']) is x for x in c.items)
    """,
    dict(
        catalog="""
        from indexer import index
        from copy import deepcopy
        class Catalog:
            def __init__(self,items):
                self.items=deepcopy(list(items))
                self.by_id=index(self.items)
            def find(self,key):
                return self.by_id[key]
            def rename(self,mapping):
                for key in mapping:self.find(key)
                def change(k):return mapping.get(k,k)
                ids=list(map(change,self.by_id))
                if any(not isinstance(x,str) or not x for x in ids) or len(set(ids))!=len(ids):raise ValueError
                for item in self.items:
                    item['id']=change(item['id'])
                    item['links']=list(map(change,item['links']))
                self.by_id=index(self.items)
    """
    ),
)

add(
    "rollup-zones",
    "integration",
    "Repair the daily usage report across dates.py and usage.py. daily(rows,zone) consumes (timestamp, cumulative_count) pairs in arbitrary order, timestamps are ISO-8601 with explicit offset or Z. Reject naive timestamps and negative counts with ValueError. Deduplicate equal instants (last input wins), then process by instant. First sample is a baseline. Each later sample adds the nonnegative difference, or its full value on a counter reset, to the LOCAL date of that later sample in the given IANA timezone. Include zero increments and return a date-sorted dict with YYYY-MM-DD keys. Keep local_day(timestamp,zone) consistent.",
    dict(
        dates="""
        def local_day(timestamp,zone):return timestamp[:10]
    """,
        usage="""
        from dates import local_day
        def daily(rows,zone):
            result={}
            for t,n in rows:result[local_day(t,zone)]=n
            return result
    """,
    ),
    """
        from usage import daily
        assert daily([], 'UTC')=={}
    """,
    """
        from usage import daily
        from dates import local_day
        assert local_day('2024-06-01T22:30:00Z','Europe/Madrid')=='2024-06-02'
        assert local_day('2024-01-01T22:30:00Z','Europe/Madrid')=='2024-01-01'
        rows=[('2024-10-27T02:05:00+01:00',2),('2024-10-26T21:59:00Z',18),('2024-10-27T02:45:00+02:00',22),('2024-10-27T00:45:00Z',23),('2024-10-27T23:01:00Z',2)]
        got=daily(iter(rows),'Europe/Madrid')
        assert list(got.items())==[('2024-10-27',7),('2024-10-28',0)]
        for t,n in [('2024-02-02T03:00:00',2),('2024-02-02T03:00:00Z',-1)]:
            try:daily([(t,n)],'UTC')
            except ValueError:pass
            else:assert False
    """,
    dict(
        dates="""
        from datetime import datetime,timezone
        from zoneinfo import ZoneInfo
        def instant(t):
            d=datetime.fromisoformat(t)
            if d.tzinfo is None:raise ValueError
            return d.astimezone(timezone.utc)
        def local_day(timestamp,zone):
            return instant(timestamp).astimezone(ZoneInfo(zone)).date().isoformat()
    """,
        usage="""
        from dates import local_day,instant
        def daily(rows,zone):
            result={}
            counts={}
            for t,n in rows:
                if n<0:raise ValueError
                counts[instant(t)]=n
            prev=None
            for t,n in sorted(counts.items()):
                if prev is not None:
                    k=local_day(t.isoformat(),zone)
                    result[k]=result.get(k,0)+(n-prev if n>=prev else n)
                prev=n
            return dict(sorted(result.items()))
    """,
    ),
)
