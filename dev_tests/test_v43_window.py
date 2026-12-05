"""
Developer test (not shipped): PeterPiper 4.3 - the analysis window: the background
with non-transfected cells, Back without freezing, the movie preloaded into memory.
Synthetic images / the shipped synthetic movie only (dev_tests/synthmovie.py);
made-up file names.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
    QT_QPA_FONTDIR=C:/Windows/Fonts python dev_tests/test_v43_window.py

A) BACKGROUND
  A1 proposals on a synthetic field with bright (transfected) cells, dim
     (untransfected) cells and empty areas: every proposal holds dim cells and never
     a pixel of a bright cell; the card says 'Contains N dim cells'; squares 25 - 60 um
  A2 channel-agnostic: the same with the sensor in any channel position, with and
     without a nuclear (DAPI-like) channel - dim cells seen only by their faint glow
  A3 no dim cells (bright cells + empty areas only): empty, dark squares, the card
     says 'No untransfected cells seen - empty area'; never on a bright cell
  A4 a region drawn by the user: how many dim / bright cells it holds
  A5 < 1 s on 4 x 2400 x 2400
  A6 an OLDER run (no 4.0 re-track data: an older version's result) with an
     automatic 'cut-out' background (holes where cells were, kind 'auto') is loaded
     with its tracking; 'Place it again' -> a proposed square -> the background IS
     the square (drawn, kind 'proposed'), the numbers update WITHOUT re-tracking
     (no track_cells call; cells' values bit-identical; background = a full TRACK &
     MEASURE with that square), the badges follow, it is saved (session file holds
     the square)
  A7 a background chosen while a job runs is used when the job ends (not dropped);
     the '+' on the image with your own region shown takes YOUR region; 'Draw a box'
     (two corners) gives a rectangle region on the card
B) BACK
  B1 Back from a loaded, tracked run with a slow results drive (session write 3 s),
     a slow movie file (closing 2 s, a frame read 1 s in progress) and a pending
     automatic update: the window's thread never stalls > 0.5 s (heartbeat), the
     close itself < 0.5 s
  B2 nothing is lost: the session is written afterwards (with the last change and the
     pending update marked stale); the movie file is closed only after its readers
     stopped; reloading finishes the update (= a full tracking)
  B3 the start window opens at once while the recent analyses are still being looked
     up (slow drive: 3 s); the list fills in afterwards
C) PRELOAD / SMALL COMPUTERS
  C1 the movie is preloaded in the background (progress signal, bar 'Whole movie in
     memory'); afterwards the slider and Play use memory (no file read, no 'loading')
  C2 a faked small free memory: the cache keeps only what fits (never more), the bar
     and its hover say so; the frames nearest the one shown are kept
  C3 the preload pauses while a job runs
  C4 worker processes from (faked) CPU and memory: 8 GB / 4-core laptop, 2-core,
     this kind of PC, low free memory; manual's default follows sysmem
  C5 cache sizes for the lab-sized movie (4 x 2400 x 2400) on an 8 GB laptop vs a big PC
E) THE ROI TROUBLESHOOTER FROM THE WINDOW
  E1 an older run (cannot be replayed cell by cell): one question, ONE tracking, then
     the troubleshooter opens by itself
  E2 a run of this version: no question, it opens at once
  E3 the ideas arrive one after another (a tile each); choosing works while they come
  E4 'Use this' re-tracks that cell only (no full tracking; the plan = that cell), the
     other cells bit-identical, the result = a full TRACK & MEASURE with that choice
  E5 the drawn timepoint still being read: a waiting box, then it opens by itself
F) SMALLER PREVIEWS (display only)
  F1 the store: offered only when the movie does not fit; a smaller copy of every
     timepoint (block means) as a Preview object, never an array; get / get_now only
     ever return full frames; memory within the limit; the lab-sized case
  F2 plenty of memory: no button
  F3 small memory + slow file: the button (hover: for looking only), on -> the bar says
     so, remembered; a timepoint not in memory shows its smaller copy at once over the
     whole image, then the full image takes its place; Play does not wait for the file
  F4 previews made of GARBAGE on purpose: background places, ROIs, tracking, every
     measurement and the 'x background' numbers are bit-identical to a normal run;
     every compute path got full frames; previews are asked for by the display only
  F5 off again / remembered for the next movie
D) screenshots: the picker with dim-cell proposals + the preload bar (dark and light)

One part only:  python dev_tests/test_v43_window.py E   (or C, F)
"""
from __future__ import annotations

import os
import shutil
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v43_window"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(HERE))

from PySide6.QtCore import QTimer                                      # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox                # noqa: E402

APP = QApplication.instance() or QApplication([])

import numpy as np                                                     # noqa: E402
import synthmovie as SM                                                # noqa: E402
from peterpiper import bgpropose as BP                                 # noqa: E402
from peterpiper import sysmem                                          # noqa: E402
from peterpiper import tasks as TK                                     # noqa: E402
from peterpiper.config import Settings                                 # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402

RESULTS = []
TIMES = {}
QMessageBox.exec = lambda self: 0
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
W.base_font_pt()
TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
sysmem.fake(available=16e9)                    # the whole (small) movie fits, unless faked


def ok(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f"  [{extra}]" if extra != "" else ""),
          flush=True)


def pump(sec=0.2):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.005)


def wait(w, limit=120):
    t = time.time()
    pump(0.2)
    while (w._busy_now() or w.bg_busy() or w.retracking() or w._retrack_timer.isActive()) \
            and time.time() - t < limit:
        pump(0.05)
    pump(0.3)


class Heartbeat:
    """The window thread's heartbeat: a 10 ms timer; the longest gap between beats."""

    def __init__(self):
        self.gaps, self._last = [], time.perf_counter()
        self.t = QTimer()
        self.t.timeout.connect(self._beat)
        self.t.start(10)

    def _beat(self):
        now = time.perf_counter()
        self.gaps.append(now - self._last)
        self._last = now

    def reset(self):
        self.gaps, self._last = [], time.perf_counter()

    def worst(self):
        return max(self.gaps + [time.perf_counter() - self._last])

    def stop(self):
        self.t.stop()


# ==========================================================================
#  synthetic fields
# ==========================================================================
def field(order=("GFP", "Cy5", "DAPI"), nuclear=True, dim=True, seed=3, H=900, W_=1200):
    """Cells on a 75 px grid (0.5 um / px) with an empty area; right of x 650 and every
    4th cell elsewhere are BRIGHT (transfected: 'GFP' +1500, 'mCherry' +700), the
    others dim (GFP +60 = their own faint glow); 'DAPI' (when nuclear) marks every
    cell (+900); other channels show nothing. Returns planes, bright mask, dim mask."""
    rng = np.random.default_rng(seed)
    C = len(order)
    img = np.full((C, H, W_), 200.0)
    yy, xx = np.ogrid[0:H, 0:W_]
    bright_m = np.zeros((H, W_), bool)
    dim_m = np.zeros((H, W_), bool)
    for i, cy in enumerate(range(60, H - 40, 75)):
        for j, cx in enumerate(range(60, W_ - 40, 75)):
            if 330 <= cx <= 600 and 300 <= cy <= 650:          # an empty area
                continue
            isb = cx > 650 or (i + j) % 4 == 0
            if not dim and not isb:
                continue
            m = (yy - cy) ** 2 + (xx - cx) ** 2 <= 14 ** 2
            (bright_m if isb else dim_m)[m] = True
            for c, name in enumerate(order):
                if name == "GFP":
                    img[c][m] += 1500 if isb else 60
                elif name == "DAPI" and nuclear:
                    img[c][m] += 900
                elif name == "mCherry" and isb:
                    img[c][m] += 700
    img += rng.normal(0, 8, img.shape)
    return np.clip(np.round(img), 0, 65535).astype(np.uint16), bright_m, dim_m


