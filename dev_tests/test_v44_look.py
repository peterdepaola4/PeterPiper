"""
Developer test (not shipped): PeterPiper 4.4 - the new look of the analysis window.
Synthetic movies only (made here from a fixed seed; channels "Green" and "Red";
made-up file names).

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
    QT_QPA_FONTDIR=C:/Windows/Fonts python dev_tests/test_v44_look.py

A) ONE MESSAGE AREA under the page buttons
  A1 line 1 says what to do now (normal text), line 2 the last result (quiet, smaller)
  A2 set_status() lands in line 2; the bottom bar shows no message any more (it keeps
     the autosave note and the background tasks); lbl_status.text() / lbl_next.text()
     read as before
  A3 a long message: line 2 shows its first sentence, the whole text on hover and
     behind 'More about this' (a small popup); one very long sentence ends in '...'
B) A CALMER DRAW PAGE
  B1 always there: AUTO-DETECT, Add, Remove, More tools; the other tools one click
     away in the menu, each with its hover tip
  B2 picking one turns it on: the button says 'More tools: Split' in the tool's
     colour, the menu ticks it; picking it again / Esc turns it off
  B3 the same clicks through the menu, through the tools' own buttons and through
     the keys give the same ROIs; the wheel resizes as before; shortcuts unchanged
C) THREE TEXT SIZES; nothing cut off, no scroll bars at 1366 x 768 on every page in
   midnight, daylight and four of the colour themes (ocean, rose, forest, lavender)
   with the guide card on show; the Draw page also at 1366 x 700; View > Larger
   text still works on top
D) THE FIRST-TIME GUIDE: shown by itself for movies 1 - 3 (counted per user), not for
   the 4th; 'Got it' (this page, this movie); 'Don't show again'; Help brings it
   back; PETERPIPER_NO_GUIDE=1; it moves nothing and covers no control
E) THE SAME NUMBERS: a fixed list of clicks gives exactly the ROIs and the measured
   numbers it gave before the new look (recorded with the code before it)
F) small fixes: the 'BG n' name stays inside the image; a toast fades without a
   Qt warning; the right panel's title is whole
G) screenshots into _out/shots/v44_look_*.png

One part only:  python dev_tests/test_v44_look.py C
"""
from __future__ import annotations

import hashlib
import os
import platform
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v44_look"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ["PETERPIPER_NO_UPDATE_CHECK"] = "1"
os.environ.setdefault("PETERPIPER_TRACK_PROCS", "1")   # 16 cells: the workers are never used
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.pop("PETERPIPER_NO_GUIDE", None)            # this suite switches it itself
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(HERE))

from PySide6.QtCore import QPoint, QRect, Qt, qInstallMessageHandler   # noqa: E402
from PySide6.QtGui import QColor, QPainter                             # noqa: E402
from PySide6.QtTest import QTest                                       # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView,     # noqa: E402
                               QAbstractSpinBox, QApplication, QCheckBox, QComboBox,
                               QGroupBox, QLabel, QLineEdit, QMessageBox, QProgressBar,
                               QPushButton, QScrollArea, QStyle, QStyleOptionButton,
                               QToolButton, QWidget)

APP = QApplication.instance() or QApplication([])

import numpy as np                                                     # noqa: E402
from peterpiper import sysmem                                          # noqa: E402
from peterpiper.config import Experiment, Settings                     # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402
from peterpiper.nd2io import ImageSource                               # noqa: E402

RESULTS = []
QT_WARNINGS = []
qInstallMessageHandler(lambda _mode, _ctx, text: QT_WARNINGS.append(str(text)))
QMessageBox.exec = lambda self: 0
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
W.base_font_pt()
TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
sysmem.fake(available=16e9)
PARTS = [a.upper() for a in sys.argv[1:]] or ["A", "B", "C", "D", "E", "F", "G"]
NEW = hasattr(TH, "small_pt")          # (the GOLD part also runs on the code before)
SIZE = (1366, 768)
THEMES = ("midnight", "daylight", "ocean", "rose", "forest", "lavender")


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
#  The synthetic movie: 16 nuclei (two dim, one big, two that fade, one that jumps)
# ==========================================================================
T, H, WD = 10, 200, 300
UM, SPF = 0.5, 30.0
DIM, BIG, FADES, JUMPS = (5, 10), 3, (6, 12), 9


def centre(n, t=0):
    cy, cx = 32 + 44 * (n // 4) + 0.4 * t, 32 + 44 * (n % 4) + 0.3 * t
    if n == JUMPS and t >= 5:
        cx += 9.0
    return cy, cx


def make_frames(seed=11, n_ch=2):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:WD]
    out = np.zeros((T, n_ch, H, WD), np.uint16)
    for t in range(T):
        st = np.full((n_ch, H, WD), 200.0)
        for n in range(16):
            cy, cx = centre(n, t)
            r = 12.5 if n == BIG else 9.0
            inside = (yy - cy) ** 2 + (xx - cx) ** 2 < r ** 2
            amp = 520.0 if n in DIM else 1500.0 + 40 * n
            if n in FADES:
                amp *= max(0.0, 1.0 - 0.25 * max(0, t - 2))
            st[0][inside] += amp
            if n_ch > 1:
                st[1][inside] += 0.5 * amp
        st += rng.normal(0, 8, st.shape)
        out[t] = np.clip(np.round(st), 0, 65535).astype(np.uint16)
    return out


FRAMES = {}


def movie(name, channels=("Green", "Red"), seed=11):
    key = (seed, len(channels))
    if key not in FRAMES:
        FRAMES[key] = make_frames(seed, len(channels))
    frames = FRAMES[key]

    class Movie(ImageSource):
        def __init__(self):
            self.channels = list(channels)
            self.n_timepoints, self.height, self.width = T, H, WD

        def frame(self, t):
            return frames[int(t)]

    d = OUT / "movies"
    out = d / f"OUTPUT_{name}" / "results"
    out.mkdir(parents=True, exist_ok=True)
    exp = Experiment(nd2_path=str(d / f"{name}.nd2"), out_dir=str(out), channels=list(channels),
                     n_timepoints=T, width=WD, height=H, um_per_px=UM, seconds_per_frame=SPF)
    exp.export_tiffs = False
    if not Path(exp.nd2_path).exists():
        Path(exp.nd2_path).write_bytes((f"stands in for {name} " * 40).encode())
    return Movie(), exp


