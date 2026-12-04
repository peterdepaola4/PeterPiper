"""
Developer test (not shipped): PeterPiper 4.4 - the Compare window as a graph-making
machine: starred graphs (peterpiper.stars, the Starred page) and saving in the
background.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v44_stars.py

Synthetic saved runs only ("movie A" ...) - no lab data. PETERPIPER_HOME is a fresh
folder under _out. Nothing is opened: widgets.open_path / reveal (and os.startfile) are
replaced, so GraphPad Prism never starts.

A) stars.py: add / get / rename / remove, the small picture, a star of the same view and
   movies is not kept twice, every write is whole (no temporary file left), a damaged
   file is put aside (nothing deleted), a file that cannot be written loses nothing.
B) one click on '☆ Star this graph' (no box): the star holds the graph and its movies;
   Open shows the SAME graph again - the same ticked movies, the same graph (its dict),
   the same numbers (Result.table(), number for number), names / experiments / colours -
   in the same window, in a new window (movies loading in the background) and when a
   movie was taken off the list.
C) 'Use on the ticked movies': only the view; the ticks and experiments stay.
D) movies that are not on this computer: said in plain words ('2 of 5 movies ...'),
   never a box; none there: nothing is changed; another analysis of the same movie.
E) Rename, Remove (asks once; only the star goes), the page's count.
F) Send to Prism, 'Graphs across runs': the .prism holds exactly the Result's numbers,
   goes to 'Starred graphs', is never overwritten, is 'opened' once; the graph panel's
   own Prism / table export (in the background = the same file as at once).
G) the 'Averages & kinetics' page: star, Open, Send to Prism (the numbers of the lines;
   the same tables as the usual Save writes), a kinetics graph.
H) saving in the background: the same files as save_to (the same bytes where a file
   has no time stamp in it), no progress box, the window answers at once, 'Saved: ...
   Show in folder', Save..., batch save, a plain line when it fails, closing the window
   does not lose the files.
I) 1366 x 768, both themes: the star button and the Starred page with 0, 1, 6 and 20
   stars - no text cut off; screenshots in _out/shots.
J) the colour ramp gives the same colours as before, value for value.
Exit code 0 = every check passed.
"""
from __future__ import annotations

import json
import math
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
OUT = REPO / "_out" / "v44_stars"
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

from PySide6.QtCore import QPoint, Qt                                  # noqa: E402
from PySide6.QtGui import QFontMetrics, QPixmap                        # noqa: E402
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog,     # noqa: E402
                               QMessageBox, QToolButton)

APP = QApplication.instance() or QApplication(sys.argv)
BOXES = []                       # every box that would have popped up
ANSWER = [QMessageBox.Yes]       # what a question box answers
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(
        lambda *a, _n=_n, **k: BOXES.append((_n, a[2] if len(a) > 2 else "")) or QMessageBox.Ok))
QUESTIONS = []
QMessageBox.question = staticmethod(
    lambda *a, **k: QUESTIONS.append(a[2] if len(a) > 2 else "") or ANSWER[0])

from peterpiper import compare as C                                    # noqa: E402
from peterpiper import graphbuilder as G                               # noqa: E402
from peterpiper import history, platforms                              # noqa: E402
from peterpiper import prismfile as PF                                 # noqa: E402
from peterpiper import stars as ST                                     # noqa: E402
from peterpiper import tasks as TK                                     # noqa: E402
from peterpiper.gui import comparewin as CW                            # noqa: E402
from peterpiper.gui import starsview as SV                             # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402
from peterpiper.gui.comparewin import CompareWindow                    # noqa: E402

# nothing is ever opened by this test (no Prism, no Explorer)
OPENED, REVEALED = [], []
W.open_path = lambda p: OPENED.append(str(p)) or True
W.reveal = lambda p: REVEALED.append(str(p)) or True
platforms.open_path = lambda p: OPENED.append(str(p)) or True
platforms.reveal_in_file_manager = lambda p: REVEALED.append(str(p)) or True
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **k: OPENED.append(str(a[0]))            # noqa: E731
PROGRESS = []                    # every progress box (the synchronous save shows one)
_rwp = W.run_with_progress
W.run_with_progress = lambda parent, title, fn, *a, **k: (PROGRESS.append(title),
                                                          _rwp(parent, title, fn, *a, **k))[1]

CompareWindow.ASK_UNKNOWN = False
W.base_font_pt()
PT = max(10.0, W.base_font_pt() + 1.0)
TH.apply(APP, "midnight", PT)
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
    p = SHOTS / f"v44_{name}.png"
    widget.grab().save(str(p))
    SHOT_FILES.append(p)
    return p


# ------------------------------------------------------------ synthetic run files
DATA = OUT / "data"
MOVIES = [f"movie {c}" for c in "ABCDEFGHIJKLMN"]
FILES = {}


def make_run_file(path, movie, seed, n_cells=10, T=24, tag=""):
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
             "kind": "saved", "saved": f"2026-11-{(seed % 28) + 1:02d}T12:00:00", "note": tag,
             "user": "Ana", "version": "4.4.0", "app": "PeterPiper", "seed": int(seed)}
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
    for p in cw._cells:
        if cw._nd2.get(p, "") == f"{movie}.nd2":
            return p
    return None


def tick(cw, movies, wait=True):
    cw.set_checked([row_of(cw, m) for m in movies], wait=wait)
    pump(2)


def ticked(cw):
    return [p for p in cw._paths if cw._is_on(p)]


def clear_stars():
    shutil.rmtree(ST.pictures_dir(), ignore_errors=True)
    for f in ST.folder().glob("stars*.json"):
        f.unlink()


def same(a, b):
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def prism_tables(path):
    """[(sheet title, [data set titles], rows of the table's CSV, the table's json)]."""
    out = []
    with zipfile.ZipFile(path) as z:
        doc = json.loads(z.read("document.json"))
        for su in doc["sheets"]["data"]:
            sh = json.loads(z.read(f"data/sheets/{su}/sheet.json"))
            tab = sh["table"]
            titles = [json.loads(z.read(f"data/sets/{u}.json")).get("title")
                      for u in tab.get("dataSets", [])]
            csv = z.read(f"data/tables/{tab['uid']}/data.csv").decode("utf-8")
            out.append((sh.get("title"), titles, [ln.split(",") for ln in csv.splitlines()], tab))
    return out, doc


def padded(row, n):
    return (list(row) + [""] * n)[:n]


def trace_rows(x, blocks, reps):
    """The rows an XY table of replicates must hold: X, then each line's (rows x cells)
    values in `reps` columns - written with the writer's own number format."""
    rows = []
    for t in range(len(x)):
        r = [PF._num(x[t])]
        for y in blocks:
            y = np.asarray(y, float)
            r += [PF._num(v) for v in y[t]] + [""] * (reps - y.shape[1])
        rows.append(r)
    return rows


def group_table(res):
    return [(g.label, g.colour.lower(), [float(v) for v in g.x], [float(v) for v in g.y],
             [float(v) for v in g.yerr], [int(v) for v in np.ravel(g.n)]) for g in res.groups]


