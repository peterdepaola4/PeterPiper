"""
Developer test (not shipped): PeterPiper 4.5 - sub-experiments in the Compare window
(two levels: experiment, sub-experiment, movies).

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v45_subexp.py

Synthetic saved runs only (made here, with made-up names) - no lab data.
PETERPIPER_HOME is a fresh folder under _out.

A) the names: nesting lives in the stored name ('<experiment> › <sub>'): split_name /
   join_name / top_of / own_name / is_sub; more than one separator; odd values; a typed
   › becomes a plain > (clean_name).
B) a flat 4.4-style compare_window.json loads and behaves as before: the rows, the
   order, the lock, the tick column, 'One line per' (4 choices), Show (3 choices), the
   experiments' lines (number for number compare.py's own), the right-click entries;
   after renaming / moving / making experiments the file holds what 4.4 wrote (the same
   strings and lists, no separator, no 'sub' in the saved graph).
C) a nested file: the loader is tolerant (a sub-experiment whose experiment is not
   listed makes it exist; more than one separator; a lock on a sub-experiment is
   ignored); it round-trips (saved, loaded again: the same rows); the file holds only
   strings and lists as before, and read as flat names nothing is lost.
D) the list: a sub-experiment's row (own name, bold, no lock, hover texts), an
   experiment's sub-experiments first and then its own movies; ticking and 'N of M
   ticked' at both levels (partly ticked too); the folded state is kept at both levels,
   also through a rename and a demote; nothing is cut off at 1366 x 768.
E) the right-click menus' exact entries (experiment, sub-experiment, movie, empty
   space), 'Put inside' and 'Move to experiment' with the sub-experiments one level in;
   every entry has a hover text; Tab / Shift+Tab are shown; greyed entries say why.
F) demote, promote, 'Put inside' (never merged: ' (2)'), what cannot be demoted and why,
   renaming an experiment with sub-experiments (movies, colours and the lock follow),
   renaming a sub-experiment (its own name), 'New sub-experiment...' (the real box: its
   hover text, a typed ›), delete rules, the order of sub-experiments (Move up / down
   and dragging the row), movies dropped on a sub-experiment and on a movie inside it.
G) keys: Tab demotes the selected experiment, Shift+Tab promotes the selected
   sub-experiment; a movie's row, 'Not in an experiment', no row and another widget keep
   the usual Tab.
H) graphs: 'One line per' with a sub-experiment (5 choices) - 'experiment' pools by the
   top experiment, 'sub-experiment' is one line per sub-experiment (a movie directly in
   an experiment: that experiment's own line; a movie in none: its own line); the
   labels (own names; the full names when two share an own name); colours; rules on an
   experiment (everything inside) and on a sub-experiment; the typed sentence; the
   table and the Prism file. 'Averages & kinetics': Show's two 'Sub-experiments: ...'
   choices (the same arithmetic as an experiment of the same movies), tables and Prism
   names. Without a sub-experiment the choices are gone again; remembered next time.
I) a starred graph brings the nesting back (graph panel and averages page).
Screenshots (dark theme, 1366 x 768): _out/shots/v45_subexp_*.png
Exit code 0 = every check passed.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_subexp"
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

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer         # noqa: E402
from PySide6.QtGui import QFont, QFontMetrics, QKeyEvent               # noqa: E402
from PySide6.QtWidgets import (QApplication, QInputDialog, QLineEdit,  # noqa: E402
                               QMessageBox)

APP = QApplication.instance() or QApplication(sys.argv)
BOXES = []                       # every box that would have popped up
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(
        lambda *a, _n=_n, **k: BOXES.append(str(a[2]) if len(a) > 2 else "") or QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

from peterpiper import compare as C                                    # noqa: E402
from peterpiper import graphbuilder as G                               # noqa: E402
from peterpiper import history, platforms                              # noqa: E402
from peterpiper import stars as ST                                     # noqa: E402
from peterpiper import xyplot as XP                                    # noqa: E402
from peterpiper.gui import comparewin as CW                            # noqa: E402
from peterpiper.gui import graphbuilder as GB                          # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402
from peterpiper.gui.comparewin import CompareWindow                    # noqa: E402

# nothing is ever opened by this test (no Prism, no file manager)
W.open_path = lambda p: True
W.reveal = lambda p: True
platforms.open_path = lambda p: True
platforms.reveal_in_file_manager = lambda p: True
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **k: None                                # noqa: E731

CompareWindow.ASK_UNKNOWN = False
W.base_font_pt()
TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
N = [0]
FAILS = []
SHOT_FILES = []
SEP = CW.SUB_SEP
NONE = CW.NO_GROUP
DS1 = "Drug screen" + SEP + "Dose 1"
DS2 = "Drug screen" + SEP + "Dose 2"
CA1 = "Cell line A" + SEP + "Dose 1"
CA2 = "Cell line A" + SEP + "Day 2"
LINES4 = ["movie", "experiment", "cell line", "all pooled"]
LINES5 = ["movie", "sub-experiment", "experiment", "cell line", "all pooled"]
MODES3 = ["runs", "dishes", "pooled"]
MODES5 = MODES3 + ["subdishes", "subpooled"]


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
    p = SHOTS / f"v45_subexp_{name}.png"
    widget.grab().save(str(p))
    SHOT_FILES.append(p)
    return p


# ------------------------------------------------------------ synthetic run files
DATA = OUT / "data"
MOVIES = [f"dish {i}" for i in range(1, 13)]
FILES = {}


def make_run_file(path, movie, seed, n_cells=10, T=24):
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
    rise = 1.0 + (0.2 + 0.1 * (seed % 5)) * (1 - np.exp(-np.clip(np.arange(T) - 5, 0, None) / 6.0))
    mean = base * rise[:, None, None] + rng.normal(0, 2, (T, len(chans), n_cells))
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
             "user": "Ana", "version": "4.5.0", "app": "PeterPiper", "seed": int(seed)}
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


# ------------------------------------------------------------------- helpers
def key(n):
    """The key a movie's experiment is remembered under (its .nd2's fingerprint)."""
    return f"fp:fp-dish {n}"


def prefs_of(names, locks=(), **movies):
    """A compare_window.json: names = group_names; movies: {'d1': experiment, ...}."""
    return {"groups": {key(int(k[1:])): v for k, v in movies.items()},
            "group_names": list(names), "group_locks": list(locks)}


def nested_prefs():
    """Drug screen [Dose 1: dish 1, 2; Dose 2: dish 3; own: dish 4], Cell line A
    [dish 5, 6], Controls [dish 7]; dish 8 - 12 in no experiment."""
    return prefs_of(["Drug screen", DS1, DS2, "Cell line A", "Controls"],
                    d1=DS1, d2=DS1, d3=DS2, d4="Drug screen", d5="Cell line A",
                    d6="Cell line A", d7="Controls")


def fresh(prefs=None, size=(1366, 768)):
    """A new window on a compare_window.json that holds exactly `prefs`."""
    CW._write_json(CW._prefs_file(), dict(prefs or {}))
    cw = CompareWindow()
    cw.setWindowState(Qt.WindowNoState)
    cw.resize(*size)
    cw.show()
    pump(4)
    return cw


def again(size=(1366, 768)):
    """A new window on the file as it is now."""
    cw = CompareWindow()
    cw.setWindowState(Qt.WindowNoState)
    cw.resize(*size)
    cw.show()
    pump(4)
    return cw


def row_of(cw, n):
    for p in cw._cells:
        if cw._nd2.get(p, "") == f"dish {n}.nd2":
            return p
    return None


def tick(cw, dishes, wait=True):
    cw.set_checked([row_of(cw, n) for n in dishes], wait=wait)
    pump(2)


def ticked(cw):
    return sorted(int(cw._labels[p].split()[-1]) for p in cw._paths if cw._is_on(p))


def headers(cw):
    """[(level, text)] of the experiment / sub-experiment rows, top to bottom."""
    out = []

    def walk(it, lvl):
        if it.data(0, CW.GROUP_ROLE) is not None:
            out.append((lvl, it.text(CW.COL_LABEL)))
        for j in range(it.childCount()):
            walk(it.child(j), lvl + 1)
    for i in range(cw.tree.topLevelItemCount()):
        walk(cw.tree.topLevelItem(i), 0)
    return out


def kids(cw, g):
    """The rows directly under g's row: ('G', text) a sub-experiment, ('M', text) a
    movie."""
    it = cw._gfolders[g]
    return [("G" if it.child(j).data(0, CW.GROUP_ROLE) is not None else "M",
             it.child(j).text(CW.COL_LABEL)) for j in range(it.childCount())]


def inside(cw, g):
    """The dishes directly in stored name g."""
    return sorted(int(cw._labels[p].split()[-1]) for p in cw.group_members(g))


def count(cw, g):
    return cw._gfolders[g].text(CW.COL_LINE)


def state(cw, g):
    return cw._gfolders[g].checkState(CW.COL_USE)


def menu_texts(m):
    return ["-" if a.isSeparator() else a.text() for a in m.actions()]


def find_action(menu, text):
    for a in menu.actions():
        if a.text().startswith(text):
            return a
    return None


def all_actions(m):
    out = []
    for a in m.actions():
        if a.isSeparator():
            continue
        out.append(a)
        if a.menu() is not None:
            out += all_actions(a.menu())
    return out


def no_tip(m):
    """The entries (those of sub-menus too) without a hover text of their own."""
    bad = []
    for a in all_actions(m):
        plain = a.text().replace("&", "").strip().rstrip(".")
        if not a.toolTip().strip() or a.toolTip().strip().rstrip(".") == plain:
            bad.append(a.text())
    return bad


def plain_json(v):
    """Only what 4.4 wrote there: strings, in lists or as the values of one dict."""
    if isinstance(v, list):
        return all(isinstance(x, str) for x in v)
    if isinstance(v, dict):
        return all(isinstance(k, str) and isinstance(x, str) for k, x in v.items())
    return False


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


def drag_row(cw, g, item, upper):
    """Drag the row of experiment / sub-experiment g onto `item` (upper or lower half)."""
    cw.tree.clearSelection()
    cw.tree.setCurrentItem(cw._gfolders[g])
    cw.tree.scrollToItem(item)
    r = cw.tree.visualItemRect(item)
    pt = QPoint(r.center().x(), r.top() + 3 if upper else r.bottom() - 3)
    cw.tree._drag_group = g                        # what startDrag sets for such a row
    cw.tree.dropEvent(DropEv(cw.tree, pt))
    pump()


def drop_movies(cw, dishes, item):
    """Drag these movies onto `item`."""
    cw.tree.clearSelection()
    for n in dishes:
        cw._items[row_of(cw, n)].setSelected(True)
    cw.tree.scrollToItem(item)
    cw.tree._drag_group = None
    cw.tree.dropEvent(DropEv(cw.tree, cw.tree.visualItemRect(item).center()))
    pump()


def press(cw, key_, mods=Qt.NoModifier):
    QApplication.sendEvent(cw.tree, QKeyEvent(QEvent.KeyPress, key_, mods))
    pump()


def with_box(fn, typed):
    """Run fn(), which opens the small name box for real; the box is looked at, `typed`
    is typed and OK pressed. Returns (fn's result, what the box showed)."""
    seen = {}

    def answer():
        w = APP.activeModalWidget()
        if not isinstance(w, QInputDialog):
            if w is not None:
                w.reject()
            return
        ed = w.findChild(QLineEdit)
        seen.update(title=w.windowTitle(), label=w.labelText(), text=w.textValue(),
                    tip=w.toolTip(), ed_tip=ed.toolTip() if ed is not None else "")
        w.setTextValue(typed)
        w.accept()

    def give_up():
        w = APP.activeModalWidget()
        if w is not None:
            w.reject()
    QTimer.singleShot(250, answer)
    guard = QTimer()
    guard.setSingleShot(True)
    guard.timeout.connect(give_up)
    guard.start(8000)
    out = fn()
    guard.stop()
    return out, seen


def pick_line(cw, text):
    """Choose 'One line per' in the graph panel, as a click in the dropdown does."""
    b = cw.builder
    i = b.cmb_line.findText(text)
    if i >= 0:
        b.cmb_line.setCurrentIndex(i)
    pump(2)
    b.settle()
    pump(2)
    return i >= 0


def graph_lines(cw):
    """(the Result, {a line's name without its n: the dishes in it}) of the graph shown."""
    b = cw.builder
    b.settle()
    pump(2)
    res = b.result()
    out = {}
    for c in (res.cells if res is not None else []):
        out.setdefault(c.group, set()).add(int(c.run_name.split()[-1]))
    return res, {g: sorted(v) for g, v in out.items()}


def name_of(label):
    return label.rsplit(" (n = ", 1)[0]


def means_ok(res):
    """Every line of the graph is the mean of exactly its own cells."""
    if res is None or not res.groups:
        return False
    for g in res.groups:
        ys = [c.y for c in res.cells if c.group == name_of(g.label)]
        if not ys or not np.allclose(np.nanmean(np.column_stack(ys), axis=1), g.y,
                                     equal_nan=True):
            return False
    return True


def ref_lines(cw, groups, kind):
    """compare.py's own group lines for [(name, [dishes])] - not through the window's
    experiments."""
    runs = cw.chosen()
    comp, q = cw.cmb_comp.currentData(), cw.cmb_q.currentText()
    minutes, _w = C.time_units(runs)
    sp = cw.spec()
    if sp is not None and sp.x is None and sp.x_axis == XP.TIMEPOINT:
        minutes = False
    base = None if cw.chk_own_base.isChecked() else int(cw.sp_base.value())
    by = {int(cw._labels[r.path].split()[-1]): r for r in runs}
    return [C.group_line(name, [C.series(by[n], comp, q, base, minutes) for n in ds], kind)
            for name, ds in groups]


def same_lines(a, b):
    return len(a) == len(b) and all(
        x.label == y.label and x.kind == y.kind and x.n_dishes == y.n_dishes
        and np.array_equal(x.x, y.x) and np.array_equal(x.y, y.y, equal_nan=True)
        for x, y in zip(a, b))


def prism_sets(path):
    """The data-set names of every table of a .prism file."""
    out = []
    with zipfile.ZipFile(path) as z:
        doc = json.loads(z.read("document.json"))
        for su in doc["sheets"]["data"]:
            sh = json.loads(z.read(f"data/sheets/{su}/sheet.json"))
            out.append([json.loads(z.read(f"data/sets/{u}.json")).get("title")
                        for u in sh["table"].get("dataSets", [])])
    return out


def clear_stars():
    shutil.rmtree(ST.pictures_dir(), ignore_errors=True)
    for f in ST.folder().glob("stars*.json"):
        f.unlink()


# ----------------------------------------------------------------- A: the names
def part_a():
    print("\n=== A) the names ===", flush=True)
    ok("A the separator is ' › ' (U+203A with a space each side)", SEP == " \u203a ")
    ok("A join_name / split_name", CW.join_name("Drug screen", "Dose 1") == DS1 and
       DS1 == "Drug screen \u203a Dose 1" and CW.split_name(DS1) == ("Drug screen", "Dose 1"))
    ok("A an experiment's name: no sub part; it is its own top and own name",
       CW.split_name("Drug screen") == ("Drug screen", "") and CW.top_of("Drug screen") ==
       "Drug screen" and CW.own_name("Drug screen") == "Drug screen" and
       not CW.is_sub("Drug screen"))
    ok("A a sub-experiment's name: its experiment, its own name",
       CW.top_of(DS1) == "Drug screen" and CW.own_name(DS1) == "Dose 1" and CW.is_sub(DS1))
    three = "Cell line A" + SEP + "Day 1" + SEP + "morning"
    ok("A more than one separator: the first part is the experiment, the rest is the "
       "sub-experiment's own name", CW.split_name(three) ==
       ("Cell line A", "Day 1" + SEP + "morning") and CW.is_sub(three))
    ok("A odd values are an experiment's name, never an error",
       CW.split_name("") == ("", "") and CW.split_name(None) == ("", "") and
       not CW.is_sub(" \u203a Dose 1") and not CW.is_sub("Drug screen \u203a ") and
       not CW.is_sub("A\u203aB") and CW.split_name("  Drug screen  ") == ("Drug screen", "")
       and CW.split_name("  " + DS1 + " ") == ("Drug screen", "Dose 1"))
    ok("A a typed name never holds the sign: › becomes a plain >",
       CW.clean_name("Dose \u203a 3") == "Dose > 3" and CW.clean_name("  Day 2 ") == "Day 2"
       and CW.clean_name("A\u203aB") == "A>B" and CW.clean_name(None) == "" and
       not CW.is_sub(CW.clean_name(DS1)))
    ok("A the box's hover text says why, in plain words",
       "\u203a" in CW.NAME_TIP and "sub-experiment" in CW.NAME_TIP and ">" in CW.NAME_TIP)


# --------------------------------------------------------- B: a flat 4.4 file
def part_b():
    print("\n=== B) a flat 4.4-style file: as before ===", flush=True)
    flat = prefs_of(["Drug screen", "Cell line A", "Controls"], ["Cell line A"],
                    d1="Drug screen", d2="Drug screen", d3="Drug screen", d4="Cell line A",
                    d5="Cell line A", d6="Cell line A", d7="Controls", d8="Controls")
    clear_stars()
    cw = fresh(flat)
    orig = QInputDialog.getText
    try:
        ok("B the rows: three experiments, 'Not in an experiment' last, all at one level",
           headers(cw) == [(0, "Drug screen"), (0, "Cell line A"), (0, "Controls"), (0, NONE)],
           headers(cw))
        ok("B each experiment holds its movies (name order), no row in between",
           kids(cw, "Drug screen") == [("M", "dish 1"), ("M", "dish 2"), ("M", "dish 3")] and
           kids(cw, "Controls") == [("M", "dish 7"), ("M", "dish 8")] and
           kids(cw, "") == [("M", f"dish {i}") for i in (9, 10, 11, 12)], kids(cw, ""))
        ok("B the order and the lock are the file's",
           cw.group_order() == ["Drug screen", "Cell line A", "Controls"] and
           cw.is_locked("Cell line A") and not cw.is_locked("Controls") and not cw.has_subs())
        ok("B the tick column is as wide as it was (64 px)",
           cw.tree.columnWidth(CW.COL_USE) == 64, cw.tree.columnWidth(CW.COL_USE))
        b = cw.builder
        ok("B 'One line per': movie, experiment, cell line, all pooled - nothing else",
           b.line_options() == LINES4 and
           [b.cmb_line.itemText(i) for i in range(b.cmb_line.count())] == LINES4,
           b.line_options())
        ok("B Show: the three choices it had",
           [cw.cmb_mode.itemData(i) for i in range(cw.cmb_mode.count())] == MODES3 and
           [cw.cmb_mode.itemText(i) for i in range(cw.cmb_mode.count())] ==
           [t for _k, t in CW.MODES])
        m = cw.context_menu(cw._gfolders["Controls"])
        ok("B right-click on an experiment: the entries it had, the three new ones, in "
           "this order", menu_texts(m) ==
           ["Rename 'Controls'...", "Colour...", "Move up", "Move down", "Lock position", "-",
            'Demote into "Cell line A"', "Put inside", "New sub-experiment...", "-",
            "Delete 'Controls'", "New experiment..."], menu_texts(m))
        # ---- the graphs
        tick(cw, range(1, 9))
        cw.show_page("average")
        cw.set_mode("dishes")
        pump(3)
        lines = cw.current()[0]
        want = [("Drug screen", [1, 2, 3]), ("Cell line A", [4, 5, 6]), ("Controls", [7, 8])]
        ok("B 'Experiments: mean of movies': one line per experiment, number for number "
           "compare.py's own", same_lines(lines, ref_lines(cw, want, "dishes")) and
           cw.mode() == "dishes" and cw.shown_mode() == "dishes" and cw.level() == "top",
           [x.label for x in lines])
        cw.set_mode("pooled")
        pump(2)
        ok("B 'Experiments: all cells pooled' too",
           same_lines(cw.current()[0], ref_lines(cw, want, "pooled")) and cw.mode() == "pooled")
        ok("B no name is changed on its way to the graph", cw.group_labels() == {} and
           [g for g, _r in cw.groups()] == ["Drug screen", "Cell line A", "Controls"])
        cw.set_mode("dishes")
        cw.show_page("graphs")
        pick_line(cw, "experiment")
        res, got = graph_lines(cw)
        ok("B graph panel, one line per experiment: the three experiments",
           got == {"Drug screen": [1, 2, 3], "Cell line A": [4, 5, 6], "Controls": [7, 8]} and
           means_ok(res), got)
        d = b.spec().to_dict()
        ok("B the graph is saved as before (no 'sub'), its sentence says 'per group'",
           "sub" not in d and d["split"] == "group" and ", per group" in b.sentence() and
           "sub-" not in b.sentence() and b.cmb_line.currentText() == "experiment",
           b.sentence())
        rds = cw.builder_runs()
        ok("B each movie's experiment is its line; no sub-experiment anywhere",
           all(r.subkey == "" and r.subgroup == r.group for r in rds) and
           {r.group for r in rds} == {"Drug screen", "Cell line A", "Controls"})
        # ---- changes, as a 4.4 user makes them
        sb = cw.star_now()
        cw.set_group_colour("Controls", "#AA3377")
        cw.rename_group("Controls", "Vehicle")
        ok("B rename: the place is kept, the movies follow, the colour stays in the window",
           cw.group_order() == ["Drug screen", "Cell line A", "Vehicle"] and
           inside(cw, "Vehicle") == [7, 8] and cw._group_colours.get("Vehicle") == "#AA3377")
        rem = CW.load_remembered()
        ok("B ... and what is remembered for a name is as it was (under the old name only)",
           rem.get("controls") == "#AA3377" and "vehicle" not in rem, sorted(rem))
        kept = ST.get(sb["id"]) if sb else {}
        ok("B ... and a starred graph keeps what it was starred with, as it did",
           sb is not None and kept.get("same") == sb["same"] and
           {m["label"]: m["group"] for m in kept["movies"]}.get("dish 7") == "Controls" and
           kept["movies"] == sb["movies"], kept.get("same"))
        cw.move_group_step("Vehicle", -1)
        ok("B Move up jumps over the locked experiment",
           cw.group_order() == ["Vehicle", "Cell line A", "Drug screen"], cw.group_order())
        QInputDialog.getText = staticmethod(lambda *a, **k: ("Day 2", True))
        cw.btn_new.click()
        drop_movies(cw, [9], cw._gfolders["Day 2"])
        ok("B a new experiment, a movie dragged into it",
           cw.group_order() == ["Vehicle", "Cell line A", "Drug screen", "Day 2"] and
           inside(cw, "Day 2") == [9] and headers(cw)[-1] == (0, NONE), headers(cw))
        ok("B still nothing that needs a sub-experiment is offered",
           not cw.has_subs() and b.line_options() == LINES4 and cw.cmb_mode.count() == 3
           and cw.tree.columnWidth(CW.COL_USE) == 64)
    finally:
        QInputDialog.getText = orig
        cw.close()
    pr = CW.load_prefs()
    text = json.dumps(pr, ensure_ascii=False)
    ok("B the file: group_names / group_locks are lists of names, groups a dict of names",
       pr.get("group_names") == ["Vehicle", "Cell line A", "Drug screen", "Day 2"] and
       pr.get("group_locks") == ["Cell line A"] and plain_json(pr.get("groups")) and
       set(pr["groups"].values()) == {"Vehicle", "Cell line A", "Drug screen", "Day 2"},
       (pr.get("group_names"), pr.get("group_locks")))
    ok("B ... no separator anywhere in it, no 'sub' in the saved graph, Show as 4.4 wrote it",
       "\u203a" not in text and "sub" not in (pr.get("builder_spec") or {}) and
       (pr.get("view") or {}).get("mode") == "dishes", (pr.get("view") or {}).get("mode"))


# ------------------------------------------------------------ C: a nested file
def part_c():
    print("\n=== C) a nested file: tolerant loader, round trip ===", flush=True)
    three = "Cell line A" + SEP + "Day 1" + SEP + "morning"
    lone = "Stock plate" + SEP + "Only sub"
    empty = "Drug screen" + SEP + "Empty one"
    messy = prefs_of(["Drug screen", DS1, DS2, "Controls", three, empty], ["Controls", DS1],
                     d1=DS1, d2=DS1, d3=DS2, d4="Drug screen", d5=three, d6=lone,
                     d7="Controls")
    want = [(0, "Drug screen"), (1, "Dose 1"), (1, "Dose 2"), (1, "Empty one"),
            (0, "Controls"), (0, "Cell line A"), (1, "Day 1" + SEP + "morning"),
            (0, "Stock plate"), (1, "Only sub"), (0, NONE)]
    names = ["Drug screen", DS1, DS2, empty, "Controls", "Cell line A", three, "Stock plate",
             lone]
    cw = fresh(messy)
    try:
        ok("C the rows: experiments, each with its sub-experiments one level in",
           headers(cw) == want, headers(cw))
        ok("C a sub-experiment whose experiment is not listed makes that experiment exist "
           "(where the sub-experiment was)", cw.group_order() ==
           ["Drug screen", "Controls", "Cell line A", "Stock plate"] and
           cw.sub_order("Stock plate") == [lone] and cw.sub_order("Cell line A") == [three])
        ok("C more than one separator: the first part is the experiment, the row shows the "
           "rest", cw._gfolders[three].text(CW.COL_LABEL) == "Day 1" + SEP + "morning" and
           cw._gfolders[three].parent() is cw._gfolders["Cell line A"])
        ok("C a listed sub-experiment that holds no movie is there too",
           cw.sub_order("Drug screen") == [DS1, DS2, empty] and inside(cw, empty) == [])
        ok("C inside an experiment: its sub-experiments first, then its own movies",
           kids(cw, "Drug screen") == [("G", "Dose 1"), ("G", "Dose 2"), ("G", "Empty one"),
                                       ("M", "dish 4")] and
           kids(cw, DS1) == [("M", "dish 1"), ("M", "dish 2")], kids(cw, "Drug screen"))
        ok("C every movie inside (group_movies) and directly inside (group_members)",
           len(cw.group_movies("Drug screen")) == 4 and inside(cw, "Drug screen") == [4]
           and inside(cw, DS1) == [1, 2] and len(cw.group_movies(DS1)) == 2)
        ok("C a lock on a sub-experiment is ignored (there is none); the experiment's is "
           "kept", cw._locked == {"Controls"} and cw.is_locked("Controls") and
           not cw.is_locked(DS1) and cw._gfolders[DS1].icon(CW.COL_CELLS).isNull() and
           not cw._gfolders["Controls"].icon(CW.COL_CELLS).isNull(), cw._locked)
        drop_movies(cw, [8], cw._gfolders[DS2])
        ok("C a movie dragged onto a sub-experiment is in it", inside(cw, DS2) == [3, 8])
        rows0 = headers(cw)
    finally:
        cw.close()
    pr = CW.load_prefs()
    ok("C saved: every experiment and sub-experiment, each sub-experiment after its "
       "experiment", pr.get("group_names") == names, pr.get("group_names"))
    ok("C saved: the lock of the experiment only", pr.get("group_locks") == ["Controls"],
       pr.get("group_locks"))
    ok("C the file holds only strings and lists as before (groups: a dict of names)",
       plain_json(pr.get("group_names")) and plain_json(pr.get("group_locks")) and
       plain_json(pr.get("groups")) and pr["groups"].get(key(8)) == DS2)
    as_flat = {g: sorted(k for k, v in pr["groups"].items() if v == g)
               for g in pr["group_names"]}
    ok("C read as flat names (as 4.4 does) nothing is lost: every movie's experiment is one "
       "of the listed names", set(pr["groups"].values()) <= set(pr["group_names"]) and
       sum(len(v) for v in as_flat.values()) == len(pr["groups"]) and
       as_flat[DS1] and as_flat[lone])
    cw = again()
    try:
        ok("C loaded again: the same rows", headers(cw) == rows0 == want, headers(cw))
        ok("C ... the same movies in them", inside(cw, DS1) == [1, 2] and
           inside(cw, DS2) == [3, 8] and inside(cw, "Drug screen") == [4] and
           inside(cw, three) == [5] and inside(cw, lone) == [6] and inside(cw, "Controls") == [7])
        ok("C with a sub-experiment the choices that need one are offered",
           cw.has_subs() and cw.builder.line_options() == LINES5 and
           [cw.cmb_mode.itemData(i) for i in range(cw.cmb_mode.count())] == MODES5)
    finally:
        cw.close()


# ------------------------------------------------------------------ D: the list
def part_d():
    print("\n=== D) the list: rows, ticks, counts, folding ===", flush=True)
    cw = fresh(nested_prefs())
    try:
        sf, gf = cw._gfolders[DS1], cw._gfolders["Drug screen"]
        ok("D a sub-experiment's row: its own name, bold, one level in, no lock",
           sf.text(CW.COL_LABEL) == "Dose 1" and sf.font(CW.COL_LABEL).bold() and
           sf.parent() is gf and sf.icon(CW.COL_CELLS).isNull() and
           not gf.icon(CW.COL_CELLS).isNull() and gf.font(CW.COL_LABEL).bold())
        ok("D ... it has a tick box, can be dragged and takes dropped movies",
           bool(sf.flags() & Qt.ItemIsUserCheckable) and bool(sf.flags() & Qt.ItemIsDragEnabled)
           and bool(sf.flags() & Qt.ItemIsDropEnabled))
        ok("D ... and hover texts (name, tick box, count)",
           "sub-experiment of" in sf.toolTip(CW.COL_LABEL) and "Drug screen" in
           sf.toolTip(CW.COL_LABEL) and "sub-experiment" in sf.toolTip(CW.COL_USE) and
           "in this sub-experiment" in sf.toolTip(CW.COL_LINE), sf.toolTip(CW.COL_LINE))
        ok("D nothing ticked: the counts at both levels (an experiment counts every movie "
           "inside)", count(cw, "Drug screen") == "0 of 4 ticked" and count(cw, DS1) ==
           "0 of 2 ticked" and count(cw, DS2) == "0 of 1 ticked" and
           "sub-experiments included" in gf.toolTip(CW.COL_LINE) and
           "in this experiment," in cw._gfolders["Controls"].toolTip(CW.COL_LINE),
           (count(cw, "Drug screen"), gf.toolTip(CW.COL_LINE)))
        tick(cw, [1])
        ok("D one movie of a sub-experiment ticked: both levels partly ticked",
           count(cw, DS1) == "1 of 2 ticked" and state(cw, DS1) == Qt.PartiallyChecked and
           count(cw, "Drug screen") == "1 of 4 ticked" and
           state(cw, "Drug screen") == Qt.PartiallyChecked and state(cw, DS2) == Qt.Unchecked,
           (count(cw, DS1), count(cw, "Drug screen")))
        cw._gfolders[DS1].setCheckState(CW.COL_USE, Qt.Checked)      # a click on its tick box
        cw.wait_loaded()
        pump(3)
        ok("D ticking a sub-experiment ticks its movies (and only them)",
           ticked(cw) == [1, 2] and state(cw, DS1) == Qt.Checked and
           count(cw, DS1) == "2 of 2 ticked" and count(cw, "Drug screen") == "2 of 4 ticked"
           and state(cw, "Drug screen") == Qt.PartiallyChecked, ticked(cw))
        cw._gfolders["Drug screen"].setCheckState(CW.COL_USE, Qt.Checked)
        cw.wait_loaded()
        pump(3)
        ok("D ticking an experiment ticks everything inside, its sub-experiments included",
           ticked(cw) == [1, 2, 3, 4] and state(cw, "Drug screen") == Qt.Checked and
           state(cw, DS1) == Qt.Checked and state(cw, DS2) == Qt.Checked and
           count(cw, "Drug screen") == "4 of 4 ticked", ticked(cw))
        cw._gfolders[DS2].setCheckState(CW.COL_USE, Qt.Unchecked)
        pump(3)
        ok("D unticking one sub-experiment: the experiment is partly ticked",
           ticked(cw) == [1, 2, 4] and state(cw, DS2) == Qt.Unchecked and
           state(cw, "Drug screen") == Qt.PartiallyChecked and
           count(cw, "Drug screen") == "3 of 4 ticked", ticked(cw))
        cw._gfolders["Drug screen"].setCheckState(CW.COL_USE, Qt.Unchecked)
        pump(3)
        ok("D unticking the experiment unticks everything inside",
           ticked(cw) == [] and state(cw, DS1) == Qt.Unchecked and
           count(cw, "Drug screen") == "0 of 4 ticked")
        # ---- folding
        cw._gfolders[DS1].setExpanded(False)
        cw._gfolders["Controls"].setExpanded(False)
        cw._rebuild_tree()
        ok("D folded rows stay folded when the list is made again - both levels",
           not cw._gfolders[DS1].isExpanded() and not cw._gfolders["Controls"].isExpanded()
           and cw._gfolders[DS2].isExpanded() and cw._gfolders["Drug screen"].isExpanded())
        cw.move_group_step("Controls", -1)
        tick(cw, [3, 5])
        ok("D ... and when an experiment is moved or movies are ticked",
           not cw._gfolders[DS1].isExpanded() and not cw._gfolders["Controls"].isExpanded()
           and cw._gfolders[DS2].isExpanded() and
           cw.group_order() == ["Drug screen", "Controls", "Cell line A"])
        cw.rename_group("Drug screen", "Screen 1")
        s1 = CW.join_name("Screen 1", "Dose 1")
        ok("D a renamed experiment's rows are as open as they were",
           not cw._gfolders[s1].isExpanded() and cw._gfolders["Screen 1"].isExpanded() and
           cw._gfolders[CW.join_name("Screen 1", "Dose 2")].isExpanded())
        cw._gfolders["Cell line A"].setExpanded(False)
        new = cw.demote_group("Cell line A")
        cw._gfolders["Controls"].setExpanded(True)
        ok("D a demoted experiment's row too", new == CW.join_name("Controls", "Cell line A")
           and not cw._gfolders[new].isExpanded())
        cw.promote_group(new)
        cw.rename_group("Screen 1", "Drug screen")
        # ---- nothing cut off at 1366 x 768
        cw.tree.expandAll()
        tick(cw, [1, 2, 3, 5])
        pump(4, 0.02)
        ind = cw.tree.indentation()
        ok("D the tick column is one level wider, so a movie two levels in keeps its whole "
           "tick box", cw.tree.columnWidth(CW.COL_USE) == CW.USE_WIDTH + ind and
           cw.tree.visualRect(cw.tree.indexFromItem(cw._items[row_of(cw, 1)], CW.COL_USE))
           .width() >= 20,
           (cw.tree.columnWidth(CW.COL_USE), ind))
        bold = QFont(cw.tree.font())
        bold.setBold(True)
        fm = QFontMetrics(bold)
        cut = []
        for g, it in cw._gfolders.items():
            for col in (CW.COL_LABEL, CW.COL_LINE):
                r = cw.tree.visualRect(cw.tree.indexFromItem(it, col))
                if fm.horizontalAdvance(it.text(col)) + 8 > r.width():
                    cut.append((g, col, it.text(col), r.width()))
        ok("D no name and no count of an experiment / sub-experiment is cut off (1366 x 768)",
           not cut and cw.width() == 1366 and cw.height() == 768, cut)
        ok("D the list has no scroll bar sideways",
           not cw.tree.horizontalScrollBar().isVisible())
        cw.tree.clearSelection()
        cw.tree.setCurrentItem(cw._gfolders[DS1])
        pump(4, 0.02)
        p = shot(cw, "list")
        ok(f"D screenshot {p.name}", p.stat().st_size > 5000)
    finally:
        cw.close()


# ------------------------------------------------------------------ E: the menus
def part_e():
    print("\n=== E) the right-click menus ===", flush=True)
    pr = nested_prefs()
    pr["group_names"].append("Day 2")
    pr["group_locks"] = ["Day 2"]
    cw = fresh(pr)
    try:
        m = cw.context_menu(cw._gfolders["Cell line A"])
        ok("E an experiment: its entries, exactly", menu_texts(m) ==
           ["Rename 'Cell line A'...", "Colour...", "Move up", "Move down", "Lock position", "-",
            'Demote into "Drug screen"', "Put inside", "New sub-experiment...", "-",
            "Delete 'Cell line A'", "New experiment..."], menu_texts(m))
        a = find_action(m, "Demote into")
        ok("E 'Demote into \"<the one above>\"' can be clicked and shows its key (Tab)",
           a.isEnabled() and a.shortcut().toString() == "Tab" and
           a.isShortcutVisibleInContextMenu() and "Tab" in a.toolTip() and
           "Drug screen" in a.toolTip(), a.toolTip())
        put = find_action(m, "Put inside").menu()
        ok("E 'Put inside': the other experiments", menu_texts(put) ==
           ["Drug screen", "Controls", "Day 2"] and put.isEnabled(), menu_texts(put))
        ok("E 'Delete' is greyed while it holds movies, and says so",
           not find_action(m, "Delete").isEnabled() and
           "movies" in find_action(m, "Delete").toolTip())
        ok("E every entry has a hover text", no_tip(m) == [], no_tip(m))
        m = cw.context_menu(cw._gfolders["Drug screen"])
        a = find_action(m, "Demote into")
        ok("E the first experiment, one with sub-experiments: 'Demote' greyed, the hover "
           "says why", a.text() == "Demote into the experiment above" and not a.isEnabled()
           and "sub-experiments" in a.toolTip() and
           not find_action(m, "Put inside").menu().isEnabled() and
           "sub-experiments" in find_action(m, "Put inside").toolTip(), a.toolTip())
        ok("E ... every entry has a hover text", no_tip(m) == [], no_tip(m))
        m = cw.context_menu(cw._gfolders["Day 2"])
        a = find_action(m, "Demote into")
        ok("E a locked experiment: 'Demote' greyed (unlock it first); empty: 'Delete' can "
           "be clicked", not a.isEnabled() and "unlock" in a.toolTip() and
           find_action(m, "Unlock position") is not None and
           find_action(m, "Delete").isEnabled() and no_tip(m) == [], a.toolTip())
        # ---- a sub-experiment
        m = cw.context_menu(cw._gfolders[DS1])
        ok("E a sub-experiment: its entries, exactly (no lock, no 'New sub-experiment')",
           menu_texts(m) == ["Promote to an experiment", "Put inside", "Rename 'Dose 1'...",
                             "Colour...", "Move up", "Move down", "Delete 'Dose 1'"],
           menu_texts(m))
        a = find_action(m, "Promote")
        ok("E 'Promote to an experiment' shows its keys (Shift+Tab)",
           a.isEnabled() and a.shortcut().toString() == "Shift+Tab" and
           a.isShortcutVisibleInContextMenu() and "Shift+Tab" in a.toolTip(), a.toolTip())
        ok("E its 'Put inside': the other experiments; Move up greyed for the first one",
           menu_texts(find_action(m, "Put inside").menu()) ==
           ["Cell line A", "Controls", "Day 2"] and not find_action(m, "Move up").isEnabled()
           and find_action(m, "Move down").isEnabled() and
           not find_action(m, "Delete").isEnabled())
        ok("E ... every entry has a hover text", no_tip(m) == [], no_tip(m))
        m.ensurePolished()
        m.adjustSize()
        p = shot(m, "menu")
        ok(f"E screenshot {p.name}", p.stat().st_size > 1500)
        # ---- a movie
        cw.tree.clearSelection()
        m = cw.context_menu(cw._items[row_of(cw, 9)])
        ok("E a movie: the entries it had", menu_texts(m) ==
           ["Use an older analysis", "Open in analysis", "Show in folder", "-",
            "Rename in the graph...", "Colour...", "Move to experiment",
            "Remove from the list"], menu_texts(m))
        mv = find_action(m, "Move to experiment").menu()
        ok("E 'Move to experiment': the experiments, their sub-experiments one level in",
           menu_texts(mv) == ["Drug screen", CW.SUB_INDENT + "Dose 1", CW.SUB_INDENT + "Dose 2",
                              "Cell line A", "Controls", "Day 2", NONE, "-",
                              "New experiment..."] and len(CW.SUB_INDENT) >= 4, menu_texts(mv))
        ok("E ... every entry has a hover text", no_tip(m) == [], no_tip(m))
        find_action(mv, CW.SUB_INDENT + "Dose 2").trigger()
        pump()
        ok("E picking a sub-experiment there moves the movie into it", inside(cw, DS2) == [3, 9])
        m = cw.context_menu(None)
        ok("E empty space: New experiment..., Untick all - each with a hover text",
           menu_texts(m) == ["New experiment...", "Untick all"] and no_tip(m) == [])
        # ---- the entries do what they say
        m = cw.context_menu(cw._gfolders["Cell line A"])
        find_action(find_action(m, "Put inside").menu(), "Controls").trigger()
        pump()
        ca = CW.join_name("Controls", "Cell line A")
        ok("E 'Put inside' > Controls: it is a sub-experiment of Controls now",
           cw.sub_order("Controls") == [ca] and inside(cw, ca) == [5, 6] and
           "Cell line A" not in cw.group_order(), cw.group_order())
        m = cw.context_menu(cw._gfolders[ca])
        find_action(m, "Promote").trigger()
        pump()
        ok("E 'Promote to an experiment': an experiment again, right after Controls",
           cw.group_order() == ["Drug screen", "Controls", "Cell line A", "Day 2"] and
           inside(cw, "Cell line A") == [5, 6] and cw.sub_order("Controls") == [],
           cw.group_order())
        m = cw.context_menu(cw._gfolders["Controls"])
        find_action(m, "Demote into").trigger()
        pump()
        ok("E 'Demote into \"Drug screen\"': the last sub-experiment of the one above",
           cw.sub_order("Drug screen") == [DS1, DS2, CW.join_name("Drug screen", "Controls")]
           and inside(cw, CW.join_name("Drug screen", "Controls")) == [7], cw.group_order())
    finally:
        cw.close()


# ------------------------------------------- F: demote, promote, rename, delete
def part_f():
    print("\n=== F) demote, promote, rename, delete, order ===", flush=True)
    pr = prefs_of(["Drug screen", DS1, DS2, "Cell line A", "Controls", "Dose 1"],
                  d1=DS1, d2=DS1, d3=DS2, d4="Drug screen", d5="Cell line A", d6="Cell line A",
                  d7="Controls", d8="Dose 1")
    cw = fresh(pr)
    orig = QInputDialog.getText
    try:
        tick(cw, [5])
        dsa = CW.join_name("Drug screen", "Cell line A")
        new = cw.demote_group("Cell line A")
        ok("F demote: the experiment becomes the last sub-experiment of the one above",
           new == dsa and cw.group_order() == ["Drug screen", "Controls", "Dose 1"] and
           cw.sub_order("Drug screen") == [DS1, DS2, dsa], (new, cw.group_order()))
        ok("F ... its movies and ticks follow, its row is the selected one",
           inside(cw, dsa) == [5, 6] and ticked(cw) == [5] and
           cw.tree.currentItem() is cw._gfolders[dsa] and
           kids(cw, "Drug screen")[:3] == [("G", "Dose 1"), ("G", "Dose 2"),
                                           ("G", "Cell line A")], kids(cw, "Drug screen"))
        ok("F ... a calm line says where it is now and how to take it out again",
           "Cell line A is now a sub-experiment of Drug screen" in cw.last_said and
           "Shift+Tab" in cw.last_said and "Promote" in cw.last_said, cw.last_said)
        n2 = cw.put_group_inside("Dose 1", "Drug screen")
        ok("F a name that is used there already: never merged, ' (2)' is added",
           n2 == DS1 + " (2)" and inside(cw, DS1) == [1, 2] and inside(cw, n2) == [8] and
           cw.sub_order("Drug screen") == [DS1, DS2, dsa, n2] and
           cw._gfolders[n2].text(CW.COL_LABEL) == "Dose 1 (2)", (n2, cw.sub_order("Drug screen")))
        ok("F ... and the line says which name it got, and why",
           "It is called 'Dose 1 (2)' there, because 'Dose 1' was taken" in cw.last_said,
           cw.last_said)
        p1 = cw.promote_group(n2)
        ok("F promote: an experiment of its own, right after the one it was in",
           p1 == "Dose 1 (2)" and cw.group_order() == ["Drug screen", "Dose 1 (2)", "Controls"]
           and inside(cw, p1) == [8] and cw.tree.currentItem() is cw._gfolders[p1],
           (p1, cw.group_order()))
        ok("F ... a calm line says so", "Dose 1 (2) is an experiment of its own now" in
           cw.last_said and "was taken" not in cw.last_said, cw.last_said)
        cw.rename_group("Dose 1 (2)", "Dose 2")
        p2 = cw.promote_group(DS2)
        ok("F promote onto a name an experiment has: ' (2)', the two stay apart",
           p2 == "Dose 2 (2)" and cw.group_order() ==
           ["Drug screen", "Dose 2 (2)", "Dose 2", "Controls"] and inside(cw, p2) == [3] and
           inside(cw, "Dose 2") == [8] and cw.sub_order("Drug screen") == [DS1, dsa],
           (p2, cw.group_order()))
        # ---- what cannot be done, and why
        before = (cw.group_order(), cw.sub_order("Drug screen"))
        ok("F an experiment with sub-experiments cannot be demoted (the reason says so)",
           cw.demote_group("Drug screen") is None and
           "sub-experiments" in cw.demote_problem("Drug screen") and
           cw.put_group_inside("Drug screen", "Controls") is None)
        cw.move_group("Controls", 0)
        ok("F the first experiment cannot be demoted: none above it",
           cw.group_order()[0] == "Controls" and cw.demote_group("Controls") is None and
           "first experiment" in cw.demote_problem("Controls") and
           cw.demote_problem("Controls", "Dose 2") == "", cw.demote_problem("Controls"))
        cw.set_locked("Dose 2", True)
        ok("F a locked experiment is not demoted or put inside until it is unlocked",
           cw.demote_group("Dose 2") is None and "unlock" in cw.demote_problem("Dose 2") and
           cw.put_group_inside("Dose 2", "Controls") is None)
        cw.set_locked("Dose 2", False)
        ok("F a sub-experiment is not demoted, an experiment not promoted, nothing into "
           "itself", cw.demote_group(DS1) is None and cw.promote_group("Controls") is None and
           cw.put_group_inside("Controls", "Controls") is None and
           cw.put_group_inside(DS1, "Drug screen") is None and
           cw.put_group_inside("Controls", "no such experiment") is None)
        cw.move_group("Controls", 3)
        ok("F ... and none of that changed anything",
           (cw.group_order(), cw.sub_order("Drug screen")) == before, cw.group_order())
        q = cw.put_group_inside(dsa, "Controls")
        ok("F 'Put inside' moves a sub-experiment into another experiment",
           q == CW.join_name("Controls", "Cell line A") and inside(cw, q) == [5, 6] and
           cw.sub_order("Drug screen") == [DS1] and cw.sub_order("Controls") == [q], q)
        # ---- rename: an experiment with sub-experiments
        cw.set_group_colour("Drug screen", "#AA3377")
        cw.set_group_colour(DS1, "#228833")
        cw.set_locked("Drug screen", True)
        place = cw.group_order().index("Drug screen")
        cw.rename_group("Drug screen", "Screen 1")
        s1 = CW.join_name("Screen 1", "Dose 1")
        ok("F renaming an experiment renames the stored names of its sub-experiments",
           cw.group_order().index("Screen 1") == place and cw.sub_order("Screen 1") == [s1]
           and "Drug screen" not in cw._all_groups() and DS1 not in cw._all_groups(),
           cw._all_groups())
        ok("F ... the movies follow at both levels",
           inside(cw, s1) == [1, 2] and inside(cw, "Screen 1") == [4] and
           cw._gfolders[s1].text(CW.COL_LABEL) == "Dose 1")
        rem = CW.load_remembered()
        ok("F ... the colours follow (in the window and remembered for the new names)",
           cw._group_colours.get("Screen 1") == "#AA3377" and
           cw._group_colours.get(s1) == "#228833" and "Drug screen" not in cw._group_colours
           and DS1 not in cw._group_colours and rem.get("screen 1") == "#AA3377" and
           rem.get(s1.lower()) == "#228833", cw._group_colours)
        ok("F ... and the lock", cw.is_locked("Screen 1") and not cw.is_locked("Drug screen"))
        # ---- rename: a sub-experiment (its own name)
        calls = []
        QInputDialog.getText = staticmethod(
            lambda *a, **k: calls.append((a[1], k.get("text"))) or ("Low dose", True))
        cw.tree.setCurrentItem(cw._gfolders[s1])
        cw._rename_group()
        low = CW.join_name("Screen 1", "Low dose")
        ok("F renaming a sub-experiment: the box shows its own name; it stays in its "
           "experiment", calls == [("Rename sub-experiment", "Dose 1")] and
           cw.sub_order("Screen 1") == [low] and inside(cw, low) == [1, 2] and
           cw._group_colours.get(low) == "#228833", (calls, cw.sub_order("Screen 1")))
        QInputDialog.getText = staticmethod(lambda *a, **k: ("High \u203a dose", True))
        cw.tree.setCurrentItem(cw._gfolders[low])
        cw._rename_group()
        high = CW.join_name("Screen 1", "High > dose")
        ok("F a typed › becomes a plain > (it never makes a third level)",
           cw.sub_order("Screen 1") == [high] and CW.split_name(high) ==
           ("Screen 1", "High > dose") and inside(cw, high) == [1, 2], cw.sub_order("Screen 1"))
        cw.rename_group(high, "Low")
        cw.rename_group(CW.join_name("Screen 1", "Low"), s1)
        ok("F rename_group on a sub-experiment takes its own name (or its full name)",
           cw.sub_order("Screen 1") == [s1] and inside(cw, s1) == [1, 2] and
           cw._group_colours.get(s1) == "#228833", cw.sub_order("Screen 1"))
        cw.set_group_colour("Dose 2", "#EE6677")
        d = cw.demote_group("Dose 2")
        ok("F a demoted experiment keeps its colour (remembered for its new name too)",
           d == CW.join_name("Dose 2 (2)", "Dose 2") and cw._group_colours.get(d) == "#EE6677"
           and "Dose 2" not in cw._group_colours and
           CW.load_remembered().get(d.lower()) == "#EE6677", (d, cw._group_colours))
        # ---- new sub-experiment: the real box
        QInputDialog.getText = orig
        g3, seen = with_box(lambda: cw._new_sub("Screen 1"), "Dose \u203a 3")
        d3 = CW.join_name("Screen 1", "Dose > 3")
        ok("F 'New sub-experiment...': the box asks for its name, in which experiment",
           seen.get("title") == "New sub-experiment" and "Screen 1" in seen.get("label", "")
           and seen.get("text") == "", seen)
        ok("F ... its hover text says why › is not kept",
           "\u203a" in seen.get("ed_tip", "") and "sub-experiment" in seen.get("ed_tip", "")
           and "\u203a" in seen.get("tip", ""), seen.get("ed_tip"))
        ok("F ... the new one is empty, the last of its experiment, selected; the typed › "
           "became >", g3 == d3 and cw.sub_order("Screen 1") == [s1, d3] and
           inside(cw, d3) == [] and cw.tree.currentItem() is cw._gfolders[d3] and
           cw._gfolders["Screen 1"].isExpanded(), (g3, cw.sub_order("Screen 1")))
        QInputDialog.getText = staticmethod(lambda *a, **k: ("Dose 1", True))
        c1 = cw._new_sub("Controls")
        ok("F the same own name may be used under two experiments",
           c1 == CW.join_name("Controls", "Dose 1") and c1 in cw.sub_order("Controls") and
           s1 in cw.sub_order("Screen 1") and
           cw._gfolders[c1].text(CW.COL_LABEL) == cw._gfolders[s1].text(CW.COL_LABEL) == "Dose 1")
        ok("F no sub-experiment inside a sub-experiment",
           cw._new_sub(s1) is None and cw._new_sub("no such experiment") is None)
        QInputDialog.getText = staticmethod(lambda *a, **k: ("Dose 4", True))
        d4 = cw._new_sub("Screen 1")
        QInputDialog.getText = staticmethod(lambda *a, **k: ("Day \u203a 2", True))
        day = cw._new_group()
        QInputDialog.getText = staticmethod(lambda *a, **k: ("never made", False))
        ok("F 'New experiment...': a typed › becomes > too; Cancel makes nothing",
           day == "Day > 2" and "Day > 2" in cw.group_order() and cw._new_group() is None and
           cw._new_sub("Screen 1") is None and "never made" not in cw._all_groups())
        # ---- delete
        del BOXES[:]
        ok("F delete: not while it holds movies (a calm box says so)",
           cw.delete_group("Screen 1") is False and len(BOXES) == 1 and "movies" in BOXES[0]
           and cw.delete_group(q) is False and "Screen 1" in cw.group_order(), BOXES)
        cw.set_groups({row_of(cw, 7): ""}, ask=False)
        del BOXES[:]
        ok("F delete: not while it holds sub-experiments (no movie of its own left)",
           inside(cw, "Controls") == [] and cw.delete_group("Controls") is False and
           len(BOXES) == 1 and "sub-experiments" in BOXES[0] and
           "sub-experiments" in cw.delete_problem("Controls"), BOXES)
        m = cw.context_menu(cw._gfolders["Controls"])
        ok("F ... its 'Delete' entry is greyed and the hover says so",
           not find_action(m, "Delete").isEnabled() and
           "sub-experiments" in find_action(m, "Delete").toolTip())
        m = cw.context_menu(cw._gfolders[c1])
        ok("F an empty sub-experiment: 'Delete' can be clicked",
           find_action(m, "Delete").isEnabled() and cw.delete_problem(c1) == "")
        find_action(m, "Delete").trigger()
        pump()
        ok("F ... and it is gone; an empty experiment without sub-experiments too",
           c1 not in cw._all_groups() and cw.sub_order("Controls") == [q] and
           cw.delete_group("Day > 2") is True and "Day > 2" not in cw._all_groups())
        # ---- the order of sub-experiments (Screen 1 is locked: only ITS place is)
        ok("F sub-experiments in the order they were made",
           cw.sub_order("Screen 1") == [s1, d3, d4] and cw.is_locked("Screen 1"))
        ok("F Move up / Move down inside the experiment",
           not cw.can_move_group(s1, -1) and cw.can_move_group(s1, 1) and
           cw.move_group_step(s1, 1) and cw.sub_order("Screen 1") == [d3, s1, d4] and
           cw.move_group_step(s1, 1) and cw.sub_order("Screen 1") == [d3, d4, s1] and
           not cw.can_move_group(s1, 1) and not cw.move_group_step(s1, 1),
           cw.sub_order("Screen 1"))
        drag_row(cw, s1, cw._gfolders[d3], upper=True)
        ok("F dragging its row onto the upper half of another: before it",
           cw.sub_order("Screen 1") == [s1, d3, d4], cw.sub_order("Screen 1"))
        drag_row(cw, s1, cw._gfolders[d4], upper=False)
        ok("F ... onto the lower half: after it",
           cw.sub_order("Screen 1") == [d3, d4, s1], cw.sub_order("Screen 1"))
        drag_row(cw, d4, cw._gfolders["Screen 1"], upper=False)
        ok("F ... onto its experiment's own row: first",
           cw.sub_order("Screen 1") == [d4, d3, s1], cw.sub_order("Screen 1"))
        drag_row(cw, d4, cw._items[row_of(cw, 4)], upper=True)
        ok("F ... onto a movie of its experiment: last",
           cw.sub_order("Screen 1") == [d3, s1, d4], cw.sub_order("Screen 1"))
        tops0 = cw.group_order()
        drag_row(cw, d3, cw._gfolders["Controls"], upper=True)
        drag_row(cw, d3, cw._gfolders[q], upper=True)
        ok("F ... onto another experiment (or its sub-experiment): it stays where it is - a "
           "drag never changes the nesting", cw.sub_order("Screen 1") == [d3, s1, d4] and
           cw.group_order() == tops0 and cw.sub_order("Controls") == [q])
        cw.set_locked("Screen 1", False)
        last = cw.group_order()[-1]
        drag_row(cw, "Screen 1", cw._gfolders[last], upper=False)
        ok("F dragging an experiment's row moves its sub-experiments with it",
           cw.group_order()[-1] == "Screen 1" and cw.sub_order("Screen 1") == [d3, s1, d4] and
           kids(cw, "Screen 1") == [("G", "Dose > 3"), ("G", "Dose 1"), ("G", "Dose 4"),
                                    ("M", "dish 4")] and headers(cw)[-1] == (0, NONE),
           (cw.group_order(), kids(cw, "Screen 1")))
        # ---- movies
        drop_movies(cw, [9], cw._gfolders[d3])
        drop_movies(cw, [10, 11], cw._items[row_of(cw, 9)])
        ok("F movies dropped on a sub-experiment's row, and on a movie inside it, go into it",
           inside(cw, d3) == [9, 10, 11] and
           kids(cw, d3) == [("M", "dish 9"), ("M", "dish 10"), ("M", "dish 11")], kids(cw, d3))
        drop_movies(cw, [11], cw._gfolders["Screen 1"])
        drop_movies(cw, [10], cw._items[row_of(cw, 4)])
        ok("F ... on the experiment's row, or on a movie directly in it: directly into it",
           inside(cw, "Screen 1") == [4, 10, 11] and inside(cw, d3) == [9],
           inside(cw, "Screen 1"))
        names0, rows0 = cw._all_groups(), headers(cw)
    finally:
        QInputDialog.getText = orig
        cw.close()
    pr = CW.load_prefs()
    ok("F saved: the names in the list's order; only strings and lists as before",
       pr.get("group_names") == names0 and plain_json(pr.get("group_names")) and
       plain_json(pr.get("group_locks")) and plain_json(pr.get("groups")) and
       set(pr["groups"].values()) <= set(names0), pr.get("group_names"))
    cw = again()
    try:
        ok("F loaded again: the same rows", headers(cw) == rows0, headers(cw))
    finally:
        cw.close()


# ------------------------------------------------------------------ G: the keys
def part_g():
    print("\n=== G) Tab / Shift+Tab ===", flush=True)
    cw = fresh(nested_prefs())
    try:
        cw.activateWindow()
        cw.tree.setFocus()
        pump(4)
        fw = QApplication.focusWidget()
        ok("G (the list has the focus)", fw is cw.tree or fw is None, type(fw).__name__)
        dsa = CW.join_name("Drug screen", "Cell line A")
        cw.tree.setCurrentItem(cw._gfolders["Cell line A"])
        press(cw, Qt.Key_Tab)
        ok("G Tab on an experiment's row demotes it into the one above",
           cw.sub_order("Drug screen") == [DS1, DS2, dsa] and inside(cw, dsa) == [5, 6] and
           cw.group_order() == ["Drug screen", "Controls"] and
           cw.tree.currentItem() is cw._gfolders[dsa], cw.group_order())
        ok("G ... a calm line says what the key did and which key takes it out again",
           "is now a sub-experiment of Drug screen" in cw.last_said and
           "Shift+Tab" in cw.last_said, cw.last_said)
        press(cw, Qt.Key_Backtab, Qt.ShiftModifier)
        ok("G Shift+Tab on a sub-experiment's row promotes it (right after its experiment)",
           cw.group_order() == ["Drug screen", "Cell line A", "Controls"] and
           cw.sub_order("Drug screen") == [DS1, DS2] and inside(cw, "Cell line A") == [5, 6]
           and cw.tree.currentItem() is cw._gfolders["Cell line A"], cw.group_order())
        cw.tree.setCurrentItem(cw._gfolders["Cell line A"])
        press(cw, Qt.Key_Tab, Qt.ShiftModifier | Qt.NoModifier)
        ok("G (Shift held with the Tab key is Shift+Tab too: an experiment stays as it is)",
           cw.group_order() == ["Drug screen", "Cell line A", "Controls"] and
           "experiment already" in cw.last_said, cw.last_said)
        all0 = cw._all_groups()
        cw.tree.setCurrentItem(cw._gfolders["Drug screen"])
        cw.say("")
        del BOXES[:]
        press(cw, Qt.Key_Tab)
        ok("G Tab where it cannot be done: nothing changes, a calm line says why",
           cw._all_groups() == all0 and "sub-experiments" in cw.last_said and not BOXES,
           (cw.last_said, BOXES))
        cw.tree.setCurrentItem(cw._gfolders[DS1])
        press(cw, Qt.Key_Tab)
        ok("G Tab on a sub-experiment's row: it is one already (two levels only)",
           cw._all_groups() == all0 and "sub-experiment already" in cw.last_said, cw.last_said)
        ok("G list_tab says whether the key was used: a header row yes",
           cw.list_tab(False) is True and cw._all_groups() == all0)
        cw.tree.setCurrentItem(cw._items[row_of(cw, 1)])
        ok("G ... a movie's row no - it keeps the usual Tab",
           cw.list_tab(False) is False and cw.list_tab(True) is False)
        press(cw, Qt.Key_Tab)
        press(cw, Qt.Key_Backtab, Qt.ShiftModifier)
        ok("G Tab / Shift+Tab on a movie's row change nothing in the list",
           cw._all_groups() == all0 and inside(cw, DS1) == [1, 2])
        cw.tree.setCurrentItem(cw._gfolders[""])
        ok("G 'Not in an experiment' and no row: the usual Tab", cw.list_tab(False) is False)
        cw.tree.clearSelection()
        cw.tree.setCurrentItem(None)
        ok("G ... (no row)", cw.list_tab(False) is False and cw.list_tab(True) is False)
        # another widget has the focus: the key is not the list's
        other = cw.builder.ed
        cw.show_page("graphs")
        other.setFocus()
        pump(3)
        real = QApplication.focusWidget() is other
        saved = CW.QApplication
        if not real:                     # (no real focus here: say so to the list's code)
            class _App:
                focusWidget = staticmethod(lambda: other)
                activeModalWidget = staticmethod(lambda: None)
            CW.QApplication = _App
        try:
            cw.tree.setCurrentItem(cw._gfolders["Controls"])
            if real:
                other.setFocus()
                pump(2)
            press(cw, Qt.Key_Tab)
        finally:
            CW.QApplication = saved
        ok("G while another box has the focus Tab is not the list's (nothing is demoted)",
           cw._all_groups() == all0 and cw.group_order() ==
           ["Drug screen", "Cell line A", "Controls"], (real, cw.group_order()))
        cw.tree.setFocus()
        pump(2)
        cw.tree.setCurrentItem(cw._gfolders["Controls"])
        press(cw, Qt.Key_Tab, Qt.ControlModifier)
        ok("G Ctrl+Tab is left alone", cw._all_groups() == all0)
    finally:
        cw.close()


# ------------------------------------------------------------------ H: the graphs
def part_h():
    print("\n=== H) graphs: one line per sub-experiment / experiment ===", flush=True)
    pr = prefs_of(["Drug screen", DS1, DS2, "Cell line A", CA1, CA2, "Controls"],
                  d1=DS1, d2=DS1, d3=DS2, d4=DS2, d5="Drug screen", d6=CA1, d7=CA2,
                  d8="Controls")
    cw = fresh(pr)
    try:
        b = cw.builder
        ok("H with a sub-experiment 'One line per' also offers 'sub-experiment' (after "
           "'movie')", b.line_options() == LINES5 and
           [b.cmb_line.itemText(i) for i in range(b.cmb_line.count())] == LINES5 and
           all(b.cmb_line.itemData(i, Qt.ToolTipRole) for i in range(b.cmb_line.count())),
           b.line_options())
        ok("H ... and Show the two 'Sub-experiments: ...' choices, each with a hover text",
           [cw.cmb_mode.itemData(i) for i in range(cw.cmb_mode.count())] == MODES5 and
           [cw.cmb_mode.itemText(i) for i in (3, 4)] ==
           ["Sub-experiments: mean of movies", "Sub-experiments: all cells pooled"] and
           all(cw.cmb_mode.itemData(i, Qt.ToolTipRole) for i in range(5)))
        tick(cw, [1, 2, 3, 4, 5, 8, 9])
        cw.show_page("graphs")
        pick_line(cw, "experiment")
        res, got = graph_lines(cw)
        ok("H one line per experiment: the TOP experiment, every movie inside pooled (its "
           "sub-experiments included); a movie in none is its own line",
           got == {"Drug screen": [1, 2, 3, 4, 5], "Controls": [8], "dish 9": [9]} and
           means_ok(res) and not b.spec().sub and "sub" not in b.spec().to_dict(), got)
        ok("H ... 50 cells in that line", any(g.label == "Drug screen (n = 50)"
                                              for g in res.groups), [g.label for g in res.groups])
        ok("H 'sub-experiment' can be chosen", pick_line(cw, "sub-experiment") and
           b.cmb_line.currentText() == "sub-experiment")
        res, got = graph_lines(cw)
        ok("H one line per sub-experiment; a movie directly in an experiment counts for that "
           "experiment's own line; a movie in none stays its own line",
           got == {"Dose 1": [1, 2], "Dose 2": [3, 4], "Drug screen": [5], "Controls": [8],
                   "dish 9": [9]} and means_ok(res), got)
        d = b.spec().to_dict()
        ok("H the graph: split by experiment with 'sub' set; the sentence says 'per "
           "sub-group', the star's name 'per sub-experiment'",
           b.spec().split == "group" and b.spec().sub and d.get("sub") is True and
           ", per sub-group" in b.sentence() and "per sub-experiment" in cw.star_title() and
           "sub-group" not in cw.star_title() and G.split_text(b.spec()) == "sub-group" and
           GB.line_key(b.spec()) == GB.SUB_KEY, (b.sentence(), cw.star_title()))
        back = G.GraphSpec.from_dict(json.loads(json.dumps(d)))
        ok("H saved and read again it is the same graph", back == b.spec() and back.sub)
        cw.set_group_colour(DS2, "#AA3377")
        res, got = graph_lines(cw)
        col = {name_of(g.label): g.colour.lower() for g in res.groups}
        ok("H a sub-experiment's own colour is its line's colour", col.get("Dose 2") == "#aa3377",
           col)
        # ---- two sub-experiments share an own name
        tick(cw, [1, 2, 3, 4, 5, 6, 8, 9])
        res, got = graph_lines(cw)
        ok("H two sub-experiments with the same own name: every sub-experiment's line shows "
           "the full name", got == {DS1: [1, 2], DS2: [3, 4], "Drug screen": [5], CA1: [6],
                                    "Controls": [8], "dish 9": [9]} and means_ok(res), got)
        col = {name_of(g.label): g.colour.lower() for g in res.groups}
        ok("H ... its colour is still its own", col.get(DS2) == "#aa3377", col)
        ok("H ... in the table ('Condition / group') and the summary ('Group') too",
           {r[1] for r in res.table()[1:]} == set(got) and
           {name_of(r[0]) for r in res.summary_table()[1:]} == set(got))
        f = b.export_work(str(OUT / "files" / "per_sub.prism"), "prism")()
        ok("H ... and in the Prism file's data sets",
           prism_sets(f)[0] == [g.label for g in res.groups] and
           any(t.startswith(DS1 + " (n = ") for t in prism_sets(f)[0]), prism_sets(f)[0])
        ok("H sub_labels: own names when they are all different, else the full names",
           cw.sub_labels([row_of(cw, n) for n in (1, 3, 5, 9)]) ==
           {DS1: "Dose 1", DS2: "Dose 2", "Drug screen": "Drug screen", "dish 9": "dish 9"}
           and cw.sub_labels([row_of(cw, n) for n in (1, 6)]) == {DS1: DS1, CA1: CA1})
        # ---- rules that filter on experiment
        ok("H an experiment rule's values: each experiment, then its sub-experiments",
           b.text_values("group") == ["Cell line A", CA1, "Controls", "dish 9", "Drug screen",
                                      DS1, DS2], b.text_values("group"))
        base = b.spec()

        def with_rule(text, op="="):
            b.set_spec(replace(base, filters=(G.Filter(kind="group", op=op, text=text),)))
            return sorted({int(c.run_name.split()[-1]) for c in graph_lines(cw)[0].cells})
        ok("H a rule on an experiment takes everything inside it",
           with_rule("Drug screen") == [1, 2, 3, 4, 5] and with_rule("drug SCREEN") ==
           [1, 2, 3, 4, 5], with_rule("Drug screen"))
        ok("H a rule on a sub-experiment takes that sub-experiment",
           with_rule(DS1) == [1, 2] and with_rule(CA1) == [6], with_rule(DS1))
        ok("H ... and 'is not' leaves it out",
           with_rule(DS1, "!=") == [3, 4, 5, 6, 8, 9] and
           with_rule("Drug screen", "!=") == [6, 8, 9], with_rule(DS1, "!="))
        b.set_spec(base)
        # ---- the typed sentence
        s_sub = b.sentence()
        pick_line(cw, "experiment")
        s_top = b.sentence()
        b.set_sentence(s_top.replace("per group", "per sub-experiment"))
        ok("H typed 'per sub-experiment': one line per sub-experiment",
           b.spec().sub and b.spec().split == "group" and
           b.cmb_line.currentText() == "sub-experiment", b.sentence())
        b.set_sentence(s_top)
        top_ok = not b.spec().sub and b.cmb_line.currentText() == "experiment"
        b.set_sentence(s_sub)
        ok("H typed 'per group' is per experiment; the sentence shown gives its graph back",
           top_ok and b.spec().sub and b.spec() == replace(base, sub=True), b.sentence())
        # ---- Averages & kinetics
        tick(cw, [1, 2, 3, 4, 5, 8, 9])
        cw.show_page("average")
        cw.set_mode("subdishes")
        pump(3)
        subs = [("Dose 1", [1, 2]), ("Dose 2", [3, 4]), ("Drug screen", [5]),
                ("Controls", [8]), ("dish 9", [9])]
        lines = cw.current()[0]
        ok("H Show 'Sub-experiments: mean of movies': one line per sub-experiment, own names",
           [x.label for x in lines] == [n for n, _d in subs] and
           [x.n_dishes for x in lines] == [2, 2, 1, 1, 1], [x.label for x in lines])
        ok("H ... the arithmetic is the experiments' (mean of movie means), number for number",
           same_lines(lines, ref_lines(cw, subs, "dishes")) and cw.mode() == "dishes" and
           cw.shown_mode() == "subdishes" and cw.level() == "sub")
        ok("H ... the star's name says it", "sub-experiments (mean of movie means)" in
           cw.star_title(), cw.star_title())
        cw.set_mode("subpooled")
        pump(2)
        lines = cw.current()[0]
        ok("H Show 'Sub-experiments: all cells pooled': the same lines, every cell",
           same_lines(lines, ref_lines(cw, subs, "pooled")) and cw.mode() == "pooled" and
           [x.n for x in lines] == [20, 20, 10, 10, 10], [x.n for x in lines])
        tops_ = [("Drug screen", [1, 2, 3, 4, 5]), ("Controls", [8]), ("dish 9", [9])]
        cw.set_mode("dishes")
        pump(2)
        ok("H 'Experiments: mean of movies' pools by the top experiment (5 movies)",
           same_lines(cw.current()[0], ref_lines(cw, tops_, "dishes")) and cw.level() == "top"
           and cw.group_labels() == {})
        cw.set_mode("pooled")
        pump(2)
        ok("H 'Experiments: all cells pooled' too (50 cells)",
           same_lines(cw.current()[0], ref_lines(cw, tops_, "pooled")) and
           cw.current()[0][0].n == 50)
        # two sub-experiments share an own name: the full names, everywhere
        tick(cw, [1, 2, 3, 4, 5, 6, 8, 9])
        cw.set_mode("subdishes")
        pump(3)
        full = [(DS1, [1, 2]), (DS2, [3, 4]), ("Drug screen", [5]), (CA1, [6]),
                ("Controls", [8]), ("dish 9", [9])]
        lines, cols, comp, q, _w = cw.current()
        ok("H the same own name twice: the lines show the full names",
           same_lines(lines, ref_lines(cw, full, "dishes")), [x.label for x in lines])
        rows = C.table_rows(lines, q, comp)
        ok("H ... the table's 'Group' cells too", rows[0][0] == "Group" and
           list(dict.fromkeys(r[0] for r in rows[1:])) == [n for n, _d in full])
        ok("H the sub-experiment's own colour is used on this page too",
           cols[1].lower() == "#aa3377" and len(cols) == len(lines), cols)
        cw.save_in_background(str(OUT / "files"), "per_sub_average", formats=["prism", "csv"])
        cw.wait_exports()
        pump(3)
        saved = [Path(f) for f in (cw.saved or [])]
        pz = [f for f in saved if f.suffix == ".prism"]
        sets = prism_sets(pz[0]) if pz else []
        ok("H saved: the Prism file's data sets are named by them",
           bool(sets) and len(sets[0]) == len(full) and
           all(t.startswith(n) for t, (n, _d) in zip(sets[0], full)), sets[:1])
        cs = [f for f in saved if f.suffix == ".csv"]
        text = "\n".join(f.read_text(encoding="utf-8-sig") for f in cs)
        ok("H saved: the tables hold the full names", bool(cs) and DS1 in text and CA1 in text,
           [f.name for f in saved])
        # ---- the Show box at 1366 x 768
        fm = cw.cmb_mode.fontMetrics()
        need = max(fm.horizontalAdvance(t) for _k, t in CW.MODES + CW.SUB_MODES)
        ok("H the Show box shows its longest entry whole; no scroll bar in the settings",
           cw.cmb_mode.width() >= need + 24 and cw.cmb_mode.maximumWidth() >= need + 24 and
           not cw._settings_scroll.horizontalScrollBar().isVisible() and
           not cw._settings_scroll.verticalScrollBar().isVisible(),
           (cw.cmb_mode.width(), need))
        pump(4, 0.02)
        p = shot(cw, "averages")
        ok(f"H screenshot {p.name}", p.stat().st_size > 5000)
        # ---- remembered
        cw.set_mode("subpooled")
        cw.show_page("graphs")
        pick_line(cw, "sub-experiment")
        pump(3)
    finally:
        cw.close()
    pr = CW.load_prefs()
    ok("H remembered: Show's choice and the graph (with 'sub')",
       (pr.get("view") or {}).get("mode") == "subpooled" and
       (pr.get("builder_spec") or {}).get("sub") is True and
       (pr.get("builder_spec") or {}).get("split") == "group", (pr.get("view") or {}).get("mode"))
    cw = again()
    try:
        b = cw.builder
        cw.wait_loaded()
        pump(3)
        ok("H next time: the same choices are shown",
           cw.shown_mode() == "subpooled" and b.spec() is not None and b.spec().sub and
           b.cmb_line.currentText() == "sub-experiment" and ticked(cw) == [1, 2, 3, 4, 5, 6, 8, 9],
           (cw.shown_mode(), ticked(cw)))
        # ---- no sub-experiment left: the choices go, what was chosen falls back
        made = [cw.promote_group(s) for s in (DS1, DS2, CA1, CA2)]
        pump(3)
        ok("H every sub-experiment promoted: none left",
           not cw.has_subs() and made == ["Dose 1", "Dose 2", "Dose 1 (2)", "Day 2"] and
           cw.group_order() == ["Drug screen", "Dose 2", "Dose 1", "Cell line A", "Day 2",
                                "Dose 1 (2)", "Controls"], (made, cw.group_order()))
        ok("H ... 'One line per' and Show are what they were before 4.5",
           b.line_options() == LINES4 and
           [b.cmb_line.itemText(i) for i in range(b.cmb_line.count())] == LINES4 and
           [cw.cmb_mode.itemData(i) for i in range(cw.cmb_mode.count())] == MODES3 and
           cw.tree.columnWidth(CW.COL_USE) == 64, b.line_options())
        res, got = graph_lines(cw)
        ok("H ... the graph is one line per experiment now, Show the experiments' way",
           not b.spec().sub and b.spec().split == "group" and "sub" not in b.spec().to_dict()
           and b.cmb_line.currentText() == "experiment" and cw.shown_mode() == "pooled" and
           got == {"Dose 1": [1, 2], "Dose 2": [3, 4], "Drug screen": [5], "Dose 1 (2)": [6],
                   "Controls": [8], "dish 9": [9]} and means_ok(res), (cw.shown_mode(), got))
        # the same movies as flat experiments: the lines a sub-experiment gave
        tick(cw, [1, 2, 3, 4, 5, 8, 9])
        cw.show_page("average")
        cw.set_mode("dishes")
        pump(3)
        ok("H flat experiments of the same movies give the lines the sub-experiments gave",
           same_lines(cw.current()[0], ref_lines(
               cw, [("Drug screen", [5]), ("Dose 2", [3, 4]), ("Dose 1", [1, 2]),
                    ("Controls", [8]), ("dish 9", [9])], "dishes")),
           [x.label for x in cw.current()[0]])
        cw.set_mode("subdishes")
        ok("H a 'Sub-experiments' choice asked for when there is none: the experiments' one",
           cw.shown_mode() == "dishes" and cw.mode() == "dishes")
        new = cw.demote_group("Dose 2")
        ok("H a sub-experiment again: the choices are back",
           new == DS2 and cw.has_subs() and b.line_options() == LINES5 and
           cw.cmb_mode.count() == 5 and cw.tree.columnWidth(CW.COL_USE) == 64 +
           cw.tree.indentation())
    finally:
        cw.close()


# ---------------------------------------------------------------- I: the stars
def part_i():
    print("\n=== I) starred graphs: the nesting comes back; they follow a renamed / moved "
          "name ===", flush=True)
    clear_stars()
    pr = prefs_of(["Drug screen", DS1, DS2, "Controls"],
                  d1=DS1, d2=DS1, d3=DS2, d4=DS2, d5="Drug screen", d8="Controls")
    cw = fresh(pr)

    def star_groups(sid):
        return {m["label"]: m["group"] for m in ST.get(sid)["movies"]}

    def opened(sid):
        info = cw.open_star(sid)
        cw.wait_loaded()
        cw.wait_exports()
        pump(4)
        return info

    def flatten():
        """The movies are taken out of the sub-experiments, which are then deleted."""
        cw.set_groups({row_of(cw, 1): "Controls", row_of(cw, 2): "Controls", row_of(cw, 3): "",
                       row_of(cw, 4): "", row_of(cw, 5): "Controls"}, ask=False)
        done = cw.delete_group(DS1) and cw.delete_group(DS2)
        pump(3)
        return done
    try:
        b = cw.builder
        tick(cw, [1, 2, 3, 4, 5])
        cw.show_page("graphs")
        pick_line(cw, "sub-experiment")
        cw.set_group_colour(DS1, "#228833")
        res, got0 = graph_lines(cw)
        table0, spec0 = res.table(), b.spec().to_dict()
        lines0 = [(g.label, g.colour.lower(), [float(v) for v in g.y]) for g in res.groups]
        s1 = cw.star_now()
        groups0 = {"dish 1": DS1, "dish 2": DS1, "dish 3": DS2, "dish 4": DS2,
                   "dish 5": "Drug screen"}
        ok("I starred: the graph (one line per sub-experiment) and each movie's stored name",
           s1 is not None and s1["view"]["spec"].get("sub") is True and
           s1["view"]["line"] == "sub-experiment" and "per sub-experiment" in s1["name"] and
           star_groups(s1["id"]) == groups0 and s1["group_colours"].get(DS1) == "#228833",
           s1 and s1["name"])
        ok("I ... the star's file holds strings for them, as before",
           all(isinstance(m["group"], str) for m in ST.load()[0]["movies"]))
        cw.show_page("average")
        cw.set_mode("subdishes")
        pump(3)
        avg0 = [(x.label, x.n_dishes, np.array(x.y)) for x in cw.current()[0]]
        s2 = cw.star_now()
        ok("I the averages page starred with Show 'Sub-experiments: mean of movies'",
           s2 is not None and s2["view"].get("mode") == "subdishes" and
           "sub-experiments (mean of movie means)" in s2["name"], s2 and s2["name"])
        cw.set_mode("runs")
        cw.show_page("graphs")
        b.settle()
        pump(2)
        # ---- the stars follow a renamed / moved name
        cw.rename_group("Drug screen", "Screen 1")
        t1, t2 = CW.join_name("Screen 1", "Dose 1"), CW.join_name("Screen 1", "Dose 2")
        st = ST.get(s1["id"])
        ok("I a renamed experiment: the stars follow, its sub-experiments' stored names too",
           star_groups(s1["id"]) == {"dish 1": t1, "dish 2": t1, "dish 3": t2, "dish 4": t2,
                                     "dish 5": "Screen 1"} and
           set(star_groups(s2["id"]).values()) == {t1, t2, "Screen 1"}, star_groups(s1["id"]))
        ok("I ... the colour kept for it too, and the star's fingerprint",
           st["group_colours"].get(t1) == "#228833" and DS1 not in st["group_colours"] and
           st["same"] != s1["same"] and st["same"] == ST.identity(
               st["page"], st["view"], st["movies"], st["group_colours"]), st["group_colours"])
        b.settle()
        pump(2)
        twice = cw.star_now()
        ok("I ... so the same graph is still not starred twice",
           twice is not None and twice["id"] == s1["id"] and ST.count() == 2 and
           cw.last_said.startswith("Already starred"), cw.last_said)
        cw.rename_group("Screen 1", "Drug screen")
        st = ST.get(s1["id"])
        ok("I renamed back: the stars are as they were",
           star_groups(s1["id"]) == groups0 and st["same"] == s1["same"] and
           st["group_colours"] == s1["group_colours"], star_groups(s1["id"]))
        made = cw.promote_group(DS2)
        ok("I a promoted sub-experiment: the stars follow (their movies are in the "
           "experiment now)", made == "Dose 2" and star_groups(s1["id"]) ==
           dict(groups0, **{"dish 3": "Dose 2", "dish 4": "Dose 2"}), star_groups(s1["id"]))
        opened(s1["id"])
        res, got = graph_lines(cw)
        ok("I ... opening the star does not undo it: it stays an experiment, the graph has "
           "its lines", cw.group_order() == ["Drug screen", "Dose 2", "Controls"] and
           cw.sub_order("Drug screen") == [DS1] and inside(cw, "Dose 2") == [3, 4] and
           got == got0 and b.spec().to_dict() == spec0, (cw.group_order(), got))
        back = cw.put_group_inside("Dose 2", "Drug screen")
        ok("I put inside again: the stars follow back", back == DS2 and
           star_groups(s1["id"]) == groups0 and cw.sub_order("Drug screen") == [DS1, DS2],
           star_groups(s1["id"]))
        # ---- the movies are taken out, the sub-experiments deleted; then the star is opened
        done = flatten()
        tick(cw, [8, 9])
        pump(3)
        ok("I (the movies taken out, the sub-experiments deleted: everything is flat)",
           done and not cw.has_subs() and b.line_options() == LINES4 and
           cw.cmb_mode.count() == 3 and all(lvl == 0 for lvl, _t in headers(cw)) and
           inside(cw, "Controls") == [1, 2, 5, 8], headers(cw))
        ok("I ... the stars keep what they were starred with (no name was changed)",
           star_groups(s1["id"]) == groups0 and ST.get(s1["id"])["same"] == s1["same"])
        del BOXES[:]
        info = opened(s1["id"])
        res, got = graph_lines(cw)
        ok("I Open: the sub-experiments are back, in their order, with their movies in them",
           cw.has_subs() and cw.sub_order("Drug screen") == [DS1, DS2] and
           inside(cw, DS1) == [1, 2] and inside(cw, DS2) == [3, 4] and
           inside(cw, "Drug screen") == [5] and (1, "Dose 1") in headers(cw) and
           (1, "Dose 2") in headers(cw) and info.get("wanted") == 5, headers(cw))
        ok("I Open: its movies (and only they) are ticked; a calm line, no box",
           ticked(cw) == [1, 2, 3, 4, 5] and cw.last_star_info.get("shown") == 5 and
           not BOXES and cw.last_said.startswith("Opened "), (ticked(cw), cw.last_said))
        ok("I Open: the same graph - one line per sub-experiment, the same lines",
           b.spec().to_dict() == spec0 and b.cmb_line.currentText() == "sub-experiment" and
           got == got0 and b.line_options() == LINES5, got)
        ok("I Open: the same numbers and colours, number for number",
           res.table() == table0 and
           [(g.label, g.colour.lower(), [float(v) for v in g.y]) for g in res.groups] == lines0,
           [g.label for g in res.groups])
        ok("I a movie the star does not hold stays where it was",
           inside(cw, "Controls") == [8] and cw._groups.get(row_of(cw, 9), "") == "")
        # ---- the averages star
        done = flatten()
        ok("I (flat again)", done and not cw.has_subs() and cw.cmb_mode.count() == 3)
        opened(s2["id"])
        lines = cw.current()[0]
        ok("I Open the averages star: nesting back, Show 'Sub-experiments: mean of movies'",
           cw.has_subs() and cw.page() == "average" and cw.shown_mode() == "subdishes" and
           cw.sub_order("Drug screen") == [DS1, DS2], (cw.page(), cw.shown_mode()))
        ok("I ... the same lines, number for number",
           len(lines) == len(avg0) and all(
               x.label == lab and x.n_dishes == n and np.array_equal(x.y, y, equal_nan=True)
               for x, (lab, n, y) in zip(lines, avg0)), [x.label for x in lines])
    finally:
        cw.close()
    cw = again()
    try:
        ok("I next time the list is as the star left it (the movies' names are remembered)",
           cw.has_subs() and inside(cw, DS1) == [1, 2] and inside(cw, DS2) == [3, 4] and
           (1, "Dose 1") in headers(cw), headers(cw))
    finally:
        cw.close()


def main():
    make_all()
    for part in (part_a, part_b, part_c, part_d, part_e, part_f, part_g, part_h, part_i):
        try:
            part()
        except Exception as e:                                     # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"{part.__name__} ran to its end", False, f"{type(e).__name__}: {e}")
        for w in list(APP.topLevelWidgets()):
            if isinstance(w, CompareWindow) and w.isVisible():
                w.close()
        pump(3)
    total = N[0] + len(FAILS)
    print(f"\n{N[0]} / {total} checks passed", flush=True)
    for p in SHOT_FILES:
        print(f"screenshot: {p}", flush=True)
    if FAILS:
        print("FAILED:", flush=True)
        for f in FAILS:
            print(f"  - {f}", flush=True)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
