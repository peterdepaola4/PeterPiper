"""
Developer test (not shipped): PeterPiper 4.5 - smart detect on a folder of movies.
Made-up movies only (made here from fixed seeds; channels "Green" and "Red"; made-up
file and folder names; 24 round nuclei per movie, 8 of them dim). No lab data.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
    QT_QPA_FONTDIR=C:/Windows/Fonts python dev_tests/test_v45_smart.py

A) THE LEARNER (smartlearn.py, no window)
   the numbers per cell; nothing is learned from too few answers; the same answers
   give the same rule; unsure cells and spot checks (the same movie: the same ones);
   the guess is logged before the answer and 'Back' takes it back; leave-one-out
   score; one file per kind; another pixel size is another kind; forget
B) THE FOLDER
   movies are found where they are, in nested folders - no file is moved, made or
   changed by looking; grouped by folder and kind; 'new kind: starts from nothing'
   / 'same kind as before'; a movie analysed already is unticked
C) A RUN (3 movies, one new kind)
   movie 1 asks what to outline, the picture and the outline - once; the 'user' keeps
   bright cells and leaves dim ones out; the whole-picture check flips cells by a
   click; the card is filled in (cell type from the file name, the channels with
   their use, the unused one grey); movies chosen by name start right away; a kind
   it knows needs two clicks; movies 2 and 3 ask none of the kind's questions,
   the rule leaves the dim cells out by itself, asks its spot checks and counts how
   often its guess was the answer; the next movie was prepared meanwhile; every
   movie is exported, is in the list of runs, and its file says how its cells were
   chosen (Methods) and what the cell type was (Compare reads it)
D) THE SAME BY HAND
   the same choices through the analysis window's own controls give the same ROIs,
   included cells, background and measured numbers, number for number
E) STOP HERE
   keeps the movie as an unfinished analysis; the movies after it are not opened
F) EARLIER ANALYSES
   listed with how they were made; pre-ticked only when picked or checked by hand;
   learning shows the leave-one-out result before anything is used; 'Start from
   nothing' uses nothing; asked once per kind
G) LOOKS  nothing cut off at 1366 x 768; screenshots into _out/shots/v45_smart_*.png
H) ONE MOVIE, AND A KIND IT KNOWS
   a movie chosen by name starts right away; once 27 of its last 30 guesses were
   right a movie is two clicks; the start window has 'Smart detect' beside 'Analyse
   movies'

One part only:  python dev_tests/test_v45_smart.py C
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_smart"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ["PETERPIPER_RESULTS"] = str(OUT / "PeterPiper results")
os.environ["PETERPIPER_NO_UPDATE_CHECK"] = "1"
os.environ.setdefault("PETERPIPER_TRACK_PROCS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, str(REPO / "app"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass

from PySide6.QtCore import Qt                                          # noqa: E402
from PySide6.QtWidgets import (QApplication, QLabel, QMessageBox,      # noqa: E402
                               QPushButton, QWidget)

APP = QApplication.instance() or QApplication([])

import numpy as np                                                     # noqa: E402
from peterpiper import history                                         # noqa: E402
from peterpiper import platforms                                       # noqa: E402
from peterpiper import roifile                                         # noqa: E402
from peterpiper import smartlearn as SL                                # noqa: E402
from peterpiper import sysmem                                          # noqa: E402
from peterpiper.config import Experiment, Settings                     # noqa: E402
from peterpiper.gui import smartfolder as SF                           # noqa: E402
from peterpiper.gui import smartpick as SP                             # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402
from peterpiper.nd2io import ImageSource                               # noqa: E402
from peterpiper.segment import Roi                                     # noqa: E402

RESULTS = []
QMessageBox.exec = lambda self: 0
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
W.base_font_pt()
TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
sysmem.fake(available=16e9)
PARTS = [a.upper() for a in sys.argv[1:]] or ["A", "B", "C", "D", "E", "F", "G", "H"]


def _no_bin(path, *a, **k):                       # (never the real Recycle Bin in a test)
    Path(path).unlink()
    return ""


platforms.move_to_trash = _no_bin


def ok(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f"  [{extra}]" if extra != "" else ""),
          flush=True)


def pump(sec=0.2):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.005)


def wait(w, limit=180):
    t = time.time()
    pump(0.2)
    while (w._busy_now() or w.bg_busy() or w.retracking() or w._retrack_timer.isActive()) \
            and time.time() - t < limit:
        pump(0.05)
    pump(0.3)


# ==========================================================================
#  Made-up movies: 24 nuclei on a grid, every third one dim
# ==========================================================================
T, H, WD = 6, 240, 360
UM, SPF = 0.5, 30.0
N_CELLS = 24
CHANNELS = ("Green", "Red")
EMISSION = [522.0, 610.0]
OBJECTIVE = "Made-up 20x"


def centre(n, t=0):
    return 30.0 + 60.0 * (n // 6) + 0.3 * t, 30.0 + 60.0 * (n % 6) + 0.2 * t


def is_dim(n):
    return n % 3 == 0


def cell_of(roi):
    """The grid number of the nucleus an outline belongs to."""
    cy, cx = roi.centroid
    return int(np.argmin([(cy - centre(n)[0]) ** 2 + (cx - centre(n)[1]) ** 2
                          for n in range(N_CELLS)]))


def make_frames(seed):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:WD]
    out = np.zeros((T, len(CHANNELS), H, WD), np.uint16)
    amps = [(430.0 + 60.0 * rng.random()) if is_dim(n) else (1500.0 + 300.0 * rng.random())
            for n in range(N_CELLS)]
    for t in range(T):
        st = np.full((len(CHANNELS), H, WD), 200.0)
        for n in range(N_CELLS):
            cy, cx = centre(n, t)
            inside = (yy - cy) ** 2 + (xx - cx) ** 2 < 9.0 ** 2
            st[0][inside] += amps[n]
            st[1][inside] += 0.5 * amps[n]
        st += rng.normal(0, 8, st.shape)
        out[t] = np.clip(np.round(st), 0, 65535).astype(np.uint16)
    return out


FRAMES = {}
SEEDS = {}
OPENED = []                                        # every movie opened for analysis


def frames_of(path):
    name = Path(path).name
    seed = SEEDS.setdefault(name, 100 + len(SEEDS))
    if seed not in FRAMES:
        FRAMES[seed] = make_frames(seed)
    return FRAMES[seed]


class Movie(ImageSource):
    def __init__(self, path):
        self.path = str(path)
        self.frames = frames_of(path)
        self.channels = list(CHANNELS)
        self.n_timepoints, self.height, self.width = T, H, WD
        self.um_per_px, self.objective = UM, OBJECTIVE
        self.emission_nm = list(EMISSION)

    def frame(self, t):
        return self.frames[int(t)]


def fake_file(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((f"stands in for {path.name} " * 60).encode())
    return str(path)


def read_movie(path):
    return dict(channels=list(CHANNELS), um=UM, objective=OBJECTIVE, n_timepoints=T,
                emission=list(EMISSION))


def experiment(path):
    p = Path(path)
    out = p.parent / f"OUTPUT_{p.stem}" / "results"
    out.mkdir(parents=True, exist_ok=True)
    exp = Experiment(nd2_path=str(p), out_dir=str(out), channels=list(CHANNELS),
                     n_timepoints=T, width=WD, height=H, um_per_px=UM, seconds_per_frame=SPF,
                     objective=OBJECTIVE)
    exp.export_tiffs = False
    return exp


def open_movie(path):
    OPENED.append(Path(path).name)
    return Movie(path), experiment(path), ""


SP.screen_box = lambda widget: (1366, 728)        # a small laptop screen, task bar off
SF.read_movie = read_movie
SF.open_movie = open_movie
import peterpiper.nd2io as _nd2io                                      # noqa: E402

_nd2io.open_source = lambda path, position=0: Movie(path)

from peterpiper.gui.clickwin import ClickWindow                        # noqa: E402

ClickWindow._ask_previous_run = lambda self, runs, **k: None
ClickWindow._paths_ok = lambda self, *a, **k: True


def tree_files(root):
    return sorted(str(p.relative_to(root)) for p in Path(root).rglob("*") if p.is_file())


def fits(dlg):
    """'' when nothing is cut off: the window fits 1366 x 768 with the task bar, every
    visible part lies inside its parent, every text has the room it asks for."""
    bad = []
    if dlg.width() > 1366 or dlg.height() > 728:
        bad.append(f"window {dlg.width()} x {dlg.height()}")
    for c in dlg.findChildren(QWidget):
        if not c.isVisibleTo(dlg):
            continue
        p = c.parentWidget()
        g = c.geometry()
        if p is not None and (g.left() < -1 or g.top() < -1 or g.right() > p.width() + 1
                              or g.bottom() > p.height() + 1):
            bad.append(f"{type(c).__name__} '{getattr(c, 'text', lambda: '')()}' outside")
        if isinstance(c, (QLabel, QPushButton)) and c.text():
            if isinstance(c, QLabel) and (c.wordWrap() or "<" in c.text()):
                continue
            need = c.fontMetrics().horizontalAdvance(c.text().replace("&&", "&"))
            if need > c.width() + 2:
                bad.append(f"'{c.text()}' needs {need} px, has {c.width()}")
    return "; ".join(bad)


# ==========================================================================
#  A) the learner
# ==========================================================================
def synth_cells(seed, n=30):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:300, 0:400]
    st = np.full((2, 300, 400), 200.0)
    rois, kept = [], []
    for i in range(n):
        cy, cx = 25 + 50 * (i // 6), 30 + 60 * (i % 6)
        m = (yy - cy) ** 2 + (xx - cx) ** 2 < 81
        bright = i % 3 != 0
        st[0][m] += 1500.0 if bright else 300.0 + 100.0 * rng.random()
        st[1][m] += 600.0
        rois.append(Roi((cy - 9, cx - 9, cy + 10, cx + 10), m[cy - 9:cy + 10, cx - 9:cx + 10].copy(),
                        "nucleus"))
        kept.append(int(bright))
    st += rng.normal(0, 8, st.shape)
    return np.clip(st, 0, 65535).astype(np.uint16), rois, kept


def part_a():
    names = ["Green", "Red"]
    st, rois, kept = synth_cells(1)
    f = SL.features(st, rois, names, 0.5)
    ok("A1 numbers per cell: area, circularity, edge, and two per channel",
       sorted(f) == ["area", "circ", "edge", "rel_Green", "rel_Red", "snr_Green", "snr_Red"]
       and all(len(v) == len(rois) for v in f.values()), sorted(f))
    ok("A1 a disc of radius 9 px at 0.5 um: about 63 um2, round, not at the edge",
       55 < f["area"][7] < 70 and f["circ"][7] > 0.8 and f["edge"][7] == 0.0,
       (round(f["area"][7], 1), round(f["circ"][7], 2)))
    rim = Roi((3, 3, 22, 22), rois[7].mask.copy(), "nucleus")
    ok("A1 a cell in the outer 6 um of the image counts as 'at the edge'",
       SL.features(st, [rim, rois[7]], names, 0.5)["edge"] == [1.0, 0.0])
    X = SL.matrix(f, names)
    ok("A1 the table: one row per cell, columns in a fixed order",
       X.shape == (len(rois), len(SL.columns(names))) and np.isfinite(X).all(), X.shape)
    mem = SL.Memory(channels=names, um=0.5, objective="20x",
                    plan=[dict(comp="nucleus", channel="Green")])
    ok("A2 nothing learned from nothing", mem.model() is None)
    mem.add_movie("k0", "tiny", {k: v[:12] for k, v in f.items()}, kept[:12])
    ok("A2 12 answers are too few: still no rule", mem.model() is None)
    ok("A2 only kept cells: no rule (it needs both kinds)",
       SL.fit(X, [1] * len(rois)) is None)
    mem.movies = []
    mem.add_movie("k1", "one", f, kept)
    m1 = mem.model()
    ok("A3 30 answers, 20 kept and 10 left out: a rule", m1 is not None and m1["n"] == 30
       and m1["kept"] == 20, m1 and (m1["n"], m1["kept"]))
    ok("A3 the same answers give the same rule, number for number",
       SL.fit(X, kept) == SL.fit(X.copy(), list(kept)))
    st2, rois2, kept2 = synth_cells(2)
    f2 = SL.features(st2, rois2, names, 0.5)
    p = SL.predict(m1, SL.matrix(f2, names))
    ok("A3 on a movie it has not seen it keeps the bright and leaves out the dim",
       bool(((p >= 0.5) == np.array(kept2, bool)).all()), round(float(p.min()), 3))
    c1, c2 = SL.choose(p, len(p), key="k2"), SL.choose(p, len(p), key="k2")
    ok("A4 spot checks: 2 cells it is sure about, the same ones for the same movie",
       len(c1["spot"]) == SL.SPOT and c1["ask"] == c2["ask"] and c1["spot"] == c2["spot"]
       and set(c1["spot"]) <= set(c1["ask"]), c1["ask"])
    ok("A4 another movie gets other spot checks",
       SL.choose(p, len(p), key="another")["spot"] != c1["spot"])
    pu = np.array([0.5, 0.6, 0.9, 0.1, 0.3, 0.74, 0.26, 0.99, 0.45, 0.55, 0.52])
    cu = SL.choose(pu, len(pu), key="u", spot=0)
    ok("A4 unsure = 0.25 < p < 0.75, at most 6 asked, the least sure among them",
       len(cu["ask"]) == SL.MAX_ASK and set(cu["ask"]) == {0, 10, 8, 9, 1, 4}, sorted(cu["ask"]))
    c0 = SL.choose(None, 10, unusual=[3, 4, 99])
    ok("A4 nothing learned: every cell kept, the unusual ones asked, no spot check",
       bool(c0["keep"].all()) and c0["ask"] == [3, 4] and c0["spot"] == [] and not c0["learned"])
    mem.note_answer(True, True, 0.9)
    mem.note_answer(True, False, 0.6, spot=True)
    mem.note_answer(False, False, 0.2)
    ok("A5 the score counts the guesses made before the answers", mem.score() == (2, 3)
       and mem.spot_score() == (0, 1), (mem.score(), mem.spot_score()))
    mem.take_back_answer()
    ok("A5 'Back' takes the last answer out of the score", mem.score() == (1, 2))
    mem.add_movie("k2", "two", f2, kept2)
    res = SL.held_out(mem.movies, names)
    ok("A6 leave-one-out: each movie scored by a rule that did not see it",
       res is not None and res["movies"] == 2 and res["n"] == 60 and res["right"] == 60
       and res["kept_n"] == 40 and res["out_n"] == 20, res)
    ok("A6 said in plain words, with the numbers",
       "60 of 60" in SL.held_out_text(res) and "Too few" in SL.held_out_text(None),
       SL.held_out_text(res))
    ok("A6 one movie alone cannot be tested on itself", SL.held_out(mem.movies[:1], names) is None)
    mem.add_movie("k2", "two again", f2, [1] * len(kept2))
    ok("A7 a movie done again replaces itself", len(mem.movies) == 2
       and mem.movies[-1]["name"] == "two again")
    mem.movies[-1]["kept"] = list(kept2)
    path = SL.save(mem)
    back = SL.find(names, 0.5, "20x")
    ok("A7 one file per kind in the profile's 'Smart detect' folder",
       path.parent.name == "Smart detect" and path.parent.parent == OUT / "home" / path.parent.parent.name
       or path.parent.name == "Smart detect", str(path.relative_to(OUT)))
    ok("A7 found again by channels, objective and pixel size - with its cells and score",
       back is not None and back.id == mem.id and back.n_cells() == 60
       and back.score() == (1, 2) and back.name().startswith("nucleus on Green"),
       back and back.name())
    ok("A7 another pixel size, objective or channel list is another kind",
       SL.find(names, 0.65, "20x") is None and SL.find(names, 0.5, "40x") is None
       and SL.find(["Green", "Blue"], 0.5, "20x") is None)
    ok("A7 what a channel is outlined for",
       back.uses() == {"Green": "nucleus", "Red": ""}
       and SL.plan_from_uses({"Green": "cell", "Red": "nucleus"}, names, lead="cell")
       == [dict(comp="cell", channel="Green"), dict(comp="nucleus", channel="Red")])
    ok("A8 forget removes the memory", SL.forget(back) and SL.find(names, 0.5, "20x") is None
       and not path.exists())
    know = SL.Memory(channels=names, um=0.5, plan=[dict(comp="nucleus", channel="Green")])
    ok("A10 before it has guessed 30 times: 2 spot checks in every movie",
       not know.trusted() and [know.spots_for(f"m{i}") for i in range(6)] == [SL.SPOT] * 6)
    for i in range(30):
        know.note_answer(True, i < 27, 0.9)          # 27 of 30 right
    spots = [know.spots_for(f"m{i}") for i in range(60)]
    ok("A10 27 of its last 30 guesses right: it knows this kind - a spot check only in "
       "about one movie of three, and then a single one",
       know.trusted() and set(spots) == {0, 1} and 10 <= sum(spots) <= 30
       and spots == [know.spots_for(f"m{i}") for i in range(60)], sum(spots))
    know.note_answer(True, False, 0.9)               # 26 of the last 30
    ok("A10 when it guesses worse again the spot checks come back by themselves",
       not know.trusted() and know.spots_for("m1") == SL.SPOT, know.score(SL.TRUST_N))
    ok("A9 the colour of a wavelength: blue, green, orange-red, red; unknown: none",
       [SP.wavelength_colour(v)[1:3] > "80" for v in (442, 522, 610, 680)] == [False, False, True, True]
       and SP.wavelength_colour(522)[3:5] > "C0" and SP.wavelength_colour(442)[5:7] > "C0"
       and SP.wavelength_colour(None) == "" and SP.wavelength_colour(0) == "",
       [SP.wavelength_colour(v) for v in (442, 522, 610, 680)])


# ==========================================================================
#  B) the folder
# ==========================================================================
ROOT = OUT / "microscope"
LAYOUT = ["plate A/day 1/HeLa_dish1.nd2", "plate A/day 1/HeLa_dish2.nd2",
          "plate B/HeLa_dish3.nd2"]


def make_folder(root=ROOT, layout=LAYOUT):
    for rel in layout:
        fake_file(Path(root) / rel)
    (Path(root) / "notes.txt").write_text("not a movie", encoding="utf-8")
    return str(root)


def part_b():
    root = make_folder()
    before = tree_files(root)
    stamps = {f: (Path(root) / f).stat().st_mtime_ns for f in before}
    got = SF.find_movies(root)
    ok("B1 every .nd2 in the folder and the folders inside it is found",
       sorted(m["name"] for m in got["movies"]) == sorted(Path(x).name for x in LAYOUT)
       and not got["stopped"] and not got["unread"], [m["name"] for m in got["movies"]])
    ok("B1 each with where it is (below the chosen folder), its channels and its kind",
       {m["name"]: m["where"].replace("\\", "/") for m in got["movies"]}
       == {"HeLa_dish1.nd2": "plate A/day 1", "HeLa_dish2.nd2": "plate A/day 1",
           "HeLa_dish3.nd2": "plate B"}
       and all(m["channels"] == list(CHANNELS) and m["sig"] for m in got["movies"]))
    ok("B1 nothing was moved, made or changed by looking",
       tree_files(root) == before
       and all((Path(root) / f).stat().st_mtime_ns == v for f, v in stamps.items()))
    groups = SF.groups_of(got["movies"])
    ok("B2 one row per folder and kind; a row of one movie is named by its file",
       sorted(g["title"] for g in groups) == ["HeLa_dish3.nd2", "plate A / day 1"],
       [g["title"] for g in groups])
    ok("B2 a kind PeterPiper has not seen: 'new kind: starts from nothing'",
       all(not g["same"] and g["memory"] is None for g in groups))
    ok("B2 the head line counts movies and folders",
       SF.found_text(got["movies"]) == "3 movies found in 2 folders"
       and SF.found_text([]).startswith("No .nd2 movie"), SF.found_text(got["movies"]))
    dlg = SF.SmartFolderDialog(Settings(baseline_timepoint=1))
    dlg.show()
    dlg.look_in(root)
    pump(0.2)
    kinds = [dlg.tree.topLevelItem(i).text(3) for i in range(dlg.tree.topLevelItemCount())]
    ok("B3 the window lists them, all ticked, and counts them on the Start button",
       dlg.tree.topLevelItemCount() == 2 and kinds == [SF.NEW, SF.NEW]
       and len(dlg.ticked()) == 3 and dlg.btn_start.text() == "Start with 3 movies"
       and dlg.btn_start.isEnabled() and dlg.lbl_found.text() == "3 movies found in 2 folders",
       (kinds, dlg.btn_start.text()))
    top = next(dlg.tree.topLevelItem(i) for i in range(2)
               if dlg.tree.topLevelItem(i).childCount() == 2)
    top.child(0).setCheckState(0, Qt.Unchecked)
    ok("B3 a single movie can be unticked", dlg.btn_start.text() == "Start with 2 movies"
       and top.checkState(0) == Qt.PartiallyChecked, dlg.btn_start.text())
    top.setCheckState(0, Qt.Unchecked)
    dlg.tree.topLevelItem(1 - dlg.tree.indexOfTopLevelItem(top)).setCheckState(0, Qt.Unchecked)
    ok("B3 nothing ticked: Start is off", not dlg.btn_start.isEnabled()
       and dlg.btn_start.text() == "Start")
    ok("B3 nothing is cut off", fits(dlg) == "", fits(dlg))
    dlg.grab().save(str(SHOTS / "v45_smart_folder.png"))
    empty = OUT / "empty"
    empty.mkdir()
    dlg.look_in(str(empty))
    ok("B4 a folder without movies says so, Start stays off",
       dlg.lbl_found.text().startswith("No .nd2 movie") and not dlg.btn_start.isEnabled())
    dlg.close()
    pump(0.1)


# ==========================================================================
#  C) a run
# ==========================================================================
STATE = {}


def answer(dlg, log, stop_at=None):
    """One movie's questions, answered as a user who keeps bright nuclei and leaves
    dim ones out. log gets one entry per question."""
    w = dlg.w
    # the card is asked the moment the cells start being followed: noted right then
    # (a fast computer has followed a small test movie before this loop looks)
    ask_card = dlg._ask_card

    def ask_card_noted():
        STATE.setdefault("card_asked", {}).setdefault(dlg.info["name"], w._busy_now())
        ask_card()
    dlg._ask_card = ask_card_noted
    dlg.show()
    t0 = time.time()
    seen_busy, first = [], None
    while time.time() - t0 < 300:
        pump(0.03)
        if dlg._closing:
            break
        if dlg.busy():
            if dlg.question() not in seen_busy:
                seen_busy.append(dlg.question())
            continue
        kind = dlg.kind
        if first is None:
            first = (kind, time.time() - t0)
        pump(0.05)                                     # (the page is laid out)
        if dlg._closing or dlg.busy() or dlg.kind != kind:
            continue
        e = dict(movie=dlg.info["name"], kind=kind, q=dlg.question(), hint=dlg.hint(),
                 labels=[c[0] for c in dlg.choices], count=dlg.lbl_n.text(), fits=fits(dlg))
        if stop_at is not None and stop_at(kind, dlg):
            log.append(e)
            dlg.reject()
            break
        if kind == "stuck":
            log.append(e)
            dlg.reject()
            break
        pick = 1
        if kind == "outline":
            pick = 2                                   # As found
        elif kind == "keep":
            k = dlg.ask[dlg.ask_i]
            n = cell_of(w.cells[k][dlg.comp])
            guess, p, spot = dlg._guess_of(k)
            e.update(cell=k, n=n, guess=guess, p=p, spot=spot, sure=dlg.lbl_sure.text(),
                     score=dlg.lbl_score.text() if dlg.lbl_score.isVisibleTo(dlg) else "",
                     included=k not in w.excl[dlg.comp])
            pick = 2 if is_dim(n) else 1
        elif kind == "review":
            cells = dlg._review_cells()
            e.update(before=dlg.count_text(), kept=sum(1 for _k, _r, on in cells if on),
                     n=len(cells), size=(dlg.review.width(), dlg.review.height()),
                     bg0=tuple(w.background.bbox))
            flips = 0
            for k, r, on in cells:
                if on == is_dim(cell_of(r)):           # a dim one kept / a bright one left out
                    cy, cx = r.centroid
                    dlg.review.click(cx, cy)
                    flips += 1
            pump(0.05)
            if STATE.get("try_bg") and len(w._bg_cands) > 1:
                STATE.pop("try_bg")
                y0, x0, y1, x1 = w.background.bbox
                e["bg_click"] = dlg.review.click((x0 + x1) / 2.0, (y0 + y1) / 2.0)
                pump(0.05)
                e["bg1"] = tuple(w.background.bbox)
            e.update(flips=flips, after=dlg.count_text(), shot=dlg.grab())
        elif kind == "card":
            card = dlg.card
            e.update(cell_type=card.cmb_type.currentText(), source=card.lbl_source.text(),
                     uses=card.uses(), nm=[r["nm"].text() for r in card.rows],
                     dots=[r["colour"] for r in card.rows], shot=dlg.grab(),
                     bold=[r["lbl"].styleSheet().count("700") for r in card.rows],
                     tracking=STATE.get("card_asked", {}).get(dlg.info["name"], False))
            if STATE.get("card_change"):
                STATE.pop("card_change")(card, e)
        log.append(e)
        if kind in ("keep",) and "shot" not in STATE.setdefault("shots", {}).setdefault(kind, {}):
            STATE["shots"][kind]["shot"] = dlg.grab()
        dlg.press(pick)
    dlg.seen_busy, dlg.first = seen_busy, first
    STATE.setdefault("dialogs", []).append(dlg)


def run_folder(root, log, stop_at=None, settings=None):
    got = SF.find_movies(root)
    order = [m for g in SF.groups_of(got["movies"]) for m in g["movies"]]
    r = SF.Runner(None, order, settings or Settings(baseline_timepoint=1))
    r.show = lambda dlg: answer(dlg, log, stop_at)
    r.run()
    # a window's last write runs in the background after it has closed (the program
    # waits for it before it ends): waited for here, so the files read below are final
    from peterpiper import tasks as TK
    TK.center().wait_all(30)
    return r


def part_c():
    if not ROOT.exists():
        make_folder()
    del OPENED[:]
    log = []
    STATE["try_bg"] = True
    before = tree_files(ROOT)
    t0 = time.time()
    r = run_folder(str(ROOT), log)
    STATE["run"], STATE["log"] = r, log
    names = [x["name"] for x in r.rows]
    ok("C1 the three movies were done, in the list's order",
       names == ["HeLa_dish1.nd2", "HeLa_dish2.nd2", "HeLa_dish3.nd2"]
       and all(x["status"] == "done" for x in r.rows),
       [(x["name"], x["status"]) for x in r.rows] + [round(time.time() - t0, 1)])
    by = {n: [e for e in log if e["movie"] == n] for n in names}
    k1 = [e["kind"] for e in by[names[0]]]
    ok("C2 movie 1 (a new kind): what to outline, the picture, the outline - then the cells",
       k1[:3] == ["what", "channel", "outline"] and "review" in k1 and "card" in k1, k1)
    e_what = by[names[0]][0]
    ok("C2 'What should be outlined?': nuclei, whole cells or both",
       e_what["q"] == "What should be outlined?"
       and e_what["labels"] == ["Nuclei", "Whole cells", "Both"], e_what["labels"])
    ok("C2 'Which picture shows the nuclei best?': one card per channel",
       by[names[0]][1]["q"] == "Which picture shows the nuclei best?"
       and by[names[0]][1]["labels"] == list(CHANNELS), by[names[0]][1]["labels"])
    rest = [e["kind"] for n in names[1:] for e in by[n]]
    ok("C2 movies 2 and 3 ask none of the kind's questions",
       not {"what", "channel", "outline", "background"} & set(rest), rest)
    ok("C2 no movie asks for the background (the first proposed place is taken)",
       "background" not in [e["kind"] for e in log])
    # ---- movie 1: nothing learned yet
    keep1 = [e for e in by[names[0]] if e["kind"] == "keep"]
    rev = {n: next(e for e in by[n] if e["kind"] == "review") for n in names}
    ok("C3 movie 1: every cell found is kept to begin with; a few unusual ones are asked",
       rev[names[0]]["n"] == N_CELLS and 1 <= len(keep1) <= SL.MAX_ASK
       and all(e["guess"] and e["p"] is None and not e["spot"] for e in keep1),
       (rev[names[0]]["n"], len(keep1)))
    ok("C3 the count line while nothing is learned: 'kept for now'",
       all("asked" in e["sure"] and "kept for now" in e["sure"] for e in keep1)
       and keep1[0]["sure"].startswith(f"Cell 1 of {len(keep1)} asked"), keep1[0]["sure"])
    ok("C3 'Keep this cell?' has two answers", all(e["labels"] == ["Keep it", "Leave it out"]
                                                   for e in keep1))
    ok("C3 movie 1's whole picture: the dim ones still kept are flipped by a click each",
       rev[names[0]]["flips"] >= 1
       and rev[names[0]]["after"].startswith(f"{N_CELLS - 8} kept · 8 left out"),
       (rev[names[0]]["before"], rev[names[0]]["flips"], rev[names[0]]["after"]))
    ok("C3 'each click teaches PeterPiper' is on that line",
       rev[names[0]]["after"].endswith("each click teaches PeterPiper"))
    ok("C3 a click on the green square moves the background to the next proposed place",
       rev[names[0]].get("bg_click") == "background"
       and rev[names[0]]["bg1"] != rev[names[0]]["bg0"],
       (rev[names[0]].get("bg_click"), rev[names[0]]["bg0"], rev[names[0]].get("bg1")))
    # ---- movies 2 and 3: the rule
    for n in names[1:]:
        ks = [e for e in by[n] if e["kind"] == "keep"]
        ok(f"C4 {n}: the rule left the 8 dim cells out by itself - no click needed",
           rev[n]["before"].startswith(f"{N_CELLS - 8} kept · 8 left out")
           and rev[n]["flips"] == 0, (rev[n]["before"], rev[n]["flips"]))
        ok(f"C4 {n}: it asked its spot checks (cells it was sure about), guess written first",
           sum(1 for e in ks if e["spot"]) == SL.SPOT
           and all(e["p"] is not None for e in ks)
           and all(e["guess"] == e["included"] for e in ks), [(e["n"], e["spot"]) for e in ks])
        ok(f"C4 {n}: its guess was the answer every time",
           all(e["guess"] == (not is_dim(e["n"])) for e in ks))
        ok(f"C4 {n}: the count line says how many it is sure of",
           ks and "it is sure of" in ks[0]["sure"]
           and ks[0]["sure"] == f"Cell 1 of {len(ks)} asked · {N_CELLS - len(ks)} others it is sure of",
           ks and ks[0]["sure"])
    mem = SL.find(list(CHANNELS), UM, OBJECTIVE)
    asked = sum(1 for e in log if e["kind"] == "keep")
    ok("C5 the memory of this kind: 3 movies, 72 cells, the outline, the cell type",
       mem is not None and len(mem.movies) == 3 and mem.n_cells() == 3 * N_CELLS
       and mem.outline_steps == 0 and mem.cell_type == "HeLa"
       and mem.plan == [dict(comp="nucleus", channel="Green")], mem and mem.name())
    ruled = [e for e in log if e["kind"] == "keep" and e["p"] is not None]
    ok("C5 the score counts the cells asked once a rule existed, and only those",
       mem.score() == (sum(1 for e in ruled if e["guess"] == (not is_dim(e["n"]))), len(ruled))
       and len(ruled) == 2 * SL.SPOT and len(ruled) < asked, (mem.score(), asked))
    ok("C5 every remembered cell carries your final answer (16 kept, 8 left out per movie)",
       all(sum(m["kept"]) == N_CELLS - 8 and len(m["kept"]) == N_CELLS for m in mem.movies))
    ok("C5 no score line yet: fewer than 10 guesses were made",
       all(e["score"] == "" for e in log if e["kind"] == "keep"))
    # ---- the card
    cards = {n: next(e for e in by[n] if e["kind"] == "card") for n in names}
    c = cards[names[0]]
    ok("C6 the card: the cell type read from the file name",
       c["q"] == "What was this movie?" and c["cell_type"] == "HeLa"
       and c["source"] == "read from the file name", (c["cell_type"], c["source"]))
    ok("C6 the channel outlined on says '(nucleus)' and is bold; the other one is grey",
       c["uses"] == {"Green": "nucleus", "Red": ""} and c["bold"] == [1, 0], (c["uses"], c["bold"]))
    ok("C6 each channel with its wavelength and a dot of that colour",
       c["nm"] == ["522 nm", "610 nm"] and c["dots"] == [SP.wavelength_colour(522),
                                                         SP.wavelength_colour(610)], c["nm"])
    ok("C6 the card is shown while the cells are followed (no waiting for it)",
       all(cards[n]["tracking"] for n in names), [cards[n]["tracking"] for n in names])
    # ---- prepared meanwhile
    dl = {d.info["name"]: d for d in STATE["dialogs"]}
    ok("C7 movie 2 was prepared to the end while movie 1 was answered; movie 3 was "
       "open and on its way (movie 2 took two clicks)",
       r.preps[1] == "ready" and r.preps[2] in ("ready", "working"), r.preps)
    ok("C7 so movie 2's first question is there at once: no 'Finding the cells ...'",
       "Finding the cells ..." not in dl[names[1]].seen_busy and dl[names[1]].first[1] < 1.5,
       (dl[names[1]].seen_busy, round(dl[names[1]].first[1], 2)))
    ok("C7 every movie was opened once", OPENED == names, OPENED)
    # ---- what was written
    runs = history.indexed_runs()
    ok("C8 the three movies are in the list of runs (tracked)",
       sorted({x["nd2_name"] for x in runs}) == names, [x["nd2_name"] for x in runs])
    ok("C8 each movie's results are next to it, in its own results folder",
       all(x["folder"] and Path(x["folder"]).exists()
           and Path(x["path"]).parent in Path(x["folder"]).parents for x in r.rows),
       [str(Path(x["folder"]).relative_to(OUT)) for x in r.rows if x["folder"]][:1])
    ok("C8 the movies themselves were not moved or changed",
       [f for f in tree_files(ROOT) if "OUTPUT_" not in f] == before)
    summ = {x["nd2_name"]: roifile.read_summary(x["path"]) for x in runs}
    ok("C8 the run keeps the cell type you confirmed (Compare reads it)",
       all(s and s.get("cell_type") == "HeLa" for s in summ.values()),
       [s and s.get("cell_type") for s in summ.values()])
    state, comps = roifile.load_roi_state(next(x["path"] for x in runs
                                               if x["nd2_name"] == names[1]))
    sm = state.get("smart") or {}
    ok("C8 the run says how its cells were chosen",
       sm.get("n") == N_CELLS and sm.get("kept") == N_CELLS - 8 and sm.get("learned")
       and sm.get("uses") == {"Green": "nucleus", "Red": ""} and sm.get("kind") == mem.id,
       {k: v for k, v in sm.items() if k != "methods"})
    text = str(sm.get("methods") or "")
    ok("C8 the Methods sentence: the numbers and the rule, exactly",
       "smart detect" in text and f"of {N_CELLS} outlined" in text
       and "logistic regression" in text and "ridge penalty 1" in text
       and f"{N_CELLS - 8} ROIs were kept and 8 left out" in text
       and "confirmed by the analyst" in text, text[:160])
    st1, _c = roifile.load_roi_state(next(x["path"] for x in runs if x["nd2_name"] == names[0]))
    ok("C8 movie 1's Methods say that no rule had been learned yet",
       "no rule had been learned yet" in str((st1.get("smart") or {}).get("methods")))
    ok("C8 left-out cells stay in the file, unticked (8 of 24)",
       len(comps["nucleus"]) == N_CELLS and len(state["excl"]["nucleus"]) == 8,
       (len(comps["nucleus"]), state["excl"]))
    methods = list(Path(r.rows[1]["folder"]).rglob("*ethods*"))
    found = any("smart detect" in p.read_text(encoding="utf-8", errors="replace")
                for p in methods if p.suffix.lower() in (".txt", ".md"))
    ok("C8 the exported Methods text carries that sentence", found,
       [p.name for p in methods][:4])
    ok("C9 nothing cut off in any question", all(e["fits"] == "" for e in log),
       [(e["kind"], e["fits"]) for e in log if e["fits"]][:3])
    ok("C9 nothing was said in a message box that needed an answer",
       all(not x["messages"] or "Traceback" not in x["messages"] for x in r.rows),
       [x["messages"][:120] for x in r.rows if x["messages"]])
    g = SF.groups_of(SF.find_movies(str(ROOT))["movies"])
    ok("C10 looked at again: 'same kind as before', and the movies are 'analysed already'",
       all(x["same"] for x in g) and all(m["done"] for x in g for m in x["movies"]))
    dlg = SF.SmartFolderDialog(Settings(baseline_timepoint=1))
    dlg.show()
    dlg.look_in(str(ROOT))
    ok("C10 a movie analysed already is unticked; one tick box does them again",
       len(dlg.ticked()) == 0 and dlg.chk_again.isVisibleTo(dlg) and not dlg.btn_start.isEnabled())
    dlg.chk_again.setChecked(True)
    ok("C10 ... ticked: all three again", len(dlg.ticked()) == 3
       and dlg.btn_start.text() == "Start with 3 movies")
    dlg.runner, dlg.rows = r, r.rows
    dlg.show_done(3)
    pump(0.1)
    ok("C11 the last page: 'Done: 3 movies', one row each with kept / left out / asked",
       dlg.lbl_done.text() == "Done: 3 movies" and dlg.tree_done.topLevelItemCount() == 3
       and dlg.tree_done.topLevelItem(1).text(1) == str(N_CELLS - 8)
       and dlg.tree_done.topLevelItem(1).text(2) == "8"
       and dlg.btn_cancel.text() == "Close" and not dlg.btn_start.isVisibleTo(dlg),
       dlg.lbl_done.text())
    ok("C11 nothing cut off on the last page", fits(dlg) == "", fits(dlg))
    dlg.grab().save(str(SHOTS / "v45_smart_done.png"))
    dlg.close()
    for n, key in ((names[0], "review1"), (names[1], "review2")):
        rev[n]["shot"].save(str(SHOTS / f"v45_smart_{key}.png"))
    cards[names[0]]["shot"].save(str(SHOTS / "v45_smart_card.png"))
    shot = (STATE.get("shots") or {}).get("keep", {}).get("shot")
    if shot is not None:
        shot.save(str(SHOTS / "v45_smart_keep.png"))
    ld = SF.LearnedDialog()
    ld.show()
    pump(0.1)
    ok("C12 'What PeterPiper has learned': the kind, with a Forget button (two clicks)",
       len(ld.buttons) == 1 and ld.buttons[0].text() == "Forget" and fits(ld) == "", fits(ld))
    ld.buttons[0].click()
    ok("C12 the first click only asks", ld.buttons[0].text() == "Really forget?"
       and SL.find(list(CHANNELS), UM, OBJECTIVE) is not None)
    ld.grab().save(str(SHOTS / "v45_smart_learned.png"))
    kept_mem = SL.find(list(CHANNELS), UM, OBJECTIVE)
    ld.buttons[0].click()
    pump(0.1)
    ok("C12 the second click forgets it: the list is empty again",
       SL.find(list(CHANNELS), UM, OBJECTIVE) is None and ld.buttons == []
       and any(x.text() == "Nothing yet." for x in ld.findChildren(QLabel)))
    SL.save(kept_mem)                                # (the next parts go on with it)
    ld.close()


# ==========================================================================
#  D) the same by hand
# ==========================================================================
def part_d():
    """Movie 1 of part C again, through the analysis window's own controls."""
    if "run" not in STATE:
        part_c()
    r, log = STATE["run"], STATE["log"]
    name = r.rows[0]["name"]
    mine = [e for e in log if e["movie"] == name]
    path = next(m["path"] for m in r.movies if m["name"] == name)
    w = ClickWindow(Movie(path), experiment(path), Settings(baseline_timepoint=1))
    w._offered = True
    w.auto_retrack = False
    w.show()
    wait(w)
    from peterpiper.rules import TrackRule
    w._set_rules([TrackRule("nucleus", 0)])
    wait(w)
    t0 = time.time()
    while not w._bg_cands and time.time() - t0 < 30:
        pump(0.1)
    rev = next(e for e in mine if e["kind"] == "review")
    w._accept_background(0)
    w.cmb_comp.setCurrentIndex(w.cmb_comp.findData("nucleus"))
    w.btn_auto.click()
    wait(w)
    for e in mine:                                   # the answers, as ticks in the list
        if e["kind"] == "keep" and is_dim(e["n"]):
            w._set_include("nucleus", e["cell"], False)
    for k in w._live("nucleus"):                     # the clicks on the whole picture
        dim = is_dim(cell_of(w.cells[k]["nucleus"]))
        if dim == (k not in w.excl["nucleus"]):
            w._set_include("nucleus", k, not dim)
    if "bg1" in rev:
        w._accept_background(1)
    wait(w)
    w._track()
    wait(w)
    saved = next(x["path"] for x in history.indexed_runs() if x["nd2_name"] == name)
    state, comps = roifile.load_roi_state(saved)
    trk = roifile.load_roi_track(saved, list(CHANNELS))
    same_rois = len(comps["nucleus"]) == len(w.cells) and all(
        tuple(a.bbox) == tuple(w.cells[k]["nucleus"].bbox)
        and np.array_equal(a.mask, w.cells[k]["nucleus"].mask)
        for k, a in enumerate(comps["nucleus"]))
    ok("D1 the same ROIs as AUTO-DETECT by hand", same_rois, len(comps["nucleus"]))
    ok("D1 the same cells left out", sorted(state["excl"]["nucleus"]) == sorted(w.excl["nucleus"]),
       (sorted(state["excl"]["nucleus"]), sorted(w.excl["nucleus"])))
    Ma, Mb = trk["meas"]["nucleus"], w.track["meas"]["nucleus"]
    diff = [f for f in ("mean", "area_px", "background", "background_sd")
            if getattr(Ma, f, None) is not None
            and not np.array_equal(np.asarray(getattr(Ma, f)), np.asarray(getattr(Mb, f)),
                                   equal_nan=True)]
    ok("D1 the same measured numbers, number for number", not diff, diff)
    w._dirty = False
    w.close()
    pump(0.3)


