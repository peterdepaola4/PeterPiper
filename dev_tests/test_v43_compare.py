"""
Developer test (not shipped): PeterPiper 4.3 - the Compare window's experiments keep
their order (and can be locked in place), the mouse wheel never changes a dropdown or
number box by accident, and the graph panel's buttons always show their whole text.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v43_compare.py

Synthetic saved runs and the small synthetic movie only (dev_tests/synthmovie.py) - no
lab data. PETERPIPER_HOME is a fresh folder under _out.

A) experiments' order: renaming keeps the place (by the dialog and rename_group; also
   an experiment that an older file never listed in group_names, the 4.2 bug);
   'Move up' / 'Move down' (right-click and move_group_step); dragging an experiment's
   row above / below another (the tree's own drop); 'Not in an experiment' stays last;
   unlocked rows can be dragged, locked rows cannot.
B) lock: the lock in the row (click) and 'Lock / Unlock position' (right-click); a
   locked experiment keeps its index while others are moved / dragged past it; it can
   not be moved itself (menu entries greyed); renaming it and moving movies in / out
   still work; the lock follows a rename.
C) saved and loaded: the order and the locks are in compare_window.json (group_names,
   group_locks) and come back in a new window; an older (4.2) file - group_names that
   miss some experiments, no group_locks, odd values - loads.
D) the experiment row's count is never cut off: '5 of 5 ticked' fits the Cell line
   column (shorter in a narrow column), the full words in its hover.
E) the wheel guard (widgets.WheelGuard, installed on the app as app.py does): without
   it the wheel changes a dropdown (control); with it the wheel changes NO dropdown /
   number box - Compare's Cell line dropdowns (also after a click gave it focus), the
   averages page's dropdowns and spin boxes, the graph panel's dropdowns and spin
   boxes, and in the analysis window every dropdown / spin box (the advanced settings,
   the time and baseline boxes); the wheel scrolls the list around a Cell line
   dropdown instead; an OPEN dropdown list still scrolls; the time slider, the
   image (wheel over a cell resizes its ROI, elsewhere zooms) and graph zoom keep
   their wheel.
F) the graph panel's buttons show their whole text (Reset zoom, Save picture, Export
   table, Options ▾, Graphs ▾): the analysis-panel width (630 px), a narrower one
   (two lines), Compare at 1366 x 768 and at 2000 x 1250 with the graph side ~550 px;
   screenshots in _out/shots.
Exit code 0 = every check passed.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v43_compare"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ.setdefault("MPLCONFIGDIR", str(OUT / "home" / "mpl"))
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(HERE))

from PySide6.QtCore import QPoint, QPointF, Qt                         # noqa: E402
from PySide6.QtGui import QWheelEvent                                  # noqa: E402
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox,  # noqa: E402
                               QInputDialog, QMessageBox, QSpinBox, QVBoxLayout, QWidget)

APP = QApplication.instance() or QApplication(sys.argv)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))

from peterpiper import history                                         # noqa: E402
from peterpiper.gui import comparewin as CW                            # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402
from peterpiper.gui.comparewin import CompareWindow                    # noqa: E402

CompareWindow.ASK_UNKNOWN = False
W.base_font_pt()
TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
N = [0]
FAILS = []
SHOT_FILES = []


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
        print(f"PASS {name}", flush=True)
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f"  [{extra}]" if extra != "" else ""), flush=True)


def pump(n=3, sleep=0.0):
    for _ in range(n):
        APP.processEvents()
        if sleep:
            time.sleep(sleep)


def shot(widget, name):
    p = SHOTS / f"v43_{name}.png"
    widget.grab().save(str(p))
    SHOT_FILES.append(p)
    return p


# ------------------------------------------------------------ synthetic run files
DATA = OUT / "data"
MOVIES = [f"dish {i}" for i in range(1, 25)]
FILES = {}


def make_run_file(path, movie, seed, n_cells=20, T=30):
    from peterpiper.measure import Measurements
    from peterpiper.roifile import save_roi_file
    from peterpiper.segment import Roi
    rng = np.random.default_rng(seed)
    chans = ["GFP", "mCherry"]
    mask = np.ones((6, 6), bool)
    anchors = [Roi((10 * k, 10, 10 * k + 6, 16), mask.copy()) for k in range(n_cells)]
    grid = [[Roi((10 * k, 10, 10 * k + 6, 16), mask) for k in range(n_cells)]
            for _t in range(T)]
    base = 100 + 50 * rng.random((1, len(chans), n_cells))
    mean = base + rng.normal(0, 2, (T, len(chans), n_cells))
    M = Measurements(mean=mean.astype(float), background=np.full((T, len(chans)), 20.0),
                     area_px=np.full((T, n_cells), 36.0),
                     n_saturated=np.zeros((T, len(chans), n_cells), np.int32),
                     quality=np.ones((T, n_cells)), channels=chans, roi_mode="nucleus")
    track = {"rois": {"nucleus": grid}, "meas": {"nucleus": M}, "redrawn": {}}
    state = {"v2": True, "cells": [{"nucleus": True} for _k in range(n_cells)],
             "excl": {"nucleus": []}, "channels": chans, "baseline": 5,
             "exp": {"seconds_per_frame": 30.0}, "nd2": f"{movie}.nd2",
             "nd2_path": str(DATA / f"{movie}.nd2"),
             "fingerprint": {"quick": f"fp-{movie}", "size": 1000 + len(movie)},
             "kind": "saved", "saved": f"2026-11-{(seed % 28) + 1:02d}T12:00:00", "note": "",
             "user": "Ana", "version": "4.3.0", "app": "PeterPiper", "seed": int(seed)}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(save_roi_file(path, anchors, None, (400, 400), 0, state,
                             {"nucleus": anchors}, track))


def make_all():
    from peterpiper.roifile import read_summary
    for i, m in enumerate(MOVIES):
        p = DATA / f"OUTPUT_{m.replace(' ', '_')}" / "Ana" / f"{m.replace(' ', '_')}_ROIs.npz"
        FILES[m] = make_run_file(p, m, i + 1)
        history.record_run("", FILES[m], read_summary(FILES[m]))


def new_window(size=(1366, 768)):
    cw = CompareWindow()
    cw.setWindowState(Qt.WindowNoState)
    cw.resize(*size)
    return cw


def row_of(cw, movie):
    for p in cw._paths:
        if cw._nd2.get(p, "") == f"{movie}.nd2":
            return p
    return None


def tops(cw):
    """The top-level rows' texts, top to bottom."""
    return [cw.tree.topLevelItem(i).text(CW.COL_LABEL) for i in range(cw.tree.topLevelItemCount())]