def slow_job(seconds, progress=None):
    """A stand-in for a long job (FuncJob passes progress)."""
    time.sleep(seconds)


def touches(mask, roi):
    y0, x0, y1, x1 = roi.bbox
    return bool(mask[y0:y1, x0:x1].any())


# ==========================================================================
#  A) background
# ==========================================================================
def part_a_proposals():
    print("--- A) background squares with dim (untransfected) cells")
    planes, bm, dm = field()
    t = time.perf_counter()
    cands = BP.propose(planes, 0.5, None, n=6, channels=["GFP", "Cy5", "DAPI"])
    TIMES["propose 3 x 900 x 1200"] = round(time.perf_counter() - t, 3)
    ok("A1 6 proposals, every one holds dim cells (kind 'cells', n_dim >= 1, dim pixels in)",
       len(cands) == 6 and all(c.kind == "cells" and c.n_dim >= 1 and touches(dm, c.roi)
                               for c in cands), [(c.kind, c.n_dim) for c in cands])
    ok("A1 ... and never a pixel of a bright cell", not any(touches(bm, c.roi) for c in cands))
    ok("A1 the card says 'Contains N dim cells'; squares 25 - 60 um; ranked",
       all(c.cells_text == f"Contains {c.n_dim} dim cell{'s' if c.n_dim != 1 else ''}"
           for c in cands) and all(24.5 <= c.size_um <= 60.5 for c in cands)
       and [c.rank for c in cands] == list(range(1, 7)) and cands[0].label == "BG 1"
       and all(cands[i].score <= cands[i + 1].score for i in range(5)),
       f"{cands[0].cells_text}; {[round(c.size_um) for c in cands]}")
    ok("A1 mean / SD exact (the whole square, cells included)",
       np.allclose(cands[0].mean, planes[:, cands[0].roi.bbox[0]:cands[0].roi.bbox[2],
                                         cands[0].roi.bbox[1]:cands[0].roi.bbox[3]]
                   .reshape(3, -1).mean(1)))
    # A2 channel-agnostic
    res = []
    for order, nuc in ((("DAPI", "GFP"), True), (("Cy5", "GFP"), False),
                       (("mCherry", "GFP", "Cy5", "DAPI"), True), (("GFP",), False),
                       (("Cy5", "DAPI", "GFP"), True)):
        p, b, d = field(order, nuc, seed=7)
        cs = BP.propose(p, 0.5, None, n=6, channels=list(order))
        good = len(cs) >= 4 and all(c.kind == "cells" and touches(d, c.roi)
                                    and not touches(b, c.roi) for c in cs)
        res.append((order, nuc, good, len(cs)))
    ok("A2 channel-agnostic: sensor in any position, with or without a nuclear stain",
       all(r[2] for r in res), [(r[0], r[1], r[3]) for r in res if not r[2]] or len(res))
    # A3 no dim cells: empty squares
    p, b, d = field(dim=False)
    cs = BP.propose(p, 0.5, None, n=6, channels=["GFP", "Cy5", "DAPI"])
    ok("A3 no untransfected cells: empty, dark squares, the card says so, never a bright cell",
       len(cs) >= 3 and all(c.kind == "empty" and c.n_dim == 0
                            and c.cells_text == "No untransfected cells seen - empty area"
                            and not touches(b, c.roi) for c in cs),
       cs[0].cells_text if cs else "")
    # A4 a region the user drew
    from peterpiper.segment import Roi
    own_dim = Roi.from_rect(110, 412, 105, 46, planes.shape[1:])        # two dim cells
    own_bright = Roi.from_rect(700, 100, 150, 150, planes.shape[1:])    # right: bright cells
    a = BP.measure_region(planes, own_dim, 0.5, ["GFP", "Cy5", "DAPI"])
    b_ = BP.measure_region(planes, own_bright, 0.5, ["GFP", "Cy5", "DAPI"])
    ok("A4 your own region: dim cells counted; bright cells named (better leave out)",
       a.n_dim >= 1 and a.n_bright == 0 and b_.n_bright >= 1 and "BRIGHT" in b_.cells_text
       and "BRIGHT" in b_.reason, f"{a.cells_text} | {b_.cells_text}")
    # A5 speed
    rng = np.random.default_rng(1)
    big = rng.normal(300, 10, (4, 2400, 2400)).astype(np.uint16)
    for cy in range(60, 2400, 150):
        for cx in range(60, 2400, 150):
            big[3, cy - 30:cy + 30, cx - 30:cx + 30] += 1500           # every nucleus
            if (cy // 150 + cx // 150) % 3 == 0:
                big[1, cy - 30:cy + 30, cx - 30:cx + 30] += 2500       # transfected
    ts = []
    for _ in range(2):
        t = time.perf_counter()
        cb = BP.propose(big, 0.325, None, n=6)
        ts.append(time.perf_counter() - t)
    TIMES["propose 4 x 2400 x 2400 (first, second)"] = tuple(round(x, 3) for x in ts)
    ok("A5 < 1 s on 4 x 2400 x 2400 (with dim cells)", max(ts) < 1.0 and len(cb) == 6
       and all(c.kind == "cells" for c in cb), f"{[round(x, 2) for x in ts]}")
    return planes, cands


def movie(name):
    d = OUT / "data"
    d.mkdir(parents=True, exist_ok=True)
    src, exp = SM.load(d / f"OUTPUT_{name}" / "results")
    exp.nd2_path = str(d / f"{name}.nd2")
    Path(exp.out_dir).mkdir(parents=True, exist_ok=True)
    if not Path(exp.nd2_path).exists():
        Path(exp.nd2_path).write_bytes((f"stands in for {name} " * 40).encode())
    return src, exp


def make_window(name, src=None, size=(1366, 728)):
    from peterpiper.gui.clickwin import ClickWindow
    ClickWindow._ask_previous_run = lambda self, runs, **k: None
    s_, exp = movie(name)
    w = ClickWindow(src or s_, exp, Settings(baseline_timepoint=1))
    w._paths_ok = lambda *a, **k: True
    w.resize(*size)
    w.show()
    t0 = time.time()
    while (not w._offered or not w._bg_cands) and time.time() - t0 < 30:
        pump(0.1)
    pump(0.3)
    return w


def sessions(w):
    from peterpiper import history
    d = Path(history.session_dir(w.exp.out_dir))
    return sorted(d.glob("*.npz")) if d.exists() else []


def old_run_file(name="old_run"):
    """An older version's run: tracked ROIs + measurements but no 4.0 re-track data
    (shifts / track quality), version 2.5, the automatic background with the cells
    cut out (kind 'auto'). Made with today's window, then made old."""
    from peterpiper import roifile
    from peterpiper.segment import auto_background_large
    w = make_window(name)
    w._accept_background(0)
    w._auto_select()
    wait(w)
    stacks = [w._load_frame(t) for t in (0, 6, 11)]
    cut, _msg = auto_background_large(stacks, w._occupied(), w.exp.um_per_px, max_um=60,
                                      min_um=10, clear_um=2)
    w.background, w._bg_auto, w._bg_kind = cut, True, "auto"
    w._replace_auto_background = lambda: None     # (keep the cut-out shape as it was)
    w._track()
    wait(w)
    trk = dict(w.track)
    for k in ("shifts", "track_q", "retrack", "trimmed"):
        trk.pop(k, None)
    state, anchors, comps, bg, shape, t0 = w._roi_state("saved")
    state.update(version="2.5.0", bg_auto=True, bg_kind="auto")
    for k in ("track_stale", "track_snap", "overrides"):
        state.pop(k, None)
    path = roifile.save_roi_file(OUT / f"{name}_ROIs.npz", anchors, bg, shape, t0 + 1,
                                 state=state, comps=comps, track=trk)
    holes = int((~np.asarray(cut.mask, bool)).sum())
    w._dirty = False
    w.close()
    pump(0.3)
    return path, holes


def part_a_old_run():
    print("--- A6) an older run's automatic cut-out background replaced, no re-tracking")
    from peterpiper import manual as MN
    from peterpiper import retrack as RT
    from peterpiper import roifile
    path, holes = old_run_file()
    w = make_window("old_run")
    w.load_run_file(str(path))
    wait(w)
    T = w.exp.n_timepoints
    loaded = w.track
    ok("A6 the older run loads WITH its tracking; its background is the automatic cut-out",
       loaded is not None and w._bg_kind == "auto" and holes > 0
       and not RT.replayable(loaded, T), f"{holes} px cut out; replayable "
                                         f"{RT.replayable(loaded, T) if loaded else None}")
    before_cells = {c: np.array(M.mean, copy=True) for c, M in loaded["meas"].items()}
    before_bg = np.array(next(iter(loaded["meas"].values())).background, copy=True)
    w._pick_background()                          # the toast's 'Place it again'
    t0 = time.time()
    while (not w._bg_cands or w._bg_cands_t != w._bg_frame_t()) and time.time() - t0 < 20:
        pump(0.1)
    pump(0.3)
    ok("A6 'Place it again': the picker with squares holding dim cells",
       w.picker.isVisible() and len(w._bg_cands) >= 1
       and all(c.kind in ("cells", "empty") for c in w._bg_cands)
       and w._bg_cands[0].kind == "cells", [(c.kind, c.n_dim) for c in w._bg_cands])
    calls = []
    real_tc = MN.track_cells

    def counting(*a, **k):
        calls.append(1)
        return real_tc(*a, **k)
    MN.track_cells = counting
    try:
        cand = w._bg_cands[0]
        w._accept_background(0)
        wait(w)
    finally:
        MN.track_cells = real_tc
    bg = w.background
    ok("A6 the chosen square replaces it (drawn as the square, kind 'proposed')",
       bg is not None and tuple(bg.bbox) == tuple(cand.roi.bbox) and bool(np.all(bg.mask))
       and w._bg_kind == "proposed" and w.view._background is bg
       and not w.view.bg_candidates(), f"{bg.bbox if bg else None} vs {cand.roi.bbox}")
    new = w.track
    rt = (new or {}).get("retrack") or {}
    ok("A6 measured again WITHOUT re-tracking (no track_cells call, background only)",
       new is not None and not calls and rt.get("full") is False
       and (rt.get("plan") or {}).get("background") is True, f"calls {len(calls)}, {rt}")
    same_cells = all(np.array_equal(before_cells[c], np.asarray(M.mean), equal_nan=True)
                     for c, M in new["meas"].items())
    ok("A6 the cells keep their values (bit-identical); the background changed",
       same_cells and not np.allclose(before_bg, next(iter(new["meas"].values())).background))
    cells = w._followed_cells()
    ref = real_tc(w.src, w.exp, cells, w.background, int(w.t0 or 0), **w._track_kw(cells))
    Mr = ref["meas"]
    ok("A6 the background values = a full TRACK & MEASURE with that square",
       all(np.array_equal(np.asarray(new["meas"][c].background), np.asarray(Mr[c].background))
           and np.array_equal(np.asarray(new["meas"][c].background_sd),
                              np.asarray(Mr[c].background_sd))
           for c in new["meas"]))
    B = w._bg_means_at(w.cur_t, w.store.get(w.cur_t))
    ok("A6 the badges / hover use the new background",
       B is not None and np.allclose(B, np.asarray(new["meas"][next(iter(new["meas"]))]
                                                   .background[w.cur_t])))
    t0 = time.time()
    while not sessions(w) and time.time() - t0 < 10:
        w._autosave()
        pump(0.3)
    TK.center().wait_all(20)
    ss = sessions(w)
    saved_bg = roifile.load_roi_file(ss[-1])[1] if ss else None
    st = roifile.load_roi_state(ss[-1])[0] if ss else {}
    ok("A6 saved: the session file holds the square (kind 'proposed') and the new numbers",
       saved_bg is not None and tuple(saved_bg.bbox) == tuple(cand.roi.bbox)
       and (st or {}).get("bg_kind") == "proposed", [p.name for p in ss])
    return w


def part_a_ui(w):
    print("--- A7) chosen while busy; '+' on your own region; Draw a box")
    from peterpiper.gui.workers import FuncJob
    w._pick_background()
    t0 = time.time()
    while (not w._bg_cands or w._bg_cands_t != w._bg_frame_t()) and time.time() - t0 < 20:
        pump(0.1)
    old = w.background
    i = 1 if len(w._bg_cands) > 1 else 0
    target = w._bg_cands[i].roi.bbox
    w._start(FuncJob(slow_job, 1.0), lambda _r: w._busy(False), "A job ...")
    pump(0.1)
    w.view.bg_plus_clicked.emit(i)                # the '+' on the image (the picker is off)
    pump(0.1)
    kept = w.background is old and w._bg_pending is not None
    wait(w)
    ok("A7 chosen while a job runs: kept, used when the job has finished",
       kept and w.background is not None and tuple(w.background.bbox) == tuple(target),
       f"kept {kept}")
    # Draw a box: two corners -> the region on the picker's card
    w._pick_background()
    pump(0.3)
    w.picker.btn_draw.click()
    ok("A7 'Draw a box' turns the rectangle tool on", w.view.mode == "rect")
    w.view.rect_done.emit((20.0, 20.0, 40.0, 30.0))
    t0 = time.time()
    while w.picker._own is None and time.time() - t0 < 10:
        pump(0.05)
    own = w.picker._own
    ok("A7 the box is a rectangle region shown on the card (your own, with its cells)",
       own is not None and tuple(own.roi.bbox) == (20, 20, 50, 60) and own.n_dim >= 0,
       getattr(own, "cells_text", ""))
    w.view.bg_plus_clicked.emit(0)                # the '+' beside your own region
    wait(w)
    ok("A7 the '+' with your own region shown takes YOUR region (not proposal 1)",
       w.background is not None and tuple(w.background.bbox) == (20, 20, 50, 60)
       and w._bg_kind == "hand", w.background.bbox if w.background is not None else None)


# ==========================================================================
#  B) Back
# ==========================================================================
class SlowSource:
    """The synthetic movie, but its file is slow: reading a frame takes read_s (while
    slow), closing takes close_s; records when it was closed and reads after that."""

    def __init__(self, src, read_s=0.0, close_s=0.0):
        self.s, self.read_s, self.close_s = src, read_s, close_s
        self.closed_at, self.reads_after_close, self.reads = None, 0, 0
        self.reading = threading.Event()
        for k in ("channels", "n_timepoints", "height", "width"):
            setattr(self, k, getattr(src, k))

    def frame(self, t):
        self.reads += 1
        if self.closed_at is not None:
            self.reads_after_close += 1
        if self.read_s:
            self.reading.set()
            time.sleep(self.read_s)
            self.reading.clear()
        return self.s.frame(t)

    def plane(self, t, c):
        return self.frame(t)[c]

    def crop(self, t, y0, y1, x0, x1):
        return np.ascontiguousarray(self.frame(t)[:, y0:y1, x0:x1])

    def close(self):
        time.sleep(self.close_s)
        self.closed_at = time.time()


def part_b():
    print("--- B) Back from a loaded, tracked run never freezes the window")
    from peterpiper import roifile
    from peterpiper.gui import clickwin as CW
    from peterpiper.gui.clickwin import P_TRACK
    # a tracked run, saved (the 'previous run' to look at)
    w0 = make_window("back_run")
    w0._accept_background(0)
    w0._auto_select()
    wait(w0)
    w0._track()
    wait(w0)
    run = w0._save_rois(silent=True)
    w0._dirty = False
    w0.close()
    pump(0.3)
    s_, _e = movie("back_run")
    slow = SlowSource(s_)
    w = make_window("back_run", src=slow)
    w.load_run_file(str(run))
    wait(w)
    w._show_page(P_TRACK)
    pump(0.3)
    ok("B loaded with its tracking (Track & check)", w.track is not None)
    # the user looks around and changes something: an automatic update is pending
    w._remove(3, "nucleus")
    ok("B a change after loading: an automatic update is pending",
       w.track is None and w._prev_track is not None)
    slow.read_s, slow.close_s = 1.0, 2.0          # the drive got slow
    real_write = CW.write_session_blob
    writes = []

    def slow_write(path, blob):
        time.sleep(3.0)                           # a slow / sleeping results drive
        writes.append(str(path))
        return real_write(path, blob)
    CW.write_session_blob = slow_write
    w.store._focus = 0
    w.store.request(9)                            # a frame read in progress (1 s)
    t0 = time.time()
    while not slow.reading.is_set() and time.time() - t0 < 3:
        time.sleep(0.01)
    hb = Heartbeat()
    pump(0.05)
    hb.reset()
    t = time.perf_counter()
    w._flow_back()                                # Track & check -> Draw
    pump(0.1)
    w._flow_back()                                # Draw -> the start window
    close_ms = (time.perf_counter() - t) * 1000.0
    from peterpiper.gui import setup as SU
    real_recent = SU.recent_analyses

    def slow_recent(*a, **k):
        time.sleep(3.0)                           # the run files sit on a slow drive
        return real_recent(*a, **k)
    SU.recent_analyses = slow_recent
    t = time.perf_counter()
    d = SU.SetupDialog()
    d.show()
    new_ms = (time.perf_counter() - t) * 1000.0
    pump(4.0)
    worst = hb.worst() * 1000.0
    hb.stop()
    TIMES["Back: close (window thread)"] = f"{close_ms:.0f} ms"
    TIMES["Back: start window shown"] = f"{new_ms:.0f} ms"
    TIMES["Back: longest stall of the window thread"] = f"{worst:.0f} ms"
    ok("B1 Back: the window closes at once (< 0.5 s) and goes to the start window",
       close_ms < 500 and w.go_back and not w.isVisible(), f"{close_ms:.0f} ms")
    ok("B1 the window thread never stalls > 0.5 s (heartbeat, Back + start window 4 s)",
       worst < 500, f"{worst:.0f} ms")
    ok("B3 the start window opens at once (< 0.5 s) while the recent list is looked up",
       new_ms < 500, f"{new_ms:.0f} ms")
    t0 = time.time()
    while d.tree_recent.topLevelItemCount() and "Looking" in d.tree_recent.topLevelItem(0).text(0) \
            and time.time() - t0 < 10:
        pump(0.1)
    ok("B3 ... and the list fills in afterwards",
       d.tree_recent.topLevelItemCount() >= 1
       and "Looking" not in d.tree_recent.topLevelItem(0).text(0),
       d.tree_recent.topLevelItem(0).text(0) if d.tree_recent.topLevelItemCount() else "")
    SU.recent_analyses = real_recent
    d.close()
    TK.center().wait_all(30)
    t0 = time.time()
    while slow.closed_at is None and time.time() - t0 < 10:
        pump(0.1)
    CW.write_session_blob = real_write
    ss = sessions(w)
    st = roifile.load_roi_state(ss[-1])[0] if ss else {}
    ok("B2 nothing lost: the session was written afterwards, with the last change (cell 4 "
       "gone) and the pending update marked stale (with its snapshot)",
       writes and ss and st.get("track_stale") is True and isinstance(st.get("track_snap"), dict)
       and len(st.get("cells", [])) >= 4 and not st["cells"][3], [p.name for p in ss])
    ok("B2 the movie file was closed only after the frame read in progress ended, and "
       "nothing read it afterwards", slow.closed_at is not None and slow.reads_after_close == 0)
    # reloading finishes the update = a full tracking
    s2, _e = movie("back_run")
    w2 = make_window("back_run", src=s2)
    w2.load_run_file(str(ss[-1]))
    wait(w2)
    cells = w2._followed_cells()
    from peterpiper import manual as MN
    ref = MN.track_cells(w2.src, w2.exp, cells, w2.background, int(w2.t0 or 0),
                         **w2._track_kw(cells))
    ok("B2 reloaded: the pending update is finished (= a full tracking)",
       w2.track is not None and all(
           np.array_equal(np.nan_to_num(w2.track["meas"][c].mean),
                          np.nan_to_num(ref["meas"][c].mean)) for c in ref["meas"]))
    w2._dirty = False
    w2.close()
    pump(0.3)


# ==========================================================================
#  C) preload, small computers
# ==========================================================================
def part_c():
    print("--- C) the movie preloaded into memory; small computers")
    from peterpiper import manual as MN
    from peterpiper.gui.framecache import PreloadStore
    s_, exp = movie("preload")

    class Counting:
        def __init__(self, s):
            self.s, self.n = s, 0
            for k in ("channels", "n_timepoints", "height", "width"):
                setattr(self, k, getattr(s, k))

        def frame(self, t):
            self.n += 1
            time.sleep(0.02)
            return self.s.frame(t)

        def crop(self, t, y0, y1, x0, x1):
            return np.ascontiguousarray(self.frame(t)[:, y0:y1, x0:x1])

        def close(self):
            pass
    T = SM.T
    # the store by itself, a slow file: progress is reported frame by frame
    slow = SlowSource(s_, read_s=0.05)
    st = PreloadStore(slow, T, 3 * SM.H * SM.W * 2)
    seen = []
    st.progress.connect(lambda n, want, tot: seen.append((n, want, tot)))
    t0 = time.time()
    while not st.done() and time.time() - t0 < 20:
        pump(0.05)
    pump(0.2)
    ok("C1 the preload reads every timepoint in the background, reporting its progress",
       st.cached() == T and len(seen) >= T - 1 and seen[-1] == (T, T, T)
       and [n for n, _w, _t in seen] == sorted(n for n, _w, _t in seen),
       f"{len(seen)} reports, last {seen[-1] if seen else None}")
    st.close(wait_s=1.0)
    src = Counting(s_)
    w = make_window("preload", src=src)
    t0 = time.time()
    while not w.store.done() and time.time() - t0 < 20:
        pump(0.05)
    pump(0.2)
    bar = w.bar_preload
    ok("C1 in the window: every timepoint in memory, the bar says 'Whole movie in memory'",
       w.store.cached() == T and bar.value() == T and "Whole movie in memory" in bar.format(),
       bar.format())
    ok("C1 the bar's hover says how much memory it uses and the limit",
       "Memory used" in bar.toolTip() and "limit" in bar.toolTip(), bar.toolTip()[:80])
    n0 = src.n
    for v in (T, 1, T // 2, 3, T - 1):
        w.slider.setValue(v)
        APP.processEvents()
        if w._waiting is not None:
            break
    w.btn_play.setChecked(True)
    pump(0.6)
    w.btn_play.setChecked(False)
    ok("C1 the slider and Play use memory: no file read, never 'loading'",
       src.n == n0 and w._waiting is None, f"{src.n - n0} reads")
    w._dirty = False
    w.close()
    pump(0.2)
    # C2 small memory
    fb = 3 * SM.H * SM.W * 2
    sysmem.fake(available=sysmem.RESERVE_BYTES + 4.2 * fb)      # room for 4 frames
    src2 = Counting(movie("small")[0])
    w = make_window("small", src=src2)
    t0 = time.time()
    while w.store.cached() < w.store.wanted() and time.time() - t0 < 20:
        pump(0.05)
    pump(0.3)
    cap = w.store.capacity
    most = [w.store.cached()]
    for v in range(1, T + 1):
        w.slider.setValue(v)
        pump(0.08)
        most.append(w.store.cached())
    pump(0.5)
    ok("C2 small free memory: only what fits is kept (never more than the limit)",
       cap == 4 and max(most) <= cap and w.store.plan["low"], f"cap {cap}, max {max(most)}")
    focus = w.cur_t
    near = sorted(w.store._cache)
    ok("C2 the frames nearest the one shown are the ones kept",
       focus in near and max(abs(t - focus) for t in near) <= cap, f"t {focus}: {near}")
    ok("C2 the bar and its hover say so (memory limit, the others read when shown)",
       "memory" in w.bar_preload.format() and "fit in the memory" in w.bar_preload.toolTip(),
       w.bar_preload.format())
    TIMES["small memory: frames kept"] = f"{cap} of {T}"
    # C3 paused while a job runs
    from peterpiper.gui.workers import FuncJob
    w._start(FuncJob(slow_job, 0.5), lambda _r: w._busy(False), "A job ...")
    pump(0.05)
    paused = w.store.paused()
    wait(w)
    ok("C3 the preload pauses while a job runs (and goes on after)",
       paused and not w.store.paused())
    w._dirty = False
    w.close()
    pump(0.2)
    sysmem.fake(available=16e9)
    # C4 worker processes
    lap = {"total": 8e9, "available": 3.5e9}
    cases = {"8 GB / 4 cores": sysmem.track_workers(lap, 4),
             "8 GB / 2 cores": sysmem.track_workers(lap, 2),
             "8 GB, 1.7 GB free / 4 cores": sysmem.track_workers(
                 {"total": 8e9, "available": 1.7e9}, 4),
             "32 GB / 20 cores": sysmem.track_workers({"total": 32e9, "available": 20e9}, 20),
             "64 GB / 64 cores": sysmem.track_workers({"total": 64e9, "available": 50e9}, 64)}
    TIMES["tracking workers"] = cases
    ok("C4 workers from CPU and memory: laptop 2, 2-core 1, low memory 1, big PC 8 (max)",
       cases == {"8 GB / 4 cores": 2, "8 GB / 2 cores": 1, "8 GB, 1.7 GB free / 4 cores": 1,
                 "32 GB / 20 cores": 8, "64 GB / 64 cores": 8}, cases)
    sysmem.fake(total=8e9, available=3.5e9, cpus=4)
    d4 = MN._default_procs()
    sysmem.fake(total=8e9, available=1.6e9, cpus=4)
    d1 = MN._default_procs()
    sysmem.fake(available=16e9)
    ok("C4 manual's default worker count follows the computer (faked: 2, then 1)",
       (d4, d1) == (2, 1), (d4, d1))
    # C5 the lab-sized movie
    lab = int(4 * 2400 * 2400 * 2 * 1.25)
    small_pc = sysmem.frame_budget(lab, 121, {"total": 8e9, "available": 3.5e9})
    big_pc = sysmem.frame_budget(lab, 121, {"total": 34e9, "available": 20e9})
    TIMES["lab-sized movie in memory"] = {"8 GB laptop": small_pc["frames"],
                                          "34 GB PC, 20 GB free": big_pc["frames"]}
    ok("C5 lab-sized movie: an 8 GB laptop keeps ~15 frames (< 1 GB), a big PC ~70",
       10 <= small_pc["frames"] <= 20 and small_pc["frames"] * lab < 1e9
       and big_pc["frames"] >= 60, TIMES["lab-sized movie in memory"])


# ==========================================================================
#  E) the ROI troubleshooter from the window
# ==========================================================================
def tracked_window(name):
    w = make_window(name)
    w._accept_background(0)
    w._auto_select()
    wait(w)
    w._track()
    wait(w)
    return w


def part_e():
    print("--- E) the ROI troubleshooter: opens by itself, ideas one by one, one cell only")
    from peterpiper import manual as MN
    from peterpiper import retrack as RT
    from peterpiper.gui import clickwin as CW
    from peterpiper.gui import troubledlg as TD
    from PySide6.QtWidgets import QProgressDialog
    full, replays, asked, opened = [], [], [], []
    real_tc, real_cw_tc = MN.track_cells, CW.track_cells
    real_q, real_exec, real_res = QMessageBox.question, TD.TroubleDialog.exec, \
        TD.TroubleDialog._on_result

    def counting(*a, **k):
        (replays if k.get("_replay") is not None else full).append(1)
        return real_tc(*a, **k)

    def question(_parent, _title, text, *a, **k):
        asked.append(text)
        return QMessageBox.Yes if "older PeterPiper version" in text else QMessageBox.No

    script = {"do": "quit"}
    seen = []                                   # (ideas done, tiles shown, still running)

    def on_result(self, r):
        real_res(self, r)
        if not r.candidate.current:
            n = len([x for x in self.results if not x.candidate.current])
            seen.append((n, len(self.tiles), self._running, time.perf_counter()))

    def fake_exec(self):
        opened.append(self)
        self.show()
        if script["do"] == "quit":
            pump(0.2)
            self.reject()
            return self.result()
        t0 = time.time()                        # choose while the ideas still come
        while len([x for x in self.results if not x.candidate.current]) < 3 \
                and time.time() - t0 < 60:
            pump(0.02)
        script["running_at_pick"] = self._running
        script["shown_at_pick"] = len(self.tiles)
        tile = next(t for t in self.tiles if not t.res.candidate.current)
        self.pick(tile)
        script["label"] = tile.res.candidate.label
        script["ideas"] = len([c for c in self.cands if not c.current])
        self._use()
        return self.result()
    MN.track_cells = counting
    CW.track_cells = counting
    QMessageBox.question = staticmethod(question)
    TD.TroubleDialog.exec = fake_exec
    TD.TroubleDialog._on_result = on_result
    try:
        # E1 an older run: asked once, tracked once, then the troubleshooter by itself
        path, _holes = old_run_file("old_ts")
        w = make_window("old_ts")
        w.load_run_file(str(path))
        wait(w)
        T = w.exp.n_timepoints
        was = RT.replayable(w.track, T)
        del full[:], replays[:], asked[:], opened[:]
        w._troubleshoot(0, "nucleus")
        t0 = time.time()
        while not opened and time.time() - t0 < 120:
            pump(0.05)
        wait(w)
        ok("E1 an older run: one question, ONE tracking, then the troubleshooter opens by "
           "itself", not was and len(asked) == 1 and len(full) == 1 and len(opened) == 1
           and RT.replayable(w.track, T) and w._then_troubleshoot is None,
           f"asked {len(asked)}, full tracks {len(full)}, opened {len(opened)}")
        w._dirty = False
        w.close()
        pump(0.3)
        # E2 a run of this version: no question; a choice re-tracks that cell only
        w = tracked_window("ts")
        k = 0
        cells = w._followed_cells()
        before = {c: np.array(M.mean, copy=True) for c, M in w.track["meas"].items()}
        del full[:], replays[:], asked[:], opened[:], seen[:]
        script["do"] = "use"
        t_use = time.perf_counter()
        w._troubleshoot(k, "nucleus")
        t_dlg = time.perf_counter() - t_use
        t1 = time.perf_counter()
        wait(w)
        t_choice = time.perf_counter() - t1
        new = w.track
        rt = (new or {}).get("retrack") or {}
        pairs = {tuple(p) for p in (rt.get("pairs") or [])}
        mine = {(c, k) for c in cells[k]}
        ok("E2 a run of this version: no question, the troubleshooter opens at once",
           not asked and len(opened) == 1 and not full, f"asked {len(asked)}")
        ok("E3 the ideas arrive one after another (a tile each), choosing works meanwhile",
           len(seen) >= 3 and [s[0] for s in seen[:3]] == [1, 2, 3]
           and [s[1] for s in seen[:3]] == [2, 3, 4] and script.get("running_at_pick")
           and script.get("ideas", 0) > 3,
           f"{[(s[0], s[1]) for s in seen[:4]]} of {script.get('ideas')} ideas; chosen "
           f"'{script.get('label')}' with {script.get('shown_at_pick')} tiles shown")
        ok("E4 'Use this' re-tracks that cell only: no full tracking, the plan is that cell",
           new is not None and not full and rt.get("full") is False
           and mine <= pairs and {p[1] for p in pairs} == {k}
           and (rt.get("plan") or {}).get("retrack") == {c: [k] for c in sorted(cells[k])}
           and ("nucleus", k) in w.overrides,
           f"full tracks {len(full)}, re-tracked {sorted(pairs)}, plan "
           f"{(rt.get('plan') or {}).get('retrack')}")
        others = [j for j in range(len(cells)) if j != k]
        ok("E4 every other cell keeps its numbers (bit-identical)",
           all(np.array_equal(before[c][:, :, others], np.asarray(M.mean)[:, :, others],
                              equal_nan=True) for c, M in new["meas"].items()))
        ref = real_tc(w.src, w.exp, cells, w.background, int(w.t0 or 0), **w._track_kw(cells))
        ok("E4 the result = a full TRACK & MEASURE with that choice (bit-identical)",
           all(np.array_equal(np.asarray(ref["meas"][c].mean), np.asarray(M.mean),
                              equal_nan=True) for c, M in new["meas"].items()))
        TIMES["troubleshooter: choice -> updated"] = f"{t_choice:.2f} s (dialog {t_dlg:.2f} s)"
        ok("E4 the update after the choice takes a moment (< 5 s, incl. the 0.8 s pause)",
           t_choice < 5.0, f"{t_choice:.2f} s")
        # E5 the drawn timepoint not in memory yet: a small waiting box, then by itself
        t0_ = int(w.t0 or 0)
        with w.store._lock:
            w.store._cache.pop(t0_, None)
            w.store._prev.pop(t0_, None)
        w.store.set_paused(True)                # (nothing reads it until it is asked for)
        w.slider.setValue(T)
        pump(0.1)
        with w.store._lock:
            w.store._cache.pop(t0_, None)
        del opened[:]
        script["do"] = "quit"
        w._troubleshoot(k, "nucleus")
        boxes = [b for b in w.findChildren(QProgressDialog) if b.isVisible()]
        at_once = len(opened)
        t0 = time.time()
        while not opened and time.time() - t0 < 30:
            pump(0.05)
        pump(0.3)
        ok("E5 the drawn timepoint still being read: a waiting box, then it opens by itself",
           at_once == 0 and len(boxes) == 1 and "ready" in boxes[0].labelText()
           and len(opened) == 1 and not any(b.isVisible()
                                            for b in w.findChildren(QProgressDialog)),
           f"opened at once {at_once}, boxes {len(boxes)}, opened {len(opened)}")
        w.store.set_paused(False)
        w._dirty = False
        w.close()
        pump(0.3)
    finally:
        MN.track_cells, CW.track_cells = real_tc, real_cw_tc
        QMessageBox.question = real_q
        TD.TroubleDialog.exec = real_exec
        TD.TroubleDialog._on_result = real_res


# ==========================================================================
#  F) smaller previews - for looking only
# ==========================================================================
def part_f():
    print("--- F) smaller previews when the movie does not fit in memory (display only)")
    from peterpiper import retrack as RT
    from peterpiper.gui import framecache as FC
    from peterpiper.gui.clickwin import ClickWindow
    T, H, Wd = SM.T, SM.H, SM.W
    fb = 3 * H * Wd * 2
    full = (3, H, Wd)
    small_mem = sysmem.RESERVE_BYTES + 4.2 * fb               # room for 4 full frames
    s_, _exp = movie("smallprev")
    # ---- F1 the store by itself
    sysmem.fake(available=small_mem)
    st = FC.PreloadStore(SlowSource(s_, read_s=0.01), T, fb)
    offer = st.small_offer()
    cap0 = st.capacity
    on = st.set_small(True)
    t0 = time.time()
    while not st.done() and time.time() - t0 < 20:
        pump(0.05)
    pump(0.2)
    pvs = [st.preview(t) for t in range(T)]
    ok("F1 it is offered when the movie does not fit; every timepoint gets a smaller copy",
       offer is not None and offer["all"] and offer["f"] == 2 and on and cap0 == 4
       and all(p is not None for p in pvs) and st.small_cached() == T
       and st.cached() <= st.capacity == offer["full"] < T,
       f"offer {offer}, full kept {st.cached()} of {T}")

    def block(a, f):
        c, h, w = a.shape[0], a.shape[1] // f * f, a.shape[2] // f * f
        b = a[:, :h, :w].astype(np.float64).reshape(c, h // f, f, w // f, f).mean(axis=(2, 4))
        return np.floor(b + 0.5).astype(a.dtype)
    ok("F1 a preview is not an array (a Preview: block means, the frame's shape noted)",
       all(isinstance(p, FC.Preview) and not isinstance(p, np.ndarray)
           and p.planes.shape == (3, H // 2, Wd // 2) and p.shape == (H, Wd) and p.f == 2
           and np.array_equal(p.planes, block(np.asarray(s_.frame(t)), 2))
           for t, p in enumerate(pvs)))
    got = [st.get(t) for t in range(T)]
    now = [st.get_now(t) for t in (0, T // 2, T - 1)]
    ok("F1 get / get_now only ever give the FULL frame (or nothing yet) - never a preview",
       all(a is None or (isinstance(a, np.ndarray) and a.shape == full) for a in got)
       and any(a is None for a in got)
       and all(isinstance(a, np.ndarray) and a.shape == full
               and np.array_equal(a, np.asarray(s_.frame(t)))
               for a, t in zip(now, (0, T // 2, T - 1))),
       f"{sum(a is not None for a in got)} of {T} full frames in memory")
    info = st.info()
    ok("F1 the memory used stays within the limit; off again: the copies are gone",
       info["used"] <= info["limit"] and info["small_on"] and info["small_f"] == 2
       and st.set_small(False) is False and st.preview(0) is None and st.capacity == cap0,
       f"{sysmem.gb(info['used'])} of {sysmem.gb(info['limit'])}")
    st.close(wait_s=1.0)
    sysmem.fake(available=16e9)
    st = FC.PreloadStore(s_, T, fb)
    ok("F1 a movie that fits: not offered, cannot be turned on",
       st.small_offer() is None and st.set_small(True) is False and st.preview(0) is None)
    st.close(wait_s=1.0)
    lab = sysmem.frame_budget(int(4 * 2400 * 2400 * 2 * 1.25), 121,
                              {"total": 8e9, "available": 3.5e9})
    sp = FC.small_plan(4 * 2400 * 2400 * 2, int(4 * 2400 * 2400 * 2 * 1.25), 121, lab)
    TIMES["lab-sized movie, 8 GB laptop, smaller previews"] = sp
    ok("F1 lab-sized movie on an 8 GB laptop: all 121 timepoints fit as smaller previews",
       sp["all"] and sp["f"] <= 4 and sp["bytes"] + sp["full"] * 4 * 2400 * 2400 * 2 * 1.25
       <= lab["budget"] * 1.001, sp)

    # ---- F2 a normal run (plenty of memory) to compare with
    def flow(w):
        """Background, go to timepoint 6, auto-detect there, track; what came out."""
        w._accept_background(0)
        w.slider.setValue(6)
        APP.processEvents()
        w._auto_select()
        wait(w)
        w._track()
        wait(w)
        cells = w._followed_cells()
        return dict(cells=[{c: RT.roi_fp(r) for c, r in cell.items()} for cell in cells],
                    bg=RT.roi_fp(w.background), t0=w.t0,
                    cands=[tuple(c.roi.bbox) for c in w._bg_cands],
                    mean={c: np.array(M.mean, copy=True) for c, M in w.track["meas"].items()},
                    back={c: np.array(M.background, copy=True)
                          for c, M in w.track["meas"].items()},
                    badges=np.array(w._bg_means_at(w.cur_t, w.store.get_now(w.cur_t))))
    w = make_window("prev_ref")
    ok("F2 plenty of memory: no 'Smaller previews' button, nothing made smaller",
       not w.btn_small.isVisible() and not w.store.small_on())
    ref = flow(w)
    w._dirty = False
    w.close()
    pump(0.3)

    # ---- F3 small memory, a slow file, and previews made of GARBAGE on purpose: if
    # anything drew, tracked or measured from a preview, the numbers would differ
    sysmem.fake(available=small_mem)
    real_shrink = FC.shrink
    rng = np.random.default_rng(7)

    def garbage(a, f):
        out = real_shrink(a, f)
        return rng.integers(0, 65535, out.shape).astype(out.dtype)
    seen_shapes, callers, badge_shapes = [], set(), []
    real_badges = ClickWindow._update_badges

    def badges(self, stack=None):
        if stack is not None:
            badge_shapes.append(getattr(stack, "shape", type(stack).__name__))
        return real_badges(self, stack)
    ClickWindow._update_badges = badges
    FC.shrink = garbage
    try:
        slow = SlowSource(movie("prev_small")[0], read_s=0.3)
        w = make_window("prev_small", src=slow)
        stw = w.store
        for name in ("get", "get_now"):
            def spy(t, _f=getattr(stw, name)):
                a = _f(t)
                seen_shapes.append(None if a is None else getattr(a, "shape", type(a)))
                return a
            setattr(stw, name, spy)
        real_prev = stw.preview

        def prev_spy(t):
            callers.add(sys._getframe(1).f_code.co_name)
            return real_prev(t)
        stw.preview = prev_spy
        tipt = w.btn_small.toolTip()
        ok("F3 small memory: the 'Smaller previews' button is offered (off), its hover says "
           "it is for looking only", w.btn_small.isVisible() and not w.btn_small.isChecked()
           and not stw.small_on() and "For looking only" in tipt and "never these copies" in tipt
           and "memory" in w.bar_preload.format(), w.bar_preload.format())
        w.btn_small.click()
        t0 = time.time()
        while not stw.done() and time.time() - t0 < 30:
            pump(0.05)
        pump(0.3)
        ok("F3 on: every timepoint has a smaller copy; the bar says so; it is remembered",
           stw.small_on() and stw.small_cached() == T and stw.cached() < T
           and "smaller previews" in w.bar_preload.format()
           and "Smaller previews are on" in w.bar_preload.toolTip()
           and w.settings.small_previews is True, w.bar_preload.format())
        sb = w.btn_small.mapTo(w, w.btn_small.rect().bottomRight())
        from PySide6.QtGui import QFontMetrics
        need = QFontMetrics(w.btn_small.font()).horizontalAdvance(w.btn_small.text()) + 16
        ok("F3 the button (on) fits in the window beside the bar (no cut-off text)",
           w.btn_small.isChecked() and sb.x() <= w.width() and w.btn_small.width() >= need
           and w.btn_small.font().weight() <= 500,
           f"{w.btn_small.width()} px wide, the text needs {need}")
        # a far timepoint: the preview at once, then the full frame takes its place
        far = T - 1
        with stw._lock:
            in_mem = far in stw._cache
        w.slider.setValue(far + 1)
        APP.processEvents()
        v = w.view
        rect = v.img.mapRectToParent(v.img.boundingRect())
        at_once = dict(waiting=w._waiting, f=v._small_f, shape=v._planes[0].shape,
                       rect=(round(rect.width()), round(rect.height())), label=w.lbl_t.text())
        ok("F3 a timepoint not in memory: its smaller copy shows at once, over the whole image",
           not in_mem and at_once["waiting"] == far and at_once["f"] == 2
           and at_once["shape"] == (H // 2, Wd // 2) and at_once["rect"] == (Wd, H)
           and "preview" in at_once["label"] and v._shape == (H, Wd), at_once)
        n_badges = len(badge_shapes)
        t0 = time.time()
        while w._waiting is not None and time.time() - t0 < 10:
            pump(0.02)
        ok("F3 ... then the full-size image takes its place by itself (badges only now)",
           w._waiting is None and v._small_f == 1 and v._planes[0].shape == (H, Wd)
           and "preview" not in w.lbl_t.text() and len(badge_shapes) > n_badges
           and np.array_equal(v._planes[0], np.asarray(slow.s.frame(far))[
               w._view_items[w.cmb_view.currentIndex()][1]]),
           f"{time.time() - t0:.2f} s")
        # Play runs through the whole movie although the file gives ~3 frames / s
        w.cmb_fps.setCurrentIndex(w.cmb_fps.findData(25))
        visited = []
        w.slider.valueChanged.connect(visited.append)
        w.btn_play.setChecked(True)
        pump(1.5)
        w.btn_play.setChecked(False)
        w.slider.valueChanged.disconnect(visited.append)
        TIMES["Play with smaller previews (file: 0.3 s a frame)"] = f"{len(visited) / 1.5:.0f} / s"
        ok("F3 Play does not wait for the file (previews): > 12 timepoints a second",
           len(visited) / 1.5 > 12 and len(set(visited)) == T, f"{len(visited)} in 1.5 s")
        pump(0.5)
        # the whole flow with garbage previews = the normal run, bit for bit
        w.slider.setValue(1)
        pump(0.1)
        got = flow(w)
        same_rois = got["cells"] == ref["cells"] and got["bg"] == ref["bg"] \
            and got["t0"] == ref["t0"] and got["cands"] == ref["cands"]
        ok("F4 drawn from the full image: the same background places, the same ROIs",
           same_rois and len(got["cells"]) > 4, f"{len(got['cells'])} cells")
        ok("F4 tracked and measured from the full images: every number bit-identical",
           all(np.array_equal(got["mean"][c], ref["mean"][c], equal_nan=True)
               and np.array_equal(got["back"][c], ref["back"][c], equal_nan=True)
               for c in ref["mean"]) and set(got["mean"]) == set(ref["mean"]))
        ok("F4 the 'x background' numbers come from the full image too",
           np.array_equal(got["badges"], ref["badges"], equal_nan=True))
        ok("F4 everything that computes got full frames only (store.get / get_now, badges)",
           len(seen_shapes) > 20 and all(s is None or s == full for s in seen_shapes)
           and len(badge_shapes) > 3 and all(s == full for s in badge_shapes),
           f"{len(seen_shapes)} frames asked for, {len(badge_shapes)} badge updates")
        ok("F4 previews are only ever asked for by the image display and Play",
           callers and callers <= {"_show_frame", "_play_tick"}, sorted(callers))
        uses = []
        for p in sorted((REPO / "app" / "peterpiper").rglob("*.py")):
            if p.name == "framecache.py":
                continue
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if "store.preview(" in line or "store._small" in line:
                    uses.append(f"{p.name}:{i}")
        ok("F4 in the code: store.preview( is used in two places, both in the window's display",
           len(uses) == 2 and all(u.startswith("clickwin.py:") for u in uses), uses)
        # screenshots: the bar with the button (on), and off
        from PySide6.QtCore import QRect
        nav = w.slider.parentWidget()
        top = nav.mapTo(w, nav.rect().topLeft())
        shots = []
        for tag in ("on", "off"):
            w.btn_small.setChecked(tag == "on")
            pump(0.2)
            p = SHOTS / f"v43_smaller_previews_{tag}.png"
            w.grab(QRect(top.x(), top.y() - 4, sb.x() - top.x() + 6, sb.y() - top.y() + 10)) \
                .save(str(p))
            shots.append(p)
        ok("F5 off again: the copies are gone, the choice is remembered as off",
           not stw.small_on() and stw.small_cached() == 0 and w.settings.small_previews is False
           and all(p.exists() for p in shots))
        w.btn_small.setChecked(True)             # remembered as on for the next movie
        pump(0.1)
        w._dirty = False
        w.close()
        pump(0.3)
        from peterpiper.config import load_settings
        saved = load_settings()[0]
        w2 = ClickWindow(SlowSource(movie("prev_next")[0], read_s=0.01), movie("prev_next")[1],
                         saved)
        w2._paths_ok = lambda *a, **k: True
        w2.resize(1366, 728)
        w2.show()
        pump(0.5)
        ok("F5 the next movie that does not fit starts with smaller previews by itself",
           saved.small_previews is True and w2.store.small_on() and w2.btn_small.isChecked()
           and w2.btn_small.isVisible())
        w2._dirty = False
        w2.close()
        pump(0.3)
    finally:
        FC.shrink = real_shrink
        ClickWindow._update_badges = real_badges
        sysmem.fake(available=16e9)


# ==========================================================================
#  D) screenshots
# ==========================================================================
def part_d(planes):
    print("--- D) screenshots")
    from peterpiper.gui.bgpicker import BgPicker
    from peterpiper.gui.imageview import ImageView
    from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
    paths = []
    for theme in ("midnight", "daylight"):
        TH.apply(APP, theme if theme in TH.THEMES else TH.DEFAULT, 11.0)
        cands = BP.propose(planes, 0.5, None, n=6, channels=["GFP", "Cy5", "DAPI"])
        win = QWidget()
        lay = QHBoxLayout(win)
        view = ImageView()
        lay.addWidget(view, 3)
        side = QWidget()
        side.setFixedWidth(380)
        sl = QVBoxLayout(side)
        pk = BgPicker()
        pk.set_candidates(cands, ["GFP", "Cy5", "DAPI"], 0.5)
        sl.addWidget(pk)
        sl.addStretch(1)
        lay.addWidget(side)
        win.resize(1366, 740)
        win.show()
        view.show_planes([planes[0], planes[2]], key="x", autorange=True)   # GFP + DAPI
        view.set_bg_candidates(cands, 0)
        pump(0.4)
        p = SHOTS / f"v43_bg_picker_{theme}.png"
        win.grab().save(str(p))
        paths.append(p)
        win.close()
        # the analysis window itself: picker + the preload bar under the time slider
        w = make_window(f"shot_{theme}")
        t0 = time.time()
        while not w.store.done() and time.time() - t0 < 10:
            pump(0.05)
        w.store._emit_progress()
        pump(0.3)
        p = SHOTS / f"v43_window_preload_{theme}.png"
        w.grab().save(str(p))
        paths.append(p)
        # the bar half-way (a bigger movie being read)
        w._preload_progress(64, 121, 121)
        pump(0.1)
        g = w.bar_preload.geometry()
        nav = w.slider.parentWidget()
        top = nav.mapTo(w, nav.rect().topLeft())
        bot = w.bar_preload.mapTo(w, w.bar_preload.rect().bottomRight())
        from PySide6.QtCore import QRect
        p = SHOTS / f"v43_preload_bar_{theme}.png"
        w.grab(QRect(top.x(), top.y() - 4, bot.x() - top.x() + 4, bot.y() - top.y() + 8)) \
            .save(str(p))
        paths.append(p)
        del g
        w._dirty = False
        w.close()
        pump(0.2)
    TH.apply(APP, "midnight", 11.0)
    ok("D screenshots saved", all(p.exists() for p in paths), [p.name for p in paths])


def main():
    t0 = time.time()
    only = {a.upper() for a in sys.argv[1:]}      # e.g. "E": that part only
    if only:
        if "E" in only:
            part_e()
        if "C" in only:
            part_c()
        if "F" in only:
            part_f()
    else:
        planes, _c = part_a_proposals()
        w = part_a_old_run()
        part_a_ui(w)
        w._dirty = False
        w.close()
        pump(0.3)
        part_b()
        part_c()
        part_e()
        part_f()
        part_d(planes)
    TK.center().wait_all(30)
    # 4.4: end as the program ends (app.main's last steps): a troubleshooter thread still
    # at work is stopped and waited for, then the closed windows are deleted in order
    from peterpiper import app as PROGRAM
    PROGRAM.stop_troubleshooters(30)
    pump(0.2)
    PROGRAM.delete_closed_windows()
    print("\nTimings:")
    for k, v in TIMES.items():
        print(f"  {k}: {v}")
    failed = [n for n, c in RESULTS if not c]
    print(f"\n{len(RESULTS) - len(failed)} / {len(RESULTS)} checks passed "
          f"({time.time() - t0:.0f} s)", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
