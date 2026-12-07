"""
Builds the newcomer's picture guide and the short silent demo movie:

    docs/guide/PeterPiper - first look.pdf    (16:9 pages, real screenshots + pointers)
    docs/guide/PeterPiper - first look.gif    (the same story as a walk-through)
    docs/guide/PeterPiper - first look.mp4    (only with --ffmpeg)

    python build/make_guide.py [--ffmpeg path/to/ffmpeg] [--no-capture] [--check]

Everything is made here, so run it again when the app's look changes:
  1 capture()  drives the REAL windows without a screen (as selftest.py does) on small
               synthetic movies made below, with made-up names (user "Sam", "example
               movie 1.nd2" ...), in its own settings folder (_out/guide/home - never
               yours), and saves screenshots + where the controls are (shots.json).
  2 PAGES      what each PDF page shows: a screenshot and numbered pointers. A pointer
               names a control captured in step 1, so it always points at the real
               place. MOVIE: the same, as scenes with a caption and a highlight.
  3 the PDF is drawn with Qt (QPdfWriter), the movie frames too; the GIF is written
    with Pillow, the MP4 by ffmpeg from the same frames.
--no-capture reuses the screenshots of the last run (to change only words / layout);
--check also writes each page as a PNG into _out/guide/check.
Needs what PeterPiper needs (PySide6, numpy) plus Pillow. Changes no app code.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
ap.add_argument("--ffmpeg", default="", help="ffmpeg program (for the .mp4)")
ap.add_argument("--out", default=str(REPO / "docs" / "guide"))
ap.add_argument("--work", default=str(REPO / "_out" / "guide"))
ap.add_argument("--no-capture", action="store_true")
ap.add_argument("--check", action="store_true")
ARGS = ap.parse_args()
OUT, WORK = Path(ARGS.out), Path(ARGS.work)
SHOTS = WORK / "shots"
NAME = "PeterPiper - first look"

# its own settings folder, no screen, nothing asked on the internet - BEFORE peterpiper
os.environ["PETERPIPER_HOME"] = str(WORK / "home")
os.environ["PETERPIPER_NO_ABSORB"] = os.environ["PETERPIPER_NO_UPDATE_CHECK"] = "1"
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["MPLBACKEND"] = "Agg"
os.environ["QT_SCALE_FACTOR"] = "2"                 # screenshots twice as sharp
if os.path.isdir("C:/Windows/Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(REPO / "app"))

import numpy as np                                                     # noqa: E402
from PySide6.QtCore import QMarginsF, QPoint, QPointF, QRect, QRectF, QSizeF, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPageSize,       # noqa: E402
                           QPainter, QPainterPath, QPdfWriter, QPen)
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox          # noqa: E402

APP = QApplication.instance() or QApplication(sys.argv[:1])
THEME, WIN = "ocean", (1366, 768)
# The pictures use PeterPiper's colour themes (the first word of a picture's name picks
# one; the others take THEME): a page each in a different colour.
SHOT_THEME = {"start": "ocean", "user": "ocean", "draw": "rose", "track": "forest",
              "trouble": "forest", "graphs": "lavender", "export": "lavender",
              "compare": "sunset"}


# ============================================================ 1 the screenshots
def pump(sec=0.3):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.005)


def wait(w, limit=180):
    """Until the analysis window's background jobs have finished."""
    t = time.time()
    pump(0.2)
    while (w._busy_now() or w.bg_busy() or w.retracking() or w._retrack_timer.isActive()) \
            and time.time() - t < limit:
        pump(0.05)
    pump(0.4)


def synthetic(seed, strength=1.0, T=24, H=480, Wd=640, n=20):
    """A made-up movie that looks like cells: n soft bright nuclei of different
    brightness on a dim noisy background, drifting slowly; 'Green' rises after
    timepoint 8 in most cells (by `strength`), 'Red' stays. The top right corner is
    empty (for the background). Same interface as selftest._synthetic()."""
    from peterpiper.nd2io import ImageSource
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:Wd].astype(np.float32)
    pts = []
    while len(pts) < n:
        y, x = rng.uniform(40, H - 40), rng.uniform(40, Wd - 40)
        if not (x > Wd - 150 and y < 140) and all((y - a) ** 2 + (x - b) ** 2 > 62 ** 2
                                                  for a, b in pts):
            pts.append((y, x))
    rad, ecc, ang = rng.uniform(13, 18, n), rng.uniform(0.8, 1.2, n), rng.uniform(0, np.pi, n)
    red, green = rng.uniform(700, 2200, n), rng.uniform(350, 1000, n)
    amp = np.where(rng.random(n) < 0.75, rng.uniform(0.5, 1.6, n), rng.uniform(0, 0.08, n))
    tau, start = rng.uniform(1.5, 6, n), rng.integers(8, 11, n)
    walk = np.cumsum(rng.normal(0, 0.35, (T, n, 2)), 0)
    frames = np.zeros((T, 2, H, Wd), np.uint16)
    for t in range(T):
        st = np.full((2, H, Wd), 200.0, np.float32)
        for k, (cy, cx) in enumerate(pts):
            y0, x0 = cy + 0.25 * t + walk[t, k, 0], cx + 0.15 * t + walk[t, k, 1]
            c, s = np.cos(ang[k]), np.sin(ang[k])
            u, v = (xx - x0) * c + (yy - y0) * s, -(xx - x0) * s + (yy - y0) * c
            r = np.sqrt((u / (rad[k] * ecc[k])) ** 2 + (v / (rad[k] / ecc[k])) ** 2)
            nuc, glow = 1 / (1 + np.exp((r - 1) * 7)), np.exp(-(r / 2.2) ** 2)
            rise = 0.0 if t < start[k] else 1 - np.exp(-(t - start[k] + 1) / tau[k])
            st[0] += green[k] * (1 + strength * amp[k] * rise) * (nuc + 0.10 * glow)
            st[1] += red[k] * (nuc + 0.05 * glow)
        st += rng.normal(0, 9, st.shape)
        frames[t] = np.clip(np.round(st), 0, 65535).astype(np.uint16)

    class Movie(ImageSource):
        def __init__(self):
            self.channels = ["Green", "Red"]
            self.n_timepoints, self.height, self.width = T, H, Wd

        def frame(self, t):
            return frames[int(t)]

        def close(self):
            pass
    return Movie()


