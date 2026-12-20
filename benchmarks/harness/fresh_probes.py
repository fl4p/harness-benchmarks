"""Private, deterministic unit probes for the historical Python and TS modules."""

import io
from pathlib import Path
import tarfile
import tempfile

from fresh_cases import git, PASEO, run_probe
from paired_export import check

# Execute only the named top-level TS functions, using the exact text at each
# revision. The isolated file client represents an existing absolute directory.
TS = {
    "forms": (
        [],
        """
const qs = parseQuestionFormQuestions({questions: ["A?", "B?"].map(question => ({
 question, header:"Check",options:[{label:"Yes"},{label:"No"}],multiSelect:false
}))});
console.log(JSON.stringify(buildQuestionFormAnswers(qs,{0:new Set([0]),1:new Set([1])},{})));
""",
        ['{"Check":"No"}', '{"Check":"No","A?":"Yes","B?":"No"}'],
    ),
    "gitlab": (
        ["extractMergeRequestUrl"],
        """
console.log(extractMergeRequestUrl("Created http://gitlab.example.test/g/p/merge_requests/42"));
""",
        ["null", "http://gitlab.example.test/g/p/merge_requests/42"],
    ),
    "links": (
        ["isOutsideWorkspacePath", "resolveInlinePathOpen"],
        """
const isAbsolutePath = p => p.startsWith("/");
const resolveFilePreviewReadTarget = ({path}) => ({cwd:"/tmp",path:path.slice(5)});
const client = {async listDirectory(root, path) {
 if (root!=="/tmp" || path!=="reports") throw Error("not found");
 return [];
}};
console.log((await resolveInlinePathOpen({directory:"",file:"/tmp/reports",workspaceRoot:"/repo",client})).kind);
""",
        ["file", "outsideDirectory"],
    ),
    "math": (
        [
            "findUnescapedPercent",
            "stripQuotePrefixFromBody",
            "normalizeDisplayMathBody",
        ],
        r"""
const LINE_BREAK_RE = /[\r\n]/;
const stripBlockquotesAt = (_,offset) => ({offset,quoteDepth:0});
console.log(normalizeDisplayMathBody("a\n=\nb",0));
""",
        ["a\n=\nb", "a = b"],
    ),
}

PY = {
    "chains": (
        """
from datasheet_chart_digitizer.rdson_gate_voltage_traces import _chain
print(len(_chain([[(1,12),(7,0)],[(1,18),(7.3,0)]])))
""",
        ["1", "2"],
    ),
    "units": (
        """
from datasheet_chart_digitizer import rdson_spec_table as m
import inspect
def convert(unit):
    line=N(text='ID=25'+unit,bbox=(0,0,20,20),conditions=[('VGS',5,'V'),('ID',25,unit)])
    if 'spec' in inspect.signature(m._row).parameters:
        row=m._row(1,dict(condition=line,value_line=line,values={},unit=None,pairing='same_baseline',unparsed={}),[])
    else:
        m._row_unit=lambda *a:None
        row=m._row(1,line,line,{},[],None,'same_baseline')
    return row.id_a
print(convert('mA'),convert('A'))
""",
        ["25 25", "0.025 25.0"],
    ),
    "ticks": (
        """
from datasheet_chart_digitizer import rdson_gate_voltage_axes as m
plot=m.PlotBox(10,10,1014,510)
m._full_span_grid_lines=lambda *a:([],[])
m._seat_on_outer_tick_rules=lambda p,*a:p
m._snap_axis_to_grid=lambda a,*args,**kwargs:a
m._anchor_linear_axis_to_plot_frame=lambda a,*args:a
for offset in (0,25):
 label=N(text="10",cx=1022.5+offset,cy=530,x0=1009+offset,x1=1036+offset)
 m._axis_or_robust=lambda l,p,axis,d:N(ticks=[N(text="10",pixel=label.cx)] if axis=='x' else [],residual_px=0)
 try:
  m._calibrate(N(shape=(550,1080)), plot, [label], "vector", N(scale_x=1))
 except RuntimeError as err:
  if str(err)!="x axis: consumed tick '10' lies outside the plot frame": raise
  print("outside")
 else: print("ok")
""",
        ["outside\noutside", "ok\noutside"],
    ),
}


def verify(name, c, head, fixed, source):
    with tempfile.TemporaryDirectory() as tmp:
        if c.repo == PASEO:
            names, probe, expected = TS[name]
            text = source.decode()
            parts = []
            for fn in names:
                start = text.index("function " + fn + "(")
                if fn == "resolveInlinePathOpen":
                    start = text.rindex("async ", 0, start)
                parts.append(text[start : text.index("\n}", start) + 2])
            (Path(tmp) / "subject.mts").write_text(
                ("\n".join(parts) if names else text) + "\n" + probe
            )
            cmd = [
                "node",
                "--preserve-symlinks",
                "--preserve-symlinks-main",
                "--experimental-strip-types",
                "subject.mts",
            ]
        else:
            probe, expected = PY[name]
            with tarfile.open(
                fileobj=io.BytesIO(git(c, "archive", head, "src"))
            ) as tar:
                tar.extractall(tmp, filter="data")
            cmd = [
                c.repo / ".venv/bin/python",
                "-I",
                "-B",
                "-c",
                "import sys; sys.path.insert(0,'src'); from types import SimpleNamespace as N\n"
                + probe,
            ]
        proc = run_probe(cmd, tmp, python=c.repo != PASEO)
        check(proc.returncode == 0, f"{name} {head} {proc.stderr[-500:]}")
        result = proc.stdout.strip()
        check(result == expected[fixed], f"{name} {head} unexpected {result!r}")
