"""
4.5 Smart detect: one movie, done by answers - Quick mode (quickpick.QuickPick) with
the memory of this kind of movie (smartlearn).

What is the same as Quick mode: the window, Back / Stop here, the keys 1 2 3, the
pictures, 'Which outline fits best?', 'Did it follow the cell?' with 'Try to fix
it', and that EVERY answer goes through the analysis window's own methods - so a
movie done here and the same choices made by hand give the same ROIs and numbers.

What is different:

  a new kind     'What should be outlined?' (nuclei / whole cells / both) and one
                 'Which picture shows ... best?' per compartment - asked once, then
                 remembered for movies with the same channels and objective
  background     the first proposed place is taken; the whole-picture check shows it
                 (a click on the green square moves it to the next proposed place)
  Keep this      asked only for the cells the learned rule is unsure about, plus a
  cell?          few spot checks among the ones it is sure about. PeterPiper's guess
                 is written down before every answer - 'Agreed with you on 46 of the
                 last 50 cells' counts exactly those. Once it guesses well (27 of the
                 last 30) the spot checks become rare: a movie is then two clicks
  Does this      the whole picture with every cell: kept (yellow) or left out (grey,
  look right?    dashed). A click on a cell flips it. 'Looks right' is what teaches:
                 every cell of the movie with your final answer goes into the memory
  What was this  cell type and what each channel was outlined for, filled in from
  movie?         the file name and from what was just done; shown while the cells
                 are followed. Kept with the run (state 'smart') - Compare reads it

advance() holds the steps that need no answer (background, AUTO-DETECT, the outline
of a known kind, the numbers per cell); the folder window calls it for the NEXT
movie while you answer the current one.

    dlg = SmartPick(window, memory or None, info, parent); dlg.exec()
    dlg.finished  the movie was done to the end (window._smart is set: export it)
Tests: as QuickPick, plus dlg.review (the whole picture), dlg.card (the card).
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

import numpy as np
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QVBoxLayout, QWidget)

from .. import __version__
from .. import celllines as CL
from .. import smartlearn as SL
from ..rules import TrackRule
from . import theme as TH
from . import widgets as W
from .quickpick import (AREA_GAMMA, AREA_PCT, AREA_UM, MARK, P_CHANNEL, P_CHECK, P_FIND,
                        P_KEEP, P_OUTLINE, P_TRACK, SQUARE, Card, QuickPick, big_button,
                        busy_area, crop_levels, plane_stats, roi_paths, to_grey, unsure_cells)
from .tips import tip

LEFT_OUT = "#9AA3B2"             # a cell left out, in the whole picture (dashed)
P_REVIEW, P_CARD = 0.44, 0.52
WHAT = (("Nuclei", ["nucleus"]), ("Whole cells", ["cell"]), ("Both", ["nucleus", "cell"]))
PLURAL = {"nucleus": "nuclei", "cell": "whole cells"}
USES = (("nucleus", "(nucleus)"), ("cell", "(whole cell)"), ("", "not used for an ROI"))
UNKNOWN, OTHER = "Unknown", "Other…"
SCORE_FROM = 10                  # the 'agreed with you' line: from this many answers


# ==========================================================================
#  Steps that need no answer
# ==========================================================================
def new_state() -> dict:
    return dict(bg_asked=False, bg_i=0, tried=set(), outlined=False, outline_used=None,
                feat=None)


def copy_state(st: dict) -> dict:
    return dict(st, tried=set(st["tried"]))


def window_idle(w) -> bool:
    if w._busy_now() or w.retracking() or w._retrack_timer.isActive():
        return False
    return not (w.background is None and w._bg_job is not None
                and not w._bg_job.is_finished())


def apply_plan(w, plan: Sequence[dict]) -> bool:
    """The window's tracking rules as the kind says: one rule per compartment, on
    its channel (the rule rows themselves). False: a channel is not in this movie."""
    names = [str(c) for c in w.exp.channels]
    if not plan or any(p["channel"] not in names for p in plan):
        return False
    rules = [TrackRule(p["comp"], names.index(p["channel"])) for p in plan]
    key = tuple((r.comp, int(r.a), r.effective_mode(), -1, tuple(r.helper_list()))
                for r in rules)
    if w._rules_key() != key:
        w._set_rules(rules)
    return True


def select_comp(w, comp: str) -> None:
    i = w.cmb_comp.findData(comp)
    if i >= 0 and w.cmb_comp.currentIndex() != i:
        w.cmb_comp.setCurrentIndex(i)


def apply_outline(w, comp: str, steps: int) -> None:
    """The outline chosen for this kind: the Resize tool with 'Resize all cells
    together' on and `steps` notches of the wheel (0: as found)."""
    if not steps:
        return
    select_comp(w, comp)
    was = w.chk_resize_all.isChecked()
    w._set_tool("resize")
    if not was:
        w.chk_resize_all.setChecked(True)
    w._on_wheel(int(steps))
    w._set_tool(None)
    if not was:
        w.chk_resize_all.setChecked(False)


def cells_now(w, comp: str) -> tuple:
    """(cell numbers, their ROIs) of this compartment as they are now."""
    live = list(w._live(comp))
    return live, [w.cells[k][comp] for k in live]


def _same_cells(feat: Optional[dict], w, comp: str) -> bool:
    if not feat:
        return False
    live, rois = cells_now(w, comp)
    return feat["live"] == live and feat["areas"] == [int(r.area) for r in rois]