def make_window(name, size=SIZE, guide=False):
    """A window on the synthetic movie. guide False: PETERPIPER_NO_GUIDE=1 while it
    opens (the guide is tested where it is asked for)."""
    from peterpiper.gui.clickwin import ClickWindow
    ClickWindow._ask_previous_run = lambda self, runs, **k: None
    if guide:
        os.environ.pop("PETERPIPER_NO_GUIDE", None)
    else:
        os.environ["PETERPIPER_NO_GUIDE"] = "1"
    src, exp = movie(name)
    w = ClickWindow(src, exp, Settings(baseline_timepoint=1))
    w._paths_ok = lambda *a, **k: True
    w.resize(*size)
    w.show()
    t0 = time.time()
    while (not w._offered or not w._bg_cands) and time.time() - t0 < 30:
        pump(0.1)
    pump(0.4)
    return w


def close(w):
    try:
        w._dirty = False
        w.close()
    except Exception:                                                  # noqa: BLE001
        pass
    pump(0.3)


def pick_background(w, i=1):
    w.picker._browse(i)
    w.picker.btn_use.click()
    pump(0.3)


def auto_detect(w):
    w.btn_auto.click()
    wait(w)


def to_tracked(w):
    pick_background(w)
    auto_detect(w)
    w.flow.btn_next.click()                        # 'Track 16 cells'
    wait(w)
    pump(0.4)


def plain(text):
    return str(text).replace(chr(0x200B), "")


def shot(w, name, popup=None, under=None):
    """The window (and a popup / menu that is open, drawn where it is) as a picture.
    'under': the button a menu hangs from. The test screen is only 800 px wide, so Qt
    pushes a menu of a 1366 px window to the left, and a menu's own background is not
    in its grab: the picture puts the menu under its button, on the theme's menu
    colour, as on a real screen."""
    try:
        w.view.fit()
    except Exception:                                                  # noqa: BLE001
        pass
    pump(0.25)
    pm = w.grab()
    if popup is not None:
        p = QPainter(pm)
        at = w.mapFromGlobal(popup.mapToGlobal(QPoint(0, 0)))
        if under is not None:
            at = under.mapTo(w, QPoint(0, under.height() + 2))
            at.setX(min(at.x(), w.width() - popup.width() - 4))
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(TH.current().surface))
            p.drawRoundedRect(QRect(at, popup.size()), 10, 10)
        p.drawPixmap(at, popup.grab())
        p.end()
    path = SHOTS / f"v44_look_{name}.png"
    pm.save(str(path))
    return path


def tools_text_fits(w):
    """The words on the 'More tools' button have room (beside its little arrow)."""
    b = w.btn_tools
    return b.fontMetrics().horizontalAdvance(b.text()) + 26 <= b.width()


# ==========================================================================
#  what is on screen: text sizes, scroll bars, anything cut off
# ==========================================================================
TEXTY = (QLabel, QAbstractButton, QComboBox, QProgressBar, QGroupBox, QLineEdit,
         QAbstractSpinBox)


def text_of(c):
    for a in ("text", "title", "currentText", "format", "placeholderText"):
        fn = getattr(c, a, None)
        if callable(fn):
            try:
                t = fn()
            except Exception:                                          # noqa: BLE001
                t = ""
            if t:
                return str(t)
    return ""


def shown(w):
    """Every label / button / field with words that is on screen in window w."""
    out = []
    for c in w.findChildren(QWidget):
        if isinstance(c, TEXTY) and c.isVisible() and c.window() is w and text_of(c):
            out.append(c)
    return out


def text_sizes(w):
    """{point size: [what]} of everything with words on screen (the image's own
    overlays and the graphs are drawn, not widgets: not in here)."""
    d = {}
    for c in shown(w):
        d.setdefault(round(c.fontInfo().pointSizeF(), 2), []).append(
            f"{type(c).__name__} '{text_of(c)[:22]}'")
    return d


def in_list(c):
    p = c.parentWidget()
    while p is not None:
        if isinstance(p, QAbstractItemView):
            return True
        p = p.parentWidget()
    return False


def fit_settled(w, size=SIZE):
    """fit_report, asked a second time after a moment when the first answer names
    something (a label the window had not laid out yet is not a cut-off text)."""
    bad = fit_report(w, size)
    if bad:
        pump(0.8)
        bad = fit_report(w, size)
    return bad