def capture() -> dict:
    """Run the real windows; returns {shot: {"file", "a": {control: [x, y, w, h]}, ...}}
    (pixels of the screenshot) and writes it to shots.json."""
    shutil.rmtree(WORK, ignore_errors=True)
    SHOTS.mkdir(parents=True)
    for n in ("information", "warning", "critical"):               # nobody to click OK
        setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
    from peterpiper import users
    from peterpiper.config import Experiment, Settings
    from peterpiper.gui import exportdlg, setup, theme, troubledlg, userdlg
    from peterpiper.gui.clickwin import ClickWindow
    from peterpiper.gui.comparewin import CompareWindow
    for who in ("Sam", "Alex", "Jo"):
        users.add_user(who)
    users.activate("Sam")
    # Sam's own colour theme (every user has one) is THEME here, so the start window
    # shows it chosen - and the other colours with their lock, as a new user sees them
    from peterpiper import themegift, userprefs
    userprefs.save(themegift.TOPIC, {"theme": THEME})
    themegift._cache.clear()
    theme.apply(APP, THEME, 11.0)
    S: dict = {}

    def rect(top, widget=None, sub=None):
        """A widget (or a QRect inside it) in the top window's own coordinates."""
        r = sub if sub is not None else widget.rect()
        p = widget.mapTo(top, r.topLeft()) if widget is not top else r.topLeft()
        return [p.x(), p.y(), r.width(), r.height()]

    def in_image(w, y0, x0, y1, x1):
        """A box of the movie image (pixels of the movie) in the window's coordinates."""
        v = w.view
        a, b = (v.glw.mapTo(w, v.glw.mapFromScene(v.vb.mapViewToScene(QPointF(x, y))))
                for x, y in ((x0, y0), (x1, y1)))
        return [a.x(), a.y(), b.x() - a.x(), b.y() - a.y()]

    def tools_row(w):
        """Add, Remove and 'More tools' on the Draw page, as one box."""
        a, c = rect(w, w._tool_btn["add"]), rect(w, w.btn_tools)
        return [a[0], min(a[1], c[1]), c[0] + c[2] - a[0], max(a[3], c[3])]

    def shot(top, name, anchors, crop=None):
        for hidden in ("btn_smart", "smart_box"):    # an optional extra: not in this guide
            if hidden == "btn_smart" and hasattr(top, "btn_analyse"):
                continue             # 4.5: on the start window that name is Smart detect
            if hasattr(top, hidden):
                getattr(top, hidden).setVisible(False)
        want = SHOT_THEME.get(name.split("_")[0], THEME)
        if theme.current().name != want:             # this page's colour theme
            theme.switch(want)
            pump(0.4)
        pump(0.3)
        pm = top.grab(crop) if crop is not None else top.grab()
        k = pm.devicePixelRatio()
        ox, oy = (crop.x(), crop.y()) if crop is not None else (0, 0)
        pm.save(str(SHOTS / f"{name}.png"))
        S[name] = {"file": f"{name}.png", "a": {
            key: [round((x - ox) * k), round((y - oy) * k), round(w_ * k), round(h * k)]
            for key, (x, y, w_, h) in anchors.items()}}
        print("  shot", name, pm.width(), "x", pm.height(), flush=True)

    # ---- the troubleshooter and the export list open from the window: photograph them
    def trouble_exec(self):
        self.resize(1200, 720)
        self.show()
        t = time.time()
        while (self._running or len(self.tiles) < 4) and time.time() - t < 90:
            pump(0.1)
        self.pick(self.tiles[1])
        first, last = rect(self, self.tiles[0]), rect(self, self.tiles[-1])
        shot(self, "trouble", {
            "tile": rect(self, self.tiles[2]), "badge": rect(self, self.tiles[5].badge),
            "use": rect(self, self.btn_use),
            "tiles": [first[0], first[1], last[0] + last[2] - first[0],
                      last[1] + last[3] - first[1]]})
        self.reject()
        return self.result()

    def export_exec(self):
        self.show()
        pump(0.5)
        top = self.lbl_list.mapTo(self, QPoint(0, 0)).y() - 8     # (below the folder line)
        shot(self, "export", {"list": rect(self, self.lst), "go": rect(self, self.btn_go),
                              "tree": rect(self, self.tree)},
             crop=QRect(0, top, self.width(), self.height() - top))
        self.accept()
        return QDialog.Accepted
    troubledlg.TroubleDialog.exec = trouble_exec
    exportdlg.ExportDialog.exec = export_exec
    ClickWindow._ask_previous_run = lambda self, runs, **k: None
    CompareWindow.ASK_UNKNOWN = False

    def analyse(name, seed, strength, shots=False):
        """One movie through the real analysis window: background, AUTO-DETECT, track,
        SAVE (and, with shots, the troubleshooter and an export of the standard set)."""
        print("analysing", name, flush=True)
        folder = WORK / "Lab movies"
        folder.mkdir(exist_ok=True)
        src = synthetic(seed, strength)
        nd2 = folder / f"{name}.nd2"
        nd2.write_bytes((f"stands in for {name} " * (40 + seed)).encode())
        exp = Experiment(nd2_path=str(nd2), out_dir=users.output_dir(str(nd2)),
                         channels=list(src.channels), n_timepoints=src.n_timepoints,
                         width=src.width, height=src.height, um_per_px=0.5,
                         seconds_per_frame=30.0)
        exp.export_tiffs = False
        Path(exp.out_dir).mkdir(parents=True, exist_ok=True)
        w = ClickWindow(src, exp, Settings(baseline_timepoint=5))
        w._paths_ok = lambda *a, **k: True
        w.resize(*WIN)
        w.show()
        t = time.time()
        while (not w._offered or not w._bg_cands) and time.time() - t < 30:
            pump(0.1)
        pump(0.5)
        if shots:
            f0 = src.frame(0)[0].astype(float)                    # the cover's 'your movie'
            lo, hi = np.percentile(f0, [1, 99.8])
            g = np.ascontiguousarray((np.clip((f0 - lo) / (hi - lo), 0, 1) * 255)
                                     .astype(np.uint8))
            QImage(g.data, g.shape[1], g.shape[0], g.shape[1],
                   QImage.Format_Grayscale8).save(str(SHOTS / "movie.png"))
            shot(w, "draw_bg", {"use": rect(w, w.picker.btn_use),
                                "bg": in_image(w, *w._bg_cands[0].roi.bbox)})
        w._accept_background(0)
        wait(w)
        w._auto_select()
        wait(w)
        if shots:
            shot(w, "draw_cells", {
                "auto": rect(w, w.btn_auto), "tools": tools_row(w),
                "quick": rect(w, w.btn_quick),
                "next": rect(w, w.flow.btn_next), "bg": in_image(w, *w.background.bbox),
                "cell": in_image(w, *w.cells[3]["nucleus"].bbox),
                "image": in_image(w, 0, 0, src.height, src.width)})
        w._flow_next()                                             # 'Track 20 cells'
        wait(w)
        T = src.n_timepoints
        w.slider.setValue(T)
        pump(0.5)
        if shots:
            w.view.btn_auto.click()                # brightness set on the last timepoint
            play = []
            for t in list(range(1, T, 2)) + [T]:   # the movie played: every 2nd timepoint
                w.slider.setValue(t)
                shot(w, f"track_{t:02d}", {})
                play.append(S.pop(f"track_{t:02d}")["file"])
            shot(w, "track", {
                "image": in_image(w, 0, 0, src.height, src.width),
                "play": rect(w, w.btn_play), "traces": rect(w, w.traces.plot),
                "table": rect(w, w.traces.table), "trouble": rect(w, w.btn_trouble),
                "next": rect(w, w.flow.btn_next)})
            S["track"]["play"] = play
            w._troubleshoot(3, "nucleus")
            wait(w)
        w._show_page(3)                                            # Graphs & export
        pump(1.5)
        w._save_rois(silent=True)
        pump(0.5)
        if shots:
            g = w.graphs
            both = rect(w, w.btn_save)
            both[2] = rect(w, w.btn_export)[0] + w.btn_export.width() - both[0]
            shot(w, "graphs", {
                "rows": rect(w, g.row_y), "plot": rect(w, g.plot), "save": rect(w, w.btn_save),
                "export": rect(w, w.btn_export), "both": both, "where": rect(w, w.lbl_where),
                "saved": rect(w, w.lbl_saved)})
            g.plot.grab().save(str(SHOTS / "traces.png"))
            w._choose_outputs()                                    # the standard export
            t = time.time()
            done = lambda: (list(Path(exp.out_dir).rglob("*.xlsx"))                # noqa: E731
                            and not list(Path(exp.out_dir).rglob("EXPORT NOT FINISHED.txt")))
            while not done() and time.time() - t < 120:
                pump(0.2)
            wait(w)
            files = sorted(f for f in Path(exp.out_dir).rglob("Export_*/**/*") if f.is_file())
            S["export"]["files"] = [f.name for f in files]
            for f in files:                                        # two real pictures
                if f.suffix == ".png":
                    key = "roi_picture" if "ROI" in f.name else "graph_picture"
                    shutil.copy(f, SHOTS / f"{key}.png")
        w._dirty = False
        w.close()
        pump(0.5)

    analyse("example movie 1", 3, 1.0, shots=True)
    analyse("example movie 2", 4, 1.1)
    analyse("example movie 3", 5, 0.3)
    analyse("example movie 4", 6, 0.25)

    print("start window, users, Compare", flush=True)
    theme.switch(SHOT_THEME.get("start", THEME))   # before the window is made: its Theme
    pump(0.2)                                      # list then shows this theme chosen
    d = setup.SetupDialog()
    d.resize(*WIN)
    d.show()
    pump(2.0)
    who = next(x for x in d.findChildren(QLabel) if x.text().startswith("User:"))
    find = rect(d, d.lbl_find)
    find[2] = rect(d, d.btn_find)[0] + d.btn_find.width() - find[0]
    shot(d, "start", {"user": rect(d, who), "analyse": rect(d, d.btn_analyse),
                      "smart": rect(d, d.btn_smart),
                      "compare": rect(d, d.btn_compare), "recent": rect(d, d.tree_recent),
                      "find": find, "find_btn": rect(d, d.btn_find)})
    d.close()
    u = userdlg.UserDialog()
    u.show()
    pump(0.5)
    row = u.list.visualItemRect(u.list.item(0))
    bottom = u.list.mapTo(u, QPoint(0, u.list.height())).y() + 3
    shot(u, "user", {"name": rect(u, u.list.viewport(), row)},
         crop=QRect(0, 0, u.width(), bottom))                      # (down to the list)
    u.close()
    cw = CompareWindow()
    cw.setWindowState(Qt.WindowNoState)
    cw.resize(*WIN)
    cw.show()
    pump(1.0)
    by = {cw._nd2.get(p, ""): p for p in cw._paths}
    cw.set_groups({by[f"example movie {i}.nd2"]: ("Treated" if i < 3 else "Control")
                   for i in (1, 2, 3, 4)}, ask=False)
    cw.set_checked(list(cw._paths))
    cw.show_page("average")
    cw.set_mode("dishes")                          # one line per experiment
    cw.refresh()
    pump(1.5)
    shot(cw, "compare", {"tree": rect(cw, cw.tree), "plot": rect(cw, cw.plot),
                         "save": rect(cw, cw.btn_save), "new": rect(cw, cw.btn_new)})
    cw.close()
    pump(0.3)
    (WORK / "shots.json").write_text(json.dumps(S, indent=1), encoding="utf-8")
    return S