# ==========================================================================
#  E) Stop here
# ==========================================================================
def part_e():
    root = OUT / "stop"
    make_folder(root, ["HeLa_s1.nd2", "HeLa_s2.nd2", "deep/er/HeLa_s3.nd2"])
    del OPENED[:]
    log = []
    state = {"n": 0}

    def stop_at(kind, dlg):
        if kind == "review":
            state["n"] += 1
            return state["n"] == 2                   # in the second movie
        return False
    r = run_folder(str(root), log, stop_at)
    ok("E1 stopped in the second movie: the first is done, the second is kept unfinished",
       [x["status"].split(" ")[0] for x in r.rows] == ["done", "stopped"] and r.stopped_at == 1,
       [(x["name"], x["status"]) for x in r.rows])
    done_names = [x["name"] for x in r.rows]
    third = [n for n in ("HeLa_s1.nd2", "HeLa_s2.nd2", "HeLa_s3.nd2") if n not in done_names]
    pump(1.0)
    left = [f for f in tree_files(root) if Path(third[0]).stem in f and "OUTPUT_" in f]
    ok("E1 the movie after it has no results: nothing of it was kept", len(third) == 1
       and not left, left)
    sess = [f for f in tree_files(root) if Path(r.rows[1]["name"]).stem in f
            and "session" in f.lower()]
    ok("E1 the stopped movie has an unfinished analysis (a session file) to go on with",
       len(sess) >= 1, sess[:2])
    dlg = SF.SmartFolderDialog(Settings(baseline_timepoint=1))
    dlg.runner, dlg.rows = r, r.rows
    dlg.show()
    dlg.show_done(3)
    ok("E2 the last page says where it stopped and that the rest was not touched",
       "stopped at movie 2" in dlg.lbl_done_hint.text()
       and "The 1 after it were not touched" in dlg.lbl_done_hint.text()
       and dlg.lbl_done.text() == "Done: 1 movie", dlg.lbl_done_hint.text()[:90])
    dlg.close()