# ------------------------------------------------------------------- A: storage
def part_a():
    print("\n=== A) stars.py: the store ===", flush=True)
    clear_stars()
    ok("A no stars yet: an empty list, nothing raised", ST.load() == [] and ST.count() == 0
       and ST.get("nope") is None)
    mv = [dict(path=str(DATA / "a.npz"), key="fp:a", label="movie A", group="", colour="#111111")]
    view = {"spec": {"y": {"chan": "GFP"}}, "line": "movie", "mode": "runs"}
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
    s1 = ST.new_star("builder", "GFP F/F0 vs time, per movie", view, mv)
    kept, new, why = ST.add(s1, png)
    ok("A add: kept, new, no problem", kept is not None and new and why == "" and
       kept["id"] == s1["id"] and ST.count() == 1, why)
    blob = json.loads(ST.stars_file().read_text(encoding="utf-8"))
    ok("A stars.json is whole JSON: version and the star (page, view, movies, when, name)",
       blob.get("version") == ST.VERSION and len(blob["stars"]) == 1 and
       blob["stars"][0]["view"] == view and blob["stars"][0]["movies"] == mv and
       blob["stars"][0]["page"] == "builder" and blob["stars"][0]["name"] == s1["title"] and
       "T" in blob["stars"][0]["when"])
    ok("A the small picture is kept next to it", ST.has_picture(s1["id"]) and
       ST.picture_path(s1["id"]).read_bytes() == png and
       ST.picture_path(s1["id"]).parent == ST.pictures_dir())
    left = [f.name for f in ST.folder().iterdir() if f.is_file() and f.name != "stars.json"
            and "star" in f.name.lower()] + \
        [f.name for f in ST.pictures_dir().iterdir() if f.suffix != ".png"]
    ok("A no temporary file is left behind", left == [], left)
    again, new2, why2 = ST.add(ST.new_star("builder", "another name", view, mv), png)
    ok("A the same view of the same movies is not kept twice (the first comes back)",
       again is not None and not new2 and again["id"] == s1["id"] and ST.count() == 1, why2)
    s2 = ST.new_star("builder", "t", view, mv + [dict(path="b", key="fp:b", label="movie B")])
    s3 = ST.new_star("averages", "t", view, mv)
    s4 = ST.new_star("builder", "t", dict(view, line="experiment"), mv)
    ok("A other movies, another page or another view: a different star",
       len({s1["same"], s2["same"], s3["same"], s4["same"]}) == 4)
    ok("A add keeps them in order (oldest first)", all(ST.add(s)[1] for s in (s2, s3)) and
       [s["id"] for s in ST.load()] == [s1["id"], s2["id"], s3["id"]])
    ok("A rename", ST.rename(s2["id"], "  My favourite   graph ") == "" and
       ST.get(s2["id"])["name"] == "My favourite graph")
    ok("A an empty name is refused in plain words, the name stays",
       ST.rename(s2["id"], "   ") != "" and ST.get(s2["id"])["name"] == "My favourite graph")
    long = "word " * 40
    ok("A a long name is shortened at a word (at most 80 characters)",
       ST.rename(s3["id"], long) == "" and len(ST.get(s3["id"])["name"]) <= ST.NAME_MAX and
       ST.get(s3["id"])["name"].endswith("…"))
    ok("A remove takes the star and its picture, nothing else",
       ST.remove(s1["id"]) == "" and ST.get(s1["id"]) is None and
       not ST.has_picture(s1["id"]) and ST.count() == 2)
    ok("A removing a star that is gone: a plain sentence, nothing raised",
       "no longer there" in ST.remove(s1["id"]) and ST.count() == 2)
    ok("A words: '1 movie' / '2 movies', the date, a file name",
       ST.movies_text(s1) == "1 movie" and ST.movies_text(s2) == "2 movies" and
       ST.when_text({"when": "2026-12-04T10:15:00"}) == "4 Dec 2026" and
       ST.file_name({"name": 'a/b: "c" <d>?'}) == "a_b_ _c_ _d" and
       ST.file_name({"name": ""}) == "Starred graph", ST.file_name({"name": 'a/b: "c" <d>?'}))
    # a file that cannot be written: nothing is lost, a plain sentence
    before = ST.stars_file().read_bytes()
    orig = ST.replace_own_file

    def locked(*_a, **_k):
        raise PermissionError(13, "Permission denied")
    ST.replace_own_file = locked
    try:
        k4, n4, w4 = ST.add(s4, png)
        w5 = ST.rename(s2["id"], "x")
        w6 = ST.remove(s2["id"])
    finally:
        ST.replace_own_file = orig
    ok("A a stars file that cannot be written: add / rename / remove say so, nothing lost",
       k4 is None and not n4 and w4 and w5 and w6 and "Traceback" not in w4 + w5 + w6 and
       ST.stars_file().read_bytes() == before and ST.count() == 2, (w4, w5, w6))
    # a damaged file: put aside, nothing deleted, the next star is kept
    ST.stars_file().write_bytes(b"{ this is not json")
    ok("A a damaged stars file: load() gives an empty list, nothing raised (file untouched)",
       ST.load() == [] and ST.stars_file().read_bytes() == b"{ this is not json")
    k7, n7, w7 = ST.add(s4, png)
    aside = [f for f in ST.folder().glob("stars (damaged*).json")]
    ok("A ... the next star is kept and the damaged file is put aside (not deleted)",
       k7 is not None and n7 and w7 == "" and ST.count() == 1 and len(aside) == 1 and
       aside[0].read_bytes() == b"{ this is not json", (w7, aside))
    ST.stars_file().write_text(json.dumps({"version": 1, "stars": [3, {"no": "id"}, s2, s2]}),
                               encoding="utf-8")
    ok("A odd entries (not a star, no id, the same id twice) are left out",
       [s["id"] for s in ST.load()] == [s2["id"]])
    clear_stars()