# ============================================================ 2 what is shown
# A pointer: (control captured above, words, "box" = a frame around it | "dot" = a ring
# on it | (fx, fy) = a ring at that part of it, 0..1).
PAGES = [
    dict(kind="cover"),
    dict(n="1", title="Start", shot="start",
         lead="Start PeterPiper, pick your name, then choose a movie.",
         pointers=[("user", "Your name: your work is kept apart from everybody else's", "box"),
                   ("analyse", "Analyse movies: choose your .nd2 movie", "box"),
                   ("smart", "Smart detect: another way - a few answers per movie", "box"),
                   ("compare", "Compare / average saved runs", "box"),
                   ("recent", "Recent analyses: open one again", (0.5, 0.12))]),
    dict(n="2", title="Draw", shot="draw_cells",
         lead="Tell PeterPiper where the background is, and let it find the cells.",
         pointers=[("bg", "First pick an empty, dark place as the background", "box"),
                   ("auto", "AUTO-DETECT finds the cells", "box"),
                   ("tools", "Add or Remove a cell yourself. More tools: resize, split, merge", "box"),
                   ("next", "Then press Track 20 cells", "box")]),
    dict(n="3", title="Track & check", shot="track",
         lead="Every cell is followed through the whole movie and measured.",
         pointers=[("traces", "A trace for every cell", (0.55, 0.45)),
                   ("table", "Untick a cell to leave it out", (0.06, 0.38)),
                   ("play", "Play: watch the outlines follow the cells", "box"),
                   ("trouble", "A cell looks wrong? ROI troubleshooter...", "box")]),
    dict(n="3", title="ROI troubleshooter", shot="trouble",
         lead="For one difficult cell: pictures to choose from. The other cells stay as they are.",
         pointers=[("tile", "The same cell, tracked several ways", (0.62, 0.42)),
                   ("badge", "good / ok / poor: how steady the outline is", "box"),
                   ("use", "Click the best one, then press Use ...", "box")]),
    dict(n="4", title="Graphs & export", shot="graphs",
         lead="Build the graph you want, then save and export.",
         pointers=[("rows", "Choose what to plot, for example F/F0", "box"),
                   ("save", "SAVE keeps this version of your work", "box"),
                   ("export", "EXPORT... writes the files", "box"),
                   ("plot", "The graph: every cell, and the mean of all cells", (0.5, 0.5))]),
    dict(n="4", title="What you get", shot="export", thumbs=True,
         lead="One click writes everything on your export list into a new folder.",
         pointers=[("list", "Your export list: Excel, Prism, graphs, ROI pictures, a Methods "
                            "text for your paper", (0.5, 0.3)),
                   ("go", "One click", "box")]),
    dict(n="5", title="Compare", shot="compare",
         lead="Several movies and experiments on one graph.",
         pointers=[("tree", "Tick movies; drag them into an experiment", (0.07, 0.27)),
                   ("plot", "One line per experiment: the mean of its movies", (0.6, 0.5)),
                   ("save", "Save... the graph and its tables", "box")]),
    dict(kind="know", title="Good to know", items=[
        ("Your work is saved by itself as you go.", ("graphs", "saved", 14)),
        ("Your movie file is only read. Results go into a new folder next to it.",
         ("graphs", "where", 8)),
        ("Something missing? Find my earlier work... looks for it.", ("start", "find", 14)),
        ("In a hurry? Quick mode asks a few questions with pictures: click the best one.",
         ("draw_cells", "quick", 10)),
        ("Not sure what a button does? Rest the mouse on it. Everything runs on this "
         "computer - nothing is uploaded.", None)]),
    dict(kind="get", title="Get started", items=[
        "Get the PeterPiper zip from your lab, or from the project page (its address is "
        "at the top of READ ME.txt).",
        "Unpack the zip, then double-click PeterPiper.bat (Windows) or "
        "PeterPiper.command (Mac). The first start installs what it needs: about "
        "5 minutes, internet once.",
        "The full manual is README.html in the program folder: double-click it."]),
]
COVER = ("PeterPiper turns a microscope movie of living cells into a trace for every cell, "
         "graphs, and files for Excel and Prism.")