def fit_report(w, size=SIZE):
    """[] when nothing is cut off and nothing scrolls: the window is not larger than
    the screen, no scroll area has a scroll bar, the side panel has the height it
    asks for, every label and button lies inside the window and its parent, and
    every text has the width (wrapped text: the height) it needs."""
    from peterpiper.gui.clickwin import _ElideButton
    bad = []
    if w.width() > size[0] or w.height() > size[1]:
        bad.append(f"window {w.width()} x {w.height()}")
    for sa in w.findChildren(QScrollArea):
        if not sa.isVisible():
            continue
        v = sa.verticalScrollBar().maximum() \
            if sa.verticalScrollBarPolicy() != Qt.ScrollBarAlwaysOff else 0
        h = sa.horizontalScrollBar().maximum() \
            if sa.horizontalScrollBarPolicy() != Qt.ScrollBarAlwaysOff else 0
        if v or h:
            bad.append(f"scroll bar in {type(sa).__name__} (v {v}, h {h})")
    need = w._side_scroll.widget().minimumSizeHint().height()
    room = w._side_scroll.viewport().height()
    if need > room:
        bad.append(f"side panel needs {need} px, has {room}")
    win = QRect(0, 0, w.width(), w.height())
    for c in shown(w):
        if in_list(c):
            continue
        name = f"{type(c).__name__} '{text_of(c)[:28]}'"
        r = QRect(c.mapTo(w, QPoint(0, 0)), c.size())
        if not win.contains(r.adjusted(1, 1, -1, -1)):
            bad.append(f"{name} outside the window")
        p = c.parentWidget()
        g = c.geometry()
        if p is not None and (g.left() < -1 or g.top() < -1 or g.right() > p.width() + 1
                              or g.bottom() > p.height() + 1):
            bad.append(f"{name} outside its {type(p).__name__}")
        fm = c.fontMetrics()
        if isinstance(c, W.ElidedLabel):
            if c.objectName() == "messageNow" and c.is_elided():
                bad.append(f"line 1 is cut: {name}")
            continue                               # (made to shorten: whole text on hover)
        if isinstance(c, _ElideButton):
            if "…" in c.text() or fm.horizontalAdvance(c.text()) > c._room() + 1:
                bad.append(f"{name} is cut")
            continue
        if isinstance(c, QLabel):
            if c.wordWrap():
                hh = c.heightForWidth(c.width())
                if hh > c.height() + 2:
                    bad.append(f"{name} needs {hh} px of height, has {c.height()}")
            elif "<" not in c.text():
                n_ = max(fm.horizontalAdvance(ln) for ln in c.text().split("\n"))
                if n_ > c.contentsRect().width() + 2:
                    bad.append(f"{name} needs {n_} px, has {c.contentsRect().width()}")
            if fm.height() > c.height() + 2:
                bad.append(f"{name} is {c.height()} px high, its text {fm.height()}")
        elif isinstance(c, QPushButton):
            opt = QStyleOptionButton()
            c.initStyleOption(opt)
            rr = c.style().subElementRect(QStyle.SE_PushButtonContents, opt, c)
            n_ = fm.horizontalAdvance(c.text().replace("&&", "&"))
            if n_ > rr.width() + 2 or fm.height() > c.height():
                bad.append(f"{name} needs {n_} px, has {rr.width()}")
        elif isinstance(c, (QToolButton, QCheckBox)):
            n_ = fm.horizontalAdvance(c.text().replace("&&", "&"))
            extra = 22 if isinstance(c, QCheckBox) else 4
            if n_ + extra > c.width() + 2 or fm.height() > c.height():
                bad.append(f"{name} needs {n_ + extra} px, has {c.width()}")
        elif isinstance(c, QProgressBar):
            if fm.horizontalAdvance(c.text()) > c.width() or fm.height() > c.height() + 1:
                bad.append(f"{name} is cut")
    return bad


# ==========================================================================
#  A) the message area
# ==========================================================================
def part_a():
    w = make_window("message")
    f = w.flow
    ok("A1 before the background: line 1 says to pick the background first",
       "background first" in f.hint() and w.lbl_next is f.lbl_hint, f.hint())
    pick_background(w)
    auto_detect(w)
    n = w._n_cells()
    ok("A1 after AUTO-DETECT line 1 says what to do now, in a few plain words",
       f.hint() == f"{n} cells outlined. Remove any you don't want, then press "
                   f"Track {n} cells." and len(f.hint().split()) <= 16, f.hint())
    s1 = f.lbl_hint.fontInfo().pointSizeF()
    s2 = f.lbl_last.fontInfo().pointSizeF()
    ok("A1 line 1 is normal text, line 2 quiet and smaller; both under the page buttons",
       s1 > s2 and not f.lbl_hint.property("muted") and f.lbl_last.property("muted")
       and f.lbl_hint.geometry().top() > f.btn_next.geometry().top()
       and f.lbl_last.geometry().top() >= f.lbl_hint.geometry().bottom() - 1,
       f"{s1} pt over {s2} pt")
    whole = plain(w.lbl_status.text())
    ok("A3 AUTO-DETECT's long explanation: line 2 shows its first sentence only",
       whole.startswith(f"Auto-detect added {n} nucleus ROIs") and "Undo takes all" in whole
       and plain(f.last_shown()).startswith(f"Auto-detect added {n} nucleus ROIs")
       and "Undo takes" not in f.last_shown() and len(f.last_shown()) < len(whole) / 2,
       plain(f.last_shown()))
    ok("A3 ... the whole text is on hover and 'More about this' is there",
       f.btn_more.isVisible() and plain(f.lbl_last.toolTip()) == whole
       and "whole message" in f.btn_more.toolTip())
    f.btn_more.click()
    pump(0.3)
    pop = f._pop
    lab = pop.findChild(QLabel) if pop is not None else None
    ok("A3 ... 'More about this' shows the whole text in a small popup",
       pop is not None and pop.isVisible() and lab is not None
       and plain(lab.text()) == whole and plain(f.popup_text) == whole
       and pop.width() <= 600 and pop.height() <= 300, f"{pop.width()} x {pop.height()}")
    for theme in ("midnight", "daylight", "forest"):
        if theme != "midnight":
            w._set_theme(theme)
            pump(0.3)
            f.btn_more.click()
            pump(0.3)
        shot(w, f"message_more_{theme}", f._pop)
        f._pop.close()
    w._set_theme("midnight")
    pump(0.2)
    # A2 set_status
    w.set_status("Tool off.")
    pump(0.1)
    ok("A2 set_status() writes line 2; a short message is shown whole, no link",
       w.lbl_status is f.lbl_last and w.lbl_status.text() == "Tool off."
       and f.last_shown() == "Tool off." and not f.btn_more.isVisible()
       and f.lbl_last.toolTip() == "")
    sb = w.statusBar()
    in_bar = [text_of(c) for c in sb.findChildren(QWidget) if text_of(c) and c.isVisible()]
    ok("A2 the bottom bar shows no message any more; it keeps the background tasks",
       sb.currentMessage() == "" and not sb.isAncestorOf(w.lbl_status)
       and sb.isAncestorOf(w.task_status) and sb.isAncestorOf(w.lbl_saved)
       and all("Tool off" not in t for t in in_bar), str(in_bar))
    w.set_status("Done. The first one is kept. The second one is only in the popup.")
    pump(0.1)
    ok("A3 a first sentence of one word takes the next one with it",
       f.last_shown() == "Done. The first one is kept." and f.btn_more.isVisible(),
       f.last_shown())
    long_one = "This one sentence goes on " + "and on " * 60 + "to its end."
    w.set_status(long_one)
    pump(0.1)
    ok("A3 one very long sentence: one line ending in '...', whole on hover / More",
       f.last_shown().endswith("…") and f.lbl_last.is_elided() and f.btn_more.isVisible()
       and w.lbl_status.text() == long_one and f.lbl_last.toolTip() == long_one
       and f.lbl_last.height() < 2.2 * f.lbl_last.fontMetrics().height(),
       f.last_shown()[-30:])
    ok("A3 ... and the window did not grow", w.width() <= SIZE[0], w.width())
    w.view.status.emit("From the image.")
    ok("A2 the image's own notes land in line 2 too", w.lbl_status.text() == "From the image.")
    w._tool_btn["add"].click()
    w._on_point(280.0, 190.0, False)               # nothing bright there
    pump(0.2)
    w._tool_btn["add"].click()
    ok("A2 older ways of reading still work: lbl_status.text() is the whole message",
       isinstance(w.lbl_status.text(), str) and len(w.lbl_status.text()) > 10
       and isinstance(w.lbl_next.text(), str), plain(w.lbl_status.text())[:70])
    close(w)


