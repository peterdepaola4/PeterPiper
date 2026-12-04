"""
The image canvas: one timepoint, one or two channels, with ROI outlines on top,
and the brightness scale bar underneath.

Interaction
    scroll / drag        zoom and pan (pyqtgraph defaults)
    left click on an ROI include / exclude it; shift-click only selects it
    Draw ROI mode        left click adds a vertex, double-click or right click
                         closes the polygon, Esc cancels
    Draw box mode        two left clicks set opposite corners of the background box
    Lasso mode (V2.5)    press, draw around a region, release: a freehand outline
                         (the background drawn by hand)
    Polyline mode (V2.5) clicks add points of a line, double-click / right-click /
                         Enter finishes it (tracker boundary lines)

4.0
    Background candidates  set_bg_candidates(cands, current): translucent green
                         squares 'BG 1'..'BG n' (the current one brighter) with a
                         round '+' beside each: bg_plus_clicked(i); a click inside
                         one: bg_region_clicked(i). The chosen background is a
                         dashed green outline named 'Background'.
    N x background       set_roi_badges({(comp, k): [(channel, multiple)]}, show):
                         a small badge beside every ROI, laid out on each paint
                         (never overlapping each other or another ROI, hidden when
                         zoomed far out). set_roi_info(callback): hover over an ROI
                         shows its exact numbers (bgmultiple.tooltip_html).

Brightness
    One horizontal scale bar with a single handle: the handle is the white
    point. Everything right of it displays as white, and the bar itself shows
    the grey ramp and a faint histogram of the frame, so you can see what you
    are clipping. Drag it, scroll on it, or double-click it for auto. The
    black point is set automatically from the image background. The setting
    is kept when you step through time (so brightness changes you see are
    real), and remembered per channel.

All outlines are drawn as a few long polylines with NaN breaks rather than one
item per ROI, which keeps redrawing instant even with hundreds of cells.

BLOCK: new overlay colours / layers go in _rebuild_overlay().
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QCursor, QFont, QFontMetricsF, QLinearGradient,
                           QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import (QGraphicsItem, QGraphicsObject, QGraphicsRectItem, QHBoxLayout,
                               QLabel, QPushButton, QSizePolicy, QToolTip, QVBoxLayout,
                               QWidget)

from ..segment import Roi

pg.setConfigOptions(imageAxisOrder="row-major", antialias=False)

COL_INCLUDE = (255, 212, 0)
COL_EXCLUDE = (175, 175, 175)          # excluded: grey dotted (as in the trace panel)
COL_SELECT = (0, 229, 255)
COL_BACK = (60, 255, 60)
COL_DRAW = (0, 229, 255)
COL_WALL = (255, 90, 40)               # tracker boundary lines
ACCENT = QColor(0, 200, 255)

# overlay colours: first channel magenta, second green (colour-blind safe;
# overlap shows as white)
OVERLAY_COLOURS = ((1.0, 0.0, 1.0), (0.0, 1.0, 0.0))


def _poly_arrays(rois: Sequence[Roi]) -> tuple[np.ndarray, np.ndarray]:
    """Concatenate ROI outlines into one x/y pair with NaN separators."""
    xs: List[np.ndarray] = []
    ys: List[np.ndarray] = []
    nan = np.array([np.nan])
    for r in rois:
        for c in r.contours():
            xs.append(np.append(np.append(c[:, 0], c[0, 0]), nan))
            ys.append(np.append(np.append(c[:, 1], c[0, 1]), nan))
    if not xs:
        return np.array([]), np.array([])
    return np.concatenate(xs), np.concatenate(ys)


def _nice_ticks(lo: float, hi: float) -> List[float]:
    """1-2-5 ticks between lo and hi (both > 0) on a log axis."""
    out = []
    if hi <= lo or hi <= 0:
        return out
    e0 = int(math.floor(math.log10(max(lo, 1e-9))))
    e1 = int(math.ceil(math.log10(hi)))
    for e in range(e0, e1 + 1):
        for m in (1, 2, 5):
            v = m * 10 ** e
            if lo <= v <= hi:
                out.append(float(v))
    return out


def _fmt(v: float) -> str:
    if v >= 10000:
        return f"{v / 1000:.0f}k"
    if v >= 1000:
        return f"{v / 1000:.1f}k".replace(".0k", "k")
    if v >= 1:
        return f"{v:.0f}"
    return f"{v:g}"


# ==========================================================================
#  The scale bar
# ==========================================================================
class WheelNotches:
    """4.3: wheel events -> whole notches, so a trackpad is as gentle as a mouse.

    A mouse wheel is unchanged: an event of one notch or more (angleDelta >= 120)
    gives round(delta / 120) notches at once, as always. A trackpad (a Mac's, a
    Magic Mouse, a Windows precision touchpad) sends many tiny events; each one
    used to count as a whole notch, so an ROI jumped in size. Now the small
    movements are added up and one notch is given per 120. The glide after the
    fingers lift (momentum) is left out, and with macOS "natural" scrolling the
    direction is turned back, so up always means bigger."""

    def __init__(self) -> None:
        self._acc = 0.0
        self._last = 0.0

    def notches(self, ev) -> int:
        import time
        dy = ev.angleDelta().y()
        try:
            phase = ev.phase()
        except Exception:                                          # noqa: BLE001
            phase = Qt.NoScrollPhase
        if phase == Qt.ScrollMomentum:
            return 0
        if phase == Qt.ScrollBegin:
            self._acc = 0.0
        if not dy:
            return 0
        try:
            if ev.inverted():
                dy = -dy
            fine = (phase != Qt.NoScrollPhase or abs(dy) < 120
                    or not ev.pixelDelta().isNull())
        except Exception:                                          # noqa: BLE001
            fine = abs(dy) < 120
        if not fine:                              # a mouse wheel: exactly as before
            self._acc = 0.0
            return int(round(dy / 120.0))
        now = time.monotonic()
        if now - self._last > 0.6 or (self._acc and (self._acc > 0) != (dy > 0)):
            self._acc = 0.0                       # a new movement, or the other way
        self._last = now
        self._acc += dy
        n = int(self._acc / 120.0)
        self._acc -= n * 120.0
        return n


class ScaleBar(QWidget):
    """
    A log-scaled intensity bar with one draggable white-point handle.

    Absolute mode (one channel): the axis is in counts, from the black point
    to the brightest pixel. Relative mode (overlays): the axis is a multiple
    of each channel's automatic white point (x1 = auto).
    """

    changed = Signal(float)          # new white point (counts, or relative)
    auto_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._fit_height()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.SizeHorCursor)
        self.setToolTip("Brightness: drag the handle to set the white point "
                        "(left = brighter). Scroll to nudge, double-click for auto.\n"
                        "Display only - measurements are never affected.")
        self._lo, self._hi = 1.0, 1000.0     # axis range (log)
        self._white = 500.0
        self._relative = False
        self._hist: Optional[np.ndarray] = None
        self._drag = False

    def _fit_height(self) -> None:
        """Bar + tick labels, sized from the current text size."""
        self.setFixedHeight(int(28 + self.fontMetrics().height() * 1.3))

    def changeEvent(self, ev) -> None:                       # noqa: N802
        from PySide6.QtCore import QEvent
        if ev.type() == QEvent.FontChange:
            self._fit_height()
        super().changeEvent(ev)

    # ------------------------------------------------------------ public
    def set_axis(self, lo: float, hi: float, white: float, relative: bool,
                 hist: Optional[np.ndarray] = None) -> None:
        self._lo = max(1e-6, float(lo))
        self._hi = max(self._lo * 1.5, float(hi))
        self._white = float(np.clip(white, self._lo, self._hi))
        self._relative = relative
        self._hist = hist
        self.update()

    @property
    def white(self) -> float:
        return self._white

    # ----------------------------------------------------------- mapping
    def _track(self) -> QRectF:
        return QRectF(10, 6, max(10, self.width() - 20), 16)

    def _x_of(self, v: float) -> float:
        r = self._track()
        f = (math.log(max(v, self._lo)) - math.log(self._lo)) / \
            (math.log(self._hi) - math.log(self._lo))
        return r.left() + float(np.clip(f, 0, 1)) * r.width()

    def _v_of(self, x: float) -> float:
        r = self._track()
        f = float(np.clip((x - r.left()) / r.width(), 0, 1))
        return math.exp(math.log(self._lo) + f * (math.log(self._hi) - math.log(self._lo)))

    # ------------------------------------------------------------ paint
    def paintEvent(self, _ev) -> None:                       # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        text = pal.color(pal.ColorRole.WindowText)
        r = self._track()
        xw = self._x_of(self._white)

        # grey ramp up to the white point, white beyond it
        path = QPainterPath()
        path.addRoundedRect(r, 5, 5)
        p.setClipPath(path)
        g = QLinearGradient(r.left(), 0, max(r.left() + 1, xw), 0)
        g.setColorAt(0.0, QColor(0, 0, 0))
        g.setColorAt(1.0, QColor(255, 255, 255))
        p.fillRect(QRectF(r.left(), r.top(), xw - r.left(), r.height()), QBrush(g))
        p.fillRect(QRectF(xw, r.top(), r.right() - xw, r.height()), QColor(255, 255, 255))
        # clipped zone: faint accent hatch so it reads as "saturated on screen"
        clip = QColor(ACCENT)
        clip.setAlpha(55)
        p.fillRect(QRectF(xw, r.top(), r.right() - xw, r.height()),
                   QBrush(clip, Qt.BDiagPattern))

        # histogram silhouette
        if self._hist is not None and self._hist.size and self._hist.max() > 0:
            h = self._hist.astype(float)
            h = np.log1p(h) / np.log1p(h.max())
            n = h.size
            poly = QPainterPath(QPointF(r.left(), r.bottom()))
            for i, v in enumerate(h):
                x = r.left() + (i + 0.5) / n * r.width()
                poly.lineTo(QPointF(x, r.bottom() - v * (r.height() - 2)))
            poly.lineTo(QPointF(r.right(), r.bottom()))
            poly.closeSubpath()
            fill = QColor(ACCENT)
            fill.setAlpha(90)
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawPath(poly)
        p.setClipping(False)

        # frame
        frame = QColor(text)
        frame.setAlpha(90)
        p.setPen(QPen(frame, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 5, 5)

        # ticks
        f = QFont(self.font())
        from . import theme as TH                 # 4.4: the theme's small size
        f.setPointSizeF(TH.small_pt(f.pointSizeF() if f.pointSizeF() > 0 else None))
        p.setFont(f)
        tc = QColor(text)
        tc.setAlpha(170)
        p.setPen(QPen(tc, 1))
        ticks = ([0.1, 0.2, 0.5, 1, 2, 5, 10] if self._relative
                 else _nice_ticks(self._lo, self._hi))
        last_x = -1e9
        for v in ticks:
            if not (self._lo <= v <= self._hi):
                continue
            x = self._x_of(v)
            p.drawLine(QPointF(x, r.bottom()), QPointF(x, r.bottom() + 3))
            label = (f"x{v:g}" if self._relative else _fmt(v))
            tw = p.fontMetrics().horizontalAdvance(label) + 6
            if x - last_x > tw + 6:
                p.drawText(QRectF(x - tw / 2, r.bottom() + 3, tw, p.fontMetrics().height() + 2),
                           Qt.AlignHCenter, label)
                last_x = x

        # handle
        p.setPen(QPen(ACCENT, 2))
        p.drawLine(QPointF(xw, r.top() - 3), QPointF(xw, r.bottom() + 1))
        p.setBrush(ACCENT)
        p.setPen(QPen(QColor(20, 20, 20), 1))
        p.drawEllipse(QPointF(xw, r.top() + r.height() / 2), 6.5, 6.5)
        p.end()

    # ------------------------------------------------------------ mouse
    def mousePressEvent(self, ev) -> None:                   # noqa: N802
        if ev.button() == Qt.LeftButton:
            self._drag = True
            self._set_from_x(ev.position().x())

    def mouseMoveEvent(self, ev) -> None:                    # noqa: N802
        if self._drag:
            self._set_from_x(ev.position().x())

    def mouseReleaseEvent(self, _ev) -> None:                # noqa: N802
        self._drag = False

    def mouseDoubleClickEvent(self, _ev) -> None:            # noqa: N802
        self.auto_requested.emit()

    def wheelEvent(self, ev) -> None:                        # noqa: N802
        if not hasattr(self, "_wheel"):
            self._wheel = WheelNotches()
        n = self._wheel.notches(ev)
        if not n:               # 4.3: a sideways swipe, a Mac trackpad's "start / end
            ev.accept()         # of scrolling" event, or not a whole notch yet: nothing
            return
        step = 1.0 if n > 0 else -1.0
        x = self._x_of(self._white) - step * self._track().width() * 0.03
        self._set_from_x(x)
        ev.accept()

    def _set_from_x(self, x: float) -> None:
        self._white = self._v_of(x)
        self.update()
        self.changed.emit(self._white)


# ==========================================================================
#  4.0: background candidates ("BG 1".."BG n", a clickable "+") and the
#  "N x background" badges of every ROI
# ==========================================================================
class _PlusItem(QGraphicsItem):
    """A small round '+' drawn at a fixed screen size (it ignores the zoom), just
    right of its region's right edge (OFF px from its position). Clicks are found
    by ImageView._on_click (plus_at), not here."""

    R = 10.0
    OFF = R + 4.0

    def __init__(self, current: bool = False) -> None:
        super().__init__()
        self.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.current = current
        self.setZValue(31)
        self.setCursor(Qt.PointingHandCursor)

    def boundingRect(self) -> QRectF:                          # noqa: N802
        r = self.R + 2
        return QRectF(self.OFF - r, -r, 2 * r, 2 * r)

    def centre_scene(self) -> QPointF:
        return self.mapToScene(QPointF(self.OFF, 0.0))

    def paint(self, p: QPainter, *_a) -> None:
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.OFF, 0.0)
        fill = QColor(*COL_BACK) if self.current else QColor(20, 24, 28, 220)
        p.setPen(QPen(QColor(*COL_BACK), 1.6))
        p.setBrush(fill)
        p.drawEllipse(QPointF(0, 0), self.R, self.R)
        p.setPen(QPen(QColor(10, 10, 10) if self.current else QColor(*COL_BACK), 2.2))
        a = self.R * 0.5
        p.drawLine(QPointF(-a, 0), QPointF(a, 0))
        p.drawLine(QPointF(0, -a), QPointF(0, a))


class _BadgeLayer(QGraphicsObject):
    """All 'N x background' badges, painted in ONE item in the view box's own
    pixel coordinates (so text stays the same size whatever the zoom). The layout
    (where each badge goes, which are hidden) is redone on every paint: cheap,
    and it follows zoom / pan / resize by itself."""

    GAP = 4.0          # px between the ROI and its badge
    PAD = 3.0          # px inside the pill
    TINY = 9.0         # ROIs smaller than this on screen: the compact badge (just "22×")
    COMPACT_W = 40.0   # ... and narrower than this: the main channel only

    def __init__(self, view: "ImageView") -> None:
        super().__init__()
        self._view = view
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setZValue(40)
        self.entries: list = []        # (key, bbox, pairs_all, pairs_main, strength)
        self.font = QFont()
        self.font.setPointSizeF(max(7.0, self.font.pointSizeF() - 1.0))
        self.font_b = QFont(self.font)
        self.font_b.setBold(True)
        self._fm = QFontMetricsF(self.font)
        self._fmb = QFontMetricsF(self.font_b)
        self._wcache: Dict[Tuple[str, bool], float] = {}
        self.last_rects: List[Tuple[object, QRectF]] = []

    def boundingRect(self) -> QRectF:                          # noqa: N802
        p = self.parentItem()
        return p.boundingRect() if p is not None else QRectF()

    def width_of(self, text: str, bold: bool = False) -> float:
        k = (text, bold)
        w = self._wcache.get(k)
        if w is None:
            w = (self._fmb if bold else self._fm).horizontalAdvance(text)
            self._wcache[k] = w
        return w

    def segments(self, pairs, names: bool = True) -> Tuple[list, float]:
        """[(name, value text, colour, bold, x offset)], total width. names=False:
        the number only ('22×' - the compact badge)."""
        from .. import bgmultiple as BM
        out, x = [], self.PAD
        for i, (name, v) in enumerate(pairs):
            if i:
                x += self.width_of("  ")
            lev = BM.level_of(v)
            nm = f"{name} " if names else ""
            val = BM.fmt_multiple(v) if names else BM.fmt_multiple(v).replace("x", "×")
            out.append((nm, val, BM.LEVEL_COLOURS[lev], lev >= 3, x))
            x += self.width_of(nm) + self.width_of(val, lev >= 3)
        return out, x + self.PAD

    def layout(self) -> List[Tuple[object, QRectF, list]]:
        """[(key, rect in view-box px, segments)] of the badges shown now: no two
        overlap, none lies on another ROI (or its number above it); a badge that
        cannot be placed next to its ROI is left out (the strongest are placed
        first)."""
        v = self._view
        if v._badge_show == "off" or not self.entries:
            return []
        vb = v.vb
        o = vb.mapFromView(QPointF(0.0, 0.0))
        e = vb.mapFromView(QPointF(1.0, 1.0))
        sx, sy = e.x() - o.x(), e.y() - o.y()
        if sx <= 0 or sy <= 0:
            return []
        area = vb.boundingRect()
        h = self._fm.height() + 2 * 1.5
        box = np.array([b for _k, b, *_r in self.entries], float)    # y0, x0, y1, x1
        Ls, Rs = o.x() + box[:, 1] * sx, o.x() + box[:, 3] * sx
        Ts, Bs = o.y() + box[:, 0] * sy, o.y() + box[:, 2] * sy
        # 4.0 integration: badges ALWAYS show - zoomed far out each is the compact
        # form (the main channel's number only, '22×'); one is left out only where it
        # would cover another badge or ROI
        far = float(np.median(Rs - Ls)) < self.TINY
        To = Ts - h - self.GAP                              # each ROI with its number
        # the chosen background: badges keep off its 'Background' label and its outline
        bgr = getattr(v, "_background", None)
        avoid = []
        if bgr is not None:
            y0, x0, y1, x1 = (float(q) for q in bgr.bbox)
            bL, bR, bT, bB = o.x() + x0 * sx, o.x() + x1 * sx, o.y() + y0 * sy, o.y() + y1 * sy
            lw = self.width_of("Background", True) * 1.35 + 12
            lh = h * 1.5
            avoid.append(("label", bL - 2, bT - lh - 4, bL + lw, bT + 2))
            avoid.append(("outline", bL, bT, bR, bB))
        n = len(self.entries)
        P = np.empty((n, 4))                                # placed badges: l, t, r, b
        k_placed = 0
        out = []
        order = np.argsort(-np.array([e_[4] for e_ in self.entries], float), kind="stable")
        for i in order:
            key, _b, pairs_all, pairs_main, _s = self.entries[i]
            L, R, T, B = Ls[i], Rs[i], Ts[i], Bs[i]
            wpx = R - L
            if R < 0 or L > area.right() or B < 0 or T > area.bottom():
                continue
            numbers = v._badge_show == "numbers" or far or wpx < self.TINY
            compact = numbers or v._badge_show == "main" or len(pairs_all) > 2 and wpx < 90 \
                or wpx < self.COMPACT_W
            segs, w = self.segments(pairs_main if compact else pairs_all, names=not numbers)
            if not segs:
                continue
            cy = (T + B) / 2.0
            tries = ((R + self.GAP, cy - h / 2),                     # right
                     (L - self.GAP - w, cy - h / 2),                 # left
                     ((L + R - w) / 2, B + self.GAP),                # below
                     ((L + R - w) / 2, T - self.GAP - h - h))        # above its number
            for (l, t) in tries:
                r, b = l + w, t + h
                if l < area.left() or r > area.right() or t < area.top() or b > area.bottom():
                    continue                                 # only whole badges
                hit = (Ls < r) & (l < Rs) & (To < b) & (t < Bs)
                hit[i] = False
                if hit.any():
                    continue
                bad = False
                for kind, al, at, ar, ab in avoid:
                    if al < r and l < ar and at < b and t < ab:          # touches it
                        if kind == "label":
                            bad = True
                        elif not (l > al + 3 and r < ar - 3 and t > at + 3 and b < ab - 3):
                            bad = True                               # crosses the outline
                if bad:
                    continue
                if k_placed:
                    q = P[:k_placed]
                    if ((q[:, 0] < r) & (l < q[:, 2]) & (q[:, 1] < b) & (t < q[:, 3])).any():
                        continue
                P[k_placed] = (l, t, r, b)
                k_placed += 1
                out.append((key, QRectF(l, t, w, h), segs))
                break
        return out

    def paint(self, p: QPainter, *_a) -> None:
        from .. import bgmultiple as BM
        rects = self.layout()
        self.last_rects = [(k, r) for k, r, _s in rects]
        if not rects:
            return
        p.setRenderHint(QPainter.Antialiasing)
        pill = QColor(BM.BADGE_BG)
        pill.setAlphaF(BM.BADGE_ALPHA)
        name_col = QColor(225, 228, 232)
        asc = self._fm.ascent()
        for _k, r, segs in rects:
            p.setPen(Qt.NoPen)
            p.setBrush(pill)
            p.drawRoundedRect(r, 4, 4)
            base = r.top() + 1.5 + asc
            for nm, val, col, bold, x in segs:
                p.setFont(self.font)
                p.setPen(name_col)
                p.drawText(QPointF(r.left() + x, base), nm)
                p.setFont(self.font_b if bold else self.font)
                p.setPen(QColor(col))
                p.drawText(QPointF(r.left() + x + self.width_of(nm), base), val)


# ==========================================================================
#  The canvas
# ==========================================================================
class ImageView(QWidget):
    """Image + ROI overlay with click selection, manual drawing and the scale bar."""

    roi_clicked = Signal(int, bool)        # (roi index, toggle_include)
    polygon_done = Signal(object)          # list of (x, y)
    rect_done = Signal(object)             # (x, y, w, h)
    empty_clicked = Signal(float, float)   # (x, y): a click where there is no ROI
    context_requested = Signal(float, float, int)   # right-click: (x, y, roi index or -1)
    line_done = Signal(object)             # ((x0, y0), (x1, y1)): a cut line (Split tool)
    point_clicked = Signal(float, float, bool)   # v2.0: every left click (x, y, shift held)
    escape_pressed = Signal()                     # v2.1: Esc (the window turns its tool off)
    wheel_steps = Signal(int)                     # v2.1: wheel while an ROI is being sized
    stroke_done = Signal(object)                  # v2.2: a freehand line [(x, y), ...] (Split)
    lasso_done = Signal(object)                   # v2.5: a freehand outline [(x, y), ...]
    polyline_done = Signal(object)                # v2.5: a line of clicked points [(x, y), ...]
    bg_plus_clicked = Signal(int)                 # 4.0: the '+' of background candidate i (0-based)
    bg_region_clicked = Signal(int)               # 4.0: a click inside candidate i (not on its '+')
    status = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        self.glw = pg.GraphicsLayoutWidget()
        from . import theme as TH                  # V2.9: the image sits on the window's colour
        self.glw.setBackground(TH.current().bg if TH._current is not None else "k")
        self.glw._pd4_bg = True                    # follows a theme change
        lay.addWidget(self.glw, 1)
        self.wheel_adjust = False                 # True: the wheel sizes an ROI, not zoom
        self._wheel_notches = WheelNotches()
        self.glw.viewport().installEventFilter(self)
        self.vb = self.glw.addViewBox(row=0, col=0, lockAspect=True, invertY=True)
        self.vb.setMenuEnabled(False)
        self.img = pg.ImageItem(axisOrder="row-major")
        # display only: when zoomed out the picture is drawn at screen resolution
        # (smooth scrubbing); zoomed in, every pixel is shown. Measurements always
        # use the raw full-resolution pixels.
        self.img.setAutoDownsample(True)
        self.vb.addItem(self.img)
        self._preview, self._preview_f, self._showing_preview = None, 1, False
        self._small_f = 1                          # 4.3: > 1 while a smaller copy is shown
        self.vb.sigRangeChanged.connect(self._range_changed)

        # ---- the one brightness control -----------------------------------
        bar_row = QWidget()
        bl = QHBoxLayout(bar_row)
        bl.setContentsMargins(4, 0, 4, 0)
        bl.setSpacing(8)
        lab = QLabel("Brightness")
        lab.setToolTip("Display only - the measurements are never affected.")
        bl.addWidget(lab)
        self.bar = ScaleBar()
        self.bar.changed.connect(self._on_white)
        self.bar.auto_requested.connect(self.auto_contrast)
        bl.addWidget(self.bar, 1)
        self.lbl_levels = QLabel("")
        self.lbl_levels.setProperty("muted", True)
        self.lbl_levels.hide()          # its text is the bar's tooltip, so the bar keeps its room
        self.btn_auto = QPushButton("Auto")
        self.btn_auto.setToolTip("Black point at the background, white point near "
                                 "the brightest cells of this frame.")
        self.btn_auto.clicked.connect(self.auto_contrast)
        bl.addWidget(self.btn_auto)
        lay.addWidget(bar_row)

        def curve(color, width, dash=False):
            pen = pg.mkPen(QColor(*color), width=width)
            if dash:
                pen.setStyle(Qt.DotLine)
            c = pg.PlotCurveItem(pen=pen, connect="finite")
            c.setZValue(10)
            self.vb.addItem(c)
            return c

        self._c_inc = curve(COL_INCLUDE, 1.4)
        self._c_exc = curve(COL_EXCLUDE, 1.2, dash=True)
        self._c_sel = curve(COL_SELECT, 2.6)
        self._c_bak = curve(COL_BACK, 2.2)
        self._c_bak.setPen(pg.mkPen(QColor(*COL_BACK), width=2.2, style=Qt.DashLine))
        self._c_bak.setZValue(13)                # 4.0: the chosen background: dashed + named
        self._bak_label = pg.TextItem("Background", color=QColor(*COL_BACK), anchor=(0.0, 1.0),
                                      fill=pg.mkBrush(12, 16, 20, 190))
        self._bak_label.setZValue(32)
        self._bak_label.setVisible(False)
        self.vb.addItem(self._bak_label)
        self._c_draw = curve(COL_DRAW, 1.6)
        self._c_ctx = curve((170, 170, 170), 0.9, dash=True)   # other compartments, faint
        self._c_ctx.setZValue(8)
        self._c_wall = curve(COL_WALL, 2.2)                     # tracker boundary lines
        self._c_wall.setZValue(12)
        self._c_wall_sel = curve((255, 255, 255), 3.4)          # ... of the selected cell
        self._c_wall_sel.setZValue(11)
        self._c_bgx = pg.ScatterPlotItem(size=2, pen=None, brush=pg.mkBrush(255, 60, 60, 160),
                                         pxMode=True)            # background pixels left out
        self._c_bgx.setZValue(9)
        self.vb.addItem(self._c_bgx)

        self._labels: List[pg.TextItem] = []
        self._rois: List[Roi] = []
        self._background: Optional[Roi] = None
        self._selected: Optional[int] = None
        self._show_numbers = True
        self._show_outlines = True
        self._ctx_rois: List[Roi] = []
        self._shape = (1, 1)

        # display state: per view key, the black / auto-white per plane and the
        # user's white point (absolute counts for 1 plane, relative for 2)
        self._planes: List[np.ndarray] = []
        self._key = None
        self._ranges: Dict[object, dict] = {}

        self._mode = "view"              # "view" | "polygon" | "rect"
        self._points: List[tuple] = []

        # 4.0: background candidates and the N x background badges / hover
        self._bg_cands: List[Roi] = []
        self._bg_items: list = []        # (rect item, label item, plus item) per candidate
        self._bg_cur = 0
        self._bg_show_all = True
        self._badges = _BadgeLayer(self)
        self._badges.setParentItem(self.vb)
        self._badge_show = "all"
        self._badge_geom: Dict[tuple, Roi] = {}
        self._shown_comp = ""
        self._info_cb = None
        self._hover_key = None
        self.vb.sigRangeChanged.connect(lambda *_a: self._badges.update())
        self.vb.sigResized.connect(self._badges_resized)

        self.glw.scene().sigMouseClicked.connect(self._on_click)
        self.glw.scene().sigMouseMoved.connect(self._on_move)

    # ------------------------------------------------------------- image
    @staticmethod
    def _auto_range(plane: np.ndarray) -> Tuple[float, float]:
        sub = plane[::4, ::4]
        lo, hi = np.percentile(sub, [0.5, 99.8])
        if hi <= lo:
            hi = lo + 1
        return float(lo), float(hi)

    def show_planes(self, planes: Sequence[np.ndarray], key=None,
                    autorange: bool = False, preview=None, preview_f: int = 1,
                    small_f: int = 1, full_shape: Optional[tuple] = None) -> None:
        """
        Show one plane (grey) or two (magenta + green overlay).

        `key` identifies what is being viewed (e.g. the channel or overlay);
        brightness is remembered per key and kept while stepping through time.

        4.3 small_f > 1: `planes` are a smaller display copy (each pixel = small_f x
        small_f pixels of a frame of full_shape) shown until the frame itself is
        read; it is drawn over the frame's own area, so the ROIs stay in place.
        """
        self._planes = [np.asarray(p) for p in planes]
        self._small_f = int(max(1, small_f))
        # V2.9: a reduced display copy (preview_f x smaller), shown while the image is
        # on screen at less than one screen pixel per copy pixel
        self._preview = [np.asarray(p) for p in preview] if preview is not None else None
        self._preview_f = int(preview_f)
        self._key = key
        st = self._ranges.get(key)
        if st is None or len(st["auto"]) != len(self._planes):
            st = {"auto": [self._auto_range(p) for p in self._planes]}
            st["white"] = st["auto"][0][1] if len(self._planes) == 1 else 1.0
            self._ranges[key] = st
        self._render()
        shape = self._planes[0].shape[:2]
        if self._small_f > 1:                      # the frame's shape, not the copy's
            shape = tuple(full_shape) if full_shape is not None else                 tuple(n * self._small_f for n in shape)
        if shape != self._shape:
            self._shape = shape
            autorange = True
        if autorange:
            self.vb.autoRange(padding=0.01)

    def _use_preview(self) -> bool:
        if getattr(self, "_preview", None) is None or self._preview_f < 2:
            return False
        try:
            px = self.vb.viewPixelSize()               # data pixels per screen pixel
            dpr = max(1.0, float(self.glw.devicePixelRatioF()))
        except Exception:                                          # noqa: BLE001
            return False
        return min(px) * dpr >= self._preview_f

    def _shown(self) -> list:
        """What setImage gets: the display copy (when small enough on screen) or the
        frame; the image rectangle always covers the full frame's pixels."""
        self._showing_preview = self._use_preview()
        return self._preview if self._showing_preview else self._planes

    def _place_image(self) -> None:
        from PySide6.QtCore import QRectF
        if getattr(self, "_showing_preview", False):  # block f x f = f x f data pixels
            h, w = (n * self._preview_f for n in self._preview[0].shape[:2])
        else:
            f = int(getattr(self, "_small_f", 1) or 1)
            h, w = (n * f for n in self._planes[0].shape[:2])
        self.img.setRect(QRectF(0, 0, w, h))

    def _range_changed(self, *_a) -> None:
        """Zoomed in past the display copy's resolution: show the full frame."""
        if getattr(self, "_showing_preview", False) and not self._use_preview():
            self._render()
        if getattr(self, "_bg_items", None):          # 4.4: the 'BG n' names stay inside
            self._place_bg_labels()

    def _render(self) -> None:
        if not self._planes:
            return
        st = self._ranges[self._key]
        shown = self._shown()
        if len(self._planes) == 1:
            plane = self._planes[0]
            lo = st["auto"][0][0]
            white = max(st["white"], lo + 1)
            self.img.setImage(shown[0], autoLevels=False, levels=(lo, white))
            self._place_image()
            sub = plane[::8, ::8]                  # the histogram is only a guide
            top = float(max(sub.max(), white * 1.05, lo + 2))
            span_lo = max(1.0, lo)
            edges = np.geomspace(span_lo, top, 65)
            hist = np.histogram(sub, bins=edges)[0]
            self.bar.set_axis(span_lo, top, white, relative=False, hist=hist)
            self._set_levels(f"{lo:.0f} - {white:.0f} counts")
        else:
            g = st["white"]
            rgb = np.zeros(shown[0].shape + (3,), np.float32)
            for p, (lo, hi), col in zip(shown, st["auto"], OVERLAY_COLOURS):
                v = np.clip((p.astype(np.float32) - lo) / max((hi - lo) * g, 1e-6), 0, 1)
                for i in range(3):
                    if col[i]:
                        rgb[..., i] = np.maximum(rgb[..., i], v * col[i])
            self.img.setImage((rgb * 255).astype(np.uint8), autoLevels=False,
                              levels=(0, 255))
            self._place_image()
            self.bar.set_axis(0.1, 10.0, g, relative=True)
            self._set_levels(f"white point x{g:.2f} of auto")

    def _set_levels(self, text: str) -> None:
        self.lbl_levels.setText(text)
        self.bar.setToolTip(f"Display {text}. Drag the handle to set the white point "
                            "(left = brighter); scroll to nudge; double-click for auto.")

    def _on_white(self, v: float) -> None:
        st = self._ranges.get(self._key)
        if st is None:
            return
        st["white"] = float(v)
        if len(self._planes) == 1:          # levels only - no re-upload while dragging
            lo = st["auto"][0][0]
            white = max(st["white"], lo + 1)
            self.img.setLevels((lo, white))
            self._set_levels(f"{lo:.0f} - {white:.0f} counts")
        else:
            self._render()

    def auto_contrast(self) -> None:
        if not self._planes:
            return
        self._ranges.pop(self._key, None)
        self.show_planes(self._planes, self._key, preview=self._preview,
                         preview_f=self._preview_f, small_f=self._small_f,
                         full_shape=self._shape if self._small_f > 1 else None)

    def fit(self) -> None:
        self.vb.autoRange(padding=0.01)

    # -------------------------------------------------------------- ROIs
    def set_rois(self, rois: Sequence[Roi], background: Optional[Roi] = None,
                 selected: Optional[int] = None,
                 colours: Optional[Dict[int, str]] = None, comp: Optional[str] = None) -> None:
        """colours: {roi index: '#rrggbb'} for included cells - the same colour as
        the cell's trace in the trace panel (others: yellow included / red dotted).
        comp (4.0, optional): the compartment these ROIs are - the key the hover
        tooltip asks set_roi_info's callback about."""
        if comp is not None:
            self._shown_comp = str(comp)
        self._rois = list(rois)
        self._background = background
        self._selected = selected
        self._colours = dict(colours or {})
        self._rebuild_overlay()

    def eventFilter(self, obj, ev) -> bool:                   # noqa: N802
        from PySide6.QtCore import QEvent
        if self._mode in ("freehand", "lasso") and ev.type() in (
                QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.MouseButtonRelease,
                QEvent.MouseButtonDblClick):
            return self._freehand_event(ev)
        if self.wheel_adjust and ev.type() == QEvent.Wheel:
            n = self._wheel_notches.notches(ev)     # 4.3: a trackpad adds up to notches
            if n:
                self.wheel_steps.emit(n)
            return True
        return super().eventFilter(obj, ev)

    def set_walls(self, lines: Sequence[Sequence[tuple]], selected: Sequence[Sequence[tuple]] = ()
                  ) -> None:
        """V2.5: tracker boundary lines (lists of image (x, y) points); `selected`
        (the selected cell's lines) are drawn with a white halo."""
        def arrays(ls):
            xs, ys = [], []
            for ln in ls:
                if len(ln) >= 1:
                    pts = list(ln) if len(ln) > 1 else [ln[0], ln[0]]
                    xs += [float(q[0]) for q in pts] + [np.nan]
                    ys += [float(q[1]) for q in pts] + [np.nan]
            return np.asarray(xs, float), np.asarray(ys, float)
        self._walls = [list(ln) for ln in lines]
        self._c_wall.setData(*arrays(self._walls))
        self._c_wall_sel.setData(*arrays([list(ln) for ln in selected]))

    def set_excluded_pixels(self, ys: np.ndarray, xs: np.ndarray) -> None:
        """V2.5: the background pixels left out at this timepoint (bright / moving
        objects), as small red dots (display only); empty arrays clear them."""
        if len(xs) > 200000:                       # display only: every k-th pixel
            k = int(np.ceil(len(xs) / 200000))
            ys, xs = ys[::k], xs[::k]
        self._c_bgx.setData(x=np.asarray(xs, float) + 0.5, y=np.asarray(ys, float) + 0.5)

    def set_context(self, rois: Sequence[Roi]) -> None:
        """Faint dotted outlines (e.g. the other compartments) - not clickable."""
        self._ctx_rois = [r for r in rois if r is not None and r.area]
        if self._show_outlines:
            x, y = _poly_arrays(self._ctx_rois)
            self._c_ctx.setData(x, y)

    def set_show_outlines(self, on: bool) -> None:
        """Outlines (and their numbers) on / off - to look at the cells themselves."""
        self._show_outlines = bool(on)
        x, y = _poly_arrays(self._ctx_rois) if on else (np.array([]), np.array([]))
        self._c_ctx.setData(x, y)
        self._rebuild_overlay()

    def set_show_numbers(self, on: bool) -> None:
        self._show_numbers = bool(on)
        self._rebuild_overlay()

    def _rebuild_overlay(self) -> None:
        colours = getattr(self, "_colours", {})
        if not self._show_outlines:
            for c in (self._c_inc, self._c_exc, self._c_sel):
                c.setData([], [])
            for item in getattr(self, "_c_col", {}).values():
                item.setData([], [])
            for t in self._labels:
                t.setVisible(False)
            self._draw_background()
            return
        inc = [r for k, r in enumerate(self._rois) if r.include and k not in colours]
        exc = [r for r in self._rois if not r.include]
        x, y = _poly_arrays(inc)
        self._c_inc.setData(x, y)
        # one polyline per colour (a handful of items, however many cells)
        groups: Dict[str, List[Roi]] = {}
        for k, r in enumerate(self._rois):
            if r.include and k in colours:
                groups.setdefault(colours[k], []).append(r)
        if not hasattr(self, "_c_col"):
            self._c_col = {}
        for col, item in list(self._c_col.items()):
            if col not in groups:
                item.setData([], [])
        for col, rs in groups.items():
            item = self._c_col.get(col)
            if item is None:
                item = pg.PlotCurveItem(pen=pg.mkPen(QColor(col), width=2.4), connect="finite")
                item.setZValue(11)
                self.vb.addItem(item)
                self._c_col[col] = item
            x, y = _poly_arrays(rs)
            item.setData(x, y)
        x, y = _poly_arrays(exc)
        self._c_exc.setData(x, y)

        sel = self._selected
        sel = [sel] if isinstance(sel, int) else list(sel or [])
        sel = [k for k in sel if 0 <= k < len(self._rois)]
        if sel:
            x, y = _poly_arrays([self._rois[k] for k in sel])
            self._c_sel.setData(x, y)
        else:
            self._c_sel.setData([], [])

        self._draw_background()

        # The number is the cell's ID everywhere: Cell_<n> in the trace panel and
        # the files. Text items are reused (creating them is what made scrubbing slow).
        # Numbers sit just OUTSIDE each outline (above it; below it at the top
        # edge of the image), so they never hide the cell.
        used = 0
        if self._show_numbers:
            H = self._shape[0] if self._shape else 0
            gap = 3
            for k, r in enumerate(self._rois):
                if not r.area:
                    continue
                y0, x0, y1, x1 = r.bbox
                if r.include and k in colours:
                    qc = QColor(colours[k]).lighter(115)
                else:
                    qc = QColor(*(COL_INCLUDE if r.include else COL_EXCLUDE))
                if used == len(self._labels):
                    t = pg.TextItem("", anchor=(0.5, 1.0))
                    f = t.textItem.font()
                    f.setBold(True)
                    t.setFont(f)
                    t.setZValue(20)
                    self.vb.addItem(t)
                    self._labels.append(t)
                t = self._labels[used]
                t.setText(str(k + 1), color=qc)
                above = y0 - gap > 0.04 * max(H, 1)
                t.setAnchor((0.5, 1.0) if above else (0.5, 0.0))
                t.setPos((x0 + x1) / 2.0, y0 - gap if above else y1 + gap)
                t.setVisible(True)
                used += 1
        for t in self._labels[used:]:
            t.setVisible(False)

    def _draw_background(self) -> None:
        """The chosen background region: a dashed green outline named 'Background'."""
        bg = self._background
        if bg is None or not getattr(bg, "area", 0):
            self._c_bak.setData([], [])
            self._bak_label.setVisible(False)
            return
        x, y = _poly_arrays([bg])
        self._c_bak.setData(x, y)
        y0, x0, _y1, _x1 = bg.bbox
        self._bak_label.setPos(float(x0), float(y0) - 2.0)
        self._bak_label.setVisible(True)

    # ------------------------------------------- 4.0 background candidates
    def set_bg_candidates(self, cands: Sequence, current: int = 0,
                          show_all: Optional[bool] = None) -> None:
        """Show proposed background regions (bgpropose.Candidate or Roi, best
        first) as translucent green squares labelled 'BG 1'..'BG n', each with a
        clickable '+' (bg_plus_clicked(i)); the current one is emphasised. []
        clears them (e.g. once a background is chosen)."""
        for it in self._bg_items:
            for g in it:
                self.vb.removeItem(g)
        self._bg_items = []
        self._bg_cands = [getattr(c, "roi", c) for c in (cands or []) if c is not None]
        if show_all is not None:
            self._bg_show_all = bool(show_all)
        for i, r in enumerate(self._bg_cands):
            y0, x0, y1, x1 = r.bbox
            rect = QGraphicsRectItem(QRectF(float(x0), float(y0), float(x1 - x0), float(y1 - y0)))
            rect.setZValue(14)
            lab = pg.TextItem(f"BG {i + 1}", anchor=(0.0, 1.0), fill=pg.mkBrush(12, 16, 20, 200))
            f = lab.textItem.font()
            f.setBold(True)
            lab.setFont(f)
            lab.setZValue(30)
            lab.setPos(float(x0), float(y0))
            lab._bg_xy = (float(x0), float(y0))
            plus = _PlusItem()
            plus.setPos(float(x1), (y0 + y1) / 2.0)
            for g in (rect, lab, plus):
                self.vb.addItem(g)
            self._bg_items.append((rect, lab, plus))
        self._place_bg_labels()
        self.set_bg_current(current)

    def _place_bg_labels(self) -> None:
        """4.4: a 'BG n' name sits above its square - or, when the square is so near
        the top of the image that the name would be cut off there, inside the
        square at its top left corner."""
        try:
            px_h = float(self.vb.viewPixelSize()[1])      # image pixels per screen pixel
        except Exception:                                 # noqa: BLE001
            return
        if not np.isfinite(px_h) or px_h <= 0:
            return
        for _rect, lab, _plus in self._bg_items:
            x0, y0 = getattr(lab, "_bg_xy", (None, None))
            if x0 is None:
                continue
            need = float(lab.boundingRect().height()) * px_h
            inside = y0 - need < 0.0
            if getattr(lab, "_bg_inside", None) != inside:
                lab._bg_inside = inside
                lab.setAnchor((0.0, 0.0) if inside else (0.0, 1.0))

    def set_bg_current(self, i: int) -> None:
        """Emphasise candidate i (0-based): brighter fill, solid thick outline."""
        n = len(self._bg_cands)
        self._bg_cur = int(np.clip(i, 0, max(0, n - 1))) if n else 0
        for k, (rect, lab, plus) in enumerate(self._bg_items):
            cur = k == self._bg_cur
            vis = cur or self._bg_show_all
            fill = QColor(*COL_BACK)
            fill.setAlpha(50 if cur else 26)
            pen = QPen(QColor(*COL_BACK), 2.6 if cur else 1.2)
            pen.setCosmetic(True)
            if not cur:
                pen.setStyle(Qt.DotLine)
            rect.setBrush(fill)
            rect.setPen(pen)
            lab.setColor(QColor(*COL_BACK) if cur else QColor(200, 240, 200))
            plus.current = cur
            plus.update()
            for g in (rect, lab, plus):
                g.setVisible(vis)

    def set_bg_show_all(self, on: bool) -> None:
        """All candidates (True) or only the current one."""
        self._bg_show_all = bool(on)
        self.set_bg_current(self._bg_cur)

    def bg_candidates(self) -> List[Roi]:
        return list(self._bg_cands)

    def bg_current(self) -> int:
        return self._bg_cur

    def show_region(self, roi: Roi, margin: float = 2.5) -> None:
        """Zoom / pan so this region (and some of its surroundings) fills the view."""
        if roi is None:
            return
        y0, x0, y1, x1 = roi.bbox
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        half = max(x1 - x0, y1 - y0) * margin / 2.0
        self.vb.setRange(xRange=(cx - half, cx + half), yRange=(cy - half, cy + half),
                         padding=0)

    def plus_at(self, scene_pos) -> Optional[int]:
        """The candidate whose '+' is under this scene position (or None)."""
        for i, (_rect, _lab, plus) in enumerate(self._bg_items):
            if not plus.isVisible():
                continue
            d = plus.centre_scene() - scene_pos
            if d.x() * d.x() + d.y() * d.y() <= (plus.R + 3) ** 2:
                return i
        return None

    def bg_candidate_at(self, x: float, y: float) -> Optional[int]:
        for i, r in enumerate(self._bg_cands):
            if i < len(self._bg_items) and not self._bg_items[i][0].isVisible():
                continue
            y0, x0, y1, x1 = r.bbox
            if x0 <= x < x1 and y0 <= y < y1:
                return i
        return None

    # ------------------------------------------- 4.0 N x background badges
    def set_roi_badges(self, badges: Dict[tuple, Sequence[Tuple[str, float]]],
                       show: str = "all", rois: Optional[Dict[tuple, Roi]] = None,
                       main: Optional[str] = None, tint: bool = False) -> None:
        """
        badges: {(comp, k): [(channel name, multiple), ...]} at the timepoint shown
        (bgmultiple.multiples). show: 'all' (every channel; shortened to one when
        the ROI is small on screen or there are many channels), 'main' (only
        `main` - the channel shown in the image - else the strongest) or 'off'.
        rois: {(comp, k): Roi} where each badge goes (kept until given again);
        without it (comp, k) uses the k-th ROI of set_rois. Cheap: call it on
        every timepoint change.
        4.0 integration: show 'numbers' = the compact badge only ('22×', the main
        channel); zoomed far out every mode shows that compact form (badges always
        show). tint: each ROI also gets a halo in the colour of its main channel's
        level (bgmultiple.LEVEL_COLOURS) - the level reads where a number is left out.
        """
        from .. import bgmultiple as BM
        self._badge_show = show if show in ("all", "main", "numbers", "off") else "all"
        if rois is not None:
            self._badge_geom = {k: r for k, r in rois.items() if r is not None}
        entries = []
        tint_rois: Dict[int, list] = {0: [], 1: [], 2: [], 3: []}
        for key, pairs in (badges or {}).items():
            r = self._badge_geom.get(key)
            if r is None and isinstance(key, tuple) and len(key) == 2:
                k = key[1]
                if isinstance(k, int) and 0 <= k < len(self._rois):
                    r = self._rois[k]
            if r is None or not getattr(r, "area", 0):
                continue
            pairs = [(str(n), float(v) if v is not None else float("nan")) for n, v in pairs]
            p_all = BM.badge_pairs(pairs, "all", main)
            p_main = BM.badge_pairs(pairs, "main", main)
            s = BM.strongest(pairs)
            entries.append((key, tuple(int(v) for v in r.bbox), p_all, p_main,
                            s[1] if s else 0.0))
            if tint and self._badge_show != "off" and p_main:
                tint_rois[BM.level_of(p_main[0][1])].append(r)
        self._badges.entries = entries
        self._badges.update()
        self._set_tint(tint_rois if tint and self._badge_show != "off" else None)

    def _set_tint(self, by_level) -> None:
        """Halos round the ROIs, one curve per level colour (NaN-separated polylines,
        like the outlines: cheap)."""
        from .. import bgmultiple as BM
        if not getattr(self, "_tint_curves", None):
            self._tint_curves = []
            for col in BM.LEVEL_COLOURS:
                c = QColor(col)
                c.setAlpha(150)
                pen = pg.mkPen(c, width=4.5)
                pen.setCosmetic(True)
                cv = pg.PlotCurveItem(pen=pen, connect="finite")
                cv.setZValue(9)                     # under the outlines (10)
                self.vb.addItem(cv)
                self._tint_curves.append(cv)
        for lev, cv in enumerate(self._tint_curves):
            rois = (by_level or {}).get(lev) or []
            if rois and self._show_outlines:
                x, y = _poly_arrays(rois)
                cv.setData(x, y, connect="finite")
                cv.setVisible(True)
            else:
                cv.setData([], [])
                cv.setVisible(False)

    def badge_rects(self) -> List[Tuple[tuple, QRectF]]:
        """(key, rect in view-box px) of the badges shown now (tests / layout)."""
        return [(k, r) for k, r, _s in self._badges.layout()]

    def _badges_resized(self, *_a) -> None:
        self._badges.prepareGeometryChange()
        self._badges.update()

    def set_roi_info(self, callback) -> None:
        """Hover over an ROI shows a rich tooltip: callback(comp, k) -> dict (see
        bgmultiple.tooltip_html: cell, comp, area_um2, t, baseline_t, channels
        [{name, mean, bg, sum, base_mean, base_bg}]) or ready HTML, or None. Asked
        only when the mouse comes onto another ROI."""
        self._info_cb = callback
        self._hover_key = None

    def roi_tooltip(self, comp: str, k: int) -> str:
        """The hover text of ROI (comp, k) ('' when there is nothing to say)."""
        if self._info_cb is None:
            return ""
        try:
            info = self._info_cb(comp, k)
        except Exception:                                          # noqa: BLE001
            return ""
        if not info:
            return ""
        if isinstance(info, str):
            return info
        from .. import bgmultiple as BM
        return BM.tooltip_html(info)

    def hover_key_at(self, x: float, y: float) -> Optional[tuple]:
        """(comp, k) of the ROI under image point (x, y): the badge ROIs (smallest
        first), else the ROIs shown (set_rois, compartment `comp`)."""
        if self._badge_geom:
            xi, yi = int(round(x)), int(round(y))
            best, best_a = None, None
            for key, r in self._badge_geom.items():
                y0, x0, y1, x1 = r.bbox
                if not (y0 <= yi < y1 and x0 <= xi < x1):
                    continue
                hit = r.outline if getattr(r, "outline", None) is not None else r.mask
                if hit[yi - y0, xi - x0] and (best_a is None or r.area < best_a):
                    best, best_a = key, r.area
            if best is not None:
                return best
        k = self.roi_at(x, y)
        return None if k is None else (self._shown_comp, int(k))

    def _hover(self, pos) -> None:
        if self._info_cb is None or self._mode != "view":
            return
        if not self.vb.sceneBoundingRect().contains(pos):
            key = None
        else:
            x, y = self._scene_to_image(pos)
            key = self.hover_key_at(x, y)
        if key == self._hover_key:
            return
        self._hover_key = key
        if key is None:
            QToolTip.hideText()
            return
        txt = self.roi_tooltip(*key)
        if txt:
            QToolTip.showText(QCursor.pos(), txt, self.glw)
        else:
            QToolTip.hideText()

    # ------------------------------------------------------------- modes
    def start_polygon(self) -> None:
        self._set_mode("polygon")
        self.status.emit("Click around the region; double-click or right-click to "
                         "close it, Esc to cancel.")

    def start_rect(self) -> None:
        self._set_mode("rect")
        self.status.emit("Click two opposite corners of the background box, "
                         "Esc to cancel.")

    def start_line(self) -> None:
        self._set_mode("line")
        self.status.emit("Split: click on one side of the cell, then on the other side - "
                         "the line between the clicks cuts it in two. Esc to stop.")

    def start_freehand(self) -> None:
        """Press, drag a line through an ROI, release: stroke_done(points)."""
        self._set_mode("freehand")
        self._drag = False

    def start_lasso(self) -> None:
        """V2.5: press, draw around a region, release: lasso_done(points) (the
        outline is closed between the last and the first point)."""
        self._set_mode("lasso")
        self._drag = False
        self.status.emit("Hold the left mouse button and draw around the region; release to "
                         "close it. Esc to cancel.")

    def start_polyline(self) -> None:
        """V2.5: click the points of a line; double-click, right-click or Enter
        finishes it: polyline_done(points)."""
        self._set_mode("polyline")
        self.status.emit("Click the points of the line; double-click (or right-click / Enter) "
                         "to finish it. Esc to cancel.")

    def _freehand_event(self, ev) -> bool:
        from PySide6.QtCore import QEvent
        t = ev.type()
        pos = self.glw.mapToScene(ev.position().toPoint())
        if t in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if ev.button() == Qt.RightButton:
                self._drag = False
                self._points = []
                self._c_draw.setData([], [])
                return True
            if ev.button() == Qt.LeftButton:
                self._drag = True
                self._points = [self._scene_to_image(pos)]
            return True
        if t == QEvent.MouseMove:
            if getattr(self, "_drag", False):
                self._points.append(self._scene_to_image(pos))
                pts = self._points + (self._points[:1] if self._mode == "lasso" else [])
                self._c_draw.setData([q[0] for q in pts], [q[1] for q in pts])
            return True
        if t == QEvent.MouseButtonRelease and getattr(self, "_drag", False):
            self._drag = False
            pts = list(self._points)
            self._points = []
            self._c_draw.setData([], [])
            if self._mode == "lasso":
                if len(pts) >= 3:
                    self.lasso_done.emit(pts)        # stays in lasso mode: draw again
                else:
                    self.status.emit("Hold the button down while you draw around the region.")
            elif len(pts) >= 2:
                self.stroke_done.emit(pts)           # stays in freehand mode for the next cut
            return True
        return True

    def start_circle(self) -> None:
        self._set_mode("circle")
        self.status.emit("Click the centre of the cell, then a point on its edge. "
                         "Esc to cancel.")

    def cancel_draw(self) -> None:
        if self._mode != "view":
            self._set_mode("view")
            self.status.emit("Drawing cancelled.")

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        self._points = []
        self._c_draw.setData([], [])
        drawing = mode != "view"
        self.vb.setMouseEnabled(not drawing, not drawing)
        self.setCursor(Qt.CrossCursor if drawing else Qt.ArrowCursor)

    @property
    def mode(self) -> str:
        return self._mode

    # ------------------------------------------------------------ events
    def _scene_to_image(self, pos) -> tuple[float, float]:
        pt = self.vb.mapSceneToView(pos)
        return float(pt.x()), float(pt.y())

    def _on_move(self, pos) -> None:
        if self._mode == "view":
            self._hover(pos)
        if self._mode in ("view", "freehand", "lasso") or not self._points:
            return
        if not self.vb.sceneBoundingRect().contains(pos):
            return
        x, y = self._scene_to_image(pos)
        pts = self._points + [(x, y)]
        if self._mode == "polygon":
            px = [p[0] for p in pts] + [pts[0][0]]
            py = [p[1] for p in pts] + [pts[0][1]]
        elif self._mode == "line":
            (x0, y0) = self._points[0]
            px, py = [x0, x], [y0, y]
        elif self._mode == "polyline":
            px = [q[0] for q in pts]
            py = [q[1] for q in pts]
        elif self._mode == "circle":
            (cx, cy) = self._points[0]
            rad = float(np.hypot(x - cx, y - cy))
            a = np.linspace(0, 2 * np.pi, 64)
            px, py = cx + rad * np.cos(a), cy + rad * np.sin(a)
        else:
            (x0, y0) = self._points[0]
            px = [x0, x, x, x0, x0]
            py = [y0, y0, y, y, y0]
        self._c_draw.setData(px, py)

    def _on_click(self, ev) -> None:
        if not self.vb.sceneBoundingRect().contains(ev.scenePos()):
            return
        x, y = self._scene_to_image(ev.scenePos())

        if self._mode == "polygon":
            if ev.button() == Qt.RightButton or ev.double():
                self._finish_polygon()
            else:
                self._points.append((x, y))
                px = [p[0] for p in self._points]
                py = [p[1] for p in self._points]
                self._c_draw.setData(px, py)
            ev.accept()
            return

        if self._mode == "polyline":
            if ev.button() == Qt.RightButton or ev.double():
                self._finish_polyline()
            else:
                self._points.append((x, y))
                self._c_draw.setData([q[0] for q in self._points], [q[1] for q in self._points])
            ev.accept()
            return

        if self._mode == "line":
            if ev.button() == Qt.RightButton:
                self.cancel_draw()
                ev.accept()
                return
            self._points.append((x, y))
            if len(self._points) == 2:
                p0, p1 = self._points
                self._points = []
                self._c_draw.setData([], [])
                self.line_done.emit((p0, p1))     # stays in line mode for the next cut
            ev.accept()
            return

        if self._mode == "circle":
            if ev.button() == Qt.RightButton:
                self.cancel_draw()
                ev.accept()
                return
            self._points.append((x, y))
            if len(self._points) == 2:
                (cx, cy), (ex, ey) = self._points
                rad = max(2.0, float(np.hypot(ex - cx, ey - cy)))
                a = np.linspace(0, 2 * np.pi, 64, endpoint=False)
                pts = list(zip(cx + rad * np.cos(a), cy + rad * np.sin(a)))
                self._set_mode("view")
                self.polygon_done.emit(pts)
            ev.accept()
            return

        if self._mode == "rect":
            if ev.button() == Qt.RightButton:
                self.cancel_draw()
                ev.accept()
                return
            self._points.append((x, y))
            if len(self._points) == 2:
                (x0, y0), (x1, y1) = self._points
                self._set_mode("view")
                self.rect_done.emit((min(x0, x1), min(y0, y1),
                                     abs(x1 - x0), abs(y1 - y0)))
            ev.accept()
            return

        if ev.button() == Qt.RightButton:
            k = self.roi_at(x, y)
            self.context_requested.emit(x, y, -1 if k is None else int(k))
            ev.accept()
            return
        if ev.button() != Qt.LeftButton:
            return
        if self._bg_items and not ev.double():
            i = self.plus_at(ev.scenePos())          # 4.0: '+' of a background candidate
            if i is not None:
                self.bg_plus_clicked.emit(int(i))
                ev.accept()
                return
            i = self.bg_candidate_at(x, y)
            if i is not None and self.roi_at(x, y) is None:
                self.bg_region_clicked.emit(int(i))
                ev.accept()
                return
        if not ev.double():
            self.point_clicked.emit(x, y, bool(ev.modifiers() & Qt.ShiftModifier))
        k = self.roi_at(x, y)
        if k is not None:
            # plain click = include / exclude; shift-click = only select it
            toggle = not bool(ev.modifiers() & Qt.ShiftModifier)
            self.roi_clicked.emit(k, toggle)
            ev.accept()
        elif not ev.double() and not (ev.modifiers() & Qt.ShiftModifier):
            self.empty_clicked.emit(x, y)      # "there should be a cell here"
            ev.accept()

    def _finish_polygon(self) -> None:
        pts = list(self._points)
        self._set_mode("view")
        if len(pts) >= 3:
            self.polygon_done.emit(pts)
        else:
            self.status.emit("Need at least three points - nothing added.")

    def _finish_polyline(self) -> None:
        pts = []
        for q in self._points:                     # a double-click adds its point twice
            if not pts or abs(q[0] - pts[-1][0]) + abs(q[1] - pts[-1][1]) > 0.5:
                pts.append(q)
        self._points = []
        self._c_draw.setData([], [])
        if len(pts) >= 2:
            self.polyline_done.emit(pts)           # stays in polyline mode for the next line
        else:
            self.status.emit("A line needs at least two points - click them, then double-click.")

    def keyPressEvent(self, ev) -> None:          # noqa: N802 (Qt naming)
        if ev.key() == Qt.Key_Escape:
            self.cancel_draw()
            self.escape_pressed.emit()
            ev.accept()
            return
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self._mode == "polygon":
            self._finish_polygon()
            ev.accept()
            return
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self._mode == "polyline":
            self._finish_polyline()
            ev.accept()
            return
        super().keyPressEvent(ev)

    # ------------------------------------------------------------ lookups
    def roi_at(self, x: float, y: float) -> Optional[int]:
        """Index of the smallest ROI whose mask covers (x, y), or None."""
        xi, yi = int(round(x)), int(round(y))
        best, best_area = None, None
        for k, r in enumerate(self._rois):
            y0, x0, y1, x1 = r.bbox
            if not (y0 <= yi < y1 and x0 <= xi < x1):
                continue
            hit = r.outline if r.outline is not None else r.mask
            if not hit[yi - y0, xi - x0]:
                continue
            if best_area is None or r.area < best_area:
                best, best_area = k, r.area
        return best
