"""
Developer test (not shipped): PeterPiper 4.2 graph panel (gui/graphbuilder.py
GraphBuilder) - four aligned rows of plain dropdowns, only valid choices, messages
instead of empty plots, zoom, the 'Graphs ▾' menu, the Compare interface
(set_loading / set_line_options / incremental set_runs). Synthetic data only (a
4-channel run: Cy5, mCherry, GFP, DAPI and a 3-channel run: Cy5, GFP, DAPI; 60 cells x
121 timepoints x 3 compartments) - no lab movie is opened.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
        PETERPIPER_HOME=_out/home_v42g python dev_tests/test_v42_graphs.py

A) engine: common_options = what EVERY run has (3-ch + 4-ch runs: no mCherry);
   fit_quantity / fit_spec switch a channel / compartment / ratio / rule to a valid one
   with one short note each; 'per experiment' / 'per movie' / 'per cell line' typed.
B) rows: Plot / Against / One line per / Only cells where present, labels in one column,
   the first dropdown of every row (and '+ Add a rule') at the same x; the optional
   'Split by' row hidden by default, added from '+ split by a measure', aligned too.
C) valid choices: a 3-ch and a 4-ch run ticked -> mCherry in no dropdown (Plot, Against,
   Split by, the rules); a graph of mCherry (also a ratio, a rule) switches to a valid
   channel with a note; unticking the 3-ch run offers mCherry again; typed 'mCherry'
   is flagged.
D) messages instead of empty axes: nothing ticked, loading (set_loading), nothing left
   after the rules, no compartment in common, the analysis window with no cells;
   status '58 cells from 1 movie (loading 2 more…)'; incremental set_runs fills in.
E) zoom: the mouse wheel zooms, dragging pans, a resize keeps the zoom, 'Reset zoom'
   refits; a graph change refits.
F) 'Graphs ▾': 'Type it as a sentence…' (the box, Enter draws), 'Recent graphs ▸',
   'Save this graph…' (asks a name), 'Saved graphs ▸' (opens, forget), 'Split by a
   measure' / 'Stop splitting'.
G) set_line_options: movie -> run, experiment -> group, cell line -> condition, all
   pooled -> pool; [] hides the row (one movie: pooled); a missing choice switches.
H) old graphs: 4.0 / 4.1 recipes and specs with Z (bins / colour) and conditions load
   (rows, the Split by row, saved graphs in the menu).
I) no truncated widgets: every visible dropdown, spin box ('5 bins'), button and label is
   at least as wide as its text; a long movie name in a rule's value dropdown is
   shortened in the middle, the full name in its hover.
J) no scroll bars at 1366 x 768: a Compare-like window (list + panel) and the analysis
   window's panel, dark and light theme; screenshots.
K) speed: redraw times for 60 cells x 121 t x 4 ch (one run) and for 10 runs.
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
OUT = REPO / "_out" / "v42_graphs"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, str(REPO / "app"))

import numpy as np                                                    # noqa: E402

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
CH3 = ["Cy5", "GFP", "DAPI"]
T, N = 121, 60
COMPS3 = ("nucleus", "cytoplasm", "cell")
Q = G.Quantity


def synth_meas(seed=1, n=N, t=T, chans=CH, comps=COMPS3):
    rng = np.random.default_rng(seed)
    tt = np.arange(t, dtype=float)
    resp = 1 + 0.5 * (1 - np.exp(-np.clip(tt - 10, 0, None) / 15.0))
    level = rng.uniform(300, 2500, (4, n))
    keep = [CH.index(c) for c in chans]
    meas = {}
    for ci, comp in enumerate(COMPS3):
        bg = np.full((t, 4), 100.0) + rng.normal(0, 1, (t, 4))
        sig = level[None] * np.where(np.arange(4) == 0, resp[:, None], 1.0)[:, :, None]
        mean = bg[:, :, None] + sig * (1 - 0.3 * ci) + rng.normal(0, 4, (t, 4, n))
        area = np.full((t, n), 300.0 + 150 * ci) + rng.normal(0, 3, (t, n))
        if comp not in comps:
            continue
        meas[comp] = Measurements(mean=mean[:, keep], background=bg[:, keep], area_px=area,
                                  n_saturated=np.zeros((t, len(keep), n), int),
                                  quality=np.ones((t, n)), channels=list(chans),
                                  background_sd=np.full((t, len(keep)), 8.0))
    return meas


def synth_run(name="U2OS dish1", seed=1, chans=CH, group="", comps=COMPS3) -> G.RunData:
    meas = synth_meas(seed, chans=chans, comps=comps)
    n = next(iter(meas.values())).n_cells
    live = {c: np.ones(n, bool) for c in meas}
    inc = {c: np.ones(n, bool) for c in meas}
    for c in inc:
        inc[c][[0, 1]] = False
    return G.RunData(name=name, meas=meas, included=inc, live=live, baseline=11,
                     seconds_per_frame=30.0, um_per_px=0.5, condition=G._condition(name),
                     key=f"key:{name}", group=group)


def items(c):
    return [c.itemData(i) for i in range(c.count()) if c.itemData(i) is not None]


# ---------------------------------------------------------------- A
def part_a():
    r4, r3 = synth_run("U2OS dish1", 1), synth_run("HeLa dish1", 2, CH3)
    comps, chans = G.common_options([r4, r3])
    ok("A common_options: only what every run has (3-ch + 4-ch: no mCherry)",
       comps == list(COMPS3) and chans == CH3, (comps, chans))
    ok("A common_options of one run = its own lists; none = nothing",
       G.common_options([r4]) == (list(COMPS3), CH) and G.common_options([]) == ([], []))
    rn = synth_run("x", 3, comps=("nucleus",))
    ok("A compartments: only those every run has",
       G.common_options([r4, rn])[0] == ["nucleus"])
    q, notes = G.fit_quantity(Q("nucleus", "mCherry", "ff0"), comps, chans)
    ok("A fit_quantity: mCherry -> the first channel the graph does not use, one note",
       q.chan == "Cy5" and notes == ["Not every movie has mCherry - showing Cy5."], (q, notes))
    q, notes = G.fit_quantity(Q("nucleus", "Cy5/mCherry", "rr0"), comps, chans)
    ok("A a ratio keeps two different channels (Cy5/mCherry -> Cy5/GFP)",
       q.chan == "Cy5/GFP" and len(notes) == 1, (q, notes))
    q, notes = G.fit_quantity(Q("mito", "GFP", "mean"), comps, chans, n_runs=1)
    ok("A a compartment the movie lacks: the first one it has, said for one movie",
       q.comp == "nucleus" and notes == ["This movie has no mitochondrial ROIs - showing "
                                         "nuclear."], notes)
    q, notes = G.fit_quantity(Q("nucleus", "GFP", "ff0"), comps, chans)
    ok("A a valid quantity: unchanged, no note", q == Q("nucleus", "GFP", "ff0") and not notes)
    sp = G.GraphSpec(y=Q("nucleus", "mCherry", "ff0"), x=Q("cytoplasm", "mCherry", "mean", "at",
                                                           0.0),
                     z=Q("nucleus", "DAPI", "total", "at", 0.0),
                     filters=(G.Filter(q=Q("nucleus", "mCherry", "mean", "at", 0.0), a=5),
                              G.Filter(kind="condition", text="HeLa")))
    sp2, notes = G.fit_spec(sp, comps, chans)
    ok("A fit_spec: Y, X and the rule moved off mCherry, the note said once; the rest kept",
       "mCherry" not in sp2.y.chan + sp2.x.chan + sp2.filters[0].q.chan and
       notes == ["Not every movie has mCherry - showing Cy5."] and sp2.z == sp.z and
       sp2.filters[1] == sp.filters[1], (sp2, notes))
    ok("A fit_spec of a valid spec returns the same object", G.fit_spec(sp2, comps, chans)[0]
       is sp2)
    got = {w: P.parse(f"F/F0 GFP vs time, per {w}", CH, list(COMPS3)).spec.split
           for w in ("movie", "experiment", "cell line", "run", "group", "condition")}
    ok("A typed 'per movie / experiment / cell line' = run / group / condition",
       got == {"movie": "run", "experiment": "group", "cell line": "condition", "run": "run",
               "group": "group", "condition": "condition"}, got)


# ---------------------------------------------------------------- helpers (Qt)
def pump(app, n=4):
    for _ in range(n):
        app.processEvents()


def settle(app, ms=220):
    t0 = time.perf_counter()
    while (time.perf_counter() - t0) * 1000 < ms:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def x_of(w, b):
    from PySide6.QtCore import QPoint
    return w.mapTo(b, QPoint(0, 0)).x()


def truncated(root) -> list:
    """Visible widgets narrower than their text (dropdowns, spin boxes, buttons, labels)."""
    from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QComboBox, QLabel,
                                   QWidget)
    bad = []
    for w in root.findChildren(QWidget):
        if not w.isVisibleTo(root) or w.window() is not root.window():
            continue
        fm = w.fontMetrics()
        if isinstance(w, QComboBox):
            need = fm.horizontalAdvance(w.currentText()) + 20
            if w.width() < min(need, w.sizeHint().width()) or w.width() < need - 2:
                bad.append(("combo", w.currentText(), w.width(), need))
        elif isinstance(w, QAbstractSpinBox):
            le = w.lineEdit()
            need = fm.horizontalAdvance(le.text()) + 4
            if le.width() < need:
                bad.append(("spin", le.text(), le.width(), need))
        elif isinstance(w, QAbstractButton):
            if w.text() and w.width() < w.sizeHint().width() - 1 and w.text() != "×":
                bad.append(("button", w.text(), w.width(), w.sizeHint().width()))
        elif isinstance(w, QLabel):
            if w.text() and not w.wordWrap() and w.width() < w.sizeHint().width() - 1:
                bad.append(("label", w.text()[:40], w.width(), w.sizeHint().width()))
    return bad


def visible_bars(root) -> list:
    from PySide6.QtWidgets import QScrollBar
    return [s for s in root.findChildren(QScrollBar) if s.isVisible()]


# ---------------------------------------------------------------- B, C, D
def part_bcd(app):
    from peterpiper.gui.graphbuilder import GraphBuilder
    r4, r4b, r3 = (synth_run("U2OS dish1", 1, group="exp A"),
                   synth_run("U2OS dish2", 4, group="exp A"),
                   synth_run("HeLa dish1", 2, CH3, group="exp B"))
    b = GraphBuilder(multi_run=True)
    b.resize(1000, 700)
    b.show()
    pump(app)
    ok("D nothing ticked: a plain message instead of empty axes",
       b.message() == "Tick at least one movie on the left" and
       b.stack.currentWidget() is b.msg_page and b.lbl_msg.text() == b.message())
    b.set_loading(3)
    pump(app)
    ok("D set_loading(3) with nothing loaded yet: 'Loading 3 movies…'",
       b.message() == "Loading 3 movies…" and b.stack.currentWidget() is b.msg_page)
    path = SHOTS / "v42_graphs_loading.png"
    b.grab().save(str(path))
    b.set_runs([r4])
    b.set_loading(2)
    settle(app, 120)
    ok("D the first movie loaded: the plot fills in; status '58 cells from 1 movie "
       "(loading 2 more…)'", b.message() == "" and b.stack.currentWidget() is b.plot and
       b.lbl_info.text() == "58 cells from 1 movie (loading 2 more…)", b.lbl_info.text())
    b.set_runs([r4, r4b])
    b.set_loading(0)
    settle(app, 120)
    ok("D incremental set_runs: 2 movies; set_loading(0) clears the count",
       b.lbl_info.text() == "116 cells from 2 movies", b.lbl_info.text())
    # B rows
    lbls = [b.row_y.lbl.text(), b.row_x.lbl.text(), b.lbl_line.text(),
            b.cond_rows[0].lbl.text()]
    ok("B the rows: Plot / Against / One line per / Only cells where",
       lbls == ["Plot", "Against", "One line per", "Only cells where"] and
       b.row_y.isVisible() and b.row_x.isVisible() and b.row_line.isVisible() and
       b.cond_rows[0].isVisible() and b.btn_add_cond.text() == "+ Add a rule", lbls)
    xs = [x_of(b.row_y.cmb_comp, b), x_of(b.row_x.cmb_comp, b), x_of(b.cmb_line, b),
          x_of(b.cond_rows[0].q.cmb_comp, b), x_of(b.btn_add_cond, b)]
    lx = [x_of(w, b) for w in (b.row_y.lbl, b.row_x.lbl, b.lbl_line, b.cond_rows[0].lbl)]
    ok("B aligned: the labels in one column, every row's first dropdown at the same x",
       max(xs) - min(xs) <= 1 and max(lx) - min(lx) <= 1 and xs[0] > lx[0], (xs, lx))
    ok("B the Split by row is hidden by default; '+ split by a measure' is offered",
       not b.row_z.isVisible() and b.btn_z_add.isVisible() and b.spec().z is None)
    b.btn_z_add.click()
    pump(app)
    ok("B '+ split by a measure' adds the Split by row (3 bins of equal n), aligned",
       b.row_z.isVisible() and b.spec().z is not None and b.spec().z_mode == "bins" and
       b.spec().z_bins.n == 3 and abs(x_of(b.row_z.cmb_comp, b) - xs[0]) <= 1 and
       not b.btn_z_add.isVisible() and b.row_z.lbl.text() == "Split by",
       (b.spec().z, x_of(b.row_z.cmb_comp, b)))
    b.btn_z_x.click()
    pump(app)
    ok("B × removes it again", not b.row_z.isVisible() and b.spec().z is None)
    # C valid choices
    b.set_spec(G.GraphSpec(y=Q("nucleus", "mCherry", "ff0"), split="run",
                           filters=(G.Filter(q=Q("cytoplasm", "mCherry", "mean", "at", 0.0),
                                             a=10.0),)))
    pump(app)
    ok("C with two 4-ch movies mCherry is offered and kept",
       "mCherry" in items(b.row_y.cmb_a) and b.spec().y.chan == "mCherry")
    b.add_condition(G.Filter(q=Q("nucleus", "DAPI", "total", "at", 0.0), a=1.0))
    b.set_split_by_measure(True)
    b.set_runs([r4, r4b, r3])
    settle(app, 220)
    b.redraw()
    pump(app)
    allc = [b.row_y.cmb_a, b.row_y.cmb_b, b.row_x.cmb_a, b.row_z.cmb_a] + \
        [c for r in b.cond_rows for c in (r.q.cmb_a, r.q.cmb_b)]
    ok("C a 3-ch movie ticked too: mCherry in no dropdown (Plot, Against, Split by, rules)",
       all("mCherry" not in items(c) for c in allc) and items(b.row_y.cmb_a) == CH3,
       [items(c) for c in allc][:3])
    ok("C the mCherry graph and rule switched to a valid channel, with a short note",
       b.spec().y.chan in CH3 and b.spec().filters[0].q.chan in CH3 and
       "Not every movie has mCherry" in b.note() and
       b.lbl_read.text().startswith("Not every movie has mCherry") and
       not b.result().error and b.message() == "", (b.spec().y, b.note(), b.lbl_read.text()))
    path = SHOTS / "v42_graphs_switched_note.png"
    b.grab().save(str(path))
    p = b.set_sentence("F/F0 mCherry vs time")
    ok("C typing 'mCherry' with the 3-ch movie ticked is flagged; the graph stays valid",
       not p.ok or b.spec().y.chan != "mCherry", (p.ok, b.spec().y))
    b.set_runs([r4, r4b])
    pump(app)
    ok("C the 3-ch movie unticked: mCherry offered again",
       "mCherry" in items(b.row_y.cmb_a) and items(b.row_y.cmb_a) == CH)
    # D more messages
    b.set_sentence("F/F0 GFP vs time where summed nuclear DAPI at T=0 > 1e15")
    b.redraw()
    pump(app)
    ok("D nothing left after the rules: the engine's reason as the message, no axes",
       b.message().startswith("No cell is left") and b.stack.currentWidget() is b.msg_page and
       b.lbl_info.text() == "", b.message())
    path = SHOTS / "v42_graphs_message_no_data.png"
    b.grab().save(str(path))
    b.set_sentence("F/F0 GFP vs time")
    b.set_runs([synth_run("a", 1, comps=("nucleus",)), synth_run("b", 2, comps=("cytoplasm",))])
    b.redraw()
    pump(app)
    ok("D no compartment in common: says so", "no compartment in common" in b.message(),
       b.message())
    b.set_runs([])
    b.redraw()
    ok("D unticking every movie: 'Tick at least one movie on the left' again",
       b.message() == "Tick at least one movie on the left")
    b.close()
    one = GraphBuilder()
    one.set_line_options([])
    one.set_runs([])
    one.redraw()
    ok("D the analysis window with no tracked cells: a plain message; no 'One line per'",
       one.message().startswith("Nothing to plot yet") and not one.row_line.isVisibleTo(one))
    one.close()


# ---------------------------------------------------------------- E, F, G, H
def part_efgh(app):
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent, QWheelEvent
    from PySide6.QtWidgets import QInputDialog
    from peterpiper.gui.graphbuilder import GraphBuilder
    run = synth_run()
    w = GraphBuilder()
    w.set_line_options([])
    w.resize(1000, 700)
    w.show()
    w.set_runs([run])
    settle(app, 120)
    w.set_sentence("whole cell mCherry at T=30 vs F/F0 GFP at T=30")
    w.redraw()
    pump(app, 6)
    vb = w.plot.getPlotItem().getViewBox()
    (x0, x1), (y0, y1) = vb.viewRange()
    vp = w.plot.viewport()
    c = QPointF(vp.width() / 2, vp.height() / 2)
    g = QPointF(vp.mapToGlobal(c.toPoint()))
    for _ in range(3):
        ev = QWheelEvent(c, g, QPoint(0, 0), QPoint(0, 120), Qt.NoButton, Qt.NoModifier,
                         Qt.NoScrollPhase, False)
        app.sendEvent(vp, ev)
    pump(app)
    (a0, a1), (b0, b1) = vb.viewRange()
    ok("E the mouse wheel zooms in", (a1 - a0) < 0.9 * (x1 - x0) and (b1 - b0) < 0.9 * (y1 - y0)
       and w._zoomed, ((x0, x1), (a0, a1)))

    def mouse(kind, pos, buttons):
        btn = Qt.LeftButton if kind != QEvent.MouseMove else Qt.NoButton
        e = QMouseEvent(kind, QPointF(pos), QPointF(vp.mapToGlobal(pos)), btn, buttons,
                        Qt.NoModifier)
        app.sendEvent(vp, e)
    p0 = QPoint(int(c.x()), int(c.y()))
    mouse(QEvent.MouseButtonPress, p0, Qt.LeftButton)
    for i in range(1, 9):
        mouse(QEvent.MouseMove, p0 + QPoint(12 * i, 6 * i), Qt.LeftButton)
        pump(app, 1)
    mouse(QEvent.MouseButtonRelease, p0 + QPoint(96, 48), Qt.NoButton)
    pump(app)
    (d0, d1), _ = vb.viewRange()
    ok("E dragging moves the graph (same zoom)", abs(d0 - a0) > 0.05 * (a1 - a0) and
       abs((d1 - d0) - (a1 - a0)) < 1e-6 * max(1.0, abs(a1 - a0)), ((a0, a1), (d0, d1)))
    w.resize(980, 690)
    settle(app, 60)
    (e0, e1), _ = vb.viewRange()
    ok("E a resize keeps the zoom", e1 - e0 < 0.95 * (x1 - x0), (e0, e1))
    path = SHOTS / "v42_graphs_zoomed.png"
    w.grab().save(str(path))
    xs, ys, _m = w._pts
    fin = np.isfinite(xs) & np.isfinite(ys)
    ok("E a visible 'Reset zoom' button", w.btn_reset.isVisible() and
       w.btn_reset.text() == "Reset zoom")
    w.btn_reset.click()
    pump(app)
    (r0, r1), (s0, s1) = vb.viewRange()
    ok("E 'Reset zoom' shows every point again", r0 <= xs[fin].min() and r1 >= xs[fin].max()
       and s0 <= ys[fin].min() and s1 >= ys[fin].max() and not w._zoomed)
    for _ in range(3):
        app.sendEvent(vp, QWheelEvent(c, g, QPoint(0, 0), QPoint(0, 120), Qt.NoButton,
                                      Qt.NoModifier, Qt.NoScrollPhase, False))
    w.set_sentence("whole cell mCherry at T=40 vs F/F0 GFP at T=40")
    w.redraw()
    pump(app)
    (r0, r1), _ = vb.viewRange()
    xs, ys, _m = w._pts
    fin = np.isfinite(xs) & np.isfinite(ys)
    ok("E a graph change refits (auto range)", r0 <= xs[fin].min() and r1 >= xs[fin].max())
    # F menu
    w._fill_graphs_menu()
    texts = [a.text() for a in w.menu_graphs.actions() if a.text()]
    ok("F 'Graphs ▾' holds: Type it as a sentence…, Recent graphs ▸, Save this graph…, "
       "Saved graphs ▸, Split by a measure",
       texts == ["Type it as a sentence…", "Recent graphs", "Save this graph…", "Saved graphs",
                 "Split by a measure"] and w.menu_recent.menuAction().menu() is not None,
       texts)
    ok("F no sentence box / recent strip / star on the panel itself",
       not w.ed.isVisibleTo(w) and not hasattr(w, "btn_star") and
       not hasattr(w, "_recent_btns") and w.ed.window() is w.dlg_sentence)
    next(a for a in w.menu_graphs.actions() if a.text() == "Type it as a sentence…").trigger()
    pump(app)
    ok("F 'Type it as a sentence…' opens a small box with the current sentence",
       w.dlg_sentence.isVisible() and w.ed.text() == w.sentence())
    w.ed.setText("R/R0 nuclear Cy5/GFP vs time")
    w.ed.returnPressed.emit()
    pump(app)
    ok("F Enter in the box draws the typed graph", w.spec().y == Q("nucleus", "Cy5/GFP", "rr0"))
    w.dlg_sentence.hide()
    w._remember_recent()
    w.set_sentence("F/F0 GFP vs time")
    w._remember_recent()
    w._fill_graphs_menu()
    ra = [a for a in w.menu_recent.actions() if "R/R0 nuclear Cy5/GFP" in a.text()]
    ok("F 'Recent graphs ▸' lists the recent graphs", len(ra) == 1, [a.text() for a in
                                                                    w.menu_recent.actions()])
    ra[0].trigger()
    pump(app)
    ok("F one click on a recent graph shows it again",
       w.spec().y == Q("nucleus", "Cy5/GFP", "rr0"))
    orig = QInputDialog.getText
    QInputDialog.getText = staticmethod(lambda *a, **k: ("ratio graph", True))
    try:
        next(a for a in w.menu_graphs.actions() if a.text() == "Save this graph…").trigger()
    finally:
        QInputDialog.getText = orig
    d = G.load_recipes()
    ok("F 'Save this graph…' asks a name and keeps it",
       any(r.get("name") == "ratio graph" for r in d["favourites"]) and
       "ratio graph" in w.lbl_read.text())
    w.set_sentence("F/F0 GFP vs time")
    w._fill_graphs_menu()
    sa = [a for a in w.menu_saved.actions() if a.text() == "ratio graph"]
    ok("F 'Saved graphs ▸' lists it", len(sa) == 1, [a.text() for a in w.menu_saved.actions()])
    sa[0].trigger()
    pump(app)
    ok("F one click on a saved graph opens it", w.spec().y == Q("nucleus", "Cy5/GFP", "rr0"))
    fg = next(a for a in w.menu_saved.actions() if a.text() == "Forget a saved graph").menu()
    fg.actions()[0].trigger()
    ok("F 'Forget a saved graph' removes it", not G.load_recipes()["favourites"])
    next(a for a in w.menu_graphs.actions() if a.text() == "Split by a measure").trigger()
    pump(app)
    w._fill_graphs_menu()
    ok("F 'Split by a measure' from the menu adds the row; the menu then offers to stop",
       w.row_z.isVisible() and "Stop splitting by a measure" in
       [a.text() for a in w.menu_graphs.actions()])
    next(a for a in w.menu_graphs.actions() if a.text() == "Stop splitting by a measure").trigger()
    ok("F ... and stopping removes it", w.spec().z is None and not w.row_z.isVisible())
    ok("F 'Options ▾' keeps error bars, each cell, means, log axes, correlation, two traces, "
       "drift", set(w._opt_actions) == {"error", "show_cells", "show_mean", "log_x", "log_y",
                                        "corr", "pairs", "drift"}, sorted(w._opt_actions))
    w.close()
    # G set_line_options
    rds = [synth_run("U2OS dish1", 1, group="exp A"), synth_run("U2OS dish2", 2, group="exp A"),
           synth_run("HeLa dish1", 3, group="exp B")]
    b = GraphBuilder(multi_run=True)
    b.resize(1000, 700)
    b.show()
    b.set_runs(rds)
    b.set_line_options(["movie", "experiment", "cell line", "all pooled"])
    pump(app)
    texts = [b.cmb_line.itemText(i) for i in range(b.cmb_line.count())]
    ok("G 'One line per': movie / experiment / cell line / all pooled; several movies start "
       "with one line per movie", texts == ["movie", "experiment", "cell line", "all pooled"]
       and b.spec().split == "run" and b.cmb_line.currentText() == "movie", texts)
    got = {}
    for t in texts:
        b.cmb_line.setCurrentIndex(b.cmb_line.findText(t))
        b.redraw()
        got[t] = (b.spec().split, len(b.result().groups))
    ok("G movie -> run (3 lines), experiment -> group (2), cell line -> condition (2), all "
       "pooled -> pool (1)", got == {"movie": ("run", 3), "experiment": ("group", 2),
                                     "cell line": ("condition", 2), "all pooled": ("pool", 1)},
       got)
    b.set_sentence("F/F0 GFP vs time, per cell line")
    ok("G the typed 'per cell line' shows in the row", b.cmb_line.currentText() == "cell line")
    b.set_line_options(["movie", "all pooled"])
    ok("G a choice no longer offered switches to the first one (movie)",
       b.spec().split == "run" and b.cmb_line.count() == 2)
    b.set_line_options([])
    ok("G set_line_options([]) hides the row", not b.row_line.isVisibleTo(b))
    b.close()
    # H old graphs
    w = GraphBuilder(multi_run=True)
    w.resize(1000, 700)
    w.show()
    w.set_runs(rds)
    old40 = {"y": {"comp": "nucleus", "chan": "Cy5/GFP", "measure": "rr0"},
             "x": {"comp": "cytoplasm", "chan": "mCherry", "measure": "mean"},
             "z": {"comp": "nucleus", "chan": "DAPI", "measure": "total", "time": "at", "t1": 0},
             "z_mode": "bins", "z_bins": {"kind": "count", "n": 3}, "split": "condition",
             "filters": [{"kind": "condition", "q": None, "a": 0, "b": 0, "text": "U2OS"},
                         {"kind": "value", "q": {"comp": "nucleus", "chan": "DAPI",
                                                 "measure": "total"}, "op": ">", "a": 2e5}]}
    w.open_recipe({"sentence": "old", "spec": old40})
    pump(app)
    w.redraw()
    ok("H a 4.0 recipe with Z in bins and conditions loads: Split by row, rule rows, one line "
       "per cell line", w.row_z.isVisible() and w.cmb_zmode.currentData() == "bins" and
       [r.kind() for r in w.cond_rows] == ["included", "condition", "value"] and
       w.cmb_line.currentText() == "cell line" and not w.result().error,
       ([r.kind() for r in w.cond_rows], w.result().error))
    sp41 = G.GraphSpec(y=Q("nucleus", "Cy5", "ff0"), x=Q("nucleus", "GFP", "mean", "at", 30.0),
                       z=Q("nucleus", "DAPI", "total", "at", 0.0), z_mode="colour",
                       filters=(G.Filter(q=Q("nucleus", "DAPI", "total", "at", 0.0), op="top",
                                         a=50),), split="group")
    G.save_favourite("4.1 graph", P.sentence(sp41), sp41)
    w._fill_graphs_menu()
    next(a for a in w.menu_saved.actions() if a.text() == "4.1 graph").trigger()
    pump(app)
    w.redraw()
    ok("H a 4.1 saved graph (Z as colour, top 50 %, per group) opens from 'Saved graphs'",
       w.spec() == replace(sp41, y=w.spec().y) and w.row_z.isVisible() and
       w.cmb_zmode.currentData() == "colour" and w.cmb_line.currentText() == "experiment" and
       w.cond_rows[1].cmb_op.currentData() == "top" and not w.result().error,
       (w.spec(), w.result().error))
    path = SHOTS / "v42_graphs_old_recipe_split_row.png"
    w.grab().save(str(path))
    w.close()


# ---------------------------------------------------------------- I, J
def part_ij(app):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from peterpiper.gui import theme as TH
    from peterpiper.gui import widgets as W
    from peterpiper.gui.graphbuilder import VALUE_PX, GraphBuilder
    long_name = "U2OS dish1 with a very long movie name from the microscope 2026-11-30 s3"
    rds = [synth_run(long_name, 1, group="exp A"), synth_run("U2OS dish2", 2, group="exp A"),
           synth_run("HeLa dish1", 3, CH3, group="exp B")]
    shots = []
    for theme in ("midnight", "daylight"):
        try:
            TH.apply(app, theme, max(10.0, W.base_font_pt() + 1.0))
        except Exception:                                          # noqa: BLE001
            TH.apply(app, TH.DEFAULT, 11.0)
        # Compare-like: 1366 x 768, the movie list on the left, the panel on the right
        host = QWidget()
        hl = QHBoxLayout(host)
        left = QFrame()
        left.setFrameShape(QFrame.StyledPanel)
        left.setFixedWidth(440)
        QVBoxLayout(left).addWidget(QLabel("Your experiments"), 0, Qt.AlignTop)
        b = GraphBuilder(multi_run=True)
        hl.addWidget(left)
        hl.addWidget(b, 1)
        host.resize(1366, 768)
        host.show()
        b.set_runs(rds)
        b.set_line_options(["movie", "experiment", "cell line", "all pooled"])
        settle(app, 250)
        b.redraw()
        pump(app, 4)
        ok(f"J {theme}: Compare-like 1366 x 768, the first graph: the plot takes most of the "
           f"panel ({b.plot.height()} of {b.height()} px)", b.plot.height() >= 0.55 * b.height(),
           b.plot.height())
        b.set_sentence("whole cell GFP at T=30 vs F/F0 GFP at T=30, per movie, binned by "
                       "summed nuclear DAPI at T=0 where run is not U2OS dish2 and nuclear GFP "
                       "max in the top 50%")
        b.cmb_xbins.setCurrentIndex(b.cmb_xbins.findData("count"))
        b.sp_xbins.setValue(5)
        settle(app, 250)
        b.redraw()
        pump(app, 6)
        rk = next(r for r in b.cond_rows if r.kind() == "run")
        rk.cmb_text.setCurrentIndex(rk.cmb_text.findData(long_name))
        settle(app, 250)
        b.redraw()
        pump(app, 6)
        el = rk.cmb_text.currentText()
        ok(f"I {theme}: a long movie name in a rule's dropdown is shortened in the middle "
           f"('{el}'), the full name in its hover and value",
           "…" in el and rk.cmb_text.width() <= VALUE_PX + 60 and
           rk.cmb_text.currentData() == long_name and long_name in rk.cmb_text.toolTip() and
           rk.cmb_text.itemData(rk.cmb_text.currentIndex(), Qt.ToolTipRole) == long_name,
           (el, rk.cmb_text.width()))
        ok(f"I {theme}: the 'bins' spin box shows '5 bins' in full",
           b.sp_xbins.isVisible() and b.sp_xbins.lineEdit().text() == "5 bins" and
           b.sp_xbins.lineEdit().width() >= b.fontMetrics().horizontalAdvance("5 bins") + 4,
           b.sp_xbins.lineEdit().width())
        bad = truncated(b)
        ok(f"I {theme}: Compare-like - no truncated widget", not bad, bad[:6])
        bars = visible_bars(host)
        ok(f"J {theme}: Compare-like 1366 x 768, a full graph (split row, 3 rules, bins) - no "
           f"scroll bars, nothing wider than the panel, the plot still the biggest part "
           f"({b.plot.height()} of {b.height()} px)",
           not bars and host.width() <= 1366 and host.height() <= 768 and
           b.minimumSizeHint().width() <= b.width() and b.plot.height() >= 0.35 * b.height(),
           (len(bars), host.size(), b.minimumSizeHint(), b.plot.height()))
        path = SHOTS / f"v42_graphs_compare_{theme}_1366x768.png"
        host.grab().save(str(path))
        shots.append(path)
        host.close()
        # the analysis window's Graphs & export panel (~630 x 600 at 1366 x 768)
        nb = GraphBuilder()
        nb.set_line_options([])
        nb.resize(630, 600)
        nb.show()
        nb.set_runs([rds[0]])
        nb.set_sentence("F/F0 nuclear Cy5 vs time where summed nuclear DAPI at T=0 > 300k and "
                        "nuclear GFP max in the top 50%")
        settle(app, 250)
        nb.redraw()
        pump(app, 6)
        bad = truncated(nb)
        bars = visible_bars(nb)
        ok(f"I/J {theme}: the analysis panel 630 x 600 - no truncated widget, no scroll bars, "
           f"nothing wider, the plot is the biggest part ({nb.plot.height()} px)",
           not bad and not bars and nb.minimumSizeHint().width() <= 630 and
           nb.plot.height() >= 0.4 * nb.height() and
           nb.lbl_info.text().endswith("cells from 1 movie"),
           (bad[:4], len(bars), nb.minimumSizeHint(), nb.plot.height(), nb.lbl_info.text()))
        path = SHOTS / f"v42_graphs_panel_{theme}_630.png"
        nb.grab().save(str(path))
        shots.append(path)
        nb.close()
    TH.apply(app, TH.DEFAULT, 11.0)
    return shots


# ---------------------------------------------------------------- K
def part_k(app):
    from peterpiper.gui.graphbuilder import GraphBuilder
    G.warm_up()
    w = GraphBuilder()
    w.set_line_options([])
    w.resize(1000, 700)
    w.show()
    w.set_runs([synth_run()])
    pump(app)
    times = {}
    for text in ("F/F0 GFP vs time", "F/F0 GFP vs time binned by summed nuclear DAPI at T=0",
                 "R/R0 nuclear Cy5/GFP vs cytoplasmic mCherry",
                 "whole cell mCherry at T=30 vs F/F0 GFP binned by summed nuclear DAPI at T=0",
                 "R/R0 nuclear Cy5/GFP vs cytoplasmic mCherry, trajectories"):
        w.set_sentence(text)
        w.redraw()
        w.redraw()
        times[text[:26] + ("…traj" if "traject" in text else "")] = round(w.last_draw_ms, 1)
    limit = 400 if os.environ.get("CI") else 150
    ok(f"K one run (60 cells x 121 t x 4 ch): redraw under {limit} ms {times}",
       max(times.values()) < limit, times)
    w.close()
    b = GraphBuilder(multi_run=True)
    b.resize(1000, 700)
    b.show()
    runs = [synth_run(f"U2OS dish{i}", 10 + i, group=f"exp {i % 3}") for i in range(10)]
    t0 = time.perf_counter()
    for i in range(1, 11):                       # incremental, as Compare loads them
        b.set_runs(runs[:i])
        b.set_loading(10 - i)
    t_inc = (time.perf_counter() - t0) * 1000
    times10 = {}
    for text in ("F/F0 GFP vs time, per movie", "F/F0 GFP vs time, pooled",
                 "whole cell mCherry at T=30 vs F/F0 GFP, per experiment",
                 "R/R0 nuclear Cy5/GFP vs time binned by summed nuclear DAPI at T=0"):
        b.set_sentence(text)
        b.redraw()
        b.redraw()
        times10[text[:28]] = round(b.last_draw_ms, 1)
    limit10 = 1000 if os.environ.get("CI") else 400
    ok(f"K 10 runs (600 cells): redraw under {limit10} ms {times10}; 10 incremental "
       f"set_runs calls {t_inc:.0f} ms", max(times10.values()) < limit10 and t_inc < 3000,
       times10)
    b.close()
    return times, times10, t_inc


def main():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    G.warm_up()
    part_a()
    part_bcd(app)
    part_efgh(app)
    shots = part_ij(app)
    part_k(app)
    print("Screenshots:", ", ".join(str(s) for s in sorted(SHOTS.glob("v42_graphs_*.png"))))
    total = N_OK[0] + len(FAILS)
    print(f"{N_OK[0]} / {total} checks passed")
    if FAILS:
        print("FAILED:", FAILS)
        sys.exit(1)


if __name__ == "__main__":
    main()