# ==========================================================================
#  F) earlier analyses
# ==========================================================================
def save_by_hand(path, how):
    """An earlier analysis made in the analysis window: 'auto' (AUTO-DETECT, untouched),
    'checked' (AUTO-DETECT, the dim ones unticked)."""
    w = ClickWindow(Movie(path), experiment(path), Settings(baseline_timepoint=1))
    w._offered = True
    w.auto_retrack = False
    w.show()
    wait(w)
    t0 = time.time()
    while not w._bg_cands and time.time() - t0 < 30:
        pump(0.1)
    w._accept_background(0)
    w.cmb_comp.setCurrentIndex(w.cmb_comp.findData("nucleus"))
    w.btn_auto.click()
    wait(w)
    if how == "checked":
        for k in w._live("nucleus"):
            if is_dim(cell_of(w.cells[k]["nucleus"])):
                w._set_include("nucleus", k, False)
    w._track()
    wait(w)
    w._save_rois(silent=True)
    pump(0.5)
    w._dirty = False
    w.close()
    pump(0.3)


def part_f():
    for m in SL.listing():
        SL.forget(m)
    root = OUT / "earlier"
    files = [fake_file(root / f"HeLa_old{i}.nd2") for i in range(1, 4)]
    n0 = len(history.indexed_runs())
    save_by_hand(files[0], "checked")
    save_by_hand(files[1], "checked")
    save_by_hand(files[2], "auto")
    ok("F0 three earlier analyses were saved by hand",
       len({x["nd2_name"] for x in history.indexed_runs()} & {Path(f).name for f in files}) == 3,
       len(history.indexed_runs()) - n0)
    mem = SL.Memory(channels=list(CHANNELS), um=UM, objective=OBJECTIVE,
                    plan=[dict(comp="nucleus", channel="Green")])
    rows = [x for x in SL.earlier_analyses(mem) if Path(x["nd2"]).parent == root]
    how = {Path(x["nd2"]).name: x for x in rows}
    ok("F1 listed with how they were made",
       [how[f"HeLa_old{i}.nd2"]["how"] for i in (1, 2, 3)]
       == [SL.HOW_CHECKED, SL.HOW_CHECKED, SL.HOW_AUTO], {k: v["how"] for k, v in how.items()})
    ok("F1 ticked to begin with only when checked by hand; untouched auto-detect is not",
       [how[f"HeLa_old{i}.nd2"]["tick"] for i in (1, 2, 3)] == [True, True, False]
       and all(x["can"] for x in rows))
    ok("F1 the row's words: the day, the channels, the compartment, kept and left out",
       ", ".join(CHANNELS) in SF.row_text(how["HeLa_old1.nd2"])
       and SF.row_text(how["HeLa_old1.nd2"]).endswith("nucleus · 16 kept, 8 left out"),
       SF.row_text(how["HeLa_old1.nd2"]))
    real_state = roifile.load_roi_state            # the same runs as an earlier PeterPiper

    def older(path):                               # saved them: nothing says how they were made
        st, comps = real_state(path)
        return {k: v for k, v in (st or {}).items() if k != "made"}, comps
    roifile.load_roi_state = older
    try:
        old = {Path(x["nd2"]).name: x for x in SL.earlier_analyses(mem)
               if Path(x["nd2"]).parent == root}
    finally:
        roifile.load_roi_state = real_state
    ok("F1 a run of an earlier PeterPiper: 'checked by hand' when a cell is left out, else "
       "'not known if checked' (not ticked, can be ticked)",
       [old[f"HeLa_old{i}.nd2"]["how"] for i in (1, 2, 3)]
       == [SL.HOW_CHECKED, SL.HOW_CHECKED, SL.HOW_UNKNOWN]
       and [old[f"HeLa_old{i}.nd2"]["tick"] for i in (1, 2, 3)] == [True, True, False]
       and old["HeLa_old3.nd2"]["can"] and SL.HOW_UNKNOWN in SF.HOW_TIPS,
       {k: v["how"] for k, v in old.items()})
    cell_mem = SL.Memory(channels=list(CHANNELS), um=UM, objective=OBJECTIVE,
                         plan=[dict(comp="cell", channel="Green")])
    other = [x for x in SL.earlier_analyses(cell_mem) if Path(x["nd2"] or files[0]).parent == root
             or x["how"] == SL.HOW_OTHER]
    ok("F1 for a whole-cell kind they are 'another compartment' and cannot be ticked",
       other and all(x["how"] == SL.HOW_OTHER and not x["can"] and not x["tick"] for x in other),
       [x["how"] for x in other][:3])
    dlg = SF.EarlierDialog(None, mem, rows, Settings(baseline_timepoint=1))
    dlg.show()
    pump(0.1)
    ok("F2 the window: the question, 'Nothing is used without your yes', two buttons",
       dlg.lbl_q.text() == "Learn from your earlier analyses?"
       and "Nothing is used without your yes" in dlg.lbl_hint.text()
       and dlg.btn_none.text() == "Start from nothing"
       and dlg.btn_learn.text() == "Learn from 2 analyses" and fits(dlg) == "",
       (dlg.btn_learn.text(), fits(dlg)))
    dlg.grab().save(str(SHOTS / "v45_smart_earlier.png"))
    dlg._learn()
    pump(0.2)
    ok("F3 learning reads them and shows what the rule got right on the one it did not see",
       len(dlg.examples) == 2 and dlg.result is not None and dlg.result["movies"] == 2
       and dlg.result["n"] == 2 * N_CELLS and "Tested on each analysis" in dlg.lbl_result.text()
       and dlg.btn_use.isVisibleTo(dlg) and not dlg.btn_learn.isVisibleTo(dlg),
       dlg.lbl_result.text()[:150])
    ok("F3 right for the cells of this made-up kind (16 kept, 8 left out each)",
       dlg.result["right"] == 2 * N_CELLS and dlg.result["kept_n"] == 32
       and dlg.result["out_n"] == 16, dlg.result)
    ok("F3 nothing is in the memory before 'Use it'", mem.n_cells() == 0
       and SL.find(list(CHANNELS), UM, OBJECTIVE) is None)
    dlg.grab().save(str(SHOTS / "v45_smart_earlier_result.png"))
    dlg._use()
    back = SL.find(list(CHANNELS), UM, OBJECTIVE)
    ok("F4 'Use it': the two analyses are in the memory, marked as earlier ones",
       dlg.learned == 2 and back is not None and len(back.movies) == 2
       and all(m["source"] == "earlier" for m in back.movies) and back.model() is not None)
    again = [x for x in SL.earlier_analyses(back) if Path(x["nd2"]).parent == root]
    ok("F4 what was learned from is not offered again",
       [Path(x["nd2"]).name for x in again] == ["HeLa_old3.nd2"], [Path(x["nd2"]).name for x in again])
    mem2 = SL.Memory(channels=list(CHANNELS), um=UM, objective=OBJECTIVE,
                     plan=[dict(comp="nucleus", channel="Red")])
    d2 = SF.EarlierDialog(None, mem2, rows, Settings(baseline_timepoint=1))
    d2.reject()
    ok("F5 'Start from nothing' uses nothing", d2.learned == 0 and mem2.n_cells() == 0)
    asked = []
    real = SF.offer_earlier
    SF.offer_earlier = lambda parent, m, s=None: asked.append(m.id) or 0
    try:
        new = OUT / "asked_once"
        make_folder(new, ["HeLa_n1.nd2", "HeLa_n2.nd2"])
        SL.forget(back)
        run_folder(str(new), [])
    finally:
        SF.offer_earlier = real
    ok("F6 asked once per kind: in the first movie only", len(asked) == 1, asked)


