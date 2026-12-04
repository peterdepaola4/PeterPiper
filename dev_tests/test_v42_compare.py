"""
Developer test (not shipped): PeterPiper 4.2 - the Compare window's left side,
'Your experiments' (one row per movie, its best analysis, background loading).

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v42_compare.py

Synthetic saved runs only (real tracked .npz files written with roifile.save_roi_file
and recorded in the run index of a fresh PETERPIPER_HOME) - no lab data.

A) history.best_analysis: newest SAVE > newest export > newest autosave; a kind that
   is not known comes last; ties (same kind and time) never depend on the order the
   files were found in; empty list -> None.
B) one row per movie: 30 run files of 24 movies -> 24 rows, each showing its best
   analysis; 'loading…' while a ticked movie loads, then its number of cells; the
   other details (date, kind + note, user, analyses count, file) in the row's hover;
   only four columns (tick, movie, cell line, cells); no 'List' menu, two buttons.
C) right-click a movie: 'Use an older analysis ▸' (date, kind, note; the one used
   ticked, the best marked), 'Open in analysis', 'Show in folder'; picking an older
   analysis swaps the row (tick kept, the run loaded), remembered in a new window,
   and dropped again when a newer analysis of the movie is saved.
D) experiments: New experiment (empty), drag movies onto it (the tree's own drop),
   rename (by the dialog and rename_group), delete only when empty, tick a whole
   experiment / single movies, 'Not in an experiment' for the rest.
E) background loading: ticking never waits (slow reads simulated: the UI thread's
   heartbeat keeps beating, the window's constructor returns at once); the graph
   panel gets set_runs() incrementally and set_loading(n) down to 0; a run read
   before comes from memory instantly (no 'loading…'); a file that cannot be read:
   unticked, "can't read" with the reason in its hover - no box.
F) 'One line per': set_line_options(movie, experiment, cell line, all pooled) at
   start; RunData.name = movie, .group = experiment, .condition = cell line.
G) old saved state (a 4.1 compare_window.json: groups by path / fingerprint, group
   names, ticked runs, sort, column order / hidden / widths, splitter sizes, page,
   plus odd values) loads without errors: experiments, ticks and dividers come back.
H) 'Averages & kinetics' still works on the ticked movies: one line per movie, per
   experiment (mean of movie means, n = movies), pooled; a kinetics dot plot.
I) no window scroll bars at 1366 x 768, dark and light; screenshots in _out/shots.
T) timings with 30 saved runs: window open, time to the first plot, all loaded;
   reopening (from memory).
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
OUT = REPO / "_out" / "v42_compare"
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

from PySide6.QtCore import QPoint, Qt, QTimer                          # noqa: E402
from PySide6.QtWidgets import (QApplication, QInputDialog, QMessageBox,  # noqa: E402
                               QPushButton)

APP = QApplication.instance() or QApplication(sys.argv)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))

from peterpiper import compare as C                                    # noqa: E402
from peterpiper import history                                         # noqa: E402
from peterpiper.gui import comparewin as CW                            # noqa: E402
from peterpiper.gui.comparewin import CompareWindow                    # noqa: E402

CompareWindow.ASK_UNKNOWN = False
N = [0]
FAILS = []
TIMES = {}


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


def wait_for(cond, timeout=30.0):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.002)
    return bool(cond())


# ------------------------------------------------------------ synthetic run files
DATA = OUT / "data"


def make_run_file(path, movie, kind, saved, seed, n_cells=40, T=121, note="", user="",
                  fp=None, excl=()):
    """A real tracked run file (what SAVE / an export / an autosave writes), small."""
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
    rise = np.clip((np.arange(T) - 10) / 30.0, 0, 1)[:, None, None]
    mean = base * (1 + 0.5 * rise * rng.random((1, len(chans), n_cells))) + \
        rng.normal(0, 2, (T, len(chans), n_cells))
    M = Measurements(mean=mean.astype(float), background=np.full((T, len(chans)), 20.0),
                     area_px=np.full((T, n_cells), 36.0),
                     n_saturated=np.zeros((T, len(chans), n_cells), np.int32),
                     quality=np.ones((T, n_cells)), channels=chans, roi_mode="nucleus")
    track = {"rois": {"nucleus": grid}, "meas": {"nucleus": M}, "redrawn": {}}
    fp = fp or {"quick": f"fp-{movie}", "size": 1000 + len(movie)}
    state = {"v2": True, "cells": [{"nucleus": True} for _k in range(n_cells)],
             "excl": {"nucleus": list(excl)}, "channels": chans, "baseline": 5,
             "exp": {"seconds_per_frame": 30.0}, "nd2": f"{movie}.nd2",
             "nd2_path": str(DATA / f"{movie}.nd2"), "fingerprint": fp, "kind": kind,
             "saved": saved, "note": note, "user": user, "version": "4.2.0",
             "app": "PeterPiper", "seed": int(seed)}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    used = save_roi_file(path, anchors, None, (400, 400), 0, state,
                         {"nucleus": anchors}, track)
    return str(used)


def record(path):
    from peterpiper.roifile import read_summary
    s = read_summary(path)
    history.record_run("", path, s)
    return s


# 24 movies; six of them analysed more than once (30 files in all)
MOVIES = [f"dish {i}" for i in range(1, 25)]
EXTRA = {       # movie -> [(kind, saved, note)] of its analyses (first = the plain one)
    "dish 1": [("session", "2026-11-03T10:00:00", ""), ("saved", "2026-11-01T09:00:00",
                                                       "final, after drift fix")],
    "dish 2": [("session", "2026-11-05T10:00:00", ""), ("export", "2026-11-02T10:00:00", "")],
    "dish 3": [("session", "2026-11-01T10:00:00", ""), ("session", "2026-11-04T10:00:00", "")],
    "dish 4": [("saved", "2026-11-01T10:00:00", "first try"),
               ("saved", "2026-11-03T10:00:00", "second try"),
               ("export", "2026-11-06T10:00:00", "")],
    "dish 5": [("export", "2026-11-02T10:00:00", ""), ("export", "2026-11-02T10:00:00", "")],
}
FILES = {}       # movie -> [paths]


def make_all():
    seed = 1
    for m in MOVIES:
        an = EXTRA.get(m, [("saved", f"2026-10-{(MOVIES.index(m) % 28) + 1:02d}T12:00:00",
                            "")])
        FILES[m] = []
        for j, (kind, saved, note) in enumerate(an):
            sub = {"session": "PeterPiper_sessions", "export": f"Export_2026-11-0{j + 1}_10-00-00",
                   "saved": ""}[kind]
            name = f"{m.replace(' ', '_')}_{'session' if kind == 'session' else 'ROIs'}_{j}.npz"
            p = DATA / f"OUTPUT_{m.replace(' ', '_')}" / "Ana" / sub / name
            FILES[m].append(make_run_file(p, m, kind, saved, seed, note=note, user="Ana",
                                          n_cells=30 + (seed % 15)))
            seed += 1
    n = sum(len(v) for v in FILES.values())
    for v in FILES.values():
        for p in v:
            record(p)
    return n


# ------------------------------------------------------------------ helpers
def new_window():
    cw = CompareWindow()
    cw.setWindowState(Qt.WindowNoState)
    cw.resize(1366, 768)
    return cw


def row_of(cw, movie):
    """The shown path of a movie (by name)."""
    for p in cw._paths:
        if cw._nd2.get(p, "") == f"{movie}.nd2":
            return p
    return None


def menu_texts(menu):
    out = []
    for a in menu.actions():
        if a.isSeparator():
            continue
        out.append(a.text())
    return out


def find_action(menu, text):
    for a in menu.actions():
        if a.text().startswith(text):
            return a
    return None


def scroll_problems(cw):
    from PySide6.QtWidgets import QAbstractScrollArea, QGraphicsView
    bad = []
    for s in cw.findChildren(QAbstractScrollArea):
        if not s.isVisible() or s.window() is not cw or s is cw.tree or \
                isinstance(s, QGraphicsView) or s.parent() is cw.tree:
            continue
        v, h = s.verticalScrollBar().maximum(), s.horizontalScrollBar().maximum()
        if v or h:
            bad.append(f"{type(s).__name__} v={v} h={h}")
    if cw.tree.horizontalScrollBar().maximum():
        bad.append("run list: sideways scroll bar")
    return bad


# ---------------------------------------------------------------- A
def part_a():
    print("\n=== A) best analysis ===", flush=True)
    B = history.best_analysis
    runs = [dict(path="a", kind="session", saved="2026-11-05T10:00:00"),
            dict(path="b", kind="export", saved="2026-11-04T10:00:00"),
            dict(path="c", kind="saved", saved="2026-11-01T10:00:00"),
            dict(path="d", kind="saved", saved="2026-11-02T10:00:00")]
    ok("A newest SAVE wins over newer exports and autosaves", B(runs) == "d", B(runs))
    ok("A no save: the newest export", B(runs[:2]) == "b")
    ok("A only autosaves: the newest autosave",
       B([dict(path="x", kind="session", saved="2026-11-01T10:00:00"),
          dict(path="y", kind="session", saved="2026-11-03T10:00:00")]) == "y")
    ok("A a kind that is not known comes last (even when newer)",
       B([dict(path="old", kind="session", saved="2026-01-01T00:00:00"),
          dict(path="odd", kind="", saved="2027-01-01T00:00:00")]) == "old")
    ok("A missing / odd save times: still a choice",
       B([dict(path="p1", kind="saved", saved=""), dict(path="p2", kind="saved",
                                                         saved="not a date")]) in ("p1", "p2"))
    tie = [dict(path="E:/runs/b_ROIs.npz", kind="export", saved="2026-11-02T10:00:00"),
           dict(path="E:/runs/a_ROIs.npz", kind="export", saved="2026-11-02T10:00:00")]
    ok("A ties (same kind and time): the same choice whatever the order",
       B(tie) == B(list(reversed(tie))) == "E:/runs/a_ROIs.npz", B(tie))
    ok("A empty -> None", B([]) is None and B(None) is None)
    from peterpiper import celllines as CL
    ok("A a dish number is not a cell line ('dish 16' is not L6); 'L6 cells', 'U20S' still are",
       CL.match("dish 16") is None and CL.match("L6 cells").name == "L6 myoblasts" and
       CL.match("U20S dish 3").name == "U2OS" and CL.match("hek293t_1").name == "HEK293T")


# ---------------------------------------------------------------- B / C
def part_b(n_files):
    print("\n=== B) one row per movie ===", flush=True)
    cw = new_window()
    try:
        cw.show()
        pump(4)
        ok(f"B {n_files} run files of {len(MOVIES)} movies -> {len(MOVIES)} rows",
           len(cw._paths) == len(MOVIES) and len(cw._cells) == n_files,
           (len(cw._paths), len(cw._cells)))
        best = {m: row_of(cw, m) for m in EXTRA}
        ok("B the best analysis is shown: a SAVE over a newer autosave",
           best["dish 1"] == FILES["dish 1"][1], best["dish 1"])
        ok("B ... an export over a newer autosave", best["dish 2"] == FILES["dish 2"][1])
        ok("B ... the newest of two autosaves", best["dish 3"] == FILES["dish 3"][1])
        ok("B ... the newest SAVE over two others (one a newer export)",
           best["dish 4"] == FILES["dish 4"][1])
        ok("B ... two exports saved at the same time: the same one every time (by path)",
           best["dish 5"] == FILES["dish 5"][0], best["dish 5"])
        hdr = cw.tree.header()
        shown = [c for c in range(hdr.count()) if not hdr.isSectionHidden(c)]
        ok("B four columns: tick, movie, cell line, cells",
           sorted(shown) == sorted(CW.SHOWN) and
           [hdr.logicalIndex(v) for v in range(hdr.count())
            if not hdr.isSectionHidden(hdr.logicalIndex(v))] == list(CW.SHOWN),
           shown)
        tip = cw._cells[best["dish 1"]][CW.COL_LABEL].toolTip()
        ok("B the details are the row's hover: kind + note, date, user, analyses, file",
           "Saved: final, after drift fix" in tip and "1 Nov 2026" in tip and "by Ana" in tip
           and "2 analyses" in tip and "File:" in tip, tip[:300])
        ok("B the cell count before loading (from the file's summary)",
           cw._cells[best["dish 4"]][CW.COL_CELLS].text().isdigit())
        btns = [b.text() for b in cw.findChildren(QPushButton) if b.isVisible()
                and b.window() is cw and b.text()]
        ok("B the list has two buttons (New experiment, More ▾) - no List / Groups / "
           "Output files menus", "New experiment" in btns and "More ▾" in btns and
           not any(t in btns for t in ("List ▾", "Groups ▾", "Output files ▾",
                                       "Add runs ▾", "Open in analysis")), btns)
        cw.menu_more.aboutToShow.emit()
        more = menu_texts(cw.menu_more)
        ok("B 'More ▾' keeps the rest reachable",
           all(t in more for t in ("Add a run file...", "Find my movies in a folder...",
                                   "My data is in...", "Untick all", "Every saved file...")),
           more)
        # tick one: 'loading…' at once, then the number of included cells
        slow = slow_loads(0.4)
        try:
            p = best["dish 6"] if "dish 6" in best else row_of(cw, "dish 6")
            t0 = time.perf_counter()
            cw._use(p).setCheckState(Qt.Checked)
            dt = (time.perf_counter() - t0) * 1000
            ok(f"B ticking returns at once ({dt:.0f} ms) with 'loading…' on the row",
               dt < 150 and cw._cells[p][CW.COL_CELLS].text() == CW.LOADING, dt)
            ok("B ... then its number of included cells",
               wait_for(lambda: p in cw._runs) and wait_for(
                   lambda: cw._cells[p][CW.COL_CELLS].text().isdigit()),
               cw._cells[p][CW.COL_CELLS].text())
        finally:
            slow()
        part_c(cw, best)
    finally:
        cw.close()
    cw = new_window()
    try:
        p = row_of(cw, "dish 1")
        ok("C the older analysis chosen is remembered (a new window shows it)",
           p == FILES["dish 1"][0], p)
        # a newer analysis is saved: the best one is used again
        newer = make_run_file(DATA / "OUTPUT_dish_1" / "Ana" / "dish_1_ROIs_new.npz", "dish 1",
                              "saved", "2026-11-20T10:00:00", 999, note="newest")
        record(newer)
    finally:
        cw.close()
    cw = new_window()
    try:
        p = row_of(cw, "dish 1")
        ok("C a newer analysis saved since: the movie shows it (the old choice dropped)",
           p == newer, p)
        FILES["dish 1"].append(newer)
    finally:
        cw.close()


def slow_loads(seconds):
    """Make every run read take this long (a slow drive). Returns the undo."""
    orig = C.load_run

    def slow(path):
        time.sleep(seconds)
        return orig(path)
    C.load_run = slow
    C.forget_runs()

    def undo():
        C.load_run = orig
    return undo


def part_c(cw, best):
    print("\n=== C) right-click: older analysis, open, show in folder ===", flush=True)
    p = best["dish 1"]
    it = cw._items[p]
    m = cw.context_menu(it)
    texts = menu_texts(m)
    ok("C right-click a movie: Use an older analysis, Open in analysis, Show in folder",
       texts[:3] == ["Use an older analysis", "Open in analysis", "Show in folder"], texts)
    older = find_action(m, "Use an older analysis").menu()
    entries = [(a.text(), a.isChecked()) for a in older.actions()]
    ok("C the older analyses: date, kind and note; the one used ticked, the best marked",
       len(entries) == 2 and entries[0][0].startswith("3 Nov 2026") and
       "Autosave" in entries[0][0] and "Saved: final, after drift fix" in entries[1][0] and
       "(best)" in entries[1][0] and entries[1][1] and not entries[0][1], entries)
    single = cw.context_menu(cw._items[row_of(cw, "dish 9")])
    ok("C a movie with one analysis: the older-analysis menu is greyed",
       not find_action(single, "Use an older analysis").menu().isEnabled())
    opened = []
    orig_open = CW.W.open_path
    CW.W.open_path = lambda f: opened.append(str(f)) or True
    try:
        find_action(m, "Show in folder").trigger()
    finally:
        CW.W.open_path = orig_open
    ok("C Show in folder opens the movie's results folder",
       opened and Path(opened[0]) == Path(FILES["dish 1"][1]).parent, opened)
    got = []
    orig_find = cw.find_movie
    cw.find_movie = lambda path, ask=True: str(DATA / "dish 1.nd2")
    cw.openRequested.connect(lambda d: got.append(d))
    orig_accept = cw.accept
    cw.accept = lambda: None
    try:
        find_action(m, "Open in analysis").trigger()
    finally:
        cw.find_movie, cw.accept = orig_find, orig_accept
    ok("C Open in analysis asks for this movie with this analysis",
       got and got[0]["run"] == p and got[0]["nd2"].endswith("dish 1.nd2"), got)
    # switch to the older autosave while ticked: the tick moves, it loads
    cw._use(p).setCheckState(Qt.Checked)
    cw.wait_loaded()
    older.actions()[0].trigger()
    q = FILES["dish 1"][0]
    ok("C picking an older analysis swaps the row (one row, the tick kept)",
       row_of(cw, "dish 1") == q and cw._is_on(q) and not cw._is_on(p) and
       len(cw._paths) == len(MOVIES), (row_of(cw, "dish 1"), cw._is_on(q)))
    ok("C ... and that analysis is loaded and plotted",
       cw.wait_loaded() and q in [r.path for r in cw.chosen()] and
       p not in [r.path for r in cw.chosen()])
    prefs = CW.load_prefs().get("analysis_pins") or {}
    ok("C ... remembered (until a newer analysis is saved)",
       any(k.endswith("dish_1_session_0.npz") for k in prefs), list(prefs))


# ---------------------------------------------------------------- D
def part_d():
    print("\n=== D) experiments ===", flush=True)
    cw = new_window()
    orig = QInputDialog.getText
    try:
        cw.show()
        cw.set_checked([])                 # (ticks remembered from the parts before)
        pump(3)
        names = iter(["Day 1", "Day 2", "Day 3"])
        QInputDialog.getText = staticmethod(lambda *a, **k: (next(names), True))
        cw.btn_new.click()
        cw.btn_new.click()
        ok("D New experiment: an empty experiment each",
           "Day 1" in cw._gfolders and "Day 2" in cw._gfolders and
           cw._gfolders["Day 1"].childCount() == 0 and CW.NO_GROUP in
           [cw.tree.topLevelItem(i).text(CW.COL_LABEL)
            for i in range(cw.tree.topLevelItemCount())], list(cw._gfolders))
        # drag three movies onto Day 1 (the tree's own drop)
        movies = [row_of(cw, m) for m in ("dish 1", "dish 2", "dish 3")]
        cw.tree.clearSelection()
        for q in movies:
            cw._items[q].setSelected(True)
        target = cw._gfolders["Day 1"]

        class Ev:                                   # a drop of rows from the list itself
            def __init__(self, pt):
                self.pt = pt

            def position(self):
                from PySide6.QtCore import QPointF
                return QPointF(self.pt)

            def source(self):
                return cw.tree

            def setDropAction(self, _a):
                pass

            def accept(self):
                pass
        cw.tree.dropEvent(Ev(cw.tree.visualItemRect(target).center()))
        pump()
        ok("D drag movies onto an experiment: they are in it (with all their analyses)",
           sorted(cw.group_members("Day 1")) == sorted(movies) and
           all(cw._groups.get(x) == "Day 1" for x in FILES["dish 1"]),
           cw.group_members("Day 1"))
        ok("D ... nothing was ticked or plotted by sorting",
           not any(cw._is_on(q) for q in movies))
        cw.tree.clearSelection()
        cw._items[row_of(cw, "dish 4")].setSelected(True)
        cw.tree.dropEvent(Ev(cw.tree.visualItemRect(
            cw._items[row_of(cw, "dish 1")]).center()))        # onto a movie in Day 1
        ok("D dropping onto a movie inside an experiment also moves it there",
           row_of(cw, "dish 4") in cw.group_members("Day 1"))
        # rename
        cw.tree.setCurrentItem(cw._gfolders["Day 1"])
        QInputDialog.getText = staticmethod(lambda *a, **k: ("Monday run", True))
        cw._rename_group()
        ok("D rename an experiment (dialog): its movies follow, remembered",
           "Monday run" in cw._gfolders and "Day 1" not in cw._gfolders and
           len(cw.group_members("Monday run")) == 4 and
           "Monday run" in (CW.load_prefs().get("group_names") or []))
        cw.rename_group("Monday run", "Mon run 1")
        ok("D rename_group", len(cw.group_members("Mon run 1")) == 4)
        # delete: only an empty experiment
        cw.tree.setCurrentItem(cw._gfolders["Mon run 1"])
        m = cw.context_menu(cw._gfolders["Mon run 1"])
        da = find_action(m, "Delete")
        ok("D an experiment with movies cannot be deleted (greyed, explained)",
           da is not None and not da.isEnabled() and not cw.delete_group("Mon run 1") and
           "Mon run 1" in cw._gfolders)
        ok("D an empty experiment can be deleted",
           cw.delete_group("Day 2") and "Day 2" not in cw._gfolders and
           "Day 2" not in (CW.load_prefs().get("group_names") or []))
        # tick a whole experiment / single movies
        gf = cw._gfolders["Mon run 1"]
        gf.setCheckState(CW.COL_USE, Qt.Checked)
        ok("D ticking an experiment ticks its movies (they load in the background)",
           all(cw._is_on(q) for q in cw.group_members("Mon run 1")) and
           not any(cw._is_on(q) for q in cw.group_members("")))
        cw.wait_loaded()
        ok("D ... all plotted once loaded",
           sorted(r.path for r in cw.chosen()) == sorted(cw.group_members("Mon run 1")))
        cw._use(row_of(cw, "dish 2")).setCheckState(Qt.Unchecked)
        pump()
        ok("D a single movie unticked: the experiment shows 'some ticked'",
           gf.checkState(CW.COL_USE) == Qt.PartiallyChecked and "3 of 4 ticked" in gf.text(
               CW.COL_LINE), gf.text(CW.COL_LINE))     # 4.3: shorter count text
        gf.setCheckState(CW.COL_USE, Qt.Unchecked)
        ok("D unticking the experiment unticks all its movies",
           not any(cw._is_on(q) for q in cw.group_members("Mon run 1")))
        # the right-click 'Move to experiment' (no dragging)
        cw.tree.clearSelection()
        cw._items[row_of(cw, "dish 9")].setSelected(True)
        mm = cw.context_menu(cw._items[row_of(cw, "dish 9")])
        mv = find_action(mm, "Move to experiment").menu()
        find_action(mv, "Mon run 1").trigger()
        ok("D right-click > Move to experiment", row_of(cw, "dish 9") in
           cw.group_members("Mon run 1"))
        gf.setCheckState(CW.COL_USE, Qt.Checked)
        cw.wait_loaded()
        pump(6, 0.02)
        path = SHOTS / "v42_compare_experiments.png"
        cw.grab().save(str(path))
        ok(f"D screenshot {path.name}", path.stat().st_size > 20000)
    finally:
        QInputDialog.getText = orig
        cw.close()
    cw = new_window()
    try:
        ok("D a new window: the experiments and their movies come back",
           len(cw.group_members("Mon run 1")) == 5 and "Day 2" not in cw._gfolders)
    finally:
        cw.close()


# ---------------------------------------------------------------- E / F
class Rec:
    def __init__(self):
        self.runs, self.loading, self.lines = [], [], []


def part_e():
    print("\n=== E) background loading, set_runs / set_loading ===", flush=True)
    from peterpiper.gui.graphbuilder import GraphBuilder
    rec = Rec()
    had_opts = hasattr(GraphBuilder, "set_line_options")
    had_load = hasattr(GraphBuilder, "set_loading")
    orig_opts = getattr(GraphBuilder, "set_line_options", None)
    orig_load = getattr(GraphBuilder, "set_loading", None)
    orig_runs = GraphBuilder.set_runs

    def set_line_options(self, opts):
        rec.lines.append(list(opts))
        if orig_opts is not None:
            orig_opts(self, opts)

    def set_loading(self, n):
        rec.loading.append(int(n))
        if orig_load is not None:
            orig_load(self, n)

    def set_runs(self, runs, keep_spec=True):
        rec.runs.append(len(list(runs)))
        return orig_runs(self, runs, keep_spec)
    GraphBuilder.set_line_options = set_line_options
    GraphBuilder.set_loading = set_loading
    GraphBuilder.set_runs = set_runs
    undo = slow_loads(0.25)
    cw = None
    try:
        CW.update_prefs(page="graphs")
        cw = new_window()
        cw.show()
        cw.set_checked([])                 # (ticks remembered from the parts before)
        pump(2)
        ok("F 'One line per' options given at start: movie, experiment, cell line, all pooled",
           rec.lines and rec.lines[-1] == ["movie", "experiment", "cell line", "all pooled"],
           rec.lines)
        # heartbeat on the UI thread while 8 slow runs load
        gaps, last = [], [time.perf_counter()]

        def beat():
            now = time.perf_counter()
            gaps.append(now - last[0])
            last[0] = now
        hb = QTimer()
        hb.setInterval(10)
        hb.timeout.connect(beat)
        todo = [row_of(cw, f"dish {i}") for i in range(10, 18)]
        rec.runs.clear()
        rec.loading.clear()
        hb.start()
        t0 = time.perf_counter()
        with cw._ticking(todo):
            for q in todo:
                cw._use(q).setCheckState(Qt.Checked)
        t_tick = (time.perf_counter() - t0) * 1000
        loading_rows = sum(cw._cells[q][CW.COL_CELLS].text() == CW.LOADING for q in todo)
        done = wait_for(lambda: not cw._pending, 30)
        pump(5, 0.01)
        hb.stop()
        mx = max(gaps[2:] or [0]) * 1000
        TIMES["heartbeat_max_gap_ms"] = mx
        TIMES["tick_8_slow_ms"] = t_tick
        ok(f"E ticking 8 movies returns at once ({t_tick:.0f} ms; each read takes 250 ms) - "
           f"all show 'loading…'", t_tick < 200 and loading_rows == 8, (t_tick, loading_rows))
        ok(f"E the UI thread never waits while they load (heartbeat: longest gap {mx:.0f} ms)",
           done and mx < 250, mx)
        ok("E set_loading counts down to 0 (8 loading at first)",
           rec.loading and max(rec.loading) == 8 and rec.loading[-1] == 0 and
           any(0 < n < 8 for n in rec.loading), rec.loading)
        ok("E set_runs called as runs arrive (more than once, growing to 8)",
           len(rec.runs) >= 2 and rec.runs[-1] == 8 and any(0 < n < 8 for n in rec.runs),
           rec.runs)
        # untick, tick again: from this window's memory - instant, never 'loading…'
        q = todo[0]
        cw._use(q).setCheckState(Qt.Unchecked)
        t0 = time.perf_counter()
        cw._use(q).setCheckState(Qt.Checked)
        dt = (time.perf_counter() - t0) * 1000
        ok(f"E ticked again: from memory at once ({dt:.0f} ms), no 'loading…'",
           q in [r.path for r in cw.chosen()] and q not in cw._pending and
           cw._cells[q][CW.COL_CELLS].text().isdigit(), dt)
        # F: RunData fields for 'One line per'
        cw.set_groups({x: "Day A" for x in todo[:4]}, ask=False)
        cw.set_cell_line(todo[0], "HeLa")
        cw.set_cell_line(todo[1], "U2OS")
        rds = {r.key: r for r in cw.builder_runs()}
        ok("F RunData: name = the movie, group = its experiment, condition = its cell line",
           rds[todo[0]].name == cw._labels[todo[0]] and rds[todo[0]].group == "Day A" and
           rds[todo[0]].condition == "HeLa" and rds[todo[1]].condition == "U2OS" and
           rds[todo[5]].group == rds[todo[5]].name,
           [(r.name, r.group, r.condition) for r in rds.values()][:3])
        bad = make_run_file(DATA / "broken" / "broken_ROIs.npz", "broken dish", "saved",
                            "2026-11-07T10:00:00", 4242)
        cw.add_run_file(bad, quiet=True, check=False)
        bp = cw._row_of(bad)
        Path(bad).write_bytes(b"not a zip any more")         # damaged after it was listed
        cw._use(bp).setCheckState(Qt.Checked)
        cw.wait_loaded()
        ok("E a file that cannot be read: unticked, \"can't read\" with the reason in its "
           "hover - no box", bp in cw._cells and not cw._is_on(bp) and
           cw._cells[bp][CW.COL_CELLS].text() == "can't read" and
           "could not be read" in cw._cells[bp][CW.COL_CELLS].toolTip(),
           (bp in cw._paths, cw._cells.get(bp, {}).get(CW.COL_CELLS).text()
            if bp in cw._cells else None))
    finally:
        undo()
        if cw is not None:
            cw.close()
        GraphBuilder.set_runs = orig_runs
        if had_opts:
            GraphBuilder.set_line_options = orig_opts
        else:
            del GraphBuilder.set_line_options
        if had_load:
            GraphBuilder.set_loading = orig_load
        else:
            del GraphBuilder.set_loading


# ---------------------------------------------------------------- G
def part_g():
    print("\n=== G) old (4.1) saved state ===", flush=True)
    prefs = CW._prefs_file()
    keep = prefs.read_text(encoding="utf-8") if prefs.exists() else None
    p1, p2 = FILES["dish 20"][0], FILES["dish 21"][0]
    old = {
        "cell_lines": {"fp:fp-dish 20": "IHH"},
        "table": {"order": ["Use", "Colour", "Name in the graph", "Kind of save", "Saved",
                            "Cells", "User", "Cell line", "Version", ".nd2 file",
                            "Group (replicate dishes)", "Movie folder", "Baseline",
                            "Frame interval"],
                  "sort": ["Saved", "desc"], "widths": {".nd2 file": 333, "Cell line": 180},
                  "hidden": ["Movie folder", "Baseline"],
                  "splits11": [[520, 846], [600, 120]]},
        "order_v26": True, "sort_v25b": True,
        "groups": {f"path:{CW.CompareWindow._norm(None, p1)}": "old group",
                   "fp:fp-dish 21": "old group"},
        "group_names": ["old group", "empty old group"],
        "labels": {f"path:{CW.CompareWindow._norm(None, p2)}": "renamed dish"},
        "view": {"ticked": [f"path:{CW.CompareWindow._norm(None, p1)}",
                            f"path:{CW.CompareWindow._norm(None, p2)}", "path:z:/gone.npz"],
                 "mode": "dishes", "comp": "nucleus", "quantity": "F/F0 GFP", "graph": "time",
                 "spec": None, "kinetics": ["t_half"], "same_window": True, "error": "SD",
                 "kin_v40": True},
        "page": "graphs", "builder_spec": {"y": "nonsense"},
        "analysis_pins": ["odd"],                       # odd values are ignored
    }
    prefs.write_text(json.dumps(old), encoding="utf-8")
    cw = None
    try:
        t0 = time.perf_counter()
        cw = new_window()
        ok(f"G a 4.1 compare_window.json loads without errors "
           f"({(time.perf_counter() - t0) * 1000:.0f} ms)", True)
        ok("G its groups are experiments now (by run file and by .nd2 fingerprint)",
           "old group" in cw._gfolders and "empty old group" in cw._gfolders and
           sorted(cw.group_members("old group")) == sorted([p1, p2]),
           cw.group_members("old group"))
        ok("G the ticked runs are ticked again (and load)", cw._is_on(p1) and cw._is_on(p2)
           and cw.wait_loaded() and sorted(r.path for r in cw.chosen()) == sorted([p1, p2]))
        ok("G names, cell lines and the averages' mode come back",
           cw._labels[p2] == "renamed dish" and cw.cell_line_of(p1)[0] == "IHH" and
           cw.mode() == "dishes" and cw.chk_kin["t_half"].isChecked())
        ok("G the dividers come back; the old column layout is ignored (four columns)",
           cw.hsplit.sizes()[0] > 300 and cw.tree.columnWidth(CW.COL_LINE) == 180 and
           [c for c in range(len(CW.HEADERS))
            if not cw.tree.header().isSectionHidden(c)] == sorted(CW.SHOWN),
           (cw.hsplit.sizes(), cw.tree.columnWidth(CW.COL_LINE)))
    except Exception as e:                                         # noqa: BLE001
        import traceback
        traceback.print_exc()
        ok("G a 4.1 compare_window.json loads without errors", False, repr(e))
    finally:
        if cw is not None:
            cw.close()
        if keep is not None:
            prefs.write_text(keep, encoding="utf-8")


# ---------------------------------------------------------------- H
def part_h():
    print("\n=== H) averages & kinetics ===", flush=True)
    cw = new_window()
    try:
        cw.show_page("average")
        a = [row_of(cw, f"dish {i}") for i in (10, 11, 12)]
        b = [row_of(cw, f"dish {i}") for i in (13, 14)]
        cw.set_groups({**{x: "Exp A" for x in a}, **{x: "Exp B" for x in b}}, ask=False)
        cw.set_checked(a + b)
        cw.set_mode("runs")
        cw.refresh()
        lines, cols, comp, q, warn = cw.current()
        ok("H each movie: one line per ticked movie", len(lines) == 5 and comp and q,
           (len(lines), comp, q))
        cw.set_mode("dishes")
        lines, *_ = cw.current()
        ok("H experiments: one line per experiment, n = movies",
           sorted((g.label, g.n_dishes) for g in lines) == [("Exp A", 3), ("Exp B", 2)],
           [(g.label, g.n_dishes) for g in lines])
        cw.set_mode("pooled")
        lines, *_ = cw.current()
        ok("H pooled: every cell of the experiment", lines and lines[0].kind == "pooled")
        cw.set_mode("dishes")
        cw.set_graph("t_half")
        cw.refresh()
        from peterpiper import kinetics as K
        ok("H a kinetics dot plot of the experiments", cw.graph() == "t_half" and
           cw.lbl_info.text().startswith(K.PARAM_NAMES["t_half"]) and "Exp A" in
           cw.lbl_info.text(), cw.lbl_info.text()[:120])
        files = cw.save_to(str(OUT / "avg"), "avg", ["csv"], quiet=True, kinetics=[])
        ok("H saving still works (the table, each movie's mean, the pooled cells)",
           len(files) == 3 and Path(files[0]).name == "avg.csv", files)
        cw.set_graph("time")
        cw.set_mode("runs")
    finally:
        cw.show_page("graphs")
        cw.close()


# ---------------------------------------------------------------- I
def part_i():
    print("\n=== I) layout: no scroll bars, dark and light ===", flush=True)
    from peterpiper.gui import theme as TH
    for theme in ("midnight", "daylight"):
        TH.apply(APP, theme, 10.0)
        for page in ("graphs", "average"):
            cw = new_window()
            try:
                cw.show_page(page)
                cw.set_checked([row_of(cw, f"dish {i}") for i in (10, 11, 12, 13)])
                cw.show()
                pump(8, 0.02)
                bad = scroll_problems(cw)
                ms = cw.minimumSizeHint()
                ok(f"I {theme} 1366x768 {page}: no scroll bar, the window's minimum fits",
                   not bad and ms.width() <= 1366 and ms.height() <= 768 and
                   cw.tree.viewport().height() >= 150, (bad, ms))
                if page == "graphs":
                    ok(f"I {theme}: on the graph page the list stays narrow, the graph gets "
                       f"the room ({cw.hsplit.sizes()})",
                       cw.hsplit.sizes()[0] <= 620 and cw.hsplit.sizes()[1] >= 700)
                path = SHOTS / f"v42_compare_{theme}_{page}_1366x768.png"
                cw.grab().save(str(path))
                ok(f"I screenshot {path.name}", path.stat().st_size > 20000)
            finally:
                cw.close()
    TH.apply(APP, "midnight", 10.0)


# ---------------------------------------------------------------- T
def part_t():
    print("\n=== T) timings with 30 saved runs ===", flush=True)
    from peterpiper.roifile import _SUMMARIES                    # noqa: PLC2701
    # every movie ticked last time, the graph page shown; nothing in memory (as after
    # starting PeterPiper)
    CW.update_prefs(page="graphs")
    cw = new_window()
    cw.set_checked(list(cw._paths), wait=False)
    n = len(cw._paths)
    cw.close()
    C.forget_runs()
    _SUMMARIES.clear()
    t0 = time.perf_counter()
    cw = new_window()
    t_open = (time.perf_counter() - t0) * 1000
    cw.show()
    b = cw.builder

    def plotted(k):
        r = b.result()
        return r is not None and getattr(r, "n_runs", 0) >= k
    first = wait_for(lambda: plotted(1), 60)
    t_first = (time.perf_counter() - t0) * 1000
    allr = wait_for(lambda: not cw._pending and plotted(n), 120)
    t_all = (time.perf_counter() - t0) * 1000
    cw.close()
    t0 = time.perf_counter()
    cw = new_window()
    t_open2 = (time.perf_counter() - t0) * 1000
    cw.show()
    again = wait_for(lambda: plotted(n), 60)
    t_all2 = (time.perf_counter() - t0) * 1000
    pend = len(cw._pending)
    cw.close()
    TIMES.update(open_ms=t_open, first_plot_ms=t_first, all_ms=t_all, reopen_ms=t_open2,
                 reopen_all_ms=t_all2, movies=n, files=sum(len(v) for v in FILES.values()))
    print(f"   TIMINGS {json.dumps({k: round(v) for k, v in TIMES.items()})}", flush=True)
    ok(f"T window opens fast with {TIMES['files']} run files ({t_open:.0f} ms, nothing loaded "
       f"on the UI thread)", t_open < 2500, t_open)
    ok(f"T first plot {t_first:.0f} ms after opening; all {n} movies plotted after "
       f"{t_all:.0f} ms", first and allr, (t_first, t_all))
    ok(f"T reopened: from memory - {t_open2:.0f} ms to open, all plotted after {t_all2:.0f} ms, "
       f"nothing left loading", again and pend == 0, (t_open2, t_all2, pend))


def main() -> int:
    part_a()
    t = time.perf_counter()
    n_files = make_all()
    print(f"   made {n_files} run files in {time.perf_counter() - t:.1f} s", flush=True)
    part_b(n_files)
    part_d()
    part_e()
    part_g()
    part_h()
    part_i()
    part_t()
    print("Screenshots: " + ", ".join(str(p) for p in sorted(SHOTS.glob("v42_compare_*.png"))))
    total = N[0] + len(FAILS)
    print(f"\n{N[0]} / {total} checks passed")
    if FAILS:
        print("FAILED: " + "; ".join(FAILS))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
