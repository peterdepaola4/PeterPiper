"""
The trace panel beside the image - the place to include / exclude cells, and
to choose how the graph will look when it is exported.

    View          'Check cells' = every cell in its own colour (the same as its
                  outline in the image), excluded ones light grey, blue = mean of
                  the included, shaded = SEM - for deciding which cells to keep.
                  'As exported' = the graph exactly as the PNG / SVG will look:
                  the INCLUDED cells only, in your graph style (Look, error type,
                  colours, titles, axis ranges, font size). A Prism (.prism) file
                  gets the same data, titles and look; choices marked * are things
                  Prism cannot draw (the .prism file gets the closest Prism look,
                  graphstyle.prism_look) and a note under the controls says so
                  whenever the look shown has one. 'Save this graph...' writes it
                  as files.
    Cell list     tick / untick 'Include' for each cell; click a row to find the
                  cell (its trace turns orange, its outline is highlighted).
                  4.1: 'x bg' = each channel of the quantity shown at the baseline,
                  cell mean / background mean; below the flag (measure.low_bg) it
                  reads 'low' in the theme's warning colour - a FLAG only, every
                  value is still drawn, averaged and exported (low_cells,
                  flag_texts, set_low_bg)
    Plot          scroll = zoom, drag = move, 'Zoom box' = drag a rectangle,
                  'Reset zoom' = fit everything (or your fixed axis ranges);
                  hover a line to read its value; click a line to select its
                  cell, double-click to include / exclude it; click anywhere
                  else to jump the image to that time
    Orange line   the timepoint shown in the image (follows the slider / Play)
    Baseline      4.0: the baseline timepoint (F0 / R0: time 0) is chosen right
                  above the cell list (baseline_changed, 0-based); 'Undo' beside
                  Include all / Exclude all asks the window to take back the
                  last change (undo_requested; set_undo_enabled)
    Fit           4.0: the plot always fits what is drawn - on every change of
                  quantity, view, compartment, baseline, 'Mean only', 'Hide
                  excluded' and on resize - unless you zoomed yourself (wheel,
                  drag, Zoom box): your zoom stays until the graph changes

Every value is background-subtracted. Means, SEM, SD and 95% CI come from
graphstyle.stats - the same numbers as the exported graphs and tables.
"""
from __future__ import annotations

import html
import textwrap
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QMetaMethod, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QColorDialog,
                               QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSizePolicy, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import graphstyle as GS
from ..config import Experiment
from ..graphstyle import GraphStyle
from ..measure import Measurements
from . import widgets as W
from .widgets import cell_colour, cell_pen_style

EXCLUDED = QColor(200, 200, 200, 150)
HILITE = QColor(255, 140, 0)
MEAN = QColor(0, 90, 220)

VIEW_CHECK = "check"
VIEW_EXPORTED = "exported"
VIEW_TEXT = {VIEW_CHECK: "Check cells", VIEW_EXPORTED: "As exported"}
CUSTOM = "Custom (your own look)"
PRISM_ITEM = "Load look from a Prism file..."
ERROR_TEXT = {"SEM": "SEM", "SD": "SD", "95% CI": "95% CI", "none": "None"}
ERROR_STYLE_TEXT = {"bars": "error bars", "band": "shaded band"}
SYMBOL_TEXT = {"circle": "Circle", "square": "Square", "triangle": "Triangle",
               "diamond": "Diamond", "none": "None (line only)"}
RANGE_FIELDS = ("x_min", "x_max", "y_min", "y_max", "font_pt", "show_cells", "show_mean",
                "error", "error_style")
PX = GS.PX_PER_PT
COL_XBG, COL_NOTE = 2, 3                 # 4.1: the cell list's 'x bg' and 'Note' columns
XBG_ROLE = Qt.UserRole + 1               # 4.1: the lowest multiple (for sorting)
XBG_TIP = ("x bg = how many times brighter the cell is than the background region: the "
           "cell's mean / the background's mean (same channel, at the baseline timepoint), "
           "for each channel of the quantity shown. 'low' (warning colour) = below the flag "
           "set under 'Low vs background' on Track & check (1.5x unless you changed it). A "
           "flag only: low cells are still measured, graphed and exported - only your ticks "
           "include or exclude a cell. Hover a cell's value for the exact numbers.")
# 4.5: a click on a column's title puts the whole list in order (a second click: the other
# way round). Only the ROWS move - the cells keep their numbers, colours and values, and
# no file changes. The choice is told to the window (sort_changed) and remembered.
HEADERS = ("Include", "Cell", "x bg", "Note")
SORT_CELL, SORT_XBG, SORT_INC, SORT_NOTE = "cell", "xbg", "include", "note"
SORT_COLS = {0: SORT_INC, 1: SORT_CELL, COL_XBG: SORT_XBG, COL_NOTE: SORT_NOTE}
SORT_DEFAULT = SORT_XBG                  # the brightest over background first
SORT_WORDS = {SORT_CELL: ("by cell number - the order the cells were picked",
                          "the last cell first"),
              SORT_XBG: ("the brightest over background first", "the dimmest first"),
              SORT_INC: ("the included cells first", "the excluded cells first"),
              SORT_NOTE: ("the cells with a note first", "the notes from Z to A")}
SORT_ARROW = {SORT_CELL: "▲▼", SORT_XBG: "▼▲", SORT_INC: "▼▲", SORT_NOTE: "▲▼"}
BEST_ONE_IN = 3                          # green = the brightest 1 in 3 (of the cells not low)
BEST_FROM = 3                            # fewer cells than this: none is called 'best'
XBG_SORT_TIP = ("With two channels a cell counts by its weaker one (a ratio is only as good "
                "as its dimmer channel). Green = the brightest third of the list that way, "
                "never a 'low' cell - a quick hint, not a rule.")
BELOW_TEXT = "Exclude all cells below this"


def sort_text(key: str, flip: bool) -> str:
    """'xbg' / 'xbg-' (the other way round) - how the order is remembered."""
    return f"{key}{'-' if flip else ''}"


def sort_parts(text) -> Tuple[str, bool]:
    """(column key, the other way round?) from sort_text; anything else = the default."""
    s = str(text or "").strip()
    key, flip = (s[:-1], True) if s.endswith("-") else (s, False)
    return (key, flip) if key in SORT_WORDS else (SORT_DEFAULT, False)


def _qt_family() -> str:
    """Arial when installed (as in the PNG / Prism), else the app's own font."""
    try:
        if GS.FONT_FAMILY in QFontDatabase.families():
            return GS.FONT_FAMILY
    except Exception:                               # noqa: BLE001
        pass
    return QFont().family()


def prism_mark(fields: Sequence[str], tip: str) -> Tuple[str, str]:
    """(' *' or '', tooltip) - says honestly whether Prism gets this choice."""
    sup = [GS.prism_support(f) for f in fields]
    if any(s == "no" for s in sup):
        notes = [GS.PRISM_FIELD_NOTE.get(f, "Not in the .prism file") for f in fields
                 if GS.prism_support(f) == "no"]
        return " *", f"{tip}\n\n* " + ". ".join(dict.fromkeys(notes)) + "."
    if any(s == "template" for s in sup):
        return "", f"{tip}\n\nPrism: comes from the matching Prism template."
    return "", f"{tip}\n\nPrism: written into the .prism file too."


# ---- "Load look from a Prism file..." (V2.4)
_KEPT_WORDS = {"show_mean": "show the mean", "baseline_line": "dashed line at time 0",
               "legend": "key", "width_in": "saved width", "height_in": "saved height"}
PRISM_LOOK_TIP = ("Open a .prism file you styled in GraphPad Prism (best: one PeterPiper wrote, "
                  "changed in Prism and saved) - the live graph takes on its look: error type, "
                  "colours, line widths, symbol, each-cell lines, axis ranges, font size and "
                  "titles. Every later export uses it too.")


def ask_prism_file(parent, folder: str = "") -> str:
    """File dialog for a .prism file ('' = cancelled)."""
    path, _f = QFileDialog.getOpenFileName(parent, "Load look from a Prism file", folder,
                                           "Prism project (*.prism)")
    return path or ""


def prism_look_from_file(path: str, current) -> Tuple[GraphStyle, str]:
    """(current look with every field the Prism file's graph gives, a plain
    message saying what was taken and what was kept). ValueError (plain text)
    when the file has no usable graph."""
    from ..prismstyle import read_style
    got, notes = read_style(path)
    cur = GS.coerce(current)
    d = cur.to_dict()
    d.update(got)
    if not cur.show_mean and not (float(got.get("mean_width", 1)) <= 0.12 + 1e-6
                                  and got.get("symbol") == "none" and got.get("error") == "none"):
        d["show_mean"] = True                     # the Prism graph shows the mean
    new = GS.GraphStyle.from_dict(d)
    kept = [w for f, w in _KEPT_WORDS.items() if f not in got]
    msg = [f"The live graph now has the look of {Path(path).name}. Every export uses it too."]
    if notes:
        msg.append("\n".join("- " + n for n in notes))
    msg.append("Kept as you had them (a .prism file does not hold them): " + ", ".join(kept) + ".")
    return new, "\n\n".join(msg)


def _colour_button(colour: str, on_click: Callable) -> QPushButton:
    b = QPushButton("")
    b.setFixedSize(34, 20)
    b.clicked.connect(on_click)
    _paint_button(b, colour)
    return b


def _paint_button(b: QPushButton, colour: str) -> None:
    b.setStyleSheet(f"QPushButton {{ background: {colour}; border: 1px solid #666; "
                    f"border-radius: 3px; }}")