# ------------------------------------------------------------- B: star and open
def part_b():
    print("\n=== B) one click stars the graph; Open shows the same graph ===", flush=True)
    clear_stars()
    cw = new_window()
    cw.show()
    pump(4)
    A, B, Cc, D = (row_of(cw, f"movie {x}") for x in "ABCD")
    cw.set_groups({A: "exp 1", B: "exp 1", Cc: "exp 2", D: "keep me"}, ask=False)
    tick(cw, ["movie A", "movie B", "movie C"])
    cw.show_page("graphs")
    b = cw.builder
    b.set_spec(replace(b.spec(), split="group", show_cells=True, error="SEM"))
    cw.set_group_colour("exp 1", "#AA3377")
    b.settle()
    pump(3)
    spec0, table0, groups0 = b.spec().to_dict(), b.result().table(), group_table(b.result())
    order0 = ticked(cw)                          # the movies in the order the list shows them
    ok("B (the graph to star: 2 lines, one per experiment, 30 cells)",
       len(groups0) == 2 and b.result().n_cells == 30 and set(order0) == {A, B, Cc} and
       {g[0]: g[1] for g in groups0}.get("exp 1 (n = 20)") == "#aa3377",
       [g[:2] for g in groups0])
    ok("B the star button is on the pages' corner, with a hover tip",
       cw.btn_star.isVisible() and cw.btn_star.isEnabled() and cw.btn_star.text() ==
       "☆ Star this graph" and "Starred" in cw.btn_star.toolTip() and
       cw.tabs.cornerWidget(Qt.TopRightCorner) is cw.btn_star and cw.tabs.count() == 3 and
       cw.tabs.tabText(2) == "★ Starred" and cw.tabs.tabToolTip(2) != "")
    BOXES.clear()
    cw.btn_star.click()
    pump(2)
    stars = ST.load()
    ok("B one click: one star, no box, no dialog", len(stars) == 1 and not BOXES and
       APP.activeModalWidget() is None)
    s1 = stars[0]
    ok("B a line says where to find it; the page's title counts it",
       cw.last_said.startswith("★ Starred:") and "find it under ★ Starred" in cw.last_said and
       cw.tabs.tabText(2) == "★ Starred (1)" and "href='starred'" in cw.lbl_status.text(),
       cw.last_said)
    ok("B the star: the page, the graph, 'one line per', the name in plain words",
       s1["page"] == "builder" and s1["view"]["spec"] == spec0 and
       s1["view"]["line"] == "experiment" and "per experiment" in s1["name"] and
       "per group" not in s1["name"] and " run" not in s1["name"], s1["name"])
    mv = s1["movies"]
    ok("B ... and its movies: file, movie key, name, experiment, colour",
       [m["path"] for m in mv] == order0 and [m["key"] for m in mv] ==
       [cw.run_key(p) for p in order0] and {m["path"]: m["group"] for m in mv} ==
       {A: "exp 1", B: "exp 1", Cc: "exp 2"} and {m["path"]: m["label"] for m in mv} ==
       {A: "movie A", B: "movie B", Cc: "movie C"} and
       all(m["colour"].startswith("#") for m in mv) and
       s1["group_colours"].get("exp 1") == "#AA3377", mv)
    pm = QPixmap(str(ST.picture_path(s1["id"])))
    ok("B its small picture of the graph (at most 520 px wide)",
       ST.has_picture(s1["id"]) and 100 < pm.width() <= CW.STAR_PICTURE_W and pm.height() > 60,
       (pm.width(), pm.height()))
    cw.btn_star.click()
    ok("B the same graph of the same movies again: no second star ('Already starred')",
       ST.count() == 1 and cw.last_said.startswith("Already starred:"), cw.last_said)
    b.set_spec(replace(b.spec(), split="run"))
    b.settle()
    s2 = cw.star_now()
    ok("B another view of the same movies: a second star", ST.count() == 2 and
       s2 is not None and s2["id"] != s1["id"] and "per movie" in s2["name"] and
       cw.tabs.tabText(2) == "★ Starred (2)", s2 and s2["name"])
    cw._status_link("starred")
    pump(3)
    ok("B the line's link opens the Starred page with that star chosen",
       cw.tabs.currentIndex() == 2 and cw.gallery.current_id() == s2["id"] and
       cw.gallery.count() == 2 and not cw.btn_star.isEnabled() and cw.page() == "graphs")
    ok("B on the Starred page there is nothing to star (the button is greyed)",
       cw.star_now() is None and ST.count() == 2)
    # ---- everything is changed, then the star is opened
    cw.show_page("graphs")
    tick(cw, ["movie D", "movie E"])
    cw.set_groups({A: "elsewhere", Cc: ""}, ask=False)
    cw.set_label(B, "renamed B")
    cw.set_group_colour("exp 1", "#11AA11")
    b.set_spec(replace(b.spec(), split="pool", error="SD", show_cells=False))
    b.settle()
    cw.show_page("average")
    pump(2)
    BOXES.clear()
    info = cw.open_star(s1["id"])
    cw.wait_exports()
    pump(3)
    b.settle()
    ok("B Open: the star's page is shown, its movies (and only they) are ticked",
       cw.tabs.currentIndex() == 0 and cw.page() == "graphs" and ticked(cw) == order0 and
       info.get("wanted") == 3 and cw.last_star_info.get("shown") == 3 and
       cw.last_star_info.get("missing") == 0, (ticked(cw), cw.last_star_info))
    ok("B Open: the same graph (its dict)", b.spec().to_dict() == spec0)
    ok("B Open: the same numbers - Result.table(), number for number",
       b.result().table() == table0 and len(table0) == 1 + 30 * 24, len(table0))
    ok("B Open: the same lines - label, colour, x, mean, error, n",
       group_table(b.result()) == groups0, group_table(b.result())[0][:2])
    ok("B Open: names and experiments as starred; another movie's experiment is untouched",
       cw._groups[A] == "exp 1" and cw._groups[Cc] == "exp 2" and cw._labels[B] == "movie B"
       and cw._groups[D] == "keep me" and cw._group_colours.get("exp 1") == "#AA3377")
    ok("B Open: a calm line, no box", cw.last_said.startswith("Opened ") and
       "3 movies are ticked" in cw.last_said and not BOXES, cw.last_said)
    tick(cw, ["movie E"])                 # (so the next window does not load them itself)
    cw.close()
    # ---- a new window: the movies load in the background
    C.forget_runs()
    cw2 = new_window()
    cw2.show()
    pump(4)
    tick(cw2, ["movie F"])
    cw2.show_page("starred")
    pump(3)
    g = cw2.gallery
    ok("B a new window: the Starred page lists both, newest first",
       g.count() == 2 and [s["id"] for s in g.stars()] == [s2["id"], s1["id"]] and
       cw2.tabs.tabText(2) == "★ Starred (2)" and g.current_id() == s2["id"])
    C.forget_runs()
    g.select(s1["id"])
    g.list.itemDoubleClicked.emit(g.list.currentItem())
    waiting = bool(cw2._after_load)
    cw2.wait_exports()
    pump(3)
    b2 = cw2.builder
    b2.settle()
    ok("B double-click on a card = Open (the movies load in the background, then the graph)",
       waiting and cw2.tabs.currentIndex() == 0 and ticked(cw2) == order0 and
       b2.spec().to_dict() == spec0 and b2.result().table() == table0 and
       group_table(b2.result()) == groups0, (waiting, ticked(cw2)))
    # ---- a movie taken off the list is added again (its file is there)
    tick(cw2, ["movie F"])
    cw2.remove_run(A)
    gone = cw2._row_of(A) is None
    cw2.show_page("starred")
    g.select(s1["id"])
    g.btn_open.click()
    cw2.wait_exports()
    pump(3)
    b2.settle()
    ok("B a movie that is no longer in the list is added to it again; the same graph",
       gone and cw2._row_of(A) == A and set(ticked(cw2)) == {A, B, Cc} and
       b2.spec().to_dict() == spec0 and sorted(map(tuple, b2.result().table()[1:])) ==
       sorted(map(tuple, table0[1:])), ticked(cw2))
    cw2.close()
    return s1, s2, spec0


# ----------------------------------------------------- C: use on the ticked movies
def part_c(s1, spec0):
    print("\n=== C) Use on the ticked movies ===", flush=True)
    cw = new_window()
    cw.show()
    pump(4)
    D, E, F = (row_of(cw, f"movie {x}") for x in "DEF")
    cw.show_page("graphs")
    tick(cw, ["movie D", "movie E", "movie F"])
    cw.builder.set_spec(replace(cw.builder.spec(), split="pool", error="SD", show_cells=False))
    cw.builder.settle()
    groups_before = dict(cw._groups)
    cw.show_page("starred")
    pump(2)
    cw.gallery.select(s1["id"])
    BOXES.clear()
    cw.gallery.btn_use.click()
    cw.wait_exports()
    pump(3)
    b = cw.builder
    b.settle()
    ok("C the star's view on the movies ticked now: the ticks and experiments stay",
       ticked(cw) == [D, E, F] and dict(cw._groups) == groups_before and
       cw.tabs.currentIndex() == 0 and b.spec().to_dict() == spec0 and
       b.result().n_cells == 30 and not BOXES, (ticked(cw), b.spec().to_dict() == spec0))
    ok("C ... and a line says so", "3 ticked movies shown the way of" in cw.last_said,
       cw.last_said)
    tick(cw, [])
    cw.show_page("starred")
    cw.gallery.select(s1["id"])
    cw.gallery.btn_use.click()
    pump(2)
    ok("C nothing ticked: a plain line, no box, nothing changed",
       cw.last_said.startswith("Tick the movies") and cw.tabs.currentIndex() == 2 and not BOXES,
       cw.last_said)
    cw.close()