STRIP = [("movie", "Your movie"), ("cells", "Cells found"), ("traces", "A trace for every cell"),
         ("files", "Excel, Prism, pictures")]

# A scene: (step name, shot, [(caption, control to highlight or "", seconds)]).
MOVIE = [
    ("", "title", [("From a microscope movie to graphs, Excel and Prism", "", 3.5)]),
    ("1 Start", "user", [("Start PeterPiper and pick your name", "name", 3.0)]),
    ("1 Start", "start", [("Press Analyse movies and choose your .nd2 movie", "analyse", 3.5)]),
    ("2 Draw", "draw_bg", [("First pick an empty, dark place as the background", "use", 3.5)]),
    ("2 Draw", "draw_cells", [("AUTO-DETECT finds the cells", "auto", 3.0),
                              ("Add or Remove a cell yourself - More tools: resize, split, merge", "tools", 3.5),
                              ("Then press Track 20 cells", "next", 2.5)]),
    ("3 Track & check", "track", [("Every cell is followed through the whole movie", "image", 1.5),
                                  ("A trace for every cell", "traces", 3.0),
                                  ("Untick a cell to leave it out", "table", 3.0),
                                  ("A cell looks wrong? ROI troubleshooter...", "trouble", 3.0)]),
    ("3 Track & check", "trouble", [("The same cell, tracked several ways: pick the best one",
                                     "tiles", 3.5), ("Then press Use ...", "use", 2.5)]),
    ("4 Graphs & export", "graphs", [("Choose what to plot, for example F/F0", "rows", 3.0),
                                     ("SAVE keeps your work, EXPORT... writes the files",
                                      "both", 3.5)]),
    ("4 Graphs & export", "export", [("Excel, Prism, graphs, ROI pictures, a Methods text",
                                      "list", 3.5), ("One click", "go", 2.0)]),
    ("5 Compare", "compare", [("Several movies and experiments on one graph", "plot", 4.5)]),
    ("", "end", [("The full manual: README.html in the program folder", "", 5.0)]),
]
END = ["Your work is saved by itself.", "Your movie file is only read.",
       "One zip for Windows and Mac."]