# ==========================================================================
#  B) more tools
# ==========================================================================
def roi_digest(w):
    """One number for the drawn ROIs, the background and who is left out."""
    h = hashlib.sha256()
    h.update(str(len(w.cells)).encode())
    for k, c in enumerate(w.cells):
        for comp in sorted(c):
            r = c[comp]
            h.update(f"{k}{comp}{tuple(int(v) for v in r.bbox)}".encode())
            h.update(np.ascontiguousarray(r.mask, dtype=np.uint8).tobytes())
    if w.background is not None:
        h.update(str(tuple(int(v) for v in w.background.bbox)).encode())
        h.update(np.ascontiguousarray(w.background.mask, dtype=np.uint8).tobytes())
    h.update(str({c: sorted(v) for c, v in sorted(w.excl.items())}).encode())
    return h.hexdigest()[:16]


def track_digest(w, decimals=None):
    """One number for every tracked outline and every measured number."""
    if w.track is None:
        return "not tracked"
    h = hashlib.sha256()
    for comp in sorted(w.track["meas"]):
        M = w.track["meas"][comp]
        for f in ("mean", "area_px", "background", "background_sd", "n_saturated"):
            v = getattr(M, f, None)
            if v is None:
                continue
            a = np.asarray(v, dtype=np.float64)
            if decimals is not None:
                a = np.round(a, decimals) + 0.0
            h.update(f.encode() + str(a.shape).encode()
                     + np.ascontiguousarray(np.nan_to_num(a, nan=-1.0)).tobytes())
        for per_cell in w.track["rois"][comp]:
            for r in per_cell:
                if r is None:
                    h.update(b"none")
                    continue
                h.update(str(tuple(int(v) for v in r.bbox)).encode())
                h.update(np.ascontiguousarray(r.mask, dtype=np.uint8).tobytes())
    return h.hexdigest()[:16]


def tool(w, key, how):
    """Turn a drawing tool on / off the way `how` says: its own button ('buttons':
    the way before the new look), the More tools menu ('menu'), or _set_tool."""
    if how == "menu" and key in getattr(w, "_tool_act", {}):
        w._tool_act[key].trigger()
    elif how == "direct":
        w._tool_clicked(key)
    else:
        w._tool_btn[key].click()
    pump(0.05)


def draw_actions(w, how="buttons", log=None):
    """A fixed list of clicks using every tool (the same calls work on the code
    before the new look): background, AUTO-DETECT, Remove, Add, Resize (wheel),
    Split, Merge, Draw by hand, Add to cell, Undo."""
    log = log if log is not None else []

    def mark(what):
        log.append((what, w._n_cells(), roi_digest(w)))

    pick_background(w, 1)
    auto_detect(w)
    mark("auto")
    y, x = centre(0)
    tool(w, "remove", how)
    k = w._roi_at("nucleus", x, y)
    w._on_point(x, y, False)                       # Remove: cell at the top left
    tool(w, "remove", how)
    mark("remove")
    tool(w, "add", how)
    w._on_point(x, y, False)                       # Add: it is drawn again
    tool(w, "add", how)
    mark("add")
    y, x = centre(1)
    tool(w, "resize", how)
    w._on_point(x, y, False)
    w.view.wheel_steps.emit(2)                     # two notches bigger
    w.view.wheel_steps.emit(-1)                    # one back
    w.view.escape_pressed.emit()                   # Esc: it keeps its size
    tool(w, "resize", how)
    mark("resize")
    y, x = centre(BIG)
    tool(w, "split", how)
    w._on_stroke([(x, y - 20.0 + i) for i in range(41)])     # a line down through it
    tool(w, "split", how)
    mark("split")
    tool(w, "merge", how)
    w._on_point(x - 5.0, y, False)                 # its left half ...
    w._on_point(x + 5.0, y, False)                 # ... and its right half: one again
    tool(w, "merge", how)
    mark("merge")
    tool(w, "draw", how)
    w._on_polygon([(150.0, 180.0), (165.0, 180.0), (165.0, 192.0), (150.0, 192.0)])
    pump(0.1)
    tool(w, "draw", how)
    mark("draw")
    y, x = centre(2)
    tool(w, "extend", how)
    w._on_point(x, y, False)                       # Add to cell: this one ...
    w._on_point(x + 11.0, y, False)                # ... a part just outside it
    tool(w, "extend", how)
    mark("extend")
    w._undo()                                      # (Ctrl+Z)
    mark("undo")
    del k
    return log