# ==========================================================================
#  G) looks
# ==========================================================================
def part_h():
    """One movie chosen by name; a kind it knows: two clicks."""
    SF.offer_earlier = lambda parent, m, s=None: 0   # asked in part F; its window would wait
    for m in SL.listing():
        SL.forget(m)
    root = OUT / "known"
    files = [fake_file(root / f"HeLa_k{i}.nd2") for i in range(1, 4)]
    log = []
    r = run_folder(str(root), log)                   # learns the kind from three movies
    mem = SL.find(list(CHANNELS), UM, OBJECTIVE)
    ok("H0 three movies done, a rule learned", [x["status"] for x in r.rows] == ["done"] * 3
       and mem is not None and mem.model() is not None)
    for _ in range(SL.TRUST_N):                      # ... and it has guessed well 30 times
        mem.note_answer(True, True, 0.95)
    SL.save(mem)
    one = fake_file(root / "more" / "HeLa_k9.nd2")
    key = history.nd2_fingerprint(one)["quick"]
    while mem.spots_for(key) != 0:                   # (a movie that gets no spot check)
        one = fake_file(root / "more" / f"HeLa_k9{len(Path(one).stem)}x.nd2")
        key = history.nd2_fingerprint(one)["quick"]
    dlg = SF.SmartFolderDialog(Settings(baseline_timepoint=1))
    dlg.show()
    log2 = []
    started = []
    real = SF.Runner.run

    def run(self):
        self.show = lambda d: answer(d, log2)
        started.append(len(self.movies))
        return real(self)
    SF.Runner.run = run
    try:
        dlg.use_files([one])
    finally:
        SF.Runner.run = real
    kinds = [e["kind"] for e in log2]
    ok("H1 a movie chosen by name starts right away - no list to tick",
       started == [1] and dlg.pages.currentIndex() == 1 and dlg.lbl_done.text() == "Done: 1 movie",
       (started, dlg.lbl_done.text()))
    ok("H2 a kind it knows: the whole picture, what the movie was - two clicks",
       kinds == ["review", "card"], kinds)
    rev = next(e for e in log2 if e["kind"] == "review")
    ok("H2 with the dim cells left out by itself", rev["before"].startswith(f"{N_CELLS - 8} kept")
       and rev["flips"] == 0, rev["before"])
    ok("H2 an analysed movie chosen by name is done again (you picked it)",
       all(not m["done"] for m in dlg.movies))
    dlg.close()
    pump(0.2)
    from peterpiper.gui.setup import SetupDialog
    s = SetupDialog()
    s.resize(1366, 740)
    s.show()
    pump(0.3)
    tiles = [b.text() for b in (s.btn_analyse, s.btn_smart, s.btn_compare)]
    ok("H3 the start window: 'Smart detect' beside 'Analyse movies'",
       tiles[:2] == ["Analyse movies", "Smart detect"] and s.btn_smart.isVisibleTo(s)
       and s.btn_smart.sub_text() == "One movie or a folder - a few answers each"
       and s.btn_smart.x() > s.btn_analyse.x() and s.btn_smart.y() == s.btn_analyse.y(),
       tiles)
    ok("H3 both lines of every big button are shown whole at 1366 x 740",
       all(b.width() >= b.whole_width() for b in (s.btn_analyse, s.btn_smart, s.btn_compare)),
       [(b.text(), b.width(), b.whole_width()) for b in (s.btn_analyse, s.btn_smart,
                                                         s.btn_compare)])
    s.grab().save(str(SHOTS / "v45_smart_start.png"))
    s.close()
    pump(0.2)


