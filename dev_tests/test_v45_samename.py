"""
Developer test (not shipped): PeterPiper 4.5 - two DIFFERENT movies with the same file
name (in different folders) in the Compare window.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v45_samename.py

Before 4.5 both carried the file's name, and a graph with one line per movie made ONE
line of them (a line is found by its name).

Synthetic saved runs only (made here, with made-up names) - no lab data.
PETERPIPER_HOME is a fresh folder under _out.

A) the graph itself (graphbuilder.same_name_fix / compute): two movies with one name
   are two lines, each the mean of its own cells ('name', 'name (2)'), with a plain
   note; one movie given twice keeps one name; a free number is taken; the runs given
   are not changed; with different names nothing changes.
B) the list: movies that carry their file's name and share it show their folder after
   it - one folder when that tells them apart, more when it does not; a movie whose
   name nobody shares is as before; no folder known: ' (2)' in the order analysed; the
   analyses of ONE movie stay one row; the hover says why; nothing is written to the
   remembered names.
C) graphs: 'One line per: movie' gives one line per movie (own cells); the averages
   page too (each movie, and movies in no experiment as their own experiment); in one
   experiment they are two dishes of one line.
D) typing: an own name for one of them - the other shows its file's name again; the
   name cleared - the folders are back; the same name typed for two - ' (2)'; only the
   typed names are remembered, and they come back next time.
E) taking one of them off the list: the other shows its file's name again; a star
   keeps the name as typed.
Screenshots (dark theme, 1366 x 768): _out/shots/v45_samename_*.png
Exit code 0 = every check passed.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_samename"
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

from PySide6.QtCore import Qt                                          # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox                # noqa: E402

APP = QApplication.instance() or QApplication(sys.argv)
BOXES = []                       # every box that would have popped up
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(
        lambda *a, _n=_n, **k: BOXES.append(str(a[2]) if len(a) > 2 else "") or QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

from peterpiper import graphbuilder as G                               # noqa: E402
from peterpiper import history, platforms                              # noqa: E402
from peterpiper.gui import comparewin as CW                            # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402
from peterpiper.gui.comparewin import CompareWindow                    # noqa: E402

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


# ------------------------------------------------------------ synthetic run files
DATA = OUT / "data"
# key: (the .nd2's folder under DATA ('' = not known), its file name, day saved)
MOVIES = {
    "pairL": ("left", "pair", 3),
    "pairR": ("right", "pair", 4),
    "plate1A": ("day1/dishA", "plate", 5),
    "plate1B": ("day1/dishB", "plate", 6),
    "plate2A": ("day2/dishA", "plate", 7),
    "only": ("day1/dishA", "only", 8),
    "lost1": ("", "lost", 9),
    "lost2": ("", "lost", 10),
}
FILES = {}
LEVEL = {k: 1.0 + 0.25 * i for i, k in enumerate(MOVIES)}       # each movie its own rise


def make_run_file(path, key, n_cells=10, T=24, saved_day=None, tag=""):
    from peterpiper.measure import Measurements
    from peterpiper.roifile import save_roi_file
    from peterpiper.segment import Roi
    folder, name, day = MOVIES[key]
    seed = list(MOVIES).index(key) + 1 + (50 if tag else 0)
    rng = np.random.default_rng(seed)
    chans = ["GFP", "mCherry"]
    mask = np.ones((6, 6), bool)
    anchors = [Roi((10 * k, 10, 10 * k + 6, 16), mask.copy()) for k in range(n_cells)]
    grid = [[Roi((10 * k, 10, 10 * k + 6, 16), mask) for k in range(n_cells)]
            for _t in range(T)]
    base = 100 + 50 * rng.random((1, len(chans), n_cells))
    rise = 1.0 + LEVEL[key] * (1 - np.exp(-np.clip(np.arange(T) - 5, 0, None) / 6.0))
    mean = base * rise[:, None, None] + rng.normal(0, 2, (T, len(chans), n_cells))
    M = Measurements(mean=mean.astype(float), background=np.full((T, len(chans)), 20.0),
                     area_px=np.full((T, n_cells), 36.0),
                     n_saturated=np.zeros((T, len(chans), n_cells), np.int32),
                     quality=np.ones((T, n_cells)), channels=chans, roi_mode="nucleus")
    track = {"rois": {"nucleus": grid}, "meas": {"nucleus": M}, "redrawn": {}}
    nd2_path = str(DATA / folder / f"{name}.nd2") if folder else ""
    state = {"v2": True, "cells": [{"nucleus": True} for _k in range(n_cells)],
             "excl": {"nucleus": []}, "channels": chans, "baseline": 5,
             "exp": {"seconds_per_frame": 30.0}, "nd2": f"{name}.nd2",
             "nd2_path": nd2_path,
             # the same size on purpose: only the contents tell these movies apart
             "fingerprint": {"quick": f"fp-{key}", "size": 5000},
             "kind": "saved", "saved": f"2026-11-{saved_day or day:02d}T12:00:00",
             "note": "", "user": "Ana", "version": "4.5.0", "app": "PeterPiper",
             "seed": int(seed)}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(save_roi_file(path, anchors, None, (400, 400), 0, state,
                             {"nucleus": anchors}, track))


def make_all():
    from peterpiper.roifile import read_summary
    for key in MOVIES:
        p = DATA / "results" / key / "Ana" / f"{key}_ROIs.npz"
        FILES[key] = make_run_file(p, key)
        history.record_run("", FILES[key], read_summary(FILES[key]))
    # an OLDER analysis of the same movie as 'pairL' (one movie: one row)
    p = DATA / "results" / "pairL_old" / "Ana" / "pairL_old_ROIs.npz"
    FILES["pairL_old"] = make_run_file(p, "pairL", n_cells=7, saved_day=1, tag="old")
    history.record_run("", FILES["pairL_old"], read_summary(FILES["pairL_old"]))


# ------------------------------------------------------------------- helpers
def fresh(prefs=None, size=(1366, 768)):
    """A new window on a compare_window.json that holds exactly `prefs`."""
    CW._write_json(CW._prefs_file(), dict(prefs or {}))
    return again(size)


def again(size=(1366, 768)):
    """A new window on the file as it is now."""
    cw = CompareWindow()
    cw.setWindowState(Qt.WindowNoState)
    cw.resize(*size)
    cw.show()
    pump(4)
    return cw


def row(cw, key):
    """The analysis file of a made-up movie, as the list knows it."""
    want = os.path.normcase(os.path.abspath(FILES[key]))
    for p in cw._cells:
        if os.path.normcase(os.path.abspath(p)) == want:
            return p
    return None


def key_of(cw, path):
    want = os.path.normcase(os.path.abspath(path))
    return next((k for k, f in FILES.items()
                 if os.path.normcase(os.path.abspath(f)) == want), "?")


def shown(cw):
    """{made-up movie key: the name its row shows} of the rows in the list now."""
    out = {}
    for p in cw._shown:
        out[key_of(cw, p)] = cw._items[p].text(CW.COL_LABEL)
    return out


def tick(cw, keys, wait=True):
    cw.set_checked([row(cw, k) for k in keys], wait=wait)
    pump(2)


def pick_line(cw, text):
    b = cw.builder
    i = b.cmb_line.findText(text)
    if i >= 0:
        b.cmb_line.setCurrentIndex(i)
    pump(2)
    b.settle()
    pump(2)
    return i >= 0


def graph_lines(cw):
    """(the Result, {a line's name: the movies (keys) whose cells are in it})."""
    b = cw.builder
    b.settle()
    pump(2)
    res = b.result()
    out = {}
    for c in (res.cells if res is not None else []):
        out.setdefault(c.group, set()).add(key_of(cw, c.run))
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


def type_name(cw, key, text):
    """As typing a name in the list's 'Name in the graph' cell does."""
    cw._items[row(cw, key)].setText(CW.COL_LABEL, text)
    pump(3)


def saved_names():
    d = CW.load_prefs().get("labels")
    return dict(d) if isinstance(d, dict) else {}


FOLDERS = {"pairL": "pair (left)", "pairR": "pair (right)",
           "plate1A": "plate (day1/dishA)", "plate1B": "plate (day1/dishB)",
           "plate2A": "plate (day2/dishA)", "only": "only",
           "lost1": "lost", "lost2": "lost (2)"}


# ------------------------------------------------------------------------- A
def part_a():
    print("\n=== A) the graph: two movies with one name are two lines ===", flush=True)
    r1 = G.load_rundata(FILES["pairL"])
    r2 = G.load_rundata(FILES["pairR"])
    r3 = G.load_rundata(FILES["only"])
    for r in (r1, r2):
        r.name = "pair"
    r3.name = "only"
    fix = G.same_name_fix([r1, r2, r3])
    ok("A same_name_fix: the first keeps its name, the second is 'pair (2)', the third "
       "(another name) is itself", fix[id(r1)] is r1 and fix[id(r3)] is r3 and
       fix[id(r2)] is not r2 and fix[id(r2)].name == "pair (2)",
       [fix[id(r)].name for r in (r1, r2, r3)])
    ok("A ... the runs given are not changed, the copy has the same measurements and key",
       r2.name == "pair" and fix[id(r2)].meas is r2.meas and fix[id(r2)].key == r2.key)
    ok("A ... different names everywhere: every run is itself",
       all(v is r for r, v in ((r, G.same_name_fix([r1, r3])[id(r)]) for r in (r1, r3))))
    ok("A ... one movie given twice keeps one name",
       [v.name for v in G.same_name_fix([r1, r1, r2]).values()] == ["pair", "pair (2)"] and
       G.same_name_fix([r1, r1])[id(r1)] is r1)
    r4 = replace(r3, name="pair (2)", key="another")
    fx = G.same_name_fix([r1, r4, r2])
    ok("A ... a number that is taken is skipped ('pair (3)')",
       fx[id(r2)].name == "pair (3)" and fx[id(r4)] is r4, fx[id(r2)].name)
    # a real graph: one line per movie
    cw = fresh()
    try:
        tick(cw, ["only"])
        cw.show_page("graphs")
        pick_line(cw, "movie")
        spec = replace(cw.builder.spec(), split="run")
    finally:
        cw.close()
        pump(2)
    res = G.compute([r1, r2], spec)
    labs = [name_of(g.label) for g in res.groups]
    ok("A compute, one line per movie: two movies called 'pair' are two lines",
       sorted(labs) == ["pair", "pair (2)"] and not res.error, (labs, res.error))
    ok("A ... each line is the mean of its own movie's cells (10 each)",
       means_ok(res) and all(g.label.endswith("(n = 10)") for g in res.groups) and
       {c.run for c in res.cells if c.group == "pair"} == {r1.key} and
       {c.run for c in res.cells if c.group == "pair (2)"} == {r2.key},
       [g.label for g in res.groups])
    ok("A ... and the two lines differ (they are different movies)",
       not np.allclose(res.groups[0].y, res.groups[1].y))
    ok("A ... a plain note says so", any("same name" in n and "pair (2)" in n
                                         for n in res.notes), res.notes)
    one = G.compute([r1], spec)
    ok("A ... the first line is number for number the movie alone",
       np.allclose(one.groups[0].y, next(g.y for g in res.groups
                                         if name_of(g.label) == "pair"), equal_nan=True))
    res2 = G.compute([r1, r3], spec)
    ok("A different names: no note, the names as given",
       sorted(name_of(g.label) for g in res2.groups) == ["only", "pair"] and
       not any("same name" in n for n in res2.notes), res2.notes)


# ------------------------------------------------------------------------- B
def part_b():
    print("\n=== B) the list: the folder after a shared file name ===", flush=True)
    cw = fresh()
    try:
        got = shown(cw)
        ok("B one row per movie: 8 movies (the older analysis of one is not a row)",
           len(cw._shown) == 8 and "pairL_old" not in got and
           len(cw._set_of[row(cw, "pairL")]) == 2, sorted(got))
        ok("B two movies with one file name in different folders show their folder",
           got.get("pairL") == "pair (left)" and got.get("pairR") == "pair (right)", got)
        ok("B three with one name, two of them in folders called the same: one more "
           "folder is shown, for all three",
           [got.get(k) for k in ("plate1A", "plate1B", "plate2A")] ==
           ["plate (day1/dishA)", "plate (day1/dishB)", "plate (day2/dishA)"], got)
        ok("B a movie whose name nobody shares is as before", got.get("only") == "only", got)
        ok("B no folder known: the later analysed one gets ' (2)'",
           got.get("lost1") == "lost" and got.get("lost2") == "lost (2)", got)
        ok("B every row has a different name", len(set(got.values())) == len(got) == 8 and
           got == FOLDERS, got)
        old = row(cw, "pairL_old")
        ok("B the movie's other analysis (not shown) keeps its own name until it is shown",
           cw._labels.get(old) == "pair" and cw.plain_name(old) == "pair")
        ok("B plain_name is the file's name; own_name_of is empty (nothing was typed)",
           all(cw.plain_name(row(cw, k)) == MOVIES[k][1] and cw.own_name_of(row(cw, k)) == ""
               for k in MOVIES))
        ok("B nothing is written to the remembered names", saved_names() == {}, saved_names())
        tipL = cw._row_tip(row(cw, "pairL"))
        tipO = cw._row_tip(row(cw, "only"))
        ok("B the hover of such a row says why (and how to type an own name); another "
           "row's does not", "has the same name" in tipL and "Double-click" in tipL and
           "has the same name" not in tipO, tipL)
        ok("B the rows of one experiment are sorted by the name shown",
           [cw._gfolders[""].child(j).text(CW.COL_LABEL)
            for j in range(cw._gfolders[""].childCount())] ==
           sorted(FOLDERS.values(), key=CW._natural))
        ok("B no box popped up", BOXES == [], BOXES)
        p = SHOTS / "v45_samename_list.png"
        cw.grab().save(str(p))
        SHOT_FILES.append(p)
    finally:
        cw.close()
        pump(2)


# ------------------------------------------------------------------------- C
def part_c():
    print("\n=== C) graphs: one line per movie ===", flush=True)
    cw = fresh()
    try:
        five = ["pairL", "pairR", "plate1A", "plate1B", "plate2A"]
        tick(cw, five)
        cw.show_page("graphs")
        pick_line(cw, "movie")
        res, got = graph_lines(cw)
        ok("C 'One line per: movie': five movies, five lines, named as the list names them",
           got == {FOLDERS[k]: [k] for k in five} and means_ok(res), got)
        ok("C ... 10 cells in each; no 'same name' note is needed",
           all(g.label.endswith("(n = 10)") for g in res.groups) and
           not any("same name" in n for n in res.notes), [g.label for g in res.groups])
        ok("C ... each line has its own colour",
           len({g.colour.lower() for g in res.groups}) == 5, [g.colour for g in res.groups])
        pump(6, 0.05)
        p = SHOTS / "v45_samename_graph.png"
        cw.grab().save(str(p))
        SHOT_FILES.append(p)
        pick_line(cw, "experiment")
        res, got = graph_lines(cw)
        ok("C 'One line per: experiment', movies in none: each its own line",
           got == {FOLDERS[k]: [k] for k in five} and means_ok(res), got)
        # the averages page
        cw.show_page("average")
        cw.set_mode("runs")
        pump(3)
        lines = cw.current()[0]
        ok("C averages, each movie: five lines with five names",
           sorted(s.label for s in lines) == sorted(FOLDERS[k] for k in five),
           [s.label for s in lines])
        cw.set_mode("dishes")
        pump(3)
        gs = cw.groups()
        ok("C averages, experiments (movies in none): five lines of one dish each",
           sorted(g for g, _r in gs) == sorted(FOLDERS[k] for k in five) and
           all(len(r) == 1 for _g, r in gs), [(g, len(r)) for g, r in gs])
        # both 'pair' movies in one experiment
        cw.set_groups({row(cw, "pairL"): "Exp", row(cw, "pairR"): "Exp"}, ask=False)
        pump(3)
        gs = dict(cw.groups())
        ok("C in one experiment they are two dishes of its line",
           len(gs.get("Exp", [])) == 2 and shown(cw)["pairL"] == "pair (left)" and
           shown(cw)["pairR"] == "pair (right)", {g: len(r) for g, r in gs.items()})
        cw.show_page("graphs")
        pick_line(cw, "movie")
        res, got = graph_lines(cw)
        ok("C ... and still two lines with one line per movie",
           got.get("pair (left)") == ["pairL"] and got.get("pair (right)") == ["pairR"] and
           len(got) == 5 and means_ok(res), got)
        pick_line(cw, "experiment")
        res, got = graph_lines(cw)
        ok("C ... one line (20 cells) with one line per experiment",
           got.get("Exp") == ["pairL", "pairR"] and len(got) == 4 and means_ok(res) and
           any(g.label == "Exp (n = 20)" for g in res.groups), got)
        ok("C no box popped up", BOXES == [], BOXES)
    finally:
        cw.close()
        pump(2)


# ------------------------------------------------------------------------- D
def part_d():
    print("\n=== D) typing names ===", flush=True)
    cw = fresh()
    try:
        type_name(cw, "pairL", "left one")
        got = shown(cw)
        ok("D an own name for one: the other shows its file's name again",
           got["pairL"] == "left one" and got["pairR"] == "pair", got)
        ok("D ... only the typed name is remembered",
           list(saved_names().values()) == ["left one"], saved_names())
        new, old = row(cw, "pairL"), row(cw, "pairL_old")
        cw.use_analysis(old, remember=False)
        pump(3)
        got = {key_of(cw, p): cw._items[p].text(CW.COL_LABEL) for p in cw._shown}
        ok("D 'Use an older analysis' of that movie (it carries the file's name): the "
           "folders are shown for both again", got.get("pairL_old") == "pair (left)" and
           got.get("pairR") == "pair (right)" and "pairL" not in got, got)
        cw.use_analysis(new, remember=False)
        pump(3)
        got = shown(cw)
        ok("D ... back on the newest analysis: the typed name, and the other its file's "
           "name", got["pairL"] == "left one" and got["pairR"] == "pair", got)
        type_name(cw, "pairL", "")
        got = shown(cw)
        ok("D the name cleared: the folders are back, nothing is remembered",
           got["pairL"] == "pair (left)" and got["pairR"] == "pair (right)" and
           saved_names() == {}, (got, saved_names()))
        type_name(cw, "plate1A", "same")
        type_name(cw, "plate1B", "same")
        got = shown(cw)
        ok("D the same name typed for two movies: the later analysed one gets ' (2)'",
           got["plate1A"] == "same" and got["plate1B"] == "same (2)" and
           got["plate2A"] == "plate", got)
        ok("D ... what is remembered is what was typed ('same' twice)",
           sorted(saved_names().values()) == ["same", "same"], saved_names())
        ok("D ... own_name_of says so", cw.own_name_of(row(cw, "plate1B")) == "same" and
           cw.plain_name(row(cw, "plate1B")) == "same")
        tick(cw, ["plate1A", "plate1B"])
        cw.show_page("graphs")
        pick_line(cw, "movie")
        res, lines = graph_lines(cw)
        ok("D ... and they are two lines in the graph",
           lines == {"same": ["plate1A"], "same (2)": ["plate1B"]} and means_ok(res), lines)
        type_name(cw, "plate2A", "pair (left)")
        got = shown(cw)
        ok("D a typed name equal to a folder name of another: no two rows are the same",
           len(set(got.values())) == len(got) and got["plate2A"] == "pair (left)", got)
        type_name(cw, "plate2A", "")
    finally:
        cw.close()
        pump(2)
    cw = again()
    try:
        got = shown(cw)
        ok("D next time the list is the same",
           got["plate1A"] == "same" and got["plate1B"] == "same (2)" and
           got["plate2A"] == "plate" and got["pairL"] == "pair (left)" and
           got["pairR"] == "pair (right)" and got["lost2"] == "lost (2)", got)
    finally:
        cw.close()
        pump(2)


# ------------------------------------------------------------------------- E
def part_e():
    print("\n=== E) off the list; a star ===", flush=True)
    cw = fresh()
    try:
        tick(cw, ["pairL", "pairR"])
        stars = {key_of(cw, m["path"]): m["label"] for m in cw._star_movies()}
        ok("E a star keeps the name as typed (the file's name here), not the folder",
           stars == {"pairL": "pair", "pairR": "pair"}, stars)
        for p in list(cw._set_of.get(row(cw, "pairR"), [])):
            cw.remove_run(p)
        cw._mark_duplicates()
        pump(3)
        got = shown(cw)
        ok("E one of the two taken off the list: the other shows its file's name again",
           "pairR" not in got and got["pairL"] == "pair", got)
        ok("E no box popped up", BOXES == [], BOXES)
    finally:
        cw.close()
        pump(2)


def main():
    make_all()
    for part in (part_a, part_b, part_c, part_d, part_e):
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