def part_b():
    from peterpiper.gui.clickwin import MORE_TOOLS, TOOL_HELP, TOOLS
    w = make_window("tools")
    pick_background(w)
    pump(0.2)
    main = [w.btn_auto, w._tool_btn["add"], w._tool_btn["remove"], w.btn_tools]
    ok("B1 always on the Draw page: AUTO-DETECT (the main button), Add, Remove, More tools",
       all(b.isVisible() for b in main) and w.btn_auto.property("primary")
       and w.btn_tools.text() == "More tools",
       [b.text() for b in main])
    acts = {k: w._tool_act[k] for k in MORE_TOOLS}
    ok("B1 every other tool is one click away in 'More tools', each with its hover tip",
       [a.text() for a in w.tools_menu.actions() if a.isVisible() and not a.isSeparator()
        and a.text()] == [TOOLS[k][0] for k in MORE_TOOLS]
       == ["Draw by hand", "Resize", "Split", "Merge", "Add to cell"]
       and all(TOOL_HELP[k] in a.toolTip() for k, a in acts.items())
       and w.tools_menu.toolTipsVisible() and w.btn_tools.toolTip() != ""
       and set(MORE_TOOLS) | {"add", "remove"} == set(TOOLS),
       [a.text() for a in w.tools_menu.actions()])
    ok("B1 ... their old buttons are not on the page (a calmer page)",
       not any(w._tool_btn[k].isVisible() for k in MORE_TOOLS))
    seen = []
    for k in MORE_TOOLS:
        acts[k].trigger()
        pump(0.1)
        w._sync_tools_menu()
        seen.append((w.tool == k, w.btn_tools.text() == f"More tools: {TOOLS[k][0]}",
                     TOOLS[k][1] in w.btn_tools.styleSheet(), acts[k].isChecked(),
                     sum(a.isChecked() for a in acts.values()) == 1,
                     tools_text_fits(w),
                     w.lbl_tool.isVisible()
                     and TOOLS[k][2].lstrip("● ").split()[0] in w.lbl_tool.text()))
        if k == "split":
            w.tools_menu.popup(w.btn_tools.mapToGlobal(QPoint(0, w.btn_tools.height())))
            pump(0.3)
            shot(w, "more_tools_split_midnight", w.tools_menu, w.btn_tools)
            w.tools_menu.close()
        acts[k].trigger()                          # picked again: off
        pump(0.1)
        seen.append((w.tool is None, w.btn_tools.text() == "More tools",
                     w.btn_tools.styleSheet() == "", not acts[k].isChecked()))
    ok("B2 picking a tool turns it on: 'More tools: <tool>' in its colour (the words "
       "whole), ticked in the menu, its line of help under the buttons; picking it again "
       "turns it off",
       all(all(s) for s in seen), str([s for s in seen if not all(s)]))
    w.resize(1280, 800)                            # a narrower screen, the longest name
    pump(0.6)
    acts["extend"].trigger()
    pump(0.3)
    ok("B2 ... the longest one is whole on a 1280 x 800 screen too",
       w.btn_tools.text() == "More tools: Add to cell" and tools_text_fits(w),
       f"{w.btn_tools.text()!r} in {w.btn_tools.width()} px")
    acts["extend"].trigger()
    w.resize(*SIZE)
    pump(0.6)
    acts["merge"].trigger()
    pump(0.1)
    QTest.keyClick(w.view, Qt.Key_Escape)
    pump(0.1)
    ok("B2 Esc turns a tool from the menu off (the button says 'More tools' again)",
       w.tool is None and w.btn_tools.text() == "More tools")
    w._tool_btn["add"].click()
    pump(0.1)
    ok("B2 Add / Remove are as before; the menu button stays 'More tools' for them",
       w.tool == "add" and w._tool_btn["add"].text() == "● ADDING"
       and w.btn_tools.text() == "More tools")
    acts["resize"].trigger()
    pump(0.1)
    ok("B2 one tool at a time: a menu tool replaces Add",
       w.tool == "resize" and not w._tool_btn["add"].isChecked()
       and w.chk_resize_all.isVisible())
    acts["resize"].trigger()
    w.tools_menu.popup(w.btn_tools.mapToGlobal(QPoint(0, w.btn_tools.height())))
    pump(0.3)
    inside = w.tools_menu.width() < 320 and all(
        w.tools_menu.actionGeometry(a).width() > 0 for a in acts.values())
    shot(w, "more_tools_midnight", w.tools_menu, w.btn_tools)
    for theme in ("daylight", "ocean"):
        w._set_theme(theme)
        pump(0.3)
        shot(w, f"more_tools_{theme}", w.tools_menu, w.btn_tools)
    w.tools_menu.close()
    w._set_theme("midnight")
    ok("B1 the open menu is a small list", inside, w.tools_menu.width())
    close(w)
    # B3 the same clicks, three ways
    logs = {}
    for how in ("buttons", "menu", "direct"):
        w = make_window(f"same_{how}")
        logs[how] = draw_actions(w, how)
        if how == "menu":
            keys = sorted(s.toString() for a in w.findChildren(type(w.act_save))
                          for s in a.shortcuts())
        close(w)
    steps = [s for s, _n, _d in logs["buttons"]]
    digs = [d for _s, _n, d in logs["buttons"]]
    ok("B3 every tool did something in the list of clicks (each step changes the ROIs; "
       "Undo takes the last one back)",
       len(set(digs)) == len(steps) - 1 and digs[-1] == digs[-3]
       and [n for _s, n, _d in logs["buttons"]] == [16, 15, 16, 16, 17, 16, 17, 17, 17],
       [(s, n, d[:4]) for s, n, d in logs["buttons"]])
    ok("B3 the same clicks through the More tools menu give exactly the same ROIs as "
       "through the tools' own buttons, step by step", logs["menu"] == logs["buttons"],
       [s for (s, _n, d), (_s, _m, e) in zip(logs["menu"], logs["buttons"]) if d != e])
    ok("B3 ... and as through the window's own tool switch",
       logs["direct"] == logs["buttons"])
    ok("B3 the keyboard shortcuts are the ones there were",
       keys == sorted(["Ctrl+S", "Ctrl++", "Ctrl+=", "Ctrl+-", "Ctrl+0", "Ctrl+Z", "Space"]),
       str(keys))


