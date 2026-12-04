"""
4.4 "Quick mode: just pick" - a whole movie by one click per question.

One window over the analysis window: a short question on top, two to four big
pictures (or two big buttons beside a picture) to click - keys 1 / 2 / 3 / 4 do the
same -, a thin progress line, "Back" (one step) and "Stop here" (keeps what was
done; the normal pages show it). No typing, no mouse wheel, nothing to read.

The questions, in this order (a step with nothing to ask is skipped):

  0  Which picture shows your cells best?   one picture per channel (at most 4: the
                                ones with the most signal), the SAME busy area in
                                each, each with its own contrast. The click sets
                                the main channel of the first rule (the rule row's
                                own dropdown). Not asked after "Do it like ..." (the
                                taught rules decide) or when cells are drawn already.
  1  Where is the background?   the proposed squares (bgpropose, the picker's own),
                                shown on every channel together, with the picker's
                                own line under each ("Empty", "2 dim cells")
  2  Which outline fits best?   AUTO-DETECT, then the same cells outlined tighter /
                                as found / wider (the 'Resize all cells together'
                                notches)
  3  Keep this cell?            only the cells the app is unsure about (nearest your
                                trained auto-detect's limits; else the dimmest,
                                smallest and edge ones) - at most 8
  4  Did it follow the cell?    after TRACK & MEASURE, only the cells the checks
                                flagged - at most 8; "Try to fix it" shows the ROI
                                troubleshooter's ideas as pictures, each under its
                                own name and on the channel it follows the cell on.
                                A cell that leaves the picture: only Keep it /
                                Leave it out.

then "Done: N cells followed" (with the channel, and one line when many cells are
dim against the background or something bright crossed the background) - See the
graphs / Teach PeterPiper this kind of movie.

EVERY answer calls the analysis window's own methods - the ones its buttons call
(the rule row's channel dropdown, _accept_background, _auto_select / _use_detector,
the Resize tool with 'Resize all' and the wheel's _on_wheel, _set_include, _track,
_use_cell_overrides) - so a movie done here and the same choices made by hand give
the same ROIs and numbers, and are written into the run and its Methods the same
way. Nothing is computed here except which pictures to show (and how bright) and
which cells to ask about.

Pictures: each one has its own brightness range - from the image's background level
up to the brightest part of THAT picture, never less than FLOOR_SD x the noise (an
empty picture stays dark) and never more than SUBJECT_X x the cell the question is
about (a bright neighbour does not hide it).

    dlg = QuickPick(window); dlg.exec()      # dlg.want_teach: 'Teach ...' was pressed
Tests: dlg.kind, dlg.question(), dlg.hint(), dlg.choices, dlg.press(i), dlg.back(),
dlg.busy(), dlg.pics (the pictures of the question), dlg.notes() (the end card).
"""
from __future__ import annotations

import dataclasses
import threading
import time
from typing import Callable, List, Optional, Sequence

import numpy as np
from PySide6.QtCore import QEventLoop, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from .. import retrack as RT
from .. import trouble as TB
from ..manual import resize_roi
from . import theme as TH
from . import widgets as W
from .tips import tip
from .troubledlg import Thumb, _grey

MARK = "#FFD23F"                 # the cell (or outline) the question is about
OTHER = "#6FA8FF"                # the other cells in a wide picture
SQUARE = "#34D399"               # a proposed background square
EDGE = "#FF8A3D"                 # the edge of the image (a cell that leaves the picture)
MAX_ASK = 8                      # at most this many keep / follow questions each
FIX_IDEAS = 4                    # troubleshooter ideas tried for 'Try to fix it'
OUTLINES = ((-2, "Tighter"), (0, "As found"), (2, "Wider"))
WIDTH, HEIGHT = 1060, 620
STRIP = 18                       # the caption's strip UNDER a picture (never on the cell)
FLOOR_SD = 12.0                  # a picture's range reaches at least this many noise SDs
SUBJECT_X = 4.0                  # ... and at most this many times the cell asked about
BG_SD = 25.0                     # the background question: every channel up to this
GAMMA = 0.8
MAX_CHANNELS = 4                 # 'Which picture shows your cells best?': at most 4 cards
AREA_UM = 150.0                  # ... each showing the same square of this side
AREA_PCT, AREA_GAMMA = 99.5, 0.6 # ... a little softer than a cell's picture: with one very
#                                  bright cell in it the dimmer ones still show
SLOW_S = 0.3                     # an answer that took longer: clicks made meanwhile are dropped
# the thin progress line is filled by stage, so it never jumps or goes backwards
P_CHANNEL, P_BACKGROUND, P_FIND, P_OUTLINE, P_KEEP, P_TRACK, P_CHECK = \
    0.0, 0.08, 0.16, 0.22, 0.30, 0.50, 0.75


# ==========================================================================
#  Pictures
# ==========================================================================
def plane_stats(plane: np.ndarray) -> tuple:
    """(lo, background, noise SD) of a whole image, from its darker half only (every
    4th pixel): the 1st percentile, the median and (median - 1st percentile) / 2.33 -
    bright cells do not move any of them."""
    a = np.asarray(plane)
    sub = a[::4, ::4] if min(a.shape) >= 400 else a
    p1, p50 = (float(v) for v in np.percentile(sub, [1.0, 50.0]))
    return p1, p50, max((p50 - p1) / 2.326, 0.5)


def crop_levels(stats: tuple, crop: np.ndarray, subject: Optional[np.ndarray] = None,
                floor: float = FLOOR_SD, cap: float = SUBJECT_X, pct: float = 99.8) -> tuple:
    """The display range (lo, hi) of ONE picture: from the image's background level up
    to the brightest part of this crop (its 99.8th percentile) - at least `floor`
    noise SDs above the background, so an empty picture stays dark, and at most `cap`
    times the brightness of the cell the question is about (`subject`: its pixels),
    so a bright neighbour does not turn it black."""
    lo, bg, sd = stats
    c = np.asarray(crop)
    top = float(np.percentile(c, pct)) if c.size else bg
    if subject is not None and np.size(subject):
        s = float(np.percentile(np.asarray(subject), 99.5))
        top = min(top, bg + cap * max(s - bg, 0.0))
    return lo, max(top, bg + floor * sd, lo + 1.0)


