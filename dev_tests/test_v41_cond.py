"""
Developer test (not shipped): PeterPiper 4.1 graph builder conditions as rows of
dropdowns (gui/graphbuilder.py CondRow) - no more typing a condition. Synthetic data
only (4 channels: Cy5, mCherry, GFP, DAPI; 60 cells x 121 timepoints x 3 compartments);
no lab movie is opened.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
        PETERPIPER_HOME=_out/home_v41c python dev_tests/test_v41_cond.py

A) engine: every operator (> >= < <= between, not between, top N %, bottom N %) keeps
   exactly the cells a direct numpy filter keeps; rows act in order (top N % of the cells
   the rows above kept, all runs together); counts per row / included / total; the
   data range per row; condition / run is / is not; pool_values.
B) sentence <-> spec: 'in the top 10%', 'top 10% of ...', 'bottom 5 %', 'condition is
   not HeLa'; spec -> sentence -> spec for many random conditions.
C) recipes: favourites / recent with the new conditions reload; older saved filters
   (4.0 recipes: no op for 'condition = ...', a full-trace quantity) still load.
D) widget, one run: every dropdown of a condition row pre-filled from the data (the Y
   row's compartments / channels / measures / times, the operators); '+ condition' adds
   a row with a starting value from the data (the median) and its range; counts on every
   row and in total; each operator set in the row filters as numpy does; the plot
   follows ~150 ms after a change (debounced); remove a row (x); the 'included cells
   only' row (x = all cells); sentence -> rows and rows -> sentence; more than 4 rows
   fold into 'N more rules' (4.2 wording); a narrow builder puts the operator part under the
   dropdowns (no overflow).
E) several runs (Compare): 'condition (cell line)' / 'run' in the first dropdown, the
   value dropdown lists the loaded runs' conditions / names; is / is not; the
   CompareWindow's builder offers them too.
F) screenshots at 1366 x 768 (Compare, 3 condition rows) and of the narrow analysis-
   window panel, dark and light theme; no scroll bars in the builder; the plot keeps
   most of the height.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v41_cond"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, str(REPO / "app"))

import numpy as np                                                    # noqa: E402

from peterpiper import compare as C                                   # noqa: E402
from peterpiper import graphbuilder as G                              # noqa: E402
from peterpiper import graphparse as P                                # noqa: E402
from peterpiper.measure import Measurements                           # noqa: E402

N_OK = [0]
FAILS = []


def ok(name, cond, extra=""):
    if cond:
        N_OK[0] += 1
    else:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ("" if isinstance(extra, str) and extra == ""
                                                  else f"  [{extra}]"), flush=True)


CH = ["Cy5", "mCherry", "GFP", "DAPI"]
T, N = 121, 60
COMPS3 = ("nucleus", "cytoplasm", "cell")
Q = G.Quantity


def synth_meas(seed=1, n=N, t=T):
    rng = np.random.default_rng(seed)
    tt = np.arange(t, dtype=float)
    resp = 1 + 0.5 * (1 - np.exp(-np.clip(tt - 10, 0, None) / 15.0))
    level = rng.uniform(300, 2500, (4, n))
    meas = {}
    for ci, comp in enumerate(COMPS3):
        bg = np.full((t, 4), 100.0) + rng.normal(0, 1, (t, 4))
        sig = level[None] * np.where(np.arange(4) == 0, resp[:, None], 1.0)[:, :, None]
        mean = bg[:, :, None] + sig * (1 - 0.3 * ci) + rng.normal(0, 4, (t, 4, n))
        area = np.full((t, n), 300.0 + 150 * ci) + rng.normal(0, 3, (t, n))
        meas[comp] = Measurements(mean=mean, background=bg, area_px=area,
                                  n_saturated=np.zeros((t, 4, n), int), quality=np.ones((t, n)),
                                  channels=list(CH), background_sd=np.full((t, 4), 8.0))
    return meas


def synth_run(name="U2OS dish1", seed=1, baseline=11, excl=(0, 1), group="") -> G.RunData:
    meas = synth_meas(seed)
    n = next(iter(meas.values())).n_cells
    live = {c: np.ones(n, bool) for c in meas}
    inc = {c: np.ones(n, bool) for c in meas}
    for c in inc:
        inc[c][list(excl)] = False
    return G.RunData(name=name, meas=meas, included=inc, live=live, baseline=baseline,
                     seconds_per_frame=30.0, um_per_px=0.5, condition=G._condition(name),
                     key=f"key:{name}", group=group)


def as_compare_run(rd: G.RunData, path: str) -> C.Run:
    return C.Run(path=path, label=rd.name, nd2=rd.name + ".nd2", baseline=rd.baseline,
                 seconds_per_frame=rd.seconds_per_frame, n_timepoints=rd.n_t,
                 channels=list(CH), meas=rd.meas,
                 included={c: [int(k) for k in np.flatnonzero(rd.included[c])]
                           for c in rd.meas}, um_per_px=rd.um_per_px)


DQ = Q("nucleus", "DAPI", "total", "at", 0.0)        # summed nuclear DAPI at T=0
GQ = Q("nucleus", "GFP", "mean", "max")              # nuclear GFP max over the movie
SP = G.GraphSpec(y=Q("nucleus", "Cy5", "ff0"))       # F/F0 nuclear Cy5 vs time


def direct(run: G.RunData, q: G.Quantity) -> np.ndarray:
    """q per cell straight from the Measurements (numpy only, no graphbuilder)."""
    M = run.meas[q.comp]
    c = M.channels.index(q.chan)
    bgs = M.mean[:, c, :] - M.background[:, c][:, None]
    if q.measure == "total":
        tr = bgs * M.area_px
    elif q.measure == "mean":
        tr = bgs
    else:
        raise ValueError(q.measure)
    if q.time == "at":
        return tr[run.baseline - 1 + int(q.t1)]
    if q.time == "max":
        return np.nanmax(tr, axis=0)
    raise ValueError(q.time)


def numpy_keep(v, op, a, b=0.0):
    lo, hi = min(a, b), max(a, b)
    return {">": v > a, ">=": v >= a, "<": v < a, "<=": v <= a,
            "between": (v >= lo) & (v <= hi), "outside": (v < lo) | (v > hi)}[op]


def numpy_pct(v, op, pct):
    """Keep the top / bottom pct % of v: k = ceil(n pct / 100) by sorting."""
    k = int(np.ceil(len(v) * pct / 100.0 - 1e-9))
    order = np.argsort(-v if op == "top" else v, kind="stable")
    thr = v[order[k - 1]]
    return v >= thr if op == "top" else v <= thr


# ---------------------------------------------------------------- A
def part_a():
    run = synth_run()
    inc = run.included["nucleus"]
    dv = direct(run, DQ)
    ok("A the direct numpy value = graphbuilder's (summed nuclear DAPI at T=0)",
       np.allclose(G.values(run, DQ), dv))
    med = float(np.median(dv[inc]))
    p25, p75 = np.percentile(dv[inc], [25, 75])
    for op, a, b in ((">", med, 0), (">=", med, 0), ("<", med, 0), ("<=", med, 0),
                     ("between", p25, p75), ("outside", p25, p75), ("between", p75, p25)):
        r = G.compute([run], replace(SP, filters=(G.Filter(q=DQ, op=op, a=a, b=b),)))
        want = set(np.flatnonzero(inc & numpy_keep(dv, op, a, b)).tolist())
        got = {c.k for c in r.cells}
        ok(f"A '{op}' keeps exactly the numpy cells ({len(want)})",
           got == want and r.counts.rows == [(len(want), int(inc.sum()))] and
           r.n_cells == len(want), (len(got), r.counts.rows))
    vin = dv[inc]
    for op, pct in (("top", 10), ("bottom", 25), ("top", 50), ("top", 100), ("bottom", 1)):
        r = G.compute([run], replace(SP, filters=(G.Filter(q=DQ, op=op, a=pct),)))
        keep = numpy_pct(vin, op, pct)
        want = set(np.flatnonzero(inc)[keep].tolist())
        ok(f"A '{op} {pct} %' keeps the numpy cells ({len(want)} of {inc.sum()})",
           {c.k for c in r.cells} == want and len(want) == int(np.ceil(inc.sum() * pct / 100 - 1e-9)),
           (r.n_cells, len(want)))
    # rows act in order: top 10 % of the cells kept by '> median'
    fl = (G.Filter(q=DQ, op=">", a=med), G.Filter(q=GQ, op="top", a=10))
    r = G.compute([run], replace(SP, filters=fl))
    gv = direct(run, GQ)
    m1 = inc & (dv > med)
    sub = np.flatnonzero(m1)
    want = set(sub[numpy_pct(gv[m1], "top", 10)].tolist())
    ok("A rows in order: 'top 10 %' takes the cells the row above kept",
       {c.k for c in r.cells} == want and r.counts.rows[1] == (len(want), int(m1.sum())),
       (r.counts.rows, len(want)))
    c = r.counts
    ok("A counts: all, included, per row, total",
       (c.n_all, c.n_included, c.n_final) == (60, 58, len(want)) and
       c.rows[0] == (int(m1.sum()), 58), c)
    ok("A each row's data range = min..max of the cells that reach it",
       np.allclose(c.ranges[0], (dv[inc].min(), dv[inc].max())) and
       np.allclose(c.ranges[1], (gv[m1].min(), gv[m1].max())), c.ranges)
    r = G.compute([run], replace(SP, included_only=False,
                                 filters=(G.Filter(q=DQ, op="bottom", a=10),)))
    ok("A all cells (also excluded): 'bottom 10 %' of all 60",
       r.counts.n_included == 60 and r.n_cells == 6, r.counts)
    off = G.compute([run], replace(SP, filters=(G.Filter(q=DQ, op=">", a=1e20, on=False),)))
    ok("A a switched-off condition keeps every cell (count = of)",
       off.n_cells == 58 and off.counts.rows == [(58, 58)])
    # several runs: pooled percent, condition / run is (not)
    runs = [synth_run("U2OS dish1", 1), synth_run("U2OS dish2", 2), synth_run("HeLa dish1", 3)]
    r = G.compute(runs, replace(SP, filters=(G.Filter(q=DQ, op="top", a=20),)))
    allv = np.concatenate([direct(x, DQ)[x.included["nucleus"]] for x in runs])
    thr = np.sort(allv)[::-1][int(np.ceil(len(allv) * 0.2)) - 1]
    want = sum(int((direct(x, DQ)[x.included["nucleus"]] >= thr).sum()) for x in runs)
    ok("A several runs: 'top 20 %' over all runs together", r.n_cells == want == 35,
       (r.n_cells, want))
    for f, n_runs in ((G.Filter(kind="condition", op="=", text="u2os"), 2),
                      (G.Filter(kind="condition", op="!=", text="U2OS"), 1),
                      (G.Filter(kind="run", op="!=", text="U2OS dish2"), 2),
                      (G.Filter(kind="condition", text="HeLa"), 1)):    # 4.0 recipes: op '>'
        r = G.compute(runs, replace(SP, split="run", filters=(f,)))
        ok(f"A {f.kind} {'is not' if f.op == '!=' else '='} {f.text}: {n_runs} run(s)",
           len(r.groups) == n_runs and r.n_cells == 58 * n_runs and
           r.counts.rows == [(58 * n_runs, 174)], (len(r.groups), r.counts.rows))
    v = G.pool_values(runs, SP, DQ)
    ok("A pool_values: the included cells' values, all runs", np.allclose(np.sort(v),
                                                                           np.sort(allv)))
    v1 = G.pool_values([runs[0]], replace(SP, filters=(G.Filter(q=DQ, op=">", a=med),)), GQ, 1)
    ok("A pool_values after row 1 = the cells row 1 kept",
       np.allclose(np.sort(v1), np.sort(gv[m1])))
    ok("A percent_cut: ties keep a few more, nothing to keep = NaN",
       G.percent_cut(np.array([1, 2, 2, 2, 3.0]), "top", 40) == 2.0 and
       np.isnan(G.percent_cut(np.zeros(0), "top", 10)))


# ---------------------------------------------------------------- B
def part_b():
    chans = CH

    def pf(text):
        return P.parse(text, chans).spec
    s = pf("F/F0 GFP vs time where nuclear GFP at T=0 in the top 10%")
    ok("B 'X in the top 10%'", s is not None and s.filters[0].op == "top" and
       s.filters[0].a == 10 and s.filters[0].q == Q("nucleus", "GFP", "mean", "at", 0.0),
       s and s.filters)
    s = pf("F/F0 GFP vs time where top 10% of summed nuclear DAPI at T=0")
    ok("B 'top 10% of X'", s is not None and s.filters[0].op == "top" and s.filters[0].q == DQ,
       s and s.filters)
    s = pf("F/F0 GFP vs time where nuclear GFP max in the bottom 5 %")
    ok("B 'bottom 5 %'", s is not None and s.filters[0].op == "bottom" and s.filters[0].a == 5)
    s = pf("F/F0 GFP vs time, per run where condition is not HeLa and run = U2OS dish1")
    ok("B 'condition is not HeLa' and 'run = U2OS dish1'",
       s is not None and (s.filters[0].kind, s.filters[0].op, s.filters[0].text) ==
       ("condition", "!=", "HeLa") and (s.filters[1].kind, s.filters[1].op) == ("run", "="),
       s and s.filters)
    s = pf("F/F0 GFP vs time where nuclear DAPI summed at T=0 > 2e5")
    ok("B the user's sentence: 'where nuclear DAPI summed at T=0 > 2e5'",
       s is not None and s.filters[0] == G.Filter(q=DQ, op=">", a=2e5))
    rng = np.random.default_rng(4)
    bad = []
    for i in range(150):
        op = str(rng.choice(list(G.VALUE_OPS) + ["=", "!="]))
        if op in ("=", "!="):
            f = G.Filter(kind=str(rng.choice(["condition", "run"])), op=op, text="U2OS dish1")
        else:
            q = Q(str(rng.choice(COMPS3)), str(rng.choice(CH)),
                  str(rng.choice(["mean", "total", "ff0", "xbg", "raw"])),
                  str(rng.choice(["at", "max", "mean", "end"])),
                  None, None, "tp")
            if q.time == "at":
                q = replace(q, t1=float(rng.integers(0, 30)))
            if q.time == "mean" or (q.time == "max" and rng.random() < 0.5):   # 'mean' alone = the measure
                q = replace(q, t1=0.0, t2=float(rng.integers(5, 40)))
            a = float(f"{rng.uniform(-5, 7) * 10 ** rng.integers(0, 6):.4g}")
            b = float(f"{rng.uniform(0, 9) * 10 ** rng.integers(0, 6):.4g}")
            if op in ("top", "bottom"):
                a = float(rng.choice([1, 5, 10, 12.5, 50, 100]))
            f = G.Filter(q=q, op=op, a=a, b=b if op in ("between", "outside") else 0.0)
        sp = replace(SP, filters=(f, G.Filter(q=DQ, op=">", a=123456.7)))
        back = P.parse(P.sentence(sp), chans).spec
        if back is None or back.filters != sp.filters:
            bad.append((P.sentence(sp), back.filters if back else None))
    ok("B spec -> sentence -> spec for 150 random conditions (every operator)", not bad,
       bad[:2])


# ---------------------------------------------------------------- C
def part_c():
    fl = (G.Filter(q=DQ, op="top", a=10), G.Filter(kind="condition", op="!=", text="HeLa"),
          G.Filter(q=GQ, op="between", a=500, b=1500))
    sp = replace(SP, filters=fl, included_only=False)
    G.save_favourite("cond test", P.sentence(sp), sp)
    G.add_recent(P.sentence(sp), sp)
    d = G.load_recipes()
    fav = next(r for r in d["favourites"] if r.get("name") == "cond test")
    back = G.GraphSpec.from_dict(fav["spec"])
    ok("C a favourite with top % / is not / between conditions reloads the same",
       back == sp and G.GraphSpec.from_dict(d["recent"][0]["spec"]) == sp)
    old = {"y": SP.y.to_dict(), "filters": [
        {"kind": "condition", "q": None, "a": 0, "b": 0, "text": "U2OS"},
        {"kind": "value", "q": Q("nucleus", "DAPI", "total").to_dict(), "op": ">", "a": 2e5},
        {"kind": "value", "q": DQ.to_dict(), "op": "outside", "a": 1, "b": 5, "on": False}]}
    o = G.GraphSpec.from_dict(old)
    ok("C a 4.0 recipe's filters load (condition without op = 'is', a full trace, off)",
       o is not None and len(o.filters) == 3 and o.filters[0].matches(synth_run("U2OS x")) and
       not o.filters[0].matches(synth_run("HeLa x")) and not o.filters[2].on)
    return sp, o


# ---------------------------------------------------------------- D
def part_d(app, fav_spec, old_spec):
    from PySide6.QtWidgets import QScrollBar, QWidget
    from peterpiper.gui.graphbuilder import COND_OPS, GraphBuilder

    def pump(n=4):
        for _ in range(n):
            app.processEvents()

    def settle(ms=220):
        t0 = time.perf_counter()
        while (time.perf_counter() - t0) * 1000 < ms:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()
    run = synth_run()
    inc = run.included["nucleus"]
    w = GraphBuilder()
    w.resize(1100, 720)
    w.show()
    w.set_runs([run])
    settle()
    ok("D starts with one row: 'included cells only' (keeps 58 of 60 cells)",
       len(w.cond_rows) == 1 and w.cond_rows[0].kind() == "included" and
       w.cond_rows[0].lbl_count.text() == "keeps 58 of 60 cells" and
       # 4.2 (changed on purpose): the total moved to the panel's status line
       w.lbl_info.text() == "58 cells from 1 movie" and
       "58 of 60 cells plotted" in w.lbl_info.toolTip(),
       (len(w.cond_rows), w.cond_rows[0].lbl_count.text() if w.cond_rows else ""))
    w.add_condition()
    pump()
    w.redraw()
    r = w.cond_rows[1]
    items = lambda c: [c.itemData(i) for i in range(c.count()) if c.itemData(i) is not None]  # noqa: E731
    ok("D '+ condition': the first dropdown = the Y row's compartments + 'included cells only'",
       items(r.q.cmb_comp) == items(w.row_y.cmb_comp) + ["@included"], items(r.q.cmb_comp))
    ok("D channel dropdowns = the run's channels (as the Y row)",
       items(r.q.cmb_a) == CH == items(w.row_y.cmb_a) and items(r.q.cmb_b) == CH)
    ok("D measure dropdown = the Y row's measures; time = the Y row's times (no 'trace')",
       items(r.q.cmb_m) == items(w.row_y.cmb_m) == list(G.MEASURES) and
       items(r.q.cmb_t) == [t for t in G.TIMES if t != "trace"] and
       items(r.q.cmb_u) == items(w.row_y.cmb_u))
    ok("D operator dropdown: > ≥ < ≤ between, not between, top N %, bottom N %",
       [r.cmb_op.itemText(i) for i in range(r.cmb_op.count())] ==
       [t for _k, t in COND_OPS], [r.cmb_op.itemText(i) for i in range(r.cmb_op.count())])
    gq0 = Q("nucleus", "Cy5", "mean", "at", 0.0)
    v0 = G.values(run, gq0)[inc]
    f = w.spec().filters[0]
    ok("D the new row starts from the data: Y's compartment / channel, at T=0, > the median",
       f.q == gq0 and f.op == ">" and abs(f.a - np.median(v0)) <= 0.01 * abs(np.median(v0)),
       (f, np.median(v0)))
    ok("D the row shows its count and the cells' range",
       r.lbl_count.text() == f"keeps {int((v0 > f.a).sum())} of 58 cells" and
       r.lbl_range.isVisible() and G.human(v0.min()) in r.lbl_range.text(),
       (r.lbl_count.text(), r.lbl_range.text()))
    ok("D the sentence gets the condition", " where intensity nuclear Cy5 at T=0 > " in w.ed.text(),
       w.ed.text())
    # every operator set in the row: the plot follows (debounced) and = numpy
    _set = lambda c, k: c.setCurrentIndex(c.findData(k))   # noqa: E731
    _set(r.q.cmb_a, "DAPI")
    _set(r.q.cmb_m, "total")
    settle()
    dv = direct(run, DQ)
    ok("D changing the channel / measure: a new starting value (median of summed DAPI)",
       w.spec().filters[0].q == DQ and abs(r.sp_a.value() - np.median(dv[inc])) <=
       0.01 * np.median(dv[inc]), (w.spec().filters[0], r.sp_a.value()))
    med = float(np.median(dv[inc]))
    p25, p75 = np.percentile(dv[inc], [25, 75])
    bad = []
    for op in (">", ">=", "<", "<=", "between", "outside", "top", "bottom"):
        _set(r.cmb_op, op)
        if op in ("top", "bottom"):
            r.sp_pct.setValue(15)
        elif op in ("between", "outside"):
            r.sp_a.setValue(round(p25))
            r.sp_b.setValue(round(p75))
        else:
            r.sp_a.setValue(round(med))
        t_change = time.perf_counter()
        pump(2)
        early = w.spec().filters[0].op == op and op != ">"
        settle()
        w.redraw()
        if op in ("top", "bottom"):
            want = int(numpy_pct(dv[inc], op, 15).sum())
        else:
            want = int((numpy_keep(dv, op, round(p25) if op in ("between", "outside")
                                   else round(med), round(p75))[inc]).sum())
        n = w.result().n_cells
        if n != want or early or r.lbl_count.text() != f"keeps {want} of 58 cells":
            bad.append((op, n, want, early, r.lbl_count.text()))
        del t_change
    ok("D each operator chosen in the row filters exactly as numpy (debounced ~150 ms)",
       not bad, bad)
    _set(r.cmb_op, "between")
    ok("D 'between' shows two numbers", r.sp_a.isVisible() and r.sp_b.isVisible() and
       r.lbl_and.isVisible() and not r.sp_pct.isVisible())
    _set(r.cmb_op, "top")
    ok("D 'top N %': one percent box, no number box", r.sp_pct.isVisible() and
       not r.sp_a.isVisible() and not r.sp_b.isVisible())
    settle()
    ok("D rows -> sentence: 'in the top 15%'", "in the top 15%" in w.ed.text(), w.ed.text())
    # typing a number in the box
    _set(r.cmb_op, ">")
    r.sp_a.lineEdit().selectAll()
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.keyClicks(r.sp_a, "200k")
    settle()
    ok("D the number box takes '200k' and shows numbers like people write them",
       w.spec().filters[0].a == 200000.0 and r.sp_a.text() == "200k", (r.sp_a.text(),
                                                                      w.spec().filters[0]))
    # sentence -> rows
    w.set_sentence("F/F0 GFP vs time where nuclear DAPI summed at T=0 > 2e5 and nuclear GFP "
                   "max in the top 25%")
    pump()
    w.redraw()
    rows = w.cond_rows
    ok("D sentence -> rows: included + 2 condition rows with the right dropdowns",
       len(rows) == 3 and rows[1].q.quantity() == DQ and rows[1].cmb_op.currentData() == ">" and
       rows[1].sp_a.value() == 2e5 and rows[2].q.cmb_t.currentData() == "max" and
       rows[2].cmb_op.currentData() == "top" and rows[2].sp_pct.value() == 25,
       [r.filter() for r in rows])
    m1 = inc & (dv > 2e5)
    gv = direct(run, GQ)
    want = int(numpy_pct(gv[m1], "top", 25).sum())
    ok("D counts follow the rows (numpy): included, '> 2e5', top 25 % of those",
       rows[0].lbl_count.text() == "keeps 58 of 60 cells" and
       rows[1].lbl_count.text() == f"keeps {int(m1.sum())} of 58 cells" and
       rows[2].lbl_count.text() == f"keeps {want} of {int(m1.sum())} cells" and
       w.lbl_info.text() == f"{want} cells from 1 movie" and
       f"{want} of 60 cells plotted" in w.lbl_info.toolTip(),
       [x.lbl_count.text() for x in rows] + [w.lbl_info.text()])
    before = w.spec()
    w.set_sentence(w.ed.text())
    ok("D rows -> sentence -> rows: the same graph", w.spec() == before)
    # remove a row with x, then the included row
    rows[1].btn_x.click()
    pump()
    w.redraw()
    ok("D x removes the row (and the condition from the sentence)",
       len(w.cond_rows) == 2 and len(w.spec().filters) == 1 and "2e5" not in w.ed.text()
       and "200000" not in w.ed.text(), w.ed.text())
    w.cond_rows[0].btn_x.click()
    pump()
    w.redraw()
    ok("D x on 'included cells only' = all cells (also excluded), as the old chip did",
       not w.spec().included_only and "all cells" in w.ed.text() and
       w.cond_rows[0].kind() == "value", w.ed.text())
    # a row switched to 'included cells only' brings it back
    r0 = w.cond_rows[0]
    _set(r0.q.cmb_comp, "@included")
    settle()
    ok("D choosing 'included cells only' in a row: included only again (one row)",
       w.spec().included_only and not w.spec().filters and len(w.cond_rows) == 1,
       [x.filter() for x in w.cond_rows])
    # folding: 6 conditions
    six = " and ".join(f"nuclear GFP at T={i} > {100 + i}" for i in range(6))
    w.set_sentence("F/F0 GFP vs time where " + six)
    pump()
    shown = [not x.isHidden() for x in w.cond_rows]
    k = sum(shown)
    bars = [s for s in w.findChildren(QScrollBar) if s.isVisible()]
    ok(f"D 7 rows: the first {k} shown (at most 4, within the height budget), the rest folded "
       f"into '{7 - k} more rules ▸' (4.2: rules); no scroll bar",
       len(shown) == 7 and 1 <= k <= 4 and shown == [True] * k + [False] * (7 - k) and
       w.btn_fold.isVisible() and w.btn_fold.text() == f"{7 - k} more rules ▸" and
       not bars and w.cond_scroll.height() <= 0.22 * w.height() + 40,
       (shown, w.btn_fold.text(), w.cond_scroll.height(), w.height()))
    w.btn_fold.click()
    pump()
    ok("D clicking it shows them all ('show fewer ▴'); the block scrolls inside, the plot "
       "keeps its room",
       not any(x.isHidden() for x in w.cond_rows) and w.btn_fold.text() == "show fewer ▴" and
       w.cond_scroll.height() <= 0.45 * w.height() + 40 and w.plot.height() >= 180,
       (w.cond_scroll.height(), w.plot.height()))
    w.btn_fold.click()
    pump()
    w.add_condition()
    pump()
    ok("D '+ condition' with folded rows opens them (the new row is seen)",
       len(w.cond_rows) == 8 and not w.cond_rows[-1].isHidden() and w._cond_open)
    w._toggle_fold()
    # recipes: the favourite with top % / is not / between opens into rows
    w.open_recipe({"spec": fav_spec.to_dict(), "sentence": P.sentence(fav_spec)})
    pump()
    ks = [x.kind() for x in w.cond_rows]
    ok("D a favourite with conditions opens into rows (not included: no included row)",
       ks == ["value", "condition", "value"] and w.cond_rows[0].cmb_op.currentData() == "top" and
       w.cond_rows[1].cmb_is.currentData() == "!=" and
       w.cond_rows[2].cmb_op.currentData() == "between", ks)
    w.set_spec(old_spec)
    pump()
    w.redraw()
    ok("D a 4.0 recipe's filters open into rows (full trace shown as 'at T=0'; off = 'off')",
       len(w.cond_rows) == 4 and w.cond_rows[2].q.cmb_t.currentData() == "at" and
       w.cond_rows[3].lbl_count.text() == "off" and not w.result().error,
       [(x.kind(), x.lbl_count.text()) for x in w.cond_rows])
    # narrow (the analysis window's graph panel at 1366 x 768 is ~630 px wide)
    w.set_sentence("F/F0 GFP vs time where nuclear DAPI summed at T=0 between 1e5 and 4e5 and "
                   "cytoplasmic mCherry mean over T=0..30 in the top 50%")
    w.resize(630, 640)
    pump(6)
    w.redraw()
    pump(4)
    one = w.cond_rows[0].q.cmb_comp.sizeHint().height()
    hs = [x.row_height(w.cond_scroll.width()) for x in w.cond_rows]
    ok("D narrow (630 px): the long rows wrap onto a second line; nothing wider than the panel",
       hs[0] <= one + 4 and all(h > one + 4 for h in hs[1:]) and
       max(x.minimumSizeHint().width() for x in w.cond_rows) <= 630 and
       all(x.geometry().right() <= w.cond_scroll.viewport().width()
           for r in w.cond_rows for x in r.box.children() if isinstance(x, QWidget) and
           x.isVisible()), (hs, one))
    w.resize(1350, 640)
    pump(6)
    hs = [x.row_height(w.cond_scroll.width()) for x in w.cond_rows]
    ok("D wide (1350 px): each condition on one line", all(h <= one + 4 for h in hs), hs)
    w.close()


# ---------------------------------------------------------------- E / F
def part_e_f(app):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox, QScrollBar
    from peterpiper.gui import theme as TH
    from peterpiper.gui import widgets as W
    from peterpiper.gui.comparewin import CompareWindow
    from peterpiper.gui.graphbuilder import GraphBuilder
    for _n in ("information", "warning", "critical"):
        setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    CompareWindow.ASK_UNKNOWN = False

    def pump(n=4):
        for _ in range(n):
            app.processEvents()

    def settle(ms=220):
        t0 = time.perf_counter()
        while (time.perf_counter() - t0) * 1000 < ms:
            app.processEvents()
            time.sleep(0.01)
        # 4.3: once more after the time is up - on a slow computer one long redraw
        # could use up the whole wait before the 150 ms timer of the rules was
        # looked at (seen on the Intel Mac test machine)
        app.processEvents()
        app.processEvents()
    _set = lambda c, k: c.setCurrentIndex(c.findData(k))   # noqa: E731
    rds = [synth_run("U2OS dish1", 1, group="A"), synth_run("U2OS dish2", 2, group="A"),
           synth_run("HeLa dish1", 3, group="B")]
    b = GraphBuilder(multi_run=True)
    b.resize(1000, 700)
    b.show()
    b.set_runs(rds)
    pump()
    b.add_condition()
    pump()
    r = b.cond_rows[-1]
    keys = [r.q.cmb_comp.itemData(i) for i in range(r.q.cmb_comp.count())]
    ok("E several runs: the first dropdown offers condition (cell line) / run / group",
       keys[-4:] == ["@included", "@condition", "@run", "@group"], keys)
    _set(r.q.cmb_comp, "@condition")
    pump()
    vals = [r.cmb_text.itemText(i) for i in range(r.cmb_text.count())]
    ok("E 'condition (cell line)': the value dropdown lists the runs' conditions",
       vals == ["HeLa", "U2OS"] and r.cmb_is.isVisible() and not r.cmb_op.isVisible(), vals)
    _set(r.cmb_text, "U2OS")
    settle()
    b.redraw()
    ok("E condition is U2OS: 2 runs, 116 cells; counts", b.result().n_runs == 2 and
       b.result().n_cells == 116 and r.lbl_count.text() == "keeps 116 of 174 cells",
       (b.result().n_runs, r.lbl_count.text()))
    _set(r.cmb_is, "!=")
    settle()
    b.redraw()
    ok("E condition is not U2OS: HeLa only", b.result().n_runs == 1 and
       "condition is not U2OS" in b.ed.text(), b.ed.text())
    _set(r.q.cmb_comp, "@run")
    pump()
    vals = [r.cmb_text.itemText(i) for i in range(r.cmb_text.count())]
    _set(r.cmb_text, "U2OS dish2")
    settle()
    b.redraw()
    ok("E 'run': the value dropdown lists the run names; run is not U2OS dish2 = 2 runs",
       vals == ["HeLa dish1", "U2OS dish1", "U2OS dish2"] and b.result().n_runs == 2, vals)
    b.close()
    one = GraphBuilder()
    one.set_runs([rds[0]])
    one.add_condition()
    keys1 = [one.cond_rows[-1].q.cmb_comp.itemData(i)
             for i in range(one.cond_rows[-1].q.cmb_comp.count())]
    ok("E one run (analysis window): no condition / run kinds", "@condition" not in keys1 and
       "@included" in keys1)
    one.close()
    # Compare + screenshots, dark and light
    runs = [as_compare_run(x, str(OUT / f"r{i}.npz")) for i, x in enumerate(rds)]
    shots = []
    for theme in ("midnight", "daylight"):
        try:
            TH.apply(app, theme, max(10.0, W.base_font_pt() + 1.0))
        except Exception:                                          # noqa: BLE001
            TH.apply(app, TH.DEFAULT, 11.0)
        cw = CompareWindow()
        for i, rr in enumerate(runs):
            cw._insert_row(rr.path, dict(nd2=rr.nd2, fingerprint=dict(quick=f"q{i}", size=100 + i)))
            cw._runs[rr.path] = rr
            cw._busy = True
            cw._use(rr.path).setCheckState(Qt.Checked)
            cw._busy = False
        cw._mark_duplicates()
        cw.setWindowState(Qt.WindowNoState)
        cw.resize(1366, 768)
        cw.show()
        cw.refresh()
        pump(6)
        bb = cw.builder
        bb.set_sentence("F/F0 nuclear GFP vs time, per run where summed nuclear DAPI at T=0 > "
                        "300k and condition = U2OS and nuclear GFP max in the top 50%")
        pump(4)
        bb.redraw()
        pump(4)
        rk = bb.cond_rows[2]
        vals = [rk.cmb_text.itemText(i) for i in range(rk.cmb_text.count())]
        ok(f"E/F {theme}: Compare's builder: rows from the sentence, condition dropdown "
           f"filled ({vals})", len(bb.cond_rows) == 4 and rk.kind() == "condition" and
           vals == ["HeLa", "U2OS"] and bb.result().n_runs == 2 and not bb.result().error,
           [x.filter() for x in bb.cond_rows])
        path = SHOTS / f"v41_cond_compare_{theme}_1366x768.png"
        cw.grab().save(str(path))
        shots.append(path)
        bars = [s for s in bb.findChildren(QScrollBar) if s.isVisible()]
        ok(f"F {theme}: no scroll bars in the builder; the window stays 1366 x 768; the plot "
           f"is the biggest part ({bb.plot.height()} of {bb.height()} px, rows folded: "
           f"'{bb.btn_fold.text()}')",
           not bars and cw.width() <= 1366 and cw.height() <= 768 and
           bb.plot.height() >= 0.4 * bb.height() and
           bb.plot.height() > bb.cond_scroll.height(), (len(bars), cw.size(), bb.plot.height()))
        cw.close()
        # the analysis window's panel: ~630 x 600 at 1366 x 768
        nb = GraphBuilder()
        nb.set_runs([rds[0]])
        nb.resize(630, 600)
        nb.show()
        nb.set_sentence("F/F0 nuclear Cy5 vs time where summed nuclear DAPI at T=0 > 300k and "
                        "nuclear GFP max in the top 50%")
        pump(6)
        nb.redraw()
        pump(4)
        path = SHOTS / f"v41_cond_panel_{theme}_630.png"
        nb.grab().save(str(path))
        shots.append(path)
        bars = [s for s in nb.findChildren(QScrollBar) if s.isVisible()]
        ok(f"F {theme}: the 630 x 600 panel: nothing wider than it, no scroll bars, the plot "
           f"is the biggest part ({nb.plot.height()} of {nb.height()} px)",
           not bars and nb.minimumSizeHint().width() <= 630 and
           nb.plot.height() >= 0.4 * nb.height() and
           nb.plot.height() > nb.cond_scroll.height(), (nb.minimumSizeHint(), nb.plot.height()))
        nb.close()
    TH.apply(app, TH.DEFAULT, 11.0)
    return shots


def main():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    G.warm_up()
    part_a()
    part_b()
    fav, old = part_c()
    part_d(app, fav, old)
    shots = part_e_f(app)
    print("Screenshots:", ", ".join(str(s) for s in shots))
    total = N_OK[0] + len(FAILS)
    print(f"{N_OK[0]} / {total} checks passed")
    if FAILS:
        print("FAILED:", FAILS)
        sys.exit(1)


if __name__ == "__main__":
    main()