# ==========================================================================
#  C) three sizes; nothing cut off at 1366 x 768
# ==========================================================================
def part_c():
    from peterpiper.gui import setup as SU
    old_normal = W.base_font_pt() * 0.85           # the text at 1366 x 768 before 4.4
    every = set()
    for theme in THEMES:
        TH.apply(APP, theme, max(10.0, W.base_font_pt() + 1.0))
        w = make_window(f"sizes_{theme}", guide=True)
        w._show_guide_again()                      # (whatever the count is by now)
        states = [("draw_background", 1, None), ("draw", 1, lambda: (pick_background(w),
                                                                    auto_detect(w))),
                  ("track", 2, lambda: (w.flow.btn_next.click(), wait(w))),
                  ("graphs", 3, lambda: w._show_page(3))]
        for name, page, do in states:
            if do is not None:
                do()
            pump(0.6)
            sizes = text_sizes(w)
            every |= set(sizes)
            bad = fit_settled(w)
            ok(f"C {theme}, {name}: at most three text sizes on the page",
               len(sizes) <= 3 and w._page == page,
               {k: len(v) for k, v in sorted(sizes.items())})
            ok(f"C {theme}, {name}: no scroll bar, nothing cut off at 1366 x 768 "
               f"(the guide card on show)", not bad and w.guide_shown(), "; ".join(bad[:6]))
            shot(w, f"{name}_{theme}")
            if name == "draw":
                w.resize(1366, 700)                # a lower screen: the Draw page still fits
                pump(0.7)
                bad = fit_settled(w, (1366, 700))
                ok(f"C {theme}, draw at 1366 x 700: no scroll bar, nothing cut off",
                   not bad, "; ".join(bad[:6]))
                # ... and the fullest Draw page: the rules open, a tool on, the slider
                W.set_folded(w.rules_box, False)
                w._set_tool("add")
                pump(0.7)
                need = w._side_scroll.widget().minimumSizeHint().height()
                room = w._side_scroll.viewport().height()
                bar = w._side_scroll.verticalScrollBar()
                ok(f"C {theme}, the fullest Draw page (rules open, a tool on) at 1366 x 700: "
                   f"no scroll bar; the guide card takes no height from the panel",
                   need <= room and bar.maximum() == 0 and w.guide_shown()
                   and w._guide_where == "image", f"needs {need} px, has {room}")
                if theme == "midnight":
                    shot(w, "draw_fullest_1366x700_midnight")
                w._set_tool(None)
                W.set_folded(w.rules_box, True)
                w.resize(*SIZE)
                pump(0.5)
                small = min(sizes)
                normal = max(sizes, key=lambda k: len(sizes[k]))
                ok(f"C {theme}: 'small' is not under the old normal size minus one, and "
                   f"normal text is a touch bigger than before",
                   small >= old_normal - 1.0 - 0.01 and normal > old_normal
                   and small < normal, f"small {small}, normal {normal}, before "
                                       f"{old_normal:.2f}")
        if theme == "midnight":
            w._show_page(1)
            pump(0.4)
            pt0 = APP.font().pointSizeF()
            w._set_text_size(W.base_font_pt() + 2)
            pump(0.8)
            sizes = text_sizes(w)
            ok("C View > Larger text still works on top: bigger text, still three sizes",
               APP.font().pointSizeF() > pt0 + 1.0 and len(sizes) <= 3
               and min(sizes) >= TH.small_pt() - 0.6,
               {k: len(v) for k, v in sorted(sizes.items())})
            bar = w.bar_preload
            ok("C ... the thin preload bar grew with its text",
               bar.height() >= bar.fontMetrics().height() - 1, bar.height())
            w._set_text_size(0.0)
            pump(0.8)
            ok("C ... and 'Normal text size' puts it back",
               abs(APP.font().pointSizeF() - pt0) < 0.05, APP.font().pointSizeF())
            w.settings.ui_font_pt = 0.0
        close(w)
        if theme not in ("midnight", "daylight", "ocean"):
            continue
        # page 1 (Start) is the start window: unchanged here, looked at only
        d = SU.SetupDialog()
        d.resize(*SIZE)
        d.show()
        pump(1.6)                                  # its own text size settles first (a
        pump(0.5)                                  # second round: the layout after it)
        bars = [sa for sa in d.findChildren(QScrollArea) if sa.isVisible()
                and (sa.verticalScrollBar().maximum() or sa.horizontalScrollBar().maximum())]
        ok(f"C {theme}, start window: no scroll bar at 1366 x 768",
           not bars and d.width() <= SIZE[0] and d.height() <= SIZE[1],
           f"{d.width()} x {d.height()}")
        d.grab().save(str(SHOTS / f"v44_look_start_{theme}.png"))
        d.reject()
        pump(0.3)
    ok("C the same three sizes on every page and in every theme (title, normal, small)",
       len(every) == 3, sorted(every))
    import inspect
    from peterpiper.gui import clickwin as CW
    floor = inspect.signature(W.FontScaler.__init__).parameters["smallest"].default
    ok("C one smallest text scale for every window (start window and analysis window: "
       "going from one to the other on a small screen restyles nothing)",
       floor == W.TEXT_FLOOR == CW.TEXT_SMALLEST and 0.85 < floor <= 1.0, floor)
    TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))