def find_action(menu, text):
    for a in menu.actions():
        if a.text().startswith(text):
            return a
    return None


class DropEv:                                      # a drop of rows from the list itself
    def __init__(self, tree, pt):
        self.tree, self.pt = tree, pt

    def position(self):
        return QPointF(self.pt)

    def source(self):
        return self.tree

    def setDropAction(self, _a):                   # noqa: N802
        pass

    def accept(self):
        pass


def drag_group(cw, g, target, upper):
    """Drag experiment g's row onto `target`'s row (upper or lower half)."""
    cw.tree.clearSelection()
    cw.tree.setCurrentItem(cw._gfolders[g])
    r = cw.tree.visualItemRect(cw._gfolders[target])
    pt = QPoint(r.center().x(), r.top() + 3 if upper else r.bottom() - 3)
    cw.tree._drag_group = g                        # what startDrag sets for an experiment row
    cw.tree.dropEvent(DropEv(cw.tree, pt))
    pump()


# ---------------------------------------------------------------- A / B / C / D
def part_abcd():
    print("\n=== A-D) experiments: order, lock, saved, count text ===", flush=True)
    cw = new_window()
    orig = QInputDialog.getText
    try:
        cw.show()
        pump(4)
        names = iter(["Day 1", "Day 2", "Day 3", "Day 4", "Day 5"])
        QInputDialog.getText = staticmethod(lambda *a, **k: (next(names), True))
        for _ in range(5):
            cw.btn_new.click()
        for i, g in enumerate(["Day 1", "Day 2", "Day 3", "Day 4", "Day 5"]):
            cw.set_groups({row_of(cw, f"dish {4 * i + j}"): g for j in range(1, 5)}, ask=False)
        cw._save_group_names()
        ok("A five experiments in the order they were made, 'Not in an experiment' last",
           cw.group_order() == ["Day 1", "Day 2", "Day 3", "Day 4", "Day 5"]
           and tops(cw)[-1] == CW.NO_GROUP, tops(cw))
        # --- rename keeps the place
        cw.tree.setCurrentItem(cw._gfolders["Day 2"])
        QInputDialog.getText = staticmethod(lambda *a, **k: ("Monday", True))
        cw._rename_group()
        ok("A rename (dialog) keeps the experiment where it was",
           cw.group_order() == ["Day 1", "Monday", "Day 3", "Day 4", "Day 5"] and
           tops(cw)[1] == "Monday" and len(cw.group_members("Monday")) == 4, tops(cw))
        cw.rename_group("Day 1", "First day")
        ok("A rename_group keeps the place too (the first one)",
           cw.group_order()[0] == "First day" and tops(cw)[0] == "First day", tops(cw))
        # the 4.2 bug: an experiment the saved group_names never listed went to the bottom
        cw._group_names = ["First day", "Monday", "Day 3", "Day 5"]       # Day 4 not listed
        cw._rebuild_tree()
        before = cw.group_order()
        cw.rename_group("Day 3", "Wednesday")
        after = cw.group_order()
        ok("A an experiment missing from the saved names: renaming another keeps every place",
           [x if x != "Wednesday" else "Day 3" for x in after] == before, (before, after))
        cw.rename_group("Day 4", "Thursday")
        ok("A ... and renaming the missing one keeps ITS place (no jump to the bottom)",
           cw.group_order().index("Thursday") == before.index("Day 4"), cw.group_order())
        # --- move up / down
        order0 = cw.group_order()
        i5 = order0.index("Day 5")
        want = list(order0)
        want[i5 - 1], want[i5] = want[i5], want[i5 - 1]
        cw.move_group_step("Day 5", -1)
        ok("A 'Move up' moves one place up", cw.group_order() == want, (order0, cw.group_order()))
        cw.move_group_step("Day 5", +1)
        ok("A 'Move down' moves it back", cw.group_order() == order0, cw.group_order())
        m = cw.context_menu(cw._gfolders["First day"])
        up, down = find_action(m, "Move up"), find_action(m, "Move down")
        ok("A right-click on an experiment: Move up (greyed at the top), Move down, Lock "
           "position", up is not None and not up.isEnabled() and down is not None
           and down.isEnabled() and find_action(m, "Lock position") is not None)
        down.trigger()
        pump()
        ok("A ... Move down from the menu works", cw.group_order()[:2] == ["Monday", "First day"],
           cw.group_order())
        # --- drag an experiment's row
        drag_group(cw, "Day 5", "Monday", upper=True)
        ok("A drag an experiment's row onto the upper half of the first: it goes first",
           cw.group_order()[0] == "Day 5" and tops(cw)[0] == "Day 5", cw.group_order())
        drag_group(cw, "Day 5", "Thursday", upper=False)
        ok("A ... onto the lower half of the last: it goes last (before 'Not in an experiment')",
           cw.group_order()[-1] == "Day 5" and tops(cw)[-1] == CW.NO_GROUP
           and tops(cw)[-2] == "Day 5", tops(cw))
        drag_group(cw, "Monday", CW.NO_GROUP if False else "Day 5", upper=False)
        ok("A ... 'Not in an experiment' always stays last", tops(cw)[-1] == CW.NO_GROUP, tops(cw))
        cw.tree.clearSelection()
        mv = row_of(cw, "dish 1")
        cw._items[mv].setSelected(True)
        cw.tree.dropEvent(DropEv(cw.tree, cw.tree.visualItemRect(cw._gfolders["Day 5"]).center()))
        pump()
        ok("A dragging a MOVIE onto an experiment still moves the movie (not the experiment)",
           mv in cw.group_members("Day 5"), cw.group_members("Day 5"))
        ok("A experiment rows can be dragged; 'Not in an experiment' cannot",
           all(bool(cw._gfolders[g].flags() & Qt.ItemIsDragEnabled) for g in cw.group_order())
           and not cw._gfolders[""].flags() & Qt.ItemIsDragEnabled
           if "" in cw._gfolders else True)

        # ------------------------------------------------------------ B lock
        print("   --- B) lock", flush=True)
        order = cw.group_order()
        g_lock = order[1]
        gf = cw._gfolders[g_lock]
        cw._cell_clicked(gf, CW.COL_CELLS)          # a click on the lock
        pump()
        ok(f"B a click on the lock locks '{g_lock}' (closed lock, not draggable, hover says so)",
           cw.is_locked(g_lock) and not cw._gfolders[g_lock].icon(CW.COL_CELLS).isNull()
           and not cw._gfolders[g_lock].flags() & Qt.ItemIsDragEnabled
           and "Locked" in cw._gfolders[g_lock].toolTip(CW.COL_CELLS))
        ok("B unlocked experiments show the (open) lock to click",
           all(not cw._gfolders[g].icon(CW.COL_CELLS).isNull() for g in order))
        cw.move_group_step(order[0], +1)
        ok("B 'Move down' from above jumps over the locked experiment; it keeps its index",
           cw.group_order()[1] == g_lock and cw.group_order()[2] == order[0], cw.group_order())
        top_now = cw.group_order()
        drag_group(cw, top_now[-1], top_now[0], upper=True)
        ok("B dragging the last one to the top moves the others around the locked one (index 1)",
           cw.group_order()[1] == g_lock and cw.group_order()[0] == top_now[-1],
           cw.group_order())
        before = cw.group_order()
        ok("B the locked one cannot be moved (move_group / drop / Move up are refused)",
           not cw.move_group(g_lock, 4) and not cw.drop_group(g_lock, None, True)
           and not cw.can_move_group(g_lock, -1) and not cw.can_move_group(g_lock, 1)
           and cw.group_order() == before)
        m = cw.context_menu(cw._gfolders[g_lock])
        ok("B right-click on the locked one: Move up / down greyed, 'Unlock position'",
           not find_action(m, "Move up").isEnabled() and not find_action(m, "Move down").isEnabled()
           and find_action(m, "Unlock position") is not None)
        # moving a movie in / out of the locked experiment still works
        q = row_of(cw, "dish 24")
        cw.tree.clearSelection()
        cw._items[q].setSelected(True)
        cw.put_selected_in(g_lock)
        ok("B moving a movie into the locked experiment still works",
           q in cw.group_members(g_lock) and cw.group_order() == before)
        cw.tree.clearSelection()
        cw._items[q].setSelected(True)
        cw.put_selected_in("")
        ok("B ... and out again", q not in cw.group_members(g_lock) and cw.group_order() == before)
        cw.rename_group(g_lock, "Locked day")
        ok("B renaming the locked one: same place, still locked",
           cw.group_order()[1] == "Locked day" and cw.is_locked("Locked day")
           and not cw.is_locked(g_lock), cw.group_order())
        # a second lock; moves between them
        g2 = cw.group_order()[3]
        cw.set_locked(g2, True)
        free0 = cw.group_order()[0]
        cw.move_group(free0, 4)
        o = cw.group_order()
        ok("B with two locked (index 1 and 3): moving the first to the end leaves both locked "
           "where they are", o[1] == "Locked day" and o[3] == g2 and o[4] == free0, o)
        cw.set_locked(g2, False)
        ok("B unlock again (set_locked False)", not cw.is_locked(g2)
           and bool(cw._gfolders[g2].flags() & Qt.ItemIsDragEnabled))
        cw.set_locked(g2, True)
        pump(4, 0.02)
        p = shot(cw.tree, "compare_experiments_locked")
        ok(f"B screenshot {p.name}", p.stat().st_size > 5000)

        # ------------------------------------------------------------ D count text
        print("   --- D) count text", flush=True)
        cw.set_checked([row_of(cw, f"dish {i}") for i in range(1, 25)], wait=False)
        pump(3)
        fm = cw.tree.fontMetrics()
        bad = []
        for g, it in cw._gfolders.items():
            t = it.text(CW.COL_LINE)
            if fm.horizontalAdvance(t) + 12 > cw.tree.columnWidth(CW.COL_LINE):
                bad.append(t)
        g0 = cw.group_order()[0]
        t0 = cw._gfolders[g0].text(CW.COL_LINE)
        ok(f"D the experiment's count fits the Cell line column ('{t0}', column "
           f"{cw.tree.columnWidth(CW.COL_LINE)} px)", not bad and t0.endswith("ticked")
           and " of " in t0, bad)
        tipt = cw._gfolders[g0].toolTip(CW.COL_LINE)
        ok("D ... the full words in its hover", "movies in this experiment" in tipt
           and "ticked" in tipt, tipt)
        cw.tree.setColumnWidth(CW.COL_LINE, 70)
        pump()
        bad = [it.text(CW.COL_LINE) for it in cw._gfolders.values()
               if fm.horizontalAdvance(it.text(CW.COL_LINE)) + 12 > 70]
        ok(f"D a narrow column (70 px): shorter count ('{cw._gfolders[g0].text(CW.COL_LINE)}'), "
           f"still not cut", not bad, bad)
        cw.tree.setColumnWidth(CW.COL_LINE, 132)
        pump()
        ok("D ... back to the full text when wide again",
           " of " in cw._gfolders[g0].text(CW.COL_LINE))
        saved_order, saved_locks = cw.group_order(), sorted(cw._locked)
    finally:
        QInputDialog.getText = orig
        cw.close()

    # ------------------------------------------------------------ C saved and loaded
    print("   --- C) saved and loaded", flush=True)
    pr = CW.load_prefs()
    ok("C compare_window.json holds the order (group_names) and the locks (group_locks)",
       pr.get("group_names") == saved_order and sorted(pr.get("group_locks") or []) == saved_locks,
       (pr.get("group_names"), pr.get("group_locks")))
    cw = new_window()
    try:
        ok("C a new window: the same order and the same locks",
           cw.group_order() == saved_order and sorted(cw._locked) == saved_locks and
           tops(cw)[:len(saved_order)] == saved_order and
           all(not cw._gfolders[g].flags() & Qt.ItemIsDragEnabled for g in saved_locks),
           (cw.group_order(), sorted(cw._locked)))
    finally:
        cw.close()
    # an older (4.2) file: group_names miss some experiments, no group_locks, odd values
    prefs = CW._prefs_file()
    keep = prefs.read_text(encoding="utf-8")
    d = json.loads(keep)
    d.pop("group_locks", None)
    d["group_names"] = ["Old B", 7, ""]                     # odd entries are ignored
    d["groups"] = {f"path:{CW.CompareWindow._norm(None, FILES[m])}": g for m, g in
                   (("dish 1", "Old A"), ("dish 2", "Old B"), ("dish 3", "Old C"))}
    prefs.write_text(json.dumps(d), encoding="utf-8")
    cw = None
    try:
        cw = new_window()
        o = cw.group_order()
        ok("C a 4.2 compare_window.json loads: listed names first, the others after, none "
           "locked", o[0] == "Old B" and set(o) == {"Old A", "Old B", "Old C"} and not cw._locked,
           o)
        cw.rename_group(o[2], "Renamed C")
        ok("C ... renaming one that the old file did not list keeps its place",
           cw.group_order()[2] == "Renamed C", cw.group_order())
        cw.close()
        d2 = json.loads(prefs.read_text(encoding="utf-8"))
        d2["group_locks"] = "odd"
        prefs.write_text(json.dumps(d2), encoding="utf-8")
        cw = new_window()
        ok("C an odd group_locks value is ignored", not cw._locked)
    except Exception as e:                                         # noqa: BLE001
        import traceback
        traceback.print_exc()
        ok("C an older compare_window.json loads", False, repr(e))
    finally:
        if cw is not None:
            cw.close()
        prefs.write_text(keep, encoding="utf-8")


