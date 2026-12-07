"""
PeterPiper graph panel (4.2): plain dropdowns in four aligned rows, the plot, and a
short line of buttons - used by Compare (several movies) and by the analysis
window's Graphs & export page (one movie).

    Plot              [compartment ▾] [channel ▾] (/ [channel ▾]) [measure ▾] [time ▾ + T]
    Against           [Time ▾ or another measure, the same pieces]  (+ X in bins)
    One line per      [movie ▾ | experiment | cell line | all pooled]   (hidden: one movie)
    (Split by         [a measure, in bins or as colour]  - optional, from 'Graphs ▾' or
                       '+ split by a measure'; hidden by default)
    Only cells where  rows of dropdowns (4.1 CondRow; 'included cells' is the default
                      rule) + '+ Add a rule'
    [ the plot: wheel zooms, drag pans; or a plain centred message ]
    40 cells from 2 movies      (a note / the hover read-out)
          [Reset zoom] [Save picture] [Export table] [Options ▾] [Graphs ▾] [?]
                                    (4.3: a second line when narrow - never cut)

Only valid choices: the compartment / channel lists hold what EVERY movie given to
set_runs has (graphbuilder.common_options); a choice that stops being valid switches
to a valid one and says so (graphbuilder.fit_spec). Nothing to draw -> a centred
plain message ('Tick at least one movie on the left', 'Loading 3 movies…', the
engine's reason), never empty axes. 'Graphs ▾' holds the typed sentence ('Type it as
a sentence…'), 'Recent graphs ▸', 'Save this graph…', 'Saved graphs ▸' and the
optional split by a measure; 'Options ▾' error bars, per-cell lines, log axes,
correlation, trajectories and the drift add-on.

    GraphBuilder(parent, multi_run=False)
        .set_runs([RunData, ...], keep_spec=True)   what to plot (incremental: call again
                                                    as more movies finish loading)
        .set_loading(n)                      n movies still loading (0 = none)
        .set_line_options(opts)              ['movie', 'experiment', 'cell line',
                                             'all pooled'] -> GraphSpec.split run / group /
                                             condition / pool; [] hides the row. 4.5:
                                             'sub-experiment' (Compare offers it only when
                                             one exists) = split group + GraphSpec.sub
        .set_spec(GraphSpec) / .spec()       the graph (the rows and the sentence follow)
        .set_sentence(text) / .sentence()
        .set_run_colours({name: colour})     Compare: colours of runs / conditions / groups
        .set_drift_window(a, b)              the drift add-on's frames (Settings.drift_*)
        .export_image(path) / .export_table(path)   .png / .svg ; .csv / .xlsx
        .add_condition(Filter=None)          '+ Add a rule'
        .save_graph(name=None) / .open_recipe(recipe) / .reset_zoom()
        .cond_rows                           the rule rows (CondRow), in order
        cell_clicked(run key, cell k)        a point / trace was clicked
        spec_changed(GraphSpec)

Every control has a hover explanation (tips.py; pictures in assets/tips/graphs_*.png).
Any change of the graph refits the plot (auto range); 'Reset zoom' does it by hand.
"""
from __future__ import annotations

import html
import math
import re
import time
from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import (QBuffer, QByteArray, QIODevice, QPoint, QRect, QSize,
                            QStringListModel, Qt, QTimer, Signal)