# ==========================================================================
#  D) the first-time guide
# ==========================================================================
def part_d():
    from peterpiper import users
    from peterpiper.gui import guidecard as GC
    path = users.home() / GC.FILE_NAME
    if path.exists():
        path.unlink()
    shown_for = []
    w = None
    for i in range(1, 5):
        w = make_window(f"guide_{i}", guide=True)
        pump(0.3)
        shown_for.append(w.guide_shown())
        if i == 1:
            first = w
            card = w._guide_card
            geo = {id(c): c.geometry() for c in w.findChildren(QWidget) if c is not card
                   and not card.isAncestorOf(c)}
            texts = card.step_texts()
            ok("D the card: 'First time here?  Step 2 of 4', at most three short steps, "
               "'Got it' and 'Don't show again' (both with a hover tip)",
               card.title_text() == "First time here?  Step 2 of 4" and 1 <= len(texts) <= 3
               and all(len(t.split()) <= 8 for t in texts)
               and card.btn_ok.text() == "Got it" and card.btn_never.text() == "Don't show again"
               and card.btn_ok.toolTip() and card.btn_never.toolTip(), texts)
            page = w._pages[w._page]
            cr = QRect(card.mapTo(w, QPoint(0, 0)), card.size())
            under = [type(c).__name__ for c in page.findChildren(QWidget)
                     if c.isVisible() and QRect(c.mapTo(w, QPoint(0, 0)), c.size()).intersects(cr)]
            ok("D it lies over the free bottom of the side panel: covers no control",
               w._guide_where == "panel" and not under
               and QRect(0, 0, w.width(), w.height()).contains(cr), str(under[:4]))
            pick_background(w)
            auto_detect(w)
            pump(0.3)
            ok("D its steps follow the work: AUTO-DETECT, remove wrong outlines, Track N cells",
               card.step_texts() == ["Press AUTO-DETECT", "Remove wrong outlines",
                                     f"Press Track {w._n_cells()} cells"], card.step_texts())
            shot(w, "guide_draw_midnight")
            card.btn_ok.click()
            pump(0.2)
            ok("D 'Got it' hides it on this page", not w.guide_shown())
            moved = [c for c in w.findChildren(QWidget)
                     if id(c) in geo and c.isVisible() and c.parentWidget() is not None
                     and not isinstance(c.parentWidget(), QAbstractItemView)
                     and c.objectName() in ("main_toolbar",) + tuple()
                     and c.geometry() != geo[id(c)]]
            same_frame = (w.view.geometry(), w._side_scroll.geometry(), w.flow.geometry())
            w._show_guide_again()
            pump(0.3)
            ok("D showing / hiding the card moves and resizes nothing",
               not moved and same_frame == (w.view.geometry(), w._side_scroll.geometry(),
                                            w.flow.geometry()) and w.guide_shown())
            card.btn_ok.click()
            pump(0.2)
            w.flow.btn_next.click()                # Track 16 cells
            wait(w)
            pump(0.4)
            ok("D ... but it is there again on the next page, with that page's steps",
               w.guide_shown() and card.title_text().endswith("Step 3 of 4")
               and card.step_texts()[-1] == "Press Graphs & export", card.step_texts())
            shot(w, "guide_track_midnight")
            w._set_theme("rose")
            pump(0.4)
            shot(w, "guide_track_rose")
            w._set_theme("midnight")
            w._show_page(1)
            pump(0.3)
            ok("D ... and stays away on the page where 'Got it' was pressed",
               not w.guide_shown())
            w._show_page(3)
            pump(0.5)
            ok("D Graphs & export: 'Step 4 of 4' - graph, SAVE, EXPORT",
               w.guide_shown() and card.title_text().endswith("Step 4 of 4")
               and card.step_texts() == ["Choose what the graph shows", "Press SAVE",
                                         "Press EXPORT..."], card.step_texts())
            for theme in ("daylight", "lavender"):
                w._set_theme(theme)
                pump(0.4)
                shot(w, f"guide_graphs_{theme}")
            w._set_theme("midnight")
            w._show_page(1)
            pump(0.2)
            acts = [a.text() for a in w._help_menu.actions()]
            w.act_guide.trigger()
            pump(0.3)
            ok("D Help > 'Show the guide again' brings it back for this movie",
               "Show the guide again" in acts and w.guide_shown()
               and card.title_text().endswith("Step 2 of 4"), str(acts))
        elif i < 4:
            close(w)
    ok("D shown by itself for a person's first three movies, not for the fourth",
       shown_for == [True, True, True, False] and GC.state()["movies"] == 4
       and path.exists(), f"{shown_for}, {GC.state()}")
    w.act_guide.trigger()
    pump(0.3)
    ok("D ... Help still brings it back on the fourth", w.guide_shown())
    close(w)
    close(first)
    # 'Don't show again'
    path.unlink()
    w = make_window("guide_never", guide=True)
    pump(0.3)
    was = w.guide_shown()
    w._guide_card.btn_never.click()
    pump(0.2)
    ok("D 'Don't show again': gone, remembered for this person, and said in one line",
       was and not w.guide_shown() and GC.state()["off"] is True
       and "Help" in w.lbl_status.text(), w.lbl_status.text())
    w._show_page(2)
    pump(0.2)
    ok("D ... not on the other pages either", not w.guide_shown())
    close(w)
    w = make_window("guide_never_2", guide=True)
    pump(0.3)
    ok("D ... and not for the next movie (only the second one of this person)",
       not w.guide_shown() and GC.state()["movies"] <= 3, str(GC.state()))
    w.act_guide.trigger()
    pump(0.3)
    ok("D ... Help > 'Show the guide again' still shows it", w.guide_shown())
    close(w)
    # the tests' switch
    path.unlink()
    w = make_window("guide_env", guide=False)      # PETERPIPER_NO_GUIDE=1
    pump(0.3)
    ok("D PETERPIPER_NO_GUIDE=1: never by itself, nothing counted, no card made",
       not w.guide_shown() and w._guide_card is None and not path.exists()
       and GC.disabled_by_env())
    close(w)
    ok("D the steps of every page are short (the start window's too)",
       all(1 <= len(GC.steps(p, bg, n, tr)) <= 3 and all(len(s) <= 40 for s in
                                                        GC.steps(p, bg, n, tr))
           for p in range(4) for bg in (False, True) for n in (0, 1, 16)
           for tr in (False, True)) and GC.steps(0) == ["Check the channels and their names",
                                                        "Press Next"])


# ==========================================================================
#  E) the same numbers as before the new look
# ==========================================================================
# Recorded with the code before the new look (commit 53bf0af): this suite's
# draw_actions(w, "buttons"), then Track, on the synthetic movie above -
#     python dev_tests/test_v44_look.py GOLD
# ROIs are whole numbers (the same on every computer); the measured numbers are
# compared bit for bit on the kind of computer they were recorded on, and to 6
# decimals elsewhere.
GOLD = {
    "rois": "15f0291eb5a0070d",
    "n_cells": 17,
    "track_exact": "e6beb7fcb2db7eff",
    "track_6": "8bee6c679b546849",
    "machine": "win32 AMD64 numpy 2.4.6",
}


def machine():
    return f"{sys.platform} {platform.machine()} numpy {np.__version__}"