# ------------------------------------------------------------ D: missing movies
def part_d():
    print("\n=== D) movies that are not on this computer ===", flush=True)
    cw = new_window()
    cw.show()
    pump(4)
    G_, H, I_, J, K, L = (row_of(cw, f"movie {x}") for x in "GHIJKL")
    cw.show_page("graphs")
    tick(cw, [f"movie {x}" for x in "GHIJK"])
    cw.builder.set_spec(replace(cw.builder.spec(), split="run"))
    cw.builder.settle()
    s5 = cw.star_now()
    tick(cw, ["movie L"])
    cw.builder.settle()
    sL = cw.star_now()
    ok("D (a star of 5 movies and a star of 1)", s5 is not None and len(s5["movies"]) == 5
       and sL is not None and len(sL["movies"]) == 1)
    away = OUT / "moved_away"
    away.mkdir()
    for p in (J, K, L):
        cw.remove_run(p)
        shutil.move(p, str(away / Path(p).name))
    tick(cw, ["movie A"])
    BOXES.clear()
    info = cw.open_star(s5["id"])
    cw.wait_exports()
    pump(3)
    ok("D 2 of 5 are gone: opened with the 3 that are here",
       ticked(cw) == [G_, H, I_] and info["wanted"] == 5 and
       cw.last_star_info["shown"] == 3 and cw.last_star_info["missing"] == 2, ticked(cw))
    ok("D ... said in plain words, no box, no stack trace",
       "2 of 5 movies of this star are not on this computer" in cw.last_said and not BOXES and
       "Traceback" not in cw.last_said and cw.lbl_status.property("role") == "warn",
       cw.last_said)
    # a movie still in the list whose file is gone
    shutil.move(I_, str(away / Path(I_).name))
    tick(cw, ["movie A"])
    cw.open_star(s5["id"])
    cw.wait_exports()
    pump(3)
    ok("D a movie still in the list whose file is gone counts as missing too",
       ticked(cw) == [G_, H] and "3 of 5 movies of this star are not on this computer"
       in cw.last_said and not BOXES, (ticked(cw), cw.last_said))
    # none of the movies is here: nothing is changed
    A = row_of(cw, "movie A")
    tick(cw, ["movie A"])
    spec_before = cw.builder.spec().to_dict()
    cw.open_star(sL["id"])
    cw.wait_exports()
    pump(2)
    ok("D none of a star's movies here: said plainly, nothing is changed",
       ticked(cw) == [A] and cw.builder.spec().to_dict() == spec_before and
       "is not on this computer - nothing was changed" in cw.last_said and not BOXES,
       cw.last_said)
    # the starred analysis file is gone, another analysis of the same movie is in the list
    h2 = make_run_file(Path(H).with_name("movie_H_second_ROIs.npz"), "movie H", 77, tag="second")
    cw.add_run_file(h2, quiet=True, check=False)
    shutil.move(H, str(away / Path(H).name))
    tick(cw, ["movie A"])
    cw.open_star(s5["id"])
    cw.wait_exports()
    pump(3)
    ok("D the starred analysis is gone but the movie has another one: it is used, and said",
       set(ticked(cw)) == {G_, h2} and cw.last_star_info["other_analysis"] == 1 and
       "shown with the analysis in the list" in cw.last_said and not BOXES,
       (ticked(cw), cw.last_said))
    ok("D a star that was removed meanwhile: a plain line",
       cw.open_star("no-such-star") == {} and "no longer there" in cw.last_said and not BOXES)
    for f in away.iterdir():                     # the movies come back for the next parts
        dst = next((p for p in (H, I_, J, K, L) if Path(p).name == f.name), None)
        if dst:
            shutil.move(str(f), dst)
    cw.close()


# ------------------------------------------------------------ E: rename, remove
def part_e(s1, s2):
    print("\n=== E) Rename, Remove ===", flush=True)
    cw = new_window()
    cw.show()
    pump(4)
    cw.show_page("starred")
    pump(4)
    g = cw.gallery
    n0 = g.count()
    g.select(s2["id"])
    ok("E every button of the page has a hover tip", all(b.toolTip() for b in g.buttons) and
       [b.text() for b in g.buttons] == ["Open", "Use on the ticked movies", "Send to Prism",
                                         "Save picture...", "Rename", "Remove"])
    ok("E the chosen star is described under the cards (graph, page, movies)",
       "Graphs across runs" in g.lbl_sel.text() and "movie A" in g.lbl_sel.text(),
       g.lbl_sel.text())
    ok("E Rename", g.rename_current("Best one so far") and
       ST.get(s2["id"])["name"] == "Best one so far" and g.current_id() == s2["id"] and
       g.current()["name"] == "Best one so far" and "Renamed" in cw.last_said, cw.last_said)
    files_before = {m: Path(f).stat().st_size for m, f in FILES.items() if Path(f).exists()}
    QUESTIONS.clear()
    ANSWER[0] = QMessageBox.No
    g.btn_remove.click()
    ok("E Remove asks once; 'No' keeps the star", len(QUESTIONS) == 1 and
       "Only the star goes away" in QUESTIONS[0] and ST.get(s2["id"]) is not None and
       g.count() == n0, QUESTIONS)
    ANSWER[0] = QMessageBox.Yes
    QUESTIONS.clear()
    g.btn_remove.click()
    pump(2)
    ok("E 'Yes': the star and its picture go, the count follows",
       len(QUESTIONS) == 1 and ST.get(s2["id"]) is None and not ST.has_picture(s2["id"]) and
       g.count() == n0 - 1 and cw.tabs.tabText(2) == f"★ Starred ({n0 - 1})" and
       "Removed the star" in cw.last_said, (QUESTIONS, cw.tabs.tabText(2)))
    ok("E ... and no movie, analysis or other star is touched",
       {m: Path(f).stat().st_size for m, f in FILES.items() if Path(f).exists()} ==
       files_before and ST.get(s1["id"]) is not None)
    cw.close()


