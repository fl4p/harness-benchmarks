"""Reproduce the additional served-knot rounding finding on the historical correction."""

from pathlib import Path
import subprocess
import tempfile

import patch_cases
from paired_export import check

# Independent closed-form antiderivative on each interval of the published curve.
REPLAY = """
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path("src").resolve()))
from datasheet_chart_digitizer import output_charge
assert Path(output_charge.__file__).resolve().is_relative_to(Path("src").resolve())
evaluate_trace=output_charge.evaluate_trace
for amp in [2200,2260,2300]:
    v=np.arange(1001)*0.1
    q=np.round(1000.4*v+amp*(v>=22.5),1)
    r=evaluate_trace(v,q,dict(vint_v=100,qoss_pc=float(q[-1])),50,0.1)
    x,y=np.array(r["coss_eff_curve"]).T
    # Integrate exported linear capacitances exactly between consecutive knots.
    q0=np.r_[0,np.cumsum(np.diff(x)*(y[:-1]+y[1:])/2)]
    i=np.clip(np.searchsorted(x,v,side="right")-1,0,len(x)-2)
    dv=v-x[i]
    got=q0[i]+dv*(y[i]+dv/2*np.diff(y)[i]/np.diff(x)[i])
    ratio=abs(got-q)/(0.05*abs(q)+0.01*q.max())
    j=ratio.argmax()
    internal=r["coss_eff_consumed_integrals"]["q"]["worst_over_tol"]
    print(amp,r["status"],internal,v[j],got[j],q[j],ratio[j])
    assert np.isfinite(ratio).all() and np.isfinite(internal) and internal>0
    assert (r["status"],internal<=1,ratio[j]<=1)=={
        2200:("pass",True,True),
        2260:("pass",True,False),
        2300:("rejected",False,False),
    }[amp]
"""


def main():
    (case,) = (c for c in patch_cases.PATCHES if c.name == "integrals")
    check(case.after == "f850e20", "wrong revision")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "candidate"
        patch_cases.build(case, True, work)
        subprocess.run(
            [patch_cases.REPO / ".venv/bin/python", "-I", "-B", "-c", REPLAY],
            cwd=work,
            check=True,
            timeout=30,
        )


if __name__ == "__main__":
    main()