# ============================================================ 3 drawing
PW, PH = 1920, 1080                       # a page (13.33 x 7.5 inch at 144 px per inch)
FW, FH, BAR = 1280, 720, 84               # a movie frame, its caption bar
INK, MUTED, ACCENT = QColor("#1B2433"), QColor("#566074"), QColor("#E8590C")
PAPER, LINE, SOFT = QColor("#FFFFFF"), QColor("#C5CCD8"), QColor("#EEF1F6")
FONT = "Segoe UI"


def font(px, bold=False):
    f = QFont(FONT)
    f.setPixelSize(int(px))
    f.setBold(bold)
    return f


def text_h(s, px, w, bold=False):
    return QFontMetricsF(font(px, bold)).boundingRect(QRectF(0, 0, w, 4000),
                                                      Qt.TextWordWrap, s).height()


def write(p, x, y, w, s, px, bold=False, colour=INK, align=Qt.AlignLeft):
    """Word-wrapped text from (x, y); returns its height."""
    p.setFont(font(px, bold))
    p.setPen(colour)
    p.drawText(QRectF(x, y, w, 4000), int(align | Qt.AlignTop | Qt.TextWordWrap), s)
    return text_h(s, px, w, bold)


def picture(name):
    return QImage(str(SHOTS / name))