# ------------------------------------------------------- F: Send to Prism (builder)
def part_f(s1):
    print("\n=== F) Send to Prism: 'Graphs across runs' ===", flush=True)
    cw = new_window()
    cw.show()
    pump(4)
    tick(cw, ["movie F"])
    cw.show_page("starred")
    pump(2)
    g = cw.gallery
    g.select(s1["id"])
    OPENED.clear()
    BOXES.clear()
    PROGRESS.clear()
    g.btn_prism.click()
    ok("F Send to Prism: the Starred page stays, no box, no progress box",
       cw.tabs.currentIndex() == 2 and not BOXES and not PROGRESS and
       APP.activeModalWidget() is None)
    cw.wait_exports()
    pump(3)
    folder = Path(cw._default_folder()) / CW.STARRED_FOLDER
    files = sorted(folder.glob("*.prism"))
    ok("F one .prism in 'Starred graphs' under the default save folder, named after the star",
       len(files) == 1 and folder.name == "Starred graphs" and
       folder.parent.name == "Comparisons" and files[0].stem == ST.file_name(s1),
       [f.name for f in files])
    ok("F it is opened once (in Prism), and the line says so with 'Show in folder'",
       len(OPENED) == 1 and same(OPENED[0], files[0]) and
       cw.last_said.startswith("Sent to Prism: " + files[0].name) and
       "Show in folder" in cw.last_said and not BOXES, (OPENED, cw.last_said))
    REVEALED.clear()
    cw._status_link("show")
    ok("F 'Show in folder' shows that file", len(REVEALED) == 1 and same(REVEALED[0], files[0]))
    res = cw.builder.result()
    tabs, doc = prism_tables(files[0])
    main = tabs[0]
    lines = [(gr, [c for c in res.cells if c.group == gr.label.rsplit(" (n = ", 1)[0]])
             for gr in res.groups]
    reps = main[3].get("replicatesCount")
    want = trace_rows(res.groups[0].x, [np.column_stack([c.y for c in mem])
                                        for _g, mem in lines], reps)
    got = [padded(r, len(want[0])) for r in main[2]]
    ok("F the graph's table: one data set per line of the graph, each line's cells side by "
       "side", main[1] == [gr.label for gr in res.groups] and reps == 20 and
       sorted(len(m) for _g, m in lines) == [10, 20] and len(doc["sheets"]["graphs"]) == 1,
       (main[1], reps))
    ok("F ... and it holds exactly the Result's numbers (every cell, every time)",
       got == want and len(got) == 24 and sum(v != "" for r in got for v in r) == 24 * 31,
       next(((a, b_) for a, b_ in zip(got, want) if a != b_), ""))
    good = True
    for gr in res.groups:
        t_ = next((t for t in tabs if t[0].startswith(gr.label + " - mean")), None)
        exp = [[PF._num(gr.x[i]), PF._num(gr.y[i]), PF._num(gr.yerr[i]),
                PF._num(np.ravel(gr.n)[i])] for i in range(len(gr.x))]
        good = good and t_ is not None and t_[1] == ["Mean", "SEM", "n"] and \
            [padded(r, 4) for r in t_[2]] == exp
    ok("F each line's mean, error and n as plotted are in a table of their own", good,
       [t[0] for t in tabs])
    first = files[0].read_bytes()
    g.btn_prism.click()
    cw.wait_exports()
    pump(3)
    files2 = sorted(folder.glob("*.prism"))
    ok("F sent again: a second file; the first is never overwritten",
       len(files2) == 2 and files[0].read_bytes() == first and
       files2[1].stem == files[0].stem + "_2" and len(OPENED) == 2,
       [f.name for f in files2])
    # ---- Save picture...
    pics = OUT / "pictures"
    pics.mkdir()
    asked = []
    for ext in ("png", "svg", "pdf"):
        cw._ask_picture_path = lambda folder_, name, ext=ext: asked.append((folder_, name)) or \
            str(pics / f"star.{ext}")
        g.select(s1["id"])
        g.btn_pic.click()
        cw.wait_exports()
        pump(2)
    made = sorted(f.name for f in pics.iterdir())
    ok("F Save picture...: PNG, SVG and PDF where the user says (asked with the star's name)",
       made == ["star.pdf", "star.png", "star.svg"] and
       all((pics / n).stat().st_size > 2000 for n in made) and
       asked[0][1] == ST.file_name(s1) and cw.last_said.startswith("Saved: star.pdf") and
       len(OPENED) == 2, (made, asked[:1], cw.last_said))
    cw._ask_picture_path = lambda folder_, name: ""
    g.btn_pic.click()
    cw.wait_exports()
    ok("F Save picture cancelled: nothing is written", sorted(f.name for f in pics.iterdir())
       == made and not cw.exports_running())
    # ---- the graph panel's own export: Prism is a file type; background = the same file
    b = cw.builder
    d = OUT / "panel"
    d.mkdir()
    sync_csv = b.export_table(str(d / "sync.csv"))
    t1 = b.export_in_background(str(d / "bg.csv"), "table")
    said = b.lbl_read.text()
    t2 = b.export_in_background(str(d / "bg.prism"), "prism")
    ok("F the graph panel: an export in the background is a task, not a box",
       t1 is not None and t1.kind == "export" and "in the background" in said and
       "in the background" in b.lbl_read.text() and APP.activeModalWidget() is None, said)
    t1.wait(120)
    t2.wait(120)
    pump(4, 0.02)
    ok("F ... the table written in the background is byte for byte the one written at once",
       t1.state == TK.DONE and Path(sync_csv).read_bytes() == Path(t1.result).read_bytes()
       and Path(sync_csv).stat().st_size > 5000, t1.error)
    said = b.lbl_read.text()
    sync_prism = b.export_prism(str(d / "sync.prism"))
    ta, _d = prism_tables(sync_prism)
    tb, _d = prism_tables(t2.result) if t2.state == TK.DONE else ([], None)
    ok("F ... and the .prism holds the same tables (titles, data sets, numbers)",
       t2.state == TK.DONE and [t[:3] for t in ta] == [t[:3] for t in tb] and len(ta) >= 3 and
       said.startswith("Saved:"), (t2.error, said))
    orig = QFileDialog.getSaveFileName
    seen = []
    try:
        QFileDialog.getSaveFileName = staticmethod(
            lambda *a, **k: seen.append(a[3] if len(a) > 3 else k.get("filter", "")) or
            (str(d / "asked"), "Prism file, with the graph made (*.prism)"))
        b._export_ask("table")
    finally:
        QFileDialog.getSaveFileName = orig
    TK.center().wait_all(120)
    pump(4, 0.02)
    ok("F 'Export table' offers Prism as a file type and writes it",
       seen and "Prism" in seen[0] and "Excel" in seen[0] and (d / "asked.prism").exists(),
       seen)
    cw.close()