def to_grey(a: np.ndarray, lo: float, hi: float, gamma: float = GAMMA) -> tuple:
    """(QImage, its 8-bit pixels) of an image shown from lo (black) to hi (white)."""
    v = np.clip((np.asarray(a, np.float32) - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    if gamma != 1.0:
        v = v ** gamma
    px = np.ascontiguousarray(np.round(v * 255.0).astype(np.uint8))
    return _grey(px, 0.0, 255.0), px


def square(cy: float, cx: float, half: float, H: int, W: int, clip: bool = True) -> tuple:
    """A square box (y0, x0, y1, x1) of side 2 x half around (cy, cx), moved inside
    the image (smaller only when the image is). clip=False: where it is, also when
    it reaches beyond the image (a cell that leaves the picture)."""
    if not clip:
        side = int(max(8, round(2 * half)))
        y0, x0 = int(round(cy - side / 2)), int(round(cx - side / 2))
        return y0, x0, y0 + side, x0 + side
    side = int(max(8, min(2 * half, H, W)))
    y0 = int(np.clip(round(cy - side / 2), 0, H - side))
    x0 = int(np.clip(round(cx - side / 2), 0, W - side))
    return y0, x0, y0 + side, x0 + side


def crop_of(plane: np.ndarray, box: tuple, fill: float) -> tuple:
    """(plane[y0:y1, x0:x1], None) - or, for a box that reaches beyond the image, the
    crop with `fill` outside and the part that IS image as (y0, x0, y1, x1) in crop
    pixels."""
    H, W = plane.shape[-2:]
    y0, x0, y1, x1 = (int(v) for v in box)
    a, b, c, d = max(0, y0), max(0, x0), min(H, y1), min(W, x1)
    if (a, b, c, d) == (y0, x0, y1, x1):
        return np.asarray(plane[y0:y1, x0:x1]), None
    out = np.full((y1 - y0, x1 - x0), float(fill), np.float32)
    if c > a and d > b:
        out[a - y0:c - y0, b - x0:d - x0] = plane[a:c, b:d]
    return out, (a - y0, b - x0, c - y0, d - x0)


def roi_pixels(plane: np.ndarray, roi) -> Optional[np.ndarray]:
    """The pixels of `plane` inside an ROI (None when it has none)."""
    try:
        y0, x0, y1, x1 = (int(v) for v in roi.bbox)
        got = np.asarray(plane[y0:y1, x0:x1])[np.asarray(roi.mask, bool)]
        return got if got.size else None
    except Exception:                                              # noqa: BLE001
        return None


def roi_paths(roi, y0: int, x0: int) -> List[QPainterPath]:
    out = []
    try:
        cont = roi.contours()
    except Exception:                                              # noqa: BLE001
        cont = []
    for pts in cont:
        if len(pts) < 2:
            continue
        path = QPainterPath()
        path.moveTo(pts[0][0] - x0 + 0.5, pts[0][1] - y0 + 0.5)
        for px, py in pts[1:]:
            path.lineTo(px - x0 + 0.5, py - y0 + 0.5)
        path.closeSubpath()
        out.append(path)
    return out


def busy_area(stack: np.ndarray, chans: Sequence[int], side: int) -> tuple:
    """The square (y0, x0, y1, x1) of `side` pixels that holds the most cells over the
    channels `chans` of a (C, H, W) frame: in each channel the share of clearly
    bright pixels (6 noise SDs above its background) in the square, as a part of
    that channel's best square - added up. So it has something to see in as many
    channels as possible and is not an empty corner."""
    _C, H, Wd = stack.shape
    side = int(max(8, min(side, H, Wd)))
    f = max(1, min(H, Wd) // 480)
    s = max(1, side // f)
    score = None
    for c in chans:
        sub = np.asarray(stack[int(c)])[::f, ::f]
        _lo, bg, sd = plane_stats(sub)
        bright = (sub > bg + 6.0 * sd).astype(np.float32)
        ii = np.pad(bright.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        h, w = bright.shape
        s_ = min(s, h, w)
        win = ii[s_:, s_:] - ii[:-s_, s_:] - ii[s_:, :-s_] + ii[:-s_, :-s_]
        top = float(win.max())
        if top <= 0:
            continue
        score = win / top if score is None else score + win / top
    if score is None:
        return square(H / 2.0, Wd / 2.0, side / 2.0, H, Wd)
    iy, ix = np.unravel_index(int(np.argmax(score)), score.shape)
    return square(iy * f + side / 2.0, ix * f + side / 2.0, side / 2.0, H, Wd)


def signal_of(plane: np.ndarray) -> float:
    """How much there is to see in a channel: the share of clearly bright pixels."""
    a = np.asarray(plane)
    f = max(1, min(a.shape) // 480)
    sub = a[::f, ::f]
    _lo, bg, sd = plane_stats(sub)
    return float((sub > bg + 6.0 * sd).mean())


def few_words(text: str, n: int = 4, chars: int = 26) -> str:
    """An idea's own label as a card's label: first letter big, the bracket dropped
    and cut to n words when it is long."""
    t = " ".join(str(text).split())
    if len(t.split()) > n or len(t) > chars:
        t = t.split(" (")[0]
    words = t.split()
    if len(words) > n:
        t = " ".join(words[:n]).rstrip(",")
    return t[:1].upper() + t[1:]


class Pic(Thumb):
    """troubledlg.Thumb, drawn smoothly at a large size, with a second set of
    (thinner) outlines for the other cells of a wide picture; the caption sits in
    a strip UNDER the picture; the part of a picture that lies beyond the image is
    hatched, with a dashed line along the image's edge."""

    def __init__(self, size: int, strip: int = 0, parent=None) -> None:
        super().__init__(size, parent)
        self.side, self.strip = int(size), int(strip)
        self.setFixedSize(self.side, self.side + self.strip)
        self.others: List[QPainterPath] = []
        self.other_colour = QColor(OTHER)
        self.inside: Optional[tuple] = None      # (y0, x0, y1, x1) of the image, crop px
        self.box: tuple = ()                     # the part of the image shown
        self.lohi: tuple = ()                    # its display range
        self.px: Optional[np.ndarray] = None     # its 8-bit pixels (as drawn, unscaled)
        self.channel = ""                        # what it shows

    def set_others(self, paths, colour: str = OTHER) -> None:
        self.others, self.other_colour = list(paths or []), QColor(colour)
        self.update()

    def paintEvent(self, _e) -> None:                                  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(0, 0, self.side, self.side)
        p.fillRect(r, QColor("#000000"))
        if self.img is not None:
            p.drawImage(r, self.img)
            sx = self.side / max(self.img.width(), 1)
            sy = self.side / max(self.img.height(), 1)
            p.save()
            p.setClipRect(r)
            p.scale(sx, sy)
            if self.inside is not None:          # beyond the image: hatched, a dashed edge
                iy0, ix0, iy1, ix1 = self.inside
                full = QPainterPath()
                full.addRect(QRectF(0, 0, self.img.width(), self.img.height()))
                img = QPainterPath()
                img.addRect(QRectF(ix0, iy0, ix1 - ix0, iy1 - iy0))
                out = full.subtracted(img)
                p.fillPath(out, QColor(20, 24, 34))
                hatch = QBrush(QColor(EDGE), Qt.BDiagPattern)
                hatch.setTransform(hatch.transform().scale(1.0 / max(sx, 1e-6),
                                                           1.0 / max(sy, 1e-6)))
                p.fillPath(out, hatch)
                pen = QPen(QColor(EDGE), 2.4 / max(sx, 1e-6), Qt.DashLine)
                p.setPen(pen)
                p.drawRect(QRectF(ix0, iy0, ix1 - ix0, iy1 - iy0))
            if self.others:
                p.setPen(QPen(self.other_colour, 1.2 / max(sx, 1e-6)))
                for path in self.others:
                    p.drawPath(path)
            p.setPen(QPen(self.colour, 2.2 / max(sx, 1e-6)))
            for path in self.paths:
                p.drawPath(path)
            p.restore()
        if self.caption and self.strip:
            f = p.font()
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(TH.current().text))
            p.drawText(QRectF(0, self.side, self.side, self.strip),
                       Qt.AlignVCenter | Qt.AlignHCenter, self.caption)
        p.end()


class Card(QFrame):
    """One picture choice: its pictures, a number (the key), one or two words and -
    when there is something to say - one small line under them. One click anywhere
    on it answers the question."""
    clicked = Signal()

    def __init__(self, key: int, label: str, pics: Sequence[Pic], cols: int = 1,
                 tip_text: str = "", sub: str = "", pt: int = 14) -> None:
        super().__init__()
        self.setObjectName("quickCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        t = TH.current()
        self.setStyleSheet(
            f"QFrame#quickCard{{background:{t.surface};border:2px solid {t.border};"
            f"border-radius:10px;}} QFrame#quickCard:hover{{border-color:{t.accent};}} "
            f"QFrame#quickCard QLabel{{border:none;background:transparent;}}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 8)
        lay.setSpacing(6)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        for i, pic in enumerate(pics):
            grid.addWidget(pic, i // max(1, cols), i % max(1, cols))
        lay.addLayout(grid)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        row.addWidget(key_badge(key))
        self.lbl = QLabel(label)
        self.lbl.setStyleSheet(f"QLabel{{font-size:{int(pt)}pt;font-weight:700;border:none;"
                               "background:transparent;}")
        row.addWidget(self.lbl)
        row.addStretch(1)
        lay.addLayout(row)
        self.lbl_sub = QLabel(sub)
        self.lbl_sub.setAlignment(Qt.AlignCenter)
        self.lbl_sub.setStyleSheet(f"QLabel{{color:{t.muted};font-size:10pt;border:none;"
                                   "background:transparent;}")
        self.lbl_sub.setVisible(bool(sub))
        lay.addWidget(self.lbl_sub)
        tip(self, (tip_text + "<br>" if tip_text else "") + f"Click it (or press {key}).",
            label)

    def mousePressEvent(self, e) -> None:                              # noqa: N802
        if e.button() == Qt.LeftButton:
            self.clicked.emit()


def key_badge(key: int) -> QLabel:
    t = TH.current()
    b = QLabel(str(key))
    b.setAlignment(Qt.AlignCenter)
    b.setFixedSize(28, 28)
    b.setStyleSheet(f"QLabel{{background:{t.surface2};color:{t.muted};border:1px solid "
                    f"{t.border};border-radius:6px;font-weight:bold;font-size:12pt;}}")
    return b


def big_button(key: int, text: str, tip_text: str, primary: bool = False,
               small: bool = False, width: int = 230) -> QPushButton:
    b = QPushButton(f"{key}    {text}")
    b.setAutoDefault(False)
    b.setCursor(Qt.PointingHandCursor)
    if primary:
        b.setProperty("primary", True)
    if small:                                    # (sizes by style sheet, as the theme's)
        b.setStyleSheet(f"QPushButton{{font-size:12pt;min-height:30px;min-width:{width}px;}}")
    else:
        b.setStyleSheet("QPushButton{font-size:17pt;font-weight:700;min-height:58px;"
                        f"min-width:{width}px;}}")
    tip(b, tip_text + f"<br>Click it (or press {key}).", text)
    return b


# ==========================================================================
#  Which cells to ask about (no measuring - only which pictures are shown)
# ==========================================================================
def unsure_cells(ks: Sequence[int], rois: Sequence, bright: Sequence[float], shape,
                 um: float, n: int = MAX_ASK) -> List[int]:
    """The cells worth a 'Keep this cell?' when no trained auto-detect was used: much
    dimmer than the others (under half the median brightness above background),
    much smaller (under 60 % of the median area) or bigger (over 170 %), or within
    6 um of the image edge - the most unusual first, at most n."""
    if len(ks) < 3:
        return []
    a = np.array([float(r.area) for r in rois], float)
    b = np.array([float(v) for v in bright], float)
    ma, mb = float(np.median(a)), float(np.median(b))
    H, W_ = shape
    edge = int(round(6.0 / max(float(um), 1e-6)))
    out = []
    for i, k in enumerate(ks):
        sc = 0.0
        if mb > 0 and np.isfinite(b[i]) and b[i] < 0.5 * mb:
            sc = max(sc, 1.0 - max(b[i], 0.0) / mb)
        if ma > 0 and a[i] < 0.6 * ma:
            sc = max(sc, 1.0 - a[i] / ma)
        if ma > 0 and a[i] > 1.7 * ma:
            sc = max(sc, min(1.0, a[i] / ma - 1.0))
        y0, x0, y1, x1 = rois[i].bbox
        if y0 < edge or x0 < edge or y1 > H - edge or x1 > W_ - edge:
            sc = max(sc, 0.3)
        if sc > 0:
            out.append((-sc, int(k)))
    out.sort()
    return [k for _s, k in out[:n]]


def bg_words(cand) -> str:
    """The background picker's own line about a proposed square, in two or three
    words: 'Empty' / '2 dim cells' / '2 dim, 1 BRIGHT cell'."""
    n = int(getattr(cand, "n_dim", -1))
    if n < 0:
        return ""
    if getattr(cand, "kind", "") == "empty":
        return "Empty"
    nb = int(getattr(cand, "n_bright", 0) or 0)
    if nb:
        return f"{n} dim, {nb} BRIGHT cell{'s' if nb != 1 else ''}"
    return f"{n} dim cell{'s' if n != 1 else ''}"


# ==========================================================================
#  The window
# ==========================================================================
class QuickPick(QDialog):
    def __init__(self, win, parent=None) -> None:
        super().__init__(parent if parent is not None else win)
        self.w = win
        self.want_teach = False
        self.kind = "busy"                       # busy | channel | background | outline |
        self.choices: List[tuple] = []           # keep | follow | fix | end | stuck
        self.asked: List[dict] = []              # answers so far (for Back)
        self.pics: List[Pic] = []                # the pictures of the question shown
        self.comps = list(win.rules) or ["nucleus"]
        self.comp = self.comps[0]
        own = bool(win._live(self.comp))         # cells are there already: not detected,
        self.detect_tried: set = set()           # no channel / outline / keep questions
        self.outline_pending = False
        self.keep_list: Optional[list] = [] if own else None
        self.keep_i = 0
        self.track_runs = 0
        self.follow_list: Optional[list] = None
        self.follow_i = 0
        self.no_fix: set = set()
        self.fix: Optional[dict] = None
        self.edge = False                        # the cell asked about leaves the picture
        # the channel question: not after 'Do it like ...', not with cells drawn
        self.channel_done = own or getattr(win, "_taught", None) is not None \
            or len(win.exp.channels) < 2
        self._area = None                        # the square every channel card shows
        self._det = None                         # the trained auto-detect used here
        self._unsure_res = None
        self._unsure_started = False
        self._bg_asked = False
        self._busy_text = "Getting ready ..."
        self._busy_frac = 0.0
        self._closing = False
        self._eating = False                     # clicks made while an answer worked
        self._held_box = None
        self._notes: List[str] = []
        self.busy_bar: Optional[QProgressBar] = None
        self._frac = 0.0                         # the thin line (never backwards)
        self._eta = W.TimeLeft()                 # 'Trying other ways ...'
        self.setWindowTitle("Quick mode: just pick")
        self.setModal(True)
        self.setFixedSize(WIDTH, HEIGHT)
        self._build()
        self._timer = QTimer(self)
        self._timer.setInterval(80)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        QTimer.singleShot(0, self._next)

    # ----------------------------------------------------------------- layout
    def _build(self) -> None:
        t = TH.current()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 14, 22, 12)
        lay.setSpacing(6)
        self.lbl_q = QLabel("")                  # (the theme sets sizes by style sheet)
        self.lbl_q.setStyleSheet("QLabel{font-size:22pt;font-weight:700;}")
        self.lbl_q.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.lbl_q)
        self.lbl_hint = QLabel("")
        self.lbl_hint.setAlignment(Qt.AlignCenter)
        self.lbl_hint.setStyleSheet(f"QLabel{{color:{t.muted};font-size:12pt;}}")
        lay.addWidget(self.lbl_hint)
        self.stage = QWidget()
        self.stage_lay = QHBoxLayout(self.stage)
        self.stage_lay.setContentsMargins(0, 4, 0, 4)
        self.stage_lay.setSpacing(16)
        self.stage_lay.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.stage, 1)
        prow = QHBoxLayout()
        prow.setSpacing(10)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.setStyleSheet("QProgressBar{min-height:0px;max-height:6px;border-radius:3px;"
                               "padding:0px;border:none;} "
                               "QProgressBar::chunk{border-radius:3px;}")
        tip(self.bar, "How far you are: the picture to follow, the background, the cells, "
                      "following them, checking them.", "Progress")
        prow.addWidget(self.bar, 1)
        self.lbl_n = QLabel("")
        self.lbl_n.setStyleSheet(f"color:{t.muted};")
        self.lbl_n.setMinimumWidth(64)
        self.lbl_n.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        tip(self.lbl_n, "Which question this is (and which of the cells asked about).",
            "Progress")
        prow.addWidget(self.lbl_n)
        lay.addLayout(prow)
        lay.addSpacing(6)
        brow = QHBoxLayout()
        self.btn_back = QPushButton("◀   Back")
        self.btn_back.setAutoDefault(False)
        self.btn_back.setMinimumHeight(34)
        self.btn_back.setMinimumWidth(120)
        self.btn_back.clicked.connect(self.back)
        tip(self.btn_back, "One step back: your last answer is taken back and asked again.",
            "Back")
        self.btn_stop = QPushButton("Stop here")
        self.btn_stop.setAutoDefault(False)
        self.btn_stop.setMinimumHeight(34)
        self.btn_stop.setMinimumWidth(120)
        self.btn_stop.clicked.connect(self.reject)
        tip(self.btn_stop, "Close the quick mode. Everything done so far stays - go on with "
                           "the normal pages whenever you like.", "Stop here")
        brow.addWidget(self.btn_back)
        brow.addStretch(1)
        brow.addWidget(self.btn_stop)
        lay.addLayout(brow)

    def _clear(self) -> None:
        while self.stage_lay.count():
            it = self.stage_lay.takeAt(0)
            wd = it.widget()
            if wd is not None:
                wd.setParent(None)
                wd.deleteLater()
        self.choices = []
        self.pics = []
        self._notes = []
        self.edge = False

    def _head(self, kind: str, question: str, hint: str = "",
              frac: Optional[float] = None) -> None:
        self.kind = kind
        self.lbl_q.setText(question)
        self.lbl_hint.setText(hint)
        self.lbl_hint.setVisible(bool(hint))
        self.btn_back.setEnabled(bool(self.asked) and kind != "busy")
        self._count(frac)

    def _add(self, label: str, widget, fn: Callable[[], None]) -> None:
        self.choices.append((label, fn))
        sig = getattr(widget, "clicked", None)
        if sig is not None:
            sig.connect(lambda *_a, fn=fn: self._clicked(fn))

    def _clicked(self, fn) -> None:
        if not self._closing and not self._eating and self.kind not in ("busy", "stuck"):
            fn()

    # ----------------------------------------------------------- for tests
    def question(self) -> str:
        return self.lbl_q.text()

    def hint(self) -> str:
        return self.lbl_hint.text() if self.lbl_hint.isVisibleTo(self) else ""

    def notes(self) -> List[str]:
        """The small lines of the end card (the channel is in its hint)."""
        return list(self._notes)

    def busy(self) -> bool:
        return self.kind == "busy"

    def press(self, i: int) -> bool:
        """Choice i (1-based), as a click on it or the key 1 / 2 / 3 / 4."""
        if self._eating or self.kind in ("busy", "stuck") \
                or not (1 <= int(i) <= len(self.choices)):
            return False
        self.choices[int(i) - 1][1]()
        return True

    def keyPressEvent(self, e) -> None:                                # noqa: N802
        k = int(getattr(e.key(), "value", e.key()))
        one = int(getattr(Qt.Key_1, "value", Qt.Key_1))
        if one <= k <= one + MAX_CHANNELS - 1:
            self.press(k - one + 1)
            return
        if k in (int(getattr(Qt.Key_Return, "value", Qt.Key_Return)),
                 int(getattr(Qt.Key_Enter, "value", Qt.Key_Enter))):
            return                               # never an answer by accident
        super().keyPressEvent(e)

    def done(self, r: int) -> None:
        self._closing = True
        self._timer.stop()
        if self.fix is not None:
            self.fix["cancel"].set()
        box, self._held_box = self._held_box, None
        if box is not None:
            try:
                box.show()
            except RuntimeError:
                pass
        try:                                     # the job row's 'done' note: not left behind
            self.w._prow_timer.stop()
            self.w._progress_idle()
        except Exception:                                          # noqa: BLE001
            pass
        super().done(r)

    # ----------------------------------------------------------------- flow
    def _idle(self) -> bool:
        w = self.w
        if w._busy_now() or w.retracking() or w._retrack_timer.isActive():
            return False
        if w.background is None and w._bg_job is not None and not w._bg_job.is_finished():
            return False
        return not (self.fix is not None and self.fix.get("running"))

    def _tick(self) -> None:
        if self._closing or self.kind != "busy":
            return
        w = self.w
        bar = getattr(self, "busy_bar", None)
        if bar is not None:
            try:
                if self.fix is not None and self.fix.get("running"):
                    f = float(self.fix.get("frac", 0.0))
                    bar.setRange(0, 1000)
                    bar.setValue(int(1000 * f))
                    self._eta.feed(f)
                    self.busy_time.setText(self._eta.text())
                elif w._busy_now() or w.retracking():
                    src = w.progress.bar
                    bar.setRange(0, src.maximum())
                    bar.setValue(src.value())
                    self.busy_time.setText(w.progress.lbl_time.text())
                    if self._busy_frac == P_TRACK and src.maximum() > 0:
                        self._set_bar(P_TRACK + (P_CHECK - P_TRACK) * src.value()
                                      / src.maximum())
            except RuntimeError:
                pass
        if self._idle():
            self._next()

    def _flags(self) -> dict:
        return dict(detect_tried=set(self.detect_tried), outline_pending=self.outline_pending,
                    keep_list=None if self.keep_list is None else list(self.keep_list),
                    keep_i=self.keep_i, follow_i=self.follow_i,
                    follow_list=None if self.follow_list is None else list(self.follow_list),
                    no_fix=set(self.no_fix), det=self._det, unsure=self._unsure_res,
                    unsure_started=self._unsure_started, channel_done=self.channel_done)

    def _restore(self, f: dict) -> None:
        self.detect_tried, self.outline_pending = set(f["detect_tried"]), f["outline_pending"]
        self.keep_list, self.keep_i = f["keep_list"], f["keep_i"]
        self.follow_list, self.follow_i = f["follow_list"], f["follow_i"]
        self.no_fix, self._det = set(f["no_fix"]), f["det"]
        self._unsure_res, self._unsure_started = f["unsure"], f["unsure_started"]
        self.channel_done = f["channel_done"]

    def _answer(self, act: Callable[[], None]) -> None:
        """One answer: remembered for Back (the window's undo stack and tracking rules
        as they were), done through the window's own method, then the next question.
        An answer that takes a moment shows a wait cursor, and clicks made while it
        works are dropped - never an answer to a question not yet seen."""
        w = self.w
        rec = dict(flags=self._flags(), top=w._undo_stack[-1] if w._undo_stack else None,
                   rules=[dataclasses.replace(r) for r in w.rules.values()],
                   rules_key=w._rules_key())
        t0 = time.monotonic()
        self._eating = True
        QApplication.setOverrideCursor(Qt.WaitCursor)
        if w.track is not None and len(w.cells) > 60:    # (a long list of cells: a moment)
            self.lbl_hint.setText("One moment ...")
            self.lbl_hint.setVisible(True)
            self.lbl_hint.repaint()
        try:
            act()
        except Exception as exc:                                   # noqa: BLE001
            w.set_status(f"Quick mode: that did not work ({exc}).")
        finally:
            QApplication.restoreOverrideCursor()
            if time.monotonic() - t0 > SLOW_S:
                QApplication.processEvents(QEventLoop.AllEvents, 50)
            self._eating = False
        if self._closing:
            return
        self.asked.append(rec)
        self._next()

    def back(self) -> None:
        """One step back: what the last answer (and anything done by itself after it)
        changed is undone with the window's own Undo - the tracking rules are put
        back as they were -, and it is asked again."""
        w = self.w
        if self._closing or self._eating or not self._idle():
            return
        if self.kind == "fix" and self.fix is not None:      # back to 'Did it follow?'
            self.fix["cancel"].set()
            self.fix = None
            self._next()
            return
        if not self.asked:
            return
        rec = self.asked.pop()
        top = rec["top"]
        if top is None or any(s is top for s in w._undo_stack):
            for _ in range(80):
                if not w._undo_stack or w._undo_stack[-1] is top:
                    break
                n = len(w._undo_stack)
                w._undo()
                if len(w._undo_stack) >= n:
                    break
        if w._rules_key() != rec["rules_key"]:   # the channel answer: the rules as before
            w._set_rules(list(rec["rules"]))
        self._restore(rec["flags"])
        self.fix = None
        self.track_runs = 0
        self._frac = 0.0                         # (the line follows the question again)
        self._next()

    def _next(self) -> None:                                          # noqa: C901
        """Whatever comes next, from the state of the analysis window."""
        w = self.w
        if self._closing:
            return
        if not self._idle():
            self._show_busy(self._busy_text, self._busy_frac)
            return
        self._hold_box()
        comp = self.comp
        # ---- 0  the picture (channel) the cells are found and followed on
        if not self.channel_done and not w._live(comp) and w.track is None:
            if self._ask_channel():
                return
            self.channel_done = True
        # ---- 1  the background
        if w.background is None:
            if not w._bg_cands or w._bg_cands_t != w._bg_frame_t():
                if self._bg_asked:
                    self._show_stuck("No background place found.")
                    return
                self._bg_asked = True
                w._pick_background()
                self._show_busy("Looking for the background ...", P_BACKGROUND)
                return
            self._ask_background(list(w._bg_cands[:3]))
            return
        # ---- 2  the cells and their outline
        if not w._live(comp):
            if comp in self.detect_tried:
                self._show_stuck("No cells found here.")
                return
            self.detect_tried.add(comp)
            self.outline_pending, self.keep_list, self.keep_i = True, None, 0
            self._unsure_res, self._unsure_started = None, False
            self._detect(comp)
            self._show_busy("Finding the cells ...", P_FIND)
            return
        if self.outline_pending:
            taught = (getattr(w, "_taught", None) or {}).get("outline_steps")
            if taught is None and len(w._live(comp)) >= 1:
                self._ask_outline()
                return
            self.outline_pending = False
            self._apply_outline(int(taught or 0))
        # ---- 3  the cells the app is unsure about
        if self.keep_list is None:
            got = self._unsure()
            if got is None:
                self._show_busy("Looking closer at the cells ...", P_OUTLINE)
                return
            self.keep_list, self.keep_i = got, 0
        if self.keep_i < len(self.keep_list):
            k = self.keep_list[self.keep_i]
            if k < len(w.cells) and comp in w.cells[k]:
                self._ask_keep(k)
                return
            self.keep_i += 1
            self._next()
            return
        for c in self.comps[1:]:                 # the other compartments: as AUTO-DETECT
            if not w._live(c) and c not in self.detect_tried:
                self.detect_tried.add(c)
                self._detect(c)
                self._show_busy("Finding the cells ...", P_KEEP)
                return
        # ---- 4  tracking, then the cells the checks flagged
        if w.track is None:
            if self.track_runs >= 2:
                self._show_stuck("The cells could not be followed.")
                return
            self.track_runs += 1
            self.follow_list, self.follow_i = None, 0
            w._show_page(2)                      # Track & check
            w._track()
            if not w._busy_now():
                self._show_stuck("The cells could not be followed.")
                return
            self._show_busy("Following the cells ...", P_TRACK)
            return
        if self.follow_list is None:
            self.follow_list, self.follow_i = self._doubtful(), 0
        if self.fix is not None:
            self._ask_fix()
            return
        if self.follow_i < len(self.follow_list):
            k = self.follow_list[self.follow_i]
            if k < len(w.cells) and comp in w.cells[k]:
                self._ask_follow(k)
                return
            self.follow_i += 1
            self._next()
            return
        self._show_end()

    def _hold_box(self) -> None:
        """A note the window shows after tracking (an object in the background) waits
        until the quick mode is closed - it could not be answered under this window.
        The end card says it in one line."""
        b = getattr(self.w, "_bg_box", None)
        try:
            if b is not None and b.isVisible():
                b.hide()
                self._held_box = b
        except RuntimeError:
            pass

    # ------------------------------------------------------- the thin line
    def _set_bar(self, frac: float) -> None:
        self._frac = max(self._frac, min(1.0, float(frac)))
        self.bar.setValue(int(round(1000 * self._frac)))

    def _count(self, frac: Optional[float] = None) -> None:
        """'Question 3' (in the two rounds about single cells also 'cell 2 of 8') and
        the thin line, filled by stage: the picture, the background, the cells,
        following them, checking them. No total that could jump, never backwards."""
        k = self.kind
        if k == "end":
            self._set_bar(1.0)
            self.lbl_n.setText("Done")
            return
        if k in ("busy", "stuck"):
            if frac is not None:
                self._set_bar(frac)
            return
        txt = f"Question {len(self.asked) + 1}"
        if k == "channel":
            f = P_CHANNEL
        elif k == "background":
            f = P_BACKGROUND
        elif k == "outline":
            f = P_OUTLINE
        elif k == "keep":
            n = max(1, len(self.keep_list or []))
            f = P_KEEP + (P_TRACK - P_KEEP) * self.keep_i / n
            txt += f" · cell {self.keep_i + 1} of {n}"
        else:                                    # follow / fix
            n = max(1, len(self.follow_list or []))
            f = P_CHECK + (1.0 - P_CHECK) * self.follow_i / n
            txt += f" · cell {self.follow_i + 1} of {n}"
        self.lbl_n.setText(txt)
        self._set_bar(f)

    # ------------------------------------------------------------ the busy card
    def _show_busy(self, text: str, frac: Optional[float] = None) -> None:
        self._busy_text = text
        self._busy_frac = self._busy_frac if frac is None else float(frac)
        if self.kind == "busy" and self.lbl_q.text() == text and self.busy_bar is not None:
            return
        self._clear()
        self._head("busy", text, frac=self._busy_frac)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setAlignment(Qt.AlignCenter)
        bl.setSpacing(8)
        self.busy_bar = QProgressBar()
        self.busy_bar.setRange(0, 0)
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setFixedSize(460, 14)
        tip(self.busy_bar, "PeterPiper is working - the next question comes by itself.",
            "Working")
        bl.addWidget(self.busy_bar, 0, Qt.AlignHCenter)
        self.busy_time = QLabel("")
        self.busy_time.setAlignment(Qt.AlignCenter)
        self.busy_time.setStyleSheet(f"color:{TH.current().muted};")
        bl.addWidget(self.busy_time)
        self.stage_lay.addWidget(box)

    def _show_stuck(self, text: str) -> None:
        self._clear()
        self.busy_bar = None
        self._head("stuck", text, "Press Stop here and go on by hand.")

    # ------------------------------------------------------------- pictures
    def _t0(self) -> int:
        w = self.w
        return int(w.t0 if w.t0 is not None else w.cur_t)

    def _plane(self, t: Optional[int] = None) -> np.ndarray:
        """The image the cells are outlined on (the rule's image) at timepoint t."""
        return np.asarray(self.w._guide(self.comp, self._t0() if t is None else int(t)))

    def _plane_of(self, rule, t: int) -> np.ndarray:
        """The image a way of following (a troubleshooter idea's rule) follows the
        cell on at timepoint t: its main channel; None = the compartment's own rule."""
        w = self.w
        if rule is None:
            return self._plane(t)
        C = len(w.exp.channels)
        return np.asarray(w._load_frame(int(t))[min(max(0, int(rule.a)), C - 1)])

    def _picture_name(self, rule=None) -> str:
        """'GFP' / 'GFP + Cy5': what the pictures show, in a word or two."""
        w = self.w
        if rule is not None:
            names = list(w.exp.channels)
            return str(names[min(max(0, int(rule.a)), len(names) - 1)])
        try:
            return str(w._guide_name(self.comp, long=False))
        except Exception:                                          # noqa: BLE001
            return ""

    def _on(self, text: str) -> str:
        """A hint with the picture it is shown on: 'Three outlines, on the GFP picture'."""
        name = self._picture_name()
        return f"{text}, on the {name} picture" if name else text

    def _crop_pic(self, size: int, plane, box, rois, colour=MARK, caption="", others=(),
                  subject=None, stats=None, unit: Optional[np.ndarray] = None,
                  pct: float = 99.8, gamma: float = GAMMA) -> Pic:
        """One picture: the part `box` of `plane` in its own brightness range
        (crop_levels; subject = the ROI the question is about), with the outlines
        `rois` (and, thinner, `others`). unit: a ready 0..1 image instead (the
        background question's all-channel picture)."""
        y0, x0, y1, x1 = (int(v) for v in box)
        pic = Pic(size, STRIP if caption else 0)
        if unit is not None:
            img, px = to_grey(unit, 0.0, 1.0)
            lo, hi, inside = 0.0, 1.0, None
        else:
            stats = stats or plane_stats(plane)
            crop, inside = crop_of(plane, (y0, x0, y1, x1), stats[0])
            real = crop if inside is None else crop[inside[0]:inside[2], inside[1]:inside[3]]
            lo, hi = crop_levels(stats, real,
                                 roi_pixels(plane, subject) if subject is not None else None,
                                 pct=pct)
            img, px = to_grey(crop, lo, hi, gamma)
        paths = [p for r in rois if r is not None for p in roi_paths(r, y0, x0)]
        pic.set(img, paths, colour, caption)
        pic.box, pic.lohi, pic.px, pic.inside = (y0, x0, y1, x1), (lo, hi), px, inside
        pic.channel = self._picture_name() if unit is None else "all channels"
        if others:
            pic.set_others([p for r in others if r is not None for p in roi_paths(r, y0, x0)])
        self.pics.append(pic)
        return pic

    def _cell_box(self, roi, factor: float, min_um: float) -> tuple:
        w = self.w
        H, W_ = w.exp.height, w.exp.width
        cy, cx = roi.centroid
        rad = float(np.sqrt(max(float(roi.area), 1.0) / np.pi))
        half = max(factor * rad, min_um / max(float(w.exp.um_per_px), 1e-6))
        return square(cy, cx, half, H, W_)

    # ------------------------------------------------- 0  which picture
    def _channels(self, stack: np.ndarray) -> List[int]:
        """The channels to show: all of them, or the MAX_CHANNELS with the most to
        see (in the movie's own order)."""
        C = int(stack.shape[0])
        if C <= MAX_CHANNELS:
            return list(range(C))
        best = sorted(range(C), key=lambda c: -signal_of(stack[c]))[:MAX_CHANNELS]
        return sorted(best)

    def _ask_channel(self) -> bool:
        """'Which picture shows your cells best?' - False when there is nothing to
        choose (one channel, no frame)."""
        w = self.w
        try:
            stack = np.asarray(w._load_frame(self._t0()))
        except Exception:                                          # noqa: BLE001
            return False
        if stack.ndim != 3 or stack.shape[0] < 2:
            return False
        names = [str(c) for c in w.exp.channels]
        chans = self._channels(stack)
        if self._area is None:
            side = int(round(AREA_UM / max(float(w.exp.um_per_px), 1e-6)))
            self._area = busy_area(stack, chans, side)
        self._clear()
        self.busy_bar = None
        self._head("channel", "Which picture shows your cells best?",
                   "The same place, in each channel.")
        size = 300 if len(chans) <= 3 else 214
        for i, c in enumerate(chans):
            pic = self._crop_pic(size, stack[c], self._area, [], pct=AREA_PCT,
                                 gamma=AREA_GAMMA)
            pic.channel = names[c]
            card = Card(i + 1, names[c], [pic],
                        tip_text=f"The cells are found and followed on {names[c]} (every "
                                 f"channel is still measured in every cell).")
            self._add(names[c], card, lambda c=c: self._answer(lambda: self._set_channel(c)))
            self.stage_lay.addWidget(card)
        return True

    def _set_channel(self, c: int) -> None:
        """The picture chosen: the main channel of this compartment's rule, through
        the rule row's own dropdown (as choosing it there by hand)."""
        w = self.w
        row = next((r for r in w._rows if r["cmb"].currentData() == self.comp), None)
        if row is None:
            raise ValueError("no tracking rule to set")
        if row["a"].currentIndex() != int(c):
            row["a"].setCurrentIndex(int(c))
        self.channel_done = True

    # ---------------------------------------------------- 1  the background
    def _all_channels(self, stack: np.ndarray, box: tuple) -> np.ndarray:
        """Every channel of a part of the frame in one picture (0..1): each from its
        own background up to BG_SD noise SDs above it, the brightest of them per
        pixel - what is dim in any channel shows, what is bright is white."""
        y0, x0, y1, x1 = box
        out = np.zeros((y1 - y0, x1 - x0), np.float32)
        for c in range(stack.shape[0]):
            lo, bg, sd = plane_stats(stack[c])
            v = (np.asarray(stack[c][y0:y1, x0:x1], np.float32) - lo) \
                / max(bg + BG_SD * sd - lo, 1e-6)
            np.maximum(out, np.clip(v, 0.0, 1.0), out=out)
        return out

    def _ask_background(self, cands: list) -> None:
        w = self.w
        self._clear()
        self.busy_bar = None
        stack = np.asarray(w._load_frame(w._bg_frame_t()))
        H, W_ = stack.shape[-2:]
        size = 300 if len(cands) <= 3 else 240
        self._head("background", "Where is the background?",
                   "Pick a square with no bright cell.")
        for i, c in enumerate(cands):
            by0, bx0, by1, bx1 = (int(v) for v in c.roi.bbox)
            side = max(by1 - by0, bx1 - bx0)
            box = square((by0 + by1) / 2.0, (bx0 + bx1) / 2.0, side, H, W_)
            pic = self._crop_pic(size, None, box, [c.roi], SQUARE,
                                 unit=self._all_channels(stack, box))
            pic.channel = "all channels"
            more = (getattr(c, "cells_text", "") or "").strip()
            why = (getattr(c, "reason", "") or "").strip()
            card = Card(i + 1, f"Square {i + 1}", [pic], sub=bg_words(c),
                        tip_text="The green square would be the background, shown on every "
                                 "channel together: an area with no bright cell in it."
                                 + (f"<br>{more}." if more else "")
                                 + (f" {why[:1].upper() + why[1:]}." if why else ""))
            self._add(f"Square {i + 1}", card,
                      lambda i=i: self._answer(lambda: w._accept_background(i)))
            self.stage_lay.addWidget(card)

    # ------------------------------------------------- 2  cells and outline
    def _detect(self, comp: str) -> None:
        """AUTO-DETECT for this compartment - with the trained auto-detect of the
        kind picked under 'Do it like ...' when it has one that fits."""
        w = self.w
        i = w.cmb_comp.findData(comp)
        if i >= 0 and w.cmb_comp.currentIndex() != i:
            w.cmb_comp.setCurrentIndex(i)
        det = (getattr(w, "_taught", None) or {}).get("detector")
        if det is not None and getattr(det, "comp", "") == comp \
                and det.fits(list(w.exp.channels)):
            if comp == self.comp:
                self._det = det
            w._use_detector(det)
        else:
            if comp == self.comp:
                self._det = None
            w._auto_select()

    def _apply_outline(self, steps: int) -> None:
        """The outline chosen: the Resize tool with 'Resize all cells together' on and
        `steps` notches of the wheel (0: as found - nothing to do)."""
        w = self.w
        if not steps:
            return
        i = w.cmb_comp.findData(self.comp)
        if i >= 0 and w.cmb_comp.currentIndex() != i:
            w.cmb_comp.setCurrentIndex(i)
        was = w.chk_resize_all.isChecked()
        if was:
            w._set_tool("resize")
        else:
            w._set_tool("resize")
            w.chk_resize_all.setChecked(True)
        w._on_wheel(int(steps))
        w._set_tool(None)
        if not was:
            w.chk_resize_all.setChecked(False)

    def _samples(self, n: int = 4) -> List[int]:
        """A few cells to show, from the brightest to the dimmest."""
        w = self.w
        live = w._live(self.comp)
        if len(live) <= n:
            return live
        bright = w._auto_brightness(self.comp, [w.cells[k][self.comp] for k in live],
                                    int(w.t0 or 0))
        order = [live[i] for i in np.argsort(-np.asarray(bright, float))]
        pick = sorted({int(round(q * (len(order) - 1))) for q in np.linspace(0, 1, n)})
        return [order[i] for i in pick]

    def _ask_outline(self) -> None:
        w = self.w
        comp = self.comp
        self._clear()
        self.busy_bar = None
        plane = self._plane()
        stats = plane_stats(plane)
        um = float(w.exp.um_per_px)
        k_mito = float(getattr(w.settings, "mito_k", 3.0))
        ks = self._samples()
        self._head("outline", "Which outline fits best?", self._on("Three outlines"))
        for i, (steps, label) in enumerate(OUTLINES):
            pics = []
            for k in ks:
                base = w.cells[k][comp]
                roi = base
                if steps:
                    others = [c[comp] for j, c in enumerate(w.cells) if j != k and comp in c]
                    nucleus = w.cells[k].get("nucleus") if comp != "nucleus" else None
                    try:
                        roi = resize_roi(plane, base, comp, steps, um, others, nucleus,
                                         k_mito) or base
                    except Exception:                              # noqa: BLE001
                        roi = base
                pics.append(self._crop_pic(138, plane, self._cell_box(base, 2.2, 5.0), [roi],
                                           subject=base, stats=stats))
            card = Card(i + 1, label, pics, cols=2,
                        tip_text="Every cell gets this kind of outline (you can still change "
                                 "single cells on the Draw page).")
            self._add(label, card, lambda s=steps: self._answer(lambda: self._set_outline(s)))
            self.stage_lay.addWidget(card)

    def _set_outline(self, steps: int) -> None:
        self.outline_pending = False
        self._apply_outline(steps)

    # ------------------------------------------------- 3  keep or leave out
    def _unsure(self) -> Optional[List[int]]:
        """The cells to ask about (None: being worked out in the background)."""
        w = self.w
        comp = self.comp
        live = w._live(comp)
        det = self._det
        if det is not None and not self._unsure_started:
            self._unsure_started = True
            try:
                self._start_unsure_job(det)
                return None
            except Exception:                                      # noqa: BLE001
                pass
        if det is not None and self._unsure_res is not None:
            from .. import detectors as DT
            m, picks = self._unsure_res
            keep = DT.select(m.feat, det.limits, det.channels())
            out: List[int] = []
            for _mi, ci in picks:
                if not keep[ci]:
                    continue
                cy, cx = m.rois[ci].centroid
                k = w._roi_at(comp, cx, cy)
                if k is not None and k not in out:
                    out.append(int(k))
            return out[:MAX_ASK]
        rois = [w.cells[k][comp] for k in live]
        bright = w._auto_brightness(comp, rois, int(w.t0 or 0))
        return unsure_cells(live, rois, bright, (w.exp.height, w.exp.width),
                            float(w.exp.um_per_px))

    def _start_unsure_job(self, det) -> None:
        """detectors.uncertain needs every candidate's numbers: worked out again in
        the background (the same blobs as the detection - it is deterministic)."""
        from .. import detectors as DT
        from .workers import FuncJob
        w = self.w
        stack = w._load_frame(int(w.t0 or 0))
        names = list(w.exp.channels)
        um = float(w.exp.um_per_px)

        def work(progress=None):
            m = DT.movie_from_frame(stack, names, um, [], det.main, det.helpers,
                                    name="movie", progress=progress, keep_frame=False)
            return m, DT.uncertain([m], det.limits, det.channels(), n=3 * MAX_ASK)

        def done(res) -> None:
            w._busy(False)
            w.progress.reset("Ready.")
            self._unsure_res = res
        w._start(FuncJob(work), done, "Looking closer at the cells ...")

    def _ask_keep(self, k: int) -> None:
        w = self.w
        comp = self.comp
        self._clear()
        self.busy_bar = None
        plane = self._plane()
        stats = plane_stats(plane)
        roi = w.cells[k][comp]
        others = [c[comp] for j, c in enumerate(w.cells) if j != k and comp in c]
        self._head("keep", "Keep this cell?", self._on("The yellow outline"))
        left = QWidget()
        ll = QHBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(10)
        close = self._crop_pic(300, plane, self._cell_box(roi, 2.4, 6.0), [roi],
                               caption="Close up", subject=roi, stats=stats)
        wide = self._crop_pic(300, plane, self._cell_box(roi, 8.0, 30.0), [roi],
                              caption="With its neighbours", others=others, subject=roi,
                              stats=stats)
        for p in (close, wide):
            tip(p, "The cell PeterPiper is not sure about (yellow), close up and among its "
                   "neighbours (blue).", "The cell")
            ll.addWidget(p)
        self.stage_lay.addWidget(left)
        col = QWidget()
        cl = QVBoxLayout(col)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(12)
        cl.addStretch(1)
        b1 = big_button(1, "Keep", "This is a good cell: it stays in.", primary=True)
        b2 = big_button(2, "Leave out", "Not a good cell: it is left out of the results "
                                        "(you can tick it back in later).")
        b3 = big_button(3, "Not sure", "Leave it as PeterPiper has it (kept).", small=True)

        def keep() -> None:
            self.keep_i += 1

        def leave() -> None:
            w._set_include(comp, k, False)
            self.keep_i += 1
        self._add("Keep", b1, lambda: self._answer(keep))
        self._add("Leave out", b2, lambda: self._answer(leave))
        self._add("Not sure", b3, lambda: self._answer(keep))
        for b in (b1, b2, b3):
            cl.addWidget(b)
        cl.addStretch(1)
        self.stage_lay.addWidget(col)

    # ------------------------------------------------ 4  did it follow it?
    def _doubtful(self) -> List[int]:
        """The cells the existing checks flagged after tracking: a note of the
        quality check (qc.run_qc) or a 'poor' tracking (trouble.stability, the ROI
        troubleshooter's own badge) - the least steady first, at most MAX_ASK."""
        w = self.w
        comp = self.comp
        qc = {q.index: q for q in (w.qc.get(comp) or [])}
        cells = w._followed_cells()
        kw = w._track_kw(cells)
        rule = (kw.get("rules") or {}).get(comp)
        um = float(w.exp.um_per_px)
        now = TB.Candidate("now", None, {}, "", 0.0, 0, True)
        out = []
        for k in w._live(comp):
            if k in w.excl[comp]:
                continue
            q = qc.get(k)
            noted = q is not None and (not q.passed or any(
                r != "drawn by hand, so kept" for r in q.reasons))
            score, grade = 100.0, "good"
            try:
                seed = cells[k][comp]
                main = int(getattr(rule, "a", getattr(seed, "channel", 0)) or 0)
                res = TB.result_of(w.track, now, k, comp, seed, int(w.t0 or 0), um, main,
                                   float(kw.get("max_move_um", 3.0)))
                score, grade = float(res.score), res.grade
            except Exception:                                      # noqa: BLE001
                pass
            if noted or grade == "poor":
                out.append((score, int(k)))
        out.sort()
        return [k for _s, k in out[:MAX_ASK]]

    def _three(self) -> List[int]:
        T = int(self.w.exp.n_timepoints)
        return [0, (T - 1) // 2, T - 1]

    def _four(self) -> List[int]:
        T = int(self.w.exp.n_timepoints)
        return [0, (T - 1) // 3, (2 * (T - 1)) // 3, T - 1]

    def _leaves(self, rois_t: Sequence) -> bool:
        """True when the cell's outline touches the edge of the image at some
        timepoint: it leaves the picture - no way of following can help."""
        H, W_ = self.w.exp.height, self.w.exp.width
        for r in rois_t:
            if r is None or not r.area:
                continue
            y0, x0, y1, x1 = r.bbox
            if y0 <= 0 or x0 <= 0 or y1 >= H or x1 >= W_:
                return True
        return False

    def _follow_box(self, k: int, rois: Sequence, edge: bool = False) -> tuple:
        """One square around these outlines (and the cell as drawn), with 5 um to
        spare - for a cell that leaves the picture, 8 um and reaching beyond the
        image, so its edge shows."""
        w = self.w
        H, W_ = w.exp.height, w.exp.width
        um = float(w.exp.um_per_px)
        boxes = [r.bbox for r in rois if r is not None and r.area] or \
            [w.cells[k][self.comp].bbox]
        b = np.array(boxes)
        y0, x0, y1, x1 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
        half = max(y1 - y0, x1 - x0) / 2.0 + (8.0 if edge else 5.0) / max(um, 1e-6)
        return square((y0 + y1) / 2.0, (x0 + x1) / 2.0, half, H, W_, clip=not edge)

    def _follow_pics(self, k: int, rois_t: Sequence, size: int,
                     ts: Optional[Sequence[int]] = None,
                     names: Sequence[str] = ("Start", "Middle", "End"),
                     box: Optional[tuple] = None, rule=None, edge: bool = False) -> List[Pic]:
        """The cell at the start, middle and end of the movie (or at the timepoints ts)
        with its outline there - the same part of the image in all of them (box, or
        the square around these outlines), so a cell that moves shows; each picture
        in its own brightness range, on the image the cell is followed on (rule)."""
        ts = list(ts) if ts is not None else self._three()
        if box is None:
            box = self._follow_box(k, [rois_t[t] for t in ts], edge)
        pics = []
        for t, name in zip(ts, names):
            r = rois_t[t]
            has = r is not None and bool(r.area)
            pic = self._crop_pic(size, self._plane_of(rule, t), box, [r] if has else [],
                                 caption=name, subject=r if has else None)
            pic.channel = self._picture_name(rule)
            pics.append(pic)
        return pics

    def _ask_follow(self, k: int) -> None:
        w = self.w
        comp = self.comp
        self._clear()
        self.busy_bar = None
        g = w.track["rois"][comp]
        rois_t = [g[t][k] for t in range(len(g))]
        edge = self._leaves(rois_t)
        if edge:
            self._head("follow", "Keep this cell?", "This cell leaves the picture.")
        else:
            self._head("follow", "Did it follow the cell?", self._on("Start, middle, end"))
        self.edge = edge
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(12)
        prow = QHBoxLayout()
        prow.setSpacing(10)
        prow.addStretch(1)
        for p in self._follow_pics(k, rois_t, 290, edge=edge):
            tip(p, "The yellow outline is where PeterPiper followed this cell."
                + (" The dashed line is the edge of the image: beyond it (striped) nothing "
                   "was recorded." if edge else ""), "The cell")
            prow.addWidget(p)
        prow.addStretch(1)
        bl.addLayout(prow)
        brow = QHBoxLayout()
        brow.setSpacing(12)
        brow.addStretch(1)
        yes_txt, no_txt = ("Keep it", "Leave it out") if edge else ("Yes", "No - leave it out")
        b1 = big_button(1, yes_txt, "It is measured while it is in the picture: keep it."
                        if edge else "The outline stays on the cell: keep it.", primary=True)
        b2 = big_button(2, no_txt, ("The cell is" if edge else "The outline lost the cell: "
                                    "it is") + " left out of the results (you can tick it "
                                               "back in later).")

        def yes() -> None:
            self.follow_i += 1

        def no() -> None:
            w._set_include(comp, k, False)
            self.follow_i += 1
        self._add(yes_txt, b1, lambda: self._answer(yes))
        self._add(no_txt, b2, lambda: self._answer(no))
        brow.addWidget(b1)
        brow.addWidget(b2)
        if not edge and k not in self.no_fix \
                and RT.replayable(w.track, int(w.exp.n_timepoints)):
            b3 = big_button(3, "Try to fix it", "PeterPiper follows this one cell a few "
                                                "other ways and shows them: pick the best.")
            self._add("Try to fix it", b3, lambda: self._start_fix(k))
            brow.addWidget(b3)
        brow.addStretch(1)
        bl.addLayout(brow)
        self.stage_lay.addWidget(box)

    def _start_fix(self, k: int) -> None:
        """The ROI troubleshooter's first ideas for this cell (trouble.alternatives /
        run_candidates), in the background; then they are shown as pictures."""
        w = self.w
        comp = self.comp
        t0 = int(w.t0 or 0)
        own: dict = {}
        try:
            cells = w._followed_cells()
            kw = w._track_kw(cells)
            frame = np.asarray(w._load_frame(t0))
            um = float(w.exp.um_per_px)
            own = w.overrides.get((comp, k)) or {}
            cur = own.get("rule") or (kw.get("rules") or {}).get(comp)
            st = {"size_tol": kw.get("size_tol", 0.25), "max_move_um": kw.get("max_move_um", 3.0)}
            st.update(own.get("settings") or {})
            snr = TB.channel_snr(frame, cells[k][comp], um)
            cands = TB.alternatives(k, comp, cur, w.exp, cells, frame, st,
                                    float(kw.get("gate_snr", 5.0)), snr=snr)
            ideas = [c for c in cands if not c.current][:FIX_IDEAS]
        except Exception:                                          # noqa: BLE001
            ideas = []
        if not ideas:
            self.no_fix.add(k)
            self._next()
            return
        batch = [cands[0]] + ideas
        box = TB.neighbourhood(w.track, k, comp, cells, um, w.exp.height, w.exp.width)
        cache = RT.CropCache(w.src, box, int(w.exp.n_timepoints))
        fix = dict(k=k, results=[], running=True, cancel=threading.Event(), frac=0.0,
                   rule=own.get("rule"))
        self.fix = fix
        src, exp, bg, prev, ov = w.src, w.exp, w.background, w.track, dict(w.overrides)

        def prog(f, _m="") -> bool:
            fix["frac"] = float(f) if f is not None and float(f) >= 0 else fix["frac"]
            return not fix["cancel"].is_set()

        def work() -> None:
            try:
                cache.fill(lambda f, m: prog(0.2 * float(f)))
                for r in TB.run_candidates(src, exp, cells, bg, t0, prev, k, comp, batch, kw,
                                           ov, progress=prog, cancel=fix["cancel"],
                                           cache=cache, workers=1):
                    fix["results"].append(r)
            except Exception:                                      # noqa: BLE001
                pass
            finally:
                fix["running"] = False
        fix["thread"] = threading.Thread(target=work, name="peterpiper-quick-fix", daemon=True)
        self._eta.restart()
        fix["thread"].start()
        self._show_busy("Trying other ways ...")

    def _ask_fix(self) -> None:
        w = self.w
        fix = self.fix
        k = fix["k"]
        res = [r for r in fix["results"] if r.rois and not r.error]
        now = next((r for r in res if r.candidate.current), None)
        ideas = [r for r in TB.ranked(res) if not r.candidate.current][:2]
        if now is None or not ideas:
            self.no_fix.add(k)
            self.fix = None
            self._next()
            return
        self._clear()
        self.busy_bar = None
        self._head("fix", "Which one follows it best?", "Four moments of the movie, three ways.")
        shown = [now] + ideas
        ts = self._four()
        # ONE square for the three cards and the four moments: the same place, the same zoom
        box = self._follow_box(k, [r.rois[t] for r in shown for t in ts])
        for i, r in enumerate(shown):
            cand = r.candidate
            # the picture each way follows the cell on (as it is: the cell's own way)
            rule = fix.get("rule") if cand.current or cand.rule is None else cand.rule
            label = "As it is" if cand.current else few_words(cand.label)
            pics = self._follow_pics(k, r.rois, 140, ts, ("Start", "Then", "Later", "End"),
                                     box=box, rule=rule)
            card = Card(i + 1, label, pics, cols=2, pt=12,
                        sub=f"{self._picture_name(rule)} picture",
                        tip_text="The tracking as it is now." if cand.current
                        else f"{cand.label}: {cand.why}")

            def use(r=r) -> None:
                if not r.candidate.current:
                    self._busy_text = "Following this cell again ..."
                    w._use_cell_overrides(k, self.comp, TB.choice_overrides(
                        w.overrides, k, self.comp, r.candidate))
                self.fix = None
                self.follow_i += 1
            self._add(label, card, lambda use=use: self._answer(use))
            self.stage_lay.addWidget(card)

    # -------------------------------------------------------------- the end
    def n_followed(self) -> int:
        w = self.w
        return len([k for k in w._live(self.comp) if k not in w.excl[self.comp]])

    def _end_notes(self) -> List[tuple]:
        """The end card's small lines (text, hover): many cells dim against the
        background; something bright crossed the background square."""
        w = self.w
        out = []
        try:
            inc = [k for k in w._live(self.comp) if k not in w.excl[self.comp]]
            low = [k for k in w.traces.low_cells() if k in set(inc)]
            if len(low) >= max(2, 0.25 * len(inc)):
                where = "against the background"
                try:                               # the channel(s) of the graph shown
                    names = [str(w.traces._M.channels[c]) for c in w.traces.flag_channels()]
                    if 1 <= len(names) <= 2:
                        where = "in " + " or ".join(names)
                except Exception:                                  # noqa: BLE001
                    pass
                out.append((f"{len(low)} of {len(inc)} are dim {where} - see Track & check",
                            "Flagged, still measured: these cells are below the 'low vs "
                            "background' limit at the baseline in a channel of the graph "
                            "shown. The list on the Track & check page marks them 'low'."))
        except Exception:                                          # noqa: BLE001
            pass
        box = self._held_box if self._held_box is not None else getattr(w, "_bg_box", None)
        try:
            warn = box.text() if box is not None and (box is self._held_box
                                                      or box.isVisible()) else ""
        except RuntimeError:
            warn = ""
        if warn:
            out.append(("Something bright crossed the background square - see the note",
                        warn + " (The note opens when you close the quick mode.)"))
        return out

    def _show_end(self) -> None:
        self._clear()
        self.busy_bar = None
        n = self.n_followed()
        name = self._picture_name()
        self._head("end", f"Done: {n} cell{'s' if n != 1 else ''} followed",
                   f"Followed on the {name} picture." if name else "")
        col = QWidget()
        cl = QVBoxLayout(col)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(14)
        cl.addStretch(1)
        t = TH.current()
        for text, why in self._end_notes():
            lb = QLabel("⚠  " + text)
            lb.setAlignment(Qt.AlignCenter)
            lb.setStyleSheet(f"QLabel{{color:{getattr(t, 'warn', t.text)};font-size:12pt;}}")
            tip(lb, why, "Worth a look")
            cl.addWidget(lb, 0, Qt.AlignHCenter)
            self._notes.append(text)
        b1 = big_button(1, "See the graphs", "Go to the Graphs & export page: the graphs of "
                                             "these cells, SAVE and EXPORT.", primary=True,
                        width=520)
        b2 = big_button(2, "Teach PeterPiper this kind of movie",
                        "Remember how this movie was done, so the next movie of this kind "
                        "needs even fewer clicks.", width=520)
        for b in (b1, b2):
            cl.addWidget(b, 0, Qt.AlignHCenter)
        cl.addStretch(1)
        self._add("See the graphs", b1, self._see_graphs)
        self._add("Teach PeterPiper this kind of movie", b2, self._teach)
        self.stage_lay.addWidget(col)

    def _see_graphs(self) -> None:
        self.w._show_page(3)                     # Graphs & export
        self.accept()

    def _teach(self) -> None:
        self.want_teach = True
        self.accept()