# ---------------------------------------------------------------- E wheel guard
def wheel(widget, dy=-120, at=None):
    """A wheel notch over `widget` (down by default), sent as Qt sends it."""
    c = QPointF(at) if at is not None else QPointF(widget.width() / 2, widget.height() / 2)
    ev = QWheelEvent(c, QPointF(widget.mapToGlobal(c.toPoint())), QPoint(0, 0), QPoint(0, dy),
                     Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(widget, ev)
    pump(1)


def value_of(w):
    if isinstance(w, QComboBox):
        return (w.currentIndex(), w.currentText())
    if isinstance(w, QAbstractSpinBox):
        return w.text()
    return None


def wheel_all(widgets):
    """Wheel up and down over each box (and a spin box's typing field): the boxes whose
    value changed."""
    changed = []
    for w in widgets:
        v0 = value_of(w)
        targets = [w] + ([w.lineEdit()] if isinstance(w, QAbstractSpinBox) and w.lineEdit()
                         else [])
        for t in targets:
            for dy in (120, -120, -120):
                wheel(t, dy)
        if value_of(w) != v0:
            changed.append(f"{type(w).__name__}:{w.objectName() or w.toolTip()[:30]} "
                           f"{v0} -> {value_of(w)}")
    return changed


def part_e():
    print("\n=== E) the mouse wheel guard ===", flush=True)
    # control: without the guard the wheel DOES change a dropdown / a spin box
    host = QWidget()
    lay = QVBoxLayout(host)
    cb, sp = QComboBox(), QSpinBox()
    cb.addItems(["A549", "A431", "U2OS", "HeLa"])
    cb.setCurrentIndex(1)
    sp.setRange(0, 100)
    sp.setValue(50)
    lay.addWidget(cb)
    lay.addWidget(sp)
    host.show()
    pump()
    wheel(cb, -120)
    wheel(sp, 120)
    ok("E control: WITHOUT the guard the wheel changes a dropdown and a spin box (Qt's way)",
       cb.currentIndex() != 1 and sp.value() != 50, (cb.currentIndex(), sp.value()))
    guard = W.install_wheel_guard(APP)
    ok("E install_wheel_guard: once per app (a second call returns the same guard)",
       W.install_wheel_guard(APP) is guard)
    src = (REPO / "app" / "peterpiper" / "app.py").read_text(encoding="utf-8")
    ok("E app.py installs it on the application at start",
       "install_wheel_guard(app)" in src)
    cb.setCurrentIndex(1)
    sp.setValue(50)
    changed = wheel_all([cb, sp])
    ok("E with the guard: the same dropdown and spin box do not change", not changed, changed)
    sp.setProperty("wheel_ok", True)
    wheel(sp, 120)
    ok("E a box marked wheel_ok keeps its wheel (the way out for a future control)",
       sp.value() != 50)
    host.close()

    # ---- Compare: the Cell line dropdowns, the averages page, the graph panel
    cw = new_window()
    try:
        cw.show()
        cw.tree.expandAll()
        pump(6, 0.02)
        combos = [c for c in cw._combos.values() if c.isVisible()]
        lines0 = [c.currentText() for c in combos]
        changed = wheel_all(combos[:8])
        ok(f"E Compare: the wheel over a Cell line dropdown never changes it ({len(combos[:8])} "
           f"tried)", combos and not changed, changed)
        c0 = combos[0]
        c0.setFocus()
        pump()
        changed = wheel_all([c0])
        ok("E ... not even after a click gave it the focus (the A549 -> A431 accident)",
           not changed and c0.currentText() == lines0[0], changed)
        sb = cw.tree.verticalScrollBar()
        ok("E (the list is long enough to scroll)", sb.maximum() > 0, sb.maximum())
        sb.setValue(0)
        pump()
        vis = [c for c in cw._combos.values() if c.isVisible() and
               cw.tree.viewport().rect().contains(c.geometry().center())]
        wheel(vis[0], -120)
        ok("E ... the wheel over it scrolls the list instead", sb.value() > 0, sb.value())
        # an OPEN dropdown list still scrolls
        c1 = vis[0]
        c1.setMaxVisibleItems(5)
        was = c1.currentText()
        c1.showPopup()
        pump(3, 0.02)
        view = c1.view()
        vsb = view.verticalScrollBar()
        vsb.setValue(0)
        wheel(view.viewport(), -120)
        ok("E an OPEN dropdown list still scrolls with the wheel (it is its own window)",
           W.WheelGuard.guarded(view.viewport()) is None and vsb.value() > 0, vsb.value())
        c1.hidePopup()
        pump()
        ok("E ... and choosing nothing leaves the cell line as it was", c1.currentText() == was)
        # the averages page's settings
        cw.show_page("average")
        pump(3)
        boxes = [cw.cmb_mode, cw.cmb_graph, cw.cmb_points, cw.cmb_err, cw.sp_at, cw.sp_to,
                 cw.sp_base] + cw.row_y.findChildren(QComboBox) + cw.row_x.findChildren(QComboBox)
        changed = wheel_all(boxes)
        ok(f"E Compare averages page: {len(boxes)} dropdowns / spin boxes unchanged by the wheel",
           not changed, changed)
        cw.show_page("graphs")
        pump(3)
        b = cw.builder
        boxes = [w for w in b.findChildren(QComboBox) + b.findChildren(QAbstractSpinBox)]
        changed = wheel_all(boxes)
        ok(f"E graph panel: {len(boxes)} dropdowns / spin boxes (rows, bins, rules, One line "
           f"per) unchanged by the wheel", boxes and not changed, changed)
    finally:
        cw.close()

    # ---- the analysis window: every dropdown and spin box; image and slider keep the wheel
    import synthmovie as SM
    from peterpiper.config import Settings
    from peterpiper.gui.clickwin import ClickWindow
    ClickWindow._ask_previous_run = lambda self, runs, **k: None
    d = OUT / "movie"
    d.mkdir(parents=True, exist_ok=True)
    srcm, exp = SM.load(d / "OUTPUT_movie" / "results")
    exp.nd2_path = str(d / "movie.nd2")
    Path(exp.out_dir).mkdir(parents=True, exist_ok=True)
    Path(exp.nd2_path).write_bytes(b"stands in for a movie " * 40)
    w = ClickWindow(srcm, exp, Settings(baseline_timepoint=2))
    w._paths_ok = lambda *a, **k: True
    w.resize(1600, 960)
    w.show()
    t0 = time.time()
    while not w._offered and time.time() - t0 < 30:
        pump(1, 0.05)
    try:
        def wait():
            pump(4, 0.05)
            t1 = time.time()
            while (w._busy_now() or w.bg_busy() or w.retracking()) and time.time() - t1 < 120:
                pump(1, 0.02)
            pump(4, 0.05)
        w._goto_step(0, user=True)
        w._auto_select()
        wait()
        boxes = [x for x in w.findChildren(QComboBox) + w.findChildren(QAbstractSpinBox)
                 if x.window() is w]
        names = {type(x).__name__ for x in boxes}
        changed = wheel_all(boxes)
        ok(f"E analysis window: {len(boxes)} dropdowns / spin boxes ({', '.join(sorted(names))}; "
           f"advanced settings, time / baseline boxes) - none changed by the wheel",
           len(boxes) >= 10 and not changed, changed)
        ok("E ... the traces panel's baseline box is one of them",
           any(x is w.traces.sp_base for x in boxes))
        # the time slider keeps its wheel
        sl = w.slider
        v0 = sl.value()
        wheel(sl, -120)
        wheel(sl, 120)
        wheel(sl, 120)
        ok("E the time slider is not guarded and still moves with the wheel",
           W.WheelGuard.guarded(sl) is None and sl.value() != v0, (v0, sl.value()))
        sl.setValue(v0)
        # the image: zoom elsewhere, ROI size over a cell (live resize)
        vp = w.view.glw.viewport()
        r0 = [list(x) for x in w.view.vb.viewRange()]
        wheel(vp, 120)
        r1 = [list(x) for x in w.view.vb.viewRange()]
        ok("E the image still zooms with the wheel", r1 != r0, (r0, r1))
        live = w._live("nucleus")
        if live:
            k = live[len(live) // 2]
            a0 = w.cells[k]["nucleus"].area
            w._tool_clicked("resize")
            cy, cx = w.cells[k]["nucleus"].centroid
            w._on_point(float(cx), float(cy), False)
            pump(2)
            wheel(vp, 120)
            wheel(vp, 120)
            a1 = w.cells[k]["nucleus"].area
            ok(f"E the wheel over a cell still resizes its ROI (area {a0} -> {a1})", a1 > a0,
               (a0, a1))
            w._end_live()
        else:
            ok("E the wheel over a cell still resizes its ROI (no cell found)", False)
    finally:
        w._dirty = False
        w.close()
        pump(3)


# ---------------------------------------------------------------- F graph buttons
BTN_TEXT = ["Reset zoom", "Save picture", "Export table", "Options ▾", "Graphs ▾"]


def buttons_ok(b):
    """Each bottom button: shown, its full text, as wide as its text needs, inside the
    panel. Returns (problems, number of lines)."""
    bad, ys = [], set()
    bar = b.bar_buttons
    for btn, text in zip((b.btn_reset, b.btn_pic, b.btn_table, b.btn_opts, b.btn_graphs),
                         BTN_TEXT):
        g = btn.geometry()
        tl = btn.mapTo(b, QPoint(0, 0))
        if not btn.isVisible() or btn.text() != text:
            bad.append(f"{text}: hidden / text {btn.text()!r}")
        elif btn.width() < btn.sizeHint().width():
            bad.append(f"{text}: {btn.width()} < {btn.sizeHint().width()} px")
        elif tl.x() < 0 or tl.x() + g.width() > b.width() or tl.y() + g.height() > b.height():
            bad.append(f"{text}: outside the panel")
        elif g.right() > bar.width() or g.bottom() > bar.height():
            bad.append(f"{text}: cut by its row")
        ys.add(g.y())
    return bad, len(ys)


def part_f():
    print("\n=== F) the graph panel's buttons show their whole text ===", flush=True)
    from peterpiper.gui.graphbuilder import GraphBuilder
    for theme in ("midnight", "daylight"):
        TH.apply(APP, theme, max(10.0, W.base_font_pt() + 1.0))
        for width in (630, 470):
            host = QWidget()
            lay = QVBoxLayout(host)
            lay.setContentsMargins(6, 6, 6, 6)
            b = GraphBuilder()
            lay.addWidget(b)
            host.resize(width, 720)
            host.show()
            pump(6, 0.02)
            bad, lines = buttons_ok(b)
            ok(f"F {theme} analysis panel {width} px: every button shows its whole text "
               f"({lines} line{'s' if lines > 1 else ''})", not bad, bad)
            if width == 470:
                ok("F ... narrow: the buttons wrap onto a second line instead of being cut",
                   lines == 2, lines)
            p = shot(host, f"graph_buttons_{theme}_{width}px")
            ok(f"F screenshot {p.name}", p.stat().st_size > 5000)
            host.close()
    for size, graph_w, pt in (((1366, 768), None, 0), ((1366, 768), 550, 0),
                              ((2000, 1250), None, 0), ((2000, 1250), 550, 0),
                              ((2000, 1250), 550, 13.0)):
        TH.apply(APP, "midnight", pt or max(10.0, W.base_font_pt() + 1.0))
        cw = new_window(size)
        try:
            cw.set_checked([row_of(cw, f"dish {i}") for i in (1, 2, 3)], wait=False)
            cw.show()
            pump(8, 0.03)
            cw.wait_loaded()
            if graph_w:
                tot = sum(cw.hsplit.sizes())
                cw.hsplit.setSizes([tot - graph_w, graph_w])
            pump(8, 0.03)
            b = cw.builder
            bad, lines = buttons_ok(b)
            what = (f"graph side {cw.hsplit.sizes()[1]} px" if graph_w else "default split") \
                + (f", text {pt:g} pt" if pt else "")
            ok(f"F Compare {size[0]}x{size[1]}, {what} (panel {b.width()} px): every button "
               f"shows its whole text ({lines} line{'s' if lines > 1 else ''})", not bad, bad)
            p = shot(cw, f"compare_graph_buttons_{size[0]}x{size[1]}_"
                         f"{'graph550' if graph_w else 'default'}{'_13pt' if pt else ''}")
            ok(f"F screenshot {p.name}", p.stat().st_size > 20000)
        finally:
            cw.close()
    TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))


def main() -> int:
    t = time.perf_counter()
    make_all()
    print(f"   made {len(FILES)} run files in {time.perf_counter() - t:.1f} s", flush=True)
    for part in (part_abcd, part_e, part_f):
        try:
            part()
        except Exception as e:                                     # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"{part.__name__} ran without an error", False, repr(e))
    print("Screenshots: " + ", ".join(str(p) for p in SHOT_FILES))
    total = N[0] + len(FAILS)
    print(f"\n{N[0]} / {total} checks passed")
    if FAILS:
        print("FAILED: " + "; ".join(FAILS))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