def run_gold(how="buttons"):
    w = make_window(f"gold_{how}")
    draw_actions(w, how)
    out = {"rois": roi_digest(w), "n_cells": w._n_cells()}
    w.flow.btn_next.click()                        # Track N cells
    wait(w)
    out["track_exact"] = track_digest(w)
    out["track_6"] = track_digest(w, 6)
    out["machine"] = machine()
    close(w)
    return out


def part_gold():
    got = run_gold()
    print("GOLD = {")
    for k, v in got.items():
        print(f"    {k!r}: {v!r},")
    print("}")


def part_e():
    got = run_gold("menu")
    ok("E the same clicks (every tool, now from the More tools menu) draw exactly the "
       "ROIs they drew before the new look",
       got["rois"] == GOLD["rois"] and got["n_cells"] == GOLD["n_cells"],
       f"{got['n_cells']} cells, {got['rois']} (before: {GOLD['n_cells']}, {GOLD['rois']})")
    ok("E ... and tracking measures the same numbers (to 6 decimals)",
       got["track_6"] == GOLD["track_6"], f"{got['track_6']} (before: {GOLD['track_6']})")
    if got["machine"] == GOLD["machine"]:
        ok("E ... bit for bit (the same kind of computer as the recording)",
           got["track_exact"] == GOLD["track_exact"],
           f"{got['track_exact']} (before: {GOLD['track_exact']})")
    else:
        print(f"SKIPPED E bit-for-bit numbers: recorded on '{GOLD['machine']}', this is "
              f"'{got['machine']}' (compared to 6 decimals above)", flush=True)


# ==========================================================================
#  F) the small fixes
# ==========================================================================
def part_f():
    from peterpiper.segment import Roi
    w = make_window("fixes")
    v = w.view
    box = np.ones((30, 30), bool)
    near_top = Roi(mask=box, bbox=(2, 200, 32, 230)) if _roi_fields() else None
    lower = Roi(mask=box, bbox=(120, 200, 150, 230)) if _roi_fields() else None
    if near_top is None:
        ok("F the test could build a region", False)
    else:
        v.set_bg_candidates([near_top, lower], current=0, show_all=True)
        v.fit()
        pump(0.4)
        tops = []
        for (_rect, lab, _plus), roi in zip(v._bg_items, (near_top, lower)):
            r = lab.mapRectToParent(lab.boundingRect())      # in image pixels
            tops.append((min(r.top(), r.bottom()), max(r.top(), r.bottom()), roi.bbox[0]))
        ok("F a 'BG n' name of a square at the image's top edge is inside the image "
           "(at the square's top left corner)",
           tops[0][0] >= -0.01 and tops[0][1] > tops[0][2], tops[0])
        ok("F ... a square lower down keeps its name above it",
           tops[1][1] <= tops[1][2] + 0.01 and tops[1][0] >= 0, tops[1])
        shot(w, "bg_label_top_midnight")
        v.set_bg_candidates([])
    n0 = len(QT_WARNINGS)
    t = W.Toast(w, "Saved", "A made-up note for the test.", ms=60000)
    pump(0.4)
    t._fade()
    t._fade()                                      # (the timer and the x: twice is fine)
    t0 = time.time()
    gone = False
    while time.time() - t0 < 3 and not gone:
        pump(0.1)
        try:
            gone = not t.isVisible()
        except RuntimeError:
            gone = True
    new = [m for m in QT_WARNINGS[n0:] if "disconnect" in m.lower()]
    ok("F a toast fades and closes without Qt's 'Failed to disconnect' warning",
       gone and not new, str(new[:2]))
    to_tracked(w)
    w._show_page(3)
    pump(0.6)
    w._set_text_size(W.base_font_pt() + 3)
    pump(0.9)
    dock = w._dock
    lay = dock.layout()
    title_h = dock.height() - dock.widget().height()
    need = dock.fontMetrics().height()
    ok("F Graphs & export: the right panel's title 'Graphs' has the height its text "
       "needs, also after the text was made bigger",
       dock.windowTitle() == "Graphs" and dock.isVisible() and title_h >= need + 4
       and lay is not None, f"title bar {title_h} px, text {need} px")
    shot(w, "graphs_title_larger_text_midnight")
    w._set_text_size(0.0)
    w.settings.ui_font_pt = 0.0
    pump(0.6)
    close(w)


def _roi_fields():
    import dataclasses
    from peterpiper.segment import Roi
    try:
        return {"mask", "bbox"} <= {f.name for f in dataclasses.fields(Roi)}
    except TypeError:
        return False


# ==========================================================================
#  G) the pictures (C, A, B, D, F make theirs as they go)
# ==========================================================================
def part_g():
    need = [f"v44_look_{p}_{t}.png" for p in ("start", "draw", "track", "graphs")
            for t in THEMES if p != "start" or t in ("midnight", "daylight", "ocean")]
    have = sorted(p.name for p in SHOTS.glob("v44_look_*.png"))
    groups = {g: [n for n in have if n.startswith(f"v44_look_{g}")]
              for g in ("more_tools", "guide", "message_more")}
    ok("G the pictures of the four pages were written (1366 x 768; midnight, daylight "
       "and four colour themes)",
       all((SHOTS / n).exists() and (SHOTS / n).stat().st_size > 2000 for n in need),
       [n for n in need if not (SHOTS / n).exists()])
    ok("G ... and those of More tools, the guide and 'More about this'",
       all(groups.values()), {g: len(v) for g, v in groups.items()})


def main():
    if "GOLD" in PARTS:
        part_gold()
        return 0
    for name, fn in (("A", part_a), ("B", part_b), ("C", part_c), ("D", part_d),
                     ("E", part_e), ("F", part_f), ("G", part_g)):
        if name in PARTS:
            fn()
    for w in list(APP.topLevelWidgets()):
        try:
            if hasattr(w, "_dirty"):
                w._dirty = False
            w.close()
        except Exception:                                              # noqa: BLE001
            pass
    pump(0.5)
    n = sum(1 for _n, c in RESULTS if c)
    print(f"\n{n} / {len(RESULTS)} checks passed")
    for name, c in RESULTS:
        if not c:
            print("FAILED:", name)
    return 0 if n == len(RESULTS) else 1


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
