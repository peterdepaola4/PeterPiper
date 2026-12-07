"""
The PeterPiper main window: you click, the app draws; every ROI is redrawn at every
timepoint when tracked. Nothing is detected automatically.

Left: the image - Play / Pause, the timepoint slider, which channel is shown,
outlines and numbers on / off, brightness.
Right, top to bottom (the blue box always says what to do next):
    1  Tracking rules       one rule per compartment:
                            'Track [Nucleus] using [Cy5]  [ONLY|WITH|AND|IF] intensity in [GFP]'
                            (every channel is measured in every ROI - always)
    2  Add ROIs             Compartment (drawn and followed on its rule's image);
                            on/off tools: Add, Remove, Draw by hand, Resize, Split,
                            Merge (1.2: two ROIs next to each other become one
                            cell - roimerge.py), Add to cell (click a tool again
                            to turn it off).
                            Right-click an ROI to move it to another cell or make
                            it a cell of its own.
    3  Track and measure    every ROI redrawn at every timepoint
    4  Check                Play, and the trace panel (include / exclude lives there;
                            its 'As exported' view is the live graph: choose its look
                            there - the PNG export draws exactly that - and 'Save this
                            graph...' writes it as .prism / PNG / SVG)
    5  Export               your export list: only what you pick is written

V2.5: the background may be drawn by hand (Compartment 'Background' > Draw by
hand: a freehand outline) and includes cells; 'Tracker boundary' (step 3) draws
lines a cell's ROIs never cross; AUTO-DETECT shows a slider that keeps only the
brightest cells found; a session identical to the last one saved is not saved
again.

v2.3 session memory: your work (ROIs, tracking, include / exclude, baseline...)
is saved automatically into <results folder>/PeterPiper_sessions as you work (one
file per window session, replaced in one step - never anyone else's file), and
when an .nd2 analysed before is opened, the earlier runs are offered
(historydlg.PreviousRunsDialog; File > Earlier analyses of this file...).

PeterPiper 1.1: opens maximized and needs no scroll bar at 1366 x 768 - the side panel
shows ONE step page at a time (the step bar switches pages; rarely used things are in
step 2's More menu and the File menu), with SAVE (+ an optional note, kept in the saved
file's summary) and EXPORT always at its foot. A top row: Another file, Open results
folder, Compare, Undo and - for a movie in the queue (batchqueue.py) - 'Movie 2 of 5',
Skip, Next movie.
Hand-over to the app: next_request = {"nd2", "run"} ("close me and open this"),
load_run_file(path); Compare's openRequested(dict) is followed. Events (events.py):
main_window_ready, movie_opened, roi_added, roi_removed, saved, exported, movie_closed.
Smart auto-select (smartselect.py, optional) sits beside AUTO-DETECT, locked until earned.

PeterPiper 4.0: a 4-page flow (gui/pageflow.PageFlow across the top, with Back always
there and a 'Next' that says what comes next):
    1 Start            the start window (Back on page 2 goes there)
    2 Draw             BACKGROUND FIRST (gui/bgpicker.BgPicker: proposed dark, even places,
                       bgpropose.py); then the cells (compartment, tools, AUTO-DETECT,
                       Smart auto-select) with the tracking rules folded ('advanced');
                       every ROI shows its 'N x background' at the timepoint shown
                       (bgmultiple.py; Badges all / main / off under the image)
    3 Track & check    TRACK & MEASURE, tracker boundary, the tracking settings and the
                       low-vs-background flag folded; the traces panel (include / exclude,
                       x bg, baseline,
                       Undo) on the right; per-cell re-track and the ROI troubleshooter
                       (part 'trackx') drop into self.trackx_area / self.btn_trouble
    4 Graphs & export  the graph builder (part 'graphs': set_graph_widget(w) puts it in the
                       right panel on this page), add-ons (self.addons_area: drift
                       correction / kinetics), SAVE (+ note), EXPORT...
Long jobs that do not change the analysis (exports, raw TIFFs / viewing copies, the
autosave writes, the second copy and uploads) run in tasks.center() with their own data
(the export opens its own reader of the movie) - Next movie / Skip never wait for them;
only a foreground job (tracking, auto-detect: Stop) does. TaskStatusButton shows them at
the right of the status bar.
"""
from __future__ import annotations

import copy
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QCursor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDockWidget,
                               QFileDialog, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QScrollArea, QSlider, QSplitter,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, APP_TITLE, __version__
from .. import bgmultiple as BM
from .. import bgpropose as BP
from .. import graphstyle as GS
from .. import history
from .. import tasks as TK
from ..config import Experiment, Settings, save_settings
from ..export import (catalog, clean_prefix, graph_file_name, run_export, save_graph_files,
                      standard)
from ..plots import preferred_sheets
from ..manual import (COMPS, FILE_NAMES, LABELS, _overlap_px, _region, extend_roi,
                      resize_roi, split_roi, auto_background, auto_select, background_at, cut_overlaps, draw_at,
                      from_outline, link_cell, track_cells, background_from_outline,
                      background_warning)
from ..nd2io import ImageSource, export_tiffs
from ..qc import gate_reason, run_qc
from ..roifile import (load_roi_file, load_roi_state, load_roi_track, read_summary, roi_path,
                       save_roi_file, session_blob, track_problem, write_session_blob)
from ..rules import (HELP, MODE_HELP, MODE_LABELS, MODES, TrackRule, apply_and, default_rules,
                     gate_snr, guide_key, guide_plane, make_norm)
from ..safety import error_text, exists, is_dir, movie_stem, plain_path
from ..segment import Roi
from . import widgets as W
from .bgpicker import BgPicker
from .exportdlg import ExportDialog, SaveGraphDialog
from .frames import FrameStore
from .historydlg import PreviousRunsDialog, when_text
from .imageview import ImageView
from .pageflow import PageFlow
from .tips import help_button, tip
from .widgets import cell_colour

COMPARE_TIP = ("Compare saved runs (this file's and others'): one coloured mean ± SEM line per "
               "run, n = its included cells, saved as one Prism file + PNG / SVG / CSV. Save "
               "this run first (it is saved automatically) to include it.")
from .traces import TracePanel
from .workers import FuncJob, JobRunner

FOLLOW = ["nucleus", "cell", "cytoplasm", "mito"]
HINTS = {
    "nucleus": "Click the middle of each nucleus you can see on {ch}.",
    "cell": "Click inside each whole cell you can see on {ch}.",
    "cytoplasm": "Click in the cytoplasm of each cell on {ch}. The nucleus is cut out for "
                 "you (that cell's nucleus ROI if you drew one, otherwise the dark hole).",
    "mito": "Click on each cell's mitochondria on {ch}: the region holding them is outlined "
            "and the mitochondria inside it (strands / puncta) are found as many small "
            "pieces - only those pixels are measured, not the space between them.",
    "background": "ADD: click to put a 60 µm background square there. DRAW BY HAND: hold the "
                  "button and draw around the region you want. Cells in it are fine (their "
                  "autofluorescence is background). Every pixel of the region is used; after "
                  "tracking you are told if the background jumps or drifts, and can redraw it.",
}
TOOLS = {"add": ("Add", "#2e9e4f", "● ADDING"),
         "remove": ("Remove", "#c94040", "● REMOVING"),
         "draw": ("Draw by hand", "#d98a1f", "● DRAWING"),
         "resize": ("Resize", "#7b4fc9", "● RESIZING"),
         "split": ("Split", "#1f8a99", "● SPLITTING"),
         "merge": ("Merge", "#4a63b8", "● MERGING"),
         "extend": ("Add to cell", "#b0458f", "● ADDING TO CELL")}
# 1.2: the tool buttons' two rows (each button as wide as its text needs)
TOOL_ROWS = (("add", "remove", "draw", "resize"), ("split", "merge", "extend"))
ACTIVE = {"add": "ADDING {c} on {ch}: click each one. Click Add again (or Esc) to stop.",
          "remove": "REMOVING {c}: click the ones to delete. Click Remove again (or Esc) to stop.",
          "draw": "DRAWING {c} by hand: click around it, double-click to finish. Click again "
                  "(or Esc) to stop.",
          "resize": "RESIZING {c}: click a cell, then scroll up (bigger) or down (smaller) - "
                    "as far as you like. Click Resize again (or Esc) to stop.",
          "split": "SPLITTING {c}: hold the left button and draw a line through an ROI - it "
                   "becomes two cells. Click Split again (or Esc) to stop.",
          "merge": "MERGING {c}: click an ROI, then the one next to it - they become one "
                   "cell. Click Merge again (or Esc) to stop.",
          "extend": "ADDING TO A CELL ({c}): click the cell's ROI, then click each missed "
                    "part next to it. Click the tool again (or Esc) to stop."}
TOOL_HELP = {
    None: "No tool on: clicking the image selects a cell (its trace lights up). "
          "Turn on Add to add ROIs.",
    "add": "Click the image: an ROI of the chosen compartment is drawn around each click.",
    "remove": "Click an ROI of the chosen compartment to delete it.",
    "draw": "Click around the outline; double-click (or right-click) to finish each one.",
    "resize": "Click a cell, then scroll the mouse wheel: up = bigger, down = smaller "
              "(12 % per notch, no limit; redrawn from the image). 'Resize all cells "
              "together' does every cell at once.",
    "split": "Hold the left mouse button and draw a line across an ROI: it is cut along "
             "the line into two cells (the line's ends are continued, so roughly across "
             "is enough).",
    "merge": "Two ROIs next to each other that are really one cell: click one, then the "
             "other - they become one ROI (the gap between them filled; other cells' "
             "pixels are never taken). It keeps the first one's number. Track again "
             "afterwards; Undo takes it back.",
    "extend": "Click an ROI to pick its cell, then click outside it where the cell continues: "
              "that part is outlined from the image and joined to the ROI.",
}


AUTO_TIP = ("Detects the well-defined (high-confidence) ROIs of the chosen compartment on its "
            "rule's image in a second or two (clearly above background, normal size and shape, "
            "separate). Under an IF rule, cells without signal in the second channel are "
            "skipped. Fix the rest by hand; Undo removes them all.")
STEP_NAMES = ("Rules", "ROIs", "Track", "Check", "Export")   # before 4.0 (the step bar)
# 4.0: the pages (gui/pageflow.py); 0 = the start window, the window shows 1 - 3
P_START, P_DRAW, P_TRACK, P_GRAPHS = 0, 1, 2, 3
OLD_STEP_PAGE = (P_DRAW, P_DRAW, P_TRACK, P_TRACK, P_GRAPHS)   # _goto_step(old step)
# 4.4: the tools always on the Draw page; the others are one click away in 'More tools'
MAIN_TOOLS = ("add", "remove")
MORE_TOOLS = ("draw", "resize", "split", "merge", "extend")
# 4.4: on a small screen (1366 x 768) the text is this much of its normal size, not
# less (0.85 before: too small to read comfortably; everything still fits)
TEXT_SMALLEST = W.TEXT_FLOOR
BADGE_MODES = (("all", "All channels"), ("main", "Main channel"),
               ("numbers", "Numbers only"), ("off", "Off"))
NEXT_TIPS = {P_DRAW: "Follow every cell through the movie and measure every channel in every "
                     "ROI (TRACK & MEASURE), then check the traces.",
             P_TRACK: "Build graphs and export your results (Excel, Prism, CSV ...).",
             P_GRAPHS: "Open the next movie of your queue (or go back to the start window "
                       "for another movie). Your work here is saved first."}

AUTOSAVE_MS = 2000          # autosave this long after the last change (milestones: at once)
_INDEX_LOCK = threading.Lock()   # run_history.json is written from several threads


def _more_open_files() -> None:
    """4.0: the C runtime allows only 512 open files (FILE*) at once by default; Qt's
    FreeType font engine (offscreen, some setups) keeps every font file it used open,
    and numpy / scipy then cannot open a file (np.load, qhull's message file) - raise
    the limit once (Windows only; harmless elsewhere)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        crt = ctypes.cdll.ucrtbase
        if crt._getmaxstdio() < 4096:
            crt._setmaxstdio(4096)
    except Exception:                                              # noqa: BLE001
        pass


_more_open_files()


def _blank() -> Roi:
    r = Roi((0, 0, 1, 1), np.zeros((1, 1), bool), "empty")
    r.include = False
    return r


def _same_path_key(p) -> str:
    return os.path.normcase(os.path.abspath(plain_path(str(p))))


def record_run(nd2_path, path) -> None:
    """Add an ROI / session file to this computer's list of runs (history.py);
    never raises. Any thread."""
    try:
        with _INDEX_LOCK:
            history.record_run(nd2_path, path, read_summary(path))
    except Exception:                                              # noqa: BLE001
        pass


class _SessionWriter(QObject):
    """Writes the session file in a background thread (packing is done before,
    in the window's thread, so what is written is a consistent snapshot).
    One write at a time; a newer snapshot of the same file replaces one still
    waiting (latest wins) - a snapshot for another file (a new session after
    loading a run) waits its turn. done(path, error, write ms) arrives in the
    window's thread."""

    done = Signal(str, str, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._jobs: Dict[str, tuple] = {}            # file -> newest snapshot (in order)
        self._thread = None                          # 4.0: the running task (tasks.Task)
        self._alive = True                           # False once the window is gone
        self.after_close = None                      # 4.3: fn(nd2, out) after a write then

    def closing(self) -> None:
        """4.3: the window is closing - not waited for: what is submitted is written
        by the task center; afterwards (no window to tell) after_close runs."""
        self._alive = False

    def submit(self, path: Path, blob: dict, nd2_path: str, out_dir: str = "") -> None:
        with self._lock:
            self._jobs[str(path)] = (Path(path), blob, str(nd2_path), str(out_dir or ""))
            if self._thread is None:
                # 4.0: in the task center (a light 'autosave' task) - never in the window's
                # thread, and it carries on if the window closes
                self._thread = TK.center().submit(
                    "autosave", f"Autosave of {Path(str(nd2_path)).name}",
                    lambda _p, _c: self._run(), heavy=False,
                    data={"folder": str(Path(path).parent), "path": str(path)})

    def busy(self) -> bool:
        with self._lock:
            return self._thread is not None

    def _run(self) -> None:
        while True:
            with self._lock:
                job = self._jobs.pop(next(iter(self._jobs)), None) if self._jobs else None
                if job is None:
                    self._thread = None
                    return
            path, blob, nd2, out = job
            t = time.perf_counter()
            err = ""
            try:
                if callable(blob):                   # 4.3: packed here (the window closed)
                    got = blob()
                    if got is None:                  # exactly what was saved last
                        continue
                    path, blob = got
                write_session_blob(path, blob)
            except Exception as exc:                               # noqa: BLE001
                err = error_text(exc)
            ms = (time.perf_counter() - t) * 1000.0
            if not err:
                record_run(nd2, path)
                if out:                              # 4.0: uploads the options ask for
                    _results_written(nd2, out, "autosave")
            try:
                if self._alive:
                    self.done.emit(str(path), err, ms)
                elif not err and self.after_close is not None:
                    self.after_close(nd2, out)       # 4.3: e.g. the second copy
            except RuntimeError:                     # the window (and this object) is gone
                pass
            except Exception:                                      # noqa: BLE001
                pass

    def flush(self, timeout: float = 60.0) -> None:
        """Wait until everything submitted is on disk (closing the window)."""
        end = time.perf_counter() + timeout
        while time.perf_counter() < end:
            with self._lock:
                t = self._thread
            if t is None:
                return
            if t.state == TK.CANCELLED or (t.finished and t.state != TK.DONE) or                     (t.state == TK.QUEUED and TK.center().closed()):
                with self._lock:                     # never ran (the program is ending):
                    self._thread = None              # written here, now
                if self._jobs:
                    self._run()
                return
            t.wait(0.05)


def _norm_snap(snap):
    """4.0: a retrack.snapshot as it is after a round trip through a saved file (JSON:
    tuples become lists; tracker-boundary keys stay cell numbers) - so a snapshot
    read back from a session compares exactly like one made now."""
    if snap is None:
        return None
    import json
    out = json.loads(json.dumps(snap, default=list))
    if isinstance(out.get("boundaries"), dict):
        out["boundaries"] = {int(k): v for k, v in out["boundaries"].items()}
    return out


def _results_written(nd2: str, out_dir: str, kind: str, extra=()) -> None:
    """4.0: after a SAVE / autosave / export (any thread): the uploads the user's lab
    folder options ask for (transfers.on_results_written submits them as tasks)."""
    try:
        from .. import transfers
        transfers.on_results_written(str(nd2), str(out_dir), kind,
                                     extra=[str(e) for e in extra if e])
    except Exception:                                              # noqa: BLE001
        pass


_LINGER: list = []                               # 4.0: jobs still stopping after a close


def _job_stopped(r) -> bool:
    """4.3: has a runner's work really stopped (any thread may ask)?"""
    ev = getattr(getattr(r, "job", None), "stopped", None)
    if ev is not None:
        return ev.is_set()
    th = getattr(r, "thread", None)
    try:
        return th is None or not th.isRunning()
    except RuntimeError:
        return True
EXPORT_MARKER = "EXPORT NOT FINISHED.txt"         # 4.0: in an export folder until it is done
_COPY_EXTRA: Dict[str, list] = {}                # 4.0: export folders the next copy adds
_COPY_LOCK = threading.Lock()


def keep_copy_task(nd2: str, out: str, extra=(), on_text=None):
    """1.2.2 'Also keep a copy in' as a 4.0 background task (kind 'copy'): copies this
    movie's results to the second folder (cloud.keep_copy). A copy still waiting is
    reused (its export folders added). on_text(text) in the window thread, once done.
    Returns the task, or None when no second folder is set."""
    try:
        from .. import cloud
        root = cloud.copy_root()
    except Exception:                                              # noqa: BLE001
        return None
    if not root:
        return None
    try:                       # 4.1: the second folder IS where the results go: nothing to do
        if cloud._norm(cloud.copy_target(nd2, out, root)) == cloud._norm(out):
            return None
        if not any(cloud.copy_rules().values()):    # 4.5: no kind of file goes there
            return None
    except Exception:                                              # noqa: BLE001
        pass
    with _COPY_LOCK:
        _COPY_EXTRA.setdefault(out, [])
        _COPY_EXTRA[out] += [str(e) for e in extra if e and not str(e).startswith(out)]

    def work(_progress, _cancelled):
        with _COPY_LOCK:
            more = _COPY_EXTRA.pop(out, [])
        rep = cloud.keep_copy(nd2, out, root, extra=more)   # (4.5: by the kinds chosen)
        try:                                    # 4.5: the list of what was sent
            from .. import transfers
            transfers.note_copied("copy", rep, out)
        except Exception:                                          # noqa: BLE001
            pass
        if rep.problem:
            return f"Second copy not kept: {rep.problem}"
        if rep.failed:
            return (f"Second copy: {len(rep.failed)} file(s) could not be copied to "
                    f"{rep.folder} ({rep.failed[0][1]})")
        return f"Copy kept in {rep.folder}"

    def done(t) -> None:
        if on_text is None:
            return
        text = t.result if t.state == TK.DONE else f"Second copy not kept: {t.error or t.state}"
        try:
            on_text(str(text))
        except RuntimeError:                       # the window is gone
            pass
    return TK.center().submit("copy", f"Second copy of {Path(nd2).name}", work, on_done=done,
                              key="copy:" + _same_path_key(out),
                              data={"folder": str(root), "path": str(out)})


class _ElideButton(QPushButton):
    """1.1: a button whose (long) text is shortened with ... to fit its width; the
    whole text stays in full_text() (and the tooltip)."""

    def __init__(self) -> None:
        super().__init__("")
        self._full = ""
        self._short: tuple = ()

    def set_full_text(self, text: str, *shorter: str) -> None:
        """text, and shorter forms to use (in order) before cutting with '...'."""
        self._full = str(text)
        self._short = tuple(str(t) for t in shorter if t)
        self._elide()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, ev) -> None:                             # noqa: N802
        super().resizeEvent(ev)
        self._elide()

    def _room(self) -> int:
        """4.4: the width the words really have (the style's padding and border
        taken off - 16 px was assumed before, which cut the first letter off)."""
        from PySide6.QtWidgets import QStyle, QStyleOptionButton
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        r = self.style().subElementRect(QStyle.SE_PushButtonContents, opt, self)
        w = r.width() if r.isValid() and 0 < r.width() < self.width() else self.width() - 16
        return max(24, w - (24 if self.menu() is not None else 2))

    def _elide(self) -> None:
        room = self._room()
        fm = self.fontMetrics()
        txt = next((t for t in (self._full,) + self._short if fm.horizontalAdvance(t) <= room),
                   None)
        if txt is None:
            txt = fm.elidedText((self._short or (self._full,))[-1], Qt.ElideRight, room)
        if txt != self.text():
            self.setText(txt)


def _progress_gate(strip, per_s: float = 10.0):
    """4.1: a job's progress reaches the bar (strip: W.ProgressStrip) at most per_s
    times a second - some jobs report every frame or sheet step, up to ~200 a second.
    The end (fraction >= 1) goes through at once; the latest report held back is shown
    when its turn comes, unless something else (reset, the next job) wrote since."""
    gap = 1.0 / per_s
    st = {"t": -1e9, "pending": None, "seen": None}

    def seen():
        return strip.msg.text(), strip.bar.value(), strip.bar.maximum()

    def show(a, k) -> None:
        st["t"], st["pending"] = time.monotonic(), None
        strip.update(*a, **k)
        st["seen"] = seen()

    def flush() -> None:
        p, st["pending"] = st["pending"], None
        if p is not None and seen() == st["seen"]:
            show(*p)

    def update(*a, **k) -> None:
        f = a[0] if a else k.get("fraction")
        wait = st["t"] + gap - time.monotonic()
        if wait <= 0 or (f is not None and float(f) >= 1.0):
            show(a, k)
            return
        if st["pending"] is None:
            QTimer.singleShot(int(wait * 1000) + 1, strip, flush)
        st["pending"] = (a, k)
    return update


def _has_outline(r) -> bool:
    o = getattr(r, "outline", None)
    return o is not None and bool(np.any(o))


class ClickWindow(QMainWindow):
    _copyDone = Signal(str)                 # 1.2.2: the second copy finished (text)
    _queueChanged = Signal()                # 4.1: queue_changed, on the UI thread

    def __init__(self, src: ImageSource, exp: Experiment, s: Settings) -> None:
        super().__init__()
        self.src, self.exp, self.settings = src, exp, s
        from .. import users
        self.setWindowTitle(f"{APP_NAME} {__version__}  -  {Path(exp.nd2_path).name}"
                            + (f"  ({users.current()})" if users.current() else ""))
        # 1.1: opens maximized (a size set by the caller - resize() - wins); the size it
        # gets back to is the old one, at most the screen
        scr = QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr is not None else None
        QMainWindow.resize(self, min(1600, avail.width()) if avail else 1600,
                           min(960, avail.height()) if avail else 960)
        self.setWindowState(self.windowState() | Qt.WindowMaximized)
        # 1.1 hand-over to the app (app.py): "close me and open this movie (and run)"
        self.next_request: Optional[dict] = None
        self._since_save = False                     # changed since the last SAVE / export
        self._last_loaded: Optional[str] = None      # the ROI file the last load put in
        self._closed = False                         # movie_closed sent
        self.cells: List[Dict[str, Roi]] = []        # [cell][compartment] -> ROI
        self.excl: Dict[str, set] = {c: set() for c in COMPS}
        self.background: Optional[Roi] = None
        self._bg_auto = False                        # V3.0: you place it (batch: automatic)
        self._bg_kind = "click"                      # "auto" | "click" | "hand" (V2.5)
        # V2.5 tracker boundary lines: {cell index: [line, ...]}, a line = [(x, y), ...]
        self.boundaries: Dict[int, List[List[tuple]]] = {}
        self._bound_on = False                       # 'Tracker boundary' is on
        self._bound_k: Optional[int] = None          # ... the cell whose lines are drawn
        self._auto_batch: Optional[dict] = None      # V2.5 AUTO-DETECT slider state
        self._auto_applying = False
        self._last_key: Optional[str] = None         # content key of the last session saved
        self.t0: Optional[int] = None                # the timepoint ROIs are drawn on
        self.track: Optional[dict] = None
        self.qc: Dict[str, list] = {}
        # v2.3 tracking rules, one per followed compartment, in order (the first one
        # leads: cells move with it). follow is derived from it: every followed
        # compartment measures every channel.
        self.rules: Dict[str, TrackRule] = {}
        self.follow: Dict[str, List[int]] = {}       # compartment -> measured channels (all)
        self._norm = None                            # (timepoint, rules.GuideNorm) cache
        self._guides: Dict[tuple, np.ndarray] = {}   # (t, guide key) -> guide plane (WITH)
        self._and_view: Dict[tuple, tuple] = {}      # AND rules: seed ROI -> kept-pixel copy
        self._gate_why: Dict[str, Dict[int, str]] = {c: {} for c in COMPS}   # IF exclusions
        self._quiet_rules = False                    # rebuilding rows (start-up / loading)
        self.comp = "nucleus"
        self.view_comp = "nucleus"
        self.tool: Optional[str] = None
        self.selected: Optional[int] = None
        self._link_from = None                       # (cell, compartment) being moved
        self._undo_stack: list = []
        self._runner: Optional[JobRunner] = None
        self.go_back = False
        self.cur_t = 0
        self._waiting: Optional[int] = None
        self._was_tracked = False
        self._stale_rules = False                    # tracking cleared by a rule change
        self._restoring_settings = False             # spin boxes set from a file
        self._exported: Optional[str] = None
        self._graph_formats: List[str] = ["prism", "png"]   # 'Save this graph...' choices
        self._graph_folder: Optional[str] = None
        # v2.3 session memory: this window's session file (written only once there is
        # something to keep), the .nd2 fingerprint (cached), autosave bookkeeping
        self.session_id = history.new_session_id()
        self._fingerprint: Optional[dict] = None
        self._session_file: Optional[Path] = None    # set by the first autosave
        self._based_on: Optional[str] = None          # the earlier run loaded, if any
        self._dirty = False                           # changed since the last autosave
        self._restoring = False                       # loading a file: not a change of yours
        self._offered = False                         # earlier runs offered (once)
        self._bg_tried = True                         # V3.0: no automatic background
        self._rules_seen = False                      # V3.0: step 1 looked at (step bar)
        self._save_log: List[dict] = []               # autosave timings (pack / write ms)
        self._writer = _SessionWriter(self)
        self._writer.done.connect(self._on_session_saved)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(AUTOSAVE_MS)
        self._save_timer.timeout.connect(self._autosave)
        # 4.0: background tasks of this window (export, TIFFs ...) - Next never waits
        TK.qt_bridge()
        self._bg_tasks: set = set()
        self.export_in_background = True              # Batch analysis: False (it waits)
        # 4.0 background first: the proposed places (bgpropose.Candidate), the one used
        self._bg_cands: list = []
        self._bg_cands_t: Optional[int] = None
        self._bg_job: Optional[JobRunner] = None
        self._bg_label = ""                           # 'BG 2' / 'your own region' ...
        self._bg_changing = False                     # 'Change' pressed: the picker is open
        self._bg_drawing = False                      # 'Draw my own' lasso is on
        self._bg_boxing = False                       # 4.3: 'Draw a box' (two corners) is on
        self._bg_pending = None                       # 4.3: (Roi, kind, label) chosen while busy
        self._badge_main_graph: Optional[str] = None  # the channel the graph shows
        self._graph_widget: Optional[QWidget] = None  # part 'graphs' (set_graph_widget)
        self._comp_prev = "nucleus"
        # 4.0 (part trackx): per-cell rules / settings chosen in the ROI troubleshooter
        # {(comp, cell): {...}}, the snapshot the tracking was made with, and the
        # earlier tracking kept while it is brought up to date (retrack.update)
        self.overrides: dict = {}
        self._track_snap: Optional[dict] = None
        self._pending_snap: Optional[dict] = None
        self._prev_track: Optional[dict] = None
        self._prev_snap: Optional[dict] = None
        self._retrack_runner: Optional[JobRunner] = None
        self.auto_retrack = True                      # re-track what changed by itself
        self._retrack_timer = QTimer(self)
        self._retrack_timer.setSingleShot(True)
        self._retrack_timer.setInterval(800)
        self._retrack_timer.timeout.connect(self._auto_retrack)
        # 4.0: a movie from the lab folder is read from its local copy: keep it there
        self._local_movie = str(getattr(src, "path", "") or "")
        try:
            from .. import transfers
            transfers.pin(self._local_movie)
        except Exception:                                          # noqa: BLE001
            pass
        frame_bytes = exp.n_channels * exp.height * exp.width * 2
        # V2.9: a half-size display copy for big frames (made by the readers)
        side = min(int(getattr(exp, "height", 0) or 0), int(getattr(exp, "width", 0) or 0))
        # 4.3: sized from this computer's free memory, the movie preloaded in the
        # background (gui/framecache.PreloadStore; a bar under the time slider)
        from .framecache import PreloadStore
        self.store = PreloadStore(src, exp.n_timepoints, frame_bytes,
                                  preview_f=2 if side >= 1600 else 1)
        self.store.ready.connect(self._frame_ready)
        self.store.progress.connect(self._preload_progress)
        from .. import measure                     # 4.1: the low-vs-background flag
        measure.set_min_snr(getattr(self.settings, "ratio_min_snr", 5.0))
        measure.set_low_bg(getattr(self.settings, "low_bg_multiple", 1.5))
        first = getattr(src, "_pd4_first", None)            # V2.9: read by the start window
        if first is not None:
            self.store.seed(*first)
            src._pd4_first = None
        self._play = QTimer(self)
        self._play.timeout.connect(self._play_tick)
        self._rows: List[dict] = []
        # 4.4: the first-time guide (gui/guidecard.py): on for this movie or not (set
        # when the window is first shown), the pages where 'Got it' was pressed
        self._guide_card = None
        self._guide_on = False
        self._guide_counted = False
        self._guide_done: set = set()
        self._guide_where = ""
        self._guide_timer = QTimer(self)
        self._guide_timer.setSingleShot(True)
        self._guide_timer.setInterval(40)
        self._guide_timer.timeout.connect(self._place_guide)
        self._text_timer = QTimer(self)
        self._text_timer.setSingleShot(True)
        self._text_timer.setInterval(60)
        self._text_timer.timeout.connect(self._text_size_changed)
        self._build_ui()
        self._set_rules(self._start_rules(), quiet=True)
        self._show_frame(autorange=True)
        self._set_tool(None)
        self.set_status(f"Opened {Path(exp.nd2_path).name}: {exp.n_timepoints} timepoints, "
                        f"{exp.n_channels} channels ({', '.join(exp.channels)}), "
                        f"{exp.width} x {exp.height} px. First pick the background: browse "
                        f"the green squares on the image, then press +.")
        self.store.prefetch(0, ahead=6, behind=0)
        self._show_page(P_DRAW)
        QTimer.singleShot(0, self._sync_bg_ui)       # 4.0: propose background places
        # 4.0: the tracker's worker processes start now, in the background, so the
        # first TRACK & MEASURE does not wait for them
        try:
            from .. import manual as _MN
            threading.Thread(target=_MN.warm_up_workers, name="peterpiper-warm-up",
                             daemon=True).start()
        except Exception:                                          # noqa: BLE001
            pass
        # V3.0: no automatic background region - it often sat on real cells; you
        # place it (batch analysis, with nobody to click, still places it itself)
        if getattr(exp, "export_tiffs", False):
            QTimer.singleShot(600, self._export_tiffs)
        # 1.1: the queue line follows changes made elsewhere; other parts follow us
        # 4.1: through a signal - an export finishing in its own thread marks the queue,
        # and widgets may only be changed on the UI thread
        self._queueChanged.connect(self._update_queue)
        try:
            from .. import events
            events.on("queue_changed", self._queue_changed_any_thread)
        except Exception:                                          # noqa: BLE001
            pass
        self._emit("main_window_ready", window=self)
        self._emit("movie_opened", nd2=str(exp.nd2_path), window=self)
        self._refresh_smart()                        # its status can change per movie

    def resize(self, *a) -> None:                                  # noqa: D401
        """An explicit size (a caller, the tests) replaces the maximized start."""
        self.setWindowState(self.windowState() & ~Qt.WindowMaximized)
        super().resize(*a)
        self._asked_w = self.width()

    def _narrow_side(self) -> None:
        """Pages 3 / 4: the middle panel as narrow as its contents allow."""
        sp = self._splitter
        sizes = sp.sizes()
        if len(sizes) == 2 and sum(sizes) > 0:
            side = max(self._side_scroll.minimumWidth(),
                       self._side_scroll.widget().minimumSizeHint().width() + 16)
            if self._page == P_DRAW:
                side = max(side, min(440, sum(sizes) // 3))
            sp.setSizes([sum(sizes) - side, side])

    def _keep_width(self) -> None:
        """4.0: switching pages may grow the window for a moment (a panel wider while
        it is rebuilt); back to the size asked for when everything fits in it."""
        want = getattr(self, "_asked_w", None)
        if want and not self.isMaximized() and self.width() > want:
            QMainWindow.resize(self, max(want, self.minimumSizeHint().width()), self.height())

    # ================================================================== UI
    def _build_ui(self) -> None:
        splitter = QSplitter(Qt.Horizontal)
        self.setCentralWidget(splitter)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(4, 4, 4, 4)
        ll.setSpacing(4)
        self.view = ImageView()
        self.view.point_clicked.connect(self._on_point)
        self.view.polygon_done.connect(self._on_polygon)
        self.view.stroke_done.connect(self._on_stroke)
        self.view.lasso_done.connect(self._on_lasso)
        self.view.polyline_done.connect(self._on_boundary_line)
        # 4.0: the proposed background places on the image ('+' / a click inside one)
        self.view.bg_plus_clicked.connect(self._bg_plus)
        self.view.rect_done.connect(self._on_bg_rect)              # 4.3: 'Draw a box'
        self.view.bg_region_clicked.connect(self._bg_region_clicked)
        self.view.set_roi_info(self._roi_info)          # hover: the ROI's exact numbers
        self._extend_k: Optional[int] = None          # Add to cell: the cell being added to
        self._merge_k: Optional[int] = None           # 1.2 Merge: the first cell clicked
        self.view.context_requested.connect(self._on_context)
        self.view.escape_pressed.connect(self._on_escape)
        self.view.wheel_steps.connect(self._on_wheel)
        self._live_roi = None
        self.view.status.connect(self.set_status)
        ll.addWidget(self.view, 1)

        nav = QWidget()
        nl = QHBoxLayout(nav)
        nl.setContentsMargins(2, 0, 2, 0)
        nl.setSpacing(4)
        b = W.button("◀", lambda: self._step(-1))
        tip(b, "The previous timepoint.", "Previous timepoint")
        nl.addWidget(b)
        self.btn_play = QPushButton("▶  Play")
        self.btn_play.setCheckable(True)
        tip(self.btn_play, "Play through time to watch the cells (and their ROIs) move "
                           "(space bar).", "Play / Pause")
        self.btn_play.toggled.connect(self._play_toggled)
        nl.addWidget(self.btn_play)
        b = W.button("▶|", lambda: self._step(1))
        tip(b, "The next timepoint.", "Next timepoint")
        nl.addWidget(b)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(1, max(1, self.exp.n_timepoints))
        self.slider.setEnabled(self.exp.n_timepoints > 1)
        self.slider.valueChanged.connect(self._on_slider)
        tip(self.slider, "Drag to move through the movie. Every ROI's 'N x background' "
                         "follows the timepoint shown.", "Timepoint")
        self.slider.setMinimumWidth(90)             # 1.1: never squeezed away
        nl.addWidget(self.slider, 1)
        self.lbl_t = QLabel("")
        self.lbl_t.setMinimumWidth(110)
        tip(self.lbl_t, "Timepoint shown / all timepoints (time from the baseline).",
            "Timepoint")
        self.lbl_t.setAlignment(Qt.AlignCenter)
        nl.addWidget(self.lbl_t)
        self.cmb_fps = QComboBox()
        for f in (2, 4, 8, 15, 25):
            self.cmb_fps.addItem(f"{f} per s", f)
        i = self.cmb_fps.findData(int(self.settings.play_fps or 8))
        self.cmb_fps.setCurrentIndex(i if i >= 0 else 2)
        tip(self.cmb_fps, "Play speed (timepoints per second).", "Play speed")
        self.cmb_fps.currentIndexChanged.connect(self._fps_changed)
        nl.addWidget(self.cmb_fps)
        ll.addWidget(nav)
        # 4.3: how much of the movie is preloaded into memory (a thin bar under the slider)
        from PySide6.QtWidgets import QProgressBar
        self.bar_preload = QProgressBar()
        self.bar_preload.setObjectName("preloadBar")
        self.bar_preload.setRange(0, max(1, self.exp.n_timepoints))
        self.bar_preload.setValue(0)
        self.bar_preload.setTextVisible(True)
        self.bar_preload.setAlignment(Qt.AlignCenter)
        self.bar_preload.setFormat("Preloading the movie ...")
        self.bar_preload.setProperty("small", True)   # 4.4: the theme's small text size
        # 4.3: 'Smaller previews' - only shown when the movie does not fit in memory at
        # full size: a smaller copy of every timepoint for the DISPLAY (never measured)
        self.btn_small = QPushButton("Smaller previews")
        self.btn_small.setObjectName("smallPreviews")
        self.btn_small.setCheckable(True)
        self.btn_small.setProperty("small", True)
        self.btn_small.setCursor(Qt.PointingHandCursor)
        self.btn_small.setVisible(False)
        self.btn_small.toggled.connect(self._small_toggled)
        prow = QWidget()
        pl = QHBoxLayout(prow)
        pl.setContentsMargins(0, 0, 2, 0)
        pl.setSpacing(4)
        pl.addWidget(self.bar_preload, 1)
        pl.addWidget(self.btn_small)
        self._style_preload_bar()
        ll.addWidget(prow)
        self._sync_small_button(first=True)
        self._preload_progress(self.store.cached(), self.store.wanted(), self.exp.n_timepoints)

        disp = QWidget()
        dl = QHBoxLayout(disp)
        dl.setContentsMargins(2, 0, 2, 0)
        self.cmb_view = QComboBox()                  # (4.0: no 'Show' label - narrower)
        tip(self.cmb_view, "What the image shows: one channel, two channels overlaid, or (for "
                           "a rule with helper channels) the tracking image - the combined "
                           "image the ROIs are drawn and followed on.", "Show")
        self._overlay_pairs = []
        for i in range(self.exp.n_channels):
            for j in range(i + 1, self.exp.n_channels):
                self._overlay_pairs.append((i, j))
        self._view_items: List[tuple] = []         # ("ch", i) / ("overlay", i, j) / ("guide", comp)
        self._fill_view_items()
        self.cmb_view.currentIndexChanged.connect(self._view_changed)
        self.cmb_view.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_view.setMinimumContentsLength(8)       # 4.0: never widens the window
        dl.addWidget(self.cmb_view, 1)
        b = W.button("Fit", self.view.fit)
        tip(b, "Show the whole image again (after zooming in).", "Fit to window")
        dl.addWidget(b)
        self.chk_outlines = QCheckBox("Outlines")
        self.chk_outlines.setChecked(True)
        tip(self.chk_outlines, "Show / hide every ROI outline (to look at the cells).",
            "Outlines")
        self.chk_outlines.toggled.connect(self.view.set_show_outlines)
        dl.addWidget(self.chk_outlines)
        self.chk_numbers = QCheckBox("Numbers")
        self.chk_numbers.setChecked(True)
        tip(self.chk_numbers, "Show / hide the cell numbers on the image.", "Cell numbers")
        self.chk_numbers.toggled.connect(self.view.set_show_numbers)
        dl.addWidget(self.chk_numbers)
        dl.addSpacing(6)
        # 4.0: N x background on every ROI - a small menu: all / main / numbers only /
        # off, and 'Colour outlines by level' (the state lives in cmb_badges, not shown)
        from PySide6.QtGui import QActionGroup
        from PySide6.QtWidgets import QToolButton
        self.cmb_badges = QComboBox(self)
        self.cmb_badges.hide()
        for key, words in BADGE_MODES:
            self.cmb_badges.addItem(words, key)
        cur = str(getattr(self.settings, "ui_badges", "all") or "all")
        self.cmb_badges.setCurrentIndex(max(0, self.cmb_badges.findData(cur)))
        self.cmb_badges.currentIndexChanged.connect(self._badges_mode_changed)
        self.btn_badges = QToolButton()
        self.btn_badges.setText("× bg")
        self.btn_badges.setPopupMode(QToolButton.InstantPopup)
        tip(self.btn_badges, BM.BADGE_TIP + " Choose: every channel, the main channel (the "
                                            "one shown in the image or the graph), the "
                                            "numbers only, or off; and whether each outline "
                                            "is tinted by its level.", "N x background",
            BM.BADGE_PIC)
        bm = QMenu(self.btn_badges)
        grp = QActionGroup(bm)
        self._badge_acts = {}
        for key, words in BADGE_MODES:
            a = bm.addAction(words)
            a.setCheckable(True)
            a.setChecked(key == self._badge_mode())
            grp.addAction(a)
            a.triggered.connect(lambda _c=False, k=key: self.cmb_badges.setCurrentIndex(
                self.cmb_badges.findData(k)))
            self._badge_acts[key] = a
        bm.addSeparator()
        self.act_tint = bm.addAction("Colour outlines by level")
        self.act_tint.setCheckable(True)
        self.act_tint.setChecked(bool(getattr(self.settings, "ui_badge_tint", True)))
        self.act_tint.toggled.connect(self._badges_mode_changed)
        self.btn_badges.setMenu(bm)
        dl.addWidget(self.btn_badges)
        dl.addStretch(1)
        ll.addWidget(disp)
        # the progress bar with Stop beside it - 4.0: only while a job runs (and a few
        # seconds after, with its 'done' note)
        prow = QWidget()
        self._prow = prow
        pl = QHBoxLayout(prow)
        pl.setContentsMargins(2, 0, 2, 0)
        pl.setSpacing(6)
        self.progress = W.ProgressStrip()
        pl.addWidget(self.progress, 1)
        self.btn_stop = W.button("Stop", self._cancel)
        tip(self.btn_stop, "Stop the job that is running (tracking, auto-detect ...). "
                           "Exports and copies run in the background: see the task list "
                           "at the bottom right.", "Stop")
        self.btn_stop.setEnabled(False)
        pl.addWidget(self.btn_stop, 0, Qt.AlignTop)
        ll.addWidget(prow)
        prow.hide()                                   # 4.0: shown only while a job runs
        self._prow_timer = QTimer(self)
        self._prow_timer.setSingleShot(True)
        self._prow_timer.setInterval(4000)
        self._prow_timer.timeout.connect(self._progress_idle)
        # 4.4: what just happened is line 2 of the message area under the page buttons
        # (self.lbl_status, made with the page header in _build_toolbar)
        splitter.addWidget(left)
        self._splitter = splitter

        # the side panel shows ONE page at a time (the page header switches pages) - it
        # fits the screen at 1366 x 768. The scroll area stays only as a safety net for
        # very large text (Ctrl +).
        scroll = QScrollArea()
        self._side_scroll = scroll
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(360)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)   # never hide anything
        panel = QWidget()
        self.side = QVBoxLayout(panel)
        self.side.setContentsMargins(6, 4, 6, 6)
        self.side.setSpacing(5)
        scroll.setWidget(panel)
        from PySide6.QtWidgets import QSizePolicy
        # never squeezed shorter than its contents (that cut off the last line of
        # some boxes)
        panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self._build_toolbar()
        self._build_side()
        # 4.4: three text sizes - the quiet notes of the side panel use the small one
        for lab in panel.findChildren(QLabel):
            if lab.property("muted") and lab.property("role") in (None, ""):
                lab.setProperty("small", True)
        scroll.viewport().installEventFilter(self)
        self.view.installEventFilter(self)
        splitter.addWidget(scroll)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([1060, 470])
        self._build_statusbar()
        self._scaler = W.FontScaler(self, lambda: self.settings.ui_font_pt, (1600, 960),
                                    smallest=TEXT_SMALLEST)
        self._build_menu()
        # the live graph: its look is Settings.graph_style (the PNG export draws the
        # same); changing it is remembered and saved with the session
        self.traces = TracePanel(self.exp,
                                 style=dict(getattr(self.settings, "graph_style", None) or {}))
        self.traces.cell_selected.connect(self._select)
        self.traces.include_set.connect(lambda k, on: self._set_include(self.view_comp, k, on))
        self.traces.include_all.connect(self._include_all)
        # 4.5: the list's order is remembered; 'Exclude all cells below this' is one step
        self.traces.set_sort(getattr(self.settings, "ui_cell_sort", "") or "xbg")
        self.traces.sort_changed.connect(self._cell_sort_changed)
        self.traces.include_many.connect(self._include_many)
        self.traces.time_clicked.connect(lambda t: self.slider.setValue(int(t) + 1))
        self.traces.style_changed.connect(self._graph_style_changed)
        self.traces.export_requested.connect(self._export_graph)
        # 4.0: Undo and the baseline live beside the cell list
        self.traces.undo_requested.connect(self._undo)
        self.traces.baseline_changed.connect(self._traces_baseline)
        self.traces.cmb_what.currentTextChanged.connect(self._graph_quantity_changed)
        self.traces.set_undo_enabled(False)
        self._export_context()
        from PySide6.QtWidgets import QStackedWidget
        self._dock_stack = QStackedWidget()          # 4.0: traces (page 3) / graphs (page 4)
        self._dock_stack.addWidget(self.traces)
        self._dock = QDockWidget("Traces", self)
        self._dock.setObjectName("traces")
        self._dock.setWidget(self._dock_stack)
        self._dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        self.addDockWidget(Qt.RightDockWidgetArea, self._dock)
        self.resizeDocks([self._dock], [int(self.width() * 0.33)], Qt.Horizontal)
        # nothing to show before TRACK & MEASURE - the image gets the room until then
        # (View > Traces panel shows it at any time)
        self._dock.hide()
        self._act_traces = self._dock.toggleViewAction()
        self._act_traces.setText("Traces panel")
        self._act_traces.setToolTip("Show / hide the traces panel (include / exclude cells, "
                                    "the live graph).")
        self._view_menu.insertAction(self._view_sep, self._act_traces)
        # 4.0 (part graphs): the graph builder - the right panel on page 4
        self.graphs = None
        try:
            import pyqtgraph as pg
            from .graphbuilder import GraphBuilder
            keep = {k: pg.getConfigOption(k) for k in ("background", "foreground")}
            try:
                self.graphs = GraphBuilder(self)
            finally:
                for k, v in keep.items():              # (it sets white plots for itself)
                    pg.setConfigOption(k, v)
            self.graphs.set_line_options([])           # 4.2: one movie - no 'One line per'
            self.graphs.cell_clicked.connect(lambda _key, k: self._select(int(k)))
            self.graphs.set_drift_window(int(self.settings.drift_from),
                                         int(self.settings.drift_to))
            self.set_graph_widget(self.graphs, "Graphs")
        except Exception as exc:                                   # noqa: BLE001
            self.graphs = None
            self.set_status(f"The graph builder could not start ({error_text(exc)}).")

    def _sync_graphs(self) -> None:
        """4.0: the graph builder follows this run (after tracking, include / exclude,
        the baseline, loading) - cheap; its graph (spec) is kept."""
        g = getattr(self, "graphs", None)
        if g is None:
            return
        if self._page != P_GRAPHS:                    # drawn when its page is shown
            self._graphs_dirty = True
            return
        self._graphs_dirty = False
        try:
            if self.track is None:
                g.set_runs([])
                return
            from ..graphbuilder import RunData
            g.set_runs([RunData.from_track(self.track, self.exp, self.excl,
                                           int(self.q_base.value()), cells=self.cells,
                                           key=str(self.exp.nd2_path))])
        except Exception as exc:                                   # noqa: BLE001
            self.set_status(f"The graph builder could not show this run ({error_text(exc)}).")

    def _show_traces(self) -> None:
        """The right panel appears (after tracking), a third of the window wide."""
        if not self._dock.isVisible() and not self._dock.isFloating():
            self._dock.show()
            self.resizeDocks([self._dock], [int(self.width() * 0.31)], Qt.Horizontal)
        else:
            self._dock.show()

    def set_graph_widget(self, widget: QWidget, title: str = "Graphs") -> None:
        """4.0 (part 'graphs'): the graph builder - shown in the right panel on page 4
        (Graphs & export) instead of the traces."""
        self._graph_widget = widget
        self._graph_title = str(title or "Graphs")
        if self._dock_stack.indexOf(widget) < 0:
            self._dock_stack.addWidget(widget)
        self.graphs_note.setText("Build any graph in the panel on the right: type it like a "
                                 "sentence ('F/F0 GFP vs time', 'R/R0 Cy5/GFP binned by "
                                 "summed DAPI at T=0') or pick Y, X and Z there.")
        if self._page == P_GRAPHS:
            self._dock_for_page(P_GRAPHS)

    def _dock_for_page(self, k: int) -> None:
        """Page 3: the traces (check cells); page 4: the graph builder (until it is
        there: the traces in their 'As exported' view); page 2: hidden (the image gets
        the room)."""
        from PySide6.QtWidgets import QSizePolicy
        cur = self._graph_widget if (k == P_GRAPHS and self._graph_widget is not None) \
            else self.traces
        for i in range(self._dock_stack.count()):  # only the panel shown sets the width
            wd = self._dock_stack.widget(i)
            pol = QSizePolicy.Preferred if wd is cur else QSizePolicy.Ignored
            if wd.sizePolicy().horizontalPolicy() != pol:
                wd.setSizePolicy(pol, pol)
        if cur is not self.traces:
            self._dock_stack.setCurrentWidget(self._graph_widget)
            self._dock.setWindowTitle(getattr(self, "_graph_title", "Graphs"))
        else:
            self._dock_stack.setCurrentWidget(self.traces)
            self._dock.setWindowTitle("Traces" if k != P_GRAPHS else "Graph (as exported)")
            if k == P_GRAPHS and hasattr(self.traces, "set_view"):
                try:
                    from .traces import VIEW_EXPORTED
                    self.traces.set_view(VIEW_EXPORTED)
                except Exception:                                  # noqa: BLE001
                    pass
            elif k == P_TRACK and hasattr(self.traces, "set_view"):
                try:
                    from .traces import VIEW_CHECK
                    self.traces.set_view(VIEW_CHECK)
                except Exception:                                  # noqa: BLE001
                    pass
        if k == P_DRAW:
            self._dock.hide()
        elif self.track is not None or self._busy_now():
            self._show_traces()
            if not self._dock.isFloating():       # 4.0: the graph builder gets the room
                share = 0.46 if k == P_GRAPHS else 0.33
                QTimer.singleShot(0, lambda s=share: self.resizeDocks(
                    [self._dock], [int(self.width() * s)], Qt.Horizontal))

    # ------------------------------------------------------- 4.0 page header
    def _build_toolbar(self) -> None:
        """One row over everything: the page header (Back, 1 Start > 2 Draw > 3 Track &
        check > 4 Graphs & export, Next, and what to do now), the results folder,
        Compare, Undo - and, for a movie in the queue, 'Movie 2 of 5' with Skip / Next
        movie."""
        from PySide6.QtWidgets import QSizePolicy, QToolBar
        from ..platforms import key_text
        tb = QToolBar("Main", self)
        tb.setObjectName("main_toolbar")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.toggleViewAction().setVisible(False)      # never hidden by a right-click
        tb.setContextMenuPolicy(Qt.PreventContextMenu)
        self.addToolBar(Qt.TopToolBarArea, tb)
        self._toolbar = tb
        self.flow = PageFlow()
        self.flow.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.flow.back.connect(self._flow_back)
        self.flow.next.connect(self._flow_next)
        self.flow.page_requested.connect(self._flow_page)
        self.btn_back = self.flow.btn_back           # (older name: back to the start window)
        self.lbl_next = self.flow.lbl_hint           # (older name: what to do now)
        # 4.4: ONE message area - line 1 what to do now (lbl_next), line 2 the last
        # result (lbl_status; set_status writes it, 'More about this' shows it whole)
        self.lbl_status = self.flow.lbl_last
        self.lbl_status.setText("Ready.")
        tb.addWidget(self.flow)
        self.btn_folder = W.button("Results folder", self._open_results_folder)
        tip(self.btn_folder, "Open this movie's results folder (exports, saved ROIs, "
                             "autosaved sessions) in Explorer / Finder.", "Results folder")
        self.btn_compare = W.button("Compare runs...", self._compare_runs)
        tip(self.btn_compare, COMPARE_TIP, "Compare / average runs")
        self.btn_undo = W.button("Undo", self._undo)
        tip(self.btn_undo, f"Take back the last change ({key_text('Ctrl+Z')}): adding, "
                           f"removing, moving or changing an ROI, including / excluding "
                           f"cells, the compartment and the background chosen.", "Undo")
        self.btn_undo.setEnabled(False)
        for b in (self.btn_folder, self.btn_compare, self.btn_undo):
            self.flow.add_tool(b)                    # 4.4: in the buttons' row (the two
            #                                          message lines run under all of it)
        # the movie queue (batchqueue.py) - shown only for a movie in the queue
        self.queue_box = QWidget()
        ql = QHBoxLayout(self.queue_box)
        ql.setContentsMargins(8, 0, 4, 0)
        ql.setSpacing(6)
        self.lbl_queue = QLabel("")
        tip(self.lbl_queue, "This movie is in your queue of movies to analyse one after "
                            "another (chosen in the start window).", "Movie queue")
        ql.addWidget(self.lbl_queue)
        self.btn_skip = W.button("Skip", lambda: self._next_movie(skip=True))
        tip(self.btn_skip, "Leave this movie for now (marked 'skipped' in the queue) and open "
                           "the next one. Your work here is saved automatically. Exports and "
                           "copies still running carry on in the background.", "Skip")
        ql.addWidget(self.btn_skip)
        self.btn_next = W.button("Next movie  ▸", lambda: self._next_movie(skip=False),
                                 strong=True)
        tip(self.btn_next, "Open the next movie of the queue (asks to SAVE first if you "
                           "changed something since the last SAVE). Exports and copies still "
                           "running carry on in the background - this never waits for them.",
            "Next movie")
        ql.addWidget(self.btn_next)
        qhold = QWidget()                            # (4.4: level with the buttons' row)
        qh = QVBoxLayout(qhold)
        qh.setContentsMargins(0, 4, 0, 0)
        qh.addWidget(self.queue_box)
        qh.addStretch(1)
        self._queue_act = tb.addWidget(qhold)
        self._update_queue()

    def _build_statusbar(self) -> None:
        """4.0: the autosave note and the background tasks, at the right. 4.4: no
        messages here any more - they are in the message area under the page buttons."""
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        # (a lower bar now that it holds no message: the pages get the height)
        sb.setStyleSheet("QStatusBar QToolButton, QStatusBar QPushButton "
                         "{ padding: 2px 12px; min-height: 16px; }")
        self.lbl_saved = QLabel("")                   # 'Autosaved 16:25' (short)
        self.lbl_saved.setProperty("muted", True)
        self.lbl_saved.setProperty("small", True)
        self.lbl_saved.setToolTip(self._saved_text() + chr(10) +
                                  str(history.session_dir(self.exp.out_dir)))
        sb.addPermanentWidget(self.lbl_saved)
        from .taskstatus import TaskStatusButton
        self.task_status = TaskStatusButton(self)
        sb.addPermanentWidget(self.task_status)

    # ------------------------------------------------------- 4.0 the pages
    def _new_page(self, k: int) -> QVBoxLayout:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self._pages[k] = w
        self.side.addWidget(w)
        w.installEventFilter(self)                    # 4.4: the guide card's free place
        return lay

    @staticmethod
    def _fold_box(title: str, folded: bool = True):
        """A box that folds to its title ('advanced' settings): (box, form)."""
        box, form = W.group(title)
        W.make_foldable(box)
        box._body.layout().setVerticalSpacing(3)
        W.set_folded(box, folded)
        return box, form

    def _build_side(self) -> None:
        from PySide6.QtWidgets import QLineEdit, QSizePolicy, QSpinBox, QToolButton
        from ..platforms import key_text
        self._pages: Dict[int, QWidget] = {}
        self._page = P_DRAW

        # =========================================================== page 2: Draw
        lay = self._new_page(P_DRAW)
        # ---- 4.4: 'Do it like ...' (a kind of movie you taught - used ONLY when you
        # pick it) and the quick mode (one click per question)
        self._taught: Optional[dict] = None           # the kind picked (name, detector ...)
        self._like_prev: Optional[tuple] = None       # (settings, taught) before the pick
        self._outline_steps: Optional[int] = None     # 'Resize all' notches after AUTO-DETECT
        self._outline_sessions = 0
        self.like_row = QWidget()
        kl = QHBoxLayout(self.like_row)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(6)
        self.btn_like = QToolButton()
        self.btn_like.setText("Do it like ...")
        self.btn_like.setPopupMode(QToolButton.InstantPopup)
        self.btn_like.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.btn_like.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.btn_like.setMinimumWidth(60)
        tip(self.btn_like, "The kinds of movie you taught PeterPiper (Track & check page: "
                           "'Teach PeterPiper this kind of movie'). Pick one and this movie is "
                           "set up the same way: what is followed, how cells are picked, the "
                           "checks, baseline and graph look. Nothing is ever set by itself - "
                           "only when you pick one here; Undo puts your settings back.",
            "Do it like ...")
        self.like_menu = QMenu(self.btn_like)
        self.like_menu.setToolTipsVisible(True)
        self.like_menu.aboutToShow.connect(self._fill_like_menu)
        self.btn_like.setMenu(self.like_menu)
        kl.addWidget(self.btn_like, 1)
        self.btn_quick = W.button("Quick mode: just pick", self._quick_mode)
        self.btn_quick.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.btn_quick.setMinimumWidth(60)
        tip(self.btn_quick, "The whole movie in a few clicks: PeterPiper shows two or three "
                            "pictures at a time and you click the best one - where the "
                            "background is, which outline fits, keep or leave out a cell, did "
                            "it follow the cell. Every click does exactly what the buttons on "
                            "these pages do; 'Stop here' keeps what was done.", "Quick mode")
        kl.addWidget(self.btn_quick, 1)
        lay.addWidget(self.like_row)
        self.like_line = QWidget()
        kl = QHBoxLayout(self.like_line)
        kl.setContentsMargins(2, 0, 0, 0)
        kl.setSpacing(6)
        self.lbl_like = W.ElidedLabel("", Qt.ElideRight)
        self.lbl_like.setProperty("muted", True)
        kl.addWidget(self.lbl_like, 1)
        self.btn_like_undo = W.button("Undo", self._like_undo)
        tip(self.btn_like_undo, "Put back the settings and rules you had before you picked "
                                "'Do it like ...'.", "Undo 'Do it like ...'")
        kl.addWidget(self.btn_like_undo)
        self.like_line.hide()
        lay.addWidget(self.like_line)
        # ---- a) the background, FIRST
        self.bg_line = QWidget()
        bl = QHBoxLayout(self.bg_line)
        bl.setContentsMargins(2, 0, 0, 0)
        bl.setSpacing(6)
        self.lbl_bg = QLabel("")
        self.lbl_bg.setProperty("role", "ok")
        self.lbl_bg.setStyleSheet("font-weight: 700;")
        bl.addWidget(self.lbl_bg, 1)
        self.btn_bg_change = QPushButton("Change")
        self.btn_bg_change.clicked.connect(self._bg_change_clicked)
        tip(self.btn_bg_change, "Choose another background region (the proposed places "
                                "again, or draw your own). The cells' 'N x background' and, "
                                "after tracking, every number follow the new region.",
            "Change the background", "view_bg_why")
        bl.addWidget(self.btn_bg_change)
        lay.addWidget(self.bg_line)
        self.picker = BgPicker()
        self.picker.candidate_changed.connect(self._bg_browse)
        self.picker.accepted.connect(self._accept_background)
        self.picker.draw_own.connect(self._bg_draw_box)           # 4.3: a rectangle
        self.picker.draw_lasso.connect(self._bg_draw_own)         # ... or by hand
        self.picker.show_all_changed.connect(lambda on: self.view.set_bg_show_all(on))
        lay.addWidget(self.picker)

        # ---- b) the cells (waiting for the background)
        self.lbl_cells_gate = W.wrapped_label("Pick the background first (above) - then draw "
                                              "or auto-detect the cells.", muted=True)
        lay.addWidget(self.lbl_cells_gate)
        box, form = W.group("Cells")
        self.cells_box = box
        self.cmb_comp = QComboBox()
        tip(self.cmb_comp, "What Add / Remove / Draw act on. Also chooses which outlines are "
                           "highlighted and which traces are shown.", "Compartment")
        self.cmb_comp.currentIndexChanged.connect(lambda _i: self._comp_changed())
        self.cmb_comp.activated.connect(self._comp_chosen)       # your choice: Undo knows
        form.addRow("Compartment", self.cmb_comp)
        self.lbl_seen = W.wrapped_label("", muted=True)
        tip(self.lbl_seen, "The image this compartment's ROIs are drawn on (Add, Auto-detect, "
                           "Draw by hand, Resize, Add to cell) and followed on while tracking - "
                           "set by its tracking rule. Every channel is still measured in every "
                           "ROI.", "Drawn and followed on")
        form.addRow(self.lbl_seen)
        # what to click (shown for the background; for cells it is the Add button's tip)
        self.lbl_hint = W.wrapped_label("", muted=True)
        form.addRow(self.lbl_hint)
        # 4.4: a calmer page - AUTO-DETECT (the main button), then Add, Remove and
        # 'More tools' (every other tool, one click away). The tools themselves, their
        # keys and the mouse wheel are what they were: only where the buttons sit.
        self.btn_auto = W.button("AUTO-DETECT", self._auto_select, AUTO_TIP, strong=True)
        self.btn_auto.setMinimumHeight(34)         # V2.9: a primary button of the theme
        self.btn_auto.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        # 1.1: an extra button (smartselect.py) beside it - where it is shown, and when,
        # is unchanged (_refresh_smart)
        self.btn_smart = _ElideButton()
        self.btn_smart.setMinimumHeight(34)
        self.btn_smart.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.btn_smart.setMinimumWidth(60)
        self.btn_smart.clicked.connect(self._smart_clicked)
        self.btn_smart.hide()
        self._smart_state: Optional[dict] = None
        self._smart_pop = None
        arow = QWidget()
        arl = QHBoxLayout(arow)
        arl.setContentsMargins(0, 0, 0, 0)
        arl.setSpacing(6)
        arl.addWidget(self.btn_auto, 1)
        arl.addWidget(self.btn_smart, 1)
        form.addRow(arow)
        tools = QWidget()
        self._tools_row = tools
        tl = QHBoxLayout(tools)                   # one row: Add, Remove, More tools
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        self._tool_btn = {}
        for i, (key, (label, _col, _txt)) in enumerate(TOOLS.items()):
            b = QPushButton(label, tools)
            b.setCheckable(True)
            tip(b, TOOL_HELP[key] + "  Click again to turn it off.", label)
            b.clicked.connect(lambda _c=False, k=key: self._tool_clicked(k))
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)   # never widens the panel
            b.setMinimumWidth(40)
            self._tool_btn[key] = b
        # each button as wide as its longer text needs (plain or bold '● ...ING')
        from PySide6.QtGui import QFontMetrics
        bold = b.font()
        bold.setWeight(bold.Weight.ExtraBold)
        fm, fb = b.fontMetrics(), QFontMetrics(bold)
        for key in MAIN_TOOLS:
            label, _col, active = TOOLS[key]
            need = max(fm.horizontalAdvance(label), fb.horizontalAdvance(active)) + 8
            tl.addWidget(self._tool_btn[key], need)
        # ... the other tools: their buttons are kept (they hold each tool's state -
        # on / off, its words and colour - for the rest of the window) but are not on
        # the page; 'More tools' lists them and shows which one is on
        for key in MORE_TOOLS:
            self._tool_btn[key].hide()
        self.btn_tools = QToolButton()
        self.btn_tools.setObjectName("moreTools")
        self.btn_tools.setText("More tools")
        self.btn_tools.setPopupMode(QToolButton.InstantPopup)
        self.btn_tools.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.btn_tools.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.btn_tools.setMinimumWidth(60)
        tip(self.btn_tools, "The other drawing tools: " + ", ".join(
            TOOLS[k][0] for k in MORE_TOOLS) + ". Pick one to turn it on (the button then "
            "says which one is on); pick it again - or press Esc - to turn it off.",
            "More tools")
        self.tools_menu = QMenu(self.btn_tools)
        self.tools_menu.setToolTipsVisible(True)
        self._tool_act = {}
        for key in MORE_TOOLS:
            a = QAction(TOOLS[key][0], self.tools_menu)
            a.setCheckable(True)
            a.setToolTip(TOOL_HELP[key] + "  Pick it again to turn it off.")
            a.triggered.connect(lambda _c=False, k=key: self._tool_clicked(k))
            self.tools_menu.addAction(a)
            self._tool_act[key] = a
        self.tools_menu.aboutToShow.connect(self._sync_tools_menu)
        self.btn_tools.setMenu(self.tools_menu)
        self.btn_tools.installEventFilter(self)       # (see eventFilter)
        longest = max((f"More tools: {TOOLS[k][0]}" for k in MORE_TOOLS), key=len)
        tl.addWidget(self.btn_tools, fb.horizontalAdvance(longest) + 30)
        form.addRow(tools)
        self.chk_resize_all = QCheckBox("Resize all cells together")
        tip(self.chk_resize_all, "Scrolling then redraws every ROI of this compartment at "
                                 "once (each from its own pixels).", "Resize all")
        self.chk_resize_all.toggled.connect(self._resize_all_toggled)
        self.chk_resize_all.hide()
        form.addRow(self.chk_resize_all)
        self.lbl_tool = W.FitLabel("")
        self.lbl_tool.setWordWrap(True)
        form.addRow(self.lbl_tool)
        # V3.0: your trained auto-detects (only those that fit this movie's channels)
        self.det_box = QWidget()
        self._det_lay = QVBoxLayout(self.det_box)
        self._det_lay.setContentsMargins(0, 0, 0, 0)
        self._det_lay.setSpacing(3)
        self.det_box.hide()
        form.addRow(self.det_box)
        self._n_detectors = None                      # trained auto-detects listed (None: not yet)
        self._detector_used = None                    # the trained auto-detect used (methods)
        self._smart = None                            # 4.5: done with smart detect (smartpick)
        # 4.5: how this analysis is made - cells added / removed by hand (kept with the
        # run; None: loaded from a run of an earlier PeterPiper, which did not record it)
        self._made = dict(hand=0, removed=0)
        self._auto_det = None
        QTimer.singleShot(0, self._fill_detectors)
        # V2.5: after AUTO-DETECT, keep only the N brightest of the cells found
        self.auto_row = QWidget()
        al = QVBoxLayout(self.auto_row)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(2)
        self.lbl_auto = W.wrapped_label("", muted=False)
        self.sl_auto = QSlider(Qt.Horizontal)
        tip(self.sl_auto, "Fewer cells: the dimmest ones found are removed first (mean "
                          "intensity inside each ROI minus the background, on the image they "
                          "were detected on, at this timepoint).", "Keep the brightest")
        self.sl_auto.valueChanged.connect(self._auto_keep)
        al.addWidget(self.lbl_auto)
        al.addWidget(self.sl_auto)
        self.auto_row.hide()
        form.addRow(self.auto_row)
        self.lbl_counts = QLabel("")             # short lines: no wrapping, always fully shown
        form.addRow(self.lbl_counts)
        W.make_foldable(box)                     # folded (and locked) until a background
        box._body.layout().setVerticalSpacing(3)
        box._body.layout().setContentsMargins(8, 0, 8, 2)     # 4.4: fits 1366 x 700
        self._cells_gated = False
        lay.addWidget(box)

        # ---- tracking rules: folded ('advanced' - the defaults are usually right)
        box, form = W.group("Tracking rules (advanced)")
        self.rules_box = box
        intro = W.wrapped_label("How each kind of ROI is found and followed. Every channel "
                                "is measured in every ROI - always.", muted=True)
        tip(intro, "How each kind of ROI is found and followed: on its main channel, helped "
                   "by any helper channels. Every channel is measured in every ROI - "
                   "always.\n\n" + self._rules_tip(), "Tracking rules")
        form.addRow(intro)
        self._rows_box = QWidget()
        self._rows_lay = QVBoxLayout(self._rows_box)
        self._rows_lay.setContentsMargins(0, 0, 0, 0)
        self._rows_lay.setSpacing(3)
        form.addRow(self._rows_box)
        self.btn_row = W.button("+  Add rule", lambda: self._add_row(self._next_free(),
                                                                     self._default_a()))
        tip(self.btn_row, "Follow one more kind of ROI (e.g. cytoplasm), with its own rule.",
            "Add rule")
        form.addRow(self.btn_row)
        self.lbl_rows = W.wrapped_label("", muted=True)
        form.addRow(self.lbl_rows)
        W.make_foldable(box)
        box._body.layout().setVerticalSpacing(3)
        box._body.layout().setContentsMargins(8, 0, 8, 2)     # 4.4: fits 1366 x 700
        box._on_open = self._rules_opened
        W.set_folded(box, True)
        lay.addWidget(box)

        # rarely used: in a small menu (also in the File menu) - outside the cells box, so
        # an ROI file (with its background) can be loaded before choosing one
        more = QToolButton()
        more.setText("Load / more")
        more.setPopupMode(QToolButton.InstantPopup)
        tip(more, "Load saved ROIs (a run with its background skips choosing one), earlier "
                  "analyses of this file, train your own auto-detect.", "Load / more")
        mm = QMenu(more)
        self.btn_load = QAction("Load saved ROIs...", self)
        self.btn_load.setToolTip("Open an ROI file saved earlier (..._ROIs.npz, or an "
                                 "autosaved ..._session_....npz) - with its tracking when it "
                                 "was saved.")
        self.btn_load.triggered.connect(self._load_rois)
        mm.addAction(self.btn_load)
        a = QAction("Earlier analyses of this file...", self)
        a.triggered.connect(self._earlier_analyses)
        mm.addAction(a)
        mm.addSeparator()
        self.btn_train = QAction("Train auto-detect from my runs...", self)
        self.btn_train.setToolTip("Teach AUTO-DETECT which cells you pick: choose saved runs "
                                  "you outlined by hand, watch it learn, answer a short "
                                  "keep / skip quiz, and save it as your own button here.")
        self.btn_train.triggered.connect(self._train_detector)
        mm.addAction(self.btn_train)
        self.act_bins = QAction("Smart auto-select: your bins...", self)
        self.act_bins.setToolTip("Which of your hand-drawn movies Smart auto-select learns "
                                 "from (name bins, move movies between them).")
        self.act_bins.triggered.connect(self._smart_bins)
        self.act_bins.setVisible(False)
        mm.addAction(self.act_bins)
        mm.setToolTipsVisible(True)
        more.setMenu(mm)
        self.btn_more = more
        # (it sits in the background line - or, while choosing one, in the picker's
        # last row: no line of its own, the Draw page stays short)
        self._bg_line_lay = bl
        bl.insertWidget(1, more)
        lay.addStretch(1)

        # ================================================= page 3: Track & check
        lay = self._new_page(P_TRACK)
        box, form = W.group("Track and measure")
        self.btn_track = W.button("TRACK && MEASURE", self._track, strong=True)
        tip(self.btn_track, "Follows every cell through all timepoints, redrawing every ROI at "
                            "every timepoint on its rule's image, and measures every channel in "
                            "every ROI.", "Track and measure")
        self.btn_track.setMinimumHeight(34)
        form.addRow(self.btn_track)
        self.lbl_track = W.wrapped_label("Not tracked yet.", muted=True)
        tip(self.lbl_track, "After tracking, a change to one cell (an ROI moved, redrawn, added "
                            "or removed, the background, a cell's troubleshooter choice) "
                            "re-tracks only what it affects, by itself, a moment after your "
                            "last change - exactly what a full TRACK & MEASURE would give. "
                            "Changing a tracking setting needs everything tracked again.",
            "Tracking", "trackx_retrack")
        form.addRow(self.lbl_track)
        # part 'trackx' (per-cell re-track, ROI troubleshooter) drops in here
        self.trackx_area = QWidget()
        xl = QVBoxLayout(self.trackx_area)
        xl.setContentsMargins(0, 0, 0, 0)
        xl.setSpacing(3)
        form.addRow(self.trackx_area)
        brow = QWidget()
        bl = QHBoxLayout(brow)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(4)
        self.btn_trouble = QPushButton("ROI troubleshooter...")
        self.btn_trouble.setEnabled(False)
        self.btn_trouble.clicked.connect(lambda: self._troubleshoot())
        tip(self.btn_trouble, "For one problem cell (click it first): PeterPiper tries the "
                              "other sensible tracking rules and settings on it, shows each "
                              "side by side, and you pick the best by eye. Only that cell is "
                              "tracked again. Also: right-click a cell.", "ROI troubleshooter",
            "trackx_troubleshooter")
        bl.addWidget(self.btn_trouble, 1)
        form.addRow(brow)
        brow = QWidget()
        bl = QHBoxLayout(brow)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(4)
        self.btn_bound = QPushButton("Tracker boundary")
        self.btn_bound.setCheckable(True)
        tip(self.btn_bound, "Lines a cell's ROIs may never cross (e.g. between two cells that "
                            "touch): click the cell, then click the points of a line and "
                            "double-click to finish it. Draw as many lines as you need; click "
                            "the button again when done. The lines stay where you drew them in "
                            "the image, belong to that cell only, are saved with your work and "
                            "are listed in the methods.", "Tracker boundary")
        self.btn_bound.toggled.connect(self._boundary_toggled)
        bl.addWidget(self.btn_bound, 1)
        self.btn_bound_rm = QPushButton("Remove lines")
        tip(self.btn_bound_rm, "Remove the tracker boundary lines of the selected cell (click "
                               "the cell first).", "Remove lines")
        self.btn_bound_rm.clicked.connect(lambda: self._remove_boundary(None))
        bl.addWidget(self.btn_bound_rm)
        form.addRow(brow)
        # 4.4: keep how this movie was done, for the next movie of this kind
        self.btn_teach = self._teach_button()
        form.addRow(self.btn_teach)
        lay.addWidget(box)
        # the tracking settings: folded
        box, form = self._fold_box("Tracking settings (advanced)")
        self.track_box = box
        self.sp_tol = W.spin(form, "Size may change by  ± %",
                             int(round(100 * float(getattr(self.settings, "track_size_tol", 0.25)))),
                             0, 100, "Size guard: while tracking, each ROI's area stays within "
                             "this much of the size you drew - a hard limit: it never has more "
                             "or fewer pixels than that. A redraw outside it (e.g. a nucleus "
                             "spilling into its cytoplasm or a neighbour) is re-fitted / trimmed "
                             "to the allowed size. 0 % = redrawn at every timepoint but with "
                             "EXACTLY the number of pixels you drew (the brightest connected "
                             "pixels of the redrawn outline).", 5,
                             lambda v: self._track_setting_changed("track_size_tol", v / 100.0))
        self.sp_move = W.dspin(form, "Max move per timepoint  µm",
                               float(getattr(self.settings, "max_move_um", 3.0)), 0.5, 50.0,
                               "How far a cell may move from one timepoint to the next: each "
                               "ROI is looked for only within this distance of where it was. "
                               "Raise it for fast-moving cells; lower it if outlines jump to a "
                               "neighbour.", 1, 0.5,
                               lambda v: self._track_setting_changed("max_move_um", v))
        self.sp_gate = W.dspin(form, "Helper signal needed  × noise",
                               float(getattr(self.settings, "gate_snr", 5.0)), 0.5, 100.0,
                               "Helper channels: AUTO-DETECT picks a cell only if every helper "
                               "channel is at least this many times its noise above the ring "
                               "around it (cells you click are kept). Older IF rules: cells "
                               "below it are excluded, with the reason shown.", 1, 0.5,
                               lambda v: self._track_setting_changed("gate_snr", v))
        self.sp_and = W.dspin(form, "AND rule: pixels above  × noise",
                              float(getattr(self.settings, "overlap_k", 3.0)), 0.5, 100.0,
                              "AND rule: inside the ROI, only pixels where the second channel "
                              "is above its background by more than this many times its noise "
                              "are measured.", 1, 0.5,
                              lambda v: self._track_setting_changed("overlap_k", v))
        self._track_form = form
        self._show_rule_settings()
        lay.addWidget(box)
        # 4.1: cells low compared with the background are FLAGGED, never left out
        box, form = self._fold_box("Low vs background (advanced)")
        self.snr_box = box
        self.sp_snr = W.dspin(form, "Flag cells below  × background",
                              float(getattr(self.settings, "low_bg_multiple", 1.5)), 0.0, 100.0,
                              decimals=1, step=0.1, tip=
                              "A cell whose mean is below this many times the background "
                              "region's mean (same channel, at the baseline timepoint - the "
                              "'N x background' on the image) is marked 'low' in the cell "
                              "list's 'x bg' column and in the Excel, CSV and Prism files. It "
                              "is only a flag: low cells are still measured - every value stays "
                              "in the graphs, the means, every export and Compare. Only your "
                              "ticks include or exclude a cell. 0 = no flag.")
        self.sp_snr.valueChanged.connect(self._snr_changed)
        lay.addWidget(box)
        lay.addStretch(1)
        # the baseline (time 0): chosen beside the cell list (traces.sp_base); this spin
        # box only holds the value for the rest of the window (never shown)
        self.q_base = QSpinBox(self)
        self.q_base.setRange(1, max(1, self.exp.n_timepoints))
        self.q_base.setValue(int(min(max(1, self.settings.baseline_timepoint),
                                     max(1, self.exp.n_timepoints))))
        self.q_base.hide()
        self.q_base.valueChanged.connect(self._baseline_changed)

        # ================================================ page 4: Graphs & export
        lay = self._new_page(P_GRAPHS)
        box, form = W.group("Graphs")
        box.hide()                                    # 4.0: the graph builder (right) says it
        self.graphs_box = box
        self.graphs_area = QWidget()                  # part 'graphs' may add controls here
        gl = QVBoxLayout(self.graphs_area)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(3)
        self.graphs_note = W.wrapped_label(
            "The graph on the right is exactly what the PNG graphs will look like: choose "
            "what it shows and its look there; 'Save this graph...' writes it as Prism / "
            "PNG / SVG.", muted=True)
        gl.addWidget(self.graphs_note)
        form.addRow(self.graphs_area)
        lay.addWidget(box)
        box, form = self._fold_box("Add-ons (optional)")
        self.addons_box = box
        self.addons_area = QWidget()                  # drift correction / kinetics drop in here
        al = QVBoxLayout(self.addons_area)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(3)
        self.lbl_addons = W.wrapped_label(
            "Optional: the baseline drift slope of every cell. Nothing is corrected unless "
            "you choose it.", muted=True)
        drift_tip = ("Optional: the baseline drift slope of every cell (a straight line "
                     "through the timepoints below) - in the graph builder ('drift' "
                     "quantities) and, when you tick it in the export list, as its own "
                     "workbook. Nothing is corrected unless you choose it.\n\n"
                     "Baseline drift slope: a straight line is fitted through these "
                     "timepoints for every cell. Before 4.0 it was written with every export "
                     "(T2-T9); now it is an add-on: the graph builder offers it, and the "
                     "export list has it as 'Add-on: baseline drift slope'.")
        tip(self.lbl_addons, drift_tip, "Add-ons", )
        al.addWidget(self.lbl_addons)
        T = max(1, self.exp.n_timepoints)
        self.sp_dfrom, self.sp_dto = QSpinBox(), QSpinBox()
        for sp, v in ((self.sp_dfrom, self.settings.drift_from),
                      (self.sp_dto, self.settings.drift_to)):
            sp.setRange(1, T)
            sp.setValue(int(min(max(1, v), T)))
            tip(sp, drift_tip, "Drift window")
            sp.valueChanged.connect(self._drift_changed)
        drow = QWidget()
        dl = QHBoxLayout(drow)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(QLabel("Drift slope  T"))
        dl.addWidget(self.sp_dfrom)
        dl.addWidget(QLabel("to  T"))
        dl.addWidget(self.sp_dto)
        dl.addStretch(1)
        al.addWidget(drow)
        form.addRow(self.addons_area)
        lay.addWidget(box)
        box, form = W.group("Save and export")
        out = Path(self.exp.out_dir)
        shown = (out.parent.name + os.sep + out.name                # V3.0: OUTPUT_<movie>/<user>
                 if out.parent.name.upper().startswith("OUTPUT_") else out.name)
        self.lbl_where = W.wrapped_label("Into " + shown.replace("_", "_​"), muted=True)
        tip(self.lbl_where, "SAVE keeps this version of your work for Compare; EXPORT writes "
                            "your export list into a new folder inside " + str(out) + ".",
            "Results folder")
        form.addRow(self.lbl_where)
        self.ed_note = QLineEdit()
        self.ed_note.setPlaceholderText("Note (optional), e.g. 'without the dim cells'")
        self.ed_note.setMaxLength(120)
        self.ed_note.setClearButtonEnabled(True)
        tip(self.ed_note, "A few words saved with SAVE, so you can tell your saves apart in "
                          "the Compare window and the earlier-analyses list.", "Note")
        self.ed_note.returnPressed.connect(self._save_clicked)
        form.addRow(self.ed_note)
        brow = QWidget()
        bl = QHBoxLayout(brow)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(6)
        self.btn_save = W.button("SAVE", self._save_clicked, strong=True)
        tip(self.btn_save, f"Save this version of your work now - the ROIs, include / exclude "
                           f"and the tracking - as an ROI file in the results folder "
                           f"({key_text('Ctrl+S')}). It shows as 'Saved' (with your note) in "
                           f"the Compare window and in File > Earlier analyses. Your work is "
                           f"also saved automatically as you go.", "SAVE")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.setEnabled(False)
        bl.addWidget(self.btn_save, 2)
        self.btn_export = W.button("EXPORT...", self._choose_outputs, strong=True)
        tip(self.btn_export, "Choose what goes on your export list (Excel, Prism, graphs, ROI "
                             "pictures, ...); only that is written, into a new folder - in the "
                             "background: you can open the next movie meanwhile.", "EXPORT")
        self.btn_export.setMinimumHeight(34)
        self.btn_export.setEnabled(False)
        bl.addWidget(self.btn_export, 3)
        form.addRow(brow)
        self.lbl_save_info = W.wrapped_label("Not saved yet.", muted=True)
        form.addRow(self.lbl_save_info)
        self.btn_teach2 = self._teach_button()        # 4.4 (also on Track & check)
        form.addRow(self.btn_teach2)
        lay.addWidget(box)
        lay.addStretch(1)

    def _style_next_box(self) -> None:
        """The page header in the theme's colours (again after a theme change)."""
        if hasattr(self, "flow"):
            self.flow._update()

    @staticmethod
    def _warn_colour() -> str:
        from . import theme as TH
        return TH.current().warn if TH._current is not None else "#d04a00"

    def _compare_runs(self) -> None:
        """V2.4: the 'Compare runs' window (non-modal), in this window's graph look."""
        from .comparewin import CompareWindow
        e = self.exp
        if getattr(self, "_compare", None) is not None:
            try:
                self._compare.close()
            except RuntimeError:
                pass
        self._compare = CompareWindow(dict(getattr(self.settings, "graph_style", None) or {}),
                                      e.nd2_path, e.out_dir, (e.height, e.width),
                                      e.n_timepoints, self)
        # 1.1: 'Open in analysis' on a run there (gui/comparewin, part compare)
        sig = getattr(self._compare, "openRequested", None)
        if sig is not None:
            try:
                sig.connect(self._compare_open_request)
            except (RuntimeError, TypeError, AttributeError):
                pass
        self._compare.show()

    # --------------------------------------- 1.1 going back and forth
    def load_run_file(self, path) -> bool:
        """Load a saved run (an ROI file or an autosaved session) into this window -
        what you have now is autosaved first. True if it was loaded."""
        if self._busy_now() or not path:
            return False
        self._autosave()                        # what you have now is kept first
        self._last_loaded = None
        self._load_roi_file(path)
        return self._last_loaded is not None

    def _is_this_movie(self, nd2, run) -> bool:
        """Does a run (and / or an .nd2 path) belong to the movie open here? The same
        path, or - for a moved / renamed copy - the same .nd2 fingerprint."""
        if nd2 and _same_path_key(nd2) == _same_path_key(self.exp.nd2_path):
            return True
        if run:
            s = read_summary(run) or {}
            fp = s.get("fingerprint") if isinstance(s.get("fingerprint"), dict) else {}
            mine = self._fp()
            if fp.get("quick") and mine.get("quick") and history.same_file(fp, mine):
                return True
            if not nd2 and s.get("nd2_path") and \
                    _same_path_key(s["nd2_path"]) == _same_path_key(self.exp.nd2_path):
                return True
        return False

    def _compare_open_request(self, req=None) -> None:
        """The Compare window asks to open a run: one of this movie's is loaded here;
        another movie's: this window closes (your work autosaved first) and the app
        opens that movie with the run (next_request)."""
        if not isinstance(req, dict):
            req = getattr(getattr(self, "_compare", None), "open_request", None) or {}
        nd2, run = req.get("nd2"), req.get("run")
        if self._is_this_movie(nd2, run):
            if run:
                self.load_run_file(run)
            self.raise_()
            self.activateWindow()
            return
        if not nd2 and run:
            nd2 = (read_summary(run) or {}).get("nd2_path") or None
        if not nd2:
            self.set_status("Could not tell which movie that run belongs to - open it from "
                            "the start window.")
            return
        if self._busy_now():
            QMessageBox.information(self, "Still working", "Wait for the current job to "
                                                           "finish, or press Stop.")
            return
        self._autosave()
        self._open_other(str(nd2), str(run) if run else None)

    def _open_other(self, nd2: str, run: Optional[str]) -> None:
        """Close this window so that the app opens another movie (and run). 4.0: a
        movie in the lab folder (online-only / network) is first copied to the local
        movie cache - a small window with a bar meanwhile (taskstatus.wait_for_movie),
        this window stays usable; the app then reads the local copy (the results stay
        with the lab-folder movie)."""
        def go() -> None:
            self.next_request = {"nd2": str(nd2), "run": run}
            self.close()
            if self.isVisible():                     # closing was cancelled
                self.next_request = None
        try:
            from .. import transfers
            fetch = transfers.needs_fetch(nd2) and not transfers.cached_copy(nd2)
        except Exception:                                          # noqa: BLE001
            fetch = False
        if not fetch:
            QTimer.singleShot(0, go)
            return
        from .taskstatus import wait_for_movie
        self.set_status(f"Getting {Path(nd2).name} from the lab folder - it opens as soon as "
                        f"it is here; you can keep working meanwhile.")
        self._movie_wait = wait_for_movie(self, str(nd2), lambda _local: go())

    def _open_results_folder(self) -> None:
        folder = self.exp.out_dir if is_dir(self.exp.out_dir) else \
            str(Path(self.exp.nd2_path).parent)
        if not W.open_path(folder):
            self.set_status(f"Could not open {folder}.")

    # ------------------------------------------------------ 1.1 SAVE
    def _save_clicked(self):
        """SAVE: the 'Save ROIs now' file (with the tracking) with your note."""
        if self._busy_now():
            self.set_status("Please wait - a job is running (see the bar under the image).")
            return None
        return self._save_rois(silent=False, note=self.ed_note.text())

    def _unsaved(self) -> bool:
        """Changed since the last SAVE (or export), with something to save."""
        return bool(any(self.cells)) and bool(self._since_save)

    # ------------------------------------------------- 1.1 movie queue
    def _queue(self):
        try:
            from .. import batchqueue
            return batchqueue
        except Exception:                                          # noqa: BLE001
            return None

    def _queue_mark(self, status: str) -> None:
        bq = self._queue()
        try:
            if bq is not None and bq.position(self.exp.nd2_path) is not None:
                bq.mark(str(self.exp.nd2_path), status)
        except Exception:                                          # noqa: BLE001
            pass

    def _queue_changed_any_thread(self, **_kw) -> None:
        """events 'queue_changed' (from any thread): _update_queue on the UI thread."""
        try:
            self._queueChanged.emit()
        except RuntimeError:                       # the window is gone
            pass

    def _update_queue(self, **_kw) -> None:
        """'Movie 2 of 5' + Skip / Next movie, for a movie in the queue."""
        bq = self._queue()
        try:
            its = bq.items() if bq is not None else []         # 4.1: the file read once
            pos = bq.position(self.exp.nd2_path, its) if its else None
            left = [it for it in its if it["status"] == "todo"
                    and _same_path_key(it["nd2"]) != _same_path_key(self.exp.nd2_path)] \
                if pos else []
        except Exception:                                          # noqa: BLE001
            pos, left = None, []
        try:
            self._queue_act.setVisible(pos is not None)
            if pos:
                self.lbl_queue.setText(f"Movie {pos[0]} of {pos[1]}")
                self.lbl_queue.setToolTip(
                    f"This movie is number {pos[0]} of the {pos[1]} in your queue; "
                    f"{len(left)} other(s) still to do.")
                self.btn_next.setText("Next movie  ▸" if left else "Finish the queue")
        except RuntimeError:                       # the window is gone (event after closing)
            pass

    def _ask_save_first(self) -> Optional[str]:
        """Next movie with changes since the last SAVE: 'save' | 'go' | None (stay).
        Tests replace this."""
        box = QMessageBox(QMessageBox.Question, "Save first?",
                          "You changed this movie's analysis since the last SAVE. Your work is "
                          "kept by the autosave anyway - SAVE it now, so it shows as a saved "
                          "version in Compare?", parent=self)
        save = box.addButton("SAVE, then next movie", QMessageBox.AcceptRole)
        go = box.addButton("Next movie without saving", QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(save)
        box.exec()
        c = box.clickedButton()
        return "save" if c is save else "go" if c is go else None

    def _next_movie(self, skip: bool = False) -> None:
        """Next movie / Skip (the movie queue): mark this one, then close so that the
        app opens the next movie still to do. The last one: say so."""
        bq = self._queue()
        if bq is None:
            return
        if self._busy_now():
            QMessageBox.information(self, "Still working", "Wait for the current job to "
                                                           "finish, or press Stop.")
            return
        nd2 = str(self.exp.nd2_path)
        if skip:
            self._queue_mark("skipped")
        elif self._unsaved():
            ans = self._ask_save_first()
            if ans is None:
                return
            if ans == "save" and self._save_clicked() is None:
                return
        nxt = bq.next_after(nd2)
        if not nxt:
            self._queue_finished()
            return
        self._autosave()
        self._open_other(str(nxt), None)

    def _queue_finished(self) -> None:
        msg = ("That was the last movie in your queue - every movie has been looked at. "
               "Well done! (The start window shows the queue with what was saved, exported or "
               "skipped.)")
        self.set_status(msg)
        W.Toast(self, "Queue finished", msg, ("Back to the start window", self._go_back),
                ms=15000)
        self._update_queue()

    # ----------------------------------------------------- 1.1 events
    def _n_cells(self) -> int:
        return sum(1 for c in self.cells if c)

    def _emit(self, name: str, **kw) -> None:
        made = getattr(self, "_made", None)            # 4.5: how this analysis is made
        if made is not None:
            if name == "roi_added" and kw.get("manual"):
                made["hand"] = int(made.get("hand", 0)) + 1
            elif name == "roi_removed":
                made["removed"] = int(made.get("removed", 0)) + 1
        try:
            from .. import events
            events.emit(name, **kw)
        except Exception:                                          # noqa: BLE001
            pass

    # ------------------------------------------- 1.1 Smart auto-select
    @staticmethod
    def _smart_module():
        """smartselect.py if it is installed (status() / run(window)), else None."""
        try:
            from .. import smartselect
        except Exception:                                          # noqa: BLE001
            return None
        if not (callable(getattr(smartselect, "status", None))
                and callable(getattr(smartselect, "run", None))):
            return None
        return smartselect

    def _refresh_smart(self) -> None:
        """Smart auto-select: hidden without smartselect.py; else locked / unlocked as
        its status(channels) says - only the bins that fit this movie's channels
        (asked again when a movie opens and after SAVE)."""
        mod = self._smart_module()
        st = None
        if mod is not None:
            chans = list(self.exp.channels)
            try:
                try:
                    got = mod.status(channels=chans)
                except TypeError:                                  # an older smartselect
                    got = mod.status()
                if isinstance(got, dict):
                    bins = []
                    for b in got.get("bins") or []:
                        if isinstance(b, dict) and b.get("name"):
                            bins.append(dict(name=str(b["name"]),
                                             label=str(b.get("label") or b["name"]),
                                             n_movies=int(b.get("n_movies") or 0),
                                             n_rois=int(b.get("n_rois") or 0)))
                    st = dict(unlocked=bool(got.get("unlocked")), text=str(got.get("text") or ""),
                              how=str(got.get("how") or ""),
                              label=str(got.get("label") or "Smart auto-select"), bins=bins)
            except Exception:                                      # noqa: BLE001
                st = None
        self._smart_state = st
        try:
            self.btn_smart.setVisible(st is not None)
            if st is not None:
                self._style_smart()
            self.act_bins.setVisible(mod is not None
                                     and callable(getattr(mod, "review_dialog", None)))
        except RuntimeError:
            pass

    def _smart_tip(self, st: dict) -> str:
        lines = []
        if st["bins"]:
            lines.append("Your bins for these channels (n = hand-picked movies):")
            lines += [f"  •  {b['label']}: n={b['n_movies']}"
                      + (f", {b['n_rois']} cells" if b["n_rois"] else "") for b in st["bins"]]
        if st["text"]:
            lines.append(st["text"])
        if st["how"]:
            lines.append(("\nHow to unlock it:\n" if not st["unlocked"] else "\n") + st["how"])
        return "\n".join(lines)

    def _style_smart(self) -> None:
        """Accent gradient with a sparkle when unlocked (a small menu when several of
        your bins fit this movie); a calm locked look with a lock. Theme colours only
        - readable on every theme."""
        st = self._smart_state
        if st is None:
            return
        from PySide6.QtGui import QColor
        from . import theme as TH
        t_ = TH.current()
        b = self.btn_smart
        if st["unlocked"]:
            a = QColor(t_.accent)
            lab = st["label"]
            short = lab.split(":", 1)[1].strip() if ":" in lab else ""
            b.set_full_text("✦  " + lab, ("✦  Smart: " + short) if short else "",
                            ("✦  " + short) if short else "")
            b.setStyleSheet(
                f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                f"stop:0 {a.lighter(118).name()}, stop:1 {a.darker(135).name()}); "
                f"color: {t_.accent_text}; border: 1px solid {a.name()}; font-weight: 700; "
                f"padding: 6px 4px; }}"
                f"QPushButton:hover {{ background: {a.lighter(125).name()}; }}"
                f"QPushButton:disabled {{ background: {t_.surface2}; color: {t_.muted}; }}")
            b.setToolTip(f"{st['label']}: picks the cells on this movie the way you pick "
                         f"them.\n" + self._smart_tip(st))
        else:
            b.set_full_text("🔒  Smart auto-select")
            b.setStyleSheet(
                f"QPushButton {{ background: {t_.surface2}; color: {t_.muted}; "
                f"border: 1px dashed {t_.accent}; font-weight: 600; padding: 6px 4px; }}"
                f"QPushButton:hover {{ color: {t_.text}; border: 1px solid {t_.accent}; }}")
            b.setToolTip("Smart auto-select - locked.\n" + self._smart_tip(st))
        b.setProperty("locked", not st["unlocked"])
        # several bins fit: a small menu (one entry each, with its n) + Your bins...
        old = b.menu()
        if st["unlocked"] and len(st["bins"]) > 1:
            m = QMenu(b)
            for bn in st["bins"]:
                m.addAction(f"{bn['label']}  (n={bn['n_movies']})",
                            lambda _c=False, name=bn["name"]: self._smart_run(name))
            mod = self._smart_module()
            if mod is not None and callable(getattr(mod, "review_dialog", None)):
                m.addSeparator()
                m.addAction("Your bins...", self._smart_bins)
            b.setMenu(m)
        else:
            b.setMenu(None)
        if old is not None and old is not b.menu():
            old.deleteLater()
        b._elide()                                # (room for the menu arrow)

    def _smart_clicked(self) -> None:
        st = self._smart_state
        if st is None or self._smart_module() is None:
            return
        if not st["unlocked"]:
            self._show_smart_directions()
            return
        if self.btn_smart.menu() is not None:     # (a menu opens instead of a click)
            return
        self._smart_run(st["bins"][0]["name"] if len(st["bins"]) == 1 else None)

    def _smart_run(self, bin_name: Optional[str] = None) -> None:
        """Smart auto-select with that bin (None: smartselect chooses / asks)."""
        mod = self._smart_module()
        if mod is None:
            return
        if self._busy_now():
            self.set_status("Please wait - a job is running (see the bar under the image).")
            return
        self._show_page(1)
        try:
            try:
                mod.run(self, bin_name=bin_name)
            except TypeError:                                      # an older smartselect
                mod.run(self)
        except Exception as exc:                                   # noqa: BLE001
            self.set_status(f"Smart auto-select stopped: {error_text(exc)}")
        self._refresh_smart()

    def _smart_bins(self) -> None:
        """'Your bins...': which hand-drawn movies Smart auto-select learns from."""
        mod = self._smart_module()
        fn = getattr(mod, "review_dialog", None) if mod is not None else None
        if callable(fn):
            try:
                fn(self)
            except Exception as exc:                               # noqa: BLE001
                self.set_status(f"Your bins: {error_text(exc)}")
            self._refresh_smart()

    def use_detector(self, det) -> None:
        """For smartselect (and other learners run with _start): use a learned
        detector on this movie - or, with None, just end the busy state cleanly."""
        if det is None:
            self._busy(False)
            self.progress.reset("Ready.")
            self._update_next()
            return
        self._busy(False)
        self._use_detector(det)

    def _show_smart_directions(self) -> None:
        """A locked Smart auto-select was clicked: the directions in a small popup under
        the button (it closes with any click elsewhere)."""
        from PySide6.QtWidgets import QFrame
        st = self._smart_state or {}
        short = str(st.get("text") or "").strip().rstrip(".")
        text = "Smart auto-select is locked." + (f" {short}." if short else "") \
            + (f"\n\nHow to unlock it: {st.get('how')}" if st.get("how") else "")
        old = self._smart_pop
        if old is not None:
            try:
                old.close()
            except RuntimeError:
                pass
        pop = QFrame(self, Qt.Popup)
        pop.setObjectName("smartpop")
        from . import theme as TH
        t_ = TH.current()
        pop.setStyleSheet(f"QFrame#smartpop {{ background: {t_.surface}; border: 1px solid "
                          f"{t_.accent}; border-radius: 10px; }} QLabel {{ color: {t_.text}; "
                          f"background: transparent; }}")
        lay = QVBoxLayout(pop)
        lay.setContentsMargins(12, 10, 12, 10)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setFixedWidth(max(260, min(420, self.btn_smart.width() * 2)))
        lay.addWidget(lab)
        pop.adjustSize()
        g = self.btn_smart.mapToGlobal(self.btn_smart.rect().bottomLeft())
        pop.move(g.x() - max(0, pop.width() - self.btn_smart.width()), g.y() + 4)
        pop.show()
        self._smart_pop = pop
        self._smart_popup_text = text

    # ----------------------------------------------- V2.7 saved settings, batch
    def _save_analysis_settings(self) -> None:
        """Your analysis conditions now (tracking rules, detection, QC, baseline,
        export list, graph look) as a named settings file."""
        from .. import presets as PR
        self.settings.baseline_timepoint = int(self.q_base.value())
        name, ok = QInputDialog.getText(self, "Save analysis settings",
                                        "Name of these settings (e.g. 'U2OS NLS-met, nucleus "
                                        "on GFP'):")
        if not ok or not name.strip():
            return
        try:
            path = PR.save(PR.folder() / f"{PR.safe_name(name)}.json", name.strip(),
                           analysis=self.settings)
        except OSError as e:
            QMessageBox.warning(self, "Save analysis settings", error_text(e))
            return
        self.set_status(f"Analysis settings saved: {plain_path(path)}")

    def _load_analysis_settings(self) -> None:
        """Use a saved file's analysis conditions from now on (the ROIs and any
        tracking already made are not changed; the rules apply to the next TRACK)."""
        from .. import presets as PR
        path, _f = QFileDialog.getOpenFileName(self, "Load analysis settings",
                                               str(PR.folder()), "PeterPiper settings (*.json)")
        if not path:
            return
        try:
            s = PR.analysis_settings(PR.read(path), self.settings)
        except ValueError as e:
            QMessageBox.warning(self, "Load analysis settings", error_text(e))
            return
        if s is None:
            QMessageBox.information(self, "Load analysis settings",
                                    "This file holds plot settings only (use it in the Compare "
                                    "window).")
            return
        self._use_settings(s)
        self.set_status(f"Analysis settings loaded from {Path(path).name}: tracking rules, "
                        f"detection, QC, baseline, export list and graph look. Press "
                        f"AUTO-DETECT / TRACK again to use them on this file.")

    def _use_settings(self, s: Settings) -> None:
        """These analysis settings from now on ('Load analysis settings...' and 4.4
        'Do it like ...' - one path, so both give the same Settings)."""
        self.settings = s
        self._set_rules(self._start_rules())
        self.q_base.setValue(int(min(max(1, s.baseline_timepoint), self.exp.n_timepoints)))
        if hasattr(self, "traces"):
            self.traces.set_style(dict(s.graph_style or {}))
        save_settings(self.settings, self.exp)

    # ------------------------ 4.4 teach / 'Do it like ...' / the quick mode
    def _teach_button(self) -> QPushButton:
        b = _ElideButton()
        from PySide6.QtWidgets import QSizePolicy
        b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        b.setMinimumWidth(60)
        b.set_full_text("Teach PeterPiper this kind of movie", "Teach this kind of movie",
                        "Teach ...")
        b.clicked.connect(self._teach)
        b.setEnabled(False)
        tip(b, "Keep how you did this movie under a name: what is followed, how the cells are "
               "picked, the checks, the baseline and the graph look. On the next movie with the "
               "same channels, pick it under 'Do it like ...' (Draw page) and it is set up the "
               "same way. Ready once the cells are tracked.",
            "Teach PeterPiper this kind of movie")
        return b

    def _teach(self) -> None:
        """'Teach PeterPiper this kind of movie': a small window (name, what will be
        remembered, Save)."""
        if self.track is None or self._busy_now():
            self.set_status("Teach PeterPiper this kind of movie: track the cells first.")
            return
        from .teachdlg import TeachDialog
        self.settings.baseline_timepoint = int(self.q_base.value())
        dlg = TeachDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.saved is not None:
            self.set_status(f"Taught: '{dlg.saved.name}'. For the next movie of this kind: "
                            f"Draw page > Do it like ... > {dlg.saved.name}.")

    def _fill_like_menu(self) -> None:
        """The taught kinds: those that fit this movie's channel names first, the others
        greyed (why, on hover). Rebuilt each time the menu opens."""
        from .. import teach as TE
        m = self.like_menu
        m.clear()
        names = list(self.exp.channels)
        try:
            kinds = TE.listing(names)
        except Exception:                                          # noqa: BLE001
            kinds = []
        fit = [k for k in kinds if k.fits(names)]
        rest = [k for k in kinds if not k.fits(names)]
        for k in fit:
            a = m.addAction(k.name)
            a.setToolTip(k.describe() + ".")
            a.triggered.connect(lambda _c=False, k=k: self._like_pick(k))
        if not kinds:
            a = m.addAction("Nothing taught yet")
            a.setEnabled(False)
            a.setToolTip("Analyse one movie, then press 'Teach PeterPiper this kind of movie' "
                         "on the Track & check page.")
        if rest:
            if fit:
                m.addSeparator()
            for k in rest:
                a = m.addAction(k.name)
                a.setEnabled(False)
                a.setToolTip(k.why_not(names))
        if kinds:
            m.addSeparator()
            a = m.addAction("Rename or delete ...")
            a.setToolTip("Rename or delete a kind of movie you taught.")
            a.triggered.connect(self._like_manage)

    def _like_manage(self) -> None:
        from .teachdlg import ManageDialog
        ManageDialog(self).exec()

    def _like_pick(self, kind) -> None:
        """'Do it like <kind>': its settings, rules and trained auto-detect, now. The
        ROIs and any tracking already made are not changed."""
        if self._busy_now():
            return
        from .. import teach as TE
        try:
            got = TE.apply(kind, self.settings, list(self.exp.channels))
        except ValueError as e:
            self.set_status(error_text(e))
            return
        if self._like_prev is None:                   # Undo: back to before the first pick
            self._like_prev = (self.settings, self._taught)
        self._use_settings(got.settings)
        self._set_track_settings(self._track_settings())      # the boxes show them
        self._taught = dict(name=kind.name, detector=got.detector,
                            outline_steps=got.outline_steps)
        self.btn_like.setText(f"Like: {kind.name}")
        self.lbl_like.setText(got.said)
        self.like_line.show()
        self.set_status(got.said)

    def _like_undo(self) -> None:
        """The settings and rules from before 'Do it like ...'."""
        if self._like_prev is None or self._busy_now():
            return
        (s, taught), self._like_prev = self._like_prev, None
        self._use_settings(s)
        self._set_track_settings(self._track_settings())
        self._taught = taught
        self.btn_like.setText(f"Like: {taught['name']}" if taught else "Do it like ...")
        self.like_line.hide()
        self.set_status("Your settings from before 'Do it like ...' are back.")

    def _quick_mode(self) -> None:
        """'Quick mode: just pick': the whole movie by one click per question
        (gui/quickpick.py) - every answer goes through the buttons' own code."""
        if self._busy_now():
            return
        from .quickpick import QuickPick
        dlg = QuickPick(self)
        dlg.exec()
        if dlg.want_teach:
            self._teach()

    def _saved_files(self) -> None:
        """V2.8: every file PeterPiper saved, newest first (peterpiper.outlog)."""
        from .outlogdlg import OutputsDialog
        OutputsDialog(self).exec()

    def _batch_analyse(self) -> None:
        from .batchdlg import BatchDialog
        BatchDialog(self.settings, self).exec()

    def _about(self) -> None:
        from .. import PROJECT_DOI, PROJECT_URL
        web = (f"<p>Project page: <a href='{PROJECT_URL}'>{PROJECT_URL}</a></p>"
               if PROJECT_URL else "")
        doi = (f"<p>DOI: <a href='https://doi.org/{PROJECT_DOI}'>{PROJECT_DOI}</a></p>"
               if PROJECT_DOI else "")
        QMessageBox.about(
            self, f"About {APP_NAME}",
            f"<h3>{APP_NAME}</h3><p>PeterPiper {__version__} - single-cell fluorescence time "
            f"courses from Nikon .nd2 movies.</p><p>Peter DePaola IV, Schmitt Lab, UCLA "
            f"(ORCID 0000-0003-4264-0375). MIT License.</p>{web}{doi}"
            f"<p>To cite: name this version (PeterPiper {__version__}) and keep the exported "
            f"methods text with your data - the manual (README.html, section 11.5) has the "
            f"reference.</p>")

    def _computer_check(self) -> None:
        from .syscheckdlg import ComputerCheckDialog
        ComputerCheckDialog(self).exec()

    def _prism_templates(self) -> None:
        """V2.7: your Prism style templates (open in Prism, take the look over)."""
        from .templatedlg import TemplateDialog

        def take(st: dict) -> None:
            new = GS.coerce(dict(self.settings.graph_style or {}, **st)).to_dict()
            self.traces.set_style(new)
            self._graph_style_changed(new)
        TemplateDialog(take, self).exec()

    def _set_theme(self, key: str) -> None:
        from . import theme as TH
        TH.switch(key, self.settings)
        for k, a in self._theme_acts.items():
            a.setChecked(k == key)
        self._style_next_box()                  # colours made from the theme
        self._style_smart()
        self._style_preload_bar()
        if self._guide_card is not None:
            self._guide_card.restyle()

    def _style_preload_bar(self) -> None:
        """4.3: the thin preload bar - the theme's translucent accent (text stays
        readable on it), smaller than the job progress bar."""
        bar = getattr(self, "bar_preload", None)
        if bar is None:
            return
        from . import theme as TH
        chunk = TH.current().select if TH._current is not None else "palette(mid)"
        bar.setStyleSheet(
            "QProgressBar#preloadBar { min-height: 0px; border-radius: 4px; padding: 0px; "
            f"margin: 0px 2px; }} QProgressBar#preloadBar::chunk {{ border-radius: 3px; "
            f"background: {chunk}; }}")
        btn = getattr(self, "btn_small", None)
        if btn is not None:                      # as thin as the bar; filled when it is on
            btn.setStyleSheet(
                "QPushButton#smallPreviews { min-height: 0px; padding: 0px 8px; "
                "border-radius: 4px; } "
                f"QPushButton#smallPreviews:checked {{ background: {chunk}; }}")
            # (no bold when on: the wider letters were cut off)
        # 4.4: both are as high as the theme's small text needs (again when it changes)
        from PySide6.QtGui import QFont, QFontMetrics
        fnt = QFont(bar.font())
        fnt.setPointSizeF(TH.small_pt())
        fm = QFontMetrics(fnt)
        bar.setFixedHeight(max(11, int(fm.height())))
        if btn is not None:
            btn.setFixedHeight(bar.height() + 4)
            btn.setMinimumWidth(fm.horizontalAdvance(btn.text()) + 22)

    def _fill_theme_menu(self) -> None:
        """View > Theme, built each time it opens (1.1: a palette found while the app
        runs appears at once)."""
        from . import theme as TH
        m = self._theme_menu
        m.clear()
        self._theme_acts = {}
        cur = TH.current().name if TH._current is not None else ""
        for key in TH.available_names():
            a = QAction(TH.label(key), m, checkable=True)
            a.setChecked(cur == key)
            a.triggered.connect(lambda _c=False, k=key: self._set_theme(k))
            m.addAction(a)
            self._theme_acts[key] = a
        locked = TH.locked_names()       # 4.4: there to see, with a lock - nothing more
        if locked:
            m.addSeparator()
            for key in locked:
                a = QAction(TH.swatch(key), TH.locked_label(key), m)
                a.setEnabled(False)
                m.addAction(a)

    def _file_menu_opens(self) -> None:
        """4.0: backups and the lab folder live on the start page only."""

    def _achievements_found(self) -> bool:
        try:
            from .. import achievements
            if not achievements.found():
                return False
            from . import eggsdlg                                     # noqa: F401
            return hasattr(eggsdlg, "show_achievements")
        except Exception:                                          # noqa: BLE001
            return False

    def _help_menu_opens(self) -> None:
        self._act_eggs.setVisible(self._achievements_found())

    def _show_achievements(self) -> None:
        try:
            from .eggsdlg import show_achievements
        except Exception:                                          # noqa: BLE001
            return
        show_achievements(self)

    def _build_menu(self) -> None:
        m = self.menuBar().addMenu("&File")
        self._file_menu = m
        for label, fn in (("Choose another file...", self._go_back), (None, None),
                          ("Earlier analyses of this file...", self._earlier_analyses),
                          ("Load saved ROIs...", self._load_rois),
                          ("Save now (SAVE)", self._save_clicked),
                          ("Open results folder", self._open_results_folder),
                          ("Export raw TIFFs...", self._export_tiffs), (None, None),
                          ("Compare / average runs...", self._compare_runs),
                          ("Prism style templates...", self._prism_templates), (None, None),
                          ("Save analysis settings...", self._save_analysis_settings),
                          ("Load analysis settings...", self._load_analysis_settings),
                          ("Batch analyse .nd2 files...", self._batch_analyse),
                          ("Saved files...", self._saved_files), (None, None)):
            if label is None:
                m.addSeparator()
                continue
            a = QAction(label, self)
            a.triggered.connect(fn)
            m.addAction(a)
            if fn == self._compare_runs:
                a.setToolTip(COMPARE_TIP)
            if fn == self._earlier_analyses:
                a.setToolTip("The ROI files and autosaved sessions found for this .nd2 - "
                             "load one (with its tracking) to check or export it again.")
            if fn == self._save_clicked:
                a.setShortcut(QKeySequence.Save)
                a.setToolTip("SAVE: this version of your work (ROIs, include / exclude, "
                             "tracking) with the note typed on the Graphs & export page.")
                self.act_save = a
        self.act_autosave = QAction("Save my work automatically", self, checkable=True)
        self.act_autosave.setChecked(bool(getattr(self.settings, "autosave_sessions", True)))
        self.act_autosave.toggled.connect(self._autosave_toggled)
        self.act_ask = QAction("Offer earlier analyses when a file opens", self, checkable=True)
        self.act_ask.setChecked(bool(getattr(self.settings, "ask_previous_runs", True)))
        self.act_ask.toggled.connect(self._ask_toggled)
        m.addAction(self.act_autosave)
        m.addAction(self.act_ask)
        m.addSeparator()
        a = QAction("Close", self)
        a.triggered.connect(self.close)
        m.addAction(a)
        m.setToolTipsVisible(True)
        m.aboutToShow.connect(self._file_menu_opens)
        self._file_menu_opens()
        v = self.menuBar().addMenu("&View")
        self._view_menu = v
        self._theme_menu = v.addMenu("Theme")            # V2.9: dark / light (1.1: + found ones)
        self._theme_acts = {}
        self._theme_menu.aboutToShow.connect(self._fill_theme_menu)
        self._fill_theme_menu()
        self._view_sep = v.addSeparator()                # (the Traces panel item goes above)
        for label, keys, fn in (
                ("Larger text", ["Ctrl++", "Ctrl+="],
                 lambda: self._set_text_size((self.settings.ui_font_pt or W.base_font_pt()) + 1)),
                ("Smaller text", ["Ctrl+-"],
                 lambda: self._set_text_size((self.settings.ui_font_pt or W.base_font_pt()) - 1)),
                ("Normal text size", ["Ctrl+0"], lambda: self._set_text_size(0.0))):
            a = QAction(label, self)
            a.setShortcuts([QKeySequence(k) for k in keys])
            a.triggered.connect(fn)
            v.addAction(a)
        a = QAction("Undo", self)
        a.setShortcut(QKeySequence.Undo)
        a.triggered.connect(self._undo)
        v.addAction(a)
        a = QAction("Play / pause", self)
        a.setShortcut(QKeySequence(Qt.Key_Space))
        a.triggered.connect(lambda: self.btn_play.toggle())
        v.addAction(a)
        h = self.menuBar().addMenu("&Help")
        self._help_menu = h
        a = QAction("How to use this window", self)
        a.triggered.connect(self._help)
        h.addAction(a)
        self.act_guide = QAction("Show the guide again", self)     # 4.4: first-time guide
        self.act_guide.setToolTip("The small card with the steps of each page ('First time "
                                  "here?'), for this movie.")
        self.act_guide.triggered.connect(self._show_guide_again)
        h.addAction(self.act_guide)
        from .. import firstlook                    # 4.4: the picture guide and its movie
        self._first_look_actions = firstlook.add_to_menu(h, self)   # (when the files are there)
        h.addSeparator()
        h.setToolTipsVisible(True)
        a = QAction("About PeterPiper", self)                # V3.0: version, licence, how to cite
        a.triggered.connect(self._about)
        h.addAction(a)
        a = QAction("Check for updates...", self)       # 1.1: the only network use, on request
        a.setToolTip("Asks GitHub whether a newer PeterPiper exists (nothing of yours is sent).")
        a.triggered.connect(lambda: __import__("peterpiper.gui.updatedlg", fromlist=["x"])
                            .check_for_updates(self))
        h.addAction(a)
        a = QAction("Computer check...", self)          # V2.9: long paths, Python
        a.setToolTip("Is this computer set up the way PeterPiper needs?")
        a.triggered.connect(self._computer_check)
        h.addAction(a)
        # 1.1: shown only once a hidden extra has been found
        self._act_eggs = QAction("Achievements...", self)
        self._act_eggs.triggered.connect(self._show_achievements)
        h.addAction(self._act_eggs)
        h.aboutToShow.connect(self._help_menu_opens)
        self._help_menu_opens()

    # ===================================================== tracking rules
    @staticmethod
    def _rules_tip() -> str:
        return ("Each rule: the main channel an ROI is drawn and followed on, and any "
                "helper channels. Helpers choose which cells AUTO-DETECT picks (they need "
                "the helper's signal) and help follow them: the follow image is the main "
                "channel + half of each helper (each scaled to its own brightness), and the "
                "outline stays within 1 um of the main channel's own outline. Rules from "
                "runs made before V3.0 (ONLY / WITH / AND / IF) load and are applied exactly "
                "as saved.\nWhatever the rule, every channel is measured in every ROI.")

    def _start_rules(self) -> List[TrackRule]:
        """Start-up rules: your last rules (if this file has those channels), else the
        older 'Follow' rows turned into rules, else 'Track nucleus using channel 1 ONLY'."""
        names = list(self.exp.channels)
        out = []
        for d in self.settings.track_rules or []:
            r = TrackRule.from_dict(d, names)
            if r is not None and r.comp in FOLLOW and r.comp not in {q.comp for q in out}:
                out.append(r)
        if not out:
            rows = [r for r in (self.settings.follow_rows or []) if r and r[0] in FOLLOW]
            out = default_rules(rows, [], names) if rows else []
        return out or [TrackRule("nucleus", 0)]

    def _default_a(self) -> int:
        """Channel A for a new rule: the channel on show (else the lead rule's)."""
        it = self._view_items[self.cmb_view.currentIndex()] \
            if 0 <= self.cmb_view.currentIndex() < len(self._view_items) else None
        if it and it[0] == "ch":
            return int(it[1])
        lead = next(iter(self.rules.values()), None)
        return int(lead.a) if lead is not None else 0

    def _next_free(self) -> str:
        used = {r["cmb"].currentData() for r in self._rows}
        return next((c for c in FOLLOW if c not in used), "cytoplasm")

    def _add_row(self, comp: str, a: int = 0, mode: str = "only", b: int = -1,
                 quiet: bool = False, helpers: Sequence[int] = ()) -> None:
        """V3.0: one rule, as
            Auto-detect [Nucleus] using [GFP]          x
                helped by [Cy5]                        x
                + helper channel
        An older rule (WITH / AND / IF, from a run made before V3.0) shows its second
        channel as a helper with a note, and is applied exactly as saved until you
        change the row."""
        from PySide6.QtWidgets import QSizePolicy
        chans = list(self.exp.channels)
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 2, 0, 4)
        vl.setSpacing(2)
        l1 = QHBoxLayout()
        l1.setContentsMargins(0, 0, 0, 0)
        l1.setSpacing(4)
        vl.addLayout(l1)
        l1.addWidget(QLabel("Auto-detect"))
        cmb = QComboBox()
        for c in FOLLOW:
            cmb.addItem(LABELS[c], c)
        cmb.setCurrentIndex(max(0, cmb.findData(comp)))
        cmb.setToolTip("The kind of ROI this rule is for.")
        l1.addWidget(cmb, 1)
        rm = self._x_button("Remove this rule (stop following this kind of ROI).")
        l1.addWidget(rm)
        l2 = QHBoxLayout()
        l2.setContentsMargins(16, 0, 0, 0)
        l2.setSpacing(4)
        vl.addLayout(l2)
        l2.addWidget(QLabel("using"))
        cmb_a = QComboBox()
        cmb_a.addItems(chans)
        cmb_a.setCurrentIndex(int(min(max(0, a), len(chans) - 1)))
        cmb_a.setToolTip("The main channel: this kind of ROI is drawn and followed on it.")
        l2.addWidget(cmb_a, 1)
        l2.addSpacing(rm.sizeHint().width() + 4)
        hbox = QWidget()
        hl = QVBoxLayout(hbox)
        hl.setContentsMargins(16, 0, 0, 0)
        hl.setSpacing(2)
        vl.addWidget(hbox)
        lbl_legacy = W.wrapped_label("", muted=True)
        lbl_legacy.hide()
        vl.addWidget(lbl_legacy)
        btn_help = QPushButton("+  helper channel")
        btn_help.setToolTip("Add a helper channel: it decides which cells AUTO-DETECT picks "
                            "(they need its signal) and helps follow them (the follow image "
                            "is the main channel + half of each helper; the outline stays "
                            "within 1 um of the main channel's own outline).")
        hb = QHBoxLayout()
        hb.setContentsMargins(16, 0, 0, 0)
        hb.addWidget(btn_help)
        hb.addStretch(1)
        vl.addLayout(hb)
        for c in (cmb, cmb_a):
            c.setMinimumWidth(60)
            c.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        m = str(mode or "only").lower()
        legacy = {"mode": m, "b": int(b)} if m in ("with", "and", "if") and int(b) >= 0 \
            and int(b) != int(a) else None
        row = dict(widget=w, cmb=cmb, a=cmb_a, helpers=[], hl=hl, legacy=legacy,
                   lbl_legacy=lbl_legacy, btn_help=btn_help, loading=True)
        self._rows.append(row)
        self._rows_lay.addWidget(w)
        for h in ([int(b)] if legacy else list(helpers)):
            self._add_helper(row, int(h), quiet=True)
        row["loading"] = False
        self._style_row(row)
        cmb.currentIndexChanged.connect(lambda _i: self._row_edited(row))
        cmb_a.currentIndexChanged.connect(lambda _i: self._row_edited(row))
        rm.clicked.connect(lambda: self._remove_row(row))
        btn_help.clicked.connect(lambda: self._add_helper(row, -1))
        if not quiet:
            self._rows_changed()

    def _add_helper(self, row: dict, ch: int = -1, quiet: bool = False) -> None:
        """One 'helped by [channel]  x' line under a rule."""
        chans = list(self.exp.channels)
        main = row["a"].currentIndex()
        used = {h["cmb"].currentIndex() for h in row["helpers"]}
        if ch < 0:                                 # the first channel not used yet
            ch = next((i for i in range(len(chans)) if i != main and i not in used), -1)
            if ch < 0:
                self.set_status("Every channel is already used by this rule.")
                return
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(QLabel("helped by"))
        c = QComboBox()
        c.addItems(chans)
        c.setCurrentIndex(int(min(max(0, ch), len(chans) - 1)))
        c.setToolTip("A helper channel (see '+ helper channel').")
        lay.addWidget(c, 1)
        x = self._x_button("Remove this helper channel.")
        lay.addWidget(x)
        h = dict(widget=w, cmb=c)
        row["helpers"].append(h)
        row["hl"].addWidget(w)
        c.currentIndexChanged.connect(lambda _i: self._row_edited(row))
        x.clicked.connect(lambda: self._remove_helper(row, h))
        if not quiet and not row.get("loading"):
            self._row_edited(row)

    @staticmethod
    def _x_button(tip: str) -> QPushButton:
        """A small remove button whose x always shows (the theme's padding is wide)."""
        b = QPushButton("×")
        b.setToolTip(tip)
        b.setFixedWidth(30)
        b.setStyleSheet("QPushButton { padding: 0px; }")
        return b

    def _remove_helper(self, row: dict, h: dict) -> None:
        row["helpers"].remove(h)
        h["widget"].setParent(None)
        h["widget"].deleteLater()
        self._row_edited(row)

    def _row_edited(self, row: dict) -> None:
        """You changed a row: an older rule becomes a V3.0 rule (main + helpers)."""
        if row.get("loading"):
            return
        row["legacy"] = None
        self._rows_changed()

    def _style_row(self, row: dict) -> None:
        names = list(self.exp.channels)
        lg = row.get("legacy")
        if lg:
            from ..rules import LEGACY_WORDS
            bn = names[lg["b"]] if 0 <= lg["b"] < len(names) else "?"
            row["lbl_legacy"].setText(
                f"From a run made before V3.0: {LEGACY_WORDS[lg['mode']].format(b=bn)} - "
                f"applied exactly as saved. Change this rule to use helper channels instead "
                f"(then track again).")
        row["lbl_legacy"].setVisible(bool(lg))
        row["widget"].setToolTip(
            "Main channel: drawn and followed on it. Helper channels: AUTO-DETECT picks only "
            "cells with their signal, and they help follow the cell (half weight; the outline "
            "stays within 1 um of the main channel's own outline).")

    def _row_rule(self, row: dict) -> TrackRule:
        c = row["cmb"].currentData()
        a = row["a"].currentIndex()
        lg = row.get("legacy")
        if lg:
            return TrackRule(c, int(a), lg["mode"], int(lg["b"]))
        hs = tuple(h["cmb"].currentIndex() for h in row["helpers"])
        r = TrackRule(c, int(a), HELP, -1, hs)
        return r if r.helper_list() else TrackRule(c, int(a))

    def _remove_row(self, row: dict) -> None:
        if len(self._rows) <= 1:
            self.set_status("Keep at least one rule - change it instead.")
            return
        self._rows.remove(row)
        row["widget"].setParent(None)
        row["widget"].deleteLater()
        self._rows_changed()

    def _set_rules(self, rules: List[TrackRule], quiet: bool = False) -> None:
        """Replace every rule row (start-up, loading a file)."""
        self._quiet_rules = quiet
        try:
            for r in list(self._rows):
                r["widget"].setParent(None)
                r["widget"].deleteLater()
            self._rows = []
            for r in rules:
                self._add_row(r.comp, int(r.a), r.mode, int(r.b), quiet=True,
                              helpers=r.helper_list() if r.effective_mode() == HELP else ())
            self._rows_changed()
        finally:
            self._quiet_rules = False

    def _rules_key(self) -> tuple:
        return tuple((c, int(r.a), r.effective_mode(), int(r.b) if r.effective_mode() in
                      ("with", "and", "if") else -1, tuple(r.helper_list()))
                     for c, r in self.rules.items())

    def _rows_changed(self) -> None:
        old = self._rules_key()
        rules: Dict[str, TrackRule] = {}
        dup, same = [], []
        for r in self._rows:
            self._style_row(r)
            c = r["cmb"].currentData()
            if c in rules:
                dup.append(LABELS[c])
                continue
            rr = self._row_rule(r)
            if any(h["cmb"].currentIndex() == r["a"].currentIndex() for h in r["helpers"]):
                same.append(LABELS[c])
            rules[c] = rr
        self.rules = rules
        names = list(self.exp.channels)
        all_ch = list(range(self.exp.n_channels))
        self.follow = {c: list(all_ch) for c in rules}       # every channel, always
        self.settings.track_rules = [r.to_dict(names) for r in rules.values()]
        # kept so an older PeterPiper can still open these settings
        self.settings.follow_rows = [[c, list(names)] for c in rules]
        self._and_view.clear()
        self._guides.clear()
        notes = []
        if dup:
            notes.append(f"{', '.join(dup)} is listed twice - only the first rule counts.")
        if same:
            notes.append(f"{', '.join(same)}: a helper is the same as the main channel - it "
                         f"does not count.")
        lead = next(iter(rules), None)
        if lead:
            notes.append(f"Cells move with their {LABELS[lead].lower()} (the first rule).")
        for c, rule in rules.items():                       # ROIs drawn on another image
            live = self._live(c)
            chs = {int(getattr(self.cells[k][c], "channel", rule.a)) for k in live}
            if live and chs != {int(rule.a)}:
                drawn = "/".join(names[i] for i in sorted(chs) if 0 <= i < len(names))
                notes.append(f"Your {LABELS[c].lower()} ROIs were drawn on {drawn}; they will "
                             f"be followed on {self._guide_name(c)}.")
        self.lbl_rows.setText("  ".join(notes))
        keep = self.comp
        self.cmb_comp.blockSignals(True)
        self.cmb_comp.clear()
        for c in rules:
            self.cmb_comp.addItem(LABELS[c], c)
        # 4.0: no 'Background' compartment - the background is chosen first (BgPicker)
        i = self.cmb_comp.findData(keep)
        self.cmb_comp.setCurrentIndex(i if i >= 0 else 0)
        self.cmb_comp.blockSignals(False)
        self.btn_row.setEnabled(len(rules) < len(FOLLOW))
        self._fill_view_items()
        self._show_rule_settings()
        changed = old != self._rules_key()
        if changed and not self._quiet_rules:
            self._mark_dirty()
        if changed and not self._quiet_rules and self.track is not None:
            self._structure_changed("The tracking rules changed - press TRACK & MEASURE "
                                    "again.")
            self.set_status("The tracking rules changed - press TRACK & MEASURE again.")
        self._comp_changed(switch_view=changed or self._quiet_rules)

    # spin box -> Settings attribute (the tracking settings shown in step 3)
    _TRACK_SPINS = (("sp_tol", "track_size_tol", 100.0), ("sp_move", "max_move_um", 1.0),
                    ("sp_gate", "gate_snr", 1.0), ("sp_and", "overlap_k", 1.0))

    def _show_rule_settings(self) -> None:
        """The IF / AND settings are shown only while a rule uses that mode."""
        form = getattr(self, "_track_form", None)
        if form is None:
            return
        modes = {r.effective_mode() for r in self.rules.values()}
        form.setRowVisible(self.sp_gate, bool(modes & {"if", HELP}))
        form.setRowVisible(self.sp_and, "and" in modes)

    def _track_setting_changed(self, attr: str, value: float) -> None:
        """A tracking setting changed: saved; earlier tracking no longer matches it."""
        if abs(float(getattr(self.settings, attr, 0.0)) - float(value)) < 1e-9:
            return
        setattr(self.settings, attr, float(value))
        if self._restoring_settings:
            return
        try:
            save_settings(self.settings, self.exp)
        except Exception:                                          # noqa: BLE001
            pass
        self._mark_dirty()
        if self.track is not None:
            msg = "A tracking setting changed - press TRACK & MEASURE again."
            self._structure_changed(msg)
            self.set_status(msg)

    def _track_settings(self) -> dict:
        s = self.settings
        return dict(track_size_tol=float(getattr(s, "track_size_tol", 0.25)),
                    max_move_um=float(getattr(s, "max_move_um", 3.0)),
                    gate_snr=float(getattr(s, "gate_snr", 5.0)),
                    overlap_k=float(getattr(s, "overlap_k", 3.0)))

    def _set_track_settings(self, vals: dict) -> None:
        """Put saved tracking settings into the spin boxes (loading a file: the
        loaded tracking stays valid)."""
        self._restoring_settings = True
        try:
            for name, attr, scale in self._TRACK_SPINS:
                v = vals.get(attr)
                if isinstance(v, (int, float)) and not isinstance(v, bool) and \
                        (v > 0 or (v == 0 and name == "sp_tol")):
                    w = getattr(self, name)
                    w.setValue(int(round(v * scale)) if name == "sp_tol" else float(v))
                    setattr(self.settings, attr, float(v))
        finally:
            self._restoring_settings = False

    def _rule(self, comp: str) -> TrackRule:
        """The rule of a compartment (a compartment without one: ONLY on channel 1)."""
        r = self.rules.get(comp)
        return r if r is not None else TrackRule(comp, 0)

    def _guide_name(self, comp: str, long: bool = True) -> str:
        """'Cy5' / 'mRuby + GFP (combined)' / 'GFP (only pixels also bright in ExRai)' /
        'mRuby (cells need GFP signal)' - what the ROIs are drawn and followed on."""
        r = self._rule(comp)
        names = list(self.exp.channels)
        C = len(names)
        a = names[min(max(0, int(r.a)), C - 1)]
        m = r.effective_mode()
        b = names[int(r.b)] if 0 <= int(r.b) < C else ""
        if m == HELP:
            hs = " + ".join(names[h] for h in r.helper_list() if h < C)
            return (f"{a} helped by {hs} (followed on {a} + half of {hs}; cells need "
                    f"{hs} signal)" if long else f"{a} + {hs}")
        if m == "with":
            return (f"{a} + {b} (combined; followed on {a} only)" if long
                    else f"{a} + {b}")
        if not long or m == "only":
            return a
        if m == "and":
            return f"{a} (only pixels also bright in {b})"
        return f"{a} (cells need {b} signal)"

    def _norm_now(self):
        """rules.GuideNorm of the frame the ROIs are drawn on (t0, or the frame on show
        before the first ROI) - frozen there, exactly as the tracker computes it."""
        t = int(self.t0 if self.t0 is not None else self.cur_t)
        if self._norm is None or self._norm[0] != t:
            self._norm = (t, make_norm(self._load_frame(t)))
        return self._norm[1]

    def _guide(self, comp: str, t: Optional[int] = None) -> np.ndarray:
        """The image compartment `comp` is drawn on at timepoint t: rules.guide_plane
        (channel A's raw plane for ONLY / AND / IF; A and B combined for WITH)."""
        t = self.cur_t if t is None else int(t)
        rule = self._rule(comp)
        stack = self._load_frame(t)
        if rule.effective_mode() not in ("with", HELP):
            return guide_plane(stack, rule, None)
        norm = self._norm_now()
        key = (t, guide_key(rule, stack.shape[0]), self._norm[0])
        g = self._guides.get(key)
        if g is None:
            if len(self._guides) > 4:              # a few frames: enough for the wheel
                self._guides.clear()
            g = self._guides[key] = guide_plane(stack, rule, norm)
        return g

    def _gate(self, comp: str, roi: Roi, t: Optional[int] = None) -> Optional[float]:
        """IF rule: the ROI's signal-to-noise in channel B; V3.0 helpers: the lowest
        signal-to-noise of its helper channels (None for other rules)."""
        rule = self._rule(comp)
        if rule.effective_mode() == HELP:
            from ..rules import helper_snr
            t = self.cur_t if t is None else int(t)
            v = helper_snr(self._load_frame(t), roi, rule, self.exp.um_per_px, self._norm_now())
            return float(min(v.values())) if v else None
        if rule.effective_mode() != "if":
            return None
        t = self.cur_t if t is None else int(t)
        return float(gate_snr(self._load_frame(t), roi, rule, self.exp.um_per_px,
                              self._norm_now()))

    def _gate_note(self, k: int, comp: str) -> str:
        """The IF warning for a cell just drawn ('' when it passes or no IF rule)."""
        roi = self.cells[k].get(comp)
        snr = self._gate(comp, roi) if roi is not None else None
        if snr is None:
            return ""
        need = float(getattr(self.settings, "gate_snr", 5.0))
        if np.isfinite(snr) and snr >= need:
            return ""
        shown = f"SNR {snr:.1f}" if np.isfinite(snr) else "not measurable"
        if self._rule(comp).effective_mode() == HELP:
            hs = self._helper_names(comp)
            return (f"Cell {k + 1} has little {hs} signal ({shown}; AUTO-DETECT needs {need:g}) "
                    f"- kept, because you picked it.")
        b = self.exp.channels[int(self._rule(comp).b)]
        return (f"Cell {k + 1} has no {b} signal ({shown}, needs {need:g}) - the IF rule "
                f"will exclude it; include it by hand if you want it.")

    def _helper_names(self, comp: str) -> str:
        names = list(self.exp.channels)
        return " / ".join(names[h] for h in self._rule(comp).helper_list() if h < len(names))

    def _and_seed(self, k: int, comp: str, seed: Roi) -> Roi:
        """AND rule, on the drawn timepoint: a copy of the drawn ROI keeping only the
        pixels also bright in channel B (what will be measured) - for display only;
        the cell list keeps the whole ROI (it is what the tracker follows)."""
        hit = self._and_view.get((comp, k))
        if hit is not None and hit[0] is seed:
            return hit[1]
        try:
            kept = apply_and(seed, self._load_frame(int(self.t0)), self._rule(comp),
                             self._norm_now(), self.exp.um_per_px,
                             float(getattr(self.settings, "overlap_k", 3.0)))
        except Exception:                                          # noqa: BLE001
            kept = seed
        self._and_view[(comp, k)] = (seed, kept)
        return kept

    # ============================================================ helpers
    @staticmethod
    def _breakable(text: str) -> str:
        """Long paths / file names may wrap after \\ / and _ (else they widen the panel)."""
        zw = "​"
        return text.replace("\\", "\\" + zw).replace("/", "/" + zw).replace("_", "_" + zw)

    def set_status(self, text: str, short: Optional[str] = None) -> None:
        """What just happened: line 2 of the message area under the page buttons - one
        quiet line. A long message shows its first sentence (or `short`); the whole
        text is on hover and behind 'More about this' (and in lbl_status.text())."""
        if hasattr(self, "flow"):
            self.flow.set_last(self._breakable(text),
                               None if short is None else self._breakable(short))

    def _busy_now(self) -> bool:
        return self._runner is not None and self._runner.is_running()

    def _set_text_size(self, pt: float) -> None:
        self.settings.ui_font_pt = 0.0 if not pt else float(min(max(pt, 7.0), 28.0))
        self._scaler._last = 0.0
        self._scaler.apply()
        save_settings(self.settings, self.exp)

    def _load_frame(self, t: int) -> np.ndarray:
        return self.store.get_now(int(t))

    def _show_frame(self, autorange: bool = False) -> None:
        stack = self._load_frame(self.cur_t) if autorange else self.store.get(self.cur_t)
        i = self.cmb_view.currentIndex()
        it = self._view_items[i] if 0 <= i < len(self._view_items) else ("ch", 0)
        if stack is None:                         # being read - shown when it arrives
            self._waiting = self.cur_t
            # 4.3 'Smaller previews': the smaller copy meanwhile. For the EYE only -
            # the badges, drawing, tracking and every number wait for / read the frame
            sm = self.store.preview(self.cur_t) if hasattr(self.store, "preview") else None
            if sm is not None and it[0] in ("ch", "overlay"):
                last = sm.planes.shape[0] - 1
                self.view.show_planes([sm.planes[min(c, last)] for c in it[1:]], key=it,
                                      small_f=sm.f, full_shape=sm.shape)
                self._update_time_label(loading=True, preview=True)
            else:
                self._update_time_label(loading=True)
            return
        self._waiting = None
        last = stack.shape[0] - 1
        pv = self.store.get_preview(self.cur_t)            # V2.9: display copy
        pf = self.store.preview_f if pv is not None else 1
        if it[0] == "ch":
            self.view.show_planes([stack[min(it[1], last)]], key=it, autorange=autorange,
                                  preview=None if pv is None else [pv[min(it[1], last)]],
                                  preview_f=pf)
        elif it[0] == "overlay":
            self.view.show_planes([stack[min(it[1], last)], stack[min(it[2], last)]], key=it,
                                  autorange=autorange,
                                  preview=None if pv is None else [pv[min(it[1], last)],
                                                                   pv[min(it[2], last)]],
                                  preview_f=pf)
        else:                                     # a WITH rule's tracking image
            self.view.show_planes([self._guide(it[1])], key=("guide",) + self._rules_key(),
                                  autorange=autorange)
        self._update_time_label()
        if hasattr(self, "cmb_badges"):
            self._update_badges(stack)

    def _fill_view_items(self) -> None:
        """The Show list: every channel, every overlay pair, and the tracking image of
        each WITH rule (what the tracker sees). Keeps the current choice if it is
        still there."""
        names = list(self.exp.channels)
        items = [("ch", i) for i in range(len(names))]
        items += [("overlay", a, b) for a, b in self._overlay_pairs]
        items += [("guide", c) for c, r in self.rules.items()
                  if r.effective_mode() in ("with", HELP)]
        i = self.cmb_view.currentIndex()
        cur = self._view_items[i] if 0 <= i < len(self._view_items) else None
        labels = []
        for it in items:
            if it[0] == "ch":
                labels.append(names[it[1]])
            elif it[0] == "overlay":
                labels.append(f"Overlay: {names[it[1]]} + {names[it[2]]}")
            else:
                labels.append(f"Tracking image: {self._guide_name(it[1], long=False)}"
                              + (f" ({LABELS[it[1]].lower()})" if len(
                                  [x for x in items if x[0] == "guide"]) > 1 else ""))
        self._view_items = items
        self.cmb_view.blockSignals(True)
        self.cmb_view.clear()
        self.cmb_view.addItems(labels)
        for j, it in enumerate(items):
            if it[0] == "guide":
                self.cmb_view.setItemData(
                    j, "The image this compartment is drawn and followed on: the channels "
                       "scaled to their own brightness and added (helper channels; an older "
                       "WITH rule adds two equally).", Qt.ToolTipRole)
        j = items.index(cur) if cur in items else 0
        self.cmb_view.setCurrentIndex(j)
        self.cmb_view.blockSignals(False)
        if cur is not None and cur not in items:
            self._show_frame()

    def _show_item(self, it: tuple) -> None:
        if it in self._view_items and self.cmb_view.currentIndex() != self._view_items.index(it):
            self.cmb_view.setCurrentIndex(self._view_items.index(it))

    def _frame_ready(self, t: int) -> None:
        if self._waiting is not None and t == self.cur_t:
            self._show_frame()
        if getattr(self, "_bg_wait_t", None) == t and self._choosing_bg():
            self._propose_background()             # 4.0: the frame for the proposals

    def _preload_progress(self, n: int, want: int, total: int) -> None:
        """4.3: the bar under the time slider - how much of the movie is in memory
        (frames there show at once when you scrub or Play)."""
        bar = getattr(self, "bar_preload", None)
        if bar is None or self._closed:
            return
        from .. import sysmem
        total = max(1, int(total))
        info = self.store.info() if hasattr(self.store, "info") else {}
        n = int(min(n, total))
        self._sync_small_button()
        small = bool(info.get("small_on"))
        ns, nsw = int(info.get("small_cached") or 0), int(info.get("small_wanted") or 0)
        bar.setRange(0, total)
        bar.setValue(max(n, min(ns, total)) if small else n)
        if n >= total:
            bar.setFormat(f"Whole movie in memory ({total} / {total})")
        elif small and info.get("paused") and ns < nsw:
            bar.setFormat(f"Smaller previews: {ns} / {total} - paused while a job runs")
        elif small and ns < nsw:
            bar.setFormat(f"Making smaller previews: {ns} / {total}  ({n} full size)")
        elif small:
            bar.setFormat(f"Whole movie in memory as smaller previews ({n} full size)"
                          if ns >= total else
                          f"In memory: {ns} / {total} smaller previews, {n} full size")
        elif info.get("low") and n >= want:
            bar.setFormat(f"In memory: {n} / {total} (as many as this computer's memory "
                          f"allows)")
        elif info.get("paused"):
            bar.setFormat(f"Preloaded {n} / {total} - paused while a job runs")
        else:
            bar.setFormat(f"Preloaded {n} / {total}")
        used = sysmem.gb(info.get("used", 0))
        limit = sysmem.gb(info.get("limit", 0))
        rs = info.get("read_s")
        bar.setToolTip(
            f"<b>The movie in memory</b><br>{n} of {total} timepoints are read into memory "
            f"in the background, nearest the one shown first; those show at once when you "
            f"drag the time slider or Play. The others are read when you get to them."
            f"<br><br>Memory used: <b>{used}</b> (limit {limit} - at most a quarter of the "
            f"{sysmem.gb(info.get('available', 0))} that was free when the movie opened, so "
            f"the computer never runs short).<br>{info.get('text', '')}"
            + (f"<br>Reading one timepoint takes about {rs:.2f} s on this drive." if rs else "")
            + (f"<br><br><b>Smaller previews are on:</b> {ns} of {total} timepoints also "
               f"have a smaller copy (each side {info.get('small_f')} x smaller, "
               f"{sysmem.gb(info.get('small_bytes', 0))} together) that is shown until the "
               f"full-size image is read. For looking only." if small else "")
            + "<br><br>Nothing measured comes from here: tracking reads the file itself.")

    def _update_time_label(self, loading: bool = False, preview: bool = False) -> None:
        b = int(min(max(1, self.q_base.value()), self.exp.n_timepoints)) - 1
        self.lbl_t.setText(f"{self.cur_t + 1} / {self.exp.n_timepoints}  "
                           f"({self.exp.time_label(self.cur_t, b)})" +
                           ("  preview..." if preview else "  loading..." if loading else ""))

    # ------------------------------------------- 4.3 smaller previews (display only)
    def _sync_small_button(self, first: bool = False) -> None:
        """'Smaller previews' is offered only when the movie does not fit in memory at
        full size; a choice made before (settings) is used again by itself."""
        btn, st = getattr(self, "btn_small", None), self.store
        if btn is None or not hasattr(st, "small_offer"):
            return
        offer = st.small_offer()
        if offer is None and not st.small_on():
            btn.setVisible(False)
            return
        if offer is not None and not st.small_on() and not btn.isChecked() \
                and bool(getattr(self.settings, "small_previews", False)) \
                and (first or not getattr(self, "_small_auto", False)):
            self._small_auto = True              # (once: turning it off stays off here)
            btn.setChecked(True)                 # -> _small_toggled
            return
        f = int(st.info().get("small_f") or (offer or {}).get("f") or 2)
        n_full = int((offer or {}).get("full") or st.wanted())
        every = "every timepoint" if (offer is None or offer.get("all")) else \
            f"{offer['frames']} timepoints"
        tip(btn,
            f"Not every timepoint of this movie fits in this computer's memory at full "
            f"size, so the others are read from the file when you get to them.<br><br>"
            f"<b>On:</b> a smaller copy of {every} is kept as well (each side {f} x "
            f"smaller), so the time slider and Play run through the whole movie without "
            f"waiting. The full-size image takes its place as soon as it is read "
            f"({n_full} full-size timepoints around the one shown stay in memory)."
            f"<br><br><b>For looking only.</b> Drawing, tracking, the 'x background' "
            f"numbers and every measurement always use the full-size images from the "
            f"file - never these copies. Your results are exactly the same.",
            "Smaller previews")
        btn.setVisible(True)

    def _small_toggled(self, on: bool) -> None:
        st = self.store
        if not hasattr(st, "set_small"):
            return
        now = st.set_small(bool(on))
        if now != bool(on):                      # (the movie fits anyway)
            self.btn_small.blockSignals(True)
            self.btn_small.setChecked(now)
            self.btn_small.blockSignals(False)
        self._small_auto = True
        if bool(getattr(self.settings, "small_previews", False)) != bool(on):
            self.settings.small_previews = bool(on)
            save_settings(self.settings)
        self._sync_small_button()
        self._preload_progress(st.cached(), st.wanted(), self.exp.n_timepoints)
        if getattr(self, "lbl_status", None) is not None and not self._closed:
            self.set_status(
                "Smaller previews on: a small copy of every timepoint is kept for looking "
                "through the movie. Drawing, tracking and all numbers still use the "
                "full-size images." if now else
                "Smaller previews off: timepoints not in memory are read when you get to "
                "them.")

    def _on_slider(self, v: int) -> None:
        self._end_live()
        self.cur_t = int(v) - 1
        self._show_frame()
        self._refresh()
        # V2.9: while playing, the graph's time line moves ~6 times a second (moving it
        # redraws every trace - the image itself stays at the full frame rate)
        now = time.monotonic()
        if not self._play.isActive() or now - getattr(self, "_t_line_at", 0.0) >= 0.16:
            self._t_line_at = now
            self.traces.set_time(self.cur_t)
        self.store.prefetch(self.cur_t, ahead=10 if self._play.isActive() else 3, behind=2)

    def _step(self, d: int) -> None:
        self.slider.setValue(int(np.clip(self.cur_t + 1 + d, 1, self.exp.n_timepoints)))

    def _drift_changed(self, _v: int) -> None:
        a, z = self.sp_dfrom.value(), self.sp_dto.value()
        self.settings.drift_from, self.settings.drift_to = int(min(a, z)), int(max(a, z))
        if getattr(self, "graphs", None) is not None:
            self.graphs.set_drift_window(self.settings.drift_from, self.settings.drift_to)
        self._mark_dirty()

    def _snr_changed(self, v: float) -> None:
        """4.1: 'Flag cells below [v] x background' - a flag only (nothing is left out)."""
        from .. import measure
        self.settings.low_bg_multiple = float(v)
        measure.set_low_bg(v)
        save_settings(self.settings)
        self._mark_dirty()
        if self.track is not None and getattr(self, "traces", None) is not None:
            self.traces.set_low_bg(float(v))

    def _baseline_changed(self, v: int) -> None:
        self.settings.baseline_timepoint = int(v)
        self._mark_dirty()
        self._update_time_label()
        if self.track is not None and not getattr(self, "_base_from_traces", False):
            self.traces.set_baseline(int(v) - 1)
        if self.track is not None:
            self._sync_graphs()

    def _traces_baseline(self, b: int) -> None:
        """4.0: the baseline was chosen beside the cell list (0-based)."""
        self._base_from_traces = True
        try:
            self.q_base.setValue(int(b) + 1)
        finally:
            self._base_from_traces = False

    # =============================================================== play
    def _play_toggled(self, on: bool) -> None:
        if on:
            self.btn_play.setText("⏸  Pause")
            from . import theme as TH                  # V2.9: the theme's warning colour
            col = TH.current().warn if TH._current is not None else "#d98a1f"
            ink = TH.on_colour(col) if hasattr(TH, "on_colour") else "#101010"   # readable text
            self.btn_play.setStyleSheet(f"QPushButton {{ background: {col}; color: {ink}; "
                                        f"font-weight: 600; border-color: {col}; }}")
            self.store.prefetch(self.cur_t, ahead=12, behind=0)
            self._play.start(int(1000 / max(1, self.cmb_fps.currentData() or 8)))
        else:
            self._play.stop()
            self.btn_play.setText("▶  Play")
            self.btn_play.setStyleSheet("")
            self.traces.set_time(self.cur_t)

    def _fps_changed(self, _i: int) -> None:
        self.settings.play_fps = float(self.cmb_fps.currentData() or 8)
        if self._play.isActive():
            self._play.start(int(1000 / max(1, self.settings.play_fps)))

    def _play_tick(self) -> None:
        nt = self.cur_t + 1
        if nt >= self.exp.n_timepoints:
            nt = 0                                     # loop
        if self.store.get(nt) is None:                 # not read yet: wait for it
            self.store.prefetch(nt - 1, ahead=12, behind=0)
            # 4.3 'Smaller previews': its smaller copy is shown meanwhile - Play goes on
            if not (hasattr(self.store, "preview") and self.store.preview(nt) is not None):
                return
        self.slider.setValue(nt + 1)

    def _stop_play(self) -> None:
        if self.btn_play.isChecked():
            self.btn_play.setChecked(False)

    # ======================================================= compartments
    def _comp_chosen(self, _i: int = 0) -> None:
        """4.0: you chose another compartment - Undo can take that back too."""
        new = self.cmb_comp.currentData() or "nucleus"
        prev = getattr(self, "_comp_before", new)    # (the list changed just before this)
        if new != prev and not self._busy_now():
            self._push_undo(comp=prev)
        self._comp_before = new

    def _comp_changed(self, switch_view: bool = True) -> None:
        if hasattr(self, "_live_roi"):
            self._end_live()
        self._comp_before = self.comp            # 4.0: Undo of a compartment you chose
        self.comp = self.cmb_comp.currentData() or "nucleus"
        if self.comp != "background":
            self.view_comp = self.comp
            if switch_view:                       # show what this compartment is drawn on
                rule = self._rule(self.comp)
                self._show_item(("guide", self.comp) if rule.effective_mode() in ("with", HELP)
                                else ("ch", int(rule.a)))
        if self.comp == "background" and self.tool in ("remove", "resize", "split", "merge",
                                                       "extend"):
            self._set_tool(None)
        else:
            self._set_tool(self.tool)                 # relabel the active tool
        self._update_hint()
        self._refresh()
        self._sync_traces(full=True)

    def _view_changed(self, _i: int) -> None:
        self._show_frame()                        # (the badges' main channel follows)

    def _update_hint(self) -> None:
        if self.comp == "background":
            self.lbl_seen.setText("")
            self.lbl_seen.setVisible(False)
            ch = "the image"
        else:
            ch = self._guide_name(self.comp, long=False)
            self.lbl_seen.setText(f"Drawn and followed on: {self._guide_name(self.comp)}")
            self.lbl_seen.setVisible(not self.tool)   # (a tool's line says it then)
        self.lbl_hint.setText(HINTS[self.comp].format(ch=ch))
        # 1.1: the background's instructions on show; for cells, the line above and the
        # tools' own lines say it (the hint is the Compartment / Add tooltip)
        self.lbl_hint.setVisible(self.comp == "background")
        self.cmb_comp.setToolTip("What Add / Remove / Draw act on. Also chooses which outlines "
                                 "are highlighted and which traces are shown.\n"
                                 + HINTS[self.comp].format(ch=ch))
        if self.tool:                             # keep the active tool's line current
            self.lbl_tool.setText(ACTIVE[self.tool].format(c=LABELS[self.comp].lower(), ch=ch))
        if hasattr(self, "btn_auto"):
            bg = self.comp == "background"
            self.btn_auto.setEnabled(not bg and not self._busy_now())
            # 1.1: one line (Smart auto-select sits beside it); what and on what: tooltip
            self.btn_auto.setText("AUTO-DETECT")
            self.btn_auto.setToolTip(("" if bg else f"AUTO-DETECT {LABELS[self.comp].lower()} "
                                      f"on {ch}.\n") + AUTO_TIP)

    def _pick_background(self) -> None:
        """4.0: the Draw page with the background picker open (the proposed places,
        or draw your own)."""
        self._show_page(P_DRAW)
        if self.background is not None:
            self._bg_changing = True
        self._sync_bg_ui()

    def _redraw_background(self) -> None:
        """'Redraw background' in the not-steady note: the drawn timepoint, the
        background picker with 'By hand' on (afterwards only the background is measured
        again, by itself)."""
        if self.t0 is not None and self.cur_t != self.t0:
            self._stop_play()
            self.slider.setValue(self.t0 + 1)
        self._pick_background()
        self._bg_draw_own()
        self.set_status("Draw the new background region (hold the button and draw around it), "
                        "then press + Use this background. Only the background is measured "
                        "again; the numbers update by themselves.")

    # ============================================================== tools
    def _tool_clicked(self, key: str) -> None:
        self._set_tool(None if self.tool == key else key)

    def _sync_tools_menu(self) -> None:
        """4.4 'More tools': the menu's ticks and the button's words follow the tool
        that is on ('More tools: Split', in that tool's colour) - never hidden."""
        if not hasattr(self, "btn_tools"):
            return
        key = self.tool if self.tool in MORE_TOOLS else None
        for k, a in self._tool_act.items():
            a.setChecked(k == key)
            a.setEnabled(self._tool_btn[k].isEnabledTo(self._tools_row))
        self.btn_tools.setText(f"More tools: {TOOLS[key][0]}" if key else "More tools")
        self.btn_tools.setProperty("toolOn", bool(key))
        self.btn_tools.setStyleSheet(
            f"QToolButton#moreTools {{ background: {TOOLS[key][1]}; color: white; "
            f"font-weight: 800; border-radius: 4px; }}" if key else "")

    def _set_tool(self, key: Optional[str]) -> None:
        self._end_live()
        if key in ("remove", "resize", "split", "merge", "extend") and self.comp == "background":
            self.set_status("For the background: Add (click to put a square there) or Draw by "
                            "hand (draw around the region).")
            key = None
        if key is not None and getattr(self, "_bound_on", False):
            self.btn_bound.setChecked(False)          # one tool at a time
        if key in ("draw", "resize", "split", "merge", "extend") and self.t0 is not None \
                and self.cur_t != self.t0:
            self._stop_play()
            self.slider.setValue(self.t0 + 1)
        if key is not None and getattr(self, "_page", P_DRAW) != P_DRAW:
            self._show_page(P_DRAW)                   # the tools' page
        if key is not None:
            self._bg_drawing = False                  # one drawing at a time
            self._bg_boxing = False
        self.tool = key
        comp = LABELS[self.comp].upper()
        for k, b in self._tool_btn.items():
            label, col, active = TOOLS[k]
            on = k == key
            b.setChecked(on)
            b.setText(active if on else label)
            b.setStyleSheet(f"QPushButton {{ background: {col}; color: white; font-weight: 800; "
                            f"padding: 7px 2px; border-radius: 4px; }}" if on else
                            "QPushButton { padding: 6px 2px; }")     # 1.1: three in a row
        self._sync_tools_menu()                       # 4.4: 'More tools: Split'
        self._link_from = None
        self._extend_k = None
        self._merge_k = None
        if key == "draw" and self.comp == "background":
            self.view.start_lasso()                   # V2.5: a freehand background outline
        elif key == "draw":
            self.view.start_polygon()
        elif key == "split":
            self.view.start_freehand()
        elif self.view.mode != "view":
            self.view.cancel_draw()
        if hasattr(self, "chk_resize_all"):
            self.chk_resize_all.setVisible(key == "resize")
            if key == "resize" and self.chk_resize_all.isChecked():
                self._resize_all_toggled(True)
        if key:
            ch = self._guide_name(self.comp, long=False) if self.comp != "background" \
                else "the image"
            self.lbl_tool.setText(ACTIVE[key].format(c=LABELS[self.comp].lower(), ch=ch)
                                  if not (key == "draw" and self.comp == "background") else
                                  "DRAWING the background: hold the left button and draw around "
                                  "the region; release to finish. Click again (or Esc) to stop.")
            self.lbl_tool.setStyleSheet(f"color: {TOOLS[key][1]}; font-weight: 700;")
            self.lbl_tool.setVisible(True)
            self.lbl_seen.setVisible(False)          # 4.0: the tool's line says it
        else:
            # 1.1: no tool on - nothing to say here (the tools' tooltips and the blue box
            # say how to start); the line comes back with a tool
            self.lbl_tool.setVisible(False)
            self.lbl_seen.setVisible(self.comp != "background")
            self.lbl_tool.setText(TOOL_HELP[None])
            self.lbl_tool.setStyleSheet("")
            self.lbl_tool.setProperty("muted", True)
            self.lbl_tool.style().unpolish(self.lbl_tool)
            self.lbl_tool.style().polish(self.lbl_tool)

    def _resize_all_toggled(self, on: bool) -> None:
        if self.tool != "resize":
            return
        self._end_live()
        live = self._live(self.comp) if self.comp != "background" else []
        if on and live:
            self._push_undo()
            self._start_live(live, self.comp)
            if getattr(self, "_live_roi", None) is not None:
                self._live_roi["all"] = True       # 4.4 (see _on_wheel)
        elif not on:
            self.set_status("Resize one cell: click it, then scroll.")

    def _on_escape(self) -> None:
        if getattr(self, "_bound_on", False):
            self.btn_bound.setChecked(False)
            self.set_status("Tracker boundary: done.")
            return
        if getattr(self, "_live_roi", None) is not None:
            self._end_live()
            self.set_status("Done - that ROI keeps its size.")
            return
        if self._link_from is not None:
            self._link_from = None
            self.set_status("Move cancelled.")
            self._refresh()
        elif self.tool == "merge" and self._merge_k is not None:     # 1.2: pick again
            self._merge_k = None
            self.selected = None
            self._refresh()
            self.set_status("Merge: start again - click the first of the two ROIs (Esc again "
                            "turns Merge off).")
        elif self.tool is not None:
            self._set_tool(None)
            self.set_status("Tool off.")

    # ========================================================= ROI lists
    def _rois(self, comp: str, t: Optional[int] = None) -> List[Optional[Roi]]:
        t = self.cur_t if t is None else t
        tracked = self.track["rois"].get(comp) if self.track is not None else None
        out = []
        for k, cell in enumerate(self.cells):
            if comp not in cell:
                out.append(None)
            elif tracked is not None and k < len(tracked[t]) and tracked[t][k] is not None \
                    and (tracked[t][k].area or _has_outline(tracked[t][k])):
                # an AND frame whose kept pixels are empty still shows where the
                # cell was followed (its outline), not the ROI as drawn
                out.append(tracked[t][k])
            else:
                out.append(cell[comp])
        return out

    def _roi_at(self, comp: str, x: float, y: float) -> Optional[int]:
        xi, yi = int(round(x)), int(round(y))
        best, best_a = None, None
        for k, r in enumerate(self._rois(comp)):
            if r is None:
                continue
            y0, x0, y1, x1 = r.bbox
            if not (y0 <= yi < y1 and x0 <= xi < x1):
                continue
            hit = r.outline if getattr(r, "outline", None) is not None else r.mask
            if hit[yi - y0, xi - x0] and (best_a is None or r.area < best_a):
                best, best_a = k, r.area
        return best

    def _cell_at(self, x: float, y: float, first: Optional[str] = None) -> Optional[int]:
        for c in ([first] if first else []) + list(COMPS):
            k = self._roi_at(c, x, y)
            if k is not None:
                return k
        return None

    def _live(self, comp: str) -> List[int]:
        return [k for k, cell in enumerate(self.cells) if comp in cell]

    # ============================================================ display
    def _refresh(self) -> None:
        comp = self.view_comp
        shown, colours = [], {}
        is_and = self._rule(comp).effective_mode() in ("and", "with")
        for k, r in enumerate(self._rois(comp)):
            if r is None:
                shown.append(_blank())
                continue
            if is_and:                       # AND: the kept (measured) pixels are shown too
                if r is self.cells[k].get(comp) and self.t0 is not None:
                    r = self._and_seed(k, comp, r)
                r.__dict__["show_kept"] = True
            r.include = k not in self.excl[comp]
            if r.include:
                colours[k] = cell_colour(k)
            shown.append(r)
        sel = self._link_from[0] if self._link_from is not None else self.selected
        self.view.set_rois(shown, self.background, sel, colours, comp=comp)
        # V2.5: tracker boundary lines (the selected cell's highlighted) and the
        # background pixels left out at this timepoint (none since V2.5: kept for old sessions)
        self.view.set_walls([ln for k in sorted(self.boundaries) for ln in self.boundaries[k]],
                            self.boundaries.get(sel, []) if isinstance(sel, int) else [])
        bgx = (self.track or {}).get("bg_excluded") or {}
        m = bgx.get(self.cur_t) if self.background is not None else None
        if m is not None and m.shape == self.background.mask.shape:
            ys, xs = np.nonzero(m)
            self.view.set_excluded_pixels(ys + self.background.bbox[0], xs + self.background.bbox[1])
        else:
            self.view.set_excluded_pixels(np.zeros(0), np.zeros(0))
        self.view.set_context([r for c in COMPS if c != comp for r in self._rois(c)
                               if r is not None])
        if hasattr(self, "_cells_gated") and (self.background is None) != self._cells_gated:
            self._sync_bg_ui()                    # a background placed (or gone) elsewhere
        self._update_badges()                     # 4.0: N x background at this timepoint
        self._update_counts()
        self._update_next()

    def _update_counts(self) -> None:
        n_cells = sum(1 for c in self.cells if c)
        parts = []
        for c in COMPS:
            live = self._live(c)
            if not live:
                continue
            chs = sorted({self.exp.channels[int(getattr(self.cells[k][c], "channel", 0))]
                          for k in live})
            n_out = len(self.excl[c] & set(live))
            note = "" if c in self.follow else "<br>   (NOT followed - add a tracking rule)"
            parts.append(f"{LABELS[c]}: {len(live)} (drawn on {'/'.join(chs)})"
                         + (f", {n_out} excluded" if n_out else "") + note)
        bg = ("automatic" if self._bg_auto else "drawn by you" if self._bg_kind == "hand"
              else (self._bg_label or "proposed") if self._bg_kind == "proposed"
              else "placed by you") if self.background is not None else "none yet"
        txt = f"<b>Cells: {n_cells}</b>"
        if parts:
            txt += "<br>" + "<br>".join(parts)
        txt += f"<br>Background region: {bg}"
        if self.t0 is not None:
            txt += f"<br>ROIs are drawn on timepoint {self.t0 + 1}"
        nb = [k for k in sorted(self.boundaries) if self.boundaries[k]]
        if nb:
            txt += ("<br>Tracker boundary lines: cell " + ", ".join(str(k + 1) for k in nb))
        # 1.1: two short lines on the page, everything on hover
        short = f"<b>Cells: {n_cells}</b>"
        many = [f"{LABELS[c].lower()} {len(self._live(c))}" for c in COMPS if self._live(c)]
        if len(many) > 1:
            short += " (" + ", ".join(many) + ")"
        short += f"  ·  background: {bg}"
        lost = [LABELS[c] for c in COMPS if self._live(c) and c not in self.follow]
        if lost:
            short += (f"<br>{', '.join(lost)}: NOT followed - add a tracking rule")
        self.lbl_counts.setText(short)
        self.lbl_counts.setToolTip(txt)
        if hasattr(self, "btn_save"):
            self.btn_save.setEnabled(n_cells > 0 and not self._busy_now())

    def _update_next(self) -> None:
        """4.0: the page header - which pages can be reached, what Next says and the
        one line of what to do now."""
        if not hasattr(self, "flow"):
            return
        busy = self._busy_now()
        n = sum(1 for c in self.cells if c)
        bg = self.background is not None
        tracked = self.track is not None
        f = self.flow
        f.set_enabled(P_START, True)
        f.set_enabled(P_DRAW, True)
        f.set_enabled(P_TRACK, (n > 0 and bg) or tracked or self._was_tracked)
        f.set_enabled(P_GRAPHS, tracked)
        f.set_done(P_START, True)
        f.set_done(P_DRAW, bg and n > 0 and (tracked or self._page > P_DRAW))
        f.set_done(P_TRACK, tracked and self._page == P_GRAPHS)
        f.set_done(P_GRAPHS, bool(self._exported))
        p = self._page
        eta = self._eta_s(n) if n else 0
        if hasattr(self, "btn_trouble"):
            self.btn_trouble.setEnabled(tracked and not busy)
        for b in (getattr(self, "btn_teach", None), getattr(self, "btn_teach2", None)):
            if b is not None:                         # 4.4: once the cells are tracked
                b.setEnabled(tracked and not busy)
        if busy:
            f.set_next(f.btn_next.text().replace("&&", "&").rstrip(" ▶") or "Next", False)
            f.set_hint("Working... see the progress bar under the image (Stop cancels).")
            return
        if p == P_DRAW:
            if tracked:
                f.set_next(f"Check {n} cell{'s' if n != 1 else ''}", True)
            else:
                f.set_next(f"Track {n} cell{'s' if n != 1 else ''}" if n else "Track cells",
                           n > 0 and bg)
            if not bg:
                msg = ("Pick the background first: look at the green squares on the image, "
                       "then press + on a dark, empty one. Or draw your own.")
            elif n == 0:
                msg = ("Now the cells: press AUTO-DETECT - or turn on Add and click each "
                       "cell.")
            elif not tracked and self._was_tracked:
                what = "the tracking rules or settings" if self._stale_rules else "the ROIs"
                msg = (f"You changed {what} - press Track {n} cells (TRACK & MEASURE again, "
                       f"about {eta} s).")
            elif not tracked:
                cells = f"{n} cell{'s' if n != 1 else ''}"
                msg = (f"{cells} outlined. Remove any you don't want, then press "
                       f"Track {cells}.")
            else:
                msg = (f"{n} cell{'s' if n != 1 else ''} tracked. Changing an outline here "
                       f"means tracking again; Check {n} cell{'s' if n != 1 else ''} shows "
                       f"the traces.")
        elif p == P_TRACK:
            f.set_next("Graphs & export", tracked)
            if not tracked and self._was_tracked:
                what = "the tracking rules or settings" if self._stale_rules else "the ROIs"
                msg = (f"You changed {what} - press TRACK & MEASURE again (about {eta} s).")
            elif not tracked:
                msg = f"Press TRACK & MEASURE (about {eta} s) to follow every cell."
            else:
                msg = ("Press ▶ Play to check the outlines follow the cells; untick the "
                       "cells you don't want in the list beside the traces.")
        else:
            left = self._queue_left()
            if left is None:
                f.set_next("Start another movie", True)
            else:
                f.set_next("Next movie" if left else "Finish the queue", True)
            if self._exported:
                msg = (f"Exported to {Path(self._exported).name}. You can keep editing and "
                       f"export again.")
            else:
                msg = ("Build the graph you want on the right, then SAVE and EXPORT... "
                       "(the export runs in the background).")
        if tracked and p in (P_TRACK, P_GRAPHS):
            warn = self.exp.step_warning(short=True)    # 4.3: the time step changes
            if warn:
                msg = warn
        f.set_next_tip(NEXT_TIPS.get(p, "") + (
            f" About {eta} s for this movie." if p == P_DRAW and n and not tracked else ""))
        f.set_hint(msg)
        self._guide_soon()                            # 4.4: its steps follow the work

    def _queue_left(self) -> Optional[int]:
        """Movies still to do in the queue after this one (None: not in a queue)."""
        bq = self._queue()
        try:
            if bq is None or bq.position(self.exp.nd2_path) is None:
                return None
            return len([it for it in bq.items() if it["status"] == "todo" and
                        _same_path_key(it["nd2"]) != _same_path_key(self.exp.nd2_path)])
        except Exception:                                          # noqa: BLE001
            return None

    def _rules_opened(self) -> None:
        """V3.0: the tracking rules were looked at."""
        if not self._rules_seen:
            self._rules_seen = True
            QTimer.singleShot(0, self._update_next)

    def _rules_note(self) -> None:
        """V3.0: the active rules, shown after the folded rules box's title."""
        if getattr(self, "rules_box", None) is not None:
            ch = list(self.exp.channels)
            W.set_fold_note(self.rules_box,
                            "; ".join(self._rule_short(r) for r in self.rules.values()),
                            "; ".join(r.display_text(ch) for r in self.rules.values()))

    def _rule_short(self, r: TrackRule) -> str:
        """'nucleus: GFP + Cy5' - a rule in a few words (the folded rules title)."""
        ch = list(self.exp.channels)
        nm = lambda i: ch[i] if 0 <= i < len(ch) else "?"          # noqa: E731
        m = r.effective_mode()
        what = LABELS.get(r.comp, r.comp).lower()
        if m == HELP:
            return f"{what}: {nm(int(r.a))} + " + " + ".join(nm(h) for h in r.helper_list())
        if m == "only":
            return f"{what}: {nm(int(r.a))}"
        return f"{what}: {nm(int(r.a))} {MODE_LABELS[m]} {nm(int(r.b))}"

    # 4.0: the pages
    def _set_step(self, k: int) -> None:
        """Before 4.0 the step bar; now only the rules note (kept for callers)."""
        self._rules_note()

    def _show_page(self, k: int) -> None:
        """Show page k (P_DRAW, P_TRACK, P_GRAPHS): only its controls are on screen."""
        if not getattr(self, "_pages", None):
            return
        k = int(min(max(P_DRAW, k), P_GRAPHS))
        old = getattr(self, "_page", P_DRAW)
        self._page = k
        for i, w in self._pages.items():
            if i != k:
                w.setVisible(False)
        self._pages[k].setVisible(True)
        # Graphs & export: the graph builder (right) gets the room
        self._side_scroll.setMinimumWidth(250 if k == P_GRAPHS else 285 if k == P_TRACK
                                          else 360)
        if old != k or k != P_DRAW:                   # 3 / 4 narrow: image + right panel
            QTimer.singleShot(0, self._narrow_side)
        for ms in (0, 150, 400):
            QTimer.singleShot(ms, self._keep_width)
        self.flow.set_page(k)
        if hasattr(self, "traces"):
            if k == P_GRAPHS and getattr(self, "_graphs_dirty", True):
                self._sync_graphs()                 # (first: it sets the panel's width)
            self._dock_for_page(k)
        if k != P_DRAW and old == P_DRAW:
            self._end_bg_choice()                   # the proposals leave the image
            if self.tool is not None:
                self._set_tool(None)
        elif k == P_DRAW and old != P_DRAW:
            self._sync_bg_ui()
        if k != P_TRACK and getattr(self, "_bound_on", False):
            self.btn_bound.setChecked(False)
        self._rules_note()
        self._update_next()

    def _goto_step(self, k: int, user: bool = False) -> None:
        """Before 4.0: the five steps (Rules, ROIs, Track, Check, Export) - now their
        pages (Rules and ROIs: Draw; Track and Check: Track & check; Export: Graphs &
        export)."""
        if not (0 <= k < len(OLD_STEP_PAGE)):
            return
        if user and k == 0:
            W.set_folded(self.rules_box, False)     # 'Rules': the rules box opens
            self._rules_opened()
        self._show_page(OLD_STEP_PAGE[k])

    def _flow_back(self) -> None:
        """'◀ Back': the page before; on Draw, the start window."""
        if self._page <= P_DRAW:
            self._go_back()
        else:
            self._show_page(self._page - 1)

    def _flow_page(self, k: int) -> None:
        if k == P_START:
            self._go_back()
        else:
            self._show_page(k)

    def _flow_next(self) -> None:
        """'Next ▶': Draw -> track (or check), Track & check -> Graphs & export,
        Graphs & export -> the next movie (or the start window)."""
        if self._busy_now():
            return
        if self._page == P_DRAW:
            if self.track is not None:
                self._show_page(P_TRACK)
                return
            self._show_page(P_TRACK)
            self._track()
        elif self._page == P_TRACK:
            if self.track is not None:
                self._show_page(P_GRAPHS)
        else:
            if self._queue_left() is None:
                self._go_back()
            else:
                self._next_movie(skip=False)

    def _fold_toggled(self, on: bool) -> None:
        """V2.9 'Fold finished steps' (1.1: the steps are pages - only the setting is
        kept, for older versions)."""
        self.settings.ui_fold_steps = bool(on)
        save_settings(self.settings)

    def _eta_s(self, n: int) -> int:
        T = self.exp.n_timepoints
        n_roi = sum(len(c) for c in self.cells)
        n_mito = len(self._live("mito"))
        return int(np.ceil(T * (0.05 + 0.006 * n_roi + 0.025 * n_mito))) + 1

    # ============================================================= clicks
    def _on_point(self, x: float, y: float, shift: bool) -> None:
        if self._busy_now():
            self.set_status("Please wait - a job is running (see the bar under the image).")
            return
        self._end_live()                           # the previous one is settled
        if self._link_from is not None:
            k, comp = self._link_from
            self._link_from = None
            self._move(k, comp, self._cell_at(x, y))
            return
        if self._bound_on and self._bound_k is None:      # V2.5: which cell's boundary
            self._boundary_pick(x, y)
            return
        if self.tool == "draw":
            return
        if self.tool is None:
            k = self._cell_at(x, y, self.view_comp)
            if k is None:
                self.set_status("Nothing here. To add an ROI: turn on ADD (Draw page).")
                return
            self._select(k)
            have = ", ".join(LABELS[c].lower() for c in COMPS if c in self.cells[k])
            self.set_status(f"Cell {k + 1} ({have}). Include / exclude it in the list beside "
                            f"the traces; right-click it for more.")
            return
        if self.comp == "background":
            self._place_background(x, y)
            return
        comp = self.comp
        k = self._roi_at(comp, x, y)
        if self.tool == "resize":
            if not self._ensure_t0():              # ROIs are drawn on one timepoint
                return
            if k is None:
                self.set_status(f"Click on a {LABELS[comp].lower()} ROI, then scroll to resize it.")
                return
            if self.chk_resize_all.isChecked():
                self._resize_all_toggled(True)
                return
            self._push_undo()
            self._select(k)
            self._start_live([k], comp)
            return
        if self.tool == "extend":
            if not self._ensure_t0():
                return
            if k is not None:                      # pick the cell to add to
                self._extend_k = k
                self._select(k)
                self.set_status(f"Adding to cell {k + 1}'s {LABELS[comp].lower()}: click where "
                                f"it continues (outside its outline).")
                return
            if self._extend_k is None or comp not in self.cells[self._extend_k]:
                self.set_status(f"First click the {LABELS[comp].lower()} ROI you want to add to.")
                return
            self._extend_click(self._extend_k, comp, x, y)
            return
        if self.tool == "merge":                   # 1.2: two ROIs -> one cell
            if self._ensure_t0():
                self._merge_click(k, comp, x, y)
            return
        if self.tool == "add":
            if k is not None:
                self._select(k)
                self.set_status(f"That is cell {k + 1}'s {LABELS[comp].lower()} already. To "
                                f"redraw it, Remove it first.")
                return
            self._add_click(x, y)
        elif self.tool == "remove":
            if k is None:
                other = self._cell_at(x, y)
                self.set_status(f"No {LABELS[comp].lower()} there." +
                                (f" (That is part of cell {other + 1} - switch Compartment to "
                                 f"remove another kind of ROI.)" if other is not None else ""))
                return
            self._remove(k, comp)

    def _on_context(self, x: float, y: float, _k: int) -> None:
        if self._busy_now():
            return
        menu = QMenu(self)
        comp = self.view_comp
        k = self._roi_at(comp, x, y)
        if k is not None:
            lab = LABELS[comp].lower()
            menu.addAction(f"Cell {k + 1}: move this {lab} to another cell...",
                           lambda: self._start_move(k, comp))
            menu.addAction(f"Cell {k + 1}: make this {lab} a cell of its own",
                           lambda: self._move(k, comp, None))
            menu.addAction(f"Remove this {lab}", lambda: self._remove(k, comp))
            menu.addAction(f"Select cell {k + 1}", lambda: self._select(k))
            if self.track is not None:
                menu.addAction(f"ROI troubleshooter for cell {k + 1}...",
                               lambda: (self._select(k), self._troubleshoot(k, comp)))
        else:
            if self.comp != "background" and self.background is not None:
                menu.addAction(f"Add a {LABELS[self.comp].lower()} here",
                               lambda: self._add_click(x, y))
            menu.addAction("Put the background region here",
                           lambda: self._place_background(x, y))
        kb = self._cell_at(x, y) if k is None else k
        if kb is not None and self.boundaries.get(kb):
            menu.addAction(f"Remove cell {kb + 1}'s tracker boundary lines",
                           lambda: self._remove_boundary(kb))
        menu.exec(QCursor.pos())

    def _start_move(self, k: int, comp: str) -> None:
        self._link_from = (k, comp)
        self._refresh()
        self.set_status(f"Now click the cell this {LABELS[comp].lower()} belongs to - or an "
                        f"empty spot to make it a cell of its own. Esc cancels.")

    def _ensure_t0(self) -> bool:
        if self.t0 is not None and self.cur_t != self.t0:
            self._stop_play()
            self.slider.setValue(self.t0 + 1)
            self.set_status(f"ROIs are drawn on timepoint {self.t0 + 1}, so the image went "
                            f"back there. Click again.")
            return False
        return True

    def _add_click(self, x: float, y: float) -> None:
        if self.comp == "background" or not self._ensure_t0():
            return
        self._stop_play()
        comp = self.comp
        ch, seen = int(self._rule(comp).a), self._guide_name(comp, long=False)
        nuclei = [c["nucleus"] for c in self.cells if "nucleus" in c]
        expect = None
        if nuclei and comp == "nucleus":
            expect = float(np.median([r.area for r in nuclei])) * self.exp.um_per_px ** 2
        self.set_status(f"Drawing {LABELS[comp].lower()} on {seen}...")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            plane = self._guide(comp)              # the rule's image (channel A, or A + B)
            roi = draw_at(comp, plane, y, x, self.exp.um_per_px, self.settings, nuclei, expect)
        except Exception as exc:                                  # noqa: BLE001
            roi = None
            self.set_status(f"Could not draw there ({exc}).")
        finally:
            QApplication.restoreOverrideCursor()
        if roi is None:
            self.set_status(f"No clear {LABELS[comp].lower()} at that spot on {seen}. Click "
                            f"nearer its middle, check the tracking rule (Tracking rules), or "
                            f"use Draw by hand.")
            return
        roi.channel = ch
        k = self._add_roi(roi, comp, "drawn at your click")
        if k is not None:
            note = self.lbl_status.text().replace(chr(0x200B), "")
            gate = self._gate_note(k, comp)
            self._start_live([k], comp, (gate + "  " + note) if gate else note)

    # ======================================================== auto-select
    def _auto_select(self) -> None:
        if self._busy_now() or self.comp == "background":
            return
        self._show_page(1)                              # 1.1: its slider is on that page
        self._stop_play()
        if self.t0 is not None and self.cur_t != self.t0:
            self.slider.setValue(self.t0 + 1)              # ROIs live on one timepoint
        comp = self.comp
        nuclei = [c["nucleus"] for c in self.cells if "nucleus" in c]
        seeds = [c["nucleus"] for c in self.cells if "nucleus" in c and comp not in c]
        taken = [c[comp] for c in self.cells if comp in c]
        self._auto_ch, self._auto_t = int(self._rule(comp).a), self.cur_t
        self._auto_det = None
        self._start(FuncJob(auto_select, self._guide(comp), comp,
                            self.exp.um_per_px, self.settings, nuclei, taken, seeds),
                    self._on_auto_done,
                    f"Detecting {LABELS[comp].lower()} ROIs on "
                    f"{self._guide_name(comp, long=False)}...")

    # ============================================== V3.0 trained auto-detect
    def _fill_detectors(self) -> None:
        """One button per trained auto-detect of yours that fits this movie's channels."""
        from .. import detectors as DT
        while self._det_lay.count():
            it = self._det_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        try:
            dets = DT.listing(list(self.exp.channels))
        except Exception:                                          # noqa: BLE001
            dets = []
        for d in dets:
            tip = (f"{d.rule_text()}\n{d.score_text()}\nSets the {LABELS.get(d.comp, d.comp).lower()} "
                   f"rule to: using {d.main}" + (f", helped by {' + '.join(d.helpers)}"
                                                if d.helpers else "")
                   + f".\nTrained {d.created[:10]} on {len(d.trained_on)} of your movie(s).")
            b = W.button(f"★  {d.name}", lambda _c=False, d=d: self._use_detector(d),
                         f"AUTO-DETECT with your trained '{d.name}'\n{tip}")
            b.setStyleSheet("QPushButton { text-align: left; padding-left: 10px; }")
            from PySide6.QtWidgets import QSizePolicy
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)   # never widens the panel
            b.setMinimumWidth(60)
            self._det_lay.addWidget(b)
        self.det_box.setVisible(bool(dets))
        # 1.1: a newly trained auto-detect - show its button
        if self._n_detectors is not None and len(dets) > self._n_detectors:
            self._show_page(1)
        self._n_detectors = len(dets)

    def _use_detector(self, det) -> None:
        """A trained auto-detect: the full preset - its compartment's rule becomes its main
        channel + helpers, then it picks the cells with its learned rule."""
        if self._busy_now():
            return
        names = list(self.exp.channels)
        if not det.fits(names):
            self.set_status(f"'{det.name}' needs the channels {', '.join(det.channels())}.")
            return
        a = names.index(det.main)
        hs = tuple(names.index(h) for h in det.helpers if h in names)
        new = TrackRule(det.comp, a, HELP, -1, hs) if hs else TrackRule(det.comp, a)
        cur = list(self.rules.values())
        if any(r.comp == det.comp for r in cur):
            cur = [new if r.comp == det.comp else r for r in cur]
        else:
            cur = [new] + cur
        if self._rules_key() != tuple((r.comp, int(r.a), r.effective_mode(), -1,
                                       tuple(r.helper_list())) for r in cur):
            self._set_rules(cur)
        i = self.cmb_comp.findData(det.comp)
        if i >= 0:
            self.cmb_comp.setCurrentIndex(i)
        self._show_page(1)
        self._stop_play()
        if self.t0 is not None and self.cur_t != self.t0:
            self.slider.setValue(self.t0 + 1)
        comp = det.comp
        taken = [c[comp] for c in self.cells if comp in c]
        self._auto_ch, self._auto_t = a, self.cur_t
        self._auto_det = det
        from .. import detectors as DT
        self._start(FuncJob(DT.detect, self._load_frame(self.cur_t), names, det,
                            self.exp.um_per_px, taken),
                    self._on_auto_done, f"'{det.name}' is picking cells...")

    def _train_detector(self) -> None:
        """Open the training window (your runs -> a named auto-detect)."""
        if self._busy_now():
            return
        from .traindlg import TrainDialog
        r = self._rule("nucleus")
        names = list(self.exp.channels)
        hs = [names[h] for h in r.helper_list() if h < len(names)] if \
            r.effective_mode() == HELP else []
        d = TrainDialog(self, names, names[int(r.a)] if 0 <= int(r.a) < len(names) else names[0], hs)
        d.exec()
        self._fill_detectors()

    def _on_auto_done(self, rois) -> None:
        self._busy(False)
        self.progress.reset("Auto-detect finished.")
        comp = self.comp
        self._push_undo()
        gated = 0
        need = float(getattr(self.settings, "gate_snr", 5.0))
        det, self._auto_det = self._auto_det, None
        if det is not None:                             # V3.0: its own learned rule decides
            self._detector_used = det
        cands = []
        for r in rois:
            r.channel = self._auto_ch
            snr = None if det is not None else self._gate(comp, r, self._auto_t)
            if snr is not None and not (np.isfinite(snr) and snr >= need):
                gated += 1
                continue
            cands.append(r)
        skipped = ""
        if gated and self._rule(comp).effective_mode() == HELP:
            skipped = (f" Skipped {gated} without {self._helper_names(comp)} signal (helper "
                       f"channel: signal-to-noise below {need:g}) - click them by hand if you "
                       f"want them.")
        elif gated:
            b = self.exp.channels[int(self._rule(comp).b)]
            skipped = (f" Skipped {gated} without {b} signal (IF rule: signal-to-noise below "
                       f"{need:g}) - click them by hand if you want them.")
        # V2.5: brightest first (mean inside the ROI minus the background, on the image
        # they were detected on, at this timepoint) - the slider drops the dimmest
        bright = self._auto_brightness(comp, cands, self._auto_t)
        order = sorted(range(len(cands)), key=lambda i: -bright[i])
        self._auto_batch = dict(comp=comp, cands=[cands[i] for i in order],
                                bright=[bright[i] for i in order],
                                base=[dict(c) for c in self.cells], t0=self.t0,
                                skipped=skipped, placed=[])
        added = self._auto_apply(len(cands))
        if not added:
            self._auto_batch = None
            self.auto_row.hide()
            self._undo_stack.pop()
            self._undo_state()
            self.set_status((f"'{det.name}' picked no further cells here - "
                             if det is not None else
                             f"Auto-detect found no further well-defined {LABELS[comp].lower()} "
                             f"ROIs - ") + "add the rest by clicking." + skipped)
            self._refresh()
            return
        for _k in range(added):                        # 1.1: found by AUTO-DETECT
            self._emit("roi_added", nd2=str(self.exp.nd2_path), manual=False,
                       n_cells=self._n_cells())
        self._outline_steps, self._outline_sessions = 0, 0     # 4.4: outlines as found
        self.sl_auto.blockSignals(True)
        self.sl_auto.setRange(1, len(cands))
        self.sl_auto.setValue(len(cands))
        self.sl_auto.blockSignals(False)
        self.auto_row.show()
        self._auto_label()
        if det is not None:
            self.set_status(f"'{det.name}' picked {added} cells (its learned rule: "
                            f"{det.rule_text()}) Check them; move the slider under AUTO-DETECT to "
                            f"keep only the brightest; Undo takes all of them back.")
            return
        self.set_status(f"Auto-detect added {added} {LABELS[comp].lower()} ROIs (clearly "
                        f"above background, normal size and shape, separate). Move the slider "
                        f"under AUTO-DETECT to keep only the brightest; remove any you don't "
                        f"want, Add the ones it skipped; Undo takes all of them back."
                        + skipped)

    def _auto_brightness(self, comp: str, rois, t: int) -> List[float]:
        """Mean of the detection image inside each ROI minus the background region's
        mean on the same image, at timepoint t (the auto-detect slider's order)."""
        plane = self._guide(comp, t)
        bg = 0.0
        if self.background is not None:
            y0, x0, y1, x1 = self.background.bbox
            v = plane[y0:y1, x0:x1][self.background.mask]
            bg = float(v.astype(np.float64).mean()) if v.size else 0.0
        out = []
        for r in rois:
            y0, x0, y1, x1 = r.bbox
            v = plane[y0:y1, x0:x1][r.mask]
            out.append(float(v.astype(np.float64).sum() / v.size) - bg if v.size else -np.inf)
        return out

    def _auto_apply(self, n: int) -> int:
        """Put the n brightest auto-detected ROIs in (on top of the cells as they
        were before AUTO-DETECT). Returns how many were placed."""
        B = self._auto_batch
        if B is None:
            return 0
        self._auto_applying = True
        try:
            self.cells = [dict(c) for c in B["base"]]
            placed = []
            for r in B["cands"][:int(n)]:
                if self._place_roi(copy.copy(r), B["comp"]) is not None:
                    placed.append(r)
            B["placed"] = placed
            self.t0 = B["t0"] if B["t0"] is not None or not placed else self.cur_t
            self._structure_changed()
        finally:
            self._auto_applying = False
        return len(placed)

    def _auto_label(self) -> None:
        B = self._auto_batch
        if B is None:
            return
        n, m = self.sl_auto.value(), len(B["cands"])
        cut = B["bright"][n - 1] if 0 < n <= m else 0.0
        self.lbl_auto.setText(f"Keep the {n} brightest of {m} found  (slide left: fewer)")
        self.lbl_auto.setToolTip(f"{len(B['placed'])} placed. Slide left to drop the dimmest. "
                                 f"The dimmest one kept: {cut:.0f} counts above background "
                                 f"(mean inside the ROI minus the background, on the image "
                                 f"the cells were detected on).")

    def _auto_keep(self, n: int) -> None:
        if self._auto_batch is None or self._busy_now():
            return
        self._auto_apply(int(n))
        self._auto_label()
        self.set_status(f"Auto-detect: keeping the {int(n)} brightest of "
                        f"{len(self._auto_batch['cands'])} found.")

    def _place_roi(self, roi: Roi, comp: str):
        """Put an ROI in (trimmed off other cells, linked to its cell). (cell, kept) or None."""
        others = [c[comp] for c in self.cells if comp in c]
        ch = getattr(roi, "channel", 0)
        roi2, frac = cut_overlaps(roi, others)
        if roi2 is None or frac < 0.3:
            return None
        roi2.channel, roi2.kind = ch, comp
        roi2.source = getattr(roi, "source", "manual") or "manual"
        k = link_cell(self.cells, roi2, comp, self.exp.um_per_px)
        if k < 0:
            self.cells.append({comp: roi2})
            k = len(self.cells) - 1
        else:
            self.cells[k][comp] = roi2
        return k, frac

    def _add_roi(self, roi: Roi, comp: str, how: str) -> Optional[int]:
        others = [c[comp] for c in self.cells if comp in c]
        ch = getattr(roi, "channel", 0)
        roi2, frac = cut_overlaps(roi, others)
        if roi2 is None or frac < 0.3:
            k = self._roi_at(comp, *roi.centroid[::-1])
            who = f"cell {k + 1}'s" if k is not None else "another cell's"
            self.set_status(f"That spot is already covered by {who} {LABELS[comp].lower()}. "
                            f"Click a different cell, or Remove that one first.")
            return None
        roi2.channel, roi2.kind, roi2.source = ch, comp, "manual"
        k = link_cell(self.cells, roi2, comp, self.exp.um_per_px)
        self._push_undo()
        if k < 0:
            self.cells.append({comp: roi2})
            k = len(self.cells) - 1
            where = f"new cell {k + 1}"
        else:
            had = ", ".join(LABELS[c].lower() for c in COMPS if c in self.cells[k])
            self.cells[k][comp] = roi2
            where = f"cell {k + 1} (it sits on that cell's {had})"
        if self.t0 is None:
            self.t0 = self.cur_t
        self.selected = k
        self._structure_changed()
        trimmed = "" if frac > 0.98 else f" Trimmed where it touched other cells ({frac:.0%} kept)."
        self._emit("roi_added", nd2=str(self.exp.nd2_path), manual=True, n_cells=self._n_cells())
        self.set_status(f"{LABELS[comp]} added to {where}, {how}.{trimmed} Wrong cell? "
                        f"Right-click it. Wrong shape? Undo, then Draw by hand.")
        return k

    # ===================================================== scroll to resize
    def _start_live(self, ks: List[int], comp: str, note: str = "") -> None:
        """These cells' ROIs (one, or all of the compartment) are 'live': the mouse
        wheel redraws them bigger / smaller from the image (12 % of area per notch,
        no limit either way)."""
        entries = []
        for k in ks:
            base = self.cells[k].get(comp)
            if base is None:
                continue
            entries.append(dict(k=k, ch=int(self._rule(comp).a), base=base, steps=0))
        if not entries:
            return
        self._live_roi = dict(comp=comp, entries=entries, changed=False)
        self.view.wheel_adjust = True
        who = (f"cell {entries[0]['k'] + 1}'s {LABELS[comp].lower()}" if len(entries) == 1
               else f"all {len(entries)} {LABELS[comp].lower()} ROIs")
        self.set_status((note + "  " if note else "") +
                        f"SCROLL to make {who} bigger (up) or smaller (down) - as far as you "
                        f"like, redrawn from the image each step. Click on, or Esc, when it is "
                        f"right.")

    def _end_live(self) -> None:
        if getattr(self, "_live_roi", None) is not None:
            self._live_roi = None
            self.view.wheel_adjust = False

    def _on_wheel(self, steps: int) -> None:
        L = getattr(self, "_live_roi", None)
        if L is None or self._busy_now():
            self.view.wheel_adjust = False
            return
        comp = L["comp"]
        um, k_mito = self.exp.um_per_px, float(getattr(self.settings, "mito_k", 3.0))
        many = len(L["entries"]) > 1
        if many:
            QApplication.setOverrideCursor(Qt.WaitCursor)
        changed, total, base_total = 0, 0.0, 0.0
        try:
            for e in L["entries"]:
                k = e["k"]
                if comp not in self.cells[k]:
                    continue
                want = e["steps"] + int(steps)
                others = [c[comp] for j, c in enumerate(self.cells) if j != k and comp in c]
                nucleus = self.cells[k].get("nucleus") if comp != "nucleus" else None
                plane = self._guide(comp)          # the rule's image (cached per frame)
                new = resize_roi(plane, e["base"], comp, want, um, others, nucleus, k_mito)
                if new is None or not new.area:
                    continue
                new.channel, new.kind, new.source = e["ch"], comp, "manual"
                self.cells[k][comp] = new
                e["steps"] = want
                changed += 1
                total += _region(new).area * um * um
                base_total += _region(e["base"]).area * um * um
        finally:
            if many:
                QApplication.restoreOverrideCursor()
        if not changed:
            self.set_status("It cannot get any " + ("bigger" if steps > 0 else "smaller") +
                            " here.")
            return
        if not L["changed"]:
            L["changed"] = True
            self._structure_changed()              # tracked results no longer match
            if L.get("all"):                       # 4.4: one 'Resize all' after AUTO-DETECT
                self._outline_sessions += 1        # can be taught (how many notches)
        if L.get("all") and self._outline_steps is not None:
            st = {e["steps"] for e in L["entries"]}
            self._outline_steps = st.pop() if self._outline_sessions == 1 and len(st) == 1 \
                else None
        self._mark_dirty()                         # saved a moment after the last notch
        self._refresh()
        x = total / max(base_total, 1e-9)
        if many:
            self.set_status(f"{changed} {LABELS[comp].lower()} ROIs redrawn (mean "
                            f"{total / changed:.0f} um2, x{x:.2f} of where you started). Keep "
                            f"scrolling, or click / Esc when they are right.")
        else:
            k = L["entries"][0]["k"]
            self.set_status(f"Cell {k + 1}'s {LABELS[comp].lower()}: {total:.0f} um2 (x{x:.2f} "
                            f"of where you started). Keep scrolling, or click on / Esc when it "
                            f"is right.")

    # ================================================ split / add to cell
    def _on_stroke(self, points) -> None:
        """Split: the line drawn cuts the ROI it crosses into two cells."""
        if self.tool != "split" or self.comp == "background" or self._busy_now():
            return
        if not self._ensure_t0():
            return
        comp = self.comp
        hits: Dict[int, int] = {}
        step = max(1, len(points) // 60)
        for x, y in points[::step]:
            k = self._roi_at(comp, x, y)
            if k is not None:
                hits[k] = hits.get(k, 0) + 1
        if not hits:
            self.set_status(f"That line does not cross a {LABELS[comp].lower()} ROI - draw it "
                            f"across the one to cut.")
            return
        k = max(hits, key=hits.get)
        parts = split_roi(self.cells[k][comp], points, self.exp.um_per_px)
        if parts is None:
            self.set_status(f"The line must cut cell {k + 1}'s {LABELS[comp].lower()} into two "
                            f"real pieces - draw it right across.")
            return
        self._push_undo()
        a, b = parts
        others = [r for c, r in self.cells[k].items() if c != comp]
        # the cell keeps the part that holds its other compartments (e.g. its nucleus)
        if sum(_overlap_px(b, r) for r in others) > sum(_overlap_px(a, r) for r in others):
            a, b = b, a
        self.cells[k][comp] = a
        self.cells.append({comp: b})
        nk = len(self.cells) - 1
        if k in self.excl[comp]:
            self.excl[comp].add(nk)
        self.selected = nk
        self._structure_changed()
        self._emit("roi_added", nd2=str(self.exp.nd2_path), manual=True, n_cells=self._n_cells())
        self.set_status(f"Cell {k + 1}'s {LABELS[comp].lower()} split in two: cell {k + 1} and "
                        f"new cell {nk + 1}. Draw another line to split more; Undo takes it back.")

    def _extend_click(self, k: int, comp: str, x: float, y: float) -> None:
        ch = int(self._rule(comp).a)
        plane = self._guide(comp)                   # the rule's image
        others = [c[comp] for j, c in enumerate(self.cells) if j != k and comp in c]
        nucleus = self.cells[k].get("nucleus") if comp != "nucleus" else None
        old = self.cells[k][comp]
        new = extend_roi(plane, old, comp, y, x, self.exp.um_per_px, others, nucleus,
                         float(getattr(self.settings, "mito_k", 3.0)))
        if new is None or _region(new).area <= _region(old).area:
            self.set_status("Nothing to add there (already inside, or another cell's). Click "
                            "just outside the outline where the cell continues.")
            return
        self._push_undo()
        new.channel, new.kind, new.source = ch, comp, "manual"
        self.cells[k][comp] = new
        um2 = self.exp.um_per_px ** 2
        self._structure_changed()
        self._select(k)
        self.set_status(f"Added {(_region(new).area - _region(old).area) * um2:.0f} um2 to cell "
                        f"{k + 1}'s {LABELS[comp].lower()} (now {_region(new).area * um2:.0f} "
                        f"um2). Click more parts, or Undo.")

    # ===================================================== 1.2 merge
    def _merge_click(self, k: Optional[int], comp: str, x: float, y: float) -> None:
        """Merge: the first click picks a cell, the second the ROI to join to it."""
        lab = LABELS[comp].lower()
        first = self._merge_k
        if first is not None and not (0 <= first < len(self.cells)
                                      and comp in self.cells[first]):
            first = self._merge_k = None              # (undone, or another compartment)
        if k is None:
            other = self._cell_at(x, y)
            self.set_status(f"No {lab} ROI there - click inside one." +
                            (f" (That is part of cell {other + 1} - switch Compartment to "
                             f"merge another kind of ROI.)" if other is not None else "") +
                            (f" Cell {first + 1} is picked: click the {lab} next to it."
                             if first is not None else ""))
            return
        if first is None:
            self._merge_k = k
            self._select(k)
            self.set_status(f"Merging: cell {k + 1}'s {lab} picked. Now click the {lab} next "
                            f"to it that is part of the same cell (Esc: pick again).")
            return
        if k == first:
            self.set_status(f"That is cell {k + 1} itself - click the other {lab}, the one next "
                            f"to it.")
            return
        self._merge(first, k, comp)

    def _merge(self, k1: int, k2: int, comp: str) -> bool:
        """Join cell k2 to cell k1 (k1 keeps its number; k2 is removed). The ROIs of
        compartment comp become one (roimerge.merge_cells: the gap between them filled,
        no pixel of a third cell taken); so do the cells' other compartments both have,
        and one only k2 has comes along. Tracking is cleared: TRACK & MEASURE again."""
        from .. import roimerge as RM
        lab = LABELS[comp].lower()
        third = [c for j, c in enumerate(self.cells) if j not in (k1, k2) and c]
        new, why, info = RM.merge_cells(self.cells[k1], self.cells[k2], comp,
                                        self.exp.um_per_px, (self.exp.height, self.exp.width),
                                        third)
        if new is None:
            reason, c = why
            if c != comp:
                msg = (f"Cell {k1 + 1} and cell {k2 + 1} each have a {LABELS[c].lower()}, and "
                       f"those are not next to each other - one cell holds one "
                       f"{LABELS[c].lower()}. Remove one of them first (or right-click it > "
                       f"make it a cell of its own).")
            elif reason == RM.BLOCKED:
                msg = (f"Another cell lies between these two {lab} ROIs - they cannot be "
                       f"joined without taking its pixels.")
            else:
                msg = (f"These two ROIs are not next to each other - only ROIs that touch or "
                       f"nearly touch (up to {RM.MAX_GAP_UM:g} µm apart) can be merged.")
            self.set_status(msg + f" Click another {lab} next to cell {k1 + 1}, or Esc to "
                                  f"start again.")
            return False
        self._push_undo()
        self.cells[k1] = new
        self.cells[k2] = {}                            # cell k2 is gone (numbers stay)
        for c in list(self.excl):
            was_out = k2 in self.excl[c]
            self.excl[c].discard(k2)
            why2 = self._gate_why.setdefault(c, {}).pop(k2, None)
            if c in info["moved"] and was_out:         # came from k2: its choice comes too
                self.excl[c].add(k1)
                if why2:
                    self._gate_why[c][k1] = why2
        self.boundaries.pop(k2, None)                  # its tracker boundary lines go with it
        self._merge_k = None
        self.selected = k1
        self._structure_changed()
        # a cell fewer (not a new hand-drawn ROI): listeners count it as a removal
        self._emit("roi_removed", nd2=str(self.exp.nd2_path), n_cells=self._n_cells(),
                   merged=True)
        um2 = self.exp.um_per_px ** 2
        filled = sum(max(0, v) for v in info["added_px"].values()) * um2
        also = [LABELS[c].lower() for c in info["merged"] if c != comp]
        moved = [LABELS[c].lower() for c in info["moved"]]
        self.set_status(f"Cell {k2 + 1}'s {lab} joined to cell {k1 + 1}: one ROI now "
                        f"({filled:.0f} um2 filled between them)."
                        + (f" Their {' and '.join(also)} joined too." if also else "")
                        + (f" Cell {k2 + 1}'s {' and '.join(moved)} now belongs to cell "
                           f"{k1 + 1}." if moved else "")
                        + " Press TRACK & MEASURE again to follow it; Undo takes it back.")
        return True

    def _on_polygon(self, points) -> None:
        if self.tool != "draw":
            return
        comp = self.comp if self.comp != "background" else "nucleus"
        if not self._ensure_t0():
            QTimer.singleShot(0, self.view.start_polygon)
            return
        ch = int(self._rule(comp).a)
        nuclei = [c["nucleus"] for c in self.cells if "nucleus" in c]
        roi = from_outline(comp, points, (self.exp.height, self.exp.width),
                           self._guide(comp), self.exp.um_per_px, nuclei,
                           float(getattr(self.settings, "mito_k", 3.0)))
        gate = ""
        if roi is None:
            self.set_status("That outline was empty - nothing added.")
        else:
            roi.channel = ch
            k = self._add_roi(roi, comp, "drawn by hand")
            gate = self._gate_note(k, comp) if k is not None else ""
            if gate:
                gate = gate + "  " + self.lbl_status.text().replace(chr(0x200B), "")
                self.set_status(gate)
        if self.tool == "draw":
            def again() -> None:
                self.view.start_polygon()
                if gate:                          # the IF warning stays on show
                    self.set_status(gate)
            QTimer.singleShot(0, again)

    def _remove(self, k: int, comp: str) -> None:
        if comp not in self.cells[k]:
            return
        self._push_undo()
        self.cells[k].pop(comp, None)
        self.excl[comp].discard(k)
        if not any(self.cells):
            self.t0 = None
        self.selected = None
        self._structure_changed()
        self._emit("roi_removed", nd2=str(self.exp.nd2_path), n_cells=self._n_cells())
        self.set_status(f"Removed cell {k + 1}'s {LABELS[comp].lower()}. Undo brings it back.")

    def _move(self, k: int, comp: str, target: Optional[int]) -> None:
        if comp not in self.cells[k]:
            return
        if target == k:
            self.set_status("That is the same cell - nothing changed.")
            self._refresh()
            return
        if target is not None and comp in self.cells[target]:
            self.set_status(f"Cell {target + 1} already has a {LABELS[comp].lower()}. Remove "
                            f"it first if this one should replace it.")
            self._refresh()
            return
        self._push_undo()
        roi = self.cells[k].pop(comp)
        was_out = k in self.excl[comp]
        self.excl[comp].discard(k)
        gate_why = self._gate_why.setdefault(comp, {}).pop(k, None)   # IF exclusion moves too
        if target is None:
            self.cells.append({comp: roi})
            target = len(self.cells) - 1
            msg = f"is now a cell of its own (cell {target + 1})"
        else:
            self.cells[target][comp] = roi
            msg = f"now belongs to cell {target + 1}"
        if was_out:
            self.excl[comp].add(target)
            if gate_why:
                self._gate_why[comp][target] = gate_why
        self.selected = target
        self._structure_changed()
        self.set_status(f"The {LABELS[comp].lower()} {msg}. Undo takes it back.")

    def _set_include(self, comp: str, k: int, on: bool) -> None:
        if not (0 <= k < len(self.cells)) or comp not in self.cells[k]:
            return
        if on == (k not in self.excl[comp]):
            return
        self._push_undo()
        (self.excl[comp].discard if on else self.excl[comp].add)(k)
        self._gate_why.setdefault(comp, {}).pop(k, None)   # your choice now
        self.selected = k
        self._mark_dirty()
        self._refresh()
        self._sync_traces()
        self.set_status(f"Cell {k + 1}'s {LABELS[comp].lower()}: "
                        f"{'INCLUDED' if on else 'EXCLUDED'} (only this compartment).")

    def _include_all(self, on: bool) -> None:
        comp = self.view_comp
        live = self._live(comp)
        if not live:
            return
        self._push_undo()
        self.excl[comp] = set() if on else set(live)
        self._gate_why[comp] = {}
        self._mark_dirty()
        self._refresh()
        self._sync_traces()
        self.set_status(f"Every {LABELS[comp].lower()} {'included' if on else 'excluded'}.")

    def _include_many(self, cells, on: bool, comp: Optional[str] = None) -> None:
        """4.5 'Exclude all cells below this' (right-click in the cell list): several
        cells of the compartment shown at once - one step, so one Undo takes it back.
        Like a tick: only what is included changes, every cell is still measured.
        comp: another compartment than the one shown (smart detect's own guess)."""
        comp = comp or self.view_comp
        todo = [int(k) for k in (cells or ())
                if 0 <= int(k) < len(self.cells) and comp in self.cells[int(k)]
                and (int(k) not in self.excl[comp]) != bool(on)]
        if not todo:
            return
        self._push_undo()
        for k in todo:
            (self.excl[comp].discard if on else self.excl[comp].add)(k)
            self._gate_why.setdefault(comp, {}).pop(k, None)      # your choice now
        self._mark_dirty()
        self._refresh()
        self._sync_traces()
        self.set_status(f"{len(todo)} cell{'s' if len(todo) != 1 else ''}: "
                        f"{LABELS[comp].lower()} {'INCLUDED' if on else 'EXCLUDED'} (only this "
                        f"compartment). Undo takes it back.")

    def _cell_sort_changed(self, text: str) -> None:
        """You clicked a column title of the cell list: the order is remembered."""
        self.settings.ui_cell_sort = str(text or "xbg")
        save_settings(self.settings, self.exp)

    def _select(self, k: int) -> None:
        self.selected = k
        self._refresh()
        self.traces.select(k)

    def _structure_changed(self, why: str = "") -> None:
        """ROIs added / removed / moved, or the tracking rules changed (why = the
        message): earlier tracking no longer matches. 4.0: it is kept (self._prev_track)
        and brought up to date automatically - only the cells that changed are tracked
        again (retrack.update, ~0.8 s after the last change; a change that needs
        everything tracked again still asks for TRACK & MEASURE)."""
        if not self._auto_applying and self._auto_batch is not None:
            self._auto_batch = None                   # the auto-detected set is accepted
            self.auto_row.hide()
        if self.track is not None:
            self._prev_track, self._prev_snap = self.track, self._track_snap
            self.track = None
            self._was_tracked = True
            self._stale_rules = bool(why)
            self.qc = {}
            if self._prev_snap is None or not self.auto_retrack:
                self._prev_track = None
                self.traces.clear(why or "The ROIs changed - press TRACK & MEASURE again to "
                                         "update the traces.")
                self.lbl_track.setText(why or "ROIs changed since tracking - track again.")
            else:                                     # the old traces stay meanwhile
                self.lbl_track.setText(why or "Changed - updating the tracking of what "
                                              "changed ...")
                self._schedule_retrack()
        elif getattr(self, "_prev_track", None) is not None:
            self._schedule_retrack()                  # changed again before the update
        elif not why:
            self._stale_rules = False
        self._exported = None
        self.btn_export.setEnabled(False)
        self._mark_dirty()
        self._refresh()

    # ========================================================= background
    def _auto_background(self, found=None) -> None:
        """The automatic background region (batch analysis). found (4.1): the result of
        _find_auto_background() worked out elsewhere (batch: in a thread), as
        (region or None, error or None); without it the search runs right here."""
        if self.background is not None:
            self._bg_tried = True
            return
        if found is None:
            self.progress.busy("Finding an empty background area...",
                               detail=f"{self.exp.n_timepoints} timepoints of "
                                      f"{self.exp.nd2_path}")
            QApplication.processEvents()
            try:
                found = (self._find_auto_background(), None)
            except Exception as exc:                               # noqa: BLE001
                found = (None, exc)
            self.progress.unbusy()
        bg, exc = found
        if exc is not None:
            self.set_status(f"No empty area found automatically ({exc}).")
        self.progress.reset("Ready.")
        self._bg_tried = True
        if self.background is not None:          # placed (or loaded) in the meantime
            self._refresh()
            return
        if bg is not None:
            self.background, self._bg_auto, self._bg_kind = bg, True, "auto"
            self.set_status("Background region placed automatically (green box; cells in it are "
                            "fine). To choose it yourself: press Change beside "
                            "'Background', then Draw a box or By hand.")
        else:
            self.set_status("No empty area found for the background - right-click an empty "
                            "area > 'Put the background region here'.")
        self._refresh()

    def _find_auto_background(self):
        """The frames read + the search of _auto_background, no widgets touched (4.1:
        batch analysis runs it in a thread)."""
        T = self.exp.n_timepoints
        stacks = [self._load_frame(t) for t in sorted({0, T // 2, T - 1})]
        bg, _msg = auto_background(stacks, self.exp.um_per_px,
                                   float(getattr(self.settings, "background_max_um", 150)))
        return bg

    def _place_background(self, x: float, y: float) -> None:
        r = background_at(self._load_frame(self.cur_t), y, x, self.exp.um_per_px)
        if r is None:
            self.set_status("Too close to the edge - click further in.")
            return
        self._push_undo()
        self.background, self._bg_auto, self._bg_kind = r, False, "click"
        self._bg_label = "placed by you"
        self._bg_changing = False
        self._structure_changed()
        self._sync_bg_ui()
        self.set_status("Background region moved here (green box). Cells in it are fine; every "
                        "pixel is used (you will be told after tracking if the background is "
                        "not steady).")

    def _on_lasso(self, points) -> None:
        """V2.5: the background drawn by hand. 4.0: 'Draw my own' in the background
        picker - the region is shown on the picker's card (its numbers), '+ Use this
        background' takes it."""
        own = getattr(self, "_bg_drawing", False)
        if not own and (self.tool != "draw" or self.comp != "background"):
            return
        r = background_from_outline(points, (self.exp.height, self.exp.width))
        if r is None:
            self.set_status("That outline was too small - draw around a bigger region.")
            if own:
                QTimer.singleShot(0, self.view.start_lasso)
            return
        if own:
            self._bg_drawing = False
            self._bg_own_drawn(r)
            return
        self._push_undo()
        self.background, self._bg_auto, self._bg_kind = r, False, "hand"
        self._bg_label = "drawn by you"
        self._structure_changed()
        self._sync_bg_ui()
        um2 = r.area * self.exp.um_per_px ** 2
        self.set_status(f"Background region drawn by hand ({um2:.0f} µm²). Cells in it are fine "
                        f"(their autofluorescence is background); every pixel is used - you will "
                        f"be told after tracking if the background jumps or drifts. Draw again "
                        f"to replace it.")

    # ------------------------------------------------- 4.0 background first
    def _bg_frame_t(self) -> int:
        """The timepoint the background is chosen on: where the ROIs are drawn."""
        return int(self.t0 if self.t0 is not None else self.cur_t)

    def _choosing_bg(self) -> bool:
        return self._page == P_DRAW and (self.background is None or self._bg_changing)

    def _sync_bg_ui(self) -> None:
        """The background part of the Draw page: the picker while there is no
        background (or 'Change' was pressed), else one line 'Background: BG 2 ✓
        [Change]'; the cell tools wait for a background."""
        if not hasattr(self, "picker") or self._closed:
            return
        has = self.background is not None
        choosing = self.background is None or self._bg_changing
        self.picker.setVisible(choosing)
        self.bg_line.setVisible(has)
        dest = self._bg_line_lay if has else self.picker.bottom_row
        if dest.indexOf(self.btn_more) < 0:      # 'Load / more' goes where it is seen
            for lay_ in (self._bg_line_lay, self.picker.bottom_row):
                lay_.removeWidget(self.btn_more)
            dest.insertWidget(1, self.btn_more)
            self.btn_more.show()
        if has:
            what = self._bg_label or {"auto": "placed automatically - check it",
                                      "hand": "drawn by you", "click": "placed by you",
                                      "proposed": "a proposed place"}.get(self._bg_kind,
                                                                          "chosen")
            self.lbl_bg.setText(f"Background: {what}  ✓")
            self.btn_bg_change.setText("Keep it" if self._bg_changing else "Change")
            self.picker.set_chosen("")
        self.cells_box.setEnabled(has)
        self.lbl_cells_gate.setVisible(False)
        if not has and not self._cells_gated:    # folded, saying why, until a background
            self._cells_gated = True
            W.set_fold_note(self.cells_box, "pick the background first",
                            "The cell tools wait for the background: every cell's numbers are "
                            "measured against it.")
            W.set_folded(self.cells_box, True)
        elif has and self._cells_gated:
            self._cells_gated = False
            W.set_fold_note(self.cells_box, "")
            W.set_folded(self.cells_box, False)
        if choosing and self._page == P_DRAW:
            t = self._bg_frame_t()
            if self._bg_cands and self._bg_cands_t == t:
                self.view.set_bg_candidates(self._bg_cands, self.picker.current(),
                                            self.picker.show_all())
            else:
                self._propose_background()
        else:
            self._end_bg_choice()
        self._update_next()

    def _end_bg_choice(self) -> None:
        """The proposals leave the image (a background was chosen, or another page)."""
        if hasattr(self, "view") and self.view.bg_candidates():
            self.view.set_bg_candidates([])
        if getattr(self, "_bg_drawing", False):
            self._bg_drawing = False
            if self.view.mode == "lasso":
                self.view.cancel_draw()
        if getattr(self, "_bg_boxing", False):
            self._bg_boxing = False
            if self.view.mode == "rect":
                self.view.cancel_draw()

    def _occupied(self) -> Optional[np.ndarray]:
        rois = [r for cell in self.cells for r in cell.values() if r is not None]
        if not rois:
            return None
        m = np.zeros((self.exp.height, self.exp.width), bool)
        for r in rois:
            y0, x0, y1, x1 = (int(v) for v in r.bbox)
            m[y0:y1, x0:x1] |= np.asarray(r.mask, bool)
        return m

    def _propose_background(self) -> None:
        """bgpropose.propose on the drawing timepoint, in the background (about 0.1 s;
        never in the window's thread). The frame comes from the frame store - when it
        is not read yet, this runs again once it is (_frame_ready)."""
        if self._bg_job is not None and not self._bg_job.is_finished():
            return
        t = self._bg_frame_t()
        stack = self.store.get(t)
        if stack is None:
            self._bg_wait_t = t
            self.store.prefetch(t, ahead=0, behind=0)
            return
        self._bg_wait_t = None
        rois = [r for cell in self.cells for r in cell.values() if r is not None]
        shape = (self.exp.height, self.exp.width)
        exp = self.exp

        def work(progress=None):
            occ = None
            if rois:
                occ = np.zeros(shape, bool)
                for r in rois:
                    y0, x0, y1, x1 = (int(v) for v in r.bbox)
                    occ[y0:y1, x0:x1] |= np.asarray(r.mask, bool)
            t_ = time.perf_counter()
            got = BP.propose(stack, exp, occupied=occ)
            return got, (time.perf_counter() - t_) * 1000.0
        self.picker.lbl_hint.setText("Looking for squares with dim (untransfected) cells ...")

        def done(res) -> None:
            if self._closed:
                return
            cands, ms = res
            self._bg_ms = ms
            self._bg_cands, self._bg_cands_t = list(cands), t
            self.picker.set_candidates(self._bg_cands, list(self.exp.channels),
                                       self.exp.um_per_px)
            from .bgpicker import HINT
            if self._bg_cands and not any(getattr(c, "dim_seen", False) or
                                          getattr(c, "kind", "") == "cells"
                                          for c in self._bg_cands):
                self.picker.lbl_hint.setText(   # 4.3: no nuclear / accessory stain to see them
                    "No untransfected cells seen (no nuclear or other stain?): the green "
                    "squares are empty, dark places. Browse them, then press + to use one.")
            else:
                self.picker.lbl_hint.setText(HINT)
            if self._choosing_bg():
                self.view.set_bg_candidates(self._bg_cands, 0, self.picker.show_all())
        self._bg_job = JobRunner(FuncJob(work), on_done=done,
                                 on_fail=lambda m, d: self.set_status(
                                     f"No background places proposed ({m}) - draw your own."),
                                 parent=self, exclusive=False, name="background places")
        self._bg_job.start()

    def _bg_browse(self, i: int) -> None:
        """The picker's slider / arrows: that place emphasised and zoomed to."""
        if not (0 <= i < len(self._bg_cands)):
            return
        if not self.view.bg_candidates() and self._choosing_bg():
            self.view.set_bg_candidates(self._bg_cands, i, self.picker.show_all())
        self.view.set_bg_current(i)
        self.view.show_region(self._bg_cands[i].roi)

    def _bg_region_clicked(self, i: int) -> None:
        """A click inside a proposed place on the image."""
        self.picker.set_current(i)
        self.view.set_bg_current(i)

    def _bg_plus(self, i: int) -> None:
        """The '+' on the image: candidate i - or, while your own region is shown on
        the picker's card (the only one on the image), that region (4.3: it used to
        take proposal i instead)."""
        own = getattr(self.picker, "_own", None)
        if own is not None:
            self._accept_background(getattr(own, "roi", own))
        else:
            self._accept_background(i)

    def _accept_background(self, which) -> None:
        """'+ Use this background' / the '+' on the image: candidate i (int) or your
        own region (Roi). Undo takes it back. 4.3: chosen while a job runs, it is
        kept and used as soon as the job has finished (it used to be dropped); after
        tracking (also a loaded run, whatever its version) only the background is
        measured again - the cells are not tracked again."""
        if isinstance(which, (int, np.integer)):
            i = int(which)
            if not (0 <= i < len(self._bg_cands)):
                return
            cand = self._bg_cands[i]
            roi, kind, label = copy.copy(cand.roi), "proposed", cand.label
        else:
            roi, kind, label = which, "hand", "your own region"
            if roi is None:
                return
        if self._busy_now():
            self._bg_pending = (roi, kind, label)
            self.picker.set_chosen(f"{label} - used when the running job ends")
            self.set_status(f"Background: {label} is used as soon as the running job has "
                            f"finished (see the bar under the image).")
            return
        self._bg_pending = None
        self._use_background(roi, kind, label)

    def _apply_pending_background(self) -> None:
        """4.3: the background chosen while a job ran, now that it has finished."""
        got, self._bg_pending = self._bg_pending, None
        if got is None or self._closed:
            return
        if self._busy_now():                       # another job started meanwhile
            self._bg_pending = got
            return
        self._use_background(*got)

    def _use_background(self, roi: Roi, kind: str, label: str) -> None:
        self._push_undo()
        roi.kind = "background"
        self.background, self._bg_auto, self._bg_kind = roi, False, kind
        self._bg_label = label
        self._bg_changing = False
        self._bg_drawing = False
        self.view.set_bg_candidates([])
        self.picker.set_own(None)
        self._structure_changed()
        self._sync_bg_ui()
        um2 = roi.area * self.exp.um_per_px ** 2
        if self.track is not None or self._prev_track is not None:
            self.set_status(f"Background: {label} ({um2:,.0f} µm²). Only the background is "
                            f"measured again - the cells keep their tracking; the numbers "
                            f"update in a moment.")
        else:
            self.set_status(f"Background: {label} ({um2:,.0f} µm²). Now the cells: pick the "
                            f"Compartment and ADD, or AUTO-DETECT. Each cell shows how many "
                            f"times brighter than this background it is.")

    def _bg_draw_box(self) -> None:
        """4.3 'Draw a box': click two opposite corners - a rectangle background."""
        if self._busy_now():
            return
        if self.tool is not None:
            self._set_tool(None)
        if self.background is not None:
            self._bg_changing = True
        self._bg_drawing = False
        self._bg_boxing = True
        self.view.start_rect()
        self.set_status("Draw the background box: click two opposite corners on the image. Put "
                        "a few dim (untransfected) cells in it and no bright one (Esc cancels).")

    def _on_bg_rect(self, rect) -> None:
        """The box drawn with 'Draw a box' (x, y, w, h): shown on the picker's card."""
        if not getattr(self, "_bg_boxing", False):
            return
        self._bg_boxing = False
        x, y, w_, h_ = rect
        r = Roi.from_rect(x, y, w_, h_, (self.exp.height, self.exp.width))
        if r is None or r.area < 16:
            self.set_status("That box was too small - draw a bigger one.")
            QTimer.singleShot(0, self._bg_draw_box)
            return
        r.source = "hand"
        self._bg_own_drawn(r)

    def _bg_change_clicked(self) -> None:
        """'Change' (open the picker again) / 'Keep it' (close it)."""
        self._bg_changing = not self._bg_changing
        if not self._bg_changing:
            self.picker.set_own(None)
        self._sync_bg_ui()

    def _bg_draw_own(self) -> None:
        """'Draw my own': the lasso - draw around an empty place."""
        if self._busy_now():
            return
        if self.tool is not None:
            self._set_tool(None)
        if self.background is not None:
            self._bg_changing = True
        self._bg_drawing = True
        self._bg_boxing = False
        self.view.start_lasso()
        self.set_status("Draw the background region: hold the left mouse button and draw "
                        "around an empty, dark place; release to finish (Esc cancels).")

    def _bg_own_drawn(self, roi: Roi) -> None:
        """Your own region: its numbers on the picker's card (measured in the
        background); '+ Use this background' takes it."""
        t = self._bg_frame_t()
        stack = self.store.get(t)
        roi.kind = "background"
        if stack is None:
            self._accept_background(roi)
            return
        exp = self.exp

        def work(progress=None):
            return BP.measure_region(stack, roi, exp)

        def done(cand) -> None:
            if self._closed:
                return
            self.picker.set_own(cand)
            self.view.set_bg_candidates([cand], 0, True)
            what = getattr(cand, "cells_text", "") or ""
            self.set_status(f"Your region: {(what + '; ') if what else ''}{cand.reason}. Press "
                            f"+ Use this background to use it, or draw again.")
        self._bg_own_job = JobRunner(FuncJob(work), on_done=done,
                                     on_fail=lambda m, d: self._accept_background(roi),
                                     parent=self, exclusive=False, name="your background")
        self._bg_own_job.start()

    # --------------------------------------------- 4.0 N x background badges
    def _badge_mode(self) -> str:
        return str(self.cmb_badges.currentData() or "all") if hasattr(self, "cmb_badges") \
            else "all"

    def _badges_mode_changed(self, _i=0) -> None:
        self.settings.ui_badges = self._badge_mode()
        self.settings.ui_badge_tint = self._badge_tint()
        a = getattr(self, "_badge_acts", {}).get(self._badge_mode())
        if a is not None and not a.isChecked():
            a.setChecked(True)
        self._update_badges()

    def _badge_tint(self) -> bool:
        return bool(getattr(self, "act_tint", None) is not None and self.act_tint.isChecked())

    def _graph_quantity_changed(self, text: str) -> None:
        """The traces graph shows another quantity: the badges' main channel follows
        its (first) channel."""
        q = str(text or "")
        name = q.split(" - ", 1)[1] if " - " in q else ""
        name = name.split("/", 1)[0].strip()
        self._badge_main_graph = name if name in self.exp.channels else None
        self._update_badges()

    def _main_channel(self) -> Optional[str]:
        """The channel the badges call 'main': the graph's, else the image's."""
        if self._badge_main_graph and self._page != P_DRAW:
            return self._badge_main_graph
        i = self.cmb_view.currentIndex()
        it = self._view_items[i] if 0 <= i < len(self._view_items) else ("ch", 0)
        names = list(self.exp.channels)
        if it[0] in ("ch", "overlay"):
            return names[int(it[1])] if int(it[1]) < len(names) else None
        r = self._rule(it[1])
        return names[int(r.a)] if 0 <= int(r.a) < len(names) else None

    def _bg_means_at(self, t: int, stack: Optional[np.ndarray]) -> Optional[np.ndarray]:
        """The background region's mean per channel at timepoint t: the tracked
        BackgroundMeter value, else measured on the frame."""
        if self.background is None:
            return None
        if self.track is not None:
            for M in self.track.get("meas", {}).values():
                bgm = getattr(M, "background", None)
                if bgm is not None and 0 <= t < len(bgm):
                    return np.asarray(bgm[t], float)
        if stack is None:
            return None
        return BP.region_stats(stack, self.background)[0]

    def _update_badges(self, stack: Optional[np.ndarray] = None) -> None:
        """Every ROI's 'N x background' at the timepoint shown (a few ms)."""
        if not hasattr(self, "view") or not hasattr(self, "cmb_badges"):
            return
        mode = self._badge_mode()
        comp = self.view_comp
        if stack is None:
            stack = self.store.get(self.cur_t)
        if mode == "off" or stack is None or self.background is None or self._choosing_bg() \
                and not any(self.cells):
            self.view.set_roi_badges({}, "off", rois={})
            return
        B = self._bg_means_at(self.cur_t, stack)
        rois = self._rois(comp)
        keys = [(comp, k) for k, r in enumerate(rois) if r is not None and r.area]
        if B is None or not keys:
            self.view.set_roi_badges({}, mode, rois={})
            return
        live = [rois[k] for _c, k in keys]
        Mn = BM.roi_means_at(stack, live)
        X = BM.multiples(Mn, B)
        names = list(self.exp.channels)
        badges = {key: list(zip(names, [float(v) for v in X[j]])) for j, key in enumerate(keys)}
        self.view.set_roi_badges(badges, mode, rois={key: live[j] for j, key in enumerate(keys)},
                                 main=self._main_channel(), tint=self._badge_tint())

    def _roi_info(self, comp: str, k: int):
        """The hover text's numbers of ROI (comp, k) at the timepoint shown."""
        if not (0 <= k < len(self.cells)):
            return None
        rois = self._rois(comp)
        r = rois[k] if k < len(rois) else None
        stack = self.store.get(self.cur_t)
        if r is None or stack is None:
            return None
        means, sums, areas = BM.roi_stats_at(stack, [r])
        B = self._bg_means_at(self.cur_t, stack)
        names = list(self.exp.channels)
        base_t = int(self.q_base.value()) if self.track is not None else None
        base_m = base_b = None
        if base_t is not None and comp in self.track.get("meas", {}):
            M = self.track["meas"][comp]
            try:
                base_m = np.asarray(M.mean[base_t - 1, :, k], float)
                base_b = np.asarray(M.background[base_t - 1], float)
            except Exception:                                      # noqa: BLE001
                base_m = base_b = None
        chans = []
        for c, nm in enumerate(names):
            d = dict(name=nm, mean=float(means[0, c]), sum=float(sums[0, c]),
                     bg=float(B[c]) if B is not None and c < len(B) else float("nan"))
            if base_m is not None and c < len(base_m):
                d["base_mean"], d["base_bg"] = float(base_m[c]), float(base_b[c])
            chans.append(d)
        return dict(cell=k + 1, comp=LABELS.get(comp, comp), t=self.cur_t + 1,
                    area_um2=float(areas[0]) * self.exp.um_per_px ** 2,
                    baseline_t=base_t if base_m is not None else None, channels=chans)

    def _replace_auto_background(self) -> None:
        """Before tracking: the AUTOMATIC background is placed again, now avoiding
        every ROI you drew (with a small margin)."""
        if not self._bg_auto or self.background is None:
            return
        rois = [r for cell in self.cells for r in cell.values() if r is not None]
        if not rois:
            return
        try:
            T = self.exp.n_timepoints
            stacks = [self._load_frame(t) for t in sorted({0, T // 2, T - 1})]
            bg, _msg = auto_background(stacks, self.exp.um_per_px,
                                       float(getattr(self.settings, "background_max_um", 150)),
                                       avoid=rois)
        except Exception:                                          # noqa: BLE001
            return
        if bg is not None and (bg.bbox != self.background.bbox
                               or not np.array_equal(bg.mask, self.background.mask)):
            self.background = bg
            self._refresh()

    # ===================================================== tracker boundary
    def _boundary_toggled(self, on: bool) -> None:
        """V2.5 'Tracker boundary': click a cell, then draw lines it never crosses."""
        self._bound_on = bool(on)
        self._bound_k = None
        if on:
            if self.tool is not None:
                self._set_tool(None)
            self._end_live()
            self.btn_bound.setStyleSheet("QPushButton { background: #ff5a28; color: white; "
                                         "font-weight: 800; }")
            self.set_status("TRACKER BOUNDARY: click the cell the lines are for.")
        else:
            self.btn_bound.setStyleSheet("")
            if self.view.mode == "polyline":
                self.view.cancel_draw()
            self._refresh()

    def _boundary_pick(self, x: float, y: float) -> None:
        k = self._cell_at(x, y, self.view_comp)
        if k is None:
            self.set_status("TRACKER BOUNDARY: click ON the cell (one of its ROIs) first.")
            return
        self._bound_k = k
        self._select(k)
        self.view.start_polyline()
        n = len(self.boundaries.get(k, []))
        self.set_status(f"TRACKER BOUNDARY for cell {k + 1}" + (f" (has {n} line(s))" if n else "")
                        + ": click the points of a line its ROIs must never cross; double-click "
                        "to finish it. Draw more lines, or click 'Tracker boundary' again (Esc) "
                        "when done.")

    def _on_boundary_line(self, points) -> None:
        k = self._bound_k
        if not self._bound_on or k is None or not (0 <= k < len(self.cells)):
            return
        line = [(float(px), float(py)) for px, py in points]
        self._push_undo()
        self.boundaries.setdefault(k, []).append(line)
        self._structure_changed(f"Cell {k + 1}'s tracker boundary changed - press TRACK & "
                                f"MEASURE again.")
        self.set_status(f"Line added to cell {k + 1}'s tracker boundary "
                        f"({len(self.boundaries[k])} line(s)). Draw another, or click 'Tracker "
                        f"boundary' again when done. Undo takes it back.")

    def _remove_boundary(self, k: Optional[int]) -> None:
        k = self.selected if k is None else k
        if k is None or not self.boundaries.get(k):
            self.set_status("Click a cell that has tracker boundary lines first (they are drawn "
                            "in orange), then 'Remove lines'.")
            return
        self._push_undo()
        n = len(self.boundaries.pop(k))
        self._structure_changed(f"Cell {k + 1}'s tracker boundary changed - press TRACK & "
                                f"MEASURE again.")
        self.set_status(f"Removed cell {k + 1}'s {n} tracker boundary line(s). Undo brings them "
                        f"back.")

    def _boundaries_state(self) -> Dict[str, list]:
        """The lines as saved: {cell index (text): [[[x, y], ...], ...]}."""
        return {str(int(k)): [[[float(px), float(py)] for px, py in ln] for ln in lines]
                for k, lines in sorted(self.boundaries.items()) if lines}

    @staticmethod
    def _boundaries_from(v, n_cells: int) -> Dict[int, List[List[tuple]]]:
        """Lines from a saved state (anything unreadable is skipped)."""
        out: Dict[int, List[List[tuple]]] = {}
        if not isinstance(v, dict):
            return out
        for key, lines in v.items():
            try:
                k = int(key)
                got = [[(float(q[0]), float(q[1])) for q in ln] for ln in lines]
            except (TypeError, ValueError, IndexError):
                continue
            got = [ln for ln in got if len(ln) >= 2]
            if 0 <= k < n_cells and got:
                out[k] = got
        return out

    # ============================================================== undo
    def _snapshot(self, comp: Optional[str] = None):
        return dict(cells=[dict(c) for c in self.cells],
                    excl={c: set(v) for c, v in self.excl.items()},
                    bg=self.background, bg_auto=self._bg_auto, bg_kind=self._bg_kind,
                    bg_label=self._bg_label,
                    bounds={k: [list(ln) for ln in v] for k, v in self.boundaries.items()},
                    t0=self.t0,
                    track=self.track, qc=dict(self.qc), was=self._was_tracked,
                    gate_why={c: dict(v) for c, v in self._gate_why.items()},
                    comp=comp or self.comp,
                    overrides=dict(self.overrides), snap=self._track_snap,
                    prev=(self._prev_track, self._prev_snap),
                    outline=(self._outline_steps, self._outline_sessions),
                    made=(dict(self._made) if self._made is not None else None),
                    rules=(self._rules_key(), tuple(sorted(self._track_settings().items()))))

    def _push_undo(self, comp: Optional[str] = None) -> None:
        self._undo_stack.append(self._snapshot(comp))
        del self._undo_stack[:-60]
        self._undo_state()

    def _undo_state(self) -> None:
        """4.0: Undo (top row and beside the cell list) on when there is something."""
        on = bool(self._undo_stack) and not self._busy_now()
        self.btn_undo.setEnabled(on)
        if hasattr(self, "traces"):
            self.traces.set_undo_enabled(on)

    def _undo(self) -> None:
        self._end_live()
        if self._busy_now() or not self._undo_stack:
            return
        s = self._undo_stack.pop()
        self.cells, self.excl = s["cells"], s["excl"]
        bg_before = self.background
        self.background, self._bg_auto, self.t0 = s["bg"], s["bg_auto"], s["t0"]
        self._bg_kind = s.get("bg_kind", "auto" if self._bg_auto else "click")
        self._bg_label = s.get("bg_label", "")
        self.boundaries = s.get("bounds", {})
        self._outline_steps, self._outline_sessions = s.get("outline") or (None, 0)
        if "made" in s:                               # 4.5: by hand / removed, as it was then
            self._made = dict(s["made"]) if s["made"] is not None else None
        if self._auto_batch is not None:              # the auto-detected set is undone
            self._auto_batch = None
            self.auto_row.hide()
        self._retrack_timer.stop()
        if self.retracking():
            self._retrack_runner.cancel()
        self.track, self.qc, self._was_tracked = s["track"], s["qc"], s["was"]
        self.overrides = dict(s.get("overrides") or {})
        self._track_snap = s.get("snap")
        self._prev_track, self._prev_snap = s.get("prev") or (None, None)
        self._gate_why = s.get("gate_why") or {c: {} for c in COMPS}
        if self.track is not None and s.get("rules") != (
                self._rules_key(), tuple(sorted(self._track_settings().items()))):
            # that tracking was made with other rules: it does not come back
            self.track, self.qc, self._was_tracked = None, {}, True
            self._stale_rules = True
        self._link_from = None
        comp = s.get("comp")                          # 4.0: the compartment chosen then
        if comp and comp != self.comp and self.cmb_comp.findData(comp) >= 0:
            self.cmb_comp.setCurrentIndex(self.cmb_comp.findData(comp))
        self._mark_dirty()
        self._undo_state()
        self.btn_export.setEnabled(self.track is not None)
        if self.track is None:
            self.traces.clear()
        if self.background is not bg_before:
            self._bg_changing = False
            self._sync_bg_ui()
        self._refresh()
        self._sync_traces(full=True)
        self._sync_graphs()
        if self.track is None and self._prev_track is not None:
            self._schedule_retrack()                  # the earlier state needs its update
        self.set_status("Undone.")

    # ============================================================== jobs
    def _busy(self, on: bool) -> None:
        for w in (self.btn_track, self.btn_load, self.btn_train, self.cmb_comp, self.btn_row,
                  self._rows_box, self.btn_auto, self.det_box, self.btn_next, self.btn_skip,
                  self.picker, self.btn_bg_change, self.flow.btn_next,
                  self.btn_like, self.btn_quick, self.btn_like_undo,
                  *self._tool_btn.values(), self.btn_tools):
            w.setEnabled(not on)
        self._sync_tools_menu()                       # 4.4: its entries follow
        self.btn_export.setEnabled(not on and self.track is not None)
        self.btn_save.setEnabled(not on and any(self.cells))
        self._undo_state()
        if on:
            self.btn_undo.setEnabled(False)
            self.traces.set_undo_enabled(False)
        self.btn_stop.setEnabled(on)
        self._progress_shown(on)
        if hasattr(self.store, "set_paused"):        # 4.3: the job reads the movie itself
            self.store.set_paused(on)
            self._preload_progress(self.store.cached(), self.store.wanted(),
                                   self.exp.n_timepoints)
        if not on:
            self._update_hint()
            self._update_next()
            if getattr(self, "_bg_pending", None) is not None:      # 4.3: chosen meanwhile
                QTimer.singleShot(0, self._apply_pending_background)
        if on:
            self.flow.set_next(self.flow.btn_next.text().replace("&&", "&").rstrip(" ▶"), False)
            self.flow.set_hint("Working... see the progress bar under the image (Stop cancels).")

    def _progress_shown(self, on: bool) -> None:
        """4.0: the bar + Stop only while a job runs, and ~4 s after (its 'done' note)."""
        if not hasattr(self, "_prow"):
            return
        if on:
            self._prow_timer.stop()
            self._prow.show()
        else:
            self._prow_timer.start()

    def _progress_idle(self) -> None:
        if not (self._busy_now() or self.retracking()):
            self._prow.hide()

    def _start(self, job, on_done, label: str) -> None:
        if self._busy_now():
            QMessageBox.information(self, "Still working", "Wait for the current job to "
                                                           "finish, or press Stop.")
            return
        self._busy(True)
        self.progress.reset(label)
        self._runner = JobRunner(job, on_done=on_done, on_fail=self._on_fail,
                                 on_progress=_progress_gate(self.progress),
                                 on_cancel=self._on_cancelled, parent=self)
        self._runner.start()

    def _cancel(self) -> None:
        if self.retracking():                         # 4.0: the automatic update
            self._retrack_runner.cancel()
        if self._runner is not None:
            self._runner.cancel()
            self.progress.msg.setText("Stopping...")

    def _on_cancelled(self) -> None:
        self._then_troubleshoot = None           # 4.3: no troubleshooter after a stop
        self._busy(False)
        self.progress.reset("Stopped by you.")
        self.set_status("Stopped. Nothing was changed.")
        self._update_next()

    def _on_fail(self, message: str, detail: str) -> None:
        self._then_troubleshoot = None           # 4.3: no troubleshooter after an error
        self._busy(False)
        self.progress.reset("Stopped because of an error.")
        box = QMessageBox(QMessageBox.Critical, "Something went wrong", message, parent=self)
        box.setDetailedText(detail)
        box.exec()
        self._update_next()

    # ============================================================= track
    def _followed_cells(self) -> List[Dict[str, Roi]]:
        return [{c: r for c, r in cell.items() if c in self.follow} for cell in self.cells]

    def _track_kw(self, cells=None) -> dict:
        """track_cells' settings (keywords) - also what retrack.update and the ROI
        troubleshooter are given."""
        s = self.settings
        cells = self._followed_cells() if cells is None else cells
        bounds = {k: v for k, v in self.boundaries.items() if v and 0 <= k < len(cells)}
        return dict(max_move_um=float(getattr(s, "max_move_um", 3.0)),
                    mito_k=float(getattr(s, "mito_k", 3.0)),
                    sat_level=int(self.exp.sat_level), lead=list(self.follow),
                    size_tol=float(getattr(s, "track_size_tol", 0.25)),
                    rules=dict(self.rules), gate_snr=float(getattr(s, "gate_snr", 5.0)),
                    overlap_k=float(getattr(s, "overlap_k", 3.0)),
                    boundaries=bounds or None, overrides=dict(self.overrides) or None)

    def _snap(self, cells=None) -> dict:
        """4.0 (retrack.snapshot): what a tracking result depends on, now."""
        from .. import retrack as RT
        cells = self._followed_cells() if cells is None else cells
        kw = self._track_kw(cells)
        st = dict(max_move_um=kw["max_move_um"], mito_k=kw["mito_k"], size_tol=kw["size_tol"],
                  overlap_k=kw["overlap_k"], sat_level=kw["sat_level"], gate_snr=kw["gate_snr"])
        return RT.snapshot(cells, self.rules, self.background, int(self.t0 or 0),
                           list(self.exp.channels), st, kw["boundaries"], self.overrides,
                           list(self.follow), self.exp.n_timepoints)

    def _track(self) -> None:
        self._end_live()
        cells = self._followed_cells()
        n = sum(1 for c in cells if c)
        if n == 0:
            QMessageBox.information(self, "No ROIs yet",
                                    "Add ROIs of a compartment that has a tracking rule "
                                    "first (Draw page).")
            return
        if self.background is None:                # 4.0: straight to choosing it
            self._pick_background()
            self.set_status("First pick the background: browse the proposed places (green "
                            "squares) and press +, or draw your own. Then track.")
            return
        self._stop_play()
        self._stop_retrack()
        self._replace_auto_background()            # V2.5: automatic region avoids your ROIs
        kw = self._track_kw(cells)
        self._pending_snap = self._snap(cells)     # 4.0: kept with the result
        self._track_t0 = time.perf_counter()
        self._start(FuncJob(track_cells, self.src, self.exp, cells, self.background,
                            int(self.t0 or 0), **kw),
                    self._on_tracked,
                    f"Following and redrawing {n} cells through {self.exp.n_timepoints} "
                    f"timepoints (about {self._eta_s(n)} s)...")

    # ------------------------------------------- 4.0 re-track only what changed
    def _track_to_save(self):
        """The tracking a file gets: the current one, or - an update still pending -
        the earlier one (the state says it is stale)."""
        return self.track if self.track is not None else self._prev_track

    def _settle_tracking(self, timeout: float = 120.0) -> bool:
        """4.0: before SAVE / closing: a pending automatic update is finished first (a
        bar under the image; at most `timeout` s). True when the tracking is current."""
        if self._prev_track is None or self.track is not None:
            return True
        self._retrack_timer.stop()
        if not self.retracking():
            self._auto_retrack()
        t0 = time.time()
        if self.retracking():
            self.set_status("Finishing the tracking update first ...")
        while self.retracking() and time.time() - t0 < timeout:
            QApplication.processEvents()
            time.sleep(0.02)
        return self.track is not None

    def _schedule_retrack(self) -> None:
        """After a change (ROI edit, background, a cell's override): bring the tracking
        up to date automatically ~0.8 s after the last change (retrack.update: only
        the cells that changed, exact)."""
        if getattr(self, "_prev_track", None) is None:
            return
        self._retrack_timer.start()

    def _stop_retrack(self) -> None:
        self._retrack_timer.stop()
        r = getattr(self, "_retrack_runner", None)
        if r is not None and not r.is_finished():
            r.stop_and_wait(60.0, QApplication.processEvents)
        self._retrack_runner = None

    def retracking(self) -> bool:
        r = getattr(self, "_retrack_runner", None)
        return r is not None and not r.is_finished()

    def _auto_retrack(self) -> None:
        from .. import retrack as RT
        prev, old = getattr(self, "_prev_track", None), getattr(self, "_prev_snap", None)
        if prev is None or self.track is not None or self._closed:
            return
        if self._busy_now() or self.retracking():
            self._retrack_timer.start()            # after the running job
            return
        cells = self._followed_cells()
        if not any(cells) or self.background is None:
            return
        new = _norm_snap(self._snap(cells))
        old = _norm_snap(old)
        p = RT.plan(old, new)
        if p["full"] or old is None:
            why = p.get("why") or "the tracking inputs changed"
            self.traces.clear(f"{why[:1].upper() + why[1:]} - press TRACK & MEASURE again.")
            self.lbl_track.setText(f"{why[:1].upper() + why[1:]}: press TRACK & MEASURE again "
                                   f"(everything is tracked again).")
            self._update_next()
            return
        if RT.nothing_to_do(p):
            self._prev_track = None
            self._on_tracked(prev, loaded=not p.get("regate"), snap=new, quiet=True)
            return
        ks = sorted({k for ks_ in p["retrack"].values() for k in ks_})
        self.traces.set_pending(ks)               # their old traces: grey, dashed
        what = ", ".join(str(k + 1) for k in ks[:8]) + (" ..." if len(ks) > 8 else "")
        self.lbl_track.setText(f"Updating {p['why']}" + (f" (cell {what})" if ks else "")
                               + " - the other cells keep their tracking.")
        self.set_status(f"Updating cell {what} ..." if ks else "Updating the background ...")
        kw = self._track_kw(cells)
        t_start = time.perf_counter()

        def done(out) -> None:
            self._retrack_runner = None
            if self._closed:
                return
            self.progress.reset("Updated.")
            self._progress_shown(False)
            self.btn_stop.setEnabled(self._busy_now())
            self._last_retrack_s = time.perf_counter() - t_start
            if _norm_snap(self._snap()) == new:    # nothing changed meanwhile: use it
                self._prev_track = None
                self._on_tracked(out, snap=new, quiet=True)
                self.set_status(f"Updated in {self._last_retrack_s:.1f} s "
                                f"({p['why']}).")
            else:                                  # changed again: go on from this result
                self._prev_track, self._prev_snap = out, new
                self._schedule_retrack()

        def failed(msg: str, detail: str) -> None:
            self._retrack_runner = None
            self.progress.reset("Update stopped.")
            self.traces.set_pending(())
            self._progress_shown(False)
            self.btn_stop.setEnabled(self._busy_now())
            self.set_status(f"Could not update the tracking ({msg}) - press TRACK & MEASURE.")
            self._update_next()

        def cancelled() -> None:
            self._retrack_runner = None
            self.progress.reset("Update stopped by you.")
            self.traces.set_pending(())
            self._progress_shown(False)
            self.btn_stop.setEnabled(self._busy_now())
            self.set_status("Update stopped - press TRACK & MEASURE (or change a cell again).")
            self._update_next()
        self.progress.reset(f"Updating {p['why']} ...")
        self._progress_shown(True)
        self._retrack_runner = JobRunner(
            FuncJob(RT.update, self.src, self.exp, cells, self.background, int(self.t0 or 0),
                    prev, old, new, **kw),
            on_done=done, on_fail=failed, on_cancel=cancelled,
            on_progress=_progress_gate(self.progress), parent=self, exclusive=False,
            name="re-track")
        self.btn_stop.setEnabled(True)
        self._retrack_runner.start()

    # ------------------------------------------------ 4.0 ROI troubleshooter
    def _troubleshoot(self, k: Optional[int] = None, comp: Optional[str] = None) -> None:
        """'ROI troubleshooter...': for one cell, try the sensible other rules /
        settings and pick the best by eye; the cell is then re-tracked with it."""
        k = self.selected if k is None else k
        comp = comp or self.view_comp
        if self.track is None or k is None or not (0 <= k < len(self.cells)) \
                or comp not in self.cells[k]:
            self.set_status("ROI troubleshooter: track first, then click a cell (its "
                            f"{LABELS.get(comp, comp).lower()}) and press it again.")
            return
        if self._busy_now() or self.retracking():
            self.set_status("Please wait - the tracking is being updated.")
            return
        # 4.3: a run saved by an older version cannot be replayed cell by cell (it
        # has no 4.0 tracking record), so every idea - and the choice - would track
        # ALL cells. Track it once with this version first; then each idea takes a
        # moment and the troubleshooter opens by itself.
        from .. import retrack as RT
        if not RT.replayable(self.track, self.exp.n_timepoints):
            n = sum(1 for c in self.cells if any(x in self.follow for x in c))
            ask = QMessageBox.question(
                self, "ROI troubleshooter",
                "This run was saved by an older PeterPiper version, so it cannot be changed "
                "one cell at a time yet.\n\nPeterPiper first tracks it once with this "
                f"version (about {self._eta_s(n)} s; your cells, background and include / "
                "exclude choices stay). After that every idea for a cell takes a moment, "
                "and the troubleshooter opens by itself.\n\nTrack it now?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ask != QMessageBox.Yes:
                return
            self._then_troubleshoot = (k, comp)
            self._track()
            return
        t0 = int(self.t0 or 0)
        frame = self.store.get(t0)
        if frame is None:            # 4.3: wait for it (a small box), then open by itself
            self._wait_frame_then_troubleshoot(t0, k, comp)
            return
        from .troubledlg import TroubleDialog
        cells = self._followed_cells()
        dlg = TroubleDialog(self.src, self.exp, cells, self.background, t0, self.track, k, comp,
                            self._track_kw(cells), overrides=dict(self.overrides),
                            frame_t0=frame)
        if dlg.exec() != QDialog.Accepted:
            return
        self._use_cell_overrides(k, comp, dlg.new_overrides())

    def _use_cell_overrides(self, k: int, comp: str, new: dict) -> bool:
        """The troubleshooter's choice for cell k (also the quick mode's 'Try to fix
        it'): that cell is tracked again with it. False: nothing changed."""
        if new == self.overrides:
            return False
        self._push_undo()
        self.overrides = dict(new)
        self._structure_changed()
        self.set_status(f"Cell {k + 1}'s {LABELS.get(comp, comp).lower()}: the chosen rule / "
                        f"settings are used - updating it now.")
        return True

    def _wait_frame_then_troubleshoot(self, t0: int, k: int, comp: str) -> None:
        """4.3: the drawn timepoint is still being read: a small 'Getting the ROI
        troubleshooter ready' box with a busy bar; it opens the troubleshooter by
        itself as soon as the frame is there (Cancel stops waiting)."""
        from PySide6.QtWidgets import QProgressDialog
        self.store.prefetch(t0, ahead=0, behind=0)
        box = QProgressDialog("Getting the ROI troubleshooter ready - reading the drawn "
                              "timepoint...", "Cancel", 0, 0, self)
        box.setWindowTitle("ROI troubleshooter")
        box.setMinimumDuration(0)
        box.setAutoClose(False)
        box.setModal(True)
        timer = QTimer(self)
        start = time.perf_counter()

        def check() -> None:
            if box.wasCanceled() or self._closed:
                timer.stop()
                box.close()
                return
            if self.store.get(t0) is not None:
                timer.stop()
                box.close()
                self._troubleshoot(k, comp)
            elif time.perf_counter() - start > 120:
                timer.stop()
                box.close()
                self.set_status("The drawn timepoint could not be read - try the "
                                "troubleshooter again.")
        timer.timeout.connect(check)
        timer.start(100)
        box.show()

    def _track_rule(self, comp: str, out: Optional[dict] = None):
        """The rule a tracking result was made with (its own record if it has one,
        else the current rule)."""
        names = list(self.exp.channels)
        for d in ((out or self.track or {}).get("rules") or []):
            if isinstance(d, dict) and d.get("comp") == comp:
                r = TrackRule.from_dict(d, names)
                if r is not None:
                    return r
        return self.rules.get(comp)

    def _on_tracked(self, out: dict, loaded: bool = False, snap: Optional[dict] = None,
                    quiet: bool = False) -> None:
        self.traces.set_pending(())
        self._on_tracked_now(out, loaded, snap, quiet)
        then = getattr(self, "_then_troubleshoot", None)   # 4.3: tracked once for it
        if then is not None and not loaded:
            self._then_troubleshoot = None
            QTimer.singleShot(0, lambda: self._troubleshoot(*then))

    def _on_tracked_now(self, out: dict, loaded: bool = False, snap: Optional[dict] = None,
                        quiet: bool = False) -> None:
        """Tracking finished (or was loaded with an ROI file: loaded=True keeps your
        include / exclude choices as saved instead of applying the IF rule again).
        4.0: snap = the retrack.snapshot it was made with (None: the one taken when
        TRACK & MEASURE started, or - loaded - the cells as they are now); quiet = an
        automatic update (the page shown stays)."""
        if not quiet:
            self._busy(False)
        if snap is None:
            snap = getattr(self, "_pending_snap", None) if not loaded else None
            if snap is None:
                try:
                    snap = self._snap()
                except Exception:                                  # noqa: BLE001
                    snap = None
        self._pending_snap = None
        self._track_snap = snap
        self._prev_track = None
        if getattr(self, "_track_t0", None) is not None and not loaded:
            self._last_track_s = time.perf_counter() - self._track_t0
            self._track_t0 = None
        self.track = out
        self._was_tracked = True
        self._stale_rules = False
        s = self.settings
        s.seg_timepoint = int(self.t0 or 0) + 1
        self.qc = {}
        gate = out.get("gate") or {}
        need = float(getattr(s, "gate_snr", 5.0))
        gated = {}
        for c, M in out["meas"].items():
            rule = self._track_rule(c, out)
            try:
                seeds = [cell.get(c) or _blank() for cell in self.cells]
                for r in seeds:
                    r.source = "manual"
                self.qc[c] = run_qc(M, self.exp, s, out["rois"][c], seeds, rule=rule,
                                    gate=gate.get(c))
            except Exception:                                      # noqa: BLE001
                self.qc[c] = []
            # IF rule: cells without signal in channel B are excluded, with the reason.
            # A new tracking first gives back the cells the LAST IF gate excluded (you
            # did not exclude them; _gate_why loses a cell once you include / exclude
            # it yourself): the gate below decides afresh, so a rule changed from IF
            # to another mode leaves no exclusion behind.
            if not loaded:
                for k in self._gate_why.get(c, {}):
                    self.excl[c].discard(k)
            self._gate_why[c] = {}
            if c in gate and rule is not None and 0 <= int(rule.b) < self.exp.n_channels:
                name_b = self.exp.channels[int(rule.b)]
                for k, snr in gate[c].items():
                    why = gate_reason(name_b, snr, need)
                    if why is None or not (0 <= int(k) < len(self.cells)) \
                            or c not in self.cells[int(k)]:
                        continue
                    k = int(k)
                    if loaded and k not in self.excl[c]:
                        continue                      # you included it again before saving
                    self.excl[c].add(k)
                    self._gate_why[c][k] = why
                    gated.setdefault(c, []).append(k)
        n = sum(1 for c in self.cells if any(k in self.follow for k in c))
        red = out.get("redrawn", {})
        pct = ", ".join(f"{LABELS[c].lower()} {v:.0%}" for c, v in red.items())
        gate_txt = "".join(
            f" IF rule: {len(ks)} {LABELS[c].lower()} ROI(s) excluded for no "
            f"{self.exp.channels[int(self._track_rule(c, out).b)]} signal (cell "
            f"{', '.join(str(k + 1) for k in sorted(ks))}) - tick them in the list to "
            f"include them anyway." for c, ks in gated.items() if not loaded)
        warn = "" if loaded else background_warning(out.get("background") or {},
                                                     channels=list(self.exp.channels))
        self.lbl_track.setText(f"Tracked {n} cells, {self.exp.n_timepoints} timepoints." + gate_txt
                               + (f"<br><b style='color:{self._warn_colour()}'>{warn}</b>"
                                  if warn else ""))
        self.lbl_track.setToolTip(f"ROIs redrawn at every timepoint ({pct}); where a redraw "
                                  f"looked wrong the previous outline was moved with the cell "
                                  f"instead (noted per cell in QC). After a change to one cell, "
                                  f"only what it affects is tracked again, by itself.")
        self.progress.reset("Tracking finished.")
        self.btn_export.setEnabled(True)
        self._refresh()
        self._sync_traces(full=True)
        self._sync_graphs()
        if not quiet and (self._page != P_GRAPHS or not loaded):
            self._show_page(P_TRACK)                # 4.0: the Track & check page
        if not quiet or self._page != P_DRAW:
            self._show_traces()
        self.set_status(f"Tracked {n} cells." + gate_txt)      # (the hint says what next)
        if warn:                          # V2.7: an object in the background region - redraw?
            self._bg_box = QMessageBox(QMessageBox.Warning, "Object in the background region", warn,
                                       parent=self)
            redraw = self._bg_box.addButton("Redraw background", QMessageBox.AcceptRole)
            self._bg_box.addButton("Keep it", QMessageBox.RejectRole)
            self._bg_box.setModal(False)
            self._bg_box.buttonClicked.connect(
                lambda b: self._redraw_background() if b is redraw else None)
            self._bg_box.show()
            self.set_status(warn)
        if not loaded:                    # a milestone: the tracking is saved right away
            self._mark_dirty()
            self._autosave()

    # ============================================================ traces
    def _why(self, comp: str) -> Dict[int, str]:
        out = {}
        notes = {q.index: "; ".join(q.reasons) for q in self.qc.get(comp, []) if not q.passed}
        gate = self._gate_why.get(comp, {})
        for k in self._live(comp):
            if k in self.excl[comp]:
                out[k] = f"excluded by the IF rule: {gate[k]}" if k in gate else \
                    "excluded by you"
            elif k in notes:
                out[k] = "QC note: " + notes[k]
            else:
                out[k] = "included"
        return out

    def _measured(self, comp: str):
        """(Measurements of EVERY channel - all channels are always measured in every
        ROI, so every channel and every ratio pair is shown and exported -, the
        channel indices)."""
        M = self.track["meas"][comp]
        return M, list(range(M.n_channels))

    def _prefer(self, comp: str, M) -> List[str]:
        """Trace quantities to open on, best first: your key quantities
        (Settings.resp_quantity, R/R0 first), then R/R0 of the rule's two channels,
        then F/F0 of its channel A."""
        prefer = sorted((q.strip() for q in str(self.settings.resp_quantity or "").split(";")
                         if q.strip()), key=lambda q: 0 if q.startswith("R/R0") else 1)
        rule = self._rule(comp)
        names = list(M.channels)
        a = self.exp.channels[int(rule.a)] if 0 <= int(rule.a) < self.exp.n_channels else ""
        bi = rule.helper_list()[0] if rule.effective_mode() == HELP else int(rule.b)
        b = self.exp.channels[bi] if rule.effective_mode() != "only" \
            and 0 <= bi < self.exp.n_channels else ""
        if a in names and b in names:
            prefer.append(f"R/R0 - {a}/{b}")
        if a in names:
            prefer.append(f"F/F0 - {a}")
        return prefer

    def _prefer_sheets(self, comp: str, M) -> List[str]:
        """Export graphs chosen by default: your key quantities, else the rule's
        R/R0 (A/B) and F/F0 (A) - as sheet names."""
        got = preferred_sheets(M, self.settings)
        if got:
            return got
        from ..excel import short_tags
        tags = dict(zip(M.channels, short_tags(M.channels)))
        out = []
        for q in self._prefer(comp, M):
            if q.startswith("R/R0 - "):
                a, b = q[7:].split("/", 1)
                if a in tags and b in tags:
                    out.append(f"dRR_{tags[a]}_over_{tags[b]}")
            elif q.startswith("F/F0 - ") and q[7:] in tags:
                out.append(f"dFF_{tags[q[7:]]}")
        return out

    def _sync_traces(self, full: bool = False) -> None:
        comp = self.view_comp
        if self.track is None or comp not in self.track["meas"]:
            if self.track is not None:
                self.traces.clear(f"No {LABELS[comp].lower()} ROIs were tracked - choose "
                                  f"another Compartment, or add some and track again.")
            return
        live = self._live(comp)
        inc = [k for k in live if k not in self.excl[comp]]
        if full:
            self._export_context()
            M, _idx = self._measured(comp)
            a = self.exp.channels[min(int(self._rule(comp).a), self.exp.n_channels - 1)]
            ref = M.channels.index(a) if a in M.channels else 0
            self.traces.set_data(M, live, inc, self._why(comp), LABELS[comp],
                                 int(self.q_base.value()) - 1, ref, self._prefer(comp, M))
            self.traces.set_time(self.cur_t)
        else:
            self.traces.set_included(inc, self._why(comp))
        self._sync_graphs()

    # ============================================================ export
    def _export_data(self) -> Dict[str, dict]:
        comps = {}
        for c in self.follow:
            if c not in self.track["meas"] or not self._live(c):
                continue
            M, _idx = self._measured(c)             # every channel, every ratio pair
            live = self._live(c)
            wm = self._why(c)
            comps[c] = dict(label=LABELS[c], name=FILE_NAMES[c], M=M, cells=live,
                            include={k: int(k not in self.excl[c]) for k in live},
                            why={k: wm.get(k, "") for k in live}, qc=self.qc.get(c) or None,
                            seeds=[cell.get(c) or _blank() for cell in self.cells],
                            channel=int(self._rule(c).a), rois=self.track["rois"][c])
        return comps

    def _provenance(self, comps) -> dict:
        """What the exported files record about how they were made (provenance.py):
        the tracking rules, the tracker's own parameters, the .nd2 fingerprint."""
        names = list(self.exp.channels)
        trk = self.track or {}
        rules = [d for d in (trk.get("rules") or []) if isinstance(d, dict)] or \
            [r.to_dict(names) for c, r in self.rules.items() if c in comps]
        return dict(rules=rules, track_params=trk.get("params") or None,
                    fingerprint=self._fp(),
                    nd2_path=str(self.exp.nd2_path), comps=list(comps),
                    bg_auto=bool(self._bg_auto), redrawn=trk.get("redrawn") or None,
                    bg_kind=self._bg_kind, background=trk.get("background") or None,
                    bg_um2=(float(self.background.area) * self.exp.um_per_px ** 2
                            if self.background is not None else None),
                    session_id=str(getattr(self, "session_id", "") or ""),
                    detector=" ".join(t for t in (
                        self._detector_used.methods_text()
                        if getattr(self, "_detector_used", None) is not None else "",
                        # 4.5: a movie done with smart detect says how its cells were chosen
                        str((getattr(self, "_smart", None) or {}).get("methods") or "")) if t)
                    or None)

    def _choose_outputs(self) -> None:
        if self.track is None:
            QMessageBox.information(self, "Track first", "Press TRACK & MEASURE first.")
            return
        comps = self._export_data()
        if not comps:
            QMessageBox.information(self, "Nothing to export", "No followed ROIs were measured.")
            return
        self.settings.baseline_timepoint = int(self.q_base.value())
        cat = catalog(comps, self.settings)
        std = standard(cat, {c: self._prefer_sheets(c, d["M"]) for c, d in comps.items()})
        keys_all = {it["key"] for it in cat}
        chosen = [k for k in (self.settings.export_list or []) if k in keys_all] or std
        # v2.2: a list remembered before the Prism graphs existed gets them with the .pzfx
        chosen += [k.replace("|prism", "|prismgraph") for k in chosen if k.endswith("|prism")
                   and k.replace("|prism", "|prismgraph") in keys_all
                   and k.replace("|prism", "|prismgraph") not in chosen
                   and k.replace("|prism", "|prismgraph") not in (self.settings.export_list or [])
                   and not getattr(self.settings, "seen_prismgraph", False)]
        self.settings.seen_prismgraph = True
        # v2.3: a list remembered before the Methods text existed gets it once
        if "*|methods" in keys_all and "*|methods" not in chosen \
                and not getattr(self.settings, "seen_methods", False):
            chosen.append("*|methods")
        self.settings.seen_methods = True
        dlg = ExportDialog(cat, chosen, std,
                           f"{Path(self.exp.out_dir).name} / Export_<date>_<time>", self,
                           template=self.settings.prism_template,
                           prefix=getattr(self, "prefix", "") or movie_stem(self.exp.nd2_path)[:40],
                           graph_look=GS.style_summary(self.settings.graph_style),
                           graph_style=dict(self.settings.graph_style or {}),
                           folder=self._export_folder(), usual=str(self.exp.out_dir))
        if dlg.exec() != QDialog.Accepted:
            return
        keys = dlg.keys()
        # 1.2: the folder chosen there ('Save in'), kept for this movie's next export;
        # the run's own autosaves / SAVE stay in the results folder
        self._export_root = dlg.folder() if dlg.folder() != str(self.exp.out_dir) else None
        self.settings.prism_template = dlg.template
        if dlg.prefix() != getattr(self, "prefix", ""):
            self._mark_dirty()                  # the file name is part of the session
        self.prefix = dlg.prefix()
        self._export_context()                  # the graph title's {file}
        if dlg.chk_remember.isChecked():
            self.settings.export_list = keys
            save_settings(self.settings, self.exp)
        self._run_export(comps, keys)

    def _export_folder(self) -> str:
        """1.2: where the next export goes: the folder chosen in the export list
        ('Save in'), else this movie's results folder."""
        return str(getattr(self, "_export_root", None) or self.exp.out_dir)

    def _run_export(self, comps: Dict[str, dict], keys: List[str]) -> None:
        stem = clean_prefix(getattr(self, "prefix", "")) or movie_stem(self.exp.nd2_path)[:40]
        # 1.2: the long-path check knows the list and the folder; it may answer with
        # shorter names or another folder (self._path_fix)
        self._pending_export = dict(keys=list(keys), root=self._export_folder())
        self._path_fix = None
        self._path_note = ""
        if not self._paths_ok(stem, comps):
            return
        fix = self._path_fix or {}
        if fix.get("root") and fix["root"] != self._export_folder():
            self._export_root = fix["root"]         # another folder chosen in the warning
        root = fix.get("root") or self._export_folder()
        title = stem if fix.get("stem") else None   # graph titles keep the whole name
        stem = fix.get("stem") or stem
        tag, fname = fix.get("tag"), fix.get("folder_name")
        state, anchors, rois, bg, shape, t0 = self._roi_state("export")
        track = self.track                          # the tracking is saved with the ROIs
        prov = self._provenance(comps)              # rules, tracker parameters, fingerprint
        nd2 = str(self.exp.nd2_path)
        out_dir = str(self.exp.out_dir)
        # 4.0: the export holds its OWN data - it carries on when the next movie opens
        exp = copy.copy(self.exp)
        settings = copy.deepcopy(self.settings)
        comps = {c: dict(d) for c, d in comps.items()}
        background = self.background
        reader = self._reader_factory()
        need_src = any(k.endswith(("|roi_drawn", "|roi_last", "|roi_every"))
                       or k in ("*|tiffs", "*|views") for k in keys)
        path_note = self._path_note

        def roi_file(folder: Path) -> Path:         # runs in the export's thread
            used = save_roi_file(Path(folder) / f"{stem}_ROIs.npz", anchors, bg, shape,
                                 t0 + 1, state=state, comps=rois, track=track)
            record_run(nd2, used)                   # remembered as a run of this .nd2
            return used

        def work(progress=None, cancelled=None):
            src, own = None, False
            # 4.0: an export cut off (cancelled, failed, the program killed) is clearly
            # marked: a note file in it until it has finished (the folder keeps its name,
            # so the long-path plan still holds), '_INCOMPLETE' added when it stopped
            from ..exportpaths import export_folder_name
            name = fname or export_folder_name()
            folder, n = Path(root) / name, 2
            while exists(folder):
                folder, n = Path(root) / f"{name}_{n}", n + 1
            marker = folder / EXPORT_MARKER
            marked = {"on": False}

            def prog(f, m="", *a, **k):
                if not marked["on"] and is_dir(folder):
                    try:
                        marker.write_text("This export was not finished: some files may "
                                          "be missing. Export again.", encoding="utf-8")
                        marked["on"] = True
                    except OSError:
                        pass
                return progress(f, m) if progress else True
            try:
                if need_src:                        # its own reader of the movie
                    src, own = reader()
                out = run_export(root, exp, settings, comps, keys, src=src,
                                 background=background, t0=int(t0 or 0), roi_file_fn=roi_file,
                                 prefix=stem, provenance=prov, folder_name=folder.name,
                                 tag=tag, title=title, progress=prog)
                try:
                    if marker.exists():
                        marker.unlink()
                except OSError:
                    pass
            except BaseException:
                try:
                    if is_dir(folder):
                        os.replace(folder, folder.with_name(folder.name + "_INCOMPLETE"))
                except OSError:
                    pass
                raise
            finally:
                if src is not None and own:
                    try:
                        src.close()
                    except Exception:                              # noqa: BLE001
                        pass
                reader.release()                     # (never opened: its pin goes)
            # what happens even when the window has closed meanwhile
            try:
                from .. import outlog                # V2.8: the log of every save
                outlog.record("export", Path(nd2).name, out["files"],
                              f"Export of {Path(nd2).name}")
            except Exception:                                      # noqa: BLE001
                pass
            try:
                from .. import batchqueue
                if batchqueue.position(nd2) is not None:
                    batchqueue.mark(nd2, "exported")
            except Exception:                                      # noqa: BLE001
                pass
            _results_written(nd2, out_dir, "export", extra=[out["folder"]])
            keep_copy_task(nd2, out_dir, extra=[out["folder"]])
            return out

        if not self.export_in_background:           # Batch analysis: it waits for it
            self._start(FuncJob(work), self._on_exported, f"Exporting {len(keys)} item(s)...")
            return

        def task_fn(report, cancelled):
            return work(progress=lambda f, m="": report(f, detail=str(m).split("\n")[0]),
                        cancelled=cancelled)

        def done(t) -> None:
            self._bg_tasks.discard(t)
            reader.release()                       # (a job cancelled before it started)
            if self._closed:
                return
            try:
                if t.state == TK.DONE:
                    self._path_note = path_note
                    self._on_exported(t.result, background_task=True)
                elif t.state == TK.FAILED:
                    self.set_status(f"The export stopped because of an error: {t.error}")
                    W.Toast(self, "Export failed", t.error or "Unknown error", ms=15000)
                else:
                    self.set_status("Export cancelled - nothing more was written.")
            except RuntimeError:                   # the window is gone
                pass
        task = TK.center().submit("export", f"Export of {Path(nd2).name} ({len(keys)} items)",
                                  task_fn, on_done=done,
                                  data={"folder": str(root), "path": nd2})
        self._bg_tasks.add(task)
        self.set_status(f"Exporting {len(keys)} item(s) in the background (see the task list "
                        f"at the bottom right) - you can keep working or open the next movie.")

    def _reader_factory(self):
        """4.0: how a background job gets its OWN reader of this movie (it carries on
        after this window - and its reader - closed): a new reader of the .nd2 (the
        local copy of a lab-folder movie), at the same stage position. A source that
        is not an .nd2 file (in memory: the tests' synthetic movies) is shared as it
        is. Returns make() -> (source, close_it_afterwards)."""
        from ..nd2io import ND2Source, open_source
        if isinstance(self.src, ND2Source):
            local = self._local_movie or str(self.exp.nd2_path)
            pos = int(getattr(self.src, "position", 0) or 0)
            from .. import transfers
            transfers.pin(local)                     # 4.0: the cache copy stays until the
                                                     # job has closed its reader

            class _Pinned:
                """The job's reader: closing it also lets the cache copy go."""

                def __init__(self, s) -> None:
                    self._s = s

                def __getattr__(self, n):
                    return getattr(self._s, n)

                def close(self) -> None:
                    try:
                        self._s.close()
                    finally:
                        transfers.unpin(local)

            state = {"made": False, "released": False}

            def make():
                state["made"] = True
                try:
                    s = open_source(local)
                except BaseException:
                    transfers.unpin(local)
                    raise
                if pos:
                    s.position = pos
                return _Pinned(s), True

            def release() -> None:
                """The job ended without opening its reader (cancelled before it
                started): its pin goes too."""
                if not state["made"] and not state["released"]:
                    state["released"] = True
                    transfers.unpin(local)
            make.release = release
            return make
        shared = self.src

        def make_shared():
            return shared, False
        make_shared.release = lambda: None
        return make_shared

    def bg_busy(self) -> bool:
        """4.0: a background task of this window (export, TIFFs) has not reported back
        yet (tests wait for it; Next movie never does)."""
        return bool(self._bg_tasks)

    def _paths_ok(self, stem: str, comps: Dict[str, dict]) -> bool:
        """V3.0: with Windows' long paths off, warn before an export whose paths are
        too long for Explorer (over 259 characters) or Excel (a workbook over 218).
        1.2: the warning offers 'Shorten names for me' (default), 'Choose another
        folder...', 'Turn on Windows long paths', 'Export anyway' and Cancel; a
        batch run (self._auto_shorten) shortens by itself and says so
        (self._path_note). The answer: True = export, with self._path_fix =
        dict(root, stem, tag, folder_name) when something changed."""
        from ..export import export_names
        from ..syscheck import long_paths_enabled
        if long_paths_enabled() is not False:       # on, a Mac, or not readable: as before
            return True
        pend = getattr(self, "_pending_export", None) or {}
        keys = pend.get("keys") or [it["key"] for it in catalog(comps, self.settings)]
        root = str(pend.get("root") or self._export_folder())
        t0 = int(self.t0 or 0)
        while True:
            plan = export_names(root, self.exp, self.settings, comps, keys, stem, t0)
            if not plan["bad"]:
                if root != str(pend.get("root") or self._export_folder()):
                    self._path_fix = dict(root=root)
                return True
            fit = plan["fit"]
            fix = dict(root=root, stem=fit.stem, tag=fit.tag, folder_name=fit.folder_name)
            if getattr(self, "_auto_shorten", False):        # batch: no questions
                self._path_fix = fix
                self._path_note = self._shorten_words(plan, fit)
                return True
            answer = self._ask_long_paths(plan, fit, root)
            if answer == "shorten":
                self._path_fix = fix
                self._path_note = self._shorten_words(plan, fit)
                return True
            if answer == "anyway":
                if root != str(pend.get("root") or self._export_folder()):
                    self._path_fix = dict(root=root)
                return True
            if answer == "folder":
                new = self._pick_export_folder(root)
                if new:
                    root = new
                continue
            if answer == "turn_on":
                from .syscheckdlg import turn_on_long_paths
                turn_on_long_paths(self)            # says what happened, in words
                if long_paths_enabled() is not False and not any(
                        p.lower().endswith((".xlsx", ".csv")) for p in plan["bad"]):
                    return True                     # on now, and Excel can open everything
                continue                            # ask again (Excel's limit stays)
            return False                            # Cancel

    @staticmethod
    def _shorten_words(plan: dict, fit) -> str:
        """'Shorten names for me' in one line (the warning, the batch log)."""
        parts = []
        if fit.stem != plan["stem"]:
            parts.append(f"name for the files '{plan['stem']}' -> '{fit.stem}'")
        from ..exportpaths import is_short_folder
        if is_short_folder(fit.folder_name):
            parts.append(f"export folder -> {fit.folder_name}")
        txt = (f"Long paths: names shortened ({'; '.join(parts) or 'no change'}), longest "
               f"path {plan['longest']} -> {fit.longest} characters")
        if not fit.ok:
            txt += " - still too long for Explorer: choose a folder higher up"
        return txt + "."

    def _long_path_box(self, plan: dict, fit, root: str):
        """The long-path warning (tests click its buttons) -> (box, {answer: button})."""
        from ..exportpaths import EXCEL_MAX, WINDOWS_MAX, is_short_folder, tail
        from ..syscheck import long_paths_enabled
        on = long_paths_enabled() is True
        n_bad = len(plan["bad"])
        if fit.ok:
            how = (f"<b>Shorten names for me</b>: name for the files <b>{fit.stem}</b>"
                   + ("" if not is_short_folder(fit.folder_name) else
                      f", export folder <b>{fit.folder_name}</b>")
                   + f" - the longest path is then {fit.longest} characters"
                   + (" (Excel opens every workbook)." if fit.excel_ok else
                      f" (within Windows' {WINDOWS_MAX}; Excel may not open the deepest "
                      f"workbooks - a folder higher up fixes that)."))
        else:
            how = (f"Even the shortest names leave paths of {fit.longest} characters: "
                   f"<b>Choose another folder...</b> higher up (e.g. C:\\Results) is the real fix.")
        state = (f"Windows' long paths are on now, but Excel never opens a workbook whose path "
                 f"is over {EXCEL_MAX} characters (and Explorer may still have trouble over "
                 f"{WINDOWS_MAX})." if on else
                 f"Windows' long paths are off on this computer, so Explorer may not open paths "
                 f"over {WINDOWS_MAX} characters, and Excel never opens a workbook whose path "
                 f"is over {EXCEL_MAX}.")
        text = (f"{n_bad} file{'s' if n_bad != 1 else ''} of this export would have paths of up "
                f"to <b>{plan['longest']} characters</b>. {state}<br><br>{how}")
        box = QMessageBox(QMessageBox.Warning, "Long file paths", text, parent=self)
        box.setTextFormat(Qt.RichText)
        box.setDetailedText(
            f"Folder: {root}\n\nLongest path now ({plan['longest']}):\n"
            f"{max(plan['paths'], key=len)}\n\nLongest path with the shorter names "
            f"({fit.longest}):\n{fit.longest_path}\n\nName for the files: {fit.stem}\n"
            f"Export folder: {fit.folder_name}")
        b = {"shorten": box.addButton("Shorten names for me", QMessageBox.AcceptRole),
             "folder": box.addButton("Choose another folder...", QMessageBox.ActionRole),
             "turn_on": box.addButton("Turn on Windows long paths", QMessageBox.ActionRole),
             "anyway": box.addButton("Export anyway", QMessageBox.ActionRole),
             "cancel": box.addButton(QMessageBox.Cancel)}
        b["shorten"].setToolTip(f"New longest path: {tail(fit.longest_path)}")
        b["shorten"].setProperty("primary", True)       # the theme's main-action colour
        b["turn_on"].setToolTip("Windows asks for administrator approval. Explorer and Excel "
                                "may still not open very long paths even then.")
        b["turn_on"].setVisible(not on)
        box.setDefaultButton(b["shorten"])
        return box, b

    def _ask_long_paths(self, plan: dict, fit, root: str) -> str:
        """'shorten', 'folder', 'turn_on', 'anyway' or '' (Cancel)."""
        box, b = self._long_path_box(plan, fit, root)
        box.exec()
        hit = box.clickedButton()
        return next((k for k, v in b.items() if v is hit and k != "cancel"), "")

    def _pick_export_folder(self, start: str) -> str:
        """Another folder for this export (refused plainly if it cannot be written);
        '' = none chosen."""
        from ..safety import folder_problem, plain_path
        d = QFileDialog.getExistingDirectory(self, "Save the export in", start)
        if not d:
            return ""
        why = folder_problem(d)
        if why is not None:
            QMessageBox.warning(self, "Cannot save there",
                                f"PeterPiper cannot write in {plain_path(d)}: {why}. "
                                f"Choose another folder.")
            return ""
        return str(Path(d))

    def _on_exported(self, out: dict, background_task: bool = False) -> None:
        """The export finished (4.0: usually a background task - then the window's own
        job, if any, is left alone). The log, the queue mark and the copies / uploads
        were done by the export itself."""
        if not background_task:
            self._busy(False)
            self.progress.reset("Export finished.")
        self._exported = out["folder"]
        n = len(out["files"])
        self._notify("Exported", f"{n} file(s) written to {out['folder']}", out["folder"])
        self.set_status(f"Exported {n} file(s) to {out['folder']}"
                        + (f" ({self._path_note})" if getattr(self, "_path_note", "") else ""))
        self._autosave()                       # a milestone (if anything changed)
        self._since_save = False                # the export has the ROI file with the tracking
        self.lbl_save_info.setText(f"Exported {datetime.now():%H:%M} (with its ROI file).")
        self._emit("exported", nd2=str(self.exp.nd2_path), folder=str(out["folder"]),
                   out_dir=str(self.exp.out_dir))
        self._update_queue()
        self._update_next()

    # ======================================================== live graph
    def _export_stem(self) -> str:
        """Your name for the files (export dialog), else the .nd2 name (40 chars) -
        the same as the export uses."""
        return clean_prefix(getattr(self, "prefix", "")) or movie_stem(self.exp.nd2_path)[:40]

    def _export_context(self) -> None:
        """The trace panel's graph title ({file}, {comp}) uses the export's names."""
        if hasattr(self, "traces"):
            self.traces.set_export_context(self._export_stem(), LABELS.get(self.view_comp, ""),
                                           str(Path(self.exp.out_dir) / "Graphs"))

    def _graph_style_changed(self, style: dict) -> None:
        """You changed the graph look ('As exported' view): the PNG export draws
        it, it is remembered for next time and kept with this session."""
        self.settings.graph_style = dict(style or {})
        save_settings(self.settings, self.exp)
        self._mark_dirty()

    def _prism_style_file(self) -> str:
        """Your own Prism style file (export dialog, 'Choose style...'), if usable."""
        tpl = str(getattr(self.settings, "prism_template", "") or "")
        return tpl if tpl.lower().endswith(".prism") and exists(tpl) else ""

    def _ask_save_graph(self, what: str, folder: str, name: str):
        """The 'Save this graph' dialog -> (folder, name, formats) or None (tests
        replace this)."""
        dlg = SaveGraphDialog(what, folder, name, self._graph_formats,
                              self._prism_style_file(), self,
                              graph_style=self.traces.style())
        if dlg.exec() != QDialog.Accepted:
            return None
        return dlg.folder(), dlg.name(), dlg.formats()

    def _export_graph(self, quantity: str) -> None:
        """'Save this graph...' in the trace panel: the quantity shown, included
        cells only, as .prism (data, titles and this look - the closest Prism
        look where Prism cannot draw it) / PNG / SVG (exactly as shown). Written in the background; nothing is replaced."""
        if self._busy_now():
            QMessageBox.information(self, "Still working", "Wait for the current job to "
                                                           "finish, or press Stop.")
            return
        comp = self.view_comp
        if self.track is None or comp not in self.track["meas"]:
            QMessageBox.information(self, "Nothing to save yet", "Press TRACK & MEASURE "
                                    "first: the graph is made from the tracked cells.")
            return
        x, y, names, xl, yl = self.traces.current_series()
        if y.ndim != 2 or y.shape[1] == 0:
            QMessageBox.information(self, "No cells included", "No cell is included in this "
                                    "graph - tick at least one cell in the list.")
            return
        style = self.traces.style()
        q = GS.quantity_title(quantity)
        n = int(y.shape[1])
        what = (f"{LABELS[comp]} - {q}: {n} included cell{'s' if n != 1 else ''}, "
                f"{GS.style_summary(style)}.")
        got = self._ask_save_graph(what, self._graph_folder or
                                   str(Path(self.exp.out_dir) / "Graphs"),
                                   graph_file_name(self._export_stem(), FILE_NAMES[comp], q))
        if not got:
            return
        folder, name, formats = got
        if not formats:
            return
        self._graph_folder, self._graph_formats = str(folder), list(formats)
        b = int(self.q_base.value())
        tpl = self._prism_style_file()
        from ..prismfile import template_takes_style
        shown = (GS.prism_summary(style) if template_takes_style(tpl)
                 else "the look of your own Prism template")
        notes = (f"{LABELS[comp]} - {Path(self.exp.nd2_path).name}. {n} included cells; X = "
                 f"time from the baseline (timepoint {b} = 0). Values are background-"
                 f"subtracted. The graph shows {shown} of the included cells (SEM = SD / "
                 f"sqrt(n), SD with n - 1). Saved from the trace panel by {APP_NAME} "
                 f"{__version__}.").replace("±", "+/-")
        self._start(FuncJob(save_graph_files, folder, name, formats, x, y, names, style, xl, yl,
                            self.traces.current_title(), q, notes=notes,
                            nd2_name=movie_stem(self.exp.nd2_path),
                            template=tpl or None),
                    self._on_graph_saved, "Saving the graph...")

    def _on_graph_saved(self, files) -> None:
        self._busy(False)
        files = [plain_path(f) for f in (files or [])]
        self._graph_saved = files
        from .. import outlog
        outlog.record("graph", Path(self.exp.nd2_path).name, files, "Save graph")
        try:                                    # 4.5: to the copy folder / the lab folder,
            from .. import transfers            # when 'What goes where' says graphs go there
            transfers.after_written(files, kind="compare")
        except Exception:                                          # noqa: BLE001
            pass
        self.progress.reset("Graph saved.")
        folder = str(Path(files[0]).parent) if files else ""
        self._notify("Graph saved", "; ".join(files), folder)
        self.set_status(f"Graph saved: {', '.join(Path(f).name for f in files)} in {folder}")
        self._update_next()

    # ========================================================= ROI files
    def _roi_state(self, kind: str = "saved", cached_fp: bool = False):
        """Everything an ROI file records (DESIGN_V23 Contract 2): the V2.2 keys
        (an older PeterPiper still reads the ROIs) plus where / when / with what it
        was made. kind: "session" (autosave) | "export" | "saved" (Save ROIs now)."""
        comps = {c: [cell.get(c) or _blank() for cell in self.cells] for c in COMPS
                 if self._live(c)}
        anchors = [next((cell[c] for c in COMPS if c in cell), _blank()) for cell in self.cells]
        e = self.exp
        names = list(e.channels)
        from .. import users                       # V2.9: whose analysis this is
        det = getattr(self, "_detector_used", None)
        state = dict(v2=True, version=__version__, app=APP_TITLE, user=users.current() or "",
                     detector=(det.to_dict() if det is not None else None),
                     nd2=Path(e.nd2_path).name, t0=self.t0,
                     bg_auto=self._bg_auto, bg_kind=self._bg_kind,
                     boundaries=self._boundaries_state(),
                     cells=[{c: int(getattr(r, "channel", 0)) for c, r in cell.items()}
                            for cell in self.cells],
                     excl={c: sorted(int(k) for k in v) for c, v in self.excl.items()},
                     channels=names, prefix=getattr(self, "prefix", ""),
                     follow=[[c, [e.channels[i] for i in v]] for c, v in self.follow.items()],
                     rules=[r.to_dict(names) for r in self.rules.values()],
                     # v2.3 (Contract 2)
                     saved=datetime.now().isoformat(timespec="seconds"),
                     session_id=self.session_id, nd2_path=str(e.nd2_path),
                     fingerprint=self._fp(cached_only=cached_fp),
                     exp=dict(um_per_px=float(e.um_per_px),
                              seconds_per_frame=float(e.seconds_per_frame),
                              n_timepoints=int(e.n_timepoints), width=int(e.width),
                              height=int(e.height), channels=names,
                              bit_depth=int(e.bit_depth)),
                     baseline=int(self.q_base.value()),
                     # as shown (within this movie's timepoints), so a reloaded
                     # session packs identically (V2.5 content key)
                     drift=[int(min(self.sp_dfrom.value(), self.sp_dto.value())),
                            int(max(self.sp_dfrom.value(), self.sp_dto.value()))],
                     track_params=(self.track or {}).get("params") or None,
                     track_settings=self._track_settings(),
                     graph_style=dict(getattr(self.settings, "graph_style", None) or {}),
                     kind=kind)
        tparts = getattr(e, "time_parts", lambda: [])()  # 4.4: a movie with several time
        if tparts:                                       # steps keeps them with the run
            state["exp"]["parts"] = [[int(f), float(st)] for f, st in tparts]
        if self._based_on:
            state["based_on"] = str(self._based_on)      # the earlier run you loaded
        if getattr(self, "_smart", None):                # 4.5: done with smart detect - the
            state["smart"] = dict(self._smart)           # cell type, what each channel was for
        if getattr(self, "_made", None) is not None:     # 4.5: how many cells were added by
            n = sum(1 for cell in self.cells if cell)    # hand (click, draw, split) / removed
            state["made"] = dict(hand=min(n, int(self._made.get("hand", 0))),
                                 removed=int(self._made.get("removed", 0)))
        if self.overrides:                               # 4.0: the troubleshooter's choices
            from ..roifile import overrides_state
            state["overrides"] = overrides_state(self.overrides, names)
        if self.track is None and self._prev_track is not None:
            # 4.0: an update was pending: the earlier tracking is kept, marked stale, with
            # what it was made from - reloaded, only what changed is tracked again
            state["track_stale"] = True
            state["track_snap"] = _norm_snap(self._prev_snap)
        return state, anchors, comps, self.background, (e.height, e.width), \
            int(self.t0 or 0)

    def _save_rois(self, silent: bool = False, note: Optional[str] = None):
        """SAVE / Save ROIs now: the ROI file with the tracking (kind "saved"); 1.1:
        with your short note (note None: the one typed under the steps)."""
        if not any(self.cells):
            if not silent:
                QMessageBox.information(self, "No ROIs", "There are no ROIs to save yet.")
            return None
        if note is None:
            note = self.ed_note.text() if hasattr(self, "ed_note") else ""
        note = " ".join(str(note or "").split())[:120]
        self._settle_tracking()                 # 4.0: a pending update first
        state, anchors, comps, bg, shape, t0 = self._roi_state("saved")
        state["note"] = note
        try:
            path = save_roi_file(roi_path(self.exp.out_dir, self.exp.nd2_path), anchors, bg,
                                 shape, t0 + 1, state=state, comps=comps,
                                 track=self._track_to_save())
        except Exception as exc:                                   # noqa: BLE001
            QMessageBox.critical(self, "Could not save the ROIs", error_text(exc))
            return None
        record_run(self.exp.nd2_path, path)
        self._since_save = False
        shown = f"Saved: {note}" if note else "Saved"
        info = f"Saved {datetime.now():%H:%M} - in Compare as '{shown}'."
        self.lbl_save_info.setText(info)
        self.lbl_save_info.setToolTip(str(path))
        if note and hasattr(self, "ed_note"):
            self.ed_note.clear()
            self.ed_note.setPlaceholderText(f"Note (optional) - last: {note}")
        self._queue_mark("saved")
        self._emit("saved", nd2=str(self.exp.nd2_path), path=str(path), n_cells=self._n_cells())
        try:                                    # 1.2.2: SAVE is in 'Saved files' too
            from .. import outlog
            outlog.record("saved", Path(self.exp.nd2_path).name, [str(path)],
                          f"SAVE{': ' + note if note else ''}")
        except Exception:                                          # noqa: BLE001
            pass
        self._keep_copy(uploads="save")         # 1.2.2 second copy; 4.0 uploads
        self._refresh_smart()                   # a SAVE can unlock Smart auto-select
        if not silent:
            what = ("with the tracking (every ROI at every timepoint)" if self.track is not None
                    else "without tracking (press TRACK & MEASURE, then SAVE again to keep it)")
            self._notify("ROIs saved", f"{info} The ROIs {what}: {path} - File > Earlier "
                                       f"analyses of this file loads it again.",
                         str(Path(path).parent))
        return path

    def _load_rois(self) -> None:
        if self._busy_now():
            return
        start = self.exp.out_dir if is_dir(self.exp.out_dir) else \
            str(Path(self.exp.nd2_path).parent)
        path, _ = QFileDialog.getOpenFileName(
            self, "Load saved ROIs", start,
            "PeterPiper ROI files (*_ROIs*.npz *_session_*.npz);;All .npz (*.npz)")
        if path:
            self._autosave()                    # what you have now is kept first
            self._load_roi_file(path)

    def _load_roi_file(self, path) -> None:
        chans = list(self.exp.channels)

        def read(progress):                          # 1.2: in the background, with a bar
            progress(None, "Reading the ROIs", detail=str(path))
            parts = load_roi_file(path), load_roi_state(path)
            progress(None, "Reading the tracking and measurements", detail=str(path))
            return parts + (load_roi_track(path, channels=chans),)
        try:
            (anchors, bg, (h, w), seg), (state, comps), track = W.run_with_progress(
                self, f"Opening {W.place_name(path)}", read)
        except Exception as exc:                                   # noqa: BLE001
            QMessageBox.critical(self, "Could not read that ROI file", error_text(exc))
            return
        self._restoring = True                  # loading is not a change of yours
        try:
            problem = self._load_roi_parts(path, anchors, bg, (h, w), seg, state, comps, track)
        finally:
            self._restoring = False
        self._export_context()                  # its file name (graph title)
        if problem:                             # no usable tracking: offer to track now
            n = sum(1 for c in self.cells if any(k in self.follow for k in c))
            keep = ("It is then saved automatically with this run (in the PeterPiper_sessions "
                    "folder), so next time it loads with its tracking." if
                    getattr(self.settings, "autosave_sessions", True) else
                    "Use SAVE (or export) afterwards to keep it.")
            ans = QMessageBox.question(
                self, "No tracking to show",
                f"{problem}\n\nUntil it is tracked, the outlines stay where they were drawn "
                f"at every timepoint.\n\nTrack now? It takes about {self._eta_s(n)} s. {keep}",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ans == QMessageBox.Yes:
                self._track()

    def _load_roi_parts(self, path, anchors, bg, hw, seg, state, comps, track) -> Optional[str]:
        """Puts a loaded ROI file into the window; returns why its tracking
        cannot be used (None = used, or nothing to track)."""
        h, w = hw
        if (h, w) != (self.exp.height, self.exp.width):
            QMessageBox.warning(self, "Different image size",
                                f"That ROI file was made for a {w} x {h} image; this one is "
                                f"{self.exp.width} x {self.exp.height}.")
            return
        names = list(self.exp.channels)

        def chan(v, saved) -> int:
            if isinstance(v, str) and v in names:
                return names.index(v)
            i = int(v) if not isinstance(v, str) else 0
            if saved and i < len(saved) and saved[i] in names:
                return names.index(saved[i])
            return min(max(0, i), len(names) - 1)

        cells: List[Dict[str, Roi]] = []
        excl = {c: set() for c in COMPS}
        st = state or {}
        if st.get("v2"):
            saved = st.get("channels", [])
            for k, chmap in enumerate(st.get("cells", [])):
                cell = {}
                for c, chi in chmap.items():
                    if c in comps and k < len(comps[c]) and comps[c][k].area:
                        r = comps[c][k]
                        r.kind, r.source, r.channel = c, "manual", chan(chi, saved)
                        cell[c] = r
                cells.append(cell)
            for c, v in st.get("excl", {}).items():
                excl[c] = set(int(k) for k in v)
            t0 = st.get("t0")
            rows = st.get("follow")
            if st.get("prefix"):
                self.prefix = str(st["prefix"])          # the name you chose for the files
        else:                                              # v1.x files
            rws = st.get("rows", [])
            what = {"Nuclei": "nucleus", "Whole cell": "cell", "Cytoplasm": "cytoplasm",
                    "Mitochondria": "mito"}
            prim = what.get(rws[0][0], "nucleus") if rws else "nucleus"
            prim_ch = chan(rws[0][2], None) if rws else 0
            row_ch = {what.get(r[0]): chan(r[2], None) for r in rws}
            deleted = set(int(k) for k in st.get("deleted", []))
            for k, r in enumerate(anchors):
                cell = {}
                if k not in deleted and r.area:
                    r.kind, r.source, r.channel = prim, "manual", prim_ch
                    cell[prim] = r
                    for c, lst in comps.items():
                        if c in COMPS and c != prim and k < len(lst) and lst[k].area:
                            lst[k].kind, lst[k].source = c, "manual"
                            lst[k].channel = row_ch.get(c, prim_ch)
                            cell[c] = lst[k]
                cells.append(cell)
            t0 = st.get("test_t", (seg or 1) - 1)
            rows = None
        self._push_undo()
        self._stop_retrack()
        self._prev_track = self._prev_snap = self._track_snap = None
        from ..roifile import overrides_from_state       # 4.0: per-cell choices
        self.overrides = overrides_from_state(st, names, len(cells))
        # the earlier tracking goes first: rebuilding the rules redraws the view
        self.track, self.qc, self._was_tracked = None, {}, False
        self._stale_rules = False
        self._gate_why = {c: {} for c in COMPS}
        self.traces.clear()
        self.btn_export.setEnabled(False)
        self.cells, self.excl = cells, excl
        md = st.get("made")                              # 4.5: by hand / removed, if recorded
        self._made = (dict(hand=int(md.get("hand") or 0), removed=int(md.get("removed") or 0))
                      if isinstance(md, dict) else None)
        self.t0 = None if t0 is None or not any(cells) else int(min(max(0, t0),
                                                                    self.exp.n_timepoints - 1))
        if bg is not None:
            self.background, self._bg_auto = bg, bool(st.get("bg_auto", False))
            from .. import detectors as DT              # V3.0: the trained auto-detect used
            dd = st.get("detector")
            self._detector_used = DT.Detector.from_dict(dd) if isinstance(dd, dict) else None
            sm = st.get("smart")                        # 4.5: done with smart detect
            self._smart = dict(sm) if isinstance(sm, dict) else None
            k = str(st.get("bg_kind") or "")
            self._bg_kind = k if k in ("auto", "click", "hand", "proposed") else \
                ("auto" if self._bg_auto else "click")
            self._bg_label = ""
            self._bg_changing = False
            self._sync_bg_ui()
        # V2.5 tracker boundary lines (older files have none)
        self.boundaries = self._boundaries_from(st.get("boundaries"), len(cells))
        self._auto_batch = None
        self.auto_row.hide()
        present = [c for c in COMPS if any(c in cell for cell in cells)]
        # v2.3 files keep their rules; older files: one ONLY rule per followed
        # compartment, on the channel most of its ROIs were drawn on
        rules: List[TrackRule] = []
        for d in (st.get("rules") if isinstance(st.get("rules"), list) else []):
            r = TrackRule.from_dict(d, names)
            if r is not None and r.comp in FOLLOW and r.comp not in {q.comp for q in rules}:
                rules.append(r)
        saved_rules = bool(rules)
        if not rules:
            follow = [[c, ch] for c, ch in rows if c in FOLLOW] if rows else \
                [[c, []] for c in present]
            rules = default_rules(follow, cells, names)
        mixed = []
        for r in rules:                     # one kind of ROI drawn on several channels
            chs = [int(getattr(cell[r.comp], "channel", r.a)) for cell in cells if r.comp in cell]
            if len(set(chs)) > 1:
                count = ", ".join(f"{names[i]} for {chs.count(i)}" for i in sorted(set(chs))
                                  if 0 <= i < len(names))
                mixed.append(f"Your {LABELS[r.comp].lower()} ROIs were drawn on different "
                             f"channels ({count}). This version draws and follows each kind of "
                             f"ROI on one image: they will be followed on {names[int(r.a)]} "
                             + ("(their saved tracking rule)" if saved_rules else
                                "(the channel most were drawn on)")
                             + " - change the rule in step 1 if that is wrong.")
        if rules:
            self._set_rules(rules, quiet=True)
        self._restore_view_state(st)            # baseline, drift window, graph look
        if self.t0 is not None:
            self.slider.setValue(self.t0 + 1)
        self._refresh()
        n = sum(1 for c in self.cells if c)
        other = st.get("nd2") and st.get("nd2") != Path(self.exp.nd2_path).name
        # the saved tracking is used when it fits this movie and these cells;
        # otherwise say exactly why (roifile.track_problem)
        problem = track_problem(track, self.exp.n_timepoints, len(self.cells),
                                list(self.follow), st, list(self.exp.channels)) if n else None
        if n and problem is None and track is not None:
            problem = self._other_movie(st)     # measured on other pixels: not used here
        ok_track = n > 0 and problem is None
        if ok_track and st.get("track_stale") and isinstance(st.get("track_snap"), dict):
            # 4.0: saved while an update was pending - brought up to date now (only what
            # changed since that tracking is tracked again)
            self._prev_track, self._prev_snap = track, st.get("track_snap")
            self._was_tracked = True
            self._schedule_retrack()
        elif ok_track:                                 # the saved tracking: no need to re-track
            self._on_tracked(track, loaded=True)
        if self._session_file is not None:
            # this window already saved a session file (the work you had before
            # loading): your changes to the run just loaded go into a NEW one, so
            # that earlier work is never replaced
            old = self.session_id
            self.session_id = history.new_session_id()
            if self.session_id == old:
                self.session_id = f"{old}_2"
            self._session_file = None
        self._based_on = str(path)
        self._last_loaded = str(path)                  # 1.1: load_run_file
        self._dirty = False                            # nothing of yours to save yet
        self._since_save = False
        try:                                           # V2.5: saved again only if it changes
            self._last_key = (read_summary(path) or {}).get("content_key") or None
        except Exception:                                          # noqa: BLE001
            self._last_key = None
        self._save_timer.stop()
        self.set_status(f"Loaded {n} cells from {Path(path).name}"
                        + (f" (saved for {st['nd2']})" if other else "")
                        + (" WITH their tracking - scrub or Play to check the outlines, then "
                           "export (track again only if you change ROIs)." if ok_track else
                           (". " + problem if problem else ". Check them, then TRACK & MEASURE."))
                        + "".join("  " + m for m in mixed))
        if problem and n:
            self.lbl_track.setText(problem)
        if n and self.background is not None and self._bg_auto:
            self._flag_auto_background()
        return problem if n else None

    def _flag_auto_background(self) -> None:
        """V3.0: a run whose background region was placed automatically (before V3.0,
        or by Batch analysis) - say so and offer to place it again by hand."""
        msg = ("The background region of this run was placed automatically - check it (green "
               "outline). A better one: a square with a few dim (untransfected) cells and no "
               "bright one - 'Place it again' shows such squares. The cells keep their "
               "tracking; only the background is measured again.")
        self.set_status(self.lbl_status.text() + "  " + msg)
        W.Toast(self, "Check the background", msg, ("Place it again", self._pick_background),
                ms=15000)

    def _other_movie(self, st: dict) -> Optional[str]:
        """Why an ROI file's saved tracking belongs to ANOTHER movie (None = this
        one): its outlines and measurements were made on that movie's pixels, so
        they must not be shown or exported as this movie's. Decided by the .nd2
        fingerprint when the file has one (a renamed or moved copy of the same
        movie is fine), else by the .nd2 name (files before v2.3)."""
        saved_fp = st.get("fingerprint") if isinstance(st.get("fingerprint"), dict) else {}
        mine = self._fp()
        if saved_fp.get("quick") and mine.get("quick"):
            if history.same_file(saved_fp, mine):
                return None
        elif not (st.get("nd2") and st.get("nd2") != Path(self.exp.nd2_path).name):
            return None
        what = f"another movie ({st['nd2']})" if st.get("nd2") and \
            st.get("nd2") != Path(self.exp.nd2_path).name else \
            "a different version of this movie (same name, different contents)"
        return (f"The tracking saved in this file was made on {what}: its outlines and "
                f"measurements belong to that movie, so they are not used here. The ROIs "
                f"are loaded - press TRACK & MEASURE to measure them on this movie.")

    def _restore_view_state(self, st: dict) -> None:
        """v2.3 files: the baseline, drift window and graph look they were saved with."""
        T = max(1, self.exp.n_timepoints)
        b = st.get("baseline")
        if isinstance(b, (int, float)) and not isinstance(b, bool):
            b = int(min(max(1, int(b)), T))
            self.q_base.setValue(b)
            self.settings.baseline_timepoint = b
        d = st.get("drift")
        if isinstance(d, (list, tuple)) and len(d) == 2:
            try:
                a, z = (int(min(max(1, int(v)), T)) for v in d)
                self.sp_dfrom.setValue(a)
                self.sp_dto.setValue(z)
                self.settings.drift_from, self.settings.drift_to = min(a, z), max(a, z)
            except (TypeError, ValueError):
                pass
        ts = st.get("track_settings")
        if not isinstance(ts, dict):              # older files: what their tracking used
            tp = st.get("track_params") if isinstance(st.get("track_params"), dict) else {}
            ts = {k: tp.get(k) for k in ("max_move_um", "gate_snr", "overlap_k")}
            ts["track_size_tol"] = tp.get("size_tol")
        self._set_track_settings(ts)
        gs = st.get("graph_style")
        if isinstance(gs, dict) and gs:
            self.settings.graph_style = dict(gs)
            if hasattr(self.traces, "set_style"):
                self.traces.set_style(dict(gs))

    # ===================================================== session memory
    def _fp(self, cached_only: bool = False) -> dict:
        """The .nd2's fingerprint (history.nd2_fingerprint), worked out once.
        cached_only (4.3, closing): {} when not worked out yet (no file read here)."""
        if cached_only and not (self._fingerprint or {}).get("quick"):
            return {}
        if not self._fingerprint or not self._fingerprint.get("quick"):
            self._fingerprint = history.nd2_fingerprint(self.exp.nd2_path)
        return dict(self._fingerprint)

    def _mark_dirty(self) -> None:
        """Something of yours changed: autosave a moment after the last change
        (so not on every wheel notch). Loading a file is not a change."""
        if self._restoring:
            return
        self._dirty = True
        self._since_save = True                       # 1.1: SAVE has something new
        if getattr(self.settings, "autosave_sessions", True):
            self._save_timer.start()                  # restarts: debounced

    def _autosave(self, even_if_busy: bool = False, closing: bool = False) -> bool:
        """Save this window's session file now if anything changed (packed here,
        written in the background). True if a save was started. 4.3 closing=True
        (the window closes): only what to save is gathered here; the file name, the
        packing and the writing all happen in the task center."""
        if not getattr(self.settings, "autosave_sessions", True) or not self._dirty:
            return False
        if self._busy_now() and not even_if_busy:
            self._save_timer.start()                  # after the running job
            return False
        if not any(self.cells):
            return False                              # nothing to keep
        if closing:
            return self._autosave_closing()
        t = time.perf_counter()
        try:
            if self._session_file is None:            # first save: a name of our own
                base, i = self.session_id, 2
                path = history.session_path(self.exp.out_dir, self.exp.nd2_path, self.session_id)
                while exists(path):
                    self.session_id = f"{base}_{i}"
                    i += 1
                    path = history.session_path(self.exp.out_dir, self.exp.nd2_path,
                                                self.session_id)
                self._session_file = path
            state, anchors, comps, bg, shape, t0 = self._roi_state("session")
            blob = session_blob(anchors, bg, shape, t0 + 1, state=state, comps=comps,
                                track=self._track_to_save())
            import json as _json
            key = str(_json.loads(str(blob["state_json"])).get("content_key") or "")
        except Exception as exc:                                   # noqa: BLE001
            self.lbl_saved.setText(f"Could not save your work automatically: {error_text(exc)}")
            return False
        self._dirty = False
        self._save_timer.stop()
        if key and key == self._last_key:
            return False          # V2.5: exactly what was saved last (or loaded): no new file
        self._last_key = key or None
        self._save_log.append(dict(pack_ms=(time.perf_counter() - t) * 1000.0,
                                   tracked=self.track is not None, n=len(self.cells)))
        self._writer.submit(self._session_file, blob, self.exp.nd2_path, self.exp.out_dir)
        return True

    def _autosave_closing(self) -> bool:
        """4.3: the last autosave as the window closes, without waiting: the state is
        taken now (cheap: references to the ROIs and the tracking, which nothing
        changes any more), the rest - choosing the file name, the movie's
        fingerprint if not known yet, packing, the 'same as last time' check and
        writing - runs in the task center."""
        try:
            state, anchors, comps, bg, shape, t0 = self._roi_state("session",
                                                                   cached_fp=True)
            trk = self._track_to_save()
        except Exception as exc:                                   # noqa: BLE001
            self.lbl_saved.setText(f"Could not save your work automatically: {error_text(exc)}")
            return False
        self._dirty = False
        nd2, out, sid, fixed = self.exp.nd2_path, self.exp.out_dir, self.session_id, \
            self._session_file
        last_key = self._last_key

        def pack():
            import json as _json
            path = fixed
            if path is None:                          # first save: a name of our own
                base, i, s_id = sid, 2, sid
                path = history.session_path(out, nd2, s_id)
                while exists(path):
                    s_id = f"{base}_{i}"
                    i += 1
                    path = history.session_path(out, nd2, s_id)
                state["session_id"] = s_id
            if not state.get("fingerprint"):
                state["fingerprint"] = history.nd2_fingerprint(nd2)
            blob = session_blob(anchors, bg, shape, t0 + 1, state=state, comps=comps, track=trk)
            key = str(_json.loads(str(blob["state_json"])).get("content_key") or "")
            if key and key == last_key:
                return None                           # exactly what was saved last
            return path, blob
        self._writer.after_close = lambda n, o: keep_copy_task(n, o)
        self._writer.submit(fixed or history.session_path(out, nd2, sid), pack, nd2, out)
        return True

    def _on_session_saved(self, path: str, err: str, ms: float) -> None:
        for d in reversed(self._save_log):
            if "write_ms" not in d:
                d["write_ms"] = ms
                break
        if err:
            self.lbl_saved.setText(f"Could not save your work automatically ({err}). Use "
                                   f"SAVE.")
            # 4.3: not on disk, so still to save - tried again shortly and when the
            # window closes (before, a failed autosave was never tried again)
            self._dirty = True
            self._last_key = None
            self._save_timer.start()
            return
        with_trk = "with the tracking" if self._save_log and self._save_log[-1].get("tracked") \
            else "ROIs only - not tracked yet"
        self.lbl_saved.setText(f"Autosaved {datetime.now():%H:%M}")
        self.lbl_saved.setToolTip(f"Autosaved at {datetime.now():%H:%M:%S} ({with_trk}):"
                                  + chr(10) + path)
        self._keep_copy()                       # 1.2.2: also into the second folder

    # ---------------------------------------------- 1.2.2: the second copy
    def _keep_copy(self, extra=(), uploads: str = "") -> None:
        """Copy this movie's results to the user's 'Also keep a copy in' folder - 4.0: a
        background task (kind 'copy'; one waiting is reused). uploads ('save'): also
        the lab folder uploads the user's options ask for (transfers.py), in the
        background too. Off when neither is set."""
        nd2, out = str(self.exp.nd2_path), str(self.exp.out_dir)
        if uploads:
            threading.Thread(target=_results_written, args=(nd2, out, uploads),
                             name="peterpiper-uploads", daemon=True).start()

        def said(text: str) -> None:
            if not self._closed:
                self._on_copy_done(text)
        keep_copy_task(nd2, out, extra=extra, on_text=said)

    def _on_copy_done(self, text: str) -> None:
        self._last_copy = text
        tip = self.lbl_saved.toolTip()
        self.lbl_saved.setToolTip((tip.split(chr(10))[0] + chr(10) if tip else "") + text)
        if not text.startswith("Copy kept"):
            self.set_status(text)

    def _saved_text(self) -> str:
        if getattr(self.settings, "autosave_sessions", True):
            return "Autosave is on: your work is kept as you go."
        return "Autosave is off (File menu): SAVE or EXPORT keeps your work."

    def _autosave_toggled(self, on: bool) -> None:
        self.settings.autosave_sessions = bool(on)
        save_settings(self.settings, self.exp)
        self.lbl_saved.setText("" if getattr(self.settings, "autosave_sessions", True)
                               else "Autosave off")
        self.lbl_saved.setToolTip(self._saved_text())
        if on:
            self._dirty = self._dirty or bool(any(self.cells))
            self._mark_dirty()

    def _ask_toggled(self, on: bool) -> None:
        self.settings.ask_previous_runs = bool(on)
        save_settings(self.settings, self.exp)

    def showEvent(self, ev) -> None:                               # noqa: N802
        super().showEvent(ev)
        if not self._offered:
            QTimer.singleShot(300, self._offer_previous_runs)
        if not self._guide_counted:                   # 4.4: once per movie opened here
            self._guide_counted = True
            from . import guidecard as GC
            self._guide_on = GC.movie_opened()
        self._guide_soon()

    def changeEvent(self, ev) -> None:                             # noqa: N802
        super().changeEvent(ev)
        from PySide6.QtCore import QEvent
        if ev.type() in (QEvent.FontChange, QEvent.ApplicationFontChange) \
                and hasattr(self, "_text_timer"):
            self._text_timer.start()                  # 4.4: another text size

    def _text_size_changed(self) -> None:
        """4.4: what is sized from the text follows a new text size: the thin preload
        bar, wrapped notes (their height), buttons that shorten their words, the guide
        card. Once for the window, a moment after the change (not one call per label
        while the whole program is restyled)."""
        if self._closed:
            return
        self._style_preload_bar()
        for lab in self.findChildren(W.FitLabel):
            lab._fit()
        for b in self.findChildren(_ElideButton):
            b._elide()
        self._guide_soon()

    def eventFilter(self, obj, ev) -> bool:                        # noqa: N802
        kind = ev.type()
        if kind == QEvent.Resize and obj is getattr(self, "btn_tools", None):
            for k in MORE_TOOLS:                      # (their old buttons, never shown,
                self._tool_btn[k].resize(obj.size())  # stand in for 'More tools')
        elif kind in (QEvent.Resize, QEvent.LayoutRequest) and getattr(
                self, "_guide_on", False):
            self._guide_soon()                        # the card keeps to a free place
        return False

    # ------------------------------------------------- 4.4 the first-time guide
    def guide_shown(self) -> bool:
        return self._guide_card is not None and not self._guide_card.isHidden()

    def _guide_soon(self) -> None:
        if (getattr(self, "_guide_on", False)
                or getattr(self, "_guide_card", None) is not None) \
                and not self._guide_timer.isActive():      # (never put off by more events)
            self._guide_timer.start()

    def _place_guide(self) -> None:
        """The card 'First time here?  Step 2 of 4' for the page shown. It is never in
        a layout (nothing moves, no scroll bar): it lies over the free bottom of the
        side panel - or, when the panel is full, in the image's top right corner."""
        from PySide6.QtCore import QPoint
        card = self._guide_card
        if self._closed or not self._guide_on or self._page in self._guide_done \
                or not self.isVisible():
            if card is not None:
                card.hide()
            return
        from . import guidecard as GC
        if card is None:
            card = self._guide_card = GC.GuideCard(self)
            card.got_it.connect(self._guide_got_it)
            card.never.connect(self._guide_never)
        n = sum(1 for c in self.cells if c)
        card.set_steps(self._page, GC.steps(self._page, self.background is not None, n,
                                            self.track is not None))
        vp = self._side_scroll.viewport()
        page = self._pages[self._page]
        bottom = 0
        for c in page.children():
            if isinstance(c, QWidget) and not c.isHidden():
                bottom = max(bottom, c.geometry().bottom())
        bottom = page.mapTo(vp, QPoint(0, bottom)).y()
        width = max(200, vp.width() - 12)
        h = card.height_for(width)
        bar = self._side_scroll.verticalScrollBar()
        if vp.height() - bottom >= h + 16 and not (bar.isVisible() and bar.maximum() > 0):
            pos, where = vp.mapTo(self, QPoint(6, vp.height() - h - 6)), "panel"
        else:
            width = int(min(330, max(220, self.view.width() * 0.45)))
            h = card.height_for(width)
            pos = self.view.mapTo(self, QPoint(self.view.width() - width - 10, 10))
            where = "image"
        self._guide_where = where
        card.setGeometry(pos.x(), pos.y(), width, h)
        card.show()
        card.raise_()

    def _guide_got_it(self) -> None:
        """'Got it': gone on this page, for this movie."""
        self._guide_done.add(self._page)
        self._place_guide()

    def _guide_never(self) -> None:
        """'Don't show again' (Help > Show the guide again still brings it back)."""
        from . import guidecard as GC
        GC.never_again()
        self._guide_on = False
        self._place_guide()
        self.set_status("The guide will not show by itself again. To see it: Help > "
                        "Show the guide again.")

    def _show_guide_again(self) -> None:
        """Help > Show the guide again: back for this movie, on every page."""
        self._guide_on = True
        self._guide_done.clear()
        self._place_guide()

    def _offer_previous_runs(self) -> None:
        """Once, right after the window opens: if this .nd2 was analysed before,
        offer the earlier runs (or a fresh start)."""
        if self._offered:
            return
        if not self._bg_tried or self._busy_now():
            QTimer.singleShot(300, self._offer_previous_runs)     # after the background
            return
        self._offered = True
        if not getattr(self.settings, "ask_previous_runs", True) or any(self.cells):
            return
        runs = self._previous_runs()
        if not runs:
            return
        path = self._ask_previous_run(runs)
        if path:
            self._load_roi_file(path)
        else:
            self.set_status(f"Fresh analysis of {Path(self.exp.nd2_path).name} - the earlier "
                            f"runs stay as they were (File > Earlier analyses of this file... "
                            f"lists them).")

    def _previous_runs(self) -> List["history.RunInfo"]:
        """Earlier runs of this .nd2 (history.find_previous_runs), without this
        window's own session file."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.progress.busy("Looking for earlier analyses of this file...")
        QApplication.processEvents()
        try:
            runs = W.run_with_progress(            # V2.9: a bar, not a frozen window
                self, "Looking for earlier analyses of this file",
                lambda _p: history.find_previous_runs(self.exp.nd2_path, self.exp.out_dir,
                                                      (self.exp.height, self.exp.width),
                                                      self.exp.n_timepoints, progress=_p))
            self._fp()                                # cached by now: costs nothing
        finally:
            self.progress.unbusy()
            self.progress.reset("Ready.")
            QApplication.restoreOverrideCursor()
        own = _same_path_key(self._session_file) if self._session_file else None
        return [r for r in runs if own is None or _same_path_key(r.path) != own]

    def _ask_previous_run(self, runs, menu: bool = False) -> Optional[str]:
        """The 'analysed before' list; returns the ROI / session file to load
        (None = start fresh / keep what you have). Tests replace this."""
        dlg = PreviousRunsDialog(runs, Path(self.exp.nd2_path).name, self, menu=menu)
        ok = dlg.exec() == QDialog.Accepted
        if dlg.dont_ask():
            self.settings.ask_previous_runs = False
            self.act_ask.setChecked(False)            # also saves the settings
        return dlg.selected_path() if ok else None

    def _earlier_analyses(self) -> None:
        """File > Earlier analyses of this file..."""
        if self._busy_now():
            return
        runs = self._previous_runs()
        if not runs:
            QMessageBox.information(
                self, "No earlier analyses found",
                f"No earlier ROI files or autosaved sessions were found for "
                f"{Path(self.exp.nd2_path).name}.\n\nLooked in the results folder "
                f"({self.exp.out_dir}), next to the .nd2 (OUTPUT_ folders and older results "
                f"folders) and in this computer's list of earlier runs. A file somewhere "
                f"else can still be opened with 'Load saved ROIs...'.")
            return
        path = self._ask_previous_run(runs, menu=True)
        if path:
            self._autosave()                          # what you have now is kept first
            self._load_roi_file(path)

    # ============================================================== misc
    def _export_tiffs(self) -> None:
        """Raw TIFFs - 4.0: a background task with its own reader of the movie (it
        carries on when the next movie opens)."""
        n = self.exp.n_timepoints * self.exp.n_channels
        exp = copy.copy(self.exp)
        reader = self._reader_factory()

        def work(report, cancelled):
            src, own = reader()
            try:
                return export_tiffs(src, exp, progress=lambda f, m="": report(
                    f, detail=str(m).split(chr(10))[0]))
            finally:
                if own:
                    src.close()

        def done(t) -> None:
            self._bg_tasks.discard(t)
            reader.release()                       # (a job cancelled before it started)
            if self._closed:
                return
            try:
                if t.state == TK.DONE:
                    self._on_tiffs_done(t.result)
                elif t.state == TK.FAILED:
                    self.set_status(f"Raw TIFFs not written: {t.error}")
            except RuntimeError:
                pass
        task = TK.center().submit("viewing", f"Raw TIFFs of {Path(exp.nd2_path).name} "
                                             f"({n} files)", work, on_done=done,
                                  data={"path": str(exp.nd2_path)})
        self._bg_tasks.add(task)
        self.set_status(f"Writing {n} raw TIFF files in the background (task list at the "
                        f"bottom right).")

    def _on_tiffs_done(self, folder) -> None:
        self.set_status(f"Raw TIFFs written to {folder}")
        self._notify("Raw TIFFs written", str(folder), str(folder))
        self._update_next()

    def _notify(self, title: str, text: str, folder: str = "") -> None:
        """V2.9: a quiet banner that fades away (with Open folder), not an OK box."""
        act = None
        if folder:
            act = ("Open folder", lambda f=folder: QDesktopServices.openUrl(QUrl.fromLocalFile(f)))
        W.Toast(self, title, text, act)

    def _go_back(self) -> None:
        self.go_back = True
        self.close()
        if self.isVisible():
            self.go_back = False

    def _help(self) -> None:
        """Help > How to use this window (1.1: a window that fits the screen - the text
        scrolls - instead of a message box taller than a laptop screen)."""
        from PySide6.QtWidgets import QDialogButtonBox, QTextBrowser
        d = QDialog(self)
        d.setWindowTitle("How to use this window")
        lay = QVBoxLayout(d)
        tb = QTextBrowser()
        from ..platforms import key_text
        tb.setPlainText(key_text(self._help_text()))    # 4.3: "Cmd+Z" on a Mac
        lay.addWidget(tb, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        scr = QApplication.primaryScreen()
        g = scr.availableGeometry() if scr is not None else None
        d.resize(min(820, g.width() - 40) if g else 820, min(640, g.height() - 80) if g else 640)
        d.exec()

    @staticmethod
    def _help_text() -> str:
        return (
            "Four pages, shown across the top: 1 Start (the start window), 2 Draw, 3 Track "
            "& check, 4 Graphs & export. Back is always there; Next says what comes next, "
            "and the line under the pages says what to do now. Results folder, Compare and "
            "Undo (Ctrl+Z) are at the top right.\n\n"
            "BACKGROUND FIRST (page 2) - green squares on the image are proposed empty, dark "
            "places: browse them (slider, or click one) and press + to use one, or draw your "
            "own (Draw a box / By hand). Every cell then shows its 'N x background' (cell mean / background mean, "
            "per channel, at the timepoint shown - x bg under the image: all / main / off); "
            "hover a cell for the exact numbers.\n\n"
            "UPDATES BY ITSELF (page 3) - after tracking, changing one cell (or the background) "
            "re-tracks only what it affects, a moment after your last change. ROI "
            "troubleshooter...: for one problem cell, try the other rules / settings and pick "
            "the best by eye. Exports, raw TIFFs and copies run in the background (task list "
            "at the bottom right): Next movie never waits for them.\n\n"
            "TRACKING RULES (page 2, folded: the defaults are usually right) - one rule per kind of ROI: 'Auto-detect [Nucleus] using "
            "[GFP]' (the main channel), with optional helper channels ('+ helper channel', "
            "e.g. 'helped by Cy5'):\n"
            "    A helper CHOOSES the cells: AUTO-DETECT picks only cells with real signal "
            "in every helper (at least 'Helper signal needed' x its noise; cells you click "
            "yourself are always kept, with a note).\n"
            "    A helper HELPS FOLLOW the cell: the outline is drawn on the main channel "
            "plus the helpers (the main channel counts twice as much as each helper), and "
            "it never reaches more than 1 µm past what the main channel alone would draw "
            "(Show > 'Tracking image' shows that combined image).\n"
            "    Runs made before V3.0 with ONLY / WITH / AND / IF load and are applied "
            "exactly; a note says what the older rule did. Changing it turns it into the "
            "new form (track again).\n"
            "    'Train auto-detect from my runs...' (step 2, More) learns from runs "
            "whose ROIs you drew yourself which cells you pick, and saves a button.\n"
            "Cells move with the first rule's compartment. Whatever the rules, EVERY channel "
            "is measured in EVERY ROI (all ratios are available). Changing a rule after "
            "tracking means tracking again.\n\n"
            "2  ADD ROIs - pick the Compartment (the line under it says which image it is "
            "drawn and followed on), turn on ADD "
            "(it turns green; click it again to stop) and click each one: the ROI is drawn "
            "around your click (scroll right after to make it bigger / smaller). REMOVE (red) "
            "deletes ROIs. Under MORE TOOLS: DRAW BY HAND (orange) for awkward shapes; "
            "RESIZE (purple) any cell "
            "with the wheel, no limit; SPLIT (teal) - drag a line across an ROI to cut it into "
            "two cells; MERGE (blue) - click two ROIs next to each other that are one cell: "
            "they become one (it keeps the first one's number); ADD TO CELL (pink) - click "
            "a cell, then its missed parts. ROIs on the "
            "same cell share one number; right-click an ROI to "
            "move it to another cell. Undo (Ctrl+Z) takes anything back.\n\n"
            "3  TRACK & MEASURE - every ROI is redrawn at every timepoint from that frame's "
            "pixels (on its rule's first channel) and every channel is measured in it (mean = "
            "sum of its pixels / its pixel count); its size never leaves the 'Size may change "
            "by' limit of what you drew (0 % = exactly the pixel count you drew), and two "
            "cells' ROIs never overlap. TRACKER BOUNDARY: click a cell, then click the points "
            "of a line and double-click - that cell's ROIs never cross it (orange; right-click "
            "the cell or 'Remove lines' to delete them).\n"
            "    BACKGROUND - you place it, first: press + on one of the green squares, or "
            "Draw a box / By hand for your own (right-click an empty place: a 60 µm square "
            "there). 'Change' beside 'Background' lets you choose again. Cells inside are fine (their autofluorescence is "
            "background). Every pixel of the region is used at every timepoint; after "
            "tracking you are told if the background jumps (e.g. a bright or dead cell passing "
            "through) or drifts, or if measured cells lie in it, and can redraw it.\n\n"
            "4  CHECK - Play (space bar) to watch the outlines follow the cells; tick / "
            "untick cells in the list beside the traces. Scroll on the plot to zoom.\n"
            "    The Traces panel has two views. 'Check cells': every cell in its own "
            "colour, excluded ones grey - for deciding which cells to keep. 'As exported': "
            "the LIVE GRAPH - only the included cells, exactly as the PNG graphs will look. "
            "Choose the look there (Look, error SEM / SD / 95% CI, bars or shaded band, each "
            "cell, mean colour; More style... for titles, axis titles, axis ranges, font "
            "size); it is remembered. 'Save this graph...' saves the graph shown as a Prism "
            "file (.prism), a 300 dpi PNG and / or an SVG. The Prism files get the same "
            "look (error type, colours, lines, symbols, each cell, titles, axis ranges, "
            "font size). The few things Prism cannot draw (shaded band, hidden mean, dashed "
            "line at time 0) are marked *: the .prism file then uses the closest Prism look "
            "(e.g. error bars instead of a band) and a note under the controls says so.\n\n"
            "5  EXPORT - put what you want on your export list; only that is written, into "
            "a new folder inside OUTPUT_<file name>. Time 0 = the baseline timepoint. "
            "'Methods (text file)' writes a ready-to-edit methods paragraph with every "
            "setting used.\n\n"
            "SAVE - keeps this version of your work (ROIs, include / exclude, tracking) as an "
            "ROI file in the results folder, with an optional short note; it shows as 'Saved: "
            "<note>' in the Compare window and in File > Earlier analyses (Ctrl+S).\n"
            "    MOVIE QUEUE - movies chosen together in the start window are done one after "
            "another: 'Movie 2 of 5' at the top right, Next movie (asks to SAVE first if you "
            "changed something) and Skip.\n\n"
            "YOUR WORK IS KEPT - the ROIs, the tracking (every ROI at every timepoint), "
            "include / exclude, baseline and graph look are saved automatically as you work "
            "(a file in PeterPiper_sessions inside the results folder; File > Save my work "
            "automatically turns this off). When you open an .nd2 that was analysed before, "
            "the earlier runs are listed: load one to check its tracking again (scrub or Play "
            "- the outlines follow the cells as they were tracked) or start fresh. File > "
            "Earlier analyses of this file... lists them at any time. ROI files from before "
            "V2.2 hold no tracking: you are asked whether to track them now.")

    def closeEvent(self, ev) -> None:                              # noqa: N802
        """4.3: closing (Back to the start window, Next movie, the window's X) never
        waits on the window's thread - it used to wait for the session file to be
        written to the results folder (a slow / sleeping drive or a synced folder:
        seconds), for a pending tracking update (up to a minute), for running jobs
        and for the frame readers before closing the movie file. Now: the last
        changes are packed and written by the task center (it carries on after the
        window is gone; the program waits for it before it ends), a pending update is
        saved as 'not up to date yet' with what it was made from (loading the run
        finishes it - nothing is lost), jobs are told to stop, and the movie file is
        closed in the background once nothing reads it any more."""
        t_close = time.perf_counter()
        stop_main = None
        if self._busy_now():
            ans = QMessageBox.question(self, "A job is still running", "Stop it and close?")
            if ans != QMessageBox.Yes:
                ev.ignore()
                return
            # cancelled, not waited for: the .nd2 is closed once it has really stopped
            self.set_status("Stopping the running job ...")
            stop_main = self._runner
            stop_main.cancel()
        self._play.stop()
        self._save_timer.stop()
        self._retrack_timer.stop()
        # a pending automatic update (self._prev_track) is NOT waited for: the session
        # keeps the earlier tracking, marked stale with its snapshot (_roi_state)
        self._autosave(even_if_busy=True, closing=True)   # packed + written in the background
        if not self._closed:                       # 1.1
            self._closed = True
            try:
                from .. import events
                events.off("queue_changed", self._queue_changed_any_thread)
            except Exception:                                      # noqa: BLE001
                pass
            self._emit("movie_closed", nd2=str(self.exp.nd2_path))
        try:
            save_settings(self.settings, self.exp)
        except Exception:                                          # noqa: BLE001
            pass
        self._writer.closing()                     # its last write: no window to tell
        self._retrack_timer.stop()
        still = []
        for r in (stop_main, self._bg_job, getattr(self, "_bg_own_job", None),
                  self._retrack_runner):
            if r is not None and not r.is_finished() and r not in still:
                r.cancel()                         # 4.3: told to stop, not waited for
                still.append(r)
        src, local = self.src, self._local_movie

        def release() -> None:
            try:                                   # 4.0: the local movie copy may go now
                from .. import transfers
                transfers.unpin(local)
            except Exception:                                      # noqa: BLE001
                pass
            try:
                src.close()
            except Exception:                                      # noqa: BLE001
                pass
        if still:
            # jobs that read the movie keep running until they notice: kept alive (not
            # deleted with this window) until they have stopped
            for r in still:
                try:
                    r.setParent(None)
                except (RuntimeError, AttributeError):
                    pass
                if isinstance(getattr(r, "_cb", None), dict):
                    # their results / 'stopped' notes are for this window: not any more
                    r._cb = dict(done=None, fail=None, progress=None, cancel=None)
            _LINGER.extend(still)

            def forget(rs=tuple(still)) -> None:
                for x in rs:
                    if x in _LINGER and _job_stopped(x):
                        _LINGER.remove(x)
            for r in still:
                r.thread.finished.connect(forget)

        def close_movie(rs=tuple(still)) -> None:  # (a background thread)
            end = time.monotonic() + 600.0
            for r in rs:                           # the jobs reading the movie have stopped
                ev_ = getattr(getattr(r, "job", None), "stopped", None)
                if ev_ is not None:
                    ev_.wait(max(0.0, end - time.monotonic()))
                    continue
                while not _job_stopped(r) and time.monotonic() < end:
                    time.sleep(0.05)
            release()
        if hasattr(self.store, "release"):         # 4.3: the readers are not waited for
            self.store.close(wait_s=0)
            self.store.release(close_movie)
        else:
            self.store.close()
            threading.Thread(target=close_movie, daemon=True,
                             name="PeterPiper movie close").start()
        self._close_ms = (time.perf_counter() - t_close) * 1000.0
        super().closeEvent(ev)