def start_numbers(w, comp: str, st: dict) -> None:
    """The numbers per cell (smartlearn.features), worked out in the background."""
    from .workers import FuncJob
    live, rois = cells_now(w, comp)
    t0 = int(w.t0 if w.t0 is not None else w.cur_t)
    stack = w._load_frame(t0)
    names = [str(c) for c in w.exp.channels]
    um = float(w.exp.um_per_px)
    areas = [int(r.area) for r in rois]

    def work(progress=None):
        return SL.features(np.asarray(stack), rois, names, um)

    def done(feat) -> None:
        w._busy(False)
        w.progress.reset("Ready.")
        st["feat"] = dict(live=live, areas=areas, feat=feat)
    w._start(FuncJob(work), done, "Looking closer at the cells ...")


def advance(w, mem: SL.Memory, st: dict) -> tuple:
    """The next step of this movie that needs no answer; call only when the window
    is idle. ('busy', what is being done) - a job was started; ('stuck', why);
    ('outline', '') - 'Which outline fits best?' is due (a kind's first movie);
    ('ready', '') - the cells are found, outlined and counted."""
    comp = mem.comp
    if w.background is None:
        if not w._bg_cands or w._bg_cands_t != w._bg_frame_t():
            if st["bg_asked"]:
                return "stuck", "No background place found."
            st["bg_asked"] = True
            w._pick_background()
            return "busy", "Looking for the background ..."
        st["bg_i"] = 0
        w._accept_background(0)
        if w.background is None:
            return "stuck", "No background place found."
    if not w._live(comp):
        if comp in st["tried"]:
            return "stuck", "No cells found here."
        st["tried"].add(comp)
        st["outlined"], st["feat"] = False, None
        select_comp(w, comp)
        w._auto_select()
        return "busy", "Finding the cells ..."
    if not st["outlined"]:
        if mem.outline_steps is None:
            return "outline", ""
        apply_outline(w, comp, int(mem.outline_steps))
        st["outlined"], st["feat"], st["outline_used"] = True, None, int(mem.outline_steps)
    if not _same_cells(st["feat"], w, comp):
        st["feat"] = None
        start_numbers(w, comp, st)
        return "busy", "Looking closer at the cells ..."
    return "ready", ""


# ==========================================================================
#  Colours and words
# ==========================================================================
def wavelength_colour(nm: Optional[float]) -> str:
    """The colour of light of this wavelength (nm), for a dot beside a channel's
    name: 442 blue, 522 green, 610 orange-red, 680 red. Below 400 / above 700: the
    violet / red end. '' when the wavelength is not known."""
    try:
        w = float(nm)
    except (TypeError, ValueError):
        return ""
    if not np.isfinite(w) or w <= 0:
        return ""
    w = min(max(w, 400.0), 700.0)
    if w < 440:
        r, g, b = (440 - w) / 60.0 * 0.8, 0.0, 1.0
    elif w < 490:
        r, g, b = 0.0, (w - 440) / 50.0, 1.0
    elif w < 510:
        r, g, b = 0.0, 1.0, (510 - w) / 20.0
    elif w < 580:
        r, g, b = (w - 510) / 70.0, 1.0, 0.0
    elif w < 645:
        r, g, b = 1.0, (645 - w) / 65.0, 0.0
    else:
        r, g, b = 1.0, 0.0, 0.0
    return "#%02X%02X%02X" % tuple(int(round(255 * (0.25 + 0.75 * v))) if v > 0 else 0x30
                                   for v in (r, g, b))


def screen_box(widget) -> tuple:
    """(width, height) of the screen this window is on, without the task bar."""
    try:
        scr = widget.screen() if widget is not None else None
        box = (scr or QApplication.primaryScreen()).availableGeometry()
        return int(box.width()), int(box.height())
    except Exception:                                              # noqa: BLE001
        return 1366, 728


def window_size(widget) -> tuple:
    """As big as the screen allows (the whole picture wants room), never smaller than
    Quick mode's window, never bigger than 1280 x 880."""
    sw, sh = screen_box(widget)
    return int(min(max(sw - 80, 1060), 1280)), int(min(max(sh - 70, 620), 880))


def cell_type_from(name: str, mem: Optional[SL.Memory]) -> tuple:
    """(cell type, where it comes from) for the card: read from the file name, else
    as the last movie of this kind, else Unknown."""
    cl = CL.match(name or "")
    if cl is not None:
        return cl.name, "read from the file name"
    if mem is not None and mem.cell_type:
        return mem.cell_type, "as the last movie of this kind"
    return UNKNOWN, "not in the file name - pick it"


def methods_text(mem: SL.Memory, n: int, asked: int, spots: int, learned: Optional[dict],
                 changed: int, kept: int, score: tuple) -> str:
    """The sentences for the Methods of a movie done with smart detect."""
    comp = SL.COMP_WORDS.get(mem.comp, mem.comp)
    rest = n - asked
    if learned:
        rule = (f"by a logistic regression (ridge penalty {learned.get('l2', SL.L2):g}; kept at "
                f"p >= 0.5; asked when {SL.SURE_LO:g} < p < {SL.SURE_HI:g}) on each ROI's "
                f"log area, circularity, a flag for the outer {SL.EDGE_UM:g} um of the image and, "
                f"per channel, log(1 + signal-to-noise) and the signal-to-noise relative to "
                f"the movie's {SL.REL_PCT:g}th percentile, fitted to the analyst's decisions "
                f"on {learned['n']} ROIs of earlier movies with the same channels and objective")
    else:
        rule = "kept, as no rule had been learned yet"
    text = (f"ROIs ({comp}, on {mem.channel}) were outlined by AUTO-DETECT and selected with "
            f"PeterPiper's smart detect ({__version__}): of {n} outlined, {asked} were shown "
            f"to the analyst one by one" + (f" ({spots} of them spot checks drawn at random "
                                            f"among those the rule was sure about)" if spots
                                            else "")
            + f" and the other {rest} were {rule}. All decisions were then shown on the whole "
            f"image and confirmed by the analyst, who changed {changed}; {kept} ROIs were "
            f"kept and {n - kept} left out (left-out ROIs stay in the file, unticked).")
    if score[1] >= SCORE_FROM:
        text += (f" Before this movie the rule's guesses, recorded before each answer, matched "
                 f"the analyst's answer for {score[0]} of the last {score[1]} ROIs asked.")
    return text