from PySide6.QtGui import QFont, QFontMetrics, QValidator
from PySide6.QtWidgets import (QComboBox, QCompleter, QDialog, QDoubleSpinBox, QFrame,
                               QHBoxLayout, QInputDialog, QLabel, QLayout, QLineEdit, QMenu,
                               QScrollArea, QSizePolicy, QSpinBox, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

from .. import graphbuilder as G
from .. import graphparse as P
from .tips import help_button, tip

MEASURE_SHORT = {"mean": "mean", "total": "summed", "ff0": "F/F0", "rr0": "R/R0",
                 "ratio": "ratio", "xbg": "× bg", "raw": "raw", "area": "area"}
TIME_SHORT = {"trace": "trace", "at": "at", "end": "at end", "mean": "mean of", "max": "max of",
              "min": "min of", "auc": "AUC of", "slope": "slope of"}
UNIT_SHORT = {"tp": "timepoints", "min": "min", "frame": "frame #"}
NO_T = -100000.0             # spin box minimum: 'start' / 'end' (= not set)
PX = 1.0
LABEL_GAP = 6                # between the label column and the dropdowns
ROW_TEXT = {"Y": "Plot", "X": "Against", "Z": "Split by", "C": "and"}
LABELS = ("Plot", "Against", "One line per", "Split by", "Only cells where", "and")
# 'One line per' (4.2) -> GraphSpec.split. 4.5: 'sub-experiment' is split 'group' with
# GraphSpec.sub = True; SUB_KEY is only its key in the dropdown (line_key / with_line)
SUB_LINE, SUB_KEY = "sub-experiment", "subgroup"
LINE_SPLIT = {"movie": "run", SUB_LINE: SUB_KEY, "experiment": "group",
              "cell line": "condition", "all pooled": "pool"}
LINE_TIPS = {"movie": "Each movie its own line (mean ± error) and colour.",
             SUB_LINE: "The movies of one sub-experiment together: one line per "
                       "sub-experiment. A movie that sits directly in an experiment counts "
                       "for that experiment's own line.",
             "experiment": "The movies of one experiment (your folder of one day's movies) "
                           "together: one line per experiment.",
             "cell line": "The movies of one cell line together: one line per cell line.",
             "all pooled": "Every movie's cells together: one line."}
DEFAULT_LINES = ("movie", "experiment", "cell line", "all pooled")
# 4.5: typed 'per sub-group' / 'per sub-experiment' (the sentence's words for it)
_SUB_TYPED = re.compile(r"\b(per|by)\s+sub[- ]?(?:groups?|experiments?)\b", re.I)
VALUE_PX = 220               # the widest a rule's value dropdown gets (longer: elided)
HINT = "Hover a point for its cell and values; click it to show the cell."


def line_key(spec: G.GraphSpec) -> str:
    """4.5: this graph's choice in the 'One line per' dropdown (a GraphSpec.split, or
    SUB_KEY for one line per sub-experiment)."""
    return SUB_KEY if spec.split == "group" and spec.sub else spec.split


def with_line(spec: G.GraphSpec, key: str) -> G.GraphSpec:
    """spec with this 'One line per' choice."""
    if key == SUB_KEY:
        return replace(spec, split="group", sub=True)
    return replace(spec, split=key, sub=False)


def spec_sentence(spec: G.GraphSpec) -> str:
    """graphparse.sentence(spec); 4.5: one line per sub-experiment reads 'per
    sub-group' (typed back, it gives the same graph: GraphBuilder._parse_now)."""
    t = P.sentence(spec)
    if spec.split == "group" and spec.sub:
        t = t.replace(", per group", ", per sub-group", 1)
    return t


def _combo(items, tips=None, tiptext="") -> QComboBox:
    c = QComboBox()
    for key, text in items:
        c.addItem(text, key)
        if tips and key in tips:
            c.setItemData(c.count() - 1, tips[key], Qt.ToolTipRole)
    c.setSizeAdjustPolicy(QComboBox.AdjustToContents)
    if tiptext:
        tip(c, tiptext)
    return c


def _set(c: QComboBox, key) -> None:
    i = c.findData(key)
    if i >= 0:
        c.setCurrentIndex(i)


def _bold(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet("font-weight: bold;")
    lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return lbl


class FlowLayout(QLayout):
    """Widgets left to right, wrapping onto the next line when the width runs out
    (hidden widgets take no room); each line's widgets centred on the line. Every
    widget gets its full size hint - nothing is ever squeezed or cut. right=True:
    each line sits at the right edge (4.3: the graph panel's buttons)."""

    def __init__(self, parent=None, spacing: int = 3, right: bool = False) -> None:
        super().__init__(parent)
        self._items: list = []
        self._sp = spacing
        self._right = right
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:                                 # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i):                                             # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):                                             # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):                                   # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:                             # noqa: N802
        return True

    def heightForWidth(self, w: int) -> int:                         # noqa: N802
        return self._place(QRect(0, 0, w, 0), True)

    def setGeometry(self, r) -> None:                                # noqa: N802
        super().setGeometry(r)
        self._place(r, False)

    def _shown(self):
        return [it for it in self._items if not it.isEmpty()]

    def sizeHint(self):                                              # noqa: N802
        its = self._shown()
        w = sum(it.sizeHint().width() for it in its) + self._sp * max(0, len(its) - 1)
        return QSize(w, max((it.sizeHint().height() for it in its), default=0))

    def minimumSize(self):                                           # noqa: N802
        its = self._shown()
        return QSize(max((it.sizeHint().width() for it in its), default=0),
                     max((it.sizeHint().height() for it in its), default=0))

    def _place(self, rect, test: bool) -> int:
        lines, cur, x = [], [], 0
        for it in self._shown():
            w = it.sizeHint().width()
            if cur and x + w > rect.width():
                lines.append(cur)
                cur, x = [], 0
            cur.append(it)
            x += w + self._sp
        if cur:
            lines.append(cur)
        y = rect.y()
        for ln in lines:
            h = max(it.sizeHint().height() for it in ln)
            if not test:
                x = rect.x()
                if self._right:
                    used = sum(it.sizeHint().width() for it in ln) + self._sp * (len(ln) - 1)
                    x = rect.x() + max(0, rect.width() - used)
                for it in ln:
                    hint = it.sizeHint()
                    it.setGeometry(QRect(QPoint(x, y + (h - hint.height()) // 2), hint))
                    x += hint.width() + self._sp
            y += h + self._sp
        return max(0, y - rect.y() - self._sp)


class QuantityRow(QWidget):
    """One row: [label] [compartment] [channel] [/ channel B] [measure] [time] [t1] [t2]
    [unit] (+ extras), the dropdowns in a FlowLayout (they wrap, never get cut)."""
    changed = Signal()

    def __init__(self, role: str, parent=None, label: bool = True) -> None:
        super().__init__(parent)
        self.role = role
        self._busy = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(LABEL_GAP)
        self.lbl = _bold(ROW_TEXT[role])
        lay.addWidget(self.lbl, 0, Qt.AlignTop)
        self.lbl.setVisible(label)
        self.box = QWidget()
        self.flow = FlowLayout(self.box)
        lay.addWidget(self.box, 1)
        self.cmb_comp = _combo([])
        self.cmb_a = _combo([])
        self.lbl_over = QLabel("/")
        self.cmb_b = _combo([])
        self.cmb_m = _combo([(k, MEASURE_SHORT[k]) for k in G.MEASURES], G.MEASURE_TIPS)
        # a condition needs one number per cell: no 'trace' (4.1)
        self.cmb_t = _combo([(k, TIME_SHORT[k]) for k in G.TIMES if role != "C" or k != "trace"],
                            G.TIME_TIPS)
        self.sp1, self.sp2 = QDoubleSpinBox(), QDoubleSpinBox()
        for sp, special in ((self.sp1, "start"), (self.sp2, "end")):
            sp.setRange(NO_T, 100000)
            sp.setDecimals(1)
            sp.setSpecialValueText(special)
            sp.setKeyboardTracking(False)
            sp.setMaximumWidth(84)
            sp.valueChanged.connect(lambda _v: self._emit())
        self.lbl_to = QLabel("to")
        self.cmb_u = _combo([(k, UNIT_SHORT[k]) for k in G.UNITS],
                            {"tp": "T = timepoints from the baseline (T=0 is the baseline, as on "
                                   "the graph's time axis).",
                             "min": "Minutes from the baseline.",
                             "frame": "The movie's own frame number (1 = first frame)."})
        for w in (self.cmb_comp, self.cmb_a, self.lbl_over, self.cmb_b, self.cmb_m, self.cmb_t,
                  self.sp1, self.lbl_to, self.sp2, self.cmb_u):
            self.flow.addWidget(w)
        for c in (self.cmb_comp, self.cmb_a, self.cmb_b, self.cmb_m, self.cmb_t, self.cmb_u):
            c.currentIndexChanged.connect(lambda _i: self._update())
        self.lbl.setMinimumHeight(self.cmb_comp.sizeHint().height())
        what = {"Y": "what is plotted (up)", "X": "what it is plotted against (across) - or Time",
                "Z": "the measure the cells are split by (bins, or colour)",
                "C": "a rule (only the cells that meet it are plotted)"}[role]
        tip(self.lbl, {"Y": "What goes up the graph (the Y axis).",
                       "X": "What it is plotted against (the X axis): Time, or another "
                            "measure.",
                       "Z": "Optional: split the cells into groups (bins) by a third measure, "
                            "or colour them by it.",
                       "C": "Only the cells that meet every rule are plotted."}[role],
            title=ROW_TEXT[role])
        tip(self.cmb_comp, f"Where it is measured, for {what}. Only the compartments every "
                           "movie has are listed.", title="Compartment")
        tip(self.cmb_a, "The channel (for a ratio: channel A, the top of A/B). Only the "
                        "channels every movie has are listed.", title="Channel")
        tip(self.cmb_b, "Channel B (the bottom of the ratio A/B).", title="Channel B")
        tip(self.cmb_m, "What is measured - hover each entry for what it is.", title="Measure")
        tip(self.cmb_t, "Which time: the full trace, one time, or one number over a window "
                        "(mean / max / min / area under the curve / slope).", title="Time",
            pic="graphs_time")
        tip(self.sp1, "The time (or the window's start). T=0 is the baseline; 'start' = the "
                      "first frame.", title="From")
        tip(self.sp2, "The window's end; 'end' = the last frame.", title="To")
        tip(self.cmb_u, "The unit of the time: timepoints from the baseline, minutes, or the "
                        "movie's own frame number.", title="Unit")
        self._apply_visibility()

    def add_extra(self, w: QWidget) -> None:
        self.flow.addWidget(w)

    # ------------------------------------------------------------------ options
    def set_options(self, comps: Sequence[str], channels: Sequence[str],
                    restore: bool = True) -> None:
        """New lists; restore=False: the caller sets the quantity next (no stale entry
        of the old lists comes back)."""
        cur = self.quantity()
        self._busy = True
        first = {"X": [("time", "Time")]}.get(self.role, [])
        self.cmb_comp.clear()
        for k, t in first:
            self.cmb_comp.addItem(t, k)
        for c in comps:
            self.cmb_comp.addItem(G.COMP_ADJ.get(c, c), c)
        for cmb in (self.cmb_a, self.cmb_b):
            cmb.clear()
            for ch in channels:
                cmb.addItem(ch, ch)
        self._busy = False
        if restore:
            self.set_quantity(cur)

    def quantity(self) -> Optional[G.Quantity]:
        comp = self.cmb_comp.currentData()
        if not comp or comp == "time" or str(comp).startswith("@"):
            return None
        m = self.cmb_m.currentData() or "mean"
        need = G.MEASURES.get(m, ("", 1))[1]
        a, b = self.cmb_a.currentData() or "", self.cmb_b.currentData() or ""
        chan = "" if need == 0 else (f"{a}/{b}" if need == 2 else a)
        t = self.cmb_t.currentData() or "trace"
        v1 = None if self.sp1.value() <= NO_T else float(self.sp1.value())
        v2 = None if self.sp2.value() <= NO_T else float(self.sp2.value())
        if t == "at" and v1 is None:
            v1 = 0.0
        if t in ("trace", "end"):
            v1 = v2 = None
        if t == "at":
            v2 = None
        return G.Quantity(comp=comp, chan=chan, measure=m, time=t, t1=v1, t2=v2,
                          unit=self.cmb_u.currentData() or "tp",
                          comp2=getattr(self, "_comp2", ""))

    def set_quantity(self, q: Optional[G.Quantity]) -> None:
        self._busy = True
        try:
            if q is None:
                self.cmb_comp.setCurrentIndex(0)
                self._comp2 = ""
            else:
                if self.cmb_comp.findData(q.comp) < 0 and q.comp:
                    self.cmb_comp.addItem(G.COMP_ADJ.get(q.comp, q.comp), q.comp)
                _set(self.cmb_comp, q.comp)
                self._comp2 = q.comp2
                chs = q.channels()
                for cmb, ch in zip((self.cmb_a, self.cmb_b), chs):
                    if cmb.findData(ch) < 0:
                        cmb.addItem(ch, ch)
                    _set(cmb, ch)
                if q.measure in ("ratio", "rr0") and len(chs) < 2 and self.cmb_b.count() > 1:
                    self.cmb_b.setCurrentIndex(1 if self.cmb_a.currentIndex() == 0 else 0)
                _set(self.cmb_m, q.measure)
                _set(self.cmb_t, q.time)
                _set(self.cmb_u, q.unit)
                # 4.1: the spin boxes' limits follow the time first ('at' has no 'start',
                # a window has) - else 'start' was clipped to -99999 going at -> max
                self._apply_visibility()
                self.sp1.setValue(NO_T if q.t1 is None else q.t1)
                self.sp2.setValue(NO_T if q.t2 is None else q.t2)
        finally:
            self._busy = False
        self._apply_visibility()

    def _apply_visibility(self) -> None:
        comp = self.cmb_comp.currentData()
        on = bool(comp) and comp != "time" and not str(comp).startswith("@")
        m = self.cmb_m.currentData()
        need = G.MEASURES.get(m, ("", 1))[1]
        t = self.cmb_t.currentData()
        self.cmb_m.setVisible(on)
        self.cmb_t.setVisible(on)
        self.cmb_a.setVisible(on and need >= 1)
        self.lbl_over.setVisible(on and need == 2)
        self.cmb_b.setVisible(on and need == 2)
        self.sp1.setVisible(on and t not in ("trace", "end"))
        win = on and t in G.WINDOW_TIMES
        self.lbl_to.setVisible(win)
        self.sp2.setVisible(win)
        self.cmb_u.setVisible(on and t not in ("trace", "end"))
        if t == "at":
            self.sp1.setSpecialValueText("")
            self.sp1.setMinimum(-100000 + 1)
        else:
            self.sp1.setMinimum(NO_T)
            self.sp1.setSpecialValueText("start")

    def _update(self) -> None:
        if self._busy:
            return
        if self.cmb_comp.currentData() != getattr(self, "_last_comp", None):
            self._comp2 = ""
        self._last_comp = self.cmb_comp.currentData()
        self._apply_visibility()
        self._emit()

    def _emit(self) -> None:
        if not self._busy:
            self.changed.emit()


def _parse_num(text: str) -> float:
    """'2e5', '200k', '2.5M', '1G', '2 x 10^5' -> float (ValueError when not a number)."""
    s = str(text).strip().replace(" ", "")
    if s[-1:] in ("G", "g") and len(s) > 1:
        return float(P._fnum(s[:-1])) * 1e9
    return float(P._fnum(s))


def _nice(v: float) -> float:
    """3 significant digits: a starting value people can read (2.47e5 -> 247000)."""
    return float(f"{float(v):.3g}") if np.isfinite(v) else 0.0


class NumSpin(QDoubleSpinBox):
    """A number box for any size of number: shows '200k' / '2.5M' / '1.25', takes
    what people type ('2e5', '200000', '200k'); the arrows step by a sensible amount."""

    def __init__(self) -> None:
        super().__init__()
        self.setDecimals(9)
        self.setRange(-1e15, 1e15)
        self.setKeyboardTracking(True)
        self.setMinimumWidth(84)
        self.setMaximumWidth(110)

    def textFromValue(self, v: float) -> str:                       # noqa: N802
        return G.human(v, 6)

    def valueFromText(self, text: str) -> float:                    # noqa: N802
        try:
            return _parse_num(text)
        except (ValueError, IndexError):
            return self.value()

    def validate(self, text: str, pos: int):
        try:
            _parse_num(text)
            return (QValidator.Acceptable, text, pos)
        except (ValueError, IndexError):
            if all(ch in "0123456789+-.eEkKmMgGx^ ," for ch in text):
                return (QValidator.Intermediate, text, pos)
            return (QValidator.Invalid, text, pos)

    def set_step_for(self, lo: float, hi: float) -> None:
        span = abs(hi - lo)
        if not np.isfinite(span) or span <= 0:
            span = abs(hi) if np.isfinite(hi) and hi else 1.0
        self.setSingleStep(10 ** math.floor(math.log10(span / 20.0)) if span > 0 else 1.0)


# the first dropdown of a rule row: compartments (a measured value), then these
CELL_KINDS = (("@included", "included cells"), ("@condition", "cell line"), ("@run", "movie"),
              ("@group", "experiment"))
CELL_KIND_TIPS = {"@included": "Only the cells you included (on by default). Remove this rule "
                               "(×) to also plot the excluded cells.",
                  "@condition": "The movies' cell line: keep the movies that are / are not "
                                "the one you pick.",
                  "@run": "Keep the movie you pick, or every movie but it.",
                  "@group": "Keep the movies of one experiment (or every other experiment)."}
COND_OPS = ((">", ">"), (">=", "≥"), ("<", "<"), ("<=", "≤"), ("between", "between"),
            ("outside", "not between"), ("top", "top N %"), ("bottom", "bottom N %"))
COND_OP_TIPS = {">": "Keep the cells whose value is above the number.",
                ">=": "Keep the cells whose value is at least the number.",
                "<": "Keep the cells whose value is below the number.",
                "<=": "Keep the cells whose value is at most the number.",
                "between": "Keep the cells whose value is between the two numbers (both "
                           "included).",
                "outside": "Keep the cells whose value is NOT between the two numbers.",
                "top": "Keep the N % of the cells with the highest values (of the cells still "
                       "kept by the rules above, all movies together).",
                "bottom": "Keep the N % of the cells with the lowest values (of the cells "
                          "still kept by the rules above, all movies together)."}


class CondRow(QWidget):
    """One rule, built from dropdowns in the same columns as Plot / Against:
    [what ▾][channel ▾][measure ▾][time ▾ + T][operator ▾][value] (range) keeps 12 of
    16 cells ×. The first dropdown holds the compartments (a measured value) and the
    'cells' kinds: included cells, cell line / movie / experiment is (not) ...
    The parts wrap onto a second line when the panel is narrow (FlowLayout)."""
    changed = Signal()
    remove = Signal(object)

    def __init__(self, builder: "GraphBuilder") -> None:
        super().__init__()
        self.b = builder
        self._busy = False
        self._on = True
        self._last_q: Optional[G.Quantity] = None
        self._last_kind = ""
        self._last_op = ""
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(LABEL_GAP)
        self.lbl = _bold("and")
        lay.addWidget(self.lbl, 0, Qt.AlignTop)
        # the Plot row's dropdowns (same lists, same logic) and this row's own parts, in
        # one flow
        self.q = QuantityRow("C", label=False)
        self.box, self.flow = self.q.box, self.q.flow
        lay.addWidget(self.q, 1)
        self.cmb_op = _combo(COND_OPS, COND_OP_TIPS)
        tip(self.cmb_op, "How to compare: above / below a number, between two numbers, or the "
                         "top / bottom N % of the cells. Hover each entry.", title="Compare")
        self.cmb_is = _combo([("=", "is"), ("!=", "is not")])
        tip(self.cmb_is, "Keep the movies whose value is (or is not) the one on the right.",
            title="is / is not")
        self.cmb_text = QComboBox()
        self.cmb_text.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self._text_tip = ("Pick one of the movies' values (cell lines, movie names or "
                          "experiments). Only the movies that match are plotted. Long names "
                          "are shortened here - hover for the full name.")
        tip(self.cmb_text, self._text_tip, title="Which")
        self.sp_a = NumSpin()
        self.lbl_and = QLabel("and")
        self.sp_b = NumSpin()
        tip(self.sp_a, "The number to compare with. Type it ('2e5', '200k', '200000') or use "
                       "the arrows; the plot follows at once. The cells' values right now are "
                       "shown next to it.", title="Value")
        tip(self.sp_b, "The other end of the range.", title="Up to")
        self.sp_pct = QDoubleSpinBox()
        self.sp_pct.setRange(0.1, 100.0)
        self.sp_pct.setDecimals(1)
        self.sp_pct.setSingleStep(5.0)
        self.sp_pct.setValue(10.0)
        self.sp_pct.setSuffix(" %")
        tip(self.sp_pct, "How many of the cells to keep, in percent (10 % of 60 cells = 6 "
                         "cells).", title="N %")
        self.lbl_range = QLabel("")
        self.lbl_range.setProperty("muted", True)
        tip(self.lbl_range, "The lowest and highest value of the cells that reach this rule "
                            "(included, and kept by the rules above) - a guide for the number.",
            title="The cells' values")
        self.lbl_count = QLabel("")
        self.lbl_count.setProperty("muted", True)
        tip(self.lbl_count, "How many cells this rule keeps, of the cells that reach it "
                            "(the rules act one after another, all movies together).",
            title="Cells kept")
        self.btn_x = QToolButton()
        self.btn_x.setText("×")
        self.btn_x.setAutoRaise(True)
        self.btn_x.setCursor(Qt.PointingHandCursor)
        self.btn_x.setObjectName("condRemove")
        self.btn_x.setStyleSheet("QToolButton#condRemove{padding:0px;font-weight:bold;}")
        self.btn_x.setFixedSize(24, 24)
        self.btn_x.clicked.connect(lambda: self.remove.emit(self))
        tip(self.btn_x, "Remove this rule.", title="Remove")
        for w in (self.cmb_op, self.cmb_is, self.cmb_text, self.sp_a, self.lbl_and, self.sp_b,
                  self.sp_pct, self.lbl_range, self.lbl_count, self.btn_x):
            self.flow.addWidget(w)
        tip(self.q.cmb_comp, "What the rule is about: a compartment (then a channel, a "
                             "measure and a time, as for Plot), or the cells themselves - "
                             "<b>included cells</b> only, or which <b>cell line</b> / "
                             "<b>movie</b> / <b>experiment</b> they come from.", title="Rule")
        tip(self.lbl, "Only the cells that meet every rule are plotted.", title="Rules")
        self.q.changed.connect(self._q_changed)
        self.cmb_op.currentIndexChanged.connect(lambda _i: self._op_changed())
        self.cmb_is.currentIndexChanged.connect(lambda _i: self._emit())
        self.cmb_text.currentIndexChanged.connect(lambda _i: self._text_changed())
        for sp in (self.sp_a, self.sp_b, self.sp_pct):
            sp.valueChanged.connect(lambda _v: self._emit())
        self.lbl.setMinimumHeight(self.q.cmb_comp.sizeHint().height())
        self._visibility()

    def row_height(self, w: int) -> int:
        """The row's height at width w (the parts wrap when they do not fit)."""
        inner = w - max(self.lbl.minimumWidth(), self.lbl.sizeHint().width()) - LABEL_GAP
        return max(self.lbl.minimumHeight(), self.flow.heightForWidth(max(40, inner)))

    # ------------------------------------------------------------------ options
    _KEEP = object()

    def set_options(self, comps: Sequence[str], channels: Sequence[str],
                    kinds: Sequence[str], keep=_KEEP) -> None:
        """The first dropdown: the compartments, then the 'cells' kinds offered. keep:
        the rule shown afterwards (default: the current one)."""
        if keep is CondRow._KEEP:
            keep = self.filter()
        self._busy = True
        try:
            self.q.set_options(comps, channels, restore=False)
            c = self.q.cmb_comp
            c.blockSignals(True)
            c.insertSeparator(c.count())
            for key, text in CELL_KINDS:
                if key[1:] in kinds:
                    c.addItem(text, key)
                    c.setItemData(c.count() - 1, CELL_KIND_TIPS[key], Qt.ToolTipRole)
            c.blockSignals(False)
        finally:
            self._busy = False
        self.set_filter(keep)

    def _ensure_kind(self, key: str) -> None:
        c = self.q.cmb_comp
        if c.findData(key) < 0:
            c.addItem(dict(CELL_KINDS).get(key, key), key)

    # ------------------------------------------------------------------ state
    def kind(self) -> str:
        """'included' | 'condition' | 'run' | 'group' | 'value'."""
        k = self.q.cmb_comp.currentData()
        return str(k)[1:] if str(k or "").startswith("@") else "value"

    def filter(self):
        """'included', a graphbuilder.Filter, or None (nothing chosen yet)."""
        k = self.kind()
        if k == "included":
            return "included"
        if k in G.TEXT_KINDS:
            return G.Filter(kind=k, op=self.cmb_is.currentData() or "=",
                            text=str(self.cmb_text.currentData() or ""), on=self._on)
        q = self.q.quantity()
        if q is None:
            return None
        op = self.cmb_op.currentData() or ">"
        if op in ("top", "bottom"):
            return G.Filter(q=q, op=op, a=float(self.sp_pct.value()), on=self._on)
        b = float(self.sp_b.value()) if op in ("between", "outside") else 0.0
        return G.Filter(q=q, op=op, a=float(self.sp_a.value()), b=b, on=self._on)

    def set_filter(self, f) -> None:
        self._busy = True
        try:
            if f == "included":
                self._ensure_kind("@included")
                _set(self.q.cmb_comp, "@included")
            elif isinstance(f, G.Filter) and f.kind in G.TEXT_KINDS:
                self._on = f.on
                self._ensure_kind("@" + f.kind)
                _set(self.q.cmb_comp, "@" + f.kind)
                _set(self.cmb_is, "!=" if f.op == "!=" else "=")
                self._fill_text(f.kind, f.text)
            elif isinstance(f, G.Filter) and f.q is not None:
                self._on = f.on
                self.q.set_quantity(f.scalar_q())
                _set(self.cmb_op, f.op if f.op in dict(COND_OPS) else ">")
                if f.op in ("top", "bottom"):
                    self.sp_pct.setValue(f.a)
                else:
                    self.sp_a.setValue(f.a)
                    self.sp_b.setValue(f.b)
            self._last_q = self.q.quantity()
            self._last_kind = self.kind()
            self._last_op = self.cmb_op.currentData()
        finally:
            self._busy = False
        self.q._apply_visibility()
        self._visibility()

    def _fill_text(self, kind: str, current: str = "") -> None:
        """The value dropdown: the movies' values; a long name is shortened in the
        middle (the full name in its hover and as the value)."""
        vals = self.b.text_values(kind)
        if current and not any(v.lower() == current.lower() for v in vals):
            vals = [current] + vals
        fm = QFontMetrics(self.cmb_text.font())
        self.cmb_text.blockSignals(True)
        self.cmb_text.clear()
        for v in vals:
            self.cmb_text.addItem(fm.elidedText(v, Qt.ElideMiddle, VALUE_PX), v)
            self.cmb_text.setItemData(self.cmb_text.count() - 1, v, Qt.ToolTipRole)
        i = next((j for j, v in enumerate(vals) if v.lower() == (current or "").lower()), 0)
        self.cmb_text.setCurrentIndex(i if vals else -1)
        self.cmb_text.blockSignals(False)
        self._text_hover()

    def _text_hover(self) -> None:
        full = str(self.cmb_text.currentData() or "")
        tip(self.cmb_text, (f"<b>{html.escape(full)}</b><br>" if full else "") + self._text_tip,
            title="Which")

    def _text_changed(self) -> None:
        self._text_hover()
        self._emit()

    def _visibility(self) -> None:
        k = self.kind()
        val = k == "value"
        op = self.cmb_op.currentData()
        two = val and op in ("between", "outside")
        pct = val and op in ("top", "bottom")
        self.cmb_op.setVisible(val)
        self.sp_a.setVisible(val and not pct)
        self.lbl_and.setVisible(two)
        self.sp_b.setVisible(two)
        self.sp_pct.setVisible(pct)
        self.lbl_range.setVisible(val and not pct and bool(self.lbl_range.text()))
        self.cmb_is.setVisible(k in G.TEXT_KINDS)
        self.cmb_text.setVisible(k in G.TEXT_KINDS)

    # ------------------------------------------------------------------ changes
    def _q_changed(self) -> None:
        if self._busy:
            return
        k = self.kind()
        if k != self._last_kind:
            if k in G.TEXT_KINDS:
                self._fill_text(k)
            self._last_kind = k
        q = self.q.quantity()
        if k == "value" and q is not None and q != self._last_q:
            new_thing = self._last_q is None or q.base() != self._last_q.base()
            self._starting_values(reset=new_thing)
        self._last_q = q
        self._visibility()
        self._emit()

    def _op_changed(self) -> None:
        if self._busy:
            return
        op = self.cmb_op.currentData()
        was_two = self._last_op in ("between", "outside")
        if op in ("between", "outside") and not was_two:
            self._starting_values(reset=True)
        self._last_op = op
        self._visibility()
        self._emit()

    def _starting_values(self, reset: bool) -> None:
        """Data range of this row's quantity (of the cells that reach it) -> the range
        hint, the arrows' step and, for a new quantity, a starting number (the median;
        'between': the middle half)."""
        q = self.q.quantity()
        if q is None:
            return
        v = self.b.cond_values(q, self)
        if not len(v):
            self.set_range(math.nan, math.nan)
            return
        lo, hi = float(v.min()), float(v.max())
        self.set_range(lo, hi)
        a = float(self.sp_a.value())
        if reset or not (lo <= a <= hi):
            self._busy = True
            try:
                if self.cmb_op.currentData() in ("between", "outside"):
                    p25, p75 = np.percentile(v, [25, 75])
                    self.sp_a.setValue(_nice(p25))
                    self.sp_b.setValue(_nice(p75))
                else:
                    self.sp_a.setValue(_nice(float(np.median(v))))
            finally:
                self._busy = False

    def set_range(self, lo: float, hi: float) -> None:
        if np.isfinite(lo) and np.isfinite(hi):
            self.lbl_range.setText(f"({G.human(lo)} – {G.human(hi)})")
            for sp in (self.sp_a, self.sp_b):
                sp.set_step_for(lo, hi)
        else:
            self.lbl_range.setText("")
        self._visibility()

    def set_count(self, kept: Optional[int], of: Optional[int]) -> None:
        if kept is None:
            self.lbl_count.setText("")
        elif not self._on:
            self.lbl_count.setText("off")
        else:
            self.lbl_count.setText(f"keeps {kept} of {of} cells")

    def _emit(self) -> None:
        if not self._busy:
            self.changed.emit()


class GraphBuilder(QWidget):
    cell_clicked = Signal(str, int)
    spec_changed = Signal(object)

    def __init__(self, parent=None, multi_run: bool = False) -> None:
        super().__init__(parent)
        self.multi_run = multi_run
        self._runs: List[G.RunData] = []
        self._comps: List[str] = []
        self._chans: List[str] = []
        self._spec: Optional[G.GraphSpec] = None
        self._result: Optional[G.Result] = None
        self._run_colours: Dict[str, str] = {}
        self._drift_window = G.DEFAULT_SLOPE
        self._busy = False
        self._loading = 0
        self._note = ""                  # what was switched to a valid choice (4.2)
        self._message_text = ""          # the centred message instead of the plot
        self._zoomed = False             # the user zoomed / panned since the last fit
        self._line_opts: List[str] = list(DEFAULT_LINES) if multi_run else []
        self._pts = (np.zeros(0), np.zeros(0), [])
        self._raw = (np.zeros(0), np.zeros(0))
        self._bar = None
        self.last_draw_ms = 0.0
        self.last_compute_ms = 0.0
        pg.setConfigOption("background", "w")
        pg.setConfigOption("foreground", "k")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self._build_sentence_box()
        # --- Plot / Against
        self.row_y, self.row_x, self.row_z = (QuantityRow(r) for r in ("Y", "X", "Z"))
        self.btn_swap_xy = self._small("⇅", "Swap: what is plotted becomes what it is "
                                            "plotted against, and back.", lambda: self.swap("xy"))
        self.btn_swap_xz = self._small("⇅", "Swap the split measure and the Against measure.",
                                       lambda: self.swap("xz"))
        self.row_x.add_extra(self.btn_swap_xy)
        self.cmb_xbins = _combo([("", "no bins"), ("count", "bins (equal n)"),
                                 ("width", "bins (equal width)")])
        tip(self.cmb_xbins, "Mean per bin: the cells are sorted by their Against value into "
                            "bins (equal number of cells, or equal width), and each bin's mean "
                            "± error is drawn.", title="Against in bins", pic="graphs_xbins")
        self.sp_xbins = QSpinBox()
        self.sp_xbins.setRange(2, 50)
        self.sp_xbins.setValue(5)
        self.sp_xbins.setSuffix(" bins")
        tip(self.sp_xbins, "How many bins.", title="Bins")
        self.row_x.add_extra(self.cmb_xbins)
        self.row_x.add_extra(self.sp_xbins)
        # --- One line per (4.2)
        self.row_line = QWidget()
        hl = QHBoxLayout(self.row_line)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(LABEL_GAP)
        self.lbl_line = _bold("One line per")
        tip(self.lbl_line, "How the movies are drawn: one line (mean ± error) per movie, per "
                           "experiment, per cell line, or all movies pooled into one.",
            title="One line per")
        self.cmb_line = QComboBox()
        self.cmb_line.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.cmb_line.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        tip(self.cmb_line, "One line (and colour) per movie, per experiment, per cell line - "
                           "or all movies pooled into one line. Hover each entry.",
            title="One line per")
        self.cmb_line.currentIndexChanged.connect(lambda _i: self._line_changed())
        hl.addWidget(self.lbl_line)
        hl.addWidget(self.cmb_line)
        hl.addStretch(1)
        # --- Split by a measure (optional, hidden by default)
        self.row_z.add_extra(self.btn_swap_xz)
        self.cmb_zmode = _combo([("bins", "in bins"), ("colour", "as colour")])
        tip(self.cmb_zmode, "In bins: the cells are split into groups by this measure, each "
                            "group drawn as its mean ± error in its own colour. As colour: "
                            "every cell coloured by its value (a colour bar shows the scale).",
            title="Bins or colour", pic="graphs_colour")
        self.cmb_zkind = _combo([("count", "equal n"), ("width", "equal width"),
                                 ("custom", "my cut-offs")])
        tip(self.cmb_zkind, "Equal n: each bin holds the same number of cells (terciles, "
                            "quartiles ...). Equal width: the range cut into equal steps. My "
                            "cut-offs: type the values between the bins (e.g. 1e6, 2e6).",
            title="How to bin", pic="graphs_binned")
        self.sp_zn = QSpinBox()
        self.sp_zn.setRange(2, 20)
        self.sp_zn.setValue(3)
        self.sp_zn.setSuffix(" bins")
        tip(self.sp_zn, "How many bins.", title="Bins")
        self.ed_cuts = QLineEdit()
        self.ed_cuts.setPlaceholderText("e.g. 1e6, 2e6")
        self.ed_cuts.setMinimumWidth(QFontMetrics(self.ed_cuts.font())
                                     .horizontalAdvance("e.g. 1e6, 2e6") + 16)
        tip(self.ed_cuts, "The values between the bins, separated by commas: '1e6, 2e6' makes "
                          "three bins: below 1e6, 1e6 to 2e6, above 2e6.", title="Cut-offs")
        self.btn_z_x = QToolButton()
        self.btn_z_x.setText("×")
        self.btn_z_x.setAutoRaise(True)
        self.btn_z_x.setObjectName("condRemove")
        self.btn_z_x.setStyleSheet("QToolButton#condRemove{padding:0px;font-weight:bold;}")
        self.btn_z_x.setFixedSize(24, 24)
        self.btn_z_x.clicked.connect(lambda: self.set_split_by_measure(False))
        tip(self.btn_z_x, "Stop splitting by a measure.", title="Remove")
        for w in (self.cmb_zmode, self.cmb_zkind, self.sp_zn, self.ed_cuts, self.btn_z_x):
            self.row_z.add_extra(w)
        self.row_z.setVisible(False)
        for wdg in (self.row_y, self.row_x, self.row_line, self.row_z):
            lay.addWidget(wdg)
        for r in (self.row_y, self.row_x, self.row_z):
            r.changed.connect(self._rows_changed)
        for c in (self.cmb_xbins, self.cmb_zmode, self.cmb_zkind):
            c.currentIndexChanged.connect(lambda _i: self._rows_changed())
        for s in (self.sp_xbins, self.sp_zn):
            s.valueChanged.connect(lambda _v: self._rows_changed())
        self.ed_cuts.editingFinished.connect(self._rows_changed)
        # --- Only cells where (4.1 rule rows)
        self.cond_rows: List[CondRow] = []
        self._cond_open = False             # more than COND_FOLD rows: all shown?
        # the rows sit in a frameless block whose height the builder sets (_layout_conds):
        # folded, it holds the rows that fit the height budget (no scroll bar); opened
        # with 'N more rules', it scrolls inside when there are many
        self.cond_scroll = QScrollArea()
        self.cond_scroll.setFrameShape(QFrame.NoFrame)
        self.cond_scroll.setWidgetResizable(True)
        self.cond_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cond_scroll.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.cond_scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        self.cond_inner = QWidget()
        self.cond_inner.setObjectName("condInner")
        self.cond_inner.setStyleSheet("QWidget#condInner{background:transparent;}")
        self.cond_box = QVBoxLayout(self.cond_inner)
        self.cond_box.setSpacing(3)
        self.cond_box.setContentsMargins(0, 0, 0, 0)
        self.cond_box.addStretch(1)
        self.cond_scroll.setWidget(self.cond_inner)
        self.cond_scroll.viewport().setAutoFillBackground(False)
        self.cond_scroll.setFixedHeight(0)
        lay.addWidget(self.cond_scroll)
        self.cond_foot = QHBoxLayout()
        self.cond_foot.setSpacing(LABEL_GAP)
        self.lbl_cond = _bold("Only cells where")
        tip(self.lbl_cond, "Only the cells that meet every rule are plotted.", title="Rules")
        self.cond_foot.addWidget(self.lbl_cond)
        self.btn_add_cond = QToolButton()
        self.btn_add_cond.setText("+ Add a rule")
        self.btn_add_cond.setAutoRaise(True)
        self.btn_add_cond.clicked.connect(lambda: self.add_condition())
        tip(self.btn_add_cond, "Add a rule: only the cells that meet it are plotted. "
                               "Every part is a dropdown filled from your data - pick e.g. "
                               "<b>nuclear · DAPI · summed · at T=0 · &gt; 200k</b>, or the "
                               "<b>top 10 %</b>, or (several movies) <b>cell line is "
                               "U2OS</b>. The rules act one after another; each shows how "
                               "many cells it keeps.", title="Rules", pic="graphs_filter")
        self.cond_foot.addWidget(self.btn_add_cond)
        self.btn_fold = QToolButton()
        self.btn_fold.setAutoRaise(True)
        self.btn_fold.clicked.connect(self._toggle_fold)
        tip(self.btn_fold, "Show or hide the other rules (they always apply).",
            title="More rules")
        self.cond_foot.addWidget(self.btn_fold)
        self.btn_z_add = QToolButton()
        self.btn_z_add.setText("+ split by a measure")
        self.btn_z_add.setAutoRaise(True)
        self.btn_z_add.clicked.connect(lambda: self.set_split_by_measure(True))
        tip(self.btn_z_add, "Optional: split the cells into groups (bins) by a third measure - "
                            "e.g. low / middle / high summed DAPI at T=0 - or colour them by "
                            "it. Adds a 'Split by' row.", title="Split by a measure",
            pic="graphs_binned")
        self.cond_foot.addWidget(self.btn_z_add)
        self.cond_foot.addStretch(1)
        for b in (self.btn_add_cond, self.btn_fold, self.btn_z_add):      # small links
            b.setObjectName("graphLink")
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet("QToolButton#graphLink{border:none;background:transparent;"
                            "color:palette(link);padding:2px 4px;}"
                            "QToolButton#graphLink:hover{text-decoration:underline;}")
        lay.addLayout(self.cond_foot)
        self._cond_timer = QTimer(self)
        self._cond_timer.setSingleShot(True)
        self._cond_timer.setInterval(150)
        self._cond_timer.timeout.connect(self._conds_changed)
        # --- the plot (or a plain message)
        self.plot = pg.PlotWidget(background="w")
        self.plot.setMenuEnabled(False)
        self.plot.showGrid(x=False, y=False)
        for ax in ("left", "bottom"):
            self.plot.getAxis(ax).enableAutoSIPrefix(False)
            _readable_ticks(self.plot.getAxis(ax))
            self.plot.getAxis(ax).setPen(pg.mkPen("k"))
            self.plot.getAxis(ax).setTextPen(pg.mkPen("k"))
        self.legend = self.plot.addLegend(offset=(-10, 10), brush=pg.mkBrush(255, 255, 255, 200))
        vb = self.plot.getPlotItem().getViewBox()
        vb.setMouseEnabled(x=True, y=True)              # wheel zooms, drag pans
        vb.setMouseMode(pg.ViewBox.PanMode)
        vb.sigRangeChangedManually.connect(self._user_zoomed)
        self.plot.scene().sigMouseMoved.connect(self._hover)
        self.plot.scene().sigMouseClicked.connect(self._clicked)
        tip(self.plot, "Mouse wheel: zoom in / out. Drag: move around. 'Reset zoom' shows "
                       "everything again. Hover a point for its cell; click it to show the "
                       "cell.", title="The graph")
        self.lbl_msg = QLabel("")
        self.lbl_msg.setAlignment(Qt.AlignCenter)
        self.lbl_msg.setWordWrap(True)
        self.lbl_msg.setProperty("role", "subtitle")
        self.msg_page = QFrame()
        self.msg_page.setFrameShape(QFrame.StyledPanel)
        ml = QVBoxLayout(self.msg_page)
        ml.setContentsMargins(24, 24, 24, 24)
        ml.addWidget(self.lbl_msg)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.plot)
        self.stack.addWidget(self.msg_page)
        self.stack.setMinimumHeight(180)
        lay.addWidget(self.stack, 1)
        # --- bottom: the short status and a note / hover line (wraps), then the buttons
        line = QHBoxLayout()
        line.setSpacing(10)
        self.lbl_info = QLabel("")
        tip(self.lbl_info, "How many cells are plotted, from how many movies. Hover for the "
                           "details.", title="Plotted")
        line.addWidget(self.lbl_info, 0, Qt.AlignTop)
        self.lbl_read = QLabel(HINT)
        self.lbl_read.setProperty("muted", True)
        self.lbl_read.setWordWrap(True)
        self.lbl_read.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        line.addWidget(self.lbl_read, 1)
        lay.addLayout(line)
        # 4.3: the buttons always show their whole text: at the right, and on a second
        # line when the panel is too narrow for one (a FlowLayout never squeezes them)
        self.bar_buttons = QWidget()
        bot = FlowLayout(self.bar_buttons, spacing=4, right=True)
        self.btn_reset = self._button("Reset zoom", "Show the whole graph again (after zooming "
                                      "with the mouse wheel or moving it by dragging).",
                                      self.reset_zoom, "Reset zoom")
        self.btn_pic = self._button("Save picture", "Save the graph as a picture: PNG (as shown) "
                                    "or SVG (for Illustrator / Inkscape). The graph's sentence "
                                    "is its title. Nothing is overwritten.",
                                    lambda: self._export_ask("picture"), "Save picture")
        self.btn_table = self._button("Export table", "Save the plotted numbers as a table "
                                      "(Excel or CSV) - the graph and its rules are written on "
                                      "top - or as a Prism file with the graph already made. "
                                      "Written in the background; nothing is overwritten.",
                                      lambda: self._export_ask("table"), "Export table")
        self.menu_opts = QMenu(self)
        self.menu_opts.setToolTipsVisible(True)
        self._build_options()
        self.btn_opts = QToolButton()
        self.btn_opts.setText("Options ▾")
        self.btn_opts.setPopupMode(QToolButton.InstantPopup)
        self.btn_opts.setMenu(self.menu_opts)
        tip(self.btn_opts, "Error bars (SD / SEM / 95% CI), each cell's line or dot, the "
                           "means, log axes, correlation, trajectories, and the drift-"
                           "correction add-on.", title="Options")
        self.menu_graphs = QMenu(self)
        self.menu_graphs.setToolTipsVisible(True)
        self.menu_graphs.aboutToShow.connect(self._fill_graphs_menu)
        self.btn_graphs = QToolButton()
        self.btn_graphs.setText("Graphs ▾")
        self.btn_graphs.setPopupMode(QToolButton.InstantPopup)
        self.btn_graphs.setMenu(self.menu_graphs)
        tip(self.btn_graphs, "Type a graph as a sentence, show a recent graph again, save this "
                             "graph or open a saved one, or split the cells by a measure.",
            title="Graphs")
        for b in (self.btn_opts, self.btn_graphs):          # the ▾ is in the text
            b.setStyleSheet("QToolButton::menu-indicator{image:none;width:0px;}")
        for b in (self.btn_reset, self.btn_pic, self.btn_table, self.btn_opts, self.btn_graphs):
            bot.addWidget(b)
        bot.addWidget(help_button(
            "<b>Plot</b> against <b>Time</b> draws each cell's trace and the mean. One number "
            "per cell (e.g. <i>at T=30</i>, <i>max</i>) on both rows: one dot per cell. Two "
            "full traces: every timepoint of every cell as a dot coloured by time (or each "
            "cell's trajectory). <b>Split by</b> a measure: groups (bins) by it, each with its "
            "mean ± error, or colour by it. Mouse wheel zooms, drag moves.",
            title="How graphs are made", pic="graphs_shapes"))
        lay.addWidget(self.bar_buttons)
        # timers: parse after typing pauses, draw after changes settle, remember recents
        self._parse_timer = QTimer(self)
        self._parse_timer.setSingleShot(True)
        self._parse_timer.setInterval(700)
        self._parse_timer.timeout.connect(lambda: self._parse_now(quiet=True))
        self._draw_timer = QTimer(self)
        self._draw_timer.setSingleShot(True)
        self._draw_timer.setInterval(25)
        self._draw_timer.timeout.connect(self.redraw)
        self._recent_timer = QTimer(self)
        self._recent_timer.setSingleShot(True)
        self._recent_timer.setInterval(1500)
        self._recent_timer.timeout.connect(self._remember_recent)
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(0)
        self._fit_timer.timeout.connect(self._fit_unless_zoomed)
        # 4.3: the statistics library is imported on the WINDOW thread, once, a
        # moment after the panel shows - importing it in a background thread while
        # the .nd2 is read showed up in crash dumps (C extensions loading at once)
        import sys
        if "scipy.stats" not in sys.modules:
            QTimer.singleShot(1500, G.warm_up)
        self._fill_line_combo()
        self._align_labels()
        self._show_message(self._empty_message())

    # ================================================================== helpers
    def _small(self, text, tiptext, fn) -> QToolButton:
        b = QToolButton()
        b.setText(text)
        b.setAutoRaise(True)
        b.clicked.connect(fn)
        tip(b, tiptext, title="Swap")
        return b

    def _button(self, text, tiptext, fn, title) -> QToolButton:
        b = QToolButton()
        b.setText(text)
        b.clicked.connect(fn)
        tip(b, tiptext, title=title)
        return b

    def _build_sentence_box(self) -> None:
        """'Graphs ▾ > Type it as a sentence…': a small box with the typed sentence (the
        4.0 sentence box, moved out of sight)."""
        d = self.dlg_sentence = QDialog(self)
        d.setWindowTitle("Type a graph")
        v = QVBoxLayout(d)
        hint = QLabel("Type what to plot, then press Enter - for example:  F/F0 GFP vs time  "
                      "or  R/R0 nuclear Cy5/GFP vs cytoplasmic mCherry")
        hint.setWordWrap(True)
        hint.setProperty("muted", True)
        v.addWidget(hint)
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("e.g. F/F0 GFP vs time binned by summed nuclear DAPI at T=0")
        self.ed.setClearButtonEnabled(True)
        tip(self.ed, "Type what to plot, like a sentence: <b>Y vs X</b> (X can be <i>time</i>), "
                     "and optionally <b>vs Z</b> (colour), <b>binned by Z</b> (groups) - at most "
                     "three things. Times: <b>T=30</b> = 30 timepoints after the baseline "
                     "(<b>T=0</b> is the baseline, as on the time axis), <b>at 30 min</b>, "
                     "<b>frame 12</b>, <b>max</b>, <b>mean over T=0..10</b>. Rules: "
                     "<b>where</b> summed nuclear DAPI at T=0 &gt; 2e6. Options: per movie, "
                     "per experiment, per cell line, SEM, log y, spearman, trajectories. Press "
                     "Enter; the dropdowns follow.", title="Graph sentence", pic="graphs_binned")
        self._model = QStringListModel(self)
        self._completer = QCompleter(self._model, self)
        self._completer.setCaseSensitivity(Qt.CaseInsensitive)
        self._completer.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        self._completer.setMaxVisibleItems(10)
        self.ed.setCompleter(self._completer)
        self.ed.textEdited.connect(self._typed)
        self.ed.returnPressed.connect(self._parse_now)
        v.addWidget(self.ed)
        self.lbl_issue = QLabel("")
        self.lbl_issue.setWordWrap(True)
        self.lbl_issue.setTextFormat(Qt.RichText)
        self.lbl_issue.setVisible(False)
        v.addWidget(self.lbl_issue)
        row = QHBoxLayout()
        row.addStretch(1)
        b_show = self._button("Show", "Draw the typed graph (the same as Enter).",
                              lambda: self._parse_now(), "Show")
        b_close = self._button("Close", "Close this box (the graph stays).", d.hide, "Close")
        row.addWidget(b_show)
        row.addWidget(b_close)
        v.addLayout(row)
        d.resize(620, d.sizeHint().height())

    def open_sentence_box(self) -> None:
        if not self.lbl_issue.isVisible():
            self.ed.setText(self.sentence())
        self.dlg_sentence.show()
        self.dlg_sentence.raise_()
        self.ed.setFocus()
        self.ed.selectAll()

    def _build_options(self) -> None:
        m = self.menu_opts
        m.clear()
        self._opt_actions = {}

        def radio(title, key, choices, tips=None):
            sub = m.addMenu(title)
            sub.setToolTipsVisible(True)
            acts = {}
            for val, text in choices:
                a = sub.addAction(text)
                a.setCheckable(True)
                if tips and val in tips:
                    a.setToolTip(tips[val])
                a.triggered.connect(lambda _c=False, k=key, v=val: self._set_opt(k, v))
                acts[val] = a
            self._opt_actions[key] = acts
            return sub

        radio("Error bars", "error", [("SD", "mean ± SD"), ("SEM", "mean ± SEM"),
                                      ("95% CI", "mean ± 95% CI"), ("none", "mean only")],
              {"SD": "The spread of the cells (SD, n - 1).",
               "SEM": "How sure the mean is: SD / sqrt(n).",
               "95% CI": "t(0.975, n - 1) x SEM."})
        for key, text, tiptext in (
                ("show_cells", "Show each cell", "Each cell's line or dot (off: only the means)."),
                ("show_mean", "Show the means", "The mean ± error of each line / bin."),
                ("log_x", "Log X axis", "X on a log scale (values ≤ 0 are left out)."),
                ("log_y", "Log Y axis", "Y on a log scale (values ≤ 0 are left out).")):
            a = m.addAction(text)
            a.setCheckable(True)
            a.setToolTip(tiptext)
            a.triggered.connect(lambda c, k=key: self._set_opt(k, bool(c)))
            self._opt_actions[key] = a
        radio("Correlation", "corr", [("pearson", "Pearson r"), ("spearman", "Spearman rho"),
                                      ("none", "none")],
              {"pearson": "Straight-line correlation (-1 .. 1).",
               "spearman": "Rank correlation: any rising / falling relation (-1 .. 1)."})
        radio("Two traces", "pairs", [("points", "every timepoint, coloured by time"),
                                      ("trajectories", "each cell's trajectory")],
              {"points": "Every (cell, timepoint) as a dot, coloured by time.",
               "trajectories": "Each cell as a line through its timepoints, in time order."})
        m.addSeparator()
        a = m.addAction("Add-on: drift correction")
        a.setCheckable(True)
        a.setToolTip("Optional add-on (off by default): each cell's straight-line drift through "
                     "the drift frames (the Check page's 'drift slope' window) is taken out of "
                     "its trace before anything is plotted.")
        a.triggered.connect(lambda c: self._set_opt("drift", self._drift_window if c else None))
        self._opt_actions["drift"] = a

    def _sync_options(self) -> None:
        s = self._spec
        if s is None:
            return
        for key, acts in self._opt_actions.items():
            if isinstance(acts, dict):
                for v, a in acts.items():
                    a.setChecked(getattr(s, key) == v)
            elif key == "drift":
                acts.setChecked(bool(s.drift))
            else:
                acts.setChecked(bool(getattr(s, key)))

    def _set_opt(self, key, value) -> None:
        if self._spec is None:
            return
        self.set_spec(replace(self._spec, **{key: value}))

    # ================================================================== API
    def set_runs(self, runs: Sequence[G.RunData], keep_spec: bool = True) -> None:
        """The movies to plot. Compare calls it again as each ticked movie finishes
        loading (with set_loading(n) for the ones still pending)."""
        self._runs = [r for r in runs if r is not None]
        if self._runs:
            self._comps, self._chans = G.common_options(self._runs)
        many = len(self._runs) > 1
        sp = self._spec
        if sp is not None and keep_spec and many != getattr(self, "_many", many) \
                and sp.x is None:
            # from one movie to several (or back): per-cell lines only for a single movie
            sp = replace(sp, show_cells=not many)
        self._many = many
        if sp is None or not keep_spec:
            sp = default_spec(self._runs)
        sp = self._fit(sp)
        if self._runs and self._comps:
            # new lists: only what every movie has (the spec was fitted to them first,
            # so no old entry comes back)
            for row in (self.row_y, self.row_x, self.row_z):
                row.set_options(self._comps, self._chans, restore=False)
            kinds = self._cond_kinds()
            want = (["included"] if sp.included_only else []) + list(sp.filters)
            same = len(want) == len(self.cond_rows)
            for i, r in enumerate(self.cond_rows):
                if same:
                    r.set_options(self._comps, self._chans, kinds, keep=want[i])
                else:
                    r.set_options(self._comps, self._chans, kinds)
        self.set_spec(sp, record=False, fitted=True, force_rows=True)
        self._align_labels()

    def set_loading(self, n: int) -> None:
        """n movies are still loading (0 = none): 'Loading 3 movies…' while nothing can
        be drawn yet, else '(loading 2 more…)' after the status."""
        n = max(0, int(n or 0))
        if n == self._loading:
            return
        self._loading = n
        if not self._runs:
            self._show_message(self._empty_message())
            self.lbl_info.setText("")
        else:
            self._set_status()

    def set_line_options(self, opts: Sequence[str]) -> None:
        """The 'One line per' choices, e.g. ['movie', 'experiment', 'cell line',
        'all pooled'] (-> GraphSpec.split 'run' / 'group' / 'condition' / 'pool');
        [] hides the row (the analysis window: one movie)."""
        self._line_opts = [o for o in opts if o in LINE_SPLIT]
        self._fill_line_combo()
        self.row_line.setVisible(bool(self._line_opts))
        s = self._spec
        if s is not None:
            keys = [LINE_SPLIT[o] for o in self._line_opts]
            cur = line_key(s)
            want = cur if cur in keys else (keys[0] if keys else "pool")
            if cur == SUB_KEY and cur not in keys and "group" in keys:
                want = "group"        # 4.5: no sub-experiment left: one line per experiment
            if want != cur:
                self.set_spec(with_line(s, want), record=False)
        self._align_labels()

    def line_options(self) -> List[str]:
        return list(self._line_opts)

    def runs(self) -> List[G.RunData]:
        return list(self._runs)

    def spec(self) -> Optional[G.GraphSpec]:
        return self._spec

    def result(self) -> Optional[G.Result]:
        return self._result

    def sentence(self) -> str:
        return spec_sentence(self._spec) if self._spec else ""

    def message(self) -> str:
        """The plain message shown instead of the plot ('' = the plot is shown)."""
        return self._message_text

    def note(self) -> str:
        """What was last switched to a valid choice ('' = nothing)."""
        return self._note

    def set_run_colours(self, colours: Dict[str, str]) -> None:
        self._run_colours = dict(colours or {})
        self._schedule_draw()

    def set_drift_window(self, a: int, b: int) -> None:
        self._drift_window = (int(min(a, b)), int(max(a, b)))
        if self._spec is not None and self._spec.drift:
            self.set_spec(replace(self._spec, drift=self._drift_window))

    def _fit(self, spec: G.GraphSpec) -> G.GraphSpec:
        """spec on the choices every movie has; a switch is noted (self._note)."""
        if not self._runs or not self._comps:
            return spec
        known = {c for r in self._runs if r is not None for c in r.channels}
        out, notes = G.fit_spec(spec, self._comps, self._chans, len(self._runs), known)
        if notes:
            self._note = " ".join(notes)
        return out

    def set_spec(self, spec: Optional[G.GraphSpec], record: bool = True,
                 keep_text: bool = False, fitted: bool = False,
                 force_rows: bool = False) -> None:
        if spec is None:
            return
        if record:
            self._note = ""
        if not fitted:
            spec = self._fit(spec)
        # 4.0 integration: the rows SHOW what is used - e.g. X taken 'at T=30' like Y
        # (the shape rules of graphbuilder.effective), never 'trace' with a footnote
        # saying otherwise
        try:
            y, x, z, _n = G.effective(spec)
            if (y, x, z) != (spec.y, spec.x, spec.z):
                spec = replace(spec, y=y, x=x, z=z)
        except Exception:                                          # noqa: BLE001
            pass
        if not self._line_opts and spec.split != "pool" and len(self._runs) <= 1:
            spec = replace(spec, split="pool")       # one movie: no 'one line per'
        if spec.sub and (spec.split != "group" or SUB_LINE not in self._line_opts):
            spec = replace(spec, sub=False)          # 4.5: no sub-experiment to draw
        changed = spec != self._spec
        self._spec = spec
        self._apply_spec_to_rows(force=force_rows)
        if not keep_text:
            self.ed.setText(spec_sentence(spec))
            self.lbl_issue.setVisible(False)
        self._sync_options()
        self._schedule_draw()
        if changed or record:
            self.spec_changed.emit(spec)
        if record:
            self._recent_timer.start()

    def set_sentence(self, text: str) -> P.Parsed:
        self.ed.setText(text)
        return self._parse_now()

    # ================================================================== typing
    def _typed(self, text: str) -> None:
        self._model.setStringList(P.complete(text, self._chans or [], self._comps or G.COMPS))
        self._parse_timer.start()

    def _parse_now(self, quiet: bool = False) -> P.Parsed:
        self._parse_timer.stop()
        text = self.ed.text()
        # 4.5: 'per sub-group' is read as 'per group' (the same length, so the marks
        # under a word that is not understood stay in place) + one line per sub-experiment
        sub = _SUB_TYPED.search(text) is not None
        src = _SUB_TYPED.sub(lambda m: f"{m.group(1)} group".ljust(len(m.group(0))), text) \
            if sub else text
        p = P.parse(src, self._chans or [], self._comps or G.COMPS, base=self._spec)
        if sub and p.spec is not None and p.spec.split == "group":
            p = P.Parsed(replace(p.spec, sub=True), p.issues)
        shown = [i for i in p.issues if i.message]
        if shown:
            msgs = "<br>".join(i.message for i in shown[:3])
            self.lbl_issue.setText(P.highlight_html(text, p.issues) + "<br>" + msgs)
            self.lbl_issue.setVisible(True)
        else:
            self.lbl_issue.setVisible(False)
        if p.spec is not None and (p.ok or not quiet):
            self.set_spec(p.spec, keep_text=True)
        return p

    # ================================================================== rows
    def _apply_spec_to_rows(self, force: bool = False) -> None:
        s = self._spec
        if s is None:
            return
        self._busy = True
        try:
            self.row_y.set_quantity(s.y)
            self.row_x.set_quantity(s.x)
            self.row_z.set_quantity(s.z)
            _set(self.cmb_xbins, s.x_bins.kind if s.x_bins else "")
            if s.x_bins:
                self.sp_xbins.setValue(max(2, s.x_bins.n))
            _set(self.cmb_zmode, s.z_mode)
            _set(self.cmb_zkind, s.z_bins.kind)
            self.sp_zn.setValue(max(2, s.z_bins.n))
            self.ed_cuts.setText(", ".join(f"{c:g}" for c in s.z_bins.cuts))
            self.cmb_line.blockSignals(True)
            _set(self.cmb_line, line_key(s))
            self.cmb_line.blockSignals(False)
        finally:
            self._busy = False
        self._extras_visibility()
        self._sync_cond_rows(force)

    def _extras_visibility(self) -> None:
        xq = self.row_x.quantity()
        z_on = self._spec is not None and self._spec.z is not None
        self.row_z.setVisible(z_on)
        self.btn_z_add.setVisible(not z_on)
        self.cmb_xbins.setVisible(xq is not None)
        self.sp_xbins.setVisible(xq is not None and bool(self.cmb_xbins.currentData()))
        self.btn_swap_xy.setVisible(xq is not None)
        self.btn_swap_xz.setVisible(z_on)
        bins = z_on and self.cmb_zmode.currentData() == "bins"
        self.cmb_zkind.setVisible(bins)
        self.sp_zn.setVisible(bins and self.cmb_zkind.currentData() != "custom")
        self.ed_cuts.setVisible(bins and self.cmb_zkind.currentData() == "custom")

    def _rows_changed(self) -> None:
        if self._busy or self._spec is None:
            return
        y = self.row_y.quantity()
        if y is None:
            return
        cuts = ()
        if self.cmb_zkind.currentData() == "custom":
            try:
                cuts = tuple(sorted(P._fnum(v) for v in self.ed_cuts.text().replace(";", ",")
                                    .split(",") if v.strip()))
            except ValueError:
                cuts = self._spec.z_bins.cuts
        zb = G.BinSpec(self.cmb_zkind.currentData() or "count",
                       len(cuts) + 1 if cuts else self.sp_zn.value(), cuts)
        xk = self.cmb_xbins.currentData()
        xb = G.BinSpec(xk, self.sp_xbins.value()) if xk else None
        z = self.row_z.quantity() if self._spec.z is not None else None
        sp = replace(self._spec, y=y, x=self.row_x.quantity(), z=z,
                     z_mode=self.cmb_zmode.currentData() or "colour", z_bins=zb, x_bins=xb)
        self._extras_visibility()
        self.set_spec(sp)

    def _fill_line_combo(self) -> None:
        c = self.cmb_line
        c.blockSignals(True)
        c.clear()
        for o in self._line_opts:
            c.addItem(o, LINE_SPLIT[o])
            c.setItemData(c.count() - 1, LINE_TIPS[o], Qt.ToolTipRole)
        if self._spec is not None:
            _set(c, line_key(self._spec))
        c.blockSignals(False)
        self.row_line.setVisible(bool(self._line_opts))

    def _line_changed(self) -> None:
        if self._busy or self._spec is None:
            return
        v = self.cmb_line.currentData()
        if v and v != line_key(self._spec):
            self.set_spec(with_line(self._spec, v))

    def default_split_measure(self) -> Optional[G.Quantity]:
        """'+ split by a measure': Plot's compartment, a channel Plot does not use (else
        its first), summed, at T=0 - e.g. 'binned by summed nuclear DAPI at T=0'."""
        s = self._spec
        if s is None:
            return None
        used = s.y.channels()
        chans = self._chans or used or ["GFP"]
        ch = next((c for c in chans if c not in used), chans[0])
        return G.Quantity(comp=s.y.comp, chan=ch, measure="total", time="at", t1=0.0, unit="tp")

    def set_split_by_measure(self, on: bool) -> None:
        """Add (on) the optional 'Split by' row - 3 bins of equal n - or remove it."""
        s = self._spec
        if s is None:
            return
        if on and s.z is None:
            self.set_spec(replace(s, z=self.default_split_measure(), z_mode="bins",
                                  z_bins=G.BinSpec("count", 3)))
        elif not on and s.z is not None:
            self.set_spec(replace(s, z=None))

    def swap(self, which: str) -> None:
        s = self._spec
        if s is None:
            return
        if which == "xy" and s.x is not None:
            self.set_spec(replace(s, x=s.y, y=s.x))
        elif which == "xz" and s.z is not None:
            if s.x is None:
                self.set_spec(replace(s, x=s.z, z=None))
            else:
                self.set_spec(replace(s, x=s.z, z=s.x))

    # ================================================================== conditions
    COND_FOLD = 4                    # at most this many rows shown while folded
    COND_SHARE = 0.22                # ... and at most this share of the builder's height

    def _cond_kinds(self) -> List[str]:
        """The 'cells' kinds the first dropdown offers: included cells only always;
        cell line / movie (/ experiment) when several movies are plotted (Compare)."""
        kinds = ["included"]
        if self.multi_run or len(self._runs) > 1:
            kinds += ["condition", "run"]
            if any(r.group for r in self._runs):
                kinds.append("group")
        return kinds

    def text_values(self, kind: str) -> List[str]:
        """The loaded movies' cell lines / names / experiments - the value dropdown."""
        attr = {"condition": "condition", "run": "name", "group": "group"}.get(kind, "name")
        out: List[str] = []
        subs: Dict[str, List[str]] = {}      # 4.5: experiment -> its sub-experiments
        for r in self._runs:
            v = str(getattr(r, attr, "") or "")
            if v and v not in out:
                out.append(v)
            s = str(getattr(r, "subkey", "") or "") if kind == "group" else ""
            if v and s and s not in subs.setdefault(v, []):
                subs[v].append(s)
        out = sorted(out, key=str.lower)
        if not subs:
            return out
        # an experiment (every movie inside it), then each of its sub-experiments
        return [x for v in out for x in [v] + sorted(subs.get(v, []), key=str.lower)]

    def cond_values(self, q: G.Quantity, row: Optional["CondRow"] = None) -> np.ndarray:
        """q's values of the cells that reach 'row' (included, kept by the rows above)."""
        if self._spec is None or not self._runs:
            return np.zeros(0)
        upto = None
        if row is not None and row in self.cond_rows:
            upto = sum(1 for r in self.cond_rows[:self.cond_rows.index(row)]
                       if r.kind() != "included")
        try:
            return G.pool_values(self._runs, self._spec, q, upto)
        except Exception:                                              # noqa: BLE001
            return np.zeros(0)

    def _rows_state(self) -> list:
        return [r.filter() for r in self.cond_rows]

    def _sync_cond_rows(self, force: bool = False) -> None:
        """The rows follow the spec: 'included cells only' first, then spec.filters."""
        s = self._spec
        if s is None:
            return
        want = (["included"] if s.included_only else []) + list(s.filters)
        if self._rows_state() == want and not force:
            return
        if len(self.cond_rows) != len(want) or any(
                (r.kind() == "included") != (f == "included") for r, f in zip(self.cond_rows, want)):
            for r in self.cond_rows:
                self.cond_box.removeWidget(r)
                r.hide()
                r.deleteLater()
            self.cond_rows = []
            kinds = self._cond_kinds()
            for f in want:
                r = CondRow(self)
                r.set_options(self._comps or [], self._chans or [], kinds, keep=f)
                r.changed.connect(self._cond_timer.start)
                r.remove.connect(self._remove_row)
                self.cond_box.insertWidget(len(self.cond_rows), r)
                self.cond_rows.append(r)
        else:
            for r, f in zip(self.cond_rows, want):
                if r.filter() != f:
                    r.set_filter(f)
        self._layout_conds()

    def _layout_conds(self) -> None:
        """Labels, folding and the block's height. Folded (default), the block shows
        the rows that fit its height budget (COND_SHARE of the builder, at most
        COND_FOLD rows) and 'N more rules ▸' for the rest - never a scroll bar;
        opened, every row, scrolling inside past ~45 % of the height."""
        rows = self.cond_rows
        for i, r in enumerate(rows):
            r.lbl.setText("Only cells where" if i == 0 else "and")
        self.lbl_cond.setText("" if rows else "Only cells where")
        self._align_labels()
        w = max(200, self.cond_scroll.width() if self.cond_scroll.width() > 50 else self.width())
        sp = self.cond_box.spacing()
        hs = [r.row_height(w) for r in rows]
        h_ref = self.height() if self.height() > 100 else 600
        budget = max(hs[0] if hs else 0, int(self.COND_SHARE * h_ref))
        if self._cond_open:
            shown = len(rows)
        else:
            shown, used = 0, 0
            for h in hs[:self.COND_FOLD]:
                if shown and used + sp + h > budget:
                    break
                used += (sp if shown else 0) + h
                shown += 1
        for i, r in enumerate(rows):
            r.setVisible(i < shown)
        n_more = len(rows) - shown
        self.btn_fold.setVisible(n_more > 0 or (self._cond_open and len(rows) > 1 and
                                                self._folds_when_closed(hs, budget)))
        self.btn_fold.setText(f"{n_more} more rule{'s' if n_more > 1 else ''} ▸"
                              if n_more > 0 else "show fewer ▴")
        total = sum(hs[:shown]) + sp * max(0, shown - 1)
        cap = max(budget, int(0.45 * h_ref)) if self._cond_open else total
        self.cond_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if self._cond_open and total > cap else Qt.ScrollBarAlwaysOff)
        self.cond_scroll.setFixedHeight(min(total, cap))
        self.cond_scroll.setVisible(shown > 0)

    def _folds_when_closed(self, hs: List[int], budget: int) -> bool:
        if len(hs) > self.COND_FOLD:
            return True
        return sum(hs) + self.cond_box.spacing() * (len(hs) - 1) > budget

    def _toggle_fold(self) -> None:
        self._cond_open = not self._cond_open
        self._layout_conds()
        if self._cond_open and self.cond_rows:
            QTimer.singleShot(0, lambda: self.cond_scroll.ensureWidgetVisible(self.cond_rows[-1]))

    def label_width(self) -> int:
        f = QFont(self.font())
        f.setBold(True)
        fm = QFontMetrics(f)
        return max(fm.horizontalAdvance(t) for t in LABELS) + 10

    def _align_labels(self) -> None:
        """One label column for Plot / Against / One line per / Split by / Only cells
        where / and, and the same widths for the dropdowns of every row, so the columns
        line up."""
        w = self.label_width()
        for lbl in [self.row_y.lbl, self.row_x.lbl, self.row_z.lbl, self.lbl_line,
                    self.lbl_cond] + [r.lbl for r in self.cond_rows]:
            lbl.setFixedWidth(w)
        rows = [self.row_y, self.row_x, self.row_z] + [r.q for r in self.cond_rows]
        for name in ("cmb_comp", "cmb_a", "cmb_m", "cmb_t"):
            cs = [getattr(r, name) for r in rows]
            for c in cs:
                c.setMinimumWidth(0)
            cw = max(c.sizeHint().width() for c in cs)
            for c in cs:
                c.setMinimumWidth(cw)

    def _fit_rows(self) -> None:
        """After a resize / new counts: the rows wrap again; the block's height follows."""
        self._layout_conds()

    def _conds_changed(self) -> None:
        """The rows changed (150 ms after the last change): the spec follows them."""
        self._cond_timer.stop()
        if self._spec is None:
            return
        inc, fl = False, []
        for r in self.cond_rows:
            f = r.filter()
            if f == "included":
                inc = True
            elif f is not None:
                fl.append(f)
        sp = replace(self._spec, included_only=inc, filters=tuple(fl))
        if sp != self._spec:
            self.set_spec(sp)

    def _remove_row(self, row: "CondRow") -> None:
        if row in self.cond_rows:
            self.cond_rows.remove(row)
            self.cond_box.removeWidget(row)
            row.hide()
            row.deleteLater()
        self._layout_conds()
        self._conds_changed()

    def default_condition(self) -> Optional[G.Filter]:
        """A new row: Plot's compartment and first channel, mean intensity at T=0 (the
        baseline), '>' the median of the cells that reach it."""
        s = self._spec
        if s is None:
            return None
        ch = (s.y.channels() or self._chans or [""])[0]
        q = G.Quantity(comp=s.y.comp, chan=ch, measure="mean", time="at", t1=0.0, unit="tp")
        v = G.pool_values(self._runs, s, q) if self._runs else np.zeros(0)
        return G.Filter(q=q, op=">", a=_nice(float(np.median(v))) if len(v) else 0.0)

    def add_condition(self, f: Optional[G.Filter] = None) -> None:
        """'+ Add a rule': a new row (f, or default_condition()); shown at once."""
        f = f or self.default_condition()
        if f is None:
            return
        self._conds_changed()                  # pending edits first
        self.add_filter(f)
        if self.cond_rows and self.cond_rows[-1].isHidden():
            self._toggle_fold()                # open the rows: the new one is seen

    def add_filter(self, f: G.Filter) -> None:
        if self._spec is not None:
            self.set_spec(replace(self._spec, filters=tuple(self._spec.filters) + (f,)))

    def remove_filter(self, i: int) -> None:
        if self._spec is not None and 0 <= i < len(self._spec.filters):
            fl = list(self._spec.filters)
            fl.pop(i)
            self.set_spec(replace(self._spec, filters=tuple(fl)))

    def _update_counts(self) -> None:
        """'keeps 12 of 16 cells' on every rule row, after each draw."""
        res = self._result
        c = res.counts if res is not None else None
        fi = 0
        for r in self.cond_rows:
            if c is None:
                r.set_count(None, None)
                continue
            if r.kind() == "included":
                r.set_count(c.n_included, c.n_all)
                continue
            if fi < len(c.rows):
                kept, of = c.rows[fi]
                r.set_count(kept, of)
                if r.kind() == "value":
                    r.set_range(*c.ranges[fi])
            fi += 1
        self._fit_rows()

    # ================================================================== recipes
    def _remember_recent(self) -> None:
        if self._spec is not None and self._result is not None and not self._result.error:
            G.add_recent(self.sentence(), self._spec)

    def open_recipe(self, r: dict) -> None:
        """A recent / saved graph (also 4.0 / 4.1 recipes: Z, conditions, old filters)."""
        sp = G.GraphSpec.from_dict(r.get("spec"))
        if sp is not None:
            self.set_spec(sp)
        elif r.get("sentence"):
            self.set_sentence(r["sentence"])

    def save_graph(self, name: Optional[str] = None) -> str:
        """'Graphs ▾ > Save this graph…': keep it under a name ('Saved graphs ▸').
        name None: asks (the sentence is the suggested name). Returns the name ('' =
        not saved)."""
        cur = self.sentence()
        if not cur or self._spec is None:
            return ""
        if name is None:
            name, okd = QInputDialog.getText(self, "Save this graph",
                                             "A name for this graph:", text=cur[:60])
            if not okd:
                return ""
        name = str(name).strip() or cur[:40]
        G.save_favourite(name, cur, self._spec)
        self.lbl_read.setText(f"Saved as '{name}' - open it again from Graphs ▾ > Saved graphs.")
        return name

    def forget_graph(self, name: str) -> None:
        G.remove_favourite(name)

    def _fill_graphs_menu(self) -> None:
        m = self.menu_graphs
        m.clear()
        a = m.addAction("Type it as a sentence…", self.open_sentence_box)
        a.setToolTip("Type the graph you want in words, e.g. 'F/F0 GFP vs time'.")
        d = G.load_recipes()
        self.menu_recent = m.addMenu("Recent graphs")
        self.menu_recent.setToolTipsVisible(True)
        cur = self.sentence()
        recent = [r for r in d["recent"] if r.get("sentence")]
        for r in recent:
            s = r.get("sentence", "")
            act = self.menu_recent.addAction(_short_label(s, 70) + ("  (shown)" if s == cur else ""),
                                             lambda r=r: self.open_recipe(r))
            act.setToolTip(s)
        if not recent:
            self.menu_recent.addAction("(none yet - every graph you make is listed here)") \
                .setEnabled(False)
        a = m.addAction("Save this graph…", lambda: self.save_graph())
        a.setToolTip("Keep this graph under a name, to open it again with one click.")
        self.menu_saved = m.addMenu("Saved graphs")
        self.menu_saved.setToolTipsVisible(True)
        for r in d["favourites"]:
            act = self.menu_saved.addAction(_short_label(r.get("name", ""), 70),
                                            lambda r=r: self.open_recipe(r))
            act.setToolTip(r.get("sentence", ""))
        if d["favourites"]:
            self.menu_saved.addSeparator()
            forget = self.menu_saved.addMenu("Forget a saved graph")
            for r in d["favourites"]:
                forget.addAction(_short_label(r.get("name", ""), 70),
                                 lambda n=r.get("name", ""): self.forget_graph(n))
        else:
            self.menu_saved.addAction("(none yet - use 'Save this graph…')").setEnabled(False)
        m.addSeparator()
        if self._spec is not None and self._spec.z is not None:
            a = m.addAction("Stop splitting by a measure", lambda: self.set_split_by_measure(False))
        else:
            a = m.addAction("Split by a measure", lambda: self.set_split_by_measure(True))
        a.setToolTip("Optional: group the cells into bins by a third measure (or colour them "
                     "by it).")

    # ================================================================== drawing
    def _schedule_draw(self) -> None:
        self._draw_timer.start()

    def resizeEvent(self, e) -> None:                               # noqa: N802
        super().resizeEvent(e)
        self._fit_timer.start()
        self._fit_rows()

    def fit(self) -> None:
        """Show everything (after every change, and on 'Reset zoom')."""
        vb = self.plot.getPlotItem().getViewBox()
        vb.enableAutoRange(pg.ViewBox.XYAxes, True)
        vb.autoRange(padding=0.04)
        self._zoomed = False

    def reset_zoom(self) -> None:
        self.fit()

    def _fit_unless_zoomed(self) -> None:
        if not self._zoomed:
            self.fit()

    def _user_zoomed(self, *_a) -> None:
        self._zoomed = True

    def _empty_message(self) -> str:
        n = self._loading
        if not self._runs:
            if n:
                return f"Loading {n} movie{'s' if n != 1 else ''}…"
            return ("Tick at least one movie on the left" if self.multi_run else
                    "Nothing to plot yet - track the cells first")
        if not self._comps:
            return ("These movies have no compartment in common - untick one of them"
                    if len(self._runs) > 1 else "This movie has no measured cells yet")
        return ""

    def _show_message(self, text: str) -> None:
        self._message_text = text
        if text:
            self.lbl_msg.setText(text)
            self.stack.setCurrentWidget(self.msg_page)
        else:
            self.stack.setCurrentWidget(self.plot)

    def _status_text(self) -> str:
        res = self._result
        if res is None or res.error:
            return ""
        m = res.n_runs
        s = (f"{res.n_cells} cell{'s' if res.n_cells != 1 else ''} from {m} "
             f"movie{'s' if m != 1 else ''}")
        r = next(((mm, rr) for _g, mm, rr, _p, _n in res.corr if np.isfinite(rr)), None)
        if r is not None:
            s = f"{'ρ' if r[0] == 'spearman' else 'r'} = {r[1]:.2f} · " + s
        return s

    def _set_status(self) -> None:
        s = self._status_text()
        if self._loading and self._runs:
            s = (s + " " if s else "") + f"(loading {self._loading} more…)"
        self.lbl_info.setText(s)

    def settle(self) -> None:
        """4.4: draw now if a change is still waiting to be drawn (the graph and
        result() then are what the rows say)."""
        if self._draw_timer.isActive() or (self._result is None and self._spec is not None):
            self.redraw()

    def redraw(self) -> None:
        self._draw_timer.stop()
        s = self._spec
        pi = self.plot.getPlotItem()
        t0 = time.perf_counter()
        if s is None:
            self._show_message(self._empty_message())
            return
        res = G.compute(self._runs, s, run_colours=self._run_colours)
        t1 = time.perf_counter()
        self._result = res
        pi.clear()
        if self._bar is not None:
            try:
                pi.layout.removeItem(self._bar)
            except Exception:                                  # noqa: BLE001
                pass
            self._bar.hide()
            self._bar = None
        self._pts = (np.zeros(0), np.zeros(0), [])
        self._raw = (np.zeros(0), np.zeros(0))
        msg = self._empty_message() or (res.error or "")
        self._show_message(msg)
        self.lbl_read.setText(self._note or HINT)
        if msg:
            self.lbl_info.setText("")
            self.lbl_info.setToolTip("")
            self._set_status()
            self._after_draw(t0, t1)
            return
        lx, ly = s.log_x, s.log_y
        fx = _log if lx else (lambda v: np.asarray(v, float))
        fy = _log if ly else (lambda v: np.asarray(v, float))
        for ax, on in (("bottom", lx), ("left", ly)):
            try:
                pi.getAxis(ax).setLogMode(on)
            except TypeError:
                pi.getAxis(ax).setLogMode(on, on)
        pi.setLabel("bottom", res.x_label)
        pi.setLabel("left", res.y_label)
        brushes: Dict[str, object] = {}

        def brush(c):
            b = brushes.get(c)
            if b is None:
                b = brushes[c] = pg.mkBrush(c)
            return b
        shape = res.shape
        if s.show_cells and res.cells:
            if shape in ("traces",) or (shape == "pairs" and s.pairs == "trajectories"):
                by_col: Dict[str, List] = {}
                for c in res.cells:
                    by_col.setdefault(c.colour, []).append(c)
                width = 1.0 if len(res.cells) > 40 else 1.4
                for col, cs in by_col.items():
                    xs = np.concatenate([np.append(fx(c.x), np.nan) for c in cs])
                    ys = np.concatenate([np.append(fy(c.y), np.nan) for c in cs])
                    pen = pg.mkPen(col, width=width)
                    if shape == "traces" and (s.show_mean and res.groups):
                        q = pg.mkColor(col)
                        q.setAlpha(110)
                        pen = pg.mkPen(q, width=width)
                    pi.addItem(pg.PlotDataItem(xs, ys, pen=pen, connect="finite"))
            else:
                xs = np.concatenate([fx(c.x) for c in res.cells])
                ys = np.concatenate([fy(c.y) for c in res.cells])
                cols: List[str] = []
                for c in res.cells:
                    cols += c.colours if c.colours is not None else [c.colour] * len(c.x)
                ok = np.isfinite(xs) & np.isfinite(ys)
                size = 7 if shape != "pairs" else 5
                pi.addItem(pg.ScatterPlotItem(xs[ok], ys[ok], size=size, pen=pg.mkPen(None),
                                              brush=[brush(cl) for cl, k in zip(cols, ok) if k]))
            px, py, meta = res.points()
            self._pts = (fx(px), fy(py), meta)
            self._raw = (px, py)
        if s.show_mean or not s.show_cells:
            for g in res.groups:
                gx, gy = fx(g.x), fy(g.y)
                lo, hi = fy(g.y - g.yerr), fy(g.y + g.yerr)
                if shape == "traces":
                    if s.error != "none" and len(g.x) > 1:
                        c1 = pg.PlotDataItem(gx, lo, pen=pg.mkPen(None), connect="finite")
                        c2 = pg.PlotDataItem(gx, hi, pen=pg.mkPen(None), connect="finite")
                        fc = pg.mkColor(g.colour)
                        fc.setAlpha(60)
                        pi.addItem(c1)
                        pi.addItem(c2)
                        pi.addItem(pg.FillBetweenItem(c1, c2, brush=pg.mkBrush(fc)))
                    pi.addItem(pg.PlotDataItem(gx, gy, pen=pg.mkPen(g.colour, width=3),
                                               name=g.label, connect="finite"))
                else:
                    if shape == "pairs":         # the mean trajectory: a line, no bars
                        pi.addItem(pg.PlotDataItem(gx, gy, pen=pg.mkPen(g.colour, width=3),
                                                   symbol="o", symbolSize=5,
                                                   symbolBrush=g.colour, symbolPen=None,
                                                   name=g.label, connect="finite"))
                        continue
                    sym = "s" if g.kind == "marker" else "o"
                    pen = pg.mkPen(g.colour, width=2.4) if g.kind == "line" else None
                    if s.error != "none":
                        ex = g.xerr if len(g.xerr) == len(g.x) else np.zeros(len(g.x))
                        okk = np.isfinite(gx) & np.isfinite(gy)
                        pi.addItem(pg.ErrorBarItem(
                            x=gx[okk], y=gy[okk], top=(hi - gy)[okk], bottom=(gy - lo)[okk],
                            left=(gx - fx(g.x - ex))[okk],
                            right=(fx(g.x + ex) - gx)[okk], beam=0,
                            pen=pg.mkPen(g.colour, width=1.6)))
                    pi.addItem(pg.PlotDataItem(gx, gy, pen=pen, symbol=sym, symbolSize=12,
                                               symbolBrush=g.colour,
                                               symbolPen=pg.mkPen("k", width=1),
                                               name=g.label, connect="finite"))
        if res.colour_range is not None:
            self._colour_bar(res)
        full = []
        for g, m, r, p, n in res.corr:
            if np.isfinite(r):
                sym = 'ρ' if m == 'spearman' else 'r'
                full.append(f"{sym} = {r:.2f} (n = {n}"
                            + (f", p = {p:.2g}" if np.isfinite(p) else "") + ")"
                            + ("" if g in ("All cells",) or len(res.corr) == 1 else f" {g}"))
        c = res.counts
        if c is not None:
            full.append(f"{c.n_final} of {c.n_all} cells plotted (the rules keep the rest out)"
                        if c.n_final != c.n_all else f"All {c.n_all} cells plotted")
        notes = ([self._note] if self._note else []) + list(res.notes)
        self._set_status()
        self.lbl_info.setToolTip("<br>".join(full + notes))
        if notes:
            self.lbl_read.setText(notes[0] + (f"  (+{len(notes) - 1} more - hover the count)"
                                              if len(notes) > 1 else ""))
        self._after_draw(t0, t1)

    def _after_draw(self, t0: float, t1: float) -> None:
        self.fit()
        self._update_counts()
        self.last_compute_ms = (t1 - t0) * 1000
        self.last_draw_ms = (time.perf_counter() - t0) * 1000

    def _colour_bar(self, res: G.Result) -> None:
        lo, hi = res.colour_range
        if not (np.isfinite(lo) and np.isfinite(hi)):
            return
        pos = np.array([p for p, _c in G._RAMP])
        cols = np.array([c for _p, c in G._RAMP], dtype=np.ubyte)
        cmap = pg.ColorMap(pos, cols)
        try:
            bar = pg.ColorBarItem(values=(lo, hi if hi > lo else lo + 1), colorMap=cmap,
                                  interactive=False, label=_short_label(res.z_label), width=12)
            self.plot.getPlotItem().layout.addItem(bar, 2, 5)
            self._bar = bar
        except Exception:                                      # noqa: BLE001
            self._bar = None

    # ================================================================== hover / click
    def _nearest(self, scene_pos, max_px: float = 9.0):
        xs, ys, meta = self._pts
        if not len(xs):
            return None
        vb = self.plot.getPlotItem().getViewBox()
        if not vb.sceneBoundingRect().contains(scene_pos):
            return None
        p = vb.mapSceneToView(scene_pos)
        pw, ph = vb.viewPixelSize()
        if pw <= 0 or ph <= 0:
            return None
        d = ((xs - p.x()) / pw) ** 2 + ((ys - p.y()) / ph) ** 2
        d = np.where(np.isfinite(d), d, np.inf)
        i = int(np.argmin(d))
        if d[i] > max_px ** 2:
            return None
        return i

    def _hover(self, pos) -> None:
        i = self._nearest(pos)
        if i is None or self._result is None:
            return
        res = self._result
        key, name, k, t = self._pts[2][i]
        x, y = self._raw[0][i], self._raw[1][i]
        tt = ""
        if np.isfinite(t) and res.shape in ("traces", "pairs"):
            run = next((r for r in self._runs if r.key == key), None)
            tt = f", at {t:g} {'min' if run is None or run.minutes else 'T'}"
        c = next((c for c in res.cells if c.run == key and c.k == k), None)
        zz = ""
        if res.z is not None and c is not None and len(c.z) == 1:
            zz = f", Z = {_fmt(c.z[0])}"
        self.lbl_read.setText(f"Cell {k + 1}" + (f" ({name})" if len(self._runs) > 1 else "") +
                              f": X = {_fmt(x)}, Y = {_fmt(y)}{zz}{tt}")

    def _clicked(self, ev) -> None:
        i = self._nearest(ev.scenePos())
        if i is None:
            return
        key, _name, k, _t = self._pts[2][i]
        self.cell_clicked.emit(str(key), int(k))

    # ================================================================== export
    def _export_ask(self, what: str) -> None:
        from PySide6.QtWidgets import QFileDialog
        if what == "picture":
            filters = "PNG picture (*.png);;SVG picture (*.svg)"
            title, start = "Save the picture", str(Path.home() / "graph.png")
        else:
            filters = ("Excel table (*.xlsx);;CSV table (*.csv);;"
                       "Prism file, with the graph made (*.prism)")
            title, start = "Export the table", str(Path.home() / "graph.xlsx")
        path, chosen = QFileDialog.getSaveFileName(self, title, start, filters)
        if not path:
            return
        ext = Path(path).suffix.lower()
        allowed = (".png", ".svg") if what == "picture" else (".xlsx", ".csv", ".prism")
        if ext not in allowed:
            ext = ".svg" if "svg" in chosen.lower() else ".csv" if "csv" in chosen.lower() \
                else ".prism" if "prism" in chosen.lower() else allowed[0]
            path += ext
        self.export_in_background(path, "picture" if what == "picture" else
                                  "prism" if ext == ".prism" else "table")

    def _png_bytes(self) -> bytes:
        """The plot as shown, as PNG bytes (2x pixels). Window thread only."""
        import pyqtgraph.exporters as EX
        ex = EX.ImageExporter(self.plot.getPlotItem())
        ex.parameters()["width"] = int(max(800, self.plot.width() * 2))
        img = ex.export(toBytes=True)
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        return bytes(ba)

    def export_work(self, path, kind: str = ""):
        """4.4: everything an export needs, taken NOW (window thread): returns
        work() -> the path written, which may run in a background thread (it touches
        no widget; the graph may change meanwhile). kind: 'picture' (.png as shown,
        .svg / .pdf drawn by matplotlib), 'table' (.xlsx / .csv) or 'prism' (.prism
        with the graph made); '' = by the file's ending. export_image / export_table /
        export_prism run the same work at once, so both ways write the same file.
        path_guard (set by Compare's view mode): path -> why a file must not go there
        ('' = fine); a refused path raises ValueError."""
        from ..safety import new_output_file
        guard = getattr(self, "path_guard", None)
        why = guard(path) if guard is not None else ""
        if why:
            raise ValueError(why)
        p = Path(path)
        ext = p.suffix.lower()
        if not kind:
            kind = "prism" if ext == ".prism" else "table" if ext in (".xlsx", ".csv") \
                else "picture"
        if kind == "picture":
            if ext in (".svg", ".pdf"):
                if self._result is None:
                    self.redraw()
                res, spec, title = self._result, self._spec, self.sentence()
                return lambda: G.save_figure(p, res, spec, title=title)
            data = self._png_bytes()

            def write_png() -> str:
                with new_output_file(p.with_suffix(".png")) as (used, stream):
                    stream.write(data)
                return str(used)
            return write_png
        G.warm_up()                                  # p values in the header
        self.redraw()
        res, spec, sentence = self._result, self._spec, self.sentence()
        if kind == "prism":
            return lambda: G.save_prism(p, sentence, spec, res)
        return lambda: G.save_table(path, sentence, spec, res)

    def export_image(self, path) -> str:
        """.png: the plot as shown (2x pixels); .svg / .pdf: the same graph drawn by
        matplotlib with the text kept as text (pyqtgraph's own SVG export fails on
        these plots). Never overwrites (adds _2 ...)."""
        return self.export_work(path, "picture")()

    def export_table(self, path) -> str:
        return self.export_work(path, "table")()

    def export_prism(self, path) -> str:
        """4.4: the graph as a .prism file with the graph made (graphbuilder.save_prism)."""
        return self.export_work(path, "prism")()

    def export_in_background(self, path, kind: str = "", on_done=None):
        """4.4: write the export in a background job (the task list shows it; the
        window keeps working; closing the window or the program does not lose it).
        The line under the graph says 'Saving…', then 'Saved: <file>' or, in plain
        words, why it could not be saved. on_done(task) hears of the end (window
        thread). Returns the task (None: there was nothing to export)."""
        from .. import tasks as TK
        from ..safety import error_text, plain_path
        try:
            work = self.export_work(path, kind)
        except Exception as e:                                     # noqa: BLE001
            self.lbl_read.setText(f"Could not save: {error_text(e)}")
            return None
        TK.qt_bridge()                               # the end is heard in the window thread
        name = Path(path).name

        def done(t) -> None:
            try:
                if t.state == TK.DONE:
                    self.lbl_read.setText(f"Saved: {plain_path(str(t.result))}")
                elif t.state == TK.FAILED:
                    self.lbl_read.setText(f"Could not save {name}: {t.error}")
            except RuntimeError:                     # the panel is gone
                pass
            if on_done is not None:
                on_done(t)
        self.lbl_read.setText(f"Saving {name} in the background…")
        return TK.center().submit("export", f"Graph {name}", lambda _report, _cancel: work(),
                                  on_done=done, data={"folder": str(Path(path).parent),
                                                      "path": str(path)})


# ====================================================================== helpers
def _log(v) -> np.ndarray:
    v = np.asarray(v, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(v > 0, np.log10(np.where(v > 0, v, 1.0)), np.nan)


def _fmt(v) -> str:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "?"
    if not np.isfinite(v):
        return "-"
    a = abs(v)
    return f"{v:.4g}" if a == 0 or 1e-3 <= a < 1e6 else f"{v:.3e}"


def _short_label(text: str, n: int = 40) -> str:
    return text if len(text) <= n else text[:n - 2] + "…"


def _readable_ticks(axis) -> None:
    """4.0 integration: tick labels as '101k', '2.8M' instead of '1.01e+05' (log axes
    keep pyqtgraph's own labels)."""
    orig = axis.tickStrings

    def strings(values, scale, spacing):
        if getattr(axis, "logMode", False):
            return orig(values, scale, spacing)
        vals = [v * scale for v in values]
        if vals and max(abs(v) for v in vals) < 1e4:
            return orig(values, scale, spacing)
        return [G.human(v) for v in vals]
    axis.tickStrings = strings


def default_spec(runs: Sequence[G.RunData]) -> G.GraphSpec:
    """F/F0 of the first channel in the first compartment vs Time - of what every movie
    has (the caller can set_spec its own)."""
    comps, chans = G.common_options(runs)
    comps = comps or ["nucleus"]
    ch = chans[0] if chans else "GFP"
    # 4.0 integration: several runs against Time - hundreds of thin per-cell lines blur
    # into one colour, so the mean +- SD of each run is the default (per-cell lines:
    # Options); one run keeps its per-cell lines
    many = len(runs) > 1
    return G.GraphSpec(y=G.Quantity(comp=comps[0], chan=ch, measure="ff0"),
                       show_cells=not many, split="run" if many else "pool")
