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
D) screenshots: the picker with dim-cell proposals + the preload bar (dark and light)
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
    planes, _c = part_a_proposals()
    w = part_a_old_run()
    part_a_ui(w)
    w._dirty = False
    w.close()
    pump(0.3)
    part_b()
    part_c()
    part_d(planes)
    TK.center().wait_all(30)
    print("\nTimings:")
    for k, v in TIMES.items():
        print(f"  {k}: {v}")
    failed = [n for n, c in RESULTS if not c]
    print(f"\n{len(RESULTS) - len(failed)} / {len(RESULTS)} checks passed "
          f"({time.time() - t0:.0f} s)", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