class TracePanel(QWidget):
    cell_selected = Signal(int)
    include_set = Signal(int, bool)          # (cell, include?)
    include_all = Signal(bool)
    time_clicked = Signal(int)               # 0-based timepoint
    style_changed = Signal(dict)             # GraphStyle.to_dict() after you changed the look
    export_requested = Signal(str)           # 'Save graph...': the quantity shown
    view_changed = Signal(str)               # VIEW_CHECK | VIEW_EXPORTED
    baseline_changed = Signal(int)           # 4.0: the user chose this baseline (0-based)
    undo_requested = Signal()                # 4.0: 'Undo' by the cell list
    include_many = Signal(list, bool)        # 4.5: (cells, include?) - one step, one Undo
    sort_changed = Signal(str)               # 4.5: you chose this order (sort_text)

    def changeEvent(self, e) -> None:                               # noqa: N802
        """1.1: a theme change restyles the accent buttons (Check cells / Zoom box)."""
        super().changeEvent(e)
        from PySide6.QtCore import QEvent
        if e.type() in (QEvent.StyleChange, QEvent.PaletteChange) and \
                getattr(self, "_accent_btns", None) and not getattr(self, "_restyling", False):
            QTimer.singleShot(0, self._restyle_accent)

    def _restyle_accent(self) -> None:
        from . import theme as TH
        if TH._current is None:
            return
        t = TH.current()
        css = (f"QPushButton:checked {{ background: {t.accent}; color: {t.accent_text}; "
               f"border-color: {t.accent}; }}")
        self._restyling = True
        try:
            for b in self._accent_btns:
                if b.styleSheet() != css:
                    b.setStyleSheet(css)
            self._fill_flags()                     # 4.1: the theme's warning colour
        except RuntimeError:                       # the panel was closed and deleted
            pass
        finally:
            self._restyling = False

    def __init__(self, exp: Experiment, parent=None, style: Optional[dict] = None) -> None:
        super().__init__(parent)
        self.exp = exp
        self._M: Optional[Measurements] = None
        self._cells: List[int] = []
        self._order: List[int] = []          # 4.5: the cells row by row, as the list shows them
        self._sort: Tuple[str, bool] = (SORT_DEFAULT, False)
        self._inc: set = set()
        self._why: Dict[int, str] = {}
        self._sel: Optional[int] = None
        self._base = 0
        self._t = 0
        self._ref_ch = 0
        self._curves: List[Tuple[pg.PlotDataItem, int]] = []
        self._full: Optional[np.ndarray] = None
        self._x = np.zeros(0)
        self._xlabel = ""
        self._picked = False
        self._label = ""
        self._style = GS.coerce(style)
        self._view = VIEW_CHECK
        self._file = ""                      # export context: your name for the files
        self._comp = ""                      #   and the compartment label
        self._save_dir = ""
        self._title = ""
        self._errbar: Optional[pg.ErrorBarItem] = None
        self._exp_stats: Optional[Tuple[np.ndarray, ...]] = None
        self._mean = self._lo = self._hi = self._band = None
        self._family = _qt_family()
        self._user_zoom = False              # 4.0: True once you zoomed / panned yourself

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        self.header = W.wrapped_label("The traces of every cell appear here after "
                                      "Track & measure.")
        self.header.setStyleSheet("font-weight: 600;")
        lay.addWidget(self.header)

        # ---- view switch
        from . import theme as TH                  # V2.9: the theme's accent; not bold
        _acc = (TH.current().accent, TH.current().accent_text) if TH._current is not None             else ("#3d7fd6", "white")                  # (bold text was cut off)
        on_style = (f"QPushButton:checked {{ background: {_acc[0]}; color: {_acc[1]}; "
                    f"border-color: {_acc[0]}; }}")
        vrow = QWidget()
        vl = QHBoxLayout(vrow)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.addWidget(QLabel("View"))
        self._view_group = QButtonGroup(self)
        self._view_group.setExclusive(True)
        self.btn_view: Dict[str, QPushButton] = {}
        tips = {VIEW_CHECK: "Every cell in its own colour (as its outline), excluded cells "
                            "grey: for deciding which cells to keep.",
                VIEW_EXPORTED: "The graph as it will be exported: only the included cells, "
                               "in the style you choose here. The PNG / SVG look exactly "
                               "like this, and so does a Prism file, except for the few "
                               "things Prism cannot draw (marked *; a note says what the "
                               "Prism file shows instead)."}
        self._accent_btns: list = []               # 1.1: restyled when the theme changes
        for v in (VIEW_CHECK, VIEW_EXPORTED):
            b = QPushButton(VIEW_TEXT[v])
            b.setCheckable(True)
            b.setStyleSheet(on_style)
            self._accent_btns.append(b)
            b.setToolTip(tips[v])
            b.clicked.connect(lambda _c=False, v=v: self._view_clicked(v))
            self._view_group.addButton(b)
            self.btn_view[v] = b
            vl.addWidget(b)
        self.btn_view[VIEW_CHECK].setChecked(True)
        vl.addStretch(1)
        lay.addWidget(vrow)

        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("Show"))
        self.cmb_what = QComboBox()
        self.cmb_what.setMinimumWidth(160)
        self.cmb_what.currentIndexChanged.connect(lambda _i: self.refresh(reset=True))
        rl.addWidget(self.cmb_what, 1)
        self.chk_hide = QCheckBox("Hide excluded")
        self.chk_hide.toggled.connect(lambda _v: self.refresh(reset=True))
        rl.addWidget(self.chk_hide)
        self.chk_mean = QCheckBox("Mean only")
        self.chk_mean.toggled.connect(lambda _v: self.refresh(reset=True))
        rl.addWidget(self.chk_mean)
        lay.addWidget(row)

        self.style_box = self._build_style_box()
        lay.addWidget(self.style_box)

        tools = QWidget()
        tl = QHBoxLayout(tools)
        tl.setContentsMargins(0, 0, 0, 0)
        self.btn_box = QPushButton("Zoom box")
        self.btn_box.setCheckable(True)
        self.btn_box.setToolTip("On: drag a rectangle on the plot to zoom into it. "
                                "Off: drag moves the plot. The mouse wheel always zooms.")
        self.btn_box.setStyleSheet(on_style)
        self._accent_btns.append(self.btn_box)
        self.btn_box.toggled.connect(self._box_mode)
        tl.addWidget(self.btn_box)
        tl.addWidget(W.button("Reset zoom", self.reset_zoom,
                              "Show everything again (As exported: your fixed axis ranges, "
                              "if you set any in More style...). The graph also fits by "
                              "itself whenever you change what it shows."))
        self.lbl_hover = QLabel("")
        self.lbl_hover.setProperty("muted", True)
        # a long readout is cut at the panel's edge (full text in the tooltip): it
        # must never make the panel - or its dock - wider while you hover
        self.lbl_hover.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_hover.setMinimumWidth(10)
        tl.addWidget(self.lbl_hover, 1)
        lay.addWidget(tools)

        pg.setConfigOption("background", "w")
        pg.setConfigOption("foreground", "k")
        self.plot = pg.PlotWidget()
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setMenuEnabled(False)
        self.plot.setMouseEnabled(True, True)
        self.vb = self.plot.getViewBox()
        self._hover_proxy = pg.SignalProxy(self.plot.scene().sigMouseMoved, rateLimit=30,
                                           slot=self._hover)
        self.plot.scene().sigMouseClicked.connect(self._scene_click)
        self.vb.sigXRangeChanged.connect(lambda *_a: self._update_beam())
        self.vb.sigResized.connect(lambda *_a: self._update_beam())
        # 4.0: your own zoom (wheel, drag, Zoom box) is kept until the graph changes
        self.vb.sigRangeChangedManually.connect(self._zoomed_by_user)
        self.vb.sigResized.connect(lambda *_a: self._refit_later())

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(list(HEADERS))
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(COL_XBG, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(COL_NOTE, QHeaderView.Stretch)
        # 4.1: 'x bg' = each channel of the quantity shown, at the baseline: ROI mean /
        # background mean. Below the flag = 'low' (warning colour) - still measured
        xh = QTableWidgetItem("x bg")
        xh.setToolTip(XBG_TIP)
        self.table.setHorizontalHeaderItem(COL_XBG, xh)
        # 4.5: click a column's title to put the list in order; right-click a cell for
        # 'Exclude all cells below this'
        hh.setSectionsClickable(True)
        hh.setHighlightSections(False)
        hh.sectionClicked.connect(self._header_clicked)
        self._head_titles()
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        self._tip_timer = QTimer(self)                 # the hover follows the timepoint
        self._tip_timer.setSingleShot(True)
        self._tip_timer.setInterval(250)
        self._tip_timer.timeout.connect(self._fill_flags)
        self.table.itemChanged.connect(self._item_changed)
        self.table.itemSelectionChanged.connect(self._row_selected)
        self.table.setToolTip("Tick = included in the means, graphs and files. Click a row "
                              "to find the cell in the image. Click a column's title to put "
                              "the list in order; right-click a cell to exclude every cell "
                              "below it.")

        lower = QWidget()
        ll = QVBoxLayout(lower)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self._build_baseline_row())
        ll.addWidget(self.table, 1)
        from ..platforms import key_text
        self.btn_undo = W.button("Undo", self.undo_requested.emit, key_text(
                                 "Take back the last change: including / excluding cells, "
                                 "drawing, removing or changing an ROI (Ctrl+Z)."))
        self.btn_undo.setEnabled(False)
        ll.addWidget(W.row(W.button("Include all", lambda: self.include_all.emit(True)),
                           W.button("Exclude all", lambda: self.include_all.emit(False)),
                           self.btn_undo))
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.plot)
        split.addWidget(lower)
        # 4.0 integration: the cell list shows ~6 rows at 1366 x 768 (the plot fits itself)
        rh = self.table.verticalHeader().defaultSectionSize()
        self.table.setMinimumHeight(int(self.table.horizontalHeader().sizeHint().height()
                                        + 6 * rh + 4))
        split.setSizes([460, 540])
        self.split = split
        lay.addWidget(split, 1)
        self._cursor = None
        self._baseline_line = None
        self._sync_controls()
        self._show_view_controls()

    # ======================================================== 4.0 baseline
    def _build_baseline_row(self) -> QWidget:
        """'Baseline timepoint [ 5 ] (?)' - right above the cell list."""
        from PySide6.QtWidgets import QSpinBox
        from .tips import help_button, tip
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        text = ("The baseline is the timepoint every cell is compared with: F/F0 and R/R0 "
                "divide each timepoint by the value at the baseline (F0, R0), and time 0 "
                "on the x axis is the baseline. Pick a timepoint just BEFORE you add "
                "anything to the cells. The graph, the means and every export follow.")
        lab = QLabel("Baseline timepoint")
        tip(lab, text, "Baseline (F0)", "view_baseline")
        lay.addWidget(lab)
        self.sp_base = QSpinBox()
        self.sp_base.setRange(1, 1)
        self.sp_base.setKeyboardTracking(False)
        self.sp_base.valueChanged.connect(self._baseline_spun)
        tip(self.sp_base, text, "Baseline (F0)", "view_baseline")
        lay.addWidget(self.sp_base)
        self.lbl_base = QLabel("")
        self.lbl_base.setProperty("muted", True)
        lay.addWidget(self.lbl_base)
        lay.addStretch(1)
        lay.addWidget(help_button(text, "Baseline (F0)", "view_baseline"))
        return w

    def _baseline_spun(self, v: int) -> None:
        b = int(v) - 1
        if b == self._base:
            return
        self._base = b
        self._base_label()
        self.refresh(reset=True)
        self.baseline_changed.emit(b)

    def _base_label(self) -> None:
        T = self._M.n_timepoints if self._M is not None else 0
        self.lbl_base.setText(f"of {T}  (time 0)" if T else "")

    def _sync_base_spin(self) -> None:
        T = self._M.n_timepoints if self._M is not None else max(1, self._base + 1)
        self.sp_base.blockSignals(True)
        self.sp_base.setRange(1, max(1, T))
        self.sp_base.setValue(int(min(max(1, self._base + 1), max(1, T))))
        self.sp_base.blockSignals(False)
        self._base_label()

    def set_undo_enabled(self, on: bool) -> None:
        """4.0: whether there is anything to undo (the window knows)."""
        self.btn_undo.setEnabled(bool(on))

    def baseline(self) -> int:
        """The baseline timepoint shown (0-based)."""
        return int(self._base)

    # ======================================================== style controls
    def _build_style_box(self) -> QWidget:
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(3)

        # three short rows (and combo boxes that may shrink), so showing these
        # controls never makes the panel - or its dock - wider than 'Check cells'
        r1 = QHBoxLayout()
        r1.setContentsMargins(0, 0, 0, 0)
        mark, tip = prism_mark(GS.LOOK_FIELDS, "A ready-made look for the graph. Your titles, "
                                               "axis ranges and font size are kept.")
        lab = QLabel("Look" + mark)
        lab.setToolTip(tip)
        r1.addWidget(lab)
        self.cmb_look = QComboBox()
        self.cmb_look.addItems(list(GS.PRESETS) + [CUSTOM])
        # V2.4: last entry = 'Load look from a Prism file...' (an action, never kept)
        self.cmb_look.insertSeparator(self.cmb_look.count())
        self.cmb_look.addItem(PRISM_ITEM)
        self.cmb_look.setItemData(self.cmb_look.count() - 1, PRISM_LOOK_TIP, Qt.ToolTipRole)
        self.cmb_look.setToolTip(tip + "\n\nLast entry: " + PRISM_ITEM)
        self.cmb_look.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_look.setMinimumContentsLength(12)
        self.cmb_look.currentIndexChanged.connect(self._look_chosen)
        r1.addWidget(self.cmb_look, 1)
        self.btn_more = W.button("More style...", self._more_style,
                                 "Every choice: line widths, symbols, colours, titles, axis "
                                 "titles, axis ranges, font size, dashed line at time 0.")
        r1.addWidget(self.btn_more)
        bl.addLayout(r1)

        r2 = QHBoxLayout()
        r2.setContentsMargins(0, 0, 0, 0)
        mark, tip = prism_mark(["error"], "What the error bars / band show: SEM = SD / "
                                          "sqrt(n); SD = standard deviation (n - 1); 95% CI = "
                                          "mean ± t(0.975, n - 1) x SEM. n = included cells "
                                          "with a value at that time.")
        lab = QLabel("Error" + mark)
        lab.setToolTip(tip)
        r2.addWidget(lab)
        self.cmb_err = QComboBox()
        for v in GS.ERRORS:
            self.cmb_err.addItem(ERROR_TEXT[v], v)
        self.cmb_err.setToolTip(tip)
        self.cmb_err.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_err.setMinimumContentsLength(4)
        self.cmb_err.currentIndexChanged.connect(
            lambda _i: self._set_field("error", self.cmb_err.currentData()))
        r2.addWidget(self.cmb_err)
        mark, tip = prism_mark(["error_style"], "Error bars at every timepoint, or a shaded "
                                                "band around the mean.")
        self.cmb_errstyle = QComboBox()
        for v in GS.ERROR_STYLES:
            self.cmb_errstyle.addItem(ERROR_STYLE_TEXT[v] + mark, v)
        self.cmb_errstyle.setToolTip(tip)
        self.cmb_errstyle.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_errstyle.setMinimumContentsLength(7)
        self.cmb_errstyle.currentIndexChanged.connect(
            lambda _i: self._set_field("error_style", self.cmb_errstyle.currentData()))
        r2.addWidget(self.cmb_errstyle)
        mark, tip = prism_mark(["show_cells"], "Also draw each included cell as a thin line "
                                               "behind the mean.")
        self.chk_cells = QCheckBox("Each cell" + mark)
        self.chk_cells.setToolTip(tip)
        self.chk_cells.toggled.connect(lambda v: self._set_field("show_cells", bool(v)))
        mark, tip = prism_mark(["mean_colour"], "Colour of the mean line, symbols and error.")
        lab = QLabel("Mean" + mark)
        lab.setToolTip(tip)
        r2.addWidget(lab)
        self.btn_colour = _colour_button(self._style.mean_colour,
                                         lambda: self._pick_colour("mean_colour"))
        self.btn_colour.setToolTip(tip)
        r2.addWidget(self.btn_colour)
        r2.addStretch(1)
        bl.addLayout(r2)

        r3 = QHBoxLayout()
        r3.setContentsMargins(0, 0, 0, 0)
        r3.addWidget(self.chk_cells)
        r3.addStretch(1)
        self.btn_save = W.button("Save this graph...", self._save_clicked,
                                 "Save this graph (the quantity shown, included cells only): "
                                 "as a 300 dpi PNG and / or an SVG exactly as shown here, and "
                                 "as a Prism file (.prism) with the same data, titles and "
                                 "look. "
                                 "Existing files are never replaced.")
        r3.addWidget(self.btn_save)
        bl.addLayout(r3)

        # what the .prism file shows instead, whenever this look has something
        # Prism cannot draw (shaded band, hidden mean, dashed line at time 0 ...)
        self.lbl_prism = W.wrapped_label("")
        self.lbl_prism.setProperty("role", "warn")
        self.lbl_prism.setToolTip("What GraphPad Prism shows differently. Everything else "
                                  "(error type, colours, lines, symbols, each cell, titles, "
                                  "axis ranges, font size) is the same in the .prism file.")
        self.lbl_prism.setVisible(False)
        bl.addWidget(self.lbl_prism)
        return box

    def prism_warnings(self) -> List[str]:
        """Plain-language notes on what the .prism file shows differently from the
        look shown now (graphstyle.prism_look); [] = Prism draws the same."""
        return GS.prism_look(self._style)[1]

    def _sync_prism_note(self) -> None:
        warn = self.prism_warnings()
        self.lbl_prism.setText(("Prism file: " + " ".join(warn)) if warn else "")
        self.lbl_prism.setVisible(bool(warn))

    def _sync_controls(self) -> None:
        """Show the current style in the compact controls (no signals)."""
        st = self._style
        ws = (self.cmb_look, self.cmb_err, self.cmb_errstyle, self.chk_cells)
        for w in ws:
            w.blockSignals(True)
        name = GS.preset_name(st) or CUSTOM
        self.cmb_look.setCurrentIndex(max(0, self.cmb_look.findText(name)))
        self.cmb_err.setCurrentIndex(max(0, self.cmb_err.findData(st.error)))
        self.cmb_errstyle.setCurrentIndex(max(0, self.cmb_errstyle.findData(st.error_style)))
        self.cmb_errstyle.setEnabled(st.error != "none" and st.show_mean)
        self.cmb_err.setEnabled(st.show_mean)
        self.chk_cells.setChecked(st.show_cells)
        for w in ws:
            w.blockSignals(False)
        _paint_button(self.btn_colour, st.mean_colour)
        self._sync_prism_note()

    def _show_view_controls(self) -> None:
        ex = self._view == VIEW_EXPORTED
        self.style_box.setVisible(ex)
        self.chk_hide.setVisible(not ex)
        self.chk_mean.setVisible(not ex)

    def _look_chosen(self, _i: int) -> None:
        name = self.cmb_look.currentText()
        if name == PRISM_ITEM:
            self._sync_controls()                 # back to the look shown now
            QTimer.singleShot(0, self._prism_look_clicked)
            return
        if name in GS.PRESETS:
            self._change_style(GS.apply_preset(self._style, name))

    def _set_field(self, name: str, value) -> None:
        if getattr(self._style, name) == value:
            return
        self._change_style(GS.GraphStyle.from_dict({**self._style.to_dict(), name: value}))

    def _pick_colour(self, name: str) -> None:
        c = QColorDialog.getColor(QColor(getattr(self._style, name)), self,
                                  "Mean colour" if name == "mean_colour" else "Cell colour")
        if c.isValid():
            self._set_field(name, c.name().upper())

    def _change_style(self, new: GraphStyle, emit: bool = True) -> None:
        old, self._style = self._style, GS.coerce(new)
        self._sync_controls()
        if self._view == VIEW_EXPORTED:
            self.refresh(reset=any(getattr(old, f) != getattr(self._style, f)
                                   for f in RANGE_FIELDS))
        if emit and old != self._style:
            self.style_changed.emit(self._style.to_dict())

    def _more_style(self) -> None:
        old = self._style
        dlg = StyleDialog(self._style, self._xlabel or "Time from baseline (min)",
                          GS.quantity_title(self.current_quantity()) or "the quantity", self)
        dlg.changed.connect(lambda d: self._change_style(GraphStyle.from_dict(d), emit=False))
        if dlg.exec() == QDialog.Accepted:
            self._style = old                     # so the change is seen and announced
            self._change_style(dlg.result_style())
        else:
            self._change_style(old, emit=False)

    def _prism_look_clicked(self) -> None:
        folder = self._save_dir or self.exp.out_dir or str(Path(self.exp.nd2_path or ".").parent)
        path = ask_prism_file(self, folder)
        if path:
            self.load_prism_look(path)

    def load_prism_look(self, path: str, quiet: bool = False) -> bool:
        """Read the look of a .prism file into the live graph (set_style +
        style_changed, so the settings and the autosave follow). False and a
        plain message when the file cannot be used."""
        try:
            new, msg = prism_look_from_file(path, self._style)
        except ValueError as e:
            if not quiet:
                QMessageBox.warning(self, "Load look from a Prism file", str(e))
            return False
        self._change_style(new)
        if not quiet:
            QMessageBox.information(self, "Load look from a Prism file", msg)
        return True

    def _save_clicked(self) -> None:
        q = self.current_quantity()
        if self.isSignalConnected(QMetaMethod.fromSignal(self.export_requested)):
            self.export_requested.emit(q)
            return
        if self._full is None:
            return
        base = "_".join(p for p in (self._file, self._comp or self._label,
                                    GS.quantity_title(q)) if p)
        name = "".join(ch if ch.isalnum() or ch in "-_. ()" else "-" for ch in base) or "graph"
        folder = self._save_dir or self.exp.out_dir or str(Path(self.exp.nd2_path or ".").parent)
        path, _f = QFileDialog.getSaveFileName(
            self, "Save graph", str(Path(folder) / f"{name}.png"),
            "PNG image, 300 dpi (*.png);;SVG drawing (*.svg);;PDF (*.pdf)",
            options=QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        try:
            used = self.save_graph(path)
        except (OSError, ValueError) as e:
            from ..safety import error_text
            QMessageBox.warning(self, "Save graph", f"The graph could not be saved:\n"
                                                    f"{error_text(e)}")
            return
        QMessageBox.information(self, "Save graph", f"Saved:\n{used}")

    # ================================================================ public
    def view(self) -> str:
        return self._view

    def set_view(self, view: str) -> None:
        view = VIEW_EXPORTED if view == VIEW_EXPORTED else VIEW_CHECK
        self.btn_view[view].setChecked(True)
        if view == self._view:
            return
        self._view = view
        self._show_view_controls()
        self.refresh(reset=True)

    def _view_clicked(self, view: str) -> None:
        if view != self._view:
            self.set_view(view)
            self.view_changed.emit(view)

    def set_style(self, style: Optional[dict]) -> None:
        """Use this graph style (a GraphStyle dict; {} / None = the defaults)."""
        self._change_style(GS.coerce(style).copy(), emit=False)

    def style(self) -> dict:
        return self._style.to_dict()

    def set_export_context(self, file_stem: str, comp_label: str, folder: str = "") -> None:
        """The names the export will use ({file} and {comp} in the title), and
        where 'Save graph...' starts."""
        self._file, self._comp = str(file_stem or ""), str(comp_label or "")
        if folder:
            self._save_dir = str(folder)
        if self._view == VIEW_EXPORTED:
            self.refresh()

    def current_quantity(self) -> str:
        """The quantity shown, e.g. 'R/R0 - GFP/Cy5'."""
        return self.cmb_what.currentText()

    def _included(self) -> List[int]:
        return [k for k in self._cells if k in self._inc]

    def current_series(self) -> Tuple[np.ndarray, np.ndarray, List[str], str, str]:
        """(x, y of the INCLUDED cells (T x n), cell names, automatic x title,
        automatic y title) - exactly what 'As exported' and the PNG draw."""
        if self._full is None:
            return np.zeros(0), np.zeros((0, 0)), [], "", ""
        inc = self._included()
        return (self._x.copy(), self._full[:, inc].copy(), [f"Cell_{k + 1}" for k in inc],
                self._xlabel, GS.quantity_title(self.current_quantity()))

    def current_title(self) -> str:
        return GS.title_text(self._style, self._file, self._comp or self._label,
                             GS.quantity_title(self.current_quantity()), len(self._included()))

    def save_graph(self, path, fmt: Optional[str] = None) -> str:
        """Write the 'As exported' graph (PNG 300 dpi / SVG / PDF). Never
        overwrites; returns the path written."""
        x, y, names, xl, yl = self.current_series()
        return GS.save_figure(path, x, y, names, self._style, xl, yl, self.current_title(),
                              fmt=fmt)

    # ================================================================ data
    def set_data(self, M: Measurements, cells: Sequence[int], included: Sequence[int],
                 why: Dict[int, str], label: str, base: int, ref_channel: int,
                 prefer: Sequence[str] = ()) -> None:
        self._M = M
        self._cells = list(cells)
        self._inc = set(included)
        self._why = dict(why)
        self._base = int(base)
        self._ref_ch = int(ref_channel)
        self._label = label
        keep = self.cmb_what.currentText()
        names = list(self._quantities().keys())
        if not keep or keep not in names:      # open on your key quantity (R/R0 GFP/Cy5)
            keep = next((n for n in prefer if n in names), None) or next(
                (n for n in names if n.startswith("F/F0") and
                 n.endswith(M.channels[min(self._ref_ch, M.n_channels - 1)])), names[0])
        self.cmb_what.blockSignals(True)
        self.cmb_what.clear()
        self.cmb_what.addItems(names)
        self.cmb_what.setCurrentIndex(max(0, self.cmb_what.findText(keep)))
        self.cmb_what.blockSignals(False)
        self._sync_base_spin()
        self._fill_table()
        self.refresh(reset=True)

    def set_included(self, included: Sequence[int], why: Dict[int, str]) -> None:
        self._inc = set(included)
        self._why = dict(why)
        self._fill_table(resort=False)             # 4.5: a row you tick stays where it is
        if self.chk_hide.isChecked() or self._view == VIEW_EXPORTED:
            QTimer.singleShot(0, self.refresh)
            return
        self._restyle()
        self._update_mean()
        self._update_header()
        if not self._user_zoom:                    # 4.0: still fits the included cells
            self.reset_zoom()

    def set_baseline(self, base: int) -> None:
        """The baseline timepoint (0-based) - from the window (no baseline_changed)."""
        self._base = int(base)
        self._sync_base_spin()
        self.refresh(reset=True)

    def set_time(self, t: int) -> None:
        self._t = int(t)
        if self._cursor is not None and self._x.size:
            self._cursor.setPos(float(self._x[min(self._t, self._x.size - 1)]))
        if self._M is not None and self._cells:
            self._tip_timer.start()                # 4.1: the x bg hover shows this timepoint

    def set_low_bg(self, k: float) -> None:
        """4.1: the 'Flag cells below [k] x background' level changed (the window sets
        measure.set_low_bg first): the x bg column and the header follow."""
        from ..measure import set_low_bg
        set_low_bg(k)
        self._fill_flags()
        self._update_header()

    def select(self, k: Optional[int]) -> None:
        self._sel = k
        self._restyle()
        if k is not None and k in self._order:
            row = self._order.index(k)
            self.table.blockSignals(True)
            self.table.selectRow(row)
            self.table.blockSignals(False)
            self.table.scrollToItem(self.table.item(row, 0))

    def clear(self, text: str = "") -> None:
        self._M, self._cells, self._inc, self._curves = None, [], set(), []
        self._order = []
        self._full = None
        self._errbar = self._exp_stats = None
        self._mean = self._lo = self._hi = self._band = None
        self.plot.clear()
        self._cursor = self._baseline_line = None
        self._user_zoom = False
        self.plot.setTitle("")
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.blockSignals(False)
        self._set_header(text or "The traces of every cell appear here after "
                                    "Track & measure.")
        self.lbl_hover.setText("")

    def _quantities(self) -> Dict[str, Callable[[int], Tuple[np.ndarray, str]]]:
        M = self._M
        out: Dict[str, Callable] = {}
        if M is None:
            return out
        bs = M.bg_subtracted()
        for c, ch in enumerate(M.channels):
            out[f"F/F0 - {ch}"] = lambda b, c=c, ch=ch: (M.ff0(c, b), f"{ch} F/F0")
        for a, b_ in M.channel_pairs():
            na, nb = M.channels[a], M.channels[b_]
            out[f"R/R0 - {na}/{nb}"] = lambda b, a=a, b_=b_, na=na, nb=nb: (
                M.rr0(a, b_, b), f"{na}/{nb} R/R0")
        for a, b_ in M.channel_pairs():
            na, nb = M.channels[a], M.channels[b_]
            out[f"Ratio - {na}/{nb}"] = lambda b, a=a, b_=b_, na=na, nb=nb: (
                M.ratio(a, b_), f"{na}/{nb}")
        for c, ch in enumerate(M.channels):
            out[f"Intensity - {ch}"] = lambda b, c=c, ch=ch: (bs[:, c, :], f"{ch} (counts - background)")
        return out

    # ============================================================== drawing
    def refresh(self, reset: bool = False) -> None:
        if self._M is None:
            return
        q = self._quantities()
        name = self.cmb_what.currentText() or next(iter(q))
        if name not in q:
            return
        T = self._M.n_timepoints
        b = int(np.clip(self._base, 0, T - 1))
        self._full, ylabel = q[name](b)
        self._x, xlabel = self.exp.time_axis(T, b)
        self._xlabel = xlabel
        if reset:                                  # 4.0: the graph changed - it fits again
            self._user_zoom = False
        keep_range = None if (reset or not self._user_zoom) else self.vb.viewRange()
        self.plot.clear()
        self._curves = []
        self._errbar = self._exp_stats = None
        self._mean = self._lo = self._hi = self._band = None
        self._baseline_line = None
        if self._view == VIEW_EXPORTED:
            self._draw_exported(name)
        else:
            self._draw_check(name, xlabel, ylabel)
        self._cursor = pg.InfiniteLine(pos=float(self._x[min(self._t, T - 1)]), angle=90,
                                       pen=pg.mkPen(HILITE, width=1.6, style=Qt.DotLine))
        self._cursor.setZValue(20)
        self.plot.addItem(self._cursor)
        # 4.1: x bg of this quantity / baseline. 4.5: a list in x bg order follows them
        if self._sort[0] == SORT_XBG and self._sorted_cells() != self._order:
            self._fill_table()
        else:
            self._fill_flags()
        self._update_header()
        if keep_range is None:
            self.reset_zoom()
        else:
            self.vb.setRange(xRange=keep_range[0], yRange=keep_range[1], padding=0)
        self._update_beam()

    def _axes_plain(self) -> None:
        """Check cells: pyqtgraph's own look (grid, default fonts)."""
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        for side in ("left", "bottom"):
            ax = self.plot.getAxis(side)
            ax.labelStyle = {}
            ax.setTickFont(None)
            ax.setPen()
            ax.setTextPen()
            ax.setStyle(tickLength=-5)
            # pyqtgraph only lets the tick-label space grow (or shrink by > 10 px):
            # start it afresh, so the bigger 'As exported' labels do not leave the
            # axis wider (and the plot shifted) when you come back
            ax.textWidth, ax.textHeight = 30, 18
            ax._updateWidth() if side == "left" else ax._updateHeight()
        self.plot.getPlotItem().titleLabel.opts.pop("family", None)

    def _axes_styled(self) -> None:
        """As exported: Prism-like axes (no grid, ticks outward, your font size)."""
        st = self._style
        self.plot.showGrid(x=False, y=False)
        tick = QFont(self._family)
        tick.setPointSizeF(max(4.0, st.font_pt * GS.TICK_SCALE))
        for side in ("left", "bottom"):
            ax = self.plot.getAxis(side)
            ax.setTickFont(tick)
            ax.setPen(pg.mkPen("k", width=1.0 * PX))
            ax.setTextPen(pg.mkPen("k"))
            ax.setStyle(tickLength=5)

    def _draw_check(self, name: str, xlabel: str, ylabel: str) -> None:
        T = self._M.n_timepoints
        self._axes_plain()
        self.plot.setTitle(html.escape(f"{self._label}: {name}"), size="10pt", bold=False)
        self.plot.getPlotItem().layout.setRowFixedHeight(0, 30)
        self.plot.setLabel("bottom", html.escape(xlabel))
        self.plot.setLabel("left", html.escape(ylabel))
        if not self.chk_mean.isChecked():
            for k in self._cells:
                if self.chk_hide.isChecked() and k not in self._inc:
                    continue
                self._add_curve(k)
        self._lo = self.plot.plot(self._x, np.full(T, np.nan), pen=pg.mkPen(None))
        self._hi = self.plot.plot(self._x, np.full(T, np.nan), pen=pg.mkPen(None))
        self._band = pg.FillBetweenItem(self._lo, self._hi, brush=pg.mkBrush(0, 90, 220, 50))
        self._band.setZValue(9)
        self.plot.addItem(self._band)
        self._mean = self.plot.plot(self._x, np.full(T, np.nan), pen=pg.mkPen(MEAN, width=3.2))
        self._mean.setZValue(10)
        self._baseline_line = pg.InfiniteLine(pos=0.0, angle=90, pen=pg.mkPen(
            QColor(0, 115, 230), width=1.2, style=Qt.DashLine))
        self.plot.addItem(self._baseline_line)
        self._update_mean()

    def _draw_exported(self, name: str) -> None:
        st = self._style
        self._axes_styled()
        inc = self._included()
        xt, yt = GS.axis_titles(st, self._xlabel, GS.quantity_title(name))
        css = {"font-size": f"{st.font_pt:g}pt", "font-family": self._family, "color": "#000000"}
        self.plot.setLabel("bottom", html.escape(xt), **css)
        self.plot.setLabel("left", html.escape(yt), **css)
        self._title = self.current_title()
        self._apply_title()
        if st.show_cells:
            for k in inc:
                self._add_curve(k)
        if st.show_mean and inc:
            m, lo, hi, n = GS.stats(self._full[:, inc], st.error)
            self._exp_stats = (m, lo, hi, n)
            col = QColor(st.mean_colour)
            if st.error != "none":
                if st.error_style == "band":
                    self._lo = self.plot.plot(self._x, lo, pen=pg.mkPen(None), connect="finite")
                    self._hi = self.plot.plot(self._x, hi, pen=pg.mkPen(None), connect="finite")
                    fill = QColor(col)
                    fill.setAlphaF(GS.BAND_ALPHA)
                    self._band = pg.FillBetweenItem(self._lo, self._hi, brush=pg.mkBrush(fill))
                    self._band.setZValue(9)
                    self.plot.addItem(self._band)
                else:
                    ok = np.isfinite(m) & np.isfinite(lo) & np.isfinite(hi)
                    if ok.any():
                        self._errbar = pg.ErrorBarItem(
                            x=self._x[ok], y=m[ok], top=(hi - m)[ok], bottom=(m - lo)[ok],
                            pen=pg.mkPen(col, width=max(st.mean_width, 0.5) * PX))
                        self._errbar.setZValue(9)
                        self.plot.addItem(self._errbar)
            sym = GS.PG_SYMBOL.get(st.symbol)
            self._mean = self.plot.plot(
                self._x, m, pen=pg.mkPen(col, width=st.mean_width * PX) if st.mean_width > 0
                else None, symbol=sym, symbolSize=st.symbol_size * PX, symbolBrush=col,
                symbolPen=None, connect="finite")
            self._mean.setZValue(10)
        if st.baseline_line:
            self._baseline_line = pg.InfiniteLine(pos=0.0, angle=90, pen=pg.mkPen(
                QColor(GS.BASELINE_COLOUR), width=0.75 * PX, style=Qt.DashLine))
            self.plot.addItem(self._baseline_line)

    def _apply_title(self) -> None:
        """The title, broken into lines that fit the plot (as the PNG does)."""
        pi = self.plot.getPlotItem()
        if self._view != VIEW_EXPORTED:
            return
        st = self._style
        if not self._title:
            self.plot.setTitle(None)
            return
        px = st.font_pt * PX
        per_line = max(20, int(max(self.plot.width(), 200) / (0.55 * px)))
        lines = textwrap.wrap(self._title, per_line) or [self._title]
        self.plot.setTitle("<br>".join(html.escape(s) for s in lines),
                           size=f"{st.font_pt:g}pt", bold=True, family=self._family)
        h = int(len(lines) * px * 1.35 + 10)
        pi.titleLabel.setMaximumHeight(h)
        pi.layout.setRowFixedHeight(0, h)

    def resizeEvent(self, ev) -> None:                        # noqa: N802
        super().resizeEvent(ev)
        if self._view == VIEW_EXPORTED and self._title:
            self._apply_title()

    def _add_curve(self, k: int) -> None:
        item = self.plot.plot(self._x, self._full[:, k], pen=self._pen(k))
        item.setZValue(self._z(k))
        item.curve.setClickable(True, width=8)
        item.sigClicked.connect(lambda _it, ev=None, kk=k: self._pick(kk, ev))
        self._curves.append((item, k))

    def _update_beam(self) -> None:
        """Error-bar caps: a fixed size on screen (as in the PNG), whatever the zoom."""
        if self._errbar is None:
            return
        (x0, x1), w = self.vb.viewRange()[0], self.vb.width()
        if x1 > x0 and w > 0:
            self._errbar.setData(beam=2.0 * GS.cap_pt(self._style) * PX * (x1 - x0) / w)

    def _update_mean(self) -> None:
        if self._full is None or self._mean is None or self._view != VIEW_CHECK:
            return
        inc = self._included()
        if inc:
            m, lo, hi, _n = GS.stats(self._full[:, inc], self._err())
        else:
            m = lo = hi = np.full(self._full.shape[0], np.nan)
        self._mean.setData(self._x, m, connect="finite")
        self._lo.setData(self._x, lo, connect="finite")
        self._hi.setData(self._x, hi, connect="finite")

    def _zoomed_by_user(self, *_a) -> None:
        self._user_zoom = True

    def user_zoomed(self) -> bool:
        return bool(self._user_zoom)

    def _refit_later(self) -> None:
        """On resize: fit again (unless you zoomed yourself)."""
        if self._full is not None and not self._user_zoom and \
                not getattr(self, "_refit_pending", False):
            self._refit_pending = True

            def go():
                self._refit_pending = False
                if self._full is not None and not self._user_zoom:
                    self.reset_zoom()
            QTimer.singleShot(0, go)

    def reset_zoom(self) -> None:
        self._user_zoom = False
        if self._full is None:
            return
        if self._view == VIEW_EXPORTED:
            self._reset_zoom_exported()
            return
        inc = self._included() or list(self._cells)
        v = self._full[:, inc] if inc else np.zeros((0,))
        v = v[np.isfinite(v)]
        x0, x1 = float(self._x[0]), float(self._x[-1])
        if v.size >= 2:
            lo, hi = np.percentile(v, [0.5, 99.5])
            pad = 0.08 * max(hi - lo, abs(hi) * 0.05, 1e-6)
            self.vb.setRange(xRange=(x0, x1), yRange=(float(lo - pad), float(hi + pad)),
                             padding=0.02)
        else:
            self.vb.autoRange()

    def _reset_zoom_exported(self) -> None:
        """Everything drawn + 5 % margins (matplotlib's automatic range), then
        your fixed axis limits."""
        st = self._style
        parts = []
        if st.show_cells:
            parts.append(self._full[:, self._included()].ravel())
        if self._exp_stats is not None:
            parts += [np.asarray(a, float) for a in self._exp_stats[:3]]
        v = np.concatenate(parts) if parts else np.zeros(0)
        v = v[np.isfinite(v)]
        x0, x1 = float(self._x[0]), float(self._x[-1])
        dx = 0.05 * (x1 - x0) if x1 > x0 else 0.5
        if v.size:
            y0, y1 = float(v.min()), float(v.max())
        else:
            y0, y1 = 0.0, 1.0
        dy = 0.05 * (y1 - y0) if y1 > y0 else max(abs(y0) * 0.05, 0.5)
        xr = [x0 - dx, x1 + dx]
        yr = [y0 - dy, y1 + dy]
        if st.x_min is not None:
            xr[0] = st.x_min
        if st.x_max is not None:
            xr[1] = st.x_max
        if st.y_min is not None:
            yr[0] = st.y_min
        if st.y_max is not None:
            yr[1] = st.y_max
        if xr[1] <= xr[0]:
            xr[1] = xr[0] + 1.0
        if yr[1] <= yr[0]:
            yr[1] = yr[0] + 1.0
        self.vb.setRange(xRange=tuple(xr), yRange=tuple(yr), padding=0)
        self._update_beam()

    def _box_mode(self, on: bool) -> None:
        self.vb.setMouseMode(pg.ViewBox.RectMode if on else pg.ViewBox.PanMode)

    def set_pending(self, cells) -> None:
        """4.0: cells whose tracking is being updated: their old traces are drawn grey
        and dashed until the new ones come (set_pending(()) when done)."""
        new = set(int(k) for k in (cells or ()))
        if new == getattr(self, "_pending", set()):
            return
        self._pending = new
        for item, k in getattr(self, "_curves", []):
            try:
                item.setPen(self._pen(k))
            except RuntimeError:
                pass

    def pending(self) -> set:
        return set(getattr(self, "_pending", set()))

    def _pen(self, k: int):
        if k in getattr(self, "_pending", ()):
            return pg.mkPen(QColor(150, 150, 150), width=1.4, style=Qt.DashLine)
        if k == self._sel:
            return pg.mkPen(HILITE, width=3.0)
        if self._view == VIEW_EXPORTED:
            return pg.mkPen(QColor(self._style.cell_colour),
                            width=max(self._style.cell_width * PX, 0.5))
        if k in self._inc:                 # 1.1: fixed colour-blind-safe colours; past
            return pg.mkPen(QColor(cell_colour(k)), width=1.6,      # the 6th: other dashes
                            style=cell_pen_style(k))
        return pg.mkPen(EXCLUDED, width=1.0)

    def _z(self, k: int) -> int:
        if self._view == VIEW_EXPORTED:
            return 11 if k == self._sel else 1
        return 8 if k == self._sel else (3 if k in self._inc else 1)

    def _restyle(self) -> None:
        for item, k in self._curves:
            item.setPen(self._pen(k))
            item.setZValue(self._z(k))

    def _update_header(self) -> None:
        n_in = sum(1 for k in self._cells if k in self._inc)
        if self._view == VIEW_EXPORTED:
            self._set_header(f"{self._label}: {n_in} of {len(self._cells)} included · "
                             f"{GS.style_summary(self._style)}" + self._low_note(),
                             "As exported: only the included cells (ticked below), in the "
                             "look you choose here. All values background-subtracted.")
            return
        err = self._err()
        shade = "" if err == "none" else f", shaded = {ERROR_TEXT.get(err, err)}"
        # 4.0 integration: one short line; the rest on hover
        self._set_header(f"{self._label}: {n_in} of {len(self._cells)} included · "
                         f"blue = mean{shade}" + self._low_note(),
                         "Cells ticked below are included in the means, graphs and files. "
                         "Blue = the mean of the included cells. All values "
                         "background-subtracted.")

    def _err(self) -> str:
        """V3.0: the error of your graph look (one choice everywhere; SD default)."""
        return GS.coerce(self._style or {}).error

    def _low_note(self) -> str:
        """4.1: ' · 3 cells low vs background (flagged, still measured)' - cells of the
        list below the flag at the baseline in a channel of the quantity shown."""
        low = self.low_cells()
        if not low:
            return ""
        from ..measure import low_bg
        self._low_tip = (f"{len(low)} cell{'s' if len(low) != 1 else ''} (cell "
                         f"{', '.join(str(k + 1) for k in low[:12])}"
                         f"{' ...' if len(low) > 12 else ''}) "
                         f"{'are' if len(low) != 1 else 'is'} below {low_bg():g}x the "
                         f"background at the baseline in a channel of this quantity - see "
                         f"'low' in the x bg column. Still measured: every value is in this "
                         f"graph, the means and every file. Only your ticks include or "
                         f"exclude a cell.")
        return (f" · {len(low)} cell{'s' if len(low) != 1 else ''} low vs background "
                f"(flagged, still measured)")

    def _set_header(self, text: str, tip: str = "") -> None:
        # FitLabel only ever grows (its minimum height also floors heightForWidth),
        # so a shorter text after a longer one (As exported -> Check cells) would
        # keep an empty second line and shrink the plot: start from 0 each time.
        self.header.setMinimumHeight(0)
        self.header.setText(text)
        extra = getattr(self, "_low_tip", "") if "low vs background" in text else ""
        self.header.setToolTip((tip + (" " + extra if extra else "")).strip())

    # ================================================================ table
    # ---- 4.5: the order of the rows (a click on a column's title)
    def sort(self) -> str:
        """How the list is ordered now (sort_text: 'xbg', 'cell-', ...)."""
        return sort_text(*self._sort)

    def set_sort(self, text) -> None:
        """Put the list in this order (sort_text) - from the window: no sort_changed."""
        self._apply_sort(*sort_parts(text), tell=False)

    def row_of(self, k: int) -> int:
        """The row cell k is shown in (-1: not in the list)."""
        return self._order.index(k) if k in self._order else -1

    def cells_below(self, k: int) -> List[int]:
        """The cells in the rows under cell k's row, as the list is ordered now."""
        return list(self._order[self._order.index(k) + 1:]) if k in self._order else []

    def _scores(self) -> Dict[int, float]:
        """{cell: its x background at the baseline} - of the weakest channel of the
        quantity shown (the number 'low' goes by too). Cells without a value are left
        out."""
        M, chans = self._M, self.flag_channels()
        if M is None or not chans:
            return {}
        mult = M.bg_multiple(int(np.clip(self._base, 0, M.n_timepoints - 1)))
        out: Dict[int, float] = {}
        for k in self._cells:
            if k < M.n_cells:
                v = [float(mult[c, k]) for c in chans if np.isfinite(mult[c, k])]
                if v:
                    out[k] = min(v)
        return out

    def best_cells(self) -> List[int]:
        """4.5: the cells whose 'x bg' is written in green - the brightest third over
        background (weakest channel of the quantity shown, at the baseline) of the
        cells that are not 'low'. With fewer than 3 such cells: none. A quick hint for
        choosing cells; nothing is measured, included or exported differently."""
        sc = self._scores()
        low = set(self.low_cells())
        good = sorted((k for k in sc if k not in low), key=lambda k: (-sc[k], k))
        if len(good) < BEST_FROM:
            return []
        return sorted(good[:max(1, len(good) // BEST_ONE_IN)])

    def _sorted_cells(self) -> List[int]:
        """The cells of the list in the chosen order. Equal cells keep their number
        order; a cell with no x bg, or no note, always comes last."""
        cells = list(self._cells)
        key, flip = self._sort
        if key == SORT_XBG:
            sc = self._scores()
            have = sorted((k for k in cells if k in sc),
                          key=lambda k: ((sc[k] if flip else -sc[k]), k))
            return have + [k for k in cells if k not in sc]
        if key == SORT_INC:
            first = [k for k in cells if (k in self._inc) != flip]
            return first + [k for k in cells if k not in first]
        if key == SORT_NOTE:
            def note(k: int) -> str:
                n = self._why.get(k, "")
                return "" if n == "included" else str(n)
            have = sorted((k for k in cells if note(k)), key=lambda k: note(k).lower(),
                          reverse=flip)
            return have + [k for k in cells if not note(k)]
        return cells[::-1] if flip else cells

    def _head_titles(self) -> None:
        """The column titles: an arrow on the one the list is ordered by, and what a
        click does in each hover text."""
        key, flip = self._sort
        for col, name in enumerate(HEADERS):
            k = SORT_COLS[col]
            it = self.table.horizontalHeaderItem(col)
            if it is None:
                it = QTableWidgetItem(name)
                self.table.setHorizontalHeaderItem(col, it)
            it.setText(f"{name} {SORT_ARROW[k][1 if flip else 0]}" if k == key else name)
            now = (f" The list is in this order now: {SORT_WORDS[k][1 if flip else 0]}."
                   if k == key else "")
            it.setToolTip((XBG_TIP + "\n\n" if col == COL_XBG else "")
                          + f"Click to put the list in order: {SORT_WORDS[k][0]}. Click "
                            f"again: {SORT_WORDS[k][1]}.{now}"
                          + (" " + XBG_SORT_TIP if col == COL_XBG else ""))

    def _header_clicked(self, col: int) -> None:
        key = SORT_COLS.get(int(col))
        if key is None:
            return
        self._apply_sort(key, (not self._sort[1]) if key == self._sort[0] else False, tell=True)

    def _apply_sort(self, key: str, flip: bool, tell: bool) -> None:
        self._sort = (key, bool(flip))
        self._head_titles()
        if self._cells:
            self._fill_table()
            if self._sel is not None and self._sel in self._order:
                self.table.scrollToItem(self.table.item(self._order.index(self._sel), 0))
        if tell:
            self.sort_changed.emit(self.sort())

    def _table_menu(self, pos) -> None:
        """Right-click on a cell: 'Exclude all cells below this' - every included cell
        in the rows under it, as the list is ordered now, in one step (one Undo)."""
        from PySide6.QtWidgets import QMenu
        it = self.table.itemAt(pos)
        if it is None or not (0 <= it.row() < len(self._order)):
            return
        k = self._order[it.row()]
        below = [c for c in self.cells_below(k) if c in self._inc]
        m = QMenu(self)
        m.setToolTipsVisible(True)
        a = m.addAction(f"{BELOW_TEXT} ({len(below)})" if below else BELOW_TEXT)
        a.setEnabled(bool(below))
        a.setToolTip(f"Untick every included cell in the rows under cell {k + 1} - with the "
                     f"list in x bg order: every cell dimmer than this one. The cells are "
                     f"still measured; Undo takes it back."
                     if below else f"No included cell is below cell {k + 1}.")
        if self._ask_menu(m, self.table.viewport().mapToGlobal(pos)) is a and below:
            self.exclude_below(k)

    def _ask_menu(self, menu, where):
        """Show the menu and wait for the choice (None = closed without one). A method
        of its own, so a test can answer in the person's place."""
        return menu.exec(where)

    def exclude_below(self, k: int) -> List[int]:
        """Ask the window to exclude every included cell below cell k's row (the cells
        asked for; [] = none)."""
        below = [c for c in self.cells_below(k) if c in self._inc]
        if below:
            self.include_many.emit([int(c) for c in below], False)
        return below

    def _fill_table(self, resort: bool = True) -> None:
        t = self.table
        if resort or sorted(self._order) != sorted(self._cells):
            self._order = self._sorted_cells()
        t.blockSignals(True)
        # 4.4: the columns that size themselves to their contents measured EVERY row
        # again at each setItem (382 cells: 5 s per tick) - fixed while the rows are
        # filled, measured once afterwards
        hh = t.horizontalHeader()
        fit = [c for c in range(t.columnCount())
               if hh.sectionResizeMode(c) == QHeaderView.ResizeToContents]
        for c in fit:
            hh.setSectionResizeMode(c, QHeaderView.Fixed)
        try:
            self._fill_rows(t)
        finally:
            for c in fit:
                hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        t.blockSignals(False)
        self._fill_flags()
        if self._sel is not None and self._sel in self._order:
            t.blockSignals(True)
            t.selectRow(self._order.index(self._sel))
            t.blockSignals(False)
        else:
            t.blockSignals(True)                   # 4.5: no row of another cell stays marked
            t.clearSelection()
            t.blockSignals(False)

    def _fill_rows(self, t) -> None:
        t.setRowCount(len(self._order))
        if t.iconSize() != W.SWATCH_SIZE:
            t.setIconSize(W.SWATCH_SIZE)           # the colour swatches, not squeezed
        bold = QFont()
        bold.setBold(True)
        for row, k in enumerate(self._order):
            chk = QTableWidgetItem("")
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            chk.setCheckState(Qt.Checked if k in self._inc else Qt.Unchecked)
            chk.setData(Qt.UserRole, k)
            t.setItem(row, 0, chk)
            name = QTableWidgetItem(f"Cell {k + 1}")
            # 1.1: the cell's colour (and line style) as a swatch; the name keeps
            # the theme's text colour (coloured text is hard to read for some)
            name.setIcon(W.cell_swatch(k, k in self._inc))
            name.setToolTip("Its outline in the image and its trace have this colour"
                            + ("" if k in self._inc else " (excluded: grey)") + ".")
            if k in self._inc:
                name.setFont(bold)
            t.setItem(row, 1, name)
            note = self._why.get(k, "")
            t.setItem(row, COL_NOTE, QTableWidgetItem("" if note == "included" else note))

    # ======================================================= 4.1: x background
    def flag_channels(self) -> List[int]:
        """The channels of the quantity shown (indices into the measurements)."""
        if self._M is None:
            return []
        from ..measure import quantity_channels
        return quantity_channels(self.current_quantity(), self._M.channels)

    def low_cells(self) -> List[int]:
        """Cells (of the list) below the flag at the baseline in a channel of the
        quantity shown - flagged, still measured."""
        if self._M is None:
            return []
        low = self._M.low_vs_bg(self.flag_channels(), self._base)
        return [k for k in self._cells if k < low.size and low[k]]

    def flag_texts(self) -> Dict[int, str]:
        """{cell: the 'x bg' column text} as shown, e.g. 'GFP 5.2x · Cy5 1.1x low'."""
        return {k: self._xbg_text(k)[0] for k in self._cells}

    def _xbg_text(self, k: int):
        """(text, any low?, lowest multiple, hover html) of one cell."""
        from ..measure import fmt_x, low_bg
        M = self._M
        chans = self.flag_channels()
        if M is None or not chans or k >= M.n_cells:
            return "", False, float("nan"), ""
        lim = low_bg()
        T = M.n_timepoints
        b = int(np.clip(self._base, 0, T - 1))
        t = int(np.clip(self._t, 0, T - 1))
        key = (id(M), b)
        if getattr(self, "_mult_key", None) != key:
            self._mult_key, self._mult_b = key, M.bg_multiple(b)
        parts, low_any, vals, rows = [], False, [], []
        for c in chans:
            m = float(self._mult_b[c, k])
            low = bool(lim > 0 and np.isfinite(m) and m < lim)
            low_any |= low
            if np.isfinite(m):
                vals.append(m)
            parts.append(f"{M.channels[c]} {fmt_x(m)}" + (" low" if low else ""))
            for tt, what in ((b, f"baseline (timepoint {b + 1})"),
                             (t, f"shown (timepoint {t + 1})")):
                if tt == b and what.startswith("shown"):
                    continue
                rm, bm = float(M.mean[tt, c, k]), float(M.background[tt, c])
                rows.append(f"<tr><td>{html.escape(M.channels[c])}</td><td>{what}</td>"
                            f"<td align='right'>&nbsp;{rm:,.1f}</td>"
                            f"<td align='right'>&nbsp;{bm:,.1f}</td>"
                            f"<td align='right'>&nbsp;<b>{fmt_x(rm / bm if bm > 0 else np.nan)}"
                            f"</b></td></tr>")
        self._mult_key = None if not getattr(self, "_filling", False) else self._mult_key
        tip = (f"<b>Cell {k + 1}</b> - x background (cell mean / background mean)"
               f"<table cellspacing='0' cellpadding='1'><tr><th align='left'>Channel</th>"
               f"<th align='left'>&nbsp;Timepoint</th><th align='right'>&nbsp;Cell mean</th>"
               f"<th align='right'>&nbsp;Background</th><th align='right'>&nbsp;x bg</th></tr>"
               + "".join(rows) + "</table>"
               + (f"<br><b>Low vs background</b>: below {lim:g}x at the baseline - flagged, "
                  f"still measured (every value is in the graph, the means and the files)."
                  if low_any else (f"<br>At or above {lim:g}x background at the baseline."
                                   if lim > 0 else "")))
        return " · ".join(parts), low_any, (min(vals) if vals else float("nan")), tip

    def _warn_colour(self) -> QColor:
        from . import theme as TH
        try:
            return QColor(TH.current().warn) if TH._current is not None else QColor("#B35C00")
        except Exception:                                  # noqa: BLE001
            return QColor("#B35C00")

    def _ok_colour(self) -> QColor:
        from . import theme as TH
        try:
            return QColor(TH.current().ok) if TH._current is not None else QColor("#1B7F3B")
        except Exception:                                  # noqa: BLE001
            return QColor("#1B7F3B")

    def _fill_flags(self) -> None:
        """The 'x bg' column for the quantity shown (and its hover)."""
        t = self.table
        if t.rowCount() != len(self._order) or len(self._order) != len(self._cells):
            return
        warn, good = self._warn_colour(), self._ok_colour()
        best = set(self.best_cells())               # 4.5: the brightest third, in green
        self._mult_key = None                       # measured again for this fill
        self._filling = True
        t.blockSignals(True)
        try:
            for row, k in enumerate(self._order):
                text, low, lowest, tip = self._xbg_text(k)
                it = t.item(row, COL_XBG)
                if it is None:
                    it = QTableWidgetItem("")
                    t.setItem(row, COL_XBG, it)
                it.setText(text)
                it.setData(XBG_ROLE, lowest if np.isfinite(lowest) else None)
                if low:
                    it.setToolTip(tip)
                    it.setForeground(warn)
                    f = QFont(t.font())
                    f.setBold(True)
                    it.setFont(f)
                elif k in best:
                    it.setToolTip(tip + "<br><b>One of the brightest</b> (green): in the "
                                  "brightest third of this list over background. A quick "
                                  "hint - you decide which cells to include.")
                    it.setForeground(good)
                    it.setData(Qt.FontRole, None)
                else:
                    it.setToolTip(tip)
                    it.setData(Qt.ForegroundRole, None)          # the theme's text colour
                    it.setData(Qt.FontRole, None)
        finally:
            self._filling = False
            self._mult_key = None
            t.blockSignals(False)

    def _item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 0:
            return
        k = item.data(Qt.UserRole)
        if k is None:
            return
        on = item.checkState() == Qt.Checked
        if on != (k in self._inc):
            QTimer.singleShot(0, lambda: self.include_set.emit(int(k), bool(on)))

    def _row_selected(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        if not (0 <= rows[0].row() < len(self._order)):
            return
        k = self._order[rows[0].row()]
        self._sel = k
        self._restyle()
        self.cell_selected.emit(int(k))

    # ================================================================ mouse
    def _pick(self, k: int, ev=None) -> None:
        # inside pyqtgraph's own click handling: restyle only, act afterwards
        self._picked = True
        double = bool(ev is not None and hasattr(ev, "double") and ev.double())
        self._sel = k
        self._restyle()
        QTimer.singleShot(0, lambda: self.select(k))
        QTimer.singleShot(0, lambda: self.cell_selected.emit(int(k)))
        if double:
            QTimer.singleShot(0, lambda: self.include_set.emit(int(k), k not in self._inc))

    def _scene_click(self, ev) -> None:
        if ev.button() != Qt.LeftButton or ev.double() or self._M is None:
            return
        pos = ev.scenePos()
        if not self.vb.sceneBoundingRect().contains(pos):
            return
        x = self.vb.mapSceneToView(pos).x()

        def later():
            if self._picked:
                self._picked = False
                return
            if self._x.size:
                self.time_clicked.emit(int(np.argmin(np.abs(self._x - x))))
        QTimer.singleShot(0, later)

    def _hover(self, evt) -> None:
        if self._full is None or not self._x.size:
            return
        pos = evt[0]
        if not self.vb.sceneBoundingRect().contains(pos):
            self.lbl_hover.setText("")
            return
        p = self.vb.mapSceneToView(pos)
        i = int(np.argmin(np.abs(self._x - p.x())))
        unit = "min" if self.exp.seconds_per_frame > 0 else "timepoints"
        txt = f"t = {self._x[i]:+.4g} {unit} (timepoint {i + 1})"
        shown = [k for _it, k in self._curves]
        if self._exp_stats is not None:              # As exported: the mean there
            m, lo, hi, n = self._exp_stats
            if np.isfinite(m[i]):
                e = GS.error_label(self._style.error)
                err = (f" ± {hi[i] - m[i]:.3g} {e}" if e and np.isfinite(hi[i]) else "")
                txt = f"Mean {m[i]:.4g}{err} (n = {int(n[i])})  at  " + txt
        if shown:
            vals = self._full[i, shown]
            ok = np.isfinite(vals)
            if ok.any():
                (y0, y1) = self.vb.viewRange()[1]
                d = np.abs(vals - p.y())
                d[~ok] = np.inf
                j = int(np.argmin(d))
                if d[j] < 0.03 * (y1 - y0):
                    txt = f"Cell {shown[j] + 1}:  {vals[j]:.4g}  at  " + txt.split("  at  ")[-1]
        self.lbl_hover.setText(txt)
        self.lbl_hover.setToolTip(txt)


# ==========================================================================
#  'More style...' - every GraphStyle choice; the graph updates as you edit
# ==========================================================================
class StyleDialog(QDialog):
    changed = Signal(dict)

    def __init__(self, style: GraphStyle, auto_x: str, auto_y: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Graph style")
        self._st = GS.coerce(style).copy()
        self._busy = False
        lay = QVBoxLayout(self)
        intro = W.wrapped_label("Changes show in the graph straight away (As exported view). "
                                "OK keeps them, Cancel goes back. The PNG export, 'Save this "
                                "graph...' and the Prism files use this look; choices marked * "
                                "are things Prism cannot draw (the tooltip says what the Prism "
                                "file shows instead).", muted=True)
        lay.addWidget(intro)
        cols = QHBoxLayout()
        left, right = QVBoxLayout(), QVBoxLayout()
        cols.addLayout(left)
        cols.addLayout(right)
        lay.addLayout(cols)
        self.w: Dict[str, QWidget] = {}

        box, f = W.group("Mean of the included cells")
        self._check(f, "show_mean", "Show the mean", "The mean line with its symbols and error.")
        self._colour(f, "mean_colour", "Colour", "Colour of the mean line, symbols and error.")
        self._num(f, "mean_width", "Line width (pt)", 0, 20, 0.25,
                  "0 = symbols only, no connecting line (Prism always joins the symbols: "
                  "its file gets a 0.12 pt line).")
        self._choice(f, "symbol", "Symbol", SYMBOL_TEXT, "The marker at every timepoint.")
        self._num(f, "symbol_size", "Symbol size (pt)", 0, 40, 0.5, "Diameter of the symbol.")
        left.addWidget(box)

        box, f = W.group("Error")
        self._choice(f, "error", "Show", {v: ERROR_TEXT[v] for v in GS.ERRORS},
                     "SEM = SD / sqrt(n); SD = standard deviation (n - 1); 95% CI = mean ± "
                     "t(0.975, n - 1) x SEM; n = included cells with a value at that time.")
        self._choice(f, "error_style", "As", ERROR_STYLE_TEXT,
                     "Error bars at every timepoint, or a shaded band around the mean.")
        left.addWidget(box)

        box, f = W.group("Each included cell")
        self._check(f, "show_cells", "Show each cell as a thin line", "Behind the mean.")
        self._colour(f, "cell_colour", "Colour", "One colour for every cell line.")
        self._num(f, "cell_width", "Line width (pt)", 0, 20, 0.25, "")
        left.addWidget(box)
        left.addStretch(1)

        box, f = W.group("Titles")
        self._text(f, "title", "Graph title", "{file} - {comp} (n = {n})",
                   "Use {file} (your name for the files), {comp} (compartment), {n} (number "
                   "of included cells) and {quantity} (e.g. R/R0 GFP/Cy5). Empty = no title.",
                   allow_placeholder=False)
        self._text(f, "x_title", "X axis title", f"automatic: {auto_x}",
                   "Leave empty for the automatic title.")
        self._text(f, "y_title", "Y axis title", f"automatic: {auto_y}",
                   "Leave empty for the automatic title.")
        right.addWidget(box)

        box, f = W.group("Axis ranges (empty = automatic)")
        for name, lab in (("x_min", "X from"), ("x_max", "X to"), ("y_min", "Y from"),
                          ("y_max", "Y to")):
            self._limit(f, name, lab)
        right.addWidget(box)

        box, f = W.group("Text, lines and size")
        self._num(f, "font_pt", "Axis title size (pt)", 4, 72, 1,
                  "Tick labels are 0.9 x this size; the title is this size, bold.")
        self._check(f, "baseline_line", "Dashed line at time 0 (the baseline)", "")
        self._check(f, "legend", "Key (e.g. 'Mean ± SEM (n = 8)')", "")
        self._num(f, "width_in", "Saved width (inches)", 1, 30, 0.5,
                  "Size of the saved PNG / SVG / PDF (300 dpi). The live view fills the panel.")
        self._num(f, "height_in", "Saved height (inches)", 1, 30, 0.5, "")
        right.addWidget(box)
        right.addStretch(1)

        if any(GS.prism_support(n) == "no" for n in self.w):
            lay.addWidget(W.wrapped_label("* Prism cannot draw this exactly; the .prism file "
                                          "gets the closest Prism look (see the tooltip). "
                                          + GS.PRISM_NOTE + ".", muted=True))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        reset = bb.addButton("Prism default", QDialogButtonBox.ResetRole)
        reset.setToolTip("Every choice back to the default look (as the Prism template).")
        reset.clicked.connect(lambda: self._load(GraphStyle()))
        prism = bb.addButton("Load look from a Prism file...", QDialogButtonBox.ActionRole)
        prism.setToolTip(PRISM_LOOK_TIP)
        prism.clicked.connect(self._load_prism)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._load(self._st, emit=False)

    # ---- builders (each row says whether Prism gets it)
    def _label(self, name: str, text: str, tip: str) -> Tuple[QLabel, str]:
        mark, tip = prism_mark([name], tip)
        lab = QLabel(text + mark)
        lab.setToolTip(tip)
        return lab, tip

    def _check(self, f: QFormLayout, name: str, text: str, tip: str) -> None:
        mark, tip = prism_mark([name], tip)
        w = QCheckBox(text + mark)
        w.setToolTip(tip)
        w.toggled.connect(lambda v: self._set(name, bool(v)))
        f.addRow(w)
        self.w[name] = w

    def _num(self, f, name, text, lo, hi, step, tip) -> None:
        lab, tip = self._label(name, text, tip)
        w = QDoubleSpinBox()
        w.setRange(lo, hi)
        w.setSingleStep(step)
        w.setDecimals(2)
        w.setToolTip(tip)
        w.valueChanged.connect(lambda v: self._set(name, float(v)))
        f.addRow(lab, w)
        self.w[name] = w

    def _choice(self, f, name, text, items: Dict[str, str], tip) -> None:
        lab, tip = self._label(name, text, tip)
        w = QComboBox()
        for v, t in items.items():
            w.addItem(t, v)
        w.setToolTip(tip)
        w.currentIndexChanged.connect(lambda _i: self._set(name, w.currentData()))
        f.addRow(lab, w)
        self.w[name] = w

    def _colour(self, f, name, text, tip) -> None:
        lab, tip = self._label(name, text, tip)
        w = _colour_button("#000000", lambda: self._pick(name))
        w.setToolTip(tip)
        f.addRow(lab, w)
        self.w[name] = w

    def _text(self, f, name, text, placeholder, tip, allow_placeholder=True) -> None:
        lab, tip = self._label(name, text, tip)
        w = QLineEdit()
        w.setPlaceholderText(placeholder if allow_placeholder else "(no title)")
        w.setToolTip(tip)
        w.setMinimumWidth(240)
        w.textChanged.connect(lambda v: self._set(name, v))
        f.addRow(lab, w)
        self.w[name] = w

    def _limit(self, f, name, text) -> None:
        lab, tip = self._label(name, text, "A number, or empty for automatic. You can still "
                                           "zoom in the live view; Reset zoom comes back here.")
        w = QLineEdit()
        w.setPlaceholderText("auto")
        w.setToolTip(tip)
        w.textChanged.connect(lambda v: self._set_limit(name, v))
        f.addRow(lab, w)
        self.w[name] = w

    # ---- values
    def _pick(self, name: str) -> None:
        c = QColorDialog.getColor(QColor(getattr(self._st, name)), self, "Colour")
        if c.isValid():
            self._set(name, c.name().upper())
            _paint_button(self.w[name], getattr(self._st, name))

    def _set_limit(self, name: str, text: str) -> None:
        t = text.strip()
        ok, v = GS._coerce(name, t, None)
        self.w[name].setStyleSheet("" if ok else "QLineEdit { background: #ffd6d6; }")
        self._set(name, v if ok else None)

    def _set(self, name: str, value) -> None:
        if self._busy:
            return
        self._st = GraphStyle.from_dict({**self._st.to_dict(), name: value})
        self._enable()
        self.changed.emit(self._st.to_dict())

    def _enable(self) -> None:
        st = self._st
        for n in ("mean_colour", "mean_width", "symbol", "symbol_size", "error", "error_style"):
            self.w[n].setEnabled(st.show_mean)
        self.w["error_style"].setEnabled(st.show_mean and st.error != "none")
        for n in ("cell_colour", "cell_width"):
            self.w[n].setEnabled(st.show_cells)

    def _load(self, st: GraphStyle, emit: bool = True) -> None:
        self._busy = True
        try:
            for name, w in self.w.items():
                v = getattr(st, name)
                if isinstance(w, QCheckBox):
                    w.setChecked(bool(v))
                elif isinstance(w, QDoubleSpinBox):
                    w.setValue(float(v))
                elif isinstance(w, QComboBox):
                    w.setCurrentIndex(max(0, w.findData(v)))
                elif isinstance(w, QLineEdit):
                    w.setText("" if v is None else (f"{v:g}" if isinstance(v, float) else str(v)))
                    w.setStyleSheet("")
                elif isinstance(w, QPushButton):
                    _paint_button(w, v)
        finally:
            self._busy = False
        self._st = GS.coerce(st).copy()
        self._enable()
        if emit:
            self.changed.emit(self._st.to_dict())

    def _load_prism(self) -> None:
        path = ask_prism_file(self)
        if path:
            self.load_prism_file(path)

    def load_prism_file(self, path: str, quiet: bool = False) -> bool:
        """The look of a .prism file into this dialog (the live graph follows;
        OK keeps it, Cancel goes back)."""
        try:
            new, msg = prism_look_from_file(path, self._st)
        except ValueError as e:
            if not quiet:
                QMessageBox.warning(self, "Load look from a Prism file", str(e))
            return False
        self._load(new)
        if not quiet:
            QMessageBox.information(self, "Load look from a Prism file",
                                    msg.replace("Every export uses it too.",
                                                "OK keeps it, Cancel goes back."))
        return True

    def result_style(self) -> GraphStyle:
        return self._st.copy()