# --------------------------------------------------------- G: the averages page
def part_g():
    print("\n=== G) 'Averages & kinetics': star, Open, Send to Prism ===", flush=True)
    cw = new_window()
    cw.show()
    pump(4)
    A, B, Cc, D = (row_of(cw, f"movie {x}") for x in "ABCD")
    cw.set_groups({A: "exp 1", B: "exp 1", Cc: "exp 2", D: "exp 2"}, ask=False)
    tick(cw, ["movie A", "movie B", "movie C", "movie D"])
    cw.show_page("average")
    cw.set_mode("runs")
    cw.ed_title.setText("")
    cw.chk_cells.setChecked(True)
    pump(2)
    view0 = cw.plot_settings()
    lines0 = [(C.legend_label(s), np.array(s.x, float), np.array(s.y, float))
              for s in cw.current()[0]]
    order0 = ticked(cw)
    fmt0 = {k: cb.isChecked() for k, cb in cw.chk_fmt.items()}
    BOXES.clear()
    cw.btn_star.click()
    sa = ST.load()[-1]
    ok("G one click on the averages page: a star of that page, named in plain words",
       sa["page"] == "averages" and "each movie" in sa["name"] and len(sa["movies"]) == 4 and
       "formats" not in sa["view"] and "kinetics" not in sa["view"] and
       sa["view"]["show"] == {"yerr": True, "xerr": False, "cells": True} and
       sa["view"]["mode"] == "runs" and ST.has_picture(sa["id"]) and not BOXES, sa["name"])
    # change everything, then open
    cw.set_mode("dishes")
    cw.chk_cells.setChecked(False)
    cw.chk_own_base.setChecked(False)
    cw.sp_base.setValue(3)
    tick(cw, ["movie E"])
    cw.show_page("graphs")
    cw.open_star(sa["id"])
    cw.wait_exports()
    pump(3)
    now = cw.plot_settings()
    lines1 = [(C.legend_label(s), np.array(s.x, float), np.array(s.y, float))
              for s in cw.current()[0]]
    ok("G Open: the averages page, the same movies, the same plot settings, 'Each cell' on",
       cw.tabs.currentIndex() == 1 and ticked(cw) == order0 and
       set(order0) == {A, B, Cc, D} and
       {k: v for k, v in now.items() if k not in ("formats", "kinetics")} ==
       {k: v for k, v in view0.items() if k not in ("formats", "kinetics")} and
       cw.chk_cells.isChecked() and cw.mode() == "runs", now)
    ok("G Open: the same lines, number for number", len(lines1) == 4 and all(
        a[0] == b_[0] and np.array_equal(a[1], b_[1]) and np.array_equal(a[2], b_[2],
                                                                         equal_nan=True)
        for a, b_ in zip(lines0, lines1)))
    ok("G the file types ticked for saving are not touched by a star",
       {k: cb.isChecked() for k, cb in cw.chk_fmt.items()} == fmt0)
    # ---- Send to Prism
    cw.show_page("starred")
    cw.gallery.select(sa["id"])
    OPENED.clear()
    PROGRESS.clear()
    cw.gallery.btn_prism.click()
    cw.wait_exports()
    pump(3)
    folder = Path(cw._default_folder()) / CW.STARRED_FOLDER
    mine = [f for f in folder.glob("*.prism") if f.stem.startswith(ST.file_name(sa))]
    ok("G Send to Prism: one .prism in 'Starred graphs', opened once, no progress box",
       len(mine) == 1 and len(OPENED) == 1 and same(OPENED[0], mine[0]) and not PROGRESS and
       cw.last_said.startswith("Sent to Prism:") and cw.tabs.currentIndex() == 2,
       ([f.name for f in mine], OPENED, cw.last_said))
    tabs, _doc = prism_tables(mine[0])
    main = tabs[0]
    reps = main[3].get("replicatesCount")
    want = trace_rows(lines0[0][1], [y for _l, _x, y in lines0], reps)
    got = [padded(r, len(want[0])) for r in main[2]]
    ok("G its graph table: one data set per movie, exactly the numbers of the lines",
       main[1] == [l_ for l_, _x, _y in lines0] and reps == 10 and got == want,
       (main[1], reps, next(((a, b_) for a, b_ in zip(got, want) if a != b_), "")))
    # ---- experiments (mean of movie means): the same tables as the usual Save
    cw.show_page("average")
    cw.set_mode("dishes")
    pump(2)
    sd = cw.star_now()
    usual = cw.save_to(str(OUT / "usual"), "usual", formats=["prism"])
    cw.set_mode("pooled")
    cw.star_to_prism(sd["id"])
    cw.wait_exports()
    pump(3)
    mine = [f for f in folder.glob("*.prism") if f.stem.startswith(ST.file_name(sd))]
    ta = prism_tables(usual[0])[0] if usual else []
    tb = prism_tables(mine[0])[0] if mine else []
    ok("G a star of experiments: its .prism holds the same tables as the usual Save "
       "(titles, data sets, every number)", len(mine) == 1 and len(ta) >= 1 and
       [t[1:3] for t in ta] == [t[1:3] for t in tb] and "experiments" in sd["name"] and
       cw.mode() == "dishes", (sd["name"], [t[0] for t in tb]))
    # ---- a kinetics graph
    cw.show_page("average")
    key = next(iter(cw.chk_kin))
    cw.set_graph(key)
    pump(2)
    sk = cw.star_now()
    cw.set_graph(CW.GRAPH_TIME)
    OPENED.clear()
    cw.star_to_prism(sk["id"])
    cw.wait_exports()
    pump(3)
    from peterpiper import kinetics as K
    ok("G a kinetics graph: starred under its name; Open shows it again; its own .prism is "
       "the one opened", sk["view"]["graph"] == key and K.PARAM_NAMES[key] in sk["title"] and
       cw.graph() == key and len(OPENED) == 1 and Path(OPENED[0]).suffix == ".prism" and
       Path(OPENED[0]).stem.endswith("_" + K.FILE_TAGS[key]) and Path(OPENED[0]).exists()
       and cw.last_said.startswith("Sent to Prism: " + Path(OPENED[0]).name + " and 1 more"),
       (sk["title"], OPENED, [Path(f).name for f in cw.saved]))
    cw.close()
    return sa