# ==========================================================================
#  The whole picture
# ==========================================================================
class Review(QWidget):
    """The frame the cells were found on, with every cell: kept (yellow) or left
    out (grey, dashed), and the background square (green). A click on a cell flips
    it; a click on the square asks for the next proposed background place."""
    flipped = Signal(int)
    background = Signal()

    def __init__(self, plane: np.ndarray, max_w: int, max_h: int, parent=None) -> None:
        super().__init__(parent)
        a = np.asarray(plane)
        self.H, self.W = int(a.shape[0]), int(a.shape[1])
        stats = plane_stats(a)
        lo, hi = crop_levels(stats, a, None, pct=AREA_PCT)
        self.img, self.px = to_grey(a, lo, hi, AREA_GAMMA)
        self.scale = min(max_w / max(self.W, 1), max_h / max(self.H, 1))
        self.setFixedSize(max(40, int(round(self.W * self.scale))),
                          max(40, int(round(self.H * self.scale))))
        self.setCursor(Qt.PointingHandCursor)
        self.cells: List[tuple] = []             # (cell number, roi, kept, paths)
        self.bg = None
        self.bg_paths: list = []
        tip(self, "Yellow: kept. Grey, dashed: left out. Click a cell to change it. The green "
                  "square is the background - click it for another place.", "The whole picture")

    def set_cells(self, cells: Sequence[tuple], bg=None) -> None:
        """cells: (cell number, roi, kept)."""
        self.cells = [(int(k), r, bool(on), roi_paths(r, 0, 0)) for k, r, on in cells]
        self.bg = bg
        self.bg_paths = roi_paths(bg, 0, 0) if bg is not None else []
        self.update()

    def n_kept(self) -> int:
        return sum(1 for _k, _r, on, _p in self.cells if on)

    def cell_at(self, x: float, y: float) -> Optional[int]:
        """The cell under image point (x, y): the smallest outline that holds it,
        else the nearest centre within 1.5 radii (small cells are easy to miss)."""
        xi, yi = int(round(x)), int(round(y))
        best, best_a = None, None
        for k, r, _on, _p in self.cells:
            y0, x0, y1, x1 = r.bbox
            if y0 <= yi < y1 and x0 <= xi < x1 and r.mask[yi - y0, xi - x0] \
                    and (best_a is None or r.area < best_a):
                best, best_a = k, r.area
        if best is not None:
            return best
        near, near_d = None, None
        for k, r, _on, _p in self.cells:
            cy, cx = r.centroid
            d = float(np.hypot(cy - y, cx - x))
            rad = float(np.sqrt(max(float(r.area), 1.0) / np.pi))
            if d <= max(1.5 * rad, 6.0 / max(self.scale, 1e-6)) and (near_d is None or d < near_d):
                near, near_d = k, d
        return near

    def click(self, x: float, y: float) -> str:
        """A click at image point (x, y): 'cell', 'background' or ''."""
        k = self.cell_at(x, y)
        if k is not None:
            self.flipped.emit(int(k))
            return "cell"
        if self.bg is not None:
            y0, x0, y1, x1 = self.bg.bbox
            if y0 <= y < y1 and x0 <= x < x1:
                self.background.emit()
                return "background"
        return ""

    def mousePressEvent(self, e) -> None:                              # noqa: N802
        if e.button() == Qt.LeftButton:
            p = e.position()
            self.click(p.x() / max(self.scale, 1e-6), p.y() / max(self.scale, 1e-6))

    def paintEvent(self, _e) -> None:                                  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(0, 0, self.width(), self.height())
        p.fillRect(r, QColor("#000000"))
        p.drawImage(r, self.img)
        s = max(self.scale, 1e-6)
        p.save()
        p.scale(s, s)
        p.setPen(QPen(QColor(SQUARE), 2.0 / s))
        for path in self.bg_paths:
            p.drawPath(path)
        out = QPen(QColor(LEFT_OUT), 1.5 / s, Qt.DashLine)
        for _k, _r, on, paths in self.cells:
            if not on:
                p.setPen(out)
                for path in paths:
                    p.drawPath(path)
        p.setPen(QPen(QColor(MARK), 2.0 / s))
        for _k, _r, on, paths in self.cells:
            if on:
                for path in paths:
                    p.drawPath(path)
        p.restore()
        p.end()


