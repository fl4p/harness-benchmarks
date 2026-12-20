"""Post-review counterexamples. These run on the historical references only."""

from textwrap import dedent

import adapted_holdout
import history_fixtures as h


CAP = """
from datasheet_chart_digitizer.axis_title_identity import capacitance_titles_confirmed as confirmed

def test_review_positive():
    assert confirmed("VDS (V)", "C (pF)")[0]

def test_review_standard_inverse():
    assert not confirmed("VDS (V)", "1/C^2 (1/pF^2)")[0]

def test_review_negative_exponent():
    assert not confirmed("VDS (V)", "C^-2 (pF^-2)")[0]

def test_review_gate_condition():
    assert not confirmed("VG (V), VDS = 25 V", "Ciss (pF)")[0]
"""

FRAME = """
import numpy as np
from datasheet_chart_digitizer.gate_charge_plot_box import bind_plot_box_to_rules as bind

def grid():
    g = np.full((300, 300), 255, dtype=np.uint8)
    for i in range(100, 201, 25):
        g[i, 100:201] = 0
        g[100:201, i] = 0
    return g

def ticks(*coordinates):
    return [(v, v+0.5) for v in coordinates]

def test_review_small_margin():
    t = ticks(100,125,150)
    assert bind(grid(), (90,90,210,210), x_ticks_px=t, y_ticks_px=t)[0] == (100,100,200,200)

def test_review_large_margin():
    t = ticks(100,125,150)
    assert bind(grid(), (20,20,280,280), x_ticks_px=t, y_ticks_px=t)[0] == (100,100,200,200)

def test_review_unseated_margin():
    t = ticks(150,175,200)
    assert bind(grid(), (88,100,200,200), y_ticks_px=t)[0] == (88,100,200,200)

def test_review_neighbour():
    g = grid()
    # A full blank row on 201, followed by another regular grid.
    for i in range(202, 278, 25):
        g[i, 100:201] = 0
    for i in range(100, 201, 25):
        g[202:278, i] = 0
    t = ticks(100,125,150,175)
    assert bind(g, (100,100,200,252), y_ticks_px=t)[0] == (100,100,200,200)

def test_review_clipped_tick():
    t = ticks(100,125,150,175,200)
    assert bind(grid(), (100,102,200,200), y_ticks_px=t)[0][1] <= 100.5
"""


def replay():
    for task, source in [("cap-rise", CAP), ("frame-edges", FRAME)]:
        rev = next(rev for key, rev, _ in adapted_holdout.CASES if key == task)
        names = [
            s[4 : s.index("(")]
            for s in source.splitlines()
            if s.startswith("def test_review_")
        ]
        tests = {"tests/test_review_probes.py": dedent(source).encode()}
        for name, _, result, details in h.execute(h.snapshot(rev), (tests, names)):
            print(task, name.split("::")[-1], result)
            if details:
                print(details[-220:])


if __name__ == "__main__":
    replay()