# --------------------------------------------------- H: saving in the background
def xlsx_values(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    return {ws.title: [[c.value for c in row] for row in ws.iter_rows()] for ws in wb}


def part_h():
    print("\n=== H) saving in the background ===", flush=True)
    from peterpiper import outlog
    from peterpiper import presets as PR
    cw = new_window()
    cw.show()
    pump(4)
    A, B, Cc, D = (row_of(cw, f"movie {x}") for x in "ABCD")
    tick(cw, ["movie A", "movie B", "movie C", "movie D"])
    cw.show_page("average")
    cw.set_graph(CW.GRAPH_TIME)
    cw.set_mode("dishes")
    pump(2)
    fmts = ["prism", "png", "svg", "csv", "xlsx"]
    PROGRESS.clear()
    sync = cw.save_to(str(OUT / "exp_sync"), "cmp", formats=fmts)
    ok("H (save_to still writes at once, with its progress box, and returns the files)",
       len(sync) >= 5 and all(Path(f).exists() for f in sync) and len(PROGRESS) == 1 and
       cw.saved == sync, [Path(f).name for f in sync])
    PROGRESS.clear()
    BOXES.clear()
    t0 = time.perf_counter()
    task = cw.save_in_background(str(OUT / "exp_bg"), "cmp", formats=fmts)
    dt = (time.perf_counter() - t0) * 1000
    ok(f"H save_in_background returns at once ({dt:.0f} ms): a task of the task list, no "
       "progress box, no modal window", task is not None and task.kind == "export" and
       task in TK.center().tasks() and not PROGRESS and APP.activeModalWidget() is None and
       cw.exports_running() == 1 and "in the background" in cw.last_said, cw.last_said)
    # the window is used while the files are written: another view, other movies
    cw.set_mode("runs")
    cw.chk_cells.setChecked(True)
    tick(cw, ["movie E", "movie F"], wait=False)
    cw.show_page("graphs")
    pump(3)
    ok("H the window answers while it is written (the view was changed meanwhile)",
       cw.page() == "graphs" and cw.mode() == "runs")
    ok("H wait_exports: written", cw.wait_exports() and task.state == TK.DONE, task.error)
    pump(2)
    bg = list(task.result or [])
    ok("H the same files as save_to (names, in order) - of the view when Save was asked",
       [Path(f).name for f in bg] == [Path(f).name for f in sync] and
       all(Path(f).exists() for f in bg) and cw.saved == bg, [Path(f).name for f in bg])
    same_bytes = [Path(a).name for a, b_ in zip(sync, bg) if Path(a).suffix in (".csv", ".png")
                  and Path(a).read_bytes() == Path(b_).read_bytes()]
    n_plain = sum(1 for f in sync if Path(f).suffix in (".csv", ".png"))
    ok(f"H byte for byte the same: every CSV and the PNG ({n_plain} files)",
       len(same_bytes) == n_plain and n_plain >= 3, same_bytes)
    pa = next(f for f in sync if f.endswith(".prism"))
    pb = next(f for f in bg if f.endswith(".prism"))
    xa = next(f for f in sync if f.endswith(".xlsx"))
    xb = next(f for f in bg if f.endswith(".xlsx"))
    ok("H the .prism holds the same tables and the .xlsx the same cells (these two files "
       "carry a time stamp / random ids, so their bytes differ by design)",
       [t[:3] for t in prism_tables(pa)[0]] == [t[:3] for t in prism_tables(pb)[0]] and
       xlsx_values(xa) == xlsx_values(xb))
    ok("H a calm line instead of a box: 'Saved: <file> and n more - Show in folder'",
       cw.last_said.startswith(f"Saved: {Path(bg[0]).name} and {len(bg) - 1} more") and
       "Show in folder" in cw.last_said and not BOXES and
       cw.lbl_status.property("role") == "ok" and
       Path(bg[1]).name in cw.lbl_status.toolTip(), cw.last_said)
    REVEALED.clear()
    cw._status_link("show")
    ok("H its link shows the file in its folder", len(REVEALED) == 1 and
       same(REVEALED[0], bg[0]))
    logged = [e for e in outlog.entries() if e.get("name") == "cmp"]
    ok("H both saves are in the log of saved files", len(logged) == 2 and
       sorted(len(e["files"]) for e in logged) == [len(sync), len(bg)], len(logged))
    # ---- Save... (the button)
    cw.show_page("average")
    tick(cw, ["movie A", "movie B", "movie C", "movie D"])
    for k, cb in cw.chk_fmt.items():
        cb.setChecked(k in ("csv", "png"))
    cw._save_opts.exec = lambda: QDialog.Accepted
    cw._ask_save_path = lambda folder, name: str(OUT / "clicked" / "by button.prism")
    BOXES.clear()
    PROGRESS.clear()
    cw._save_clicked()
    running = cw.exports_running()
    cw.wait_exports()
    pump(2)
    ok("H Save...: written in the background - no 'Saved' box to click away, no progress box",
       running == 1 and not BOXES and not PROGRESS and
       (OUT / "clicked" / "by button.csv").exists() and
       (OUT / "clicked" / "by button.png").exists() and
       cw.last_said.startswith("Saved: by button"), (BOXES, cw.last_said))
    for cb in cw.chk_fmt.values():
        cb.setChecked(False)
    BOXES.clear()
    r = cw.save_in_background(str(OUT / "none"), "none")
    ok("H no file type ticked: a plain line, nothing written",
       r is None and "tick at least one file type" in cw.last_said and
       not (OUT / "none").exists() and not BOXES, cw.last_said)
    # ---- it fails: said plainly
    bad = OUT / "not_a_folder"
    bad.write_text("x")
    t_bad = cw.save_in_background(str(bad), "x", formats=["csv"])
    cw.wait_exports()
    pump(2)
    ok("H a save that cannot be written: a plain line (no box, no stack trace)",
       t_bad is not None and t_bad.state == TK.FAILED and
       cw.last_said.startswith("Could not save 'x':") and "Traceback" not in cw.last_said and
       'File "' not in cw.last_said and cw.lbl_status.property("role") == "warn" and not BOXES,
       cw.last_said)
    # ---- batch save
    for k, cb in cw.chk_fmt.items():
        cb.setChecked(k == "csv")
    cw.set_mode("runs")
    p1 = PR.save(PR.folder() / "each movie.json", "each movie", plot=cw.plot_settings())
    cw.set_mode("dishes")
    p2 = PR.save(PR.folder() / "experiments.json", "experiments", plot=cw.plot_settings())
    cw.set_mode("pooled")
    keep = cw.plot_settings()
    res_sync = cw.batch_save([p1, p2], str(OUT / "batch_sync"))
    BOXES.clear()
    PROGRESS.clear()
    tb = cw.batch_save_in_background([p1, p2], str(OUT / "batch_bg"))
    back = cw.plot_settings() == keep
    cw.wait_exports()
    pump(2)
    fs = sorted(f.name for f in (OUT / "batch_sync").iterdir())
    fb = sorted(f.name for f in (OUT / "batch_bg").iterdir())
    ok("H batch save in the background: the same files with the same bytes as batch_save",
       tb is not None and tb.state == TK.DONE and fs == fb and len(fs) >= 4 and all(
           (OUT / "batch_sync" / n).read_bytes() == (OUT / "batch_bg" / n).read_bytes()
           for n in fs), (fs, fb, tb and tb.error))
    ok("H ... the view is put back at once; a line (not a box) sums it up",
       back and not BOXES and not PROGRESS and
       cw.last_said.startswith(f"Batch save: {len(fb)} files saved for 2 plot settings") and
       [n for n, _t in cw.batch_result] == [n for n, _t in res_sync], cw.last_said)
    # ---- closing the window does not lose the save
    cw.set_mode("dishes")
    t_close = cw.save_in_background(str(OUT / "closing"), "closing", formats=["csv", "png"])
    cw.close()
    cw.deleteLater()
    pump(3)
    TK.center().wait_all(180)
    pump(5, 0.02)
    ok("H the window closed while it was being written: the files are there, and logged",
       t_close is not None and t_close.state == TK.DONE and len(t_close.result) >= 2 and
       all(Path(f).exists() and Path(f).stat().st_size > 0 for f in t_close.result) and
       any(e.get("name") == "closing" for e in outlog.entries()), t_close and t_close.error)


# ------------------------------------------------------------- I: how it looks
def fits(widget, text=None, pad=0):
    fm = QFontMetrics(widget.font())
    return fm.horizontalAdvance(text if text is not None else widget.text()) + pad <= widget.width()


def inside(widget, outer):
    tl = widget.mapTo(outer, QPoint(0, 0))
    return tl.x() >= 0 and tl.y() >= 0 and tl.x() + widget.width() <= outer.width() and \
        tl.y() + widget.height() <= outer.height()


def make_stars(cw, n):
    """n stars made by the window itself (real pictures): different graphs and movies."""
    b = cw.builder
    made = 0
    sets = [list("ABC"), list("DEF"), list("ABCD"), list("EF"), list("GH"), list("ABCDEF"),
            list("CD"), list("GHIJ"), list("AB"), list("IJKL")]
    views = [dict(split="run", show_cells=False), dict(split="group", show_cells=True),
             dict(split="pool", show_cells=True, error="SEM")]
    i = 0
    while made < n and i < 60:
        tick(cw, [f"movie {x}" for x in sets[i % len(sets)]])
        if i % 4 == 3:
            cw.show_page("average")
            cw.set_mode(("runs", "dishes", "pooled")[(i // 4) % 3])
            pump(2)
        else:
            cw.show_page("graphs")
            b.set_spec(replace(b.spec(), **views[i % 3]))
            b.settle()
            pump(2)
        before = ST.count()
        cw.star_now()
        made += ST.count() - before
        i += 1
    return made


def check_page(cw, tag, n):
    g = cw.gallery
    cw.show_page("starred")
    pump(6, 0.02)
    bad = []
    if n == 0:
        if g.stack.currentWidget() is not g.lbl_empty or g.bar.isVisible():
            bad.append("the hint is not shown")
        if g.lbl_empty.heightForWidth(g.lbl_empty.width()) > g.lbl_empty.height():
            bad.append("the hint is cut off")
    else:
        if g.stack.currentWidget() is not g.list or g.list.count() != n:
            bad.append(f"{g.list.count()} cards for {n} stars")
        for bt in g.buttons:
            if not bt.isVisible() or bt.sizeHint().width() > bt.width() or \
                    not fits(bt, pad=10) or not inside(bt, g):
                bad.append(f"button '{bt.text()}' {bt.width()} px")
        if g.bar.height() < g.bar.layout().heightForWidth(g.bar.width()):
            bad.append("the buttons' row is cut off")
        cols = g.list.columns()
        card_w = g.list.gridSize().width() - 2 * SV.GAP
        if cols < 3 or card_w < SV.CARD_MIN_W:
            bad.append(f"{cols} columns of {card_w} px")
        top = g.list.visualItemRect(g.list.item(0)).top()
        in_row = sum(1 for k in range(n) if g.list.visualItemRect(g.list.item(k)).top() == top)
        last = g.list.visualItemRect(g.list.item(in_row - 1))
        if in_row != min(n, cols) or last.right() > g.list.viewport().width():
            bad.append(f"{in_row} cards in the first row, room for {cols}")
        if g.list.horizontalScrollBar().isVisible():
            bad.append("a horizontal scroll bar")
        fm = QFontMetrics(g.list.font())
        for s in g.stars():
            sub = " · ".join(x for x in (ST.when_text(s), ST.movies_text(s)) if x)
            if fm.horizontalAdvance(sub) > card_w - 2 * SV.PAD:
                bad.append(f"date line of '{s['name']}'")
            if not g.list.cards.name_fits(s["name"], card_w) and \
                    s["name"] not in g.list.item(g.stars().index(s)).toolTip():
                bad.append(f"name of '{s['name']}'")
        if not g.lbl_head.isVisible() or \
                g.lbl_head.heightForWidth(g.lbl_head.width()) > g.lbl_head.height():
            bad.append("the page's first line is cut off")
    if not inside(g, cw) or not inside(cw.btn_close, cw):
        bad.append("the page does not fit the window")
    ok(f"I {tag}: the Starred page with {n} star{'s' if n != 1 else ''} - nothing cut off",
       not bad, bad)
    p = shot(cw, f"starred_{n}_{tag}")
    ok(f"I screenshot {p.name}", p.stat().st_size > 15000)


def part_i():
    print("\n=== I) 1366 x 768, both themes ===", flush=True)
    TK.center().clear_ended()             # (part H's failed save is not part of the picture)
    for theme in ("midnight", "daylight"):
        TH.apply(APP, theme, PT)
        clear_stars()
        cw = new_window()
        cw.show()
        pump(6, 0.02)
        for x in "ABCDEF":
            cw.set_groups({row_of(cw, f"movie {x}"): "exp 1" if x in "ABC" else "exp 2"},
                          ask=False)
        tick(cw, ["movie A", "movie B", "movie C", "movie D"])
        for page in ("graphs", "average"):
            cw.show_page(page)
            if page == "graphs":
                cw.builder.set_spec(replace(cw.builder.spec(), split="group", show_cells=True))
                cw.builder.settle()
            pump(6, 0.02)
            tb = cw.tabs.tabBar()
            fm = QFontMetrics(tb.font())
            bad = []
            if not cw.btn_star.isVisible() or cw.btn_star.sizeHint().width() > \
                    cw.btn_star.width() or not fits(cw.btn_star, pad=10) or \
                    not inside(cw.btn_star, cw):
                bad.append(f"the star button {cw.btn_star.width()} px")
            if cw.btn_star.height() > tb.height() + 8:
                bad.append(f"the button {cw.btn_star.height()} px is taller than the tabs "
                           f"{tb.height()} px")
            for i in range(cw.tabs.count()):
                if tb.tabRect(i).width() < fm.horizontalAdvance(cw.tabs.tabText(i).replace(
                        "&&", "&")):
                    bad.append(f"tab '{cw.tabs.tabText(i)}'")
            if any(b.isVisible() for b in tb.findChildren(QToolButton)):
                bad.append("the tabs scroll")
            if tb.tabRect(cw.tabs.count() - 1).right() + tb.x() > cw.btn_star.x():
                bad.append("the tabs run under the star button")
            ok(f"I {theme}, page '{page}': the star button and the three tabs show their "
               "whole text", not bad, bad)
            if page == "graphs":
                cw.star_now()
                pump(3)
                lab = cw.lbl_status
                ok(f"I {theme}: the line under the graph is whole (not cut off) and the "
                   "Close button keeps its place",
                   lab.heightForWidth(lab.width()) <= lab.height() and inside(lab, cw) and
                   inside(cw.btn_close, cw) and fits(cw.btn_close, pad=10),
                   (lab.width(), lab.height(), lab.heightForWidth(lab.width())))
                p = shot(cw, f"compare_star_button_{theme}")
                ok(f"I screenshot {p.name}", p.stat().st_size > 20000)
                clear_stars()
                cw._star_count()
        check_page(cw, theme, 0)
        ok(f"I {theme}: no stars - a friendly hint in one sentence or two",
           "No starred graphs yet" in cw.gallery.lbl_empty.text() and
           cw.tabs.tabText(2) == "★ Starred")
        make_stars(cw, 1)
        check_page(cw, theme, 1)
        make_stars(cw, 5)
        check_page(cw, theme, ST.count())
        ok(f"I {theme}: six stars made by the window", ST.count() == 6, ST.count())
        make_stars(cw, 14)
        long = ("A very long name that somebody typed for a starred graph to remember what "
                "it was about")
        cw.show_page("starred")
        cw.gallery.select(ST.load()[-1]["id"])
        cw.gallery.rename_current(long)
        check_page(cw, theme, ST.count())
        ok(f"I {theme}: twenty stars - the cards scroll, the buttons stay in view",
           ST.count() == 20 and cw.gallery.list.verticalScrollBar().maximum() > 0 and
           inside(cw.gallery.bar, cw), ST.count())
        cw.close()
    TH.apply(APP, "midnight", PT)
    clear_stars()


# ------------------------------------------------------------- J: the colours
def part_j():
    print("\n=== J) the colour ramp: the same colours as before ===", flush=True)

    def before(v, lo, hi, log=False):              # the 4.3 code, one value at a time
        v = np.asarray(v, float)
        if log:
            with np.errstate(divide="ignore", invalid="ignore"):
                v, lo, hi = np.log10(v), math.log10(lo) if lo > 0 else lo, \
                    math.log10(hi) if hi > 0 else hi
        span = (hi - lo) if hi > lo else 1.0
        return [G.ramp((x - lo) / span) for x in v]
    rng = np.random.default_rng(1)
    v = rng.normal(0, 3, 60000)
    v[::97] = np.nan
    v[::991] = np.inf
    v[5::991] = -np.inf
    cases = [(v, -2.0, 2.5, False), (np.linspace(-1, 2, 40001), 0.0, 1.0, False),
             (np.arange(0, 129 * 4 + 1) / (128.0 * 4), 0.0, 1.0, False),
             (rng.random(5000) * 1e6, 5.0, 5.0, False),
             (rng.random(20000) * 1e6 + 1e-3, 1e-3, 1e6, True),
             (np.array([0.0, -1.0, 3.0, np.nan]), 0.5, 2.0, True),
             (np.zeros(0), 0.0, 1.0, False), (np.array([1.5]), 1.0, 2.0, False)]
    bad = 0
    for v_, lo, hi, lg in cases:
        with np.errstate(all="ignore"):
            bad += before(v_, lo, hi, lg) != G.ramp_many(v_, lo, hi, lg)
    ok("J ramp_many: value for value the colours of the one-at-a-time code (8 cases: "
       "NaN, ±inf, exact half steps, hi = lo, log)", bad == 0, bad)


def main() -> int:
    t = time.perf_counter()
    make_all()
    print(f"   made {len(FILES)} run files in {time.perf_counter() - t:.1f} s", flush=True)
    keep = {}

    def b_():
        keep["s1"], keep["s2"], keep["spec0"] = part_b()
    parts = [part_a, b_, lambda: part_c(keep["s1"], keep["spec0"]), part_d,
             lambda: part_e(keep["s1"], keep["s2"]), lambda: part_f(keep["s1"]), part_g,
             part_h, part_i, part_j]
    names = "abcdefghij"
    for name, part in zip(names, parts):
        try:
            part()
        except Exception as e:                                     # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"part {name.upper()} ran without an error", False, repr(e))
    ok("nothing was opened for real, and no box popped up outside the checks above",
       all(str(p).lower().endswith(".prism") for p in OPENED), OPENED)
    print("Screenshots: " + ", ".join(str(p) for p in SHOT_FILES))
    total = N[0] + len(FAILS)
    print(f"\n{N[0]} / {total} checks passed")
    if FAILS:
        print("FAILED: " + "; ".join(FAILS))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