# ==========================================================================
#  The card
# ==========================================================================
class AboutCard(QFrame):
    """'What was this movie?': the cell type and what each channel was outlined
    for. changed: something was picked."""
    changed = Signal()

    def __init__(self, cell_type: str, source: str, channels: Sequence[str],
                 uses: Dict[str, str], emission: Sequence[Optional[float]] = ()) -> None:
        super().__init__()
        t = TH.current()
        self.setObjectName("smartCard")
        self.setStyleSheet(f"QFrame#smartCard{{background:{t.surface};border:1px solid "
                           f"{t.border};border-radius:10px;}} "
                           f"QFrame#smartCard QLabel{{border:none;background:transparent;"
                           f"font-size:12pt;}}")
        self.channels = [str(c) for c in channels]
        self.before = {c: str(uses.get(c) or "") for c in self.channels}
        g = QGridLayout(self)
        g.setContentsMargins(22, 16, 22, 16)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)
        g.addWidget(QLabel("Cell type"), 0, 1)
        self.cmb_type = QComboBox()
        names = CL.names()
        self.cmb_type.addItems(names + [UNKNOWN, OTHER])
        if cell_type and self.cmb_type.findText(cell_type) < 0:      # a name typed earlier
            self.cmb_type.insertItem(0, cell_type)
        self.cmb_type.setCurrentIndex(max(0, self.cmb_type.findText(cell_type or UNKNOWN)))
        self.cmb_type.setMinimumWidth(230)
        self.cmb_type.setMaxVisibleItems(14)
        tip(self.cmb_type, "The cells of this movie. It is kept with the run, and Compare "
                           "groups and colours by it. 'Other…' lets you type a name.",
            "Cell type")
        self.cmb_type.currentIndexChanged.connect(self._type_picked)
        g.addWidget(self.cmb_type, 0, 2)
        self.lbl_source = QLabel(source)
        self.lbl_source.setStyleSheet(f"QLabel{{color:{t.muted};font-size:10pt;}}")
        g.addWidget(self.lbl_source, 0, 3)
        self.rows: List[dict] = []
        for i, name in enumerate(self.channels):
            nm = emission[i] if i < len(emission) else None
            col = wavelength_colour(nm) or W.channel_colour(name, i)
            dot = QLabel("●")
            dot.setStyleSheet(f"QLabel{{color:{col};font-size:16pt;}}")
            lbl = QLabel(name)
            lbl_nm = QLabel(f"{float(nm):.0f} nm" if nm else "")
            cmb = QComboBox()
            for key, text in USES:
                cmb.addItem(text, key)
            cmb.setCurrentIndex(max(0, cmb.findData(self.before[name])))
            cmb.setMinimumWidth(230)
            tip(cmb, f"What {name} was outlined for in this movie: the nucleus, the whole cell, "
                     f"or nothing (every channel is still measured in every cell). Changing "
                     f"it is for the NEXT movies of this kind.", name)
            cmb.currentIndexChanged.connect(self._use_picked)
            g.addWidget(dot, i + 1, 0)
            g.addWidget(lbl, i + 1, 1)
            g.addWidget(cmb, i + 1, 2)
            g.addWidget(lbl_nm, i + 1, 3)
            self.rows.append(dict(name=name, dot=dot, lbl=lbl, nm=lbl_nm, cmb=cmb, colour=col))
        self.lbl_note = QLabel("")
        self.lbl_note.setWordWrap(True)
        self.lbl_note.setStyleSheet(f"QLabel{{color:{t.muted};font-size:10pt;}}")
        g.addWidget(self.lbl_note, len(self.channels) + 1, 0, 1, 4)
        self._shade()

    def _type_picked(self, *_a) -> None:
        other = self.cmb_type.currentText() == OTHER
        self.cmb_type.setEditable(other)
        if other:
            self.cmb_type.setEditText("")
            self.cmb_type.lineEdit().setPlaceholderText("Type the cell type")
            self.cmb_type.setFocus()
        self.lbl_source.setText("typed by you" if other else "picked by you")
        self.changed.emit()

    def _use_picked(self, *_a) -> None:
        sender = self.sender()
        key = sender.currentData() if sender is not None else ""
        if key:                                  # one channel per compartment
            for r in self.rows:
                if r["cmb"] is not sender and r["cmb"].currentData() == key:
                    r["cmb"].blockSignals(True)
                    r["cmb"].setCurrentIndex(r["cmb"].findData(""))
                    r["cmb"].blockSignals(False)
        self._shade()
        self.changed.emit()

    def _shade(self) -> None:
        """A channel not outlined on is grey; one that is, in the text colour."""
        t = TH.current()
        for r in self.rows:
            used = bool(r["cmb"].currentData())
            col = t.text if used else t.muted
            r["lbl"].setStyleSheet(f"QLabel{{color:{col};font-size:12pt;"
                                   f"font-weight:{700 if used else 400};}}")
            r["nm"].setStyleSheet(f"QLabel{{color:{t.muted};font-size:10pt;}}")
            r["dot"].setStyleSheet(f"QLabel{{color:{r['colour'] if used else t.muted};"
                                   f"font-size:16pt;}}")
        if not self.valid():
            self.lbl_note.setText("At least one channel has to be outlined.")
        elif self.uses() != self.before:
            self.lbl_note.setText(f"From the next movie on: "
                                  f"{SL.plan_text(SL.plan_from_uses(self.uses(), self.channels))}"
                                  f". This movie stays as it was done.")
        else:
            self.lbl_note.setText("")

    def uses(self) -> Dict[str, str]:
        return {r["name"]: str(r["cmb"].currentData() or "") for r in self.rows}

    def valid(self) -> bool:
        return any(self.uses().values())

    def cell_type(self) -> str:
        text = self.cmb_type.currentText().strip()
        return "" if text in ("", UNKNOWN, OTHER) else text


