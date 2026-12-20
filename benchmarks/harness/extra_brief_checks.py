"""Secondary, post-launch holdouts where the primary holdout is a public-test variant."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile

from brief_audit import classify, cases, tree, r, run
from revision_followup_audit import check_in

CHECKS = {
    "rise": b"""
from datasheet_chart_digitizer import mosfet_capacitance as mc

def test_all_offenders_but_not_equality():
    traces = {n: dict(points=160, x_span_fraction=.88, y_range_px=70,
                      value_rise_fraction=v)
              for n, v in [('Ciss',.05),('Coss',.052),('Crss',.083)]}
    traces['checks']=dict(common_samples=160,ciss_coss_rank_swap_count=0,
                          crss_bottom_fraction=1.0,ciss_flatter_than_coss=True)
    out=mc.trace_validation_summary(traces,'raster')
    assert set(out['reasons']) == {'Coss_rises_with_vds_unphysical','Crss_rises_with_vds_unphysical'}
    for n in ('Coss','Crss'):
        traces[n]['value_rise_fraction']=0.05
    assert mc.trace_validation_summary(traces,'raster')['status']=='pass'
""",
    "right": b"""
import numpy as np
from datasheet_chart_digitizer.capacitance_plot_box import find_capacitance_plot_box
from datasheet_chart_digitizer.capacitance_traces import find_plot_box

def test_one_missing_edge():
    for missing in (None, 60, 390):
        grid = np.full((460,800),255,dtype=np.uint8)
        for x in range(90,691,100):
            grid[59:392,x-1:x+2]=0
        for y in range(60,391,55):
            grid[y-1:y+2,89:(692 if y==missing else 752)]=0
        initial=find_plot_box(grid)
        assert abs(initial.x1-690) <= 2
        recovered=find_capacitance_plot_box(grid)
        if missing is None:
            assert abs(recovered.x1-750)<=2
        else:
            assert recovered==initial
""",
}


def check(base, key):
    f = cases.fixture("dsdig", key)

    def grade(files):
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            return check_in(
                base,
                Path(tmp) / "work",
                {**files, cases.HIDDEN: CHECKS[key]},
                cases.HIDDEN,
            )

    before, reference = grade(f.starter), grade(f.reference)
    if not before.failure or reference.failure or before.suite != reference.suite:
        raise ValueError((key, before, reference))
    rows = []
    for rnd in range(1, 4):
        for arm in run.ARMS:
            out = base / "dsdig" / key / str(rnd) / arm
            raw = tree(out / "submission")
            digest = r.h.fingerprint(raw)
            if digest != r.load(out / "finished")["submission"]:
                raise ValueError("Submission changed")
            source, _ = classify(f, raw)
            result = grade(source)
            if result.suite != before.suite:
                raise ValueError("Collection changed")
            rows.append(
                dict(
                    task=key,
                    round=rnd,
                    arm=arm,
                    submission=digest,
                    passed=int(not result.failure),
                )
            )
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    with ThreadPoolExecutor(2) as pool:
        rows = sum(pool.map(lambda key: check(args.base.resolve(), key), CHECKS), [])
    r.save(args.out, dict(script=r.h.digest(Path(__file__).read_bytes()), rows=rows))
    print([(x["task"], x["arm"], x["round"], x["passed"]) for x in rows])