def fit(img, box: QRectF, centre=False) -> QRectF:
    k = min(box.width() / img.width(), box.height() / img.height())
    w, h = img.width() * k, img.height() * k
    if centre:
        return QRectF(box.x() + (box.width() - w) / 2, box.y() + (box.height() - h) / 2, w, h)
    return QRectF(box.x(), box.y(), w, h)


def place(p, img, box, centre=False, frame=True) -> QRectF:
    r = fit(img, box, centre)
    p.drawImage(r, img)
    if frame:
        p.setPen(QPen(LINE, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)
    return r


def stroke(p, draw, width=4):
    """An accent line with a white edge, so it shows on dark and on light."""
    for colour, wd in ((QColor(255, 255, 255, 235), width + 4), (ACCENT, width)):
        p.setPen(QPen(colour, wd, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        draw()


def disc(p, cx, cy, d, label):
    p.setPen(Qt.NoPen)
    p.setBrush(ACCENT)
    p.drawEllipse(QPointF(cx, cy), d / 2, d / 2)
    p.setFont(font(d * 0.56, True))
    p.setPen(PAPER)
    p.drawText(QRectF(cx - d / 2, cy - d / 2 - d * 0.03, d, d), Qt.AlignCenter, label)


def _ver() -> str:
    """The version on every page: '4.5' from the program's own 4.5.0."""
    import peterpiper
    return ".".join(peterpiper.__version__.split(".")[:2])


def header(p, pg, page_no):
    p.fillRect(QRectF(0, 0, PW, PH), PAPER)
    x = 60
    if pg.get("n"):
        disc(p, 60 + 36, 86, 72, pg["n"])
        x = 156
    write(p, x, 42, 1200, pg["title"], 62, True)
    if pg.get("lead"):
        write(p, 60, 136, PW - 120, pg["lead"], 34, colour=MUTED)
    write(p, PW - 660, PH - 46, 600, f"PeterPiper {_ver()} - a first look   {page_no}", 20,
          colour=MUTED, align=Qt.AlignRight)


def page_shot(p, pg, S):
    """A big screenshot with numbered pointers; the words are in the column beside it."""
    shot = S[pg["shot"]]
    img = picture(shot["file"])
    box = QRectF(60, 205, 1290, 430 if pg.get("thumbs") else 780)
    r = place(p, img, box)
    k = r.width() / img.width()
    col = max(1400, r.right() + 60)
    tw = PW - 60 - (col + 66)
    todo = []
    for n, (key, words, how) in enumerate(pg["pointers"]):
        x, y, w, h = shot["a"][key]
        t = QRectF(r.x() + x * k, r.y() + y * k, w * k, h * k)
        todo.append((t, words, how, max(48.0, text_h(words, 32, tw)), str(n + 1)))
    # the column reads 1, 2, 3 ... from the top (the order given), each label as near
    # its target as that allows - so a line may cross another a little
    ys, y = [], r.top()
    for t, _w, _h, bh, _n in todo:
        y = max(y, t.center().y() - bh / 2)
        ys.append(y)
        y += bh + 34
    over = y - 34 - max(r.bottom(), 900)
    for i in range(len(ys) - 1, -1, -1):      # push up what ran off the bottom
        if over <= 0:
            break
        ys[i] -= over
        if i:
            over = ys[i - 1] + todo[i - 1][3] + 34 - ys[i]
    for (t, words, how, bh, num), y in zip(todo, ys):
        c = QPointF(col + 24, y + 24)
        if how == "box":
            t = t.adjusted(-7, -7, 7, 7)
            end = QPointF(t.right(), min(max(c.y(), t.top() + 6), t.bottom() - 6))
            stroke(p, lambda: p.drawRoundedRect(t, 9, 9), 4)
        else:
            fx, fy = (0.5, 0.5) if how == "dot" else how
            end = QPointF(t.x() + t.width() * fx, t.y() + t.height() * fy)
            stroke(p, lambda: p.drawEllipse(end, 13, 13), 4)
        stroke(p, lambda: p.drawLine(end, c), 3)
        disc(p, c.x(), c.y(), 48, num)
        write(p, col + 66, y + 2, tw, words, 32)
    return r


def page_thumbs(p, S, top):
    """Under the export list: two real pictures it wrote, and the real file names."""
    x = 60
    for name, label in (("graph_picture.png", "A graph"), ("roi_picture.png", "An ROI picture")):
        r = place(p, picture(name), QRectF(x, top, 400, 300))
        write(p, x, r.bottom() + 8, 400, label, 28, colour=MUTED)
        x = r.right() + 40
    h = write(p, x, top - 8, PW - 60 - x, "In the new folder:", 30, True)
    write(p, x, top + h, PW - 60 - x, "\n".join(S["export"]["files"]), 30)


def page_cover(p, S):
    p.fillRect(QRectF(0, 0, PW, PH), PAPER)
    logo = QImage(str(REPO / "app" / "peterpiper" / "assets" / "logo_black.png"))
    place(p, logo, QRectF(60, 50, 560, 230), frame=False)
    write(p, 60, 300, 1500, "A first look", 96, True)
    write(p, 60, 440, 1500, COVER, 38, colour=MUTED)
    cells = S["draw_cells"]["a"]["image"]
    w, gap, top = 396, 72, 640
    for i, (what, label) in enumerate(STRIP):
        box = QRectF(60 + i * (w + gap), top, w, 297)
        if what == "files":
            p.setPen(QPen(LINE, 2))
            p.setBrush(SOFT)
            p.drawRect(box)
            for j, (kind, colour) in enumerate((("Excel workbook", "#1D7044"),
                                                ("Prism files", "#3B5BDB"),
                                                ("Graphs and pictures", "#566074"),
                                                ("Methods text", "#566074"))):
                chip = QRectF(box.x() + 28, box.y() + 22 + j * 66, w - 56, 52)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(colour))
                p.drawRoundedRect(chip, 10, 10)
                p.setFont(font(26, True))
                p.setPen(PAPER)
                p.drawText(chip, Qt.AlignCenter, kind)
        else:
            img = picture({"movie": "movie.png", "traces": "traces.png"}
                          .get(what, S["draw_cells"]["file"]))
            if what == "cells":
                img = img.copy(*cells)
            p.fillRect(box, PAPER)
            place(p, img, box, centre=True, frame=False)
            p.setPen(QPen(LINE, 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(box)
        write(p, box.x(), box.bottom() + 14, w, label, 32, True, align=Qt.AlignHCenter)
        if i:
            write(p, box.x() - gap, box.y() + 108, gap, "\u2192", 56, True, ACCENT,
                  Qt.AlignHCenter)


def page_know(p, pg, S):
    y = 230
    for words, crop in pg["items"]:
        disc(p, 84, y + 26, 22, "")
        h = write(p, 124, y, 860 if crop else 1500, words, 38)
        if crop:
            shot, key, pad = crop
            x0, y0, w0, h0 = S[shot]["a"][key]
            img = picture(S[shot]["file"])
            img = img.copy(QRect(x0 - pad, y0 - pad, w0 + 2 * pad, h0 + 2 * pad)
                           .intersected(img.rect()))
            place(p, img, QRectF(1040, y - 8, 800, 100))
        y += max(h, 100) + 56


def page_get(p, pg, S):
    y = 240
    for i, words in enumerate(pg["items"]):
        disc(p, 92, y + 30, 60, str(i + 1))
        y += write(p, 156, y, 1010, words, 38) + 64
    place(p, picture(S["user"]["file"]), QRectF(1240, 240, 620, 600))


def paint_page(p, i, S):
    pg = PAGES[i]
    kind = pg.get("kind", "shot")
    if kind == "cover":
        return page_cover(p, S)
    header(p, pg, i + 1)
    if kind == "shot":
        r = page_shot(p, pg, S)
        if pg.get("thumbs"):
            page_thumbs(p, S, r.bottom() + 46)
    else:
        {"know": page_know, "get": page_get}[kind](p, pg, S)


def make_pdf(S, path):
    pdf = QPdfWriter(str(path))
    pdf.setPageSize(QPageSize(QSizeF(PW / 144, PH / 144), QPageSize.Inch))
    pdf.setPageMargins(QMarginsF(0, 0, 0, 0))
    pdf.setResolution(144)
    pdf.setTitle(NAME)
    pdf.setCreator("PeterPiper build/make_guide.py")
    p = QPainter(pdf)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p.scale(pdf.width() / PW, pdf.height() / PH)
    for i in range(len(PAGES)):
        if i:
            pdf.newPage()
        paint_page(p, i, S)
    p.end()


def check_pages(S):
    """Each page as a PNG, drawn by the same code as the PDF (to look at)."""
    (WORK / "check").mkdir(exist_ok=True)
    for i in range(len(PAGES)):
        img = QImage(1100, 619, QImage.Format_RGB32)
        p = QPainter(img)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(1100 / PW, 1100 / PW)
        paint_page(p, i, S)
        p.end()
        img.save(str(WORK / "check" / f"page_{i + 1:02d}.png"))


# ---------------------------------------------------------------- the movie
def card(lines, big):
    """The first and last frame: the logo and a few words."""
    img = QImage(FW, FH - BAR, QImage.Format_RGB32)
    img.fill(PAPER)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    logo = QImage(str(REPO / "app" / "peterpiper" / "assets" / "logo_black.png"))
    r = place(p, logo, QRectF(0, 70, FW, 190), centre=True, frame=False)
    y = r.bottom() + 50
    for s in lines:
        y += write(p, 90, y, FW - 180, s, big, False, INK, Qt.AlignHCenter) + 14
    p.end()
    return img


def movie_frames(S):
    """[(png file, seconds)]: each step = the highlight moves to the control, then holds."""
    fdir = WORK / "frames"
    shutil.rmtree(fdir, ignore_errors=True)
    fdir.mkdir(parents=True)
    out, last = [], [None]

    def emit(img, sec):
        f = fdir / f"f{len(out):04d}.png"
        img.save(str(f))
        out.append((f, sec))
        last[0] = img

    def frame(base, where, tag, caption, hl=None):
        img = QImage(FW, FH, QImage.Format_RGB32)
        img.fill(SOFT)
        p = QPainter(img)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.drawImage(where.topLeft(), base)
        if hl is not None:
            stroke(p, lambda: p.drawRoundedRect(hl, 10, 10), 5)
        p.fillRect(QRectF(0, FH - BAR, FW, BAR), INK)
        x = 36
        if tag:
            p.setFont(font(30, True))
            p.setPen(QColor("#FFB489"))
            p.drawText(QRectF(x, FH - BAR, 400, BAR), Qt.AlignVCenter | Qt.AlignLeft, tag)
            x += QFontMetricsF(font(30, True)).horizontalAdvance(tag) + 34
        px = 36
        while QFontMetricsF(font(px, True)).horizontalAdvance(caption) > FW - x - 36:
            px -= 1
        p.setFont(font(px, True))
        p.setPen(PAPER)
        p.drawText(QRectF(x, FH - BAR, FW - x, BAR), Qt.AlignVCenter | Qt.AlignLeft, caption)
        p.end()
        return img

    def fade_to(img):
        if last[0] is None:
            return
        for a in (0.3, 0.6, 0.85):
            mix = QImage(last[0])
            p = QPainter(mix)
            p.setOpacity(a)
            p.drawImage(0, 0, img)
            p.end()
            out.append((fdir / f"f{len(out):04d}.png", 0.09))
            mix.save(str(out[-1][0]))

    area = QRectF(0, 0, FW, FH - BAR)
    for tag, shot, steps in MOVIE:
        if shot in ("title", "end"):
            full = card(["A first look"] if shot == "title" else END, 64 if shot == "title" else 40)
            anchors, plays = {}, []
        else:
            full = picture(S[shot]["file"])
            anchors, plays = S[shot]["a"], S[shot].get("play", [])
        where = fit(full, area.adjusted(14, 14, -14, -14), centre=True)
        k = where.width() / full.width()

        def small(img):
            return img.scaled(int(where.width()), int(where.height()), Qt.IgnoreAspectRatio,
                              Qt.SmoothTransformation)
        base, prev = small(full), None
        for j, (caption, key, sec) in enumerate(steps):
            hl = None
            if key:
                x, y, w, h = anchors[key]
                hl = QRectF(where.x() + x * k, where.y() + y * k, w * k, h * k) \
                    .adjusted(-6, -6, 6, 6)
            if j == 0:
                first = small(picture(plays[0])) if plays else base
                img = frame(first, where, tag, caption, hl)
                fade_to(img)
                for f in plays:                     # the movie played once, 4 per second
                    emit(frame(small(picture(f)), where, tag, caption, hl), 0.25)
            elif prev is not None and hl is not None:
                for a in (0.25, 0.5, 0.75):         # the highlight moves over
                    mid = QRectF(*(u + (v - u) * a for u, v in zip(prev.getRect(), hl.getRect())))
                    emit(frame(base, where, tag, caption, mid), 0.07)
            emit(frame(base, where, tag, caption, hl), sec)
            prev = hl
    return out


def make_gif(frames, path):
    """One palette for every frame, so only what changes is stored."""
    from PIL import Image
    keys = [Image.open(f).convert("RGB") for f, _s in frames[:: max(1, len(frames) // 10)]]
    sheet = Image.new("RGB", (FW, FH * len(keys)))
    for i, im in enumerate(keys):
        sheet.paste(im, (0, i * FH))
    pal = sheet.quantize(160, method=Image.Quantize.MEDIANCUT)
    ims = [Image.open(f).convert("RGB").quantize(palette=pal, dither=Image.Dither.NONE)
           for f, _s in frames]
    ims[0].save(str(path), save_all=True, append_images=ims[1:], loop=0, optimize=False,
                duration=[int(s * 1000) for _f, s in frames], disposal=1)


def make_mp4(frames, path, ffmpeg):
    lst = frames[0][0].parent / "frames.txt"
    lines = [f"file '{f.name}'\nduration {s:.3f}" for f, s in frames]
    lst.write_text("\n".join(lines + [f"file '{frames[-1][0].name}'"]) + "\n", encoding="utf-8")
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i",
                    lst.name, "-vf", "fps=25,format=yuv420p", "-c:v", "libx264", "-preset",
                    "slow", "-crf", "22", "-movflags", "+faststart", str(path.resolve())],
                   check=True, cwd=str(lst.parent))


def main() -> int:
    t0 = time.time()
    if ARGS.no_capture:
        S = json.loads((WORK / "shots.json").read_text(encoding="utf-8"))
    else:
        S = capture()
    OUT.mkdir(parents=True, exist_ok=True)
    made = [OUT / f"{NAME}.pdf", OUT / f"{NAME}.gif"]
    make_pdf(S, made[0])
    if ARGS.check:
        check_pages(S)
    frames = movie_frames(S)
    make_gif(frames, made[1])
    if ARGS.ffmpeg:
        made.append(OUT / f"{NAME}.mp4")
        make_mp4(frames, made[2], ARGS.ffmpeg)
    for f in made:
        print(f"{f}  {f.stat().st_size / 1e6:.2f} MB")
    print(f"{len(PAGES)} pages; movie {sum(s for _f, s in frames):.0f} s, {len(frames)} frames; "
          f"made in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