# ==========================================================================
#  The window
# ==========================================================================
class SmartPick(QuickPick):
    def __init__(self, win, mem: Optional[SL.Memory], info: Optional[dict] = None,
                 parent=None, state: Optional[dict] = None, where: str = "") -> None:
        self.mem = mem if (mem is not None and mem.plan) else None
        self.info = dict(info or {})
        self.info.setdefault("name", str(getattr(win.exp, "nd2_path", "") or "movie"))
        self.info.setdefault("key", self.info["name"])
        self.st = state if state is not None else new_state()
        self.where = str(where or "")
        self.what: Optional[List[str]] = None    # a new kind: what to outline ...
        self.chans: List[int] = []               # ... and on which channel each
        self.choice: Optional[dict] = None       # smartlearn.choose() for this movie
        self.live0: List[int] = []               # the cells the numbers belong to
        self.feat: Optional[dict] = None
        self.ask: List[int] = []                 # cells asked one by one (cell numbers)
        self.ask_i = 0
        self.answers: Dict[int, bool] = {}       # cell number -> kept (asked one by one)
        self._logged: List[bool] = []            # per answer: was a guess of the rule logged
        self.review_done = False
        self.card_done = False
        self.finished = False
        self.changed = 0                         # changed on the whole picture
        self.about: Optional[dict] = None
        self.next_plan: Optional[list] = None    # the card: another plan from the next movie on
        self.review: Optional[Review] = None
        self.card: Optional[AboutCard] = None
        self.lbl_count: Optional[QLabel] = None
        self._score0 = self.mem.score() if self.mem is not None else (0, 0)
        self._learned: Optional[dict] = None
        if self.mem is not None:
            apply_plan(win, self.mem.plan)
        super().__init__(win, parent)
        self.setWindowTitle("Smart detect")
        self.channel_done = True
        if self.mem is not None:
            self._use_plan()
        self.setFixedSize(*window_size(parent if parent is not None else win))

    def _build(self) -> None:
        super()._build()
        self.lbl_where = QLabel(self.where)
        self.lbl_where.setAlignment(Qt.AlignCenter)
        self.lbl_where.setStyleSheet(f"QLabel{{color:{TH.current().muted};font-size:10pt;}}")
        self.lbl_where.setVisible(bool(self.where))
        tip(self.lbl_where, "The movie these questions are about. PeterPiper prepares the next "
                            "one meanwhile.", "This movie")
        self.layout().insertWidget(0, self.lbl_where)
        tip(self.btn_stop, "Stop the smart detect here. What you did in this movie is kept as "
                           "an unfinished analysis of it (open the movie to go on by hand); "
                           "the movies after it are not touched.", "Stop here")

    def _use_plan(self) -> None:
        self.comps = [p["comp"] for p in self.mem.plan]
        self.comp = self.comps[0]

    # ----------------------------------------------------------------- flags
    def _flags(self) -> dict:
        f = super()._flags()
        f.update(q=self.kind, st=copy_state(self.st), mem=self.mem, what=self.what,
                 chans=list(self.chans), choice=self.choice, live0=list(self.live0),
                 feat=self.feat, ask=list(self.ask), ask_i=self.ask_i,
                 answers=dict(self.answers), review_done=self.review_done,
                 card_done=self.card_done, comps=list(self.comps), comp=self.comp,
                 learned=self._learned)
        return f

    def _restore(self, f: dict) -> None:
        super()._restore(f)
        keep_feat = self.st.get("feat")
        self.st.clear()
        self.st.update(copy_state(f["st"]))
        if self.st.get("feat") is None:          # (worked out since: still good if the
            self.st["feat"] = keep_feat          #  cells are the same - advance() checks)
        self.mem, self.what, self.chans = f["mem"], f["what"], list(f["chans"])
        self.choice, self.live0, self.feat = f["choice"], list(f["live0"]), f["feat"]
        self.ask, self.ask_i, self.answers = list(f["ask"]), f["ask_i"], dict(f["answers"])
        self.review_done, self.card_done = f["review_done"], f["card_done"]
        self.comps, self.comp, self._learned = list(f["comps"]), f["comp"], f["learned"]

    def back(self) -> None:
        if self._closing or self._eating or not self._idle() or not self.asked:
            return
        if self.kind == "fix" and self.fix is not None:
            super().back()
            return
        if self.asked[-1]["flags"].get("q") == "keep" and self.mem is not None \
                and self._logged and self._logged.pop():
            self.mem.take_back_answer()          # asked again: not counted twice
        super().back()

    def done(self, r: int) -> None:
        if self.mem is not None:
            try:
                SL.save(self.mem)                # the answers so far, and the score
            except OSError:
                pass
        super().done(r)

    # ------------------------------------------------------------ the count
    def _count(self, frac: Optional[float] = None) -> None:
        k = self.kind
        if k == "what":
            self.lbl_n.setText("A new kind of movie")
            self._set_bar(P_CHANNEL)
        elif k == "keep":
            n = max(1, len(self.ask))
            self.lbl_n.setText(f"Cell {self.ask_i + 1} of {n}")
            self._set_bar(P_KEEP + (P_REVIEW - P_KEEP) * self.ask_i / n)
        elif k == "review":
            self.lbl_n.setText("The whole picture")
            self._set_bar(P_REVIEW)
        elif k == "card":
            self.lbl_n.setText("About the movie")
            self._set_bar(P_CARD)
        else:
            super()._count(frac)

    # ------------------------------------------------------------------ flow
    def _next(self) -> None:                                          # noqa: C901
        w = self.w
        if self._closing:
            return
        if not self._idle():
            if self.review_done and not self.card_done:      # the card: while they are followed
                if self.kind != "card":
                    self._ask_card()
                return
            self._show_busy(self._busy_text, self._busy_frac)
            return
        self._hold_box()
        # ---- a new kind: what is outlined, and on which picture
        if self.mem is None:
            if self.what is None:
                self._ask_what()
                return
            if len(self.chans) < len(self.what):
                if self._ask_picture(self.what[len(self.chans)]):
                    return
                self.chans.append(0)             # (one channel: nothing to choose)
                if len(self.chans) < len(self.what):
                    self._next()
                    return
            self._set_plan()
        mem = self.mem
        if not mem.asked_earlier:
            self._offer_earlier()
        # ---- the steps that need no answer
        state, text = advance(w, mem, self.st)
        if state == "busy":
            self._show_busy(text, {"Looking for the background ...": P_CHANNEL + 0.04,
                                   "Finding the cells ...": P_FIND}.get(text, P_OUTLINE))
            return
        if state == "stuck":
            self._show_stuck(text)
            return
        if state == "outline":
            self._ask_outline()
            return
        comp = self.comp
        # ---- the guess, then the cells asked one by one
        if self.choice is None:
            self._guess()
        if self.ask_i < len(self.ask):
            k = self.ask[self.ask_i]
            if k < len(w.cells) and comp in w.cells[k]:
                self._ask_keep(k)
                return
            self.ask_i += 1
            self._next()
            return
        for c in self.comps[1:]:                 # the other compartment: as AUTO-DETECT
            if not w._live(c) and c not in self.st["tried"]:
                self.st["tried"].add(c)
                select_comp(w, c)
                w._auto_select()
                self._show_busy("Finding the cells ...", P_KEEP)
                return
        # ---- the whole picture
        if not self.review_done:
            self._ask_review()
            return
        # ---- following the cells; the card meanwhile; the cells the checks flagged
        if w.track is None:
            if self.track_runs >= 2:
                self._show_stuck("The cells could not be followed.")
                return
            self.track_runs += 1
            self.follow_list, self.follow_i = None, 0
            w._show_page(2)
            w._track()
            if not w._busy_now():
                self._show_stuck("The cells could not be followed.")
                return
            self._busy_text, self._busy_frac = "Following the cells ...", P_TRACK
            if self.card_done:
                self._show_busy(self._busy_text, P_TRACK)
            else:
                self._ask_card()
            return
        if not self.card_done:
            if self.kind != "card":
                self._ask_card()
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
        self._finish()

    # --------------------------------------------------- a new kind of movie
    def _ask_what(self) -> None:
        self._clear()
        self.busy_bar = None
        self._head("what", "What should be outlined?",
                   "Asked once for this kind of movie.")
        col = QWidget()
        cl = QVBoxLayout(col)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(14)
        cl.addStretch(1)
        tips = ("One outline per nucleus.", "One outline per whole cell.",
                "The nucleus and the whole cell of every cell - each on its own picture.")
        for i, ((label, comps), why) in enumerate(zip(WHAT, tips)):
            b = big_button(i + 1, label, why, primary=(i == 0), width=420)
            self._add(label, b, lambda c=list(comps): self._answer(lambda: self._set_what(c)))
            cl.addWidget(b, 0, Qt.AlignHCenter)
        cl.addStretch(1)
        self.stage_lay.addWidget(col)

    def _set_what(self, comps: List[str]) -> None:
        self.what, self.chans = list(comps), []

    def _ask_picture(self, comp: str) -> bool:
        """'Which picture shows the nuclei best?' - False when there is nothing to
        choose (one channel)."""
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
        self._head("channel", f"Which picture shows the {PLURAL.get(comp, comp)} best?",
                   "The same place, in each channel.")
        size = 300 if len(chans) <= 3 else 214
        for i, c in enumerate(chans):
            pic = self._crop_pic(size, stack[c], self._area, [], pct=AREA_PCT,
                                 gamma=AREA_GAMMA)
            pic.channel = names[c]
            card = Card(i + 1, names[c], [pic],
                        tip_text=f"The {PLURAL.get(comp, comp)} are found and followed on "
                                 f"{names[c]} (every channel is still measured in every cell).")
            self._add(names[c], card, lambda c=c: self._answer(lambda: self.chans.append(int(c))))
            self.stage_lay.addWidget(card)
        return True

    def _set_plan(self) -> None:
        """The answers of a new kind: its plan, its memory (the one of an earlier time
        with the same plan, if there is one) and the window's rules."""
        w = self.w
        names = [str(c) for c in w.exp.channels]
        plan = [dict(comp=c, channel=names[min(int(a), len(names) - 1)])
                for c, a in zip(self.what or ["nucleus"], self.chans or [0])]
        um, obj = float(w.exp.um_per_px), str(getattr(w.exp, "objective", "") or "")
        old = next((m for m in SL.listing(SL.movie_sig(names, um, obj)) if m.plan == plan), None)
        self.mem = old or SL.Memory(channels=names, um=um, objective=obj, plan=plan)
        self._score0 = self.mem.score()
        apply_plan(w, plan)
        self._use_plan()

    def _offer_earlier(self) -> None:
        """'Learn from your earlier analyses?' - once per kind, before anything."""
        mem = self.mem
        mem.asked_earlier = True
        self._timer.stop()
        try:
            from .smartfolder import offer_earlier
            offer_earlier(self, mem, self.w.settings)
        except Exception as exc:                                   # noqa: BLE001
            self.w.set_status(f"Smart detect: the earlier analyses could not be read ({exc}).")
        finally:
            try:
                SL.save(mem)
            except OSError:
                pass
            if not self._closing:
                self._timer.start()

    # ------------------------------------------------------------ the outline
    def _set_outline(self, steps: int) -> None:
        self.mem.outline_steps = int(steps)
        self.outline_pending = False
        apply_outline(self.w, self.comp, int(steps))
        self.st["outlined"], self.st["feat"], self.st["outline_used"] = True, None, int(steps)

    # -------------------------------------------------------------- the guess
    def _guess(self) -> None:
        """PeterPiper's guess for every cell, before anything is asked: kept or left
        out by the learned rule (all kept when nothing is learned yet); the cells it
        would leave out are unticked now, in one step."""
        w, comp, mem = self.w, self.comp, self.mem
        got = self.st["feat"]
        live, rois = cells_now(w, comp)
        self.live0, self.feat = list(live), got["feat"]
        names = [str(c) for c in w.exp.channels]
        model = mem.model()
        self._learned = model
        p = SL.predict(model, SL.matrix(self.feat, names)) if model else None
        unusual: List[int] = []
        if p is None:
            bright = w._auto_brightness(comp, rois, int(w.t0 or 0))
            pos = {k: i for i, k in enumerate(live)}
            unusual = [pos[k] for k in unsure_cells(live, rois, bright,
                                                    (w.exp.height, w.exp.width),
                                                    float(w.exp.um_per_px), n=SL.MAX_ASK)]
        key = str(self.info.get("key") or "")
        self.choice = SL.choose(p, len(live), unusual, key=key, spot=mem.spots_for(key))
        self.ask = [live[i] for i in self.choice["ask"]]
        self.ask_i, self.answers = 0, {}
        out = [live[i] for i in range(len(live)) if not self.choice["keep"][i]]
        if out:
            w._include_many(out, False, comp=comp)

    def _guess_of(self, k: int) -> tuple:
        """(the guess: kept?, p or None, a spot check?) for cell number k."""
        i = self.live0.index(k)
        p = None if self.choice["p"] is None else float(self.choice["p"][i])
        return bool(self.choice["keep"][i]), p, i in set(self.choice["spot"])

    def score_text(self) -> str:
        """'Agreed with you on 46 of the last 50 cells' ('' with too few answers)."""
        a, n = self.mem.score() if self.mem is not None else (0, 0)
        return f"Agreed with you on {a} of the last {n} cells" if n >= SCORE_FROM else ""

    def sure_text(self) -> str:
        n, others = len(self.ask), len(self.live0) - len(self.ask)
        s = "" if others == 1 else "s"
        if self.choice is not None and self.choice["learned"]:
            return f"Cell {self.ask_i + 1} of {n} asked · {others} other{s} it is sure of"
        return f"Cell {self.ask_i + 1} of {n} asked · {others} other{s} kept for now"

    # --------------------------------------------------------- keep this cell?
    def _ask_keep(self, k: int) -> None:
        w, comp = self.w, self.comp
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
        for pic in (close, wide):
            tip(pic, "The cell asked about (yellow), close up and among its neighbours "
                     "(blue).", "The cell")
            ll.addWidget(pic)
        self.stage_lay.addWidget(left)
        col = QWidget()
        cl = QVBoxLayout(col)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(12)
        cl.addStretch(1)
        b1 = big_button(1, "Keep it", "A good cell: it stays in.", primary=True)
        b2 = big_button(2, "Leave it out", "Not a good cell: it is left out of the results "
                                           "(still in the file - you can tick it back in).")
        guess, p, spot = self._guess_of(k)
        mem = self.mem

        def answer(keep: bool) -> None:
            if p is not None:                    # a guess of the learned rule: counted
                mem.note_answer(guess, keep, p, spot)
            self._logged.append(p is not None)
            self.answers[int(k)] = bool(keep)
            w._set_include(comp, k, bool(keep))
            self.ask_i += 1
        self._add("Keep it", b1, lambda: self._answer(lambda: answer(True)))
        self._add("Leave it out", b2, lambda: self._answer(lambda: answer(False)))
        cl.addWidget(b1)
        cl.addWidget(b2)
        cl.addSpacing(10)
        t = TH.current()
        self.lbl_sure = QLabel(self.sure_text())
        self.lbl_score = QLabel(self.score_text())
        for lb, why, title in (
                (self.lbl_sure, "Only the cells PeterPiper is unsure about are asked one by "
                                "one, and a few it is sure about as a check. You see every "
                                "cell on the whole picture afterwards.", "Cells asked"),
                (self.lbl_score, "Once PeterPiper has learned a rule for this kind of movie, "
                                 "its guess for every cell asked is written down before you "
                                 "answer. This counts how often that guess was your answer - "
                                 "nothing else.", "How well it guesses")):
            lb.setAlignment(Qt.AlignCenter)
            lb.setWordWrap(True)
            lb.setStyleSheet(f"QLabel{{color:{t.muted};font-size:10pt;}}")
            lb.setVisible(bool(lb.text()))
            tip(lb, why, title)
            cl.addWidget(lb)
        cl.addStretch(1)
        self.stage_lay.addWidget(col)

    # ------------------------------------------------------- the whole picture
    def _review_cells(self) -> list:
        w, comp = self.w, self.comp
        return [(k, w.cells[k][comp], k not in w.excl[comp]) for k in w._live(comp)]

    def count_text(self) -> str:
        cells = self._review_cells()
        kept = sum(1 for _k, _r, on in cells if on)
        return f"{kept} kept · {len(cells) - kept} left out · each click teaches PeterPiper"

    def _ask_review(self) -> None:
        w = self.w
        self._clear()
        self.busy_bar = None
        self._head("review", "Does this look right?",
                   self._on("Click a cell to change it"))
        side = QWidget()
        side.setFixedWidth(270)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(12)
        max_w = max(300, self.width() - 44 - 270 - 16)
        max_h = max(240, self.height() - 228)
        self.review = Review(self._plane(), max_w, max_h)
        self.review.set_cells(self._review_cells(), w.background)
        self.review.flipped.connect(self._flip)
        self.review.background.connect(self._next_background)
        self.stage_lay.addWidget(self.review)
        t = TH.current()
        self.lbl_count = QLabel(self.count_text())
        self.lbl_count.setWordWrap(True)
        self.lbl_count.setAlignment(Qt.AlignCenter)
        self.lbl_count.setStyleSheet(f"QLabel{{color:{t.text};font-size:12pt;}}")
        tip(self.lbl_count, "Kept cells are in the results. Left-out cells stay in the file, "
                            "unticked. 'Looks right' is what PeterPiper learns from: every "
                            "cell of this movie, as you leave it here.", "This movie's cells")
        b = big_button(1, "Looks right", "Every cell is as you want it: go on. The cells are "
                                         "followed through the movie next.", primary=True,
                       width=230)
        self._add("Looks right", b, lambda: self._answer(self._looks_right))
        key = QLabel("<span style='color:%s'>▬</span> kept &nbsp; "
                     "<span style='color:%s'>┅</span> left out &nbsp; "
                     "<span style='color:%s'>▬</span> background" % (MARK, LEFT_OUT, SQUARE))
        key.setAlignment(Qt.AlignCenter)
        key.setStyleSheet(f"QLabel{{color:{t.muted};font-size:10pt;}}")
        sl.addStretch(1)
        sl.addWidget(self.lbl_count)
        sl.addWidget(b, 0, Qt.AlignHCenter)
        sl.addWidget(key)
        sl.addStretch(1)
        self.stage_lay.addWidget(side)

    def _flip(self, k: int) -> None:
        """A click on a cell of the whole picture: kept <-> left out (the list's own
        tick; Back takes it back with the rest)."""
        w, comp = self.w, self.comp
        if self._closing or self._eating or self.kind != "review":
            return
        w._set_include(comp, int(k), int(k) in w.excl[comp])
        if self.review is not None:
            self.review.set_cells(self._review_cells(), w.background)
        if self.lbl_count is not None:
            self.lbl_count.setText(self.count_text())

    def _next_background(self) -> None:
        """A click on the green square: the next proposed background place."""
        w = self.w
        if self._closing or self._eating or self.kind != "review" or len(w._bg_cands) < 2:
            return
        self.st["bg_i"] = (int(self.st.get("bg_i", 0)) + 1) % len(w._bg_cands)
        w._accept_background(self.st["bg_i"])
        if self.review is not None:
            self.review.set_cells(self._review_cells(), w.background)

    def _looks_right(self) -> None:
        """'Looks right': every cell of the movie with your final answer goes into the
        memory; a left-out cell's other compartment is left out with it."""
        w, comp, mem = self.w, self.comp, self.mem
        kept = [int(k not in w.excl[comp]) for k in self.live0]
        asked = [int(k in self.answers) for k in self.live0]
        was = [self.answers.get(k, bool(self.choice["keep"][i]))
               for i, k in enumerate(self.live0)]
        self.changed = sum(1 for a, b in zip(was, kept) if bool(a) != bool(b))
        mem.add_movie(str(self.info.get("key") or ""), str(self.info.get("name") or ""),
                      self.feat, kept, asked)
        for c in self.comps[1:]:
            live = set(w._live(c))
            out = [k for k in w.excl[comp] if k in live and k not in w.excl[c]]
            back = [k for k in w.excl[c] if k in live and k not in w.excl[comp]
                    and comp in w.cells[k]]
            if out:
                w._include_many(out, False, comp=c)
            if back:
                w._include_many(back, True, comp=c)
        self.review_done = True
        try:
            SL.save(mem)
        except OSError:
            pass

    # ---------------------------------------------------------------- the card
    def _ask_card(self) -> None:
        w, mem = self.w, self.mem
        self._clear()
        self.busy_bar = None
        self._head("card", "What was this movie?",
                   "Filled in for you - change what is not right.")
        self.btn_back.setEnabled(False)
        name = str(self.info.get("name") or "")
        ctype, source = cell_type_from(name, mem)
        em = self.info.get("emission")
        if em is None:
            em = getattr(w.src, "emission_nm", None) or []
        self.card = AboutCard(ctype, source, list(w.exp.channels), mem.uses(), list(em))
        col = QWidget()
        cl = QVBoxLayout(col)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(14)
        cl.addStretch(1)
        cl.addWidget(self.card, 0, Qt.AlignHCenter)
        b = big_button(1, "That's right", "Kept with this movie's results: the cell type and "
                                          "what each channel was outlined for.", primary=True,
                       width=320)
        self._card_btn = b
        self.card.changed.connect(lambda: b.setEnabled(self.card.valid()))
        self._add("That's right", b, self._card_answered)
        cl.addWidget(b, 0, Qt.AlignHCenter)
        cl.addStretch(1)
        self.stage_lay.addWidget(col)

    def _clicked(self, fn) -> None:
        if self.kind == "card" and self.card is not None and not self.card.valid():
            return
        super()._clicked(fn)

    def _card_answered(self) -> None:
        card, mem = self.card, self.mem
        if card is None or not card.valid():
            return
        uses = card.uses()
        self.about = dict(cell_type=card.cell_type(), uses=mem.uses(),
                          channels=list(self.w.exp.channels))
        mem.cell_type = self.about["cell_type"]
        if uses != mem.uses():                   # another way, from the next movie on
            self.next_plan = SL.plan_from_uses(uses, list(self.w.exp.channels), lead=mem.comp)
        self.card_done = True
        self.card = None
        self._next()

    # ----------------------------------------------------------------- the end
    def _finish(self) -> None:
        """The movie is done: what the run records about it (window._smart; the
        Methods sentence with it), the memory saved."""
        w, comp, mem = self.w, self.comp, self.mem
        live = w._live(comp)
        kept = len([k for k in live if k not in w.excl[comp]])
        spots = len([k for k in self.answers
                     if k in self.live0 and self._guess_of(k)[2]])
        w._smart = dict(
            kind=mem.id, plan=list(mem.plan), cell_type=(self.about or {}).get("cell_type", ""),
            uses=(self.about or {}).get("uses") or mem.uses(), n=len(self.live0),
            asked=len(self.answers), spots=spots, changed=int(self.changed), kept=kept,
            learned=(dict(n=self._learned["n"], l2=self._learned["l2"])
                     if self._learned else None),
            methods=methods_text(mem, len(self.live0), len(self.answers), spots, self._learned,
                                 int(self.changed), kept, self._score0))
        w._mark_dirty()
        self.finished = True
        self.accept()