def part_g():
    SF.offer_earlier = lambda parent, m, s=None: 0   # asked in part F; its window would wait
    for theme in ("daylight",):
        TH.apply(APP, theme, max(10.0, W.base_font_pt() + 1.0))
        root = OUT / f"look_{theme}"
        make_folder(root, ["HEK293_dish2.nd2"])
        log = []
        for m in SL.listing():
            SL.forget(m)
        r = run_folder(str(root), log)
        ok(f"G1 {theme}: a movie done to the end, nothing cut off",
           r.rows and r.rows[0]["status"] == "done" and all(e["fits"] == "" for e in log),
           [(e["kind"], e["fits"]) for e in log if e["fits"]][:3])
        card = next(e for e in log if e["kind"] == "card")
        ok(f"G1 {theme}: another cell line is read from its file name",
           card["cell_type"] == "HEK293", card["cell_type"])
        next(e for e in log if e["kind"] == "review")["shot"].save(
            str(SHOTS / f"v45_smart_review_{theme}.png"))
        card["shot"].save(str(SHOTS / f"v45_smart_card_{theme}.png"))
    TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
    # the card: another use for the next movies
    root = OUT / "change"
    make_folder(root, ["HeLa_c1.nd2", "HeLa_c2.nd2"])
    for m in SL.listing():
        SL.forget(m)
    seen = {}

    def change(card, e):
        row = next(x for x in card.rows if x["name"] == "Red")
        row["cmb"].setCurrentIndex(row["cmb"].findData("nucleus"))
        seen["uses"], seen["note"] = card.uses(), card.lbl_note.text()
        seen["valid"] = card.valid()
    STATE["card_change"] = change
    log = []
    r = run_folder(str(root), log)
    ok("G2 the card: one channel per compartment - picking Red for the nucleus frees Green",
       seen.get("uses") == {"Green": "", "Red": "nucleus"} and seen.get("valid"), seen.get("uses"))
    ok("G2 it says that this is for the next movies, and that this one stays as done",
       "From the next movie on: nucleus on Red" in seen.get("note", "")
       and "This movie stays as it was done" in seen.get("note", ""), seen.get("note"))
    kept = {}                                  # every file kept of a movie (its results
    for x in history.indexed_runs():           # file and the window's own autosave)
        kept.setdefault(x["nd2_name"], []).append(
            roifile.load_roi_state(x["path"])[0].get("smart") or {})
    s1, s2 = kept.get("HeLa_c1.nd2") or [{}], kept.get("HeLa_c2.nd2") or [{}]
    ok("G2 movie 1 records what was done; movie 2 was done the new way (in every file "
       "kept of them)",
       all(s.get("uses") == {"Green": "nucleus", "Red": ""} for s in s1)
       and all(s.get("uses") == {"Green": "", "Red": "nucleus"}
               and s.get("plan") == [dict(comp="nucleus", channel="Red")] for s in s2),
       ([s.get("uses") for s in s1], [s.get("uses") for s in s2]))
    ok("G2 both done", [x["status"] for x in r.rows] == ["done", "done"],
       [x["status"] for x in r.rows])


def main():
    for part, fn in (("A", part_a), ("B", part_b), ("C", part_c), ("D", part_d),
                     ("E", part_e), ("F", part_f), ("G", part_g), ("H", part_h)):
        if part in PARTS:
            print(f"--- {part}", flush=True)
            fn()
    bad = [n for n, good in RESULTS if not good]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} checks passed"
          + (f" - {len(bad)} failures" if bad else ""))
    for n in bad:
        print("  FAILED:", n)
    return 1 if bad else 0


if __name__ == "__main__":
    code = main()
    try:                                           # background jobs end; no worker is left
        from peterpiper import tasks as TK
        from peterpiper.app import stop_workers
        TK.center().wait_all(30)
        stop_workers()
    except Exception:                                                  # noqa: BLE001
        pass
    sys.stdout.flush()
    sys.exit(code)
