"""
'Compare / average runs' window (V2.4 compare, V2.5 groups of replicate dishes).

Opened from the start window (no .nd2 needed), and from the main window (File >
Compare runs..., the button under the export button). The numbers come from
peterpiper.compare (the export's own arithmetic); this window only lets you pick the
runs, put them into groups, choose the compartment, quantity and baseline, shows
the live graph and saves it (never overwriting).

    Show   'Each run'                   one line per run: mean of its included
                                        cells (n = cells) - the V2.4 comparison
           'Groups - mean of dishes'    one line per group: mean +/- error of the
                                        dish means (n = dishes; compare.group_line)
           'Groups - pooled cells'      one line per group: all its cells pooled
                                        (n = cells; for reference)

Group: type a name in the Group column (or select rows and 'Put in group...',
or 'Group by cell line'). A run without a group is a group of its own.

Colours (peterpiper.celllines): the cell line is read from the run / group name;
runs (or groups) of one cell line get ordered shades of that line's colour
family (U2OS reds, IHH greens, HepG2 blues, HEK293 purples, HeLa oranges ...).
Unknown cell line: the window asks for a colour once and remembers it for that
name (compare_colours.json next to the settings). Double-click a colour to
change it (also remembered).

V2.5 list:
  * Cell line column = a dropdown per run ('Unknown', every known cell line, or
    type a new name). The choice wins over the name match, re-colours the run
    (that family's shades; a new name: its colour is asked once) and is
    remembered per .nd2 (its content fingerprint; no fingerprint: the run file's
    path) in compare_window.json next to the settings. 'Group by cell line' uses it.
  * Click a column title to sort (dates by date, numbers as numbers, names
    naturally: dish 2 before dish 10); drag a title to move the column. Order,
    sort and widths are remembered (compare_window.json). Every row's state is
    kept by run, never by row number.
  * Runs made from the same .nd2 (compare.same_nd2: same fingerprint, else the
    same .nd2 path, else the same file name and size) are marked in 'Same .nd2
    as' (orange). Two ticked runs of one .nd2: a red warning in the window, and
    Save... asks first - one dish must not be counted twice.
V2.6:
  * One row per analysis: files with the same content key (roifile.content_key -
    an export's ROI file and the session autosaved with it) are one row (the
    file the user saved; autosaved sessions in self._copies and the tooltip).
  * Every set of runs from one .nd2 gets its own colour (in '.nd2 file', 'Same
    .nd2 as' and 'Version'); 'Version' says which analysis is the newest and
    which are older ('newest (3 of 3)', 'older (2 of 3)' ...), by the date each
    run was saved. Sorting by 'Version' (the default) puts the newest analyses
    on top with the older analyses of the same .nd2 right under them.
  * Remembered for next time (compare_window.json): each run's group, its name
    in the graph, which runs were ticked, what is shown and the kinetics choices.
    A group is remembered for the run file and for its .nd2 (fingerprint), so a
    new analysis of a dish already in a group joins that group.
  * Graph: the time course, or one kinetics parameter (peterpiper.kinetics: t½ max,
    initial rise slope, maximum rate, time to max, amplitude, 10-90% rise time)
    as a dot plot - each dish a dot, the group mean with the chosen error across
    the dishes. Save writes the ticked kinetics graphs (every ticked picture
    format and .prism, the graph made) and the kinetics tables.
PeterPiper 1.1:
  * Opens maximized; nothing needs a scroll bar at 1366 x 768 (the plot settings
    are a compact grid whose box is always as tall as it needs; only the run list
    scrolls inside itself when it is long).
  * A few grouped buttons instead of twenty: 'Add runs ▾' (run file, find my runs
    in a folder, my data is in), 'Groups ▾', 'Open in analysis', 'Output files ▾',
    'List ▾' (remove from list - also the Delete key -, untick all, open / close all
    folders, columns shown) above the list; 'Save...' and 'More ▾' (plot settings,
    batch save, Prism templates) under the graph; a right-click menu on the list.
  * Clearer list: taller rows, plainer titles, new columns 'Save' (Saved: <your
    note> / Autosave / Export - which save to pick) and 'User'; rarely needed
    columns start hidden (right-click a column title to show them).
  * 'Open in analysis' (or double-click a run): the run's movie is found (where it
    was saved, else where that movie - its fingerprint - was last opened, else next
    to the run's OUTPUT_ folder, else the user is asked), open_request = {"nd2",
    "run"} is set, openRequested(dict) emitted and the window closes.
  * 'Output files ▾': open the run's results folder, or a short list of its
    exports (Export_...), autosaves and comparisons, each opened with a click.
  * Lines with no cell-line colour get Okabe-Ito colours without the pale yellow;
    pale dots get a darker edge on the white graph (compare.edge_colour).
PeterPiper 4.0:
  * The main area is 'Graphs across runs': the graph builder (gui/graphbuilder.py) on
    the ticked runs - any per-cell quantity vs another (vs a third), typed as a
    sentence, pooled or coloured by run / condition (cell line) / group. The V2.4-1.2
    averages (time course of run / group means, kinetics, Prism / Excel saving) are
    the second page 'Averages & kinetics'; their settings box under the list shows
    only on that page. The window remembers the page and the builder's graph.
  * Kinetics graphs are an add-on: none is saved unless ticked (kinetics.DEFAULT_SAVE).
  * Close sits under both pages; a click on a cell in the builder selects its run.
PeterPiper 4.2 - 'Your experiments' (the left side, made simple):
  * An EXPERIMENT is what groups were: the user's folder of movies from one day /
    run (same saved data - 'groups' in compare_window.json - new words). 'New
    experiment', rename, drag movies into one, delete an empty one; movies in
    none sit under 'Not in an experiment'. Tick a whole experiment or single movies.
  * Each MOVIE (every analysis of one .nd2 - compare.same_nd2) is ONE row, using its
    best analysis (history.best_analysis: newest SAVE > newest export > newest
    autosave). Right-click: 'Use an older analysis ▸' (date, note, kind - the choice
    is remembered until a newer analysis is saved), 'Open in analysis', 'Show in
    folder', rename, colour, move to an experiment, remove from the list.
  * A row: tick, movie name, cell line dropdown, number of cells ('loading…' while it
    loads); the rest (date, kind of save, note, user, version, files) is its hover.
    The other columns are hidden for good; a single 'More ▾' holds adding runs,
    'My data is in...', untick all, open / close all, every saved file.
  * Loading in the background: ticking starts a background job (never the UI
    thread; compare.load_run_cached remembers loaded runs by file + time stamp);
    the graph panel gets set_runs() as each run arrives and set_loading(n) with
    the number still loading. The window opens with what is on disk.
  * 'One line per' (graph panel): movie / experiment / cell line / all pooled -
    RunData.name = the movie, .group = its experiment, .condition = its cell line.
PeterPiper 4.3:
  * The experiments stay in the order the user gives them ('group_names' order in
    compare_window.json): renaming keeps the place; drag an experiment's row up /
    down, or right-click > Move up / Move down, to reorder ('Not in an experiment'
    stays last). A lock in the row (Cells column; also right-click > Lock / Unlock
    position) keeps an experiment's place: it cannot be moved and moving the others
    never displaces it ('group_locks'). Renaming it and moving movies in / out still
    work.
  * An experiment's count is short ('5 of 5 ticked'; the full words in its hover).
  * The mouse wheel never changes a Cell line dropdown (widgets.WheelGuard).
PeterPiper 4.4 - a graph-making machine:
  * '☆ Star this graph' (the corner of the pages): ONE click keeps what is shown now
    - the view AND the ticked movies (peterpiper.stars: stars.json + a small picture) -
    under the graph's sentence / title. The same view of the same movies is not kept
    twice. No dialog; the line at the bottom says where to find it.
  * A third page '★ Starred (n)' (gui/starsview.StarGallery): a card per star. Open
    (open_star: its movies are ticked - added to the list if needed - with the names,
    experiments, cell lines and colours they had; movies not on this computer are
    counted in plain words, never an error box), Use on the ticked movies (only the
    view), Send to Prism, Save picture..., Rename, Remove.
  * Saving never blocks the window: Save..., Batch save, Send to Prism and Save
    picture take everything they need in the window thread (_save_job: the lines,
    colours, a copy of the style, the spec, title, notes) and write in a background
    task (tasks.center(), kind 'export' - it carries on when this window or the
    program closes). The line at the bottom then says 'Saved: <file> - Show in
    folder' (or, in plain words, why not). save_to() / batch_save() still write at
    once and return the files, through the same _save_job - so both ways write the
    same files.
  * Send to Prism writes into '<the default save folder>/Starred graphs' (never
    overwriting) and opens the file with its program (GraphPad Prism); the graph
    builder's graphs use graphbuilder.save_prism.
PeterPiper 4.5 - sub-experiments (two levels: experiment, sub-experiment, movies):
  * Nesting lives in the stored NAME: a sub-experiment is saved as '<experiment> ›
    <sub>' (SUB_SEP; split_name / join_name / top_of / own_name). Nothing else in
    compare_window.json changes ('groups', 'group_names', 'group_locks' hold the same
    strings and lists), so 4.4 reads such a file as flat experiments and loses
    nothing. A sub-experiment whose experiment is not listed makes it exist; more
    than one separator: the first part is the experiment. A typed name never holds
    the separator (clean_name).
  * The list: an experiment's sub-experiments first (rows like an experiment's, one
    level in, no lock), then its own movies. Ticking an experiment ticks everything
    inside; its count is every movie inside.
  * Right-click an experiment: 'Demote into "<the one above>"' (Tab), 'Put inside ▸',
    'New sub-experiment...'; a sub-experiment: 'Promote to an experiment' (Shift+Tab),
    'Put inside ▸', rename, colour, move up / down inside its experiment, delete
    (empty only). Promoting / demoting never merges: a used name gets ' (2)'. A
    renamed experiment takes its sub-experiments' stored names with it.
  * Graphs: 'One line per' offers 'sub-experiment' and Show offers the two
    'Sub-experiments: ...' entries only while a sub-experiment exists (_sync_levels).
    'experiment' pools by the TOP experiment. A sub-experiment's line is named by its
    own name when every line then has a different name, else all by the full name
    (sub_labels). With no sub-experiment anywhere everything is as before 4.5.
"""
from __future__ import annotations

import html
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import (QBuffer, QByteArray, QEvent, QIODevice, QObject, QSize,
                            QStringListModel, Qt, QTimer, Signal)
from PySide6.QtGui import QBrush, QColor, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog,
                               QComboBox, QDialog,
                               QFileDialog, QGridLayout, QGroupBox, QHeaderView, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QPushButton, QSizePolicy, QSpinBox, QSplitter,
                               QScrollArea, QStyledItemDelegate, QTabWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import celllines as CL
from .. import compare as C
from .. import graphstyle as GS
from .. import history
from .. import stars as ST
from .. import tasks as TK
from .. import xyplot as XP
from ..safety import error_text, plain_path
from . import widgets as W
from .graphbuilder import GraphBuilder
from .measurerow import MeasureRow
from .tips import tip, tip_html

PX = GS.PX_PER_PT
(COL_USE, COL_COLOUR, COL_LABEL, COL_VER, COL_SAVED, COL_GROUP, COL_LINE, COL_FILE, COL_SAME,
 COL_CELLS, COL_BASE, COL_INT, COL_KIND, COL_USER) = range(14)
# HEADERS: the column keys (remembered order / widths / sort use them - never rename);
# TITLES: what the list shows (1.1: shorter, plainer)
HEADERS = ["Use", "Colour", "Name in the graph", "Version", "Saved", "Group (replicate dishes)",
           "Cell line", ".nd2 file", "Movie folder", "Cells", "Baseline", "Frame interval",
           "Kind of save", "User"]
TITLES = {"Use": "", "Colour": "", "Name in the graph": "Movie",
          "Saved": "Date saved", "Group (replicate dishes)": "Experiment", "Kind of save": "Save"}
HEADER_TIPS = {
    "Use": "Tick a movie (or a whole experiment) to plot it.",
    "Name in the graph": "Each movie once, with its best analysis (your newest SAVE, else the "
                         "newest export, else the newest autosave). Hover a movie for its "
                         "details; right-click it for an older analysis and more.",
    "Cells": "How many cells of the movie are included (all compartments: the largest). "
             "'loading…' while it is being read.",
    "Saved": "When this analysis was saved.",
    "Kind of save": "Saved = you pressed SAVE (with your note, if you wrote one); Autosave = "
                    "saved by itself while you worked; Export = the ROI file of an export.",
    "User": "Who made this analysis.",
    "Version": "The app version that saved it, and for a movie analysed more than once which "
               "analysis it is (newest / older).",
    "Cell line": "Read from the name, or chosen by you - sets the colour family.",
    "Colour": "Its colour in the graph - double-click to change it.",
}
# 1.1: the order a new list starts with, and the columns hidden until shown
# (right-click a column title)
DEFAULT_ORDER = ["Use", "Colour", "Name in the graph", "Kind of save", "Saved", "Cells", "User",
                 "Cell line", "Version", ".nd2 file", "Group (replicate dishes)", "Movie folder",
                 "Baseline", "Frame interval"]
DEFAULT_HIDDEN = ("Group (replicate dishes)", "Movie folder", "Baseline", "Frame interval")
KIND_TEXT = {"saved": "Saved", "session": "Autosave", "export": "Export"}
COL_DIR = COL_SAME            # V2.8: the .nd2's folder (the tree shows which runs are one movie)
FOLDER_ROLE = int(Qt.UserRole) + 3        # a movie folder row: its key (4.2: none made)
GROUP_ROLE = int(Qt.UserRole) + 4         # an experiment row: its name ('' = none)
def _also_copy(files) -> None:
    """4.5 'What goes where': what Compare just wrote also goes to the user's copy
    folder and the lab folder when 'Compare results and graphs' is ticked for them -
    in the background. It never raises: a copy can never stop a save."""
    try:
        from .. import transfers
        transfers.after_written([str(f) for f in (files or [])], kind="compare")
    except Exception:                                              # noqa: BLE001
        pass


NO_GROUP = "Not in an experiment"
USE_WIDTH = 64                            # the tick column (4.5: + one level with sub-experiments)
# 4.5: sub-experiments. Nesting lives in the stored name, '<experiment> › <sub>' - so
# 4.4 reads such a name as one flat experiment and nothing is lost
SUB_SEP = " \u203a "
SUB_INDENT = "      "                     # a sub-experiment in 'Move to experiment'
SUB_LINE = "sub-experiment"               # 'One line per' (only while one exists)
NAME_TIP = ("The name shown in the list and in the graphs. The sign › is kept for "
            "sub-experiments (it says which experiment a sub-experiment is in), so a › you "
            "type becomes a plain >.")
# 4.2: the only columns shown (in this order); the others stay hidden for good
SHOWN = (COL_USE, COL_LABEL, COL_LINE, COL_CELLS)
LOADING = "loading…"
# 4.2: the graph panel's 'One line per' choices in Compare (RunData.name / group / condition)
LINE_OPTIONS = ["movie", "experiment", "cell line", "all pooled"]
# 4.4: starred graphs
STAR_TEXT = "☆ Star this graph"
# 4.4: the same button where the row of tabs is short (a narrow right side, bigger
# text, a Mac's wider letters): fewer words, never cut-off ones (_fit_tab_row)
STAR_TEXTS = (STAR_TEXT, "☆ Star", "☆")
STARRED_FOLDER = "Starred graphs"         # under the default save folder: Send to Prism
STAR_PICTURE_W = 520                      # px: the small picture kept with a star
PICTURE_TYPES = (("png", "PNG picture (*.png)"), ("svg", "SVG picture (*.svg)"),
                 ("pdf", "PDF (*.pdf)"))
PATH_ROLE = int(Qt.UserRole) + 1          # every item of a row knows its run (path)
SORT_ROLE = int(Qt.UserRole) + 2          # number / ISO date to sort by (else the text)
UNKNOWN = "Unknown"
DUP_BG = "#FFD08A"                        # 'same .nd2 as another run' (first set: orange)
# one light colour per set of runs from one .nd2 (dark text on them)
DUP_COLOURS = ("#FFD08A", "#A8E6CF", "#AFCBFF", "#F7B2D9", "#FFF3A0", "#C9B6FF", "#9EE7F0",
               "#FFB3A7", "#D4E8A0", "#E0C8A8", "#B8D8D8", "#F0C0F0")
GRAPH_TIME = "time"
FORMATS = (("prism", "Prism (.prism)", True), ("png", "PNG (300 dpi)", True),
           ("jpeg", "JPEG", False), ("svg", "SVG", True), ("tiff", "TIFF", False),
           ("pdf", "PDF", False), ("csv", "CSV", True), ("xlsx", "Excel (.xlsx)", True))
# 4.4: short enough to be read whole in the Show box at 1366 px (what n is: the hover)
MODES = (("runs", "Each movie: mean of its cells"),
         ("dishes", "Experiments: mean of movies"),
         ("pooled", "Experiments: all cells pooled"))
# 4.5: offered only while a sub-experiment exists; each is its experiment mode (the
# same arithmetic), one line per sub-experiment instead of per experiment
SUB_MODES = (("subdishes", "Sub-experiments: mean of movies"),
             ("subpooled", "Sub-experiments: all cells pooled"))
SUB_MODE_BASE = {"subdishes": "dishes", "subpooled": "pooled"}
# V2.8: hover explanations (for anyone new to the analysis); 4.2: experiments
MODE_TIPS = {
    "runs": "One line per movie (dish): the mean of its own cells, error across its cells "
            "(n = cells). Use it to look at each dish and spot an odd one before averaging.",
    "dishes": "One line per EXPERIMENT: each movie (dish) is first averaged over its cells, "
              "then the movies are averaged (n = movies). This is the number to report: "
              "dishes are the independent replicates, cells of one dish are not. A movie in "
              "no experiment is a line of its own.",
    "pooled": "One line per experiment with every cell of all its movies thrown together "
              "(n = cells). For a look only - the error bars are too small, because cells of "
              "one dish are not independent replicates.",
    "subdishes": "One line per SUB-EXPERIMENT: each movie (dish) is first averaged over its "
                 "cells, then the movies of the sub-experiment are averaged (n = movies). A "
                 "movie that sits directly in an experiment counts for that experiment's own "
                 "line; a movie in no experiment is a line of its own.",
    "subpooled": "One line per sub-experiment with every cell of all its movies thrown "
                 "together (n = cells). For a look only - the error bars are too small, "
                 "because cells of one dish are not independent replicates.",
}
ERROR_TIPS = {
    "SEM": "Standard error of the mean = SD / √n: how precisely the mean is known. The usual "
           "choice for comparing means; shrinks as n grows.",
    "SD": "Standard deviation: how spread out the individual values (cells or dishes) are. "
          "Use it to show variability between cells, not the precision of the mean.",
    "95% CI": "95% confidence interval of the mean (t-based): the range that would contain the "
              "true mean in 95% of repeated experiments. Non-overlapping CIs suggest a real "
              "difference.",
    "none": "The mean only, no error bars.",
}
KIN_TIPS = {
    "t_half": "Time from the baseline until the response is half-way to its maximum - how fast "
              "the response develops. Smaller = faster.",
    "slope": "The initial rate of rise: a straight line fitted from the baseline to the first "
             "frame past half-max. Bigger = faster start.",
    "max_rate": "The steepest frame-to-frame change before the peak: the fastest moment of the "
                "response.",
    "t_max": "Time from the baseline to the peak (largest change).",
    "amp": "The size of the response: peak minus baseline level. How much it changed, not how "
           "fast.",
    "rise": "10-90% rise time: from 10% to 90% of the way to the peak - a steepness measure that "
            "ignores the slow start and the slow end.",
}
PG_SYM = {"circle": "o", "square": "s", "triangle": "t1", "triangle_down": "t",
          "diamond": "d", "open_circle": "o", "open_square": "s", "open_triangle": "t1",
          "open_triangle_down": "t", "open_diamond": "d", "none": None}


def _delete_keys() -> list:
    """4.0: Delete, and on a Mac also Backspace (its keyboard's delete key)."""
    from .. import platforms as PF
    keys = [QKeySequence(QKeySequence.Delete)]
    if PF.IS_MAC:
        keys.append(QKeySequence(Qt.Key_Backspace))
    return keys


def _colour_file() -> Path:
    from ..config import _settings_file
    return _settings_file().parent / "compare_colours.json"


def _read_json(p: Path, strict: bool = False) -> dict:
    """One of this window's own small files; {} when it is not there. 4.3 strict
    (before a write): OSError when the file is there but cannot be read just now,
    so a file that is only briefly in use is never replaced by an almost empty
    one; a damaged file is put aside first ('<name> (damaged).json')."""
    try:
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError:
        if strict:
            raise
        return {}
    except ValueError:                               # not text at all
        text = ""
    try:
        d = json.loads(text)
        if not isinstance(d, dict):
            raise ValueError("not a dict")
        return d
    except ValueError:
        if strict:
            try:
                os.replace(p, p.with_name(f"{p.stem} (damaged){p.suffix}"))
            except OSError:
                pass
        return {}


def _write_json(p: Path, d: dict) -> None:
    """4.3: a temporary file, then one os.replace - never a half-written file."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".pp-tmp")
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _names_of(d: dict) -> Dict[str, str]:
    names = d.get("names")
    return {str(k).lower(): str(v) for k, v in (names if isinstance(names, dict) else {}).items()}


def load_remembered() -> Dict[str, str]:
    """{name lower case: '#RRGGBB'} - colours chosen for cell lines / groups / runs."""
    try:
        return _names_of(_read_json(_colour_file()))
    except OSError:
        return {}


def _change_remembered(change) -> None:
    """Read (strictly), change, write: skipped when the file cannot be read now."""
    try:
        d = _names_of(_read_json(_colour_file(), strict=True))
        if change(d) is not False:
            _write_json(_colour_file(), {"names": d})
    except OSError:
        pass


def remember(name: str, colour: str) -> None:
    _change_remembered(lambda d: d.__setitem__(str(name).strip().lower(), colour))


def forget(name: str) -> None:
    """Drop the colour remembered for this name (its cell line was changed)."""
    _change_remembered(lambda d: d.pop(str(name).strip().lower(), None) is not None)


# ------------------------------------------------- window prefs (V2.5)
def _prefs_file() -> Path:
    return _colour_file().parent / "compare_window.json"


def load_prefs() -> dict:
    """{'cell_lines': {run key: cell line}, 'table': {order, sort, widths}}."""
    try:
        return _read_json(_prefs_file())
    except OSError:
        return {}


def update_prefs(**parts) -> None:
    """Read, merge these top-level parts, write (another window may have written).
    4.3: not written when the file is there but cannot be read just now - the
    remembered groups, cell lines and labels are never replaced by one part."""
    try:
        d = _read_json(_prefs_file(), strict=True)
        d.update(parts)
        _write_json(_prefs_file(), d)
    except OSError:
        pass


def note_of(path: str, s: dict) -> str:
    """1.1: the short note saved with a run (SAVE in the analysis window): the
    summary's 'note', else read from the file's state (summaries made before the
    note was read). '' = none."""
    n = s.get("note")
    if isinstance(n, str):
        return n.strip()
    if str(s.get("kind") or "") != "saved":
        return ""
    try:
        import zipfile
        from ..roifile import _state_from_zip                  # noqa: PLC2701 (read only)
        from ..safety import long_path
        with zipfile.ZipFile(long_path(Path(path))) as zf:
            st = _state_from_zip(zf) or {}
        n = st.get("note")
        return n.strip() if isinstance(n, str) else ""
    except Exception:                                          # noqa: BLE001
        return ""


SESSION_DIRS = ("PeterPiper_sessions", "PD4nav_sessions")


def results_folder(run_path: str) -> Path:
    """1.1: the folder holding a run's files - its results folder (OUTPUT_<movie>/
    <user>): the folder of a saved run, the parent of an autosave's
    PeterPiper_sessions or of an export's Export_... folder."""
    p = Path(plain_path(str(run_path))).parent
    if p.name in SESSION_DIRS or p.name.startswith("Export_"):
        p = p.parent
    return p


def _export_when(name: str) -> str:
    """'Export_2026-11-01_10-00-30' -> '1 Nov 2026 10:00:30' ('' if not dated)."""
    m = re.match(r"Export_(\d{4})-(\d\d)-(\d\d)_(\d\d)-(\d\d)-(\d\d)", name)
    if not m:
        return ""
    y, mo, d, hh, mi, ss = m.groups()
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return f"{int(d)} {months[int(mo) - 1]} {y} {hh}:{mi}:{ss}"


def output_folders(run_path: str) -> List[Tuple[str, Path]]:
    """1.1: a run's output folders, for a short list: [(text, folder)] - its
    exports (newest first, the one holding this run marked), its autosaves and
    its comparisons. Never raises."""
    root = results_folder(run_path)
    here = Path(plain_path(str(run_path))).parent
    out: List[Tuple[str, Path]] = []
    try:
        dirs = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name,
                      reverse=True)
    except OSError:
        return out
    for d in dirs:
        if not d.name.startswith("Export_"):
            continue
        try:
            n = sum(1 for _f in d.rglob("*") if _f.is_file() and not _f.name.startswith("."))
        except OSError:
            n = 0
        when = _export_when(d.name)
        out.append((f"Export {when or d.name[7:]} - {n} file{'' if n == 1 else 's'}"
                    + ("   (this run's export)" if d == here else ""), d))
    for d in dirs:
        if d.name in SESSION_DIRS:
            out.append(("Autosaves (sessions)", d))
        elif d.name == "Comparisons":
            out.append(("Comparisons (saved from this window)", d))
    return out


# ------------------------------------------------- 4.5: sub-experiment names
def split_name(name: str) -> Tuple[str, str]:
    """A stored experiment name -> (experiment, the sub-experiment's own name); the
    second is '' for an experiment. With more than one separator the first part is
    the experiment and the rest is the sub-experiment's own name."""
    s = str(name or "").strip()
    i = s.find(SUB_SEP)
    if i <= 0:
        return s, ""
    top, own = s[:i].strip(), s[i + len(SUB_SEP):].strip()
    return (top, own) if top and own else (s, "")


def join_name(top: str, own: str) -> str:
    """The stored name of sub-experiment `own` of experiment `top`."""
    return f"{str(top).strip()}{SUB_SEP}{str(own).strip()}"


def top_of(name: str) -> str:
    """The experiment a stored name belongs to (an experiment: itself)."""
    return split_name(name)[0]


def own_name(name: str) -> str:
    """The name its row shows: a sub-experiment's own name, an experiment's name."""
    top, own = split_name(name)
    return own or top


def is_sub(name: str) -> bool:
    """Is this stored name a sub-experiment's?"""
    return bool(split_name(name)[1])


def clean_name(text: str) -> str:
    """A typed name: the › sign is kept for sub-experiments, a typed one becomes >."""
    return str(text or "").replace("\u203a", ">").strip()


def _natural(text: str) -> tuple:
    """'dish 10' after 'dish 2'."""
    parts = re.split(r"(\d+(?:\.\d+)?)", str(text).lower())
    return tuple((0, float(p), "") if i % 2 else (1, 0.0, p) for i, p in enumerate(parts))


class _RunItem(QTreeWidgetItem):
    """V2.8: a row of the run tree (one analysis, or a movie folder holding the
    analyses of one .nd2). Sorts sensibly: by SORT_ROLE (a number or an ISO
    date) when it has one, the tick for 'Use', else the text in natural order;
    empty cells last; a folder sorts by its newest analysis."""

    def _key(self, col: int):
        it = self
        if self.data(0, FOLDER_ROLE) and self.childCount():
            it = self.child(0)
        if col == COL_USE:
            return (0, (0, 1.0 if it.checkState(COL_USE) == Qt.Checked else 0.0, ""))
        k = it.data(col, SORT_ROLE)
        if isinstance(k, (int, float)) and not isinstance(k, bool):
            return (0, (0, float(k), ""))
        t = str(k) if k not in (None, "") else it.text(col)
        return (0, _natural(t)) if t.strip() else (1, ())

    def __lt__(self, other):
        col = self.treeWidget().sortColumn() if self.treeWidget() else 0
        if self.data(0, GROUP_ROLE) is not None and other.data(0, GROUP_ROLE) is not None:
            a, b = self.data(0, SORT_ROLE) or 0, other.data(0, SORT_ROLE) or 0
            desc = self.treeWidget() is not None and \
                self.treeWidget().header().sortIndicatorOrder() == Qt.DescendingOrder
            return (a > b) if desc else (a < b)          # groups stay in their own order
        try:
            return self._key(col) < other._key(col)
        except (TypeError, AttributeError):
            return self.text(col) < other.text(col)


class _Cell:
    """One cell (row item + column) of the run tree, with the calls the list code
    makes on a table cell (V2.8: the list became a tree)."""
    __slots__ = ("it", "col")

    def __init__(self, it: QTreeWidgetItem, col: int) -> None:
        self.it, self.col = it, col

    def text(self) -> str:
        return self.it.text(self.col)

    def setText(self, t: str) -> None:                             # noqa: N802
        self.it.setText(self.col, t)

    def data(self, role):
        return self.it.data(self.col, role)

    def setData(self, role, v) -> None:                            # noqa: N802
        self.it.setData(self.col, role, v)

    def checkState(self):                                          # noqa: N802
        return self.it.checkState(self.col)

    def setCheckState(self, st) -> None:                           # noqa: N802
        self.it.setCheckState(self.col, st)

    def background(self):
        return self.it.background(self.col)

    def setBackground(self, b) -> None:                            # noqa: N802
        self.it.setBackground(self.col, b if isinstance(b, QBrush) else QBrush(b))

    def setForeground(self, b) -> None:                            # noqa: N802
        self.it.setForeground(self.col, b)

    def font(self):
        return self.it.font(self.col)

    def setFont(self, f) -> None:                                  # noqa: N802
        self.it.setFont(self.col, f)

    def toolTip(self) -> str:                                      # noqa: N802
        return self.it.toolTip(self.col)

    def setToolTip(self, t: str) -> None:                          # noqa: N802
        self.it.setToolTip(self.col, t)

    def column(self) -> int:
        return self.col


class _Loaded(QObject):
    """4.2: carries a background load's result (path, (Run, RunData) or the
    exception) to the UI thread (a queued signal)."""
    done = Signal(str, object)


class _RunTree(QTreeWidget):
    """V2.8: the run list - a folder per group, the group's movies in it.
    4.2: 'Your experiments' - an experiment row each, its movies in it (one row per
    movie). Drag movies onto an experiment (or any row in it) to move them there.
    4.3: drag an experiment's own row up / down to change the order of the
    experiments (a locked one keeps its place; the others move around it).
    4.5: a sub-experiment's row is dragged up / down inside its experiment (nesting
    is changed by the right-click menu and by Tab / Shift+Tab, never by a drag);
    movies dropped on a sub-experiment (or on a movie in it) go into it."""

    def __init__(self, owner) -> None:
        super().__init__()
        self.owner = owner
        self._drag_group: Optional[str] = None   # 4.3: the experiment being dragged
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)

    def startDrag(self, actions):                                  # noqa: N802
        it = self.currentItem()
        g = it.data(0, GROUP_ROLE) if it is not None else None
        self._drag_group = str(g) if g else None      # an experiment row: reorder
        try:
            super().startDrag(actions)
        finally:
            self._drag_group = None

    def dragEnterEvent(self, e):                                   # noqa: N802
        e.acceptProposedAction() if e.source() is self else e.ignore()

    def dragMoveEvent(self, e):                                    # noqa: N802
        e.acceptProposedAction() if e.source() is self else e.ignore()

    def dropEvent(self, e):                                        # noqa: N802
        pt = e.position().toPoint()
        it = self.itemAt(pt)
        e.setDropAction(Qt.IgnoreAction)        # the tree is rebuilt, never moved by Qt
        e.accept()
        if self._drag_group:                    # 4.3: an experiment row was dragged
            g, self._drag_group = self._drag_group, None
            place = self.drop_place(it, pt, g)
            if place is not None:               # (4.5: a sub-experiment stays in its own)
                self.owner.drop_group(g, *place)
            return
        while it is not None and it.data(0, GROUP_ROLE) is None:
            it = it.parent()
        if it is not None:
            self.owner.put_selected_in(str(it.data(0, GROUP_ROLE)))

    def drop_place(self, it, pt, drag: Optional[str] = None):
        """Where a dragged experiment lands: (the experiment it is dropped at, after
        it?). On an experiment's row: before it in its upper half, after it in its
        lower half; on a movie: after that movie's experiment; on 'Not in an
        experiment' or below everything: last (None, True). 4.5 drag = a
        sub-experiment: see _sub_place (None = it is not moved)."""
        if drag and is_sub(drag):
            return self._sub_place(it, pt, drag)
        if it is None:
            return None, True
        after = True
        if it.parent() is None:
            r = self.visualItemRect(it)
            after = pt.y() >= r.center().y()
        while it.parent() is not None:
            it = it.parent()
        g = it.data(0, GROUP_ROLE)
        return (str(g) if g else None), after

    def _sub_place(self, it, pt, drag: str) -> Optional[Tuple[Optional[str], bool]]:
        """4.5: where a dragged SUB-experiment lands among the sub-experiments of its
        experiment: on another of them - before it (upper half) or after it; on a
        movie inside one - after that one; on its experiment's own row - first
        ((the experiment, False)); on a movie that sits directly in its experiment -
        last ((None, True)). Anywhere else: None (not moved - a drag never changes
        which experiment it is in)."""
        top = top_of(drag)
        row = it
        while row is not None and row.data(0, GROUP_ROLE) is None:
            row = row.parent()
        if row is None:
            return None
        g = str(row.data(0, GROUP_ROLE) or "")
        if g == top:
            return (top, False) if row is it else (None, True)
        if is_sub(g) and top_of(g) == top:
            after = True
            if row is it:
                after = pt.y() >= self.visualItemRect(it).center().y()
            return g, after
        return None

    def event(self, e):
        """4.5: Tab / Shift+Tab on the row of an experiment / sub-experiment demote /
        promote it (CompareWindow.list_tab). Only while the list itself has the
        focus; a movie's row and every other widget keep the usual Tab."""
        if e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Tab, Qt.Key_Backtab) and \
                not (e.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)):
            fw = QApplication.focusWidget()
            if fw is None or fw is self:
                back = e.key() == Qt.Key_Backtab or bool(e.modifiers() & Qt.ShiftModifier)
                if self.owner.list_tab(back):
                    e.accept()
                    return True
        return super().event(e)


class _LineCombo(QComboBox):
    """The Cell line dropdown: no accidental change by scrolling the list (4.3: never
    by the wheel, not even after it was clicked - the list scrolls instead; the app's
    widgets.WheelGuard does the same for every dropdown)."""

    def wheelEvent(self, e):                                       # noqa: N802
        e.ignore()


class _RowDelegate(QStyledItemDelegate):
    """1.1: rows a little taller than the text - easier to read and to hit."""

    def sizeHint(self, opt, index):                                # noqa: N802
        s = super().sizeHint(opt, index)
        return QSize(s.width(), max(s.height(), opt.fontMetrics.height() + 14))


class _TickDelegate(_RowDelegate):
    """The Use column: a light tick box with a dark tick, seen on dark and light
    lists alike."""

    def initStyleOption(self, opt, index):                         # noqa: N802
        super().initStyleOption(opt, index)
        opt.palette.setColor(QPalette.Base, QColor("#F2F2F2"))
        opt.palette.setColor(QPalette.Text, QColor("#000000"))
        opt.palette.setColor(QPalette.Window, QColor("#808080"))


_LOCK_ICONS: dict = {}


def lock_icon(locked: bool):
    """4.3: a small padlock (closed = locked, solid in the text colour; open = faint),
    drawn here in the theme's colours (no picture file)."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QIcon, QPainter, QPen, QPixmap
    from . import theme as TH
    th = TH.current()
    col = QColor(th.text if locked else th.muted)
    key = (bool(locked), col.name())
    if key in _LOCK_ICONS:
        return _LOCK_ICONS[key]
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    if not locked:
        col.setAlpha(170)
    p.setPen(QPen(col, 3.2))
    p.setBrush(Qt.NoBrush)
    if locked:
        p.drawArc(QRectF(9, 3, 14, 16), 0, 180 * 16)              # the shackle, closed
        p.drawLine(9, 11, 9, 15)
        p.drawLine(23, 11, 23, 15)
    else:
        p.drawArc(QRectF(15, 1, 14, 16), 0, 180 * 16)             # the shackle, open
        p.drawLine(15, 9, 15, 15)
        p.drawLine(29, 9, 29, 11)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawRoundedRect(QRectF(5, 14, 22, 16), 3, 3)                # the body
    p.end()
    ic = QIcon(pm)
    _LOCK_ICONS[key] = ic
    return ic


def _first_number(text: str) -> Optional[float]:
    m = re.search(r"\d+(?:\.\d+)?", str(text))
    return float(m.group(0)) if m else None


class CompareWindow(QDialog):
    ASK_UNKNOWN = True          # ask for a colour of an unknown cell line (tests: False)
    # 1.1 'Open in analysis': {"nd2": movie path, "run": run file} - emitted just before
    # the window closes (the analysis window listens; the start screen reads
    # open_request after exec())
    openRequested = Signal(dict)

    def __init__(self, style: Optional[dict] = None, nd2_path: str = "", out_dir: str = "",
                 image_shape=None, n_timepoints: Optional[int] = None, parent=None,
                 view=None) -> None:
        # 4.4 view mode (view: labadmin.View): an Admin, after their password, LOOKS at
        # another person's analyses. PermissionError for anyone else - checked here,
        # so no menu or other code path can show somebody else's analyses.
        self.view = view
        if view is not None:
            from .. import labadmin
            labadmin.check_view(view)
            nd2_path, out_dir, image_shape, n_timepoints = "", "", None, None
        # this window's small files (compare_window.json, compare_colours.json): in
        # view mode the PERSON's, read once into memory - every 'remember' below then
        # changes only that copy, for this window; nothing is written to their folder
        self._mem_prefs: dict = json.loads(json.dumps(view.prefs)) if view is not None else {}
        self._mem_colours: Dict[str, str] = _names_of(view.colours) if view is not None else {}
        super().__init__(parent)
        self.setWindowTitle("Compare / average runs" if view is None else
                            f"Viewing {view.name}'s analyses (view only)")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.resize(1400, 820)
        self.setWindowState(self.windowState() | Qt.WindowMaximized)   # 1.1: opens maximized
        self.open_request: Optional[dict] = None   # 1.1: set by 'Open in analysis'
        self._kind: Dict[str, str] = {}             # run path -> 'saved' / 'session' / 'export'
        self._note: Dict[str, str] = {}             # run path -> the note saved with it
        self._who: Dict[str, str] = {}              # run path -> who made it ('' = not known)
        self._nd2_path: Dict[str, str] = {}         # run path -> the .nd2's path as saved
        self._n_summary: Dict[str, Optional[int]] = {}   # run path -> cells (summary)
        self.style = GS.coerce(style)
        self.out_dir = out_dir
        self._cells: Dict[str, Dict[int, _Cell]] = {}      # run path -> its cells
        self._items: Dict[str, _RunItem] = {}              # run path -> its tree row
        self._app_ver: Dict[str, str] = {}                 # run path -> 'PD4navV2.7' / 'PeterPiperV1.0' ...
        self._folders: Dict[str, _RunItem] = {}            # movie key -> its folder row
        self._gfolders: Dict[str, _RunItem] = {}           # group name -> its folder row
        gn = self._prefs().get("group_names")
        self._group_names: List[str] = [str(g) for g in (gn if isinstance(gn, list) else [])
                                        if isinstance(g, str) and g.strip()]
        # 4.3: the experiments' order is group_names' order; a locked experiment keeps
        # its place when others are moved ('group_locks' in compare_window.json)
        gl = self._prefs().get("group_locks")
        self._locked: set = {str(g) for g in (gl if isinstance(gl, list) else [])
                             if isinstance(g, str) and g.strip() and not is_sub(g)}
        # 4.2: one row per movie - every analysis of one .nd2 is a set; the row shows
        # the set's current analysis (best, or one chosen with 'Use an older analysis')
        self._set_of: Dict[str, List[str]] = {}            # run path -> its movie's analyses
        self._shown: List[str] = []                        # the analyses shown (one per movie)
        pins = self._prefs().get("analysis_pins")
        self._pins: Dict[str, dict] = {str(k): dict(v) for k, v in pins.items()
                                       if isinstance(v, dict)} if isinstance(pins, dict) else {}
        # 4.2: background loading (never on the UI thread)
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="compare-load")
        self._pending: Dict[str, object] = {}              # run path -> its Future
        self._checking: Dict[str, object] = {}             # shown from memory, file checked
        self._load_errors: Dict[str, str] = {}             # run path -> why it could not load
        self._loaded_sig = _Loaded()
        self._loaded_sig.done.connect(self._on_loaded)
        self._light = False                                # refresh: graph panel only
        self._avg_dirty = False
        self._closing = False
        self._t_open = time.perf_counter()
        self._hover_pts: list = []                         # (name, x, y, err text) per line
        self._combos: Dict[str, QComboBox] = {}     # run path -> its Cell line dropdown
        self._runs: Dict[str, C.Run] = {}           # loaded runs (by path)
        self._colours: Dict[str, str] = {}          # colours chosen here (by run path)
        self._group_colours: Dict[str, str] = {}    # ... and by group name
        self._labels: Dict[str, str] = {}
        # 4.5: the name as typed (or the file's own name), before two different
        # movies with one name are told apart (_tell_apart) - _labels is what is shown
        self._plain: Dict[str, str] = {}
        self._theirs: Dict[str, str] = {}           # run path -> " (Ann's)" or ""
        self._groups: Dict[str, str] = {}
        self._nd2: Dict[str, str] = {}              # run path -> its .nd2 file name
        self._ident: Dict[str, dict] = {}           # run path -> what identifies its .nd2
        self._line_override: Dict[str, str] = {}    # run path -> cell line chosen (dropdown)
        self._dups: Dict[str, List[Tuple[str, str]]] = {}   # run path -> [(twin, reason)]
        self._index_fp: Optional[Dict[str, Tuple[str, int]]] = None
        self._remembered = self._load_remembered()
        prefs = self._prefs()
        cl = prefs.get("cell_lines")
        self._saved_lines: Dict[str, str] = {str(k): str(v) for k, v in cl.items()} \
            if isinstance(cl, dict) else {}
        tb = prefs.get("table")
        self._table_prefs: dict = dict(tb) if isinstance(tb, dict) else {}
        gp = prefs.get("groups")
        self._saved_groups: Dict[str, str] = {str(k): str(v) for k, v in gp.items()
                                              if isinstance(v, str)} \
            if isinstance(gp, dict) else {}
        self._preloaded: Dict[str, object] = {}   # V2.9: runs read in the background
        self._bulk, self._bulk_dirty = 0, False
        lb = prefs.get("labels")
        self._saved_labels: Dict[str, str] = {str(k): str(v) for k, v in lb.items()} \
            if isinstance(lb, dict) else {}
        vw = prefs.get("view")
        self._view_prefs: dict = dict(vw) if isinstance(vw, dict) else {}
        self._sort_v25b = bool(prefs.get("sort_v25b"))
        self._order_v26 = bool(prefs.get("order_v26"))
        self._ckey: Dict[str, str] = {}             # run path -> its content key
        self._copies: Dict[str, List[str]] = {}     # run path -> identical files (not rows)
        self._saved_at: Dict[str, str] = {}         # run path -> ISO time it was saved
        self._dup_sets: List[List[str]] = []        # every set of runs from one .nd2
        self._asked: set = set()
        self._unknown: list = []
        self._unknown_custom: Dict[str, str] = {}
        self._busy = False
        self._restoring = False
        self._widths_touched: set = set()
        self.saved: List[str] = []
        # 4.4: saving in the background, and what waits for the ticked movies to load
        self._bg_tasks: set = set()                 # this window's background saves
        self._after_load: list = []                 # run once every ticked movie is loaded
        self._status_links: Dict[str, object] = {}  # the status line's links
        self._graph_page = "graphs"                 # the graph page last shown
        self.last_star_info: dict = {}              # what the last open_star() found
        self.last_said = ""                         # the status line, as plain text
        self.batch_result: list = []                # [(settings name, what happened)]
        TK.qt_bridge()                              # task ends are heard in this thread

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 8)
        lay.setSpacing(4)
        if self.view is not None:                 # 4.4: the banner that cannot be missed
            self.lbl_view = self._build_view_banner()
            lay.addWidget(self.lbl_view)
        self.lbl_dup = QLabel("")
        self.lbl_dup.setWordWrap(True)
        self.lbl_dup.setStyleSheet("QLabel { color: #FFFFFF; background: #B00020; "
                                   "font-weight: bold; padding: 6px; border-radius: 3px; }")
        self.lbl_dup.setVisible(False)            # 1.1: shown over the graph (right)
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        self.hsplit = split
        lay.addWidget(split, 1)

        # the list (top) and the plot settings (bottom) with a divider you can drag;
        # neither part can be dragged away to nothing. 1.1: the settings always fit
        # (their box is as tall as they need), so no scroll bar is needed.
        self.vsplit = QSplitter(Qt.Vertical)
        self.vsplit.setChildrenCollapsible(False)
        top_w = QWidget()
        ll = QVBoxLayout(top_w)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(4)
        bot_w = QWidget()
        bl = QVBoxLayout(bot_w)
        bl.setContentsMargins(0, 0, 0, 0)
        # 4.2: 'Your experiments' - an experiment row each, one row per movie in it
        self.lbl_title = QLabel("Your experiments")
        f = self.lbl_title.font()
        f.setBold(True)
        f.setPointSizeF(f.pointSizeF() * 1.15)
        self.lbl_title.setFont(f)
        tip(self.lbl_title, "An experiment is your folder of movies from one day or run. Tick "
            "movies (or a whole experiment) to plot them; drag movies into an experiment to "
            "sort them. Each movie is listed once, with its best analysis - right-click it for "
            "an older analysis, to open it in the analysis window or to show its folder. "
            "An experiment can hold sub-experiments: right-click an experiment to put it "
            "inside another one.",
            title="Your experiments")
        self.lbl_help = W.wrapped_label("Tick movies to plot them. Drag movies into an "
                                        "experiment. Right-click a movie for more.", muted=True)
        self.lbl_missing = QLabel("")             # V3.0: runs not on this computer
        self.lbl_missing.setWordWrap(True)
        self.lbl_missing.setProperty("role", "warn")
        self.lbl_missing.setTextFormat(Qt.RichText)
        self.lbl_missing.linkActivated.connect(self._missing_link)
        self.lbl_missing.setVisible(False)
        tip(self.lbl_missing, "Movies in your list whose files are not where they were saved "
            "(another computer, or a moved data folder). 'Find them…' asks for the folder that "
            "holds them now; each is matched exactly and the new place is remembered. "
            "'List them' shows which movies, and where each was saved.",
            title="Not on this computer")
        self.tree = _RunTree(self)
        self.tree.setColumnCount(len(HEADERS))
        self.tree.setHeaderLabels([TITLES.get(h, h) for h in HEADERS])
        for c, h in enumerate(HEADERS):
            if h in HEADER_TIPS:
                self.tree.headerItem().setToolTip(c, HEADER_TIPS[h])
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)    # F2: _rename_current
        self.tree.setRootIsDecorated(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setItemDelegate(_RowDelegate(self.tree))             # 1.1: taller rows
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tip(self.tree, "Tick the movies to plot (ticked = bold). Each experiment is your folder "
            "of movies from one day or run: tick it to plot all its movies, drag movies onto it "
            "to move them there. Hover a movie for its details (date, which save, note, user); "
            "right-click it for an older analysis, 'Open in analysis' and 'Show in folder'. "
            "Double-click a name to rename it.", title="Your experiments")
        hdr = self.tree.header()
        hdr.setSectionsMovable(False)
        hdr.setSectionsClickable(False)
        hdr.setSortIndicatorShown(False)
        hdr.setStretchLastSection(False)
        for c in range(len(HEADERS)):
            hdr.setSectionHidden(c, c not in SHOWN)
        for vis, c in enumerate(SHOWN):
            hdr.moveSection(hdr.visualIndex(c), vis)
        hdr.setSectionResizeMode(QHeaderView.Fixed)
        hdr.setSectionResizeMode(COL_LABEL, QHeaderView.Stretch)
        hdr.setSectionResizeMode(COL_LINE, QHeaderView.Interactive)
        self.tree.setColumnWidth(COL_USE, USE_WIDTH)
        self.tree.setColumnWidth(COL_LINE, 132)
        fm = self.tree.fontMetrics()
        self.tree.setColumnWidth(COL_CELLS, max(56, fm.horizontalAdvance(LOADING) + 16))
        # tick boxes that can be seen on a dark list (a delegate, not a style sheet:
        # a style sheet on the table would also restyle the Cell line dropdowns)
        self.tree.setItemDelegateForColumn(COL_USE, _TickDelegate(self.tree))
        self.tree.itemChanged.connect(self._item_changed)
        self.tree.itemDoubleClicked.connect(self._cell_double)
        self.tree.itemClicked.connect(self._cell_clicked)          # 4.3: the lock
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        self.tree.itemSelectionChanged.connect(self._selection_changed)
        QShortcut(QKeySequence(QKeySequence.Delete), self.tree, self._remove_clicked,
                  context=Qt.WidgetShortcut)
        from .. import platforms as PF
        if PF.IS_MAC:                     # 4.0: a Mac keyboard's delete key is Backspace
            QShortcut(QKeySequence(Qt.Key_Backspace), self.tree, self._remove_clicked,
                      context=Qt.WidgetShortcut)

        # 4.2: two buttons - 'New experiment' and one 'More ▾' for everything else
        self.btn_new = W.button("New experiment", lambda: self._new_group(), "")
        tip(self.btn_new, "Make a new experiment (your folder of movies from one day or run), "
            "then drag movies into it.",
            title="New experiment")
        self.menu_more = QMenu(self)
        self.menu_more.setToolTipsVisible(True)
        self.menu_more.aboutToShow.connect(lambda: self._fill_more_menu(self.menu_more))
        self.btn_more = QPushButton("More ▾")
        self.btn_more.setMenu(self.menu_more)
        tip(self.btn_more, "Add a run file, find your movies in a folder, 'My data is in...', "
            "untick all, open or close every experiment, and every file PeterPiper saved.",
            title="More")
        self._fill_more_menu(self.menu_more)
        if self.view is not None:                 # 4.4: looking only
            who = self.view.name
            self.lbl_title.setText(f"{who}'s experiments")
            self.lbl_help.setText(f"Tick movies to plot them. The experiments, names and "
                                  f"colours are {who}'s - shown as they are, not changed.")
            self.btn_new.setEnabled(False)
            tip(self.btn_new, self._view_tip("a new experiment"), title="View only")
            self.tree.setDragEnabled(False)
            self.tree.setAcceptDrops(False)
            self.tree.setDragDropMode(QAbstractItemView.NoDragDrop)
        head = W.row(self.lbl_title)
        head.layout().addStretch(1)
        head.layout().addWidget(self.btn_new)
        head.layout().addWidget(self.btn_more)
        ll.addWidget(head)
        ll.addWidget(self.lbl_help)
        ll.addWidget(self.lbl_missing)
        ll.addWidget(self.tree, 1)
        self._line_model = QStringListModel(self)
        known = CL.names()
        low = {n.lower() for n in known}
        custom = sorted({str(v) for v in self._saved_lines.values()
                         if str(v).lower() not in low and str(v) != UNKNOWN},
                        key=str.lower)
        self._line_model.setStringList([UNKNOWN] + sorted(known + custom, key=str.lower))

        # 1.1: 'What to show' as a compact grid (two choices per line where they fit)
        box = QGroupBox("What to show")
        g = QGridLayout(box)
        g.setContentsMargins(8, 6, 8, 8)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(5)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)

        def lab(text: str) -> QLabel:
            w = QLabel(text)
            w.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            return w
        self.cmb_mode = QComboBox()
        for key, text in MODES:
            self.cmb_mode.addItem(text, key)
            self.cmb_mode.setItemData(self.cmb_mode.count() - 1, MODE_TIPS[key], Qt.ToolTipRole)
        self.cmb_mode.setToolTip(
            "Each run: one line per dish (its cells). Groups - mean of dish means: the "
            "replicate statistic (each dish counts once; n = dishes). Groups - pooled cells: "
            "every cell of the group as one sample (n = cells) - for reference only, cells of "
            "one dish are not independent replicates.")
        self.cmb_mode.currentIndexChanged.connect(lambda _i: self._mode_changed())
        g.addWidget(lab("Show"), 0, 0)
        g.addWidget(self.cmb_mode, 0, 1)
        # V2.7: the plot builder - Y measure vs Time or vs another measure, an
        # optional right Y axis. The Y measure is kept in cmb_comp / cmb_q (not
        # shown), which every time-course path below reads.
        self.cmb_comp = QComboBox()
        self.cmb_comp.currentIndexChanged.connect(lambda _i: self._fill_quantities())
        self.cmb_q = QComboBox()
        self.cmb_q.currentIndexChanged.connect(lambda _i: self.refresh())
        self.cmb_comp.hide()
        self.cmb_q.hide()
        self.row_y = MeasureRow(None)
        self.row_y.setToolTip("What goes on the Y axis.")
        self.row_y.changed.connect(self._y_changed)
        g.addWidget(lab("Plot"), 1, 0)
        g.addWidget(self.row_y, 1, 1, 1, 3)
        self.row_x = MeasureRow([("Time", XP.TIME), ("Timepoint", XP.TIMEPOINT)])
        self.row_x.setToolTip("vs = what goes on the X axis: Time (the usual time course), "
                              "Timepoint (frame numbers), or another measure of the same cells.")
        self.row_x.changed.connect(self._spec_changed)
        g.addWidget(lab("vs"), 2, 0)
        g.addWidget(self.row_x, 2, 1, 1, 3)
        self.row_y2 = MeasureRow([("none", "")])
        self.row_y2.setToolTip("Optional: a second measure on a right Y axis (dashed lines), "
                               "against the same X - for two measures with different units.")
        self.row_y2.changed.connect(self._spec_changed)
        self.lbl_y2 = lab("Right Y axis")
        g.addWidget(self.lbl_y2, 3, 0)
        g.addWidget(self.row_y2, 3, 1, 1, 3)
        self.cmb_points = QComboBox()
        for key, text in XP.POINTS:
            self.cmb_points.addItem(text, key)
            self.cmb_points.setItemData(self.cmb_points.count() - 1, XP.POINTS_EXPLAIN[key],
                                        Qt.ToolTipRole)
        self.cmb_points.setToolTip("Trajectory: one point per timepoint (mean of the cells, "
                                   "error bars on X and Y), joined in time order. Each cell: "
                                   "one dot per cell (per dish for 'mean of dish means').")
        self.cmb_points.currentIndexChanged.connect(lambda _i: self._spec_changed())
        self.sp_at = QSpinBox()
        self.sp_at.setRange(-100000, 100000)
        self.sp_at.setPrefix("frame ")
        self.sp_at.setToolTip("Frames after each run's baseline (0 = the baseline timepoint).")
        self.sp_to = QSpinBox()
        self.sp_to.setRange(-100000, 100000)
        self.sp_to.setPrefix("to ")
        for sp in (self.sp_at, self.sp_to):
            sp.valueChanged.connect(lambda _v: self._spec_changed())
        self.lbl_points = lab("Points")
        self.wid_points = W.row(self.cmb_points, self.sp_at, self.sp_to)
        self.wid_points.layout().addStretch(1)
        g.addWidget(self.lbl_points, 4, 0)
        g.addWidget(self.wid_points, 4, 1, 1, 3)
        self.chk_own_base = QCheckBox("Each run's own saved baseline")
        self.chk_own_base.setChecked(True)
        self.chk_own_base.setToolTip("Untick to use the same baseline timepoint for every run.")
        self.chk_own_base.toggled.connect(self._base_toggled)
        self.sp_base = QSpinBox()
        self.sp_base.setRange(1, 100000)
        self.sp_base.setPrefix("T")
        self.sp_base.setEnabled(False)
        self.sp_base.valueChanged.connect(lambda _v: self.refresh())
        brow = W.row(self.chk_own_base, self.sp_base)
        brow.layout().addStretch(1)
        g.addWidget(lab("Baseline"), 5, 0)
        g.addWidget(brow, 5, 1)
        self.cmb_err = QComboBox()
        for v in GS.ERRORS:
            self.cmb_err.addItem({"SEM": "mean ± SEM", "SD": "mean ± SD", "95% CI":
                                  "mean ± 95% CI", "none": "mean only"}[v], v)
        for i, v in enumerate(GS.ERRORS):
            self.cmb_err.setItemData(i, ERROR_TIPS.get(v, ""), Qt.ToolTipRole)
        self.cmb_err.setToolTip("SEM = SD / sqrt(n), SD with n - 1; n = cells (each run, "
                                "pooled) or dishes (mean of dish means) with a value at "
                                "that time.")
        # V3.0: one error choice everywhere - your graph look's (mean ± SD by default),
        # shared with the main window, the exports and the Prism files
        self.cmb_err.setCurrentIndex(max(0, self.cmb_err.findData(self.style.error)))
        self.cmb_err.currentIndexChanged.connect(self._err_changed)
        g.addWidget(lab("Error"), 5, 2)
        g.addWidget(self.cmb_err, 5, 3)
        self.ed_title = QLineEdit()
        self.ed_title.setPlaceholderText("automatic: <quantity> - <compartment>")
        self.ed_title.textChanged.connect(lambda _t: self.refresh())
        g.addWidget(lab("Title"), 6, 0)
        g.addWidget(self.ed_title, 6, 1)
        from .. import kinetics as K
        self.cmb_graph = QComboBox()
        self.cmb_graph.addItem("Time course", GRAPH_TIME)
        self.cmb_graph.setItemData(0, "The measure (Y) against the X you chose - lines, one per "
                                      "run or group.", Qt.ToolTipRole)
        for key, name, _u in K.PARAMS:
            self.cmb_graph.addItem(f"Kinetics: {name}", key)
            self.cmb_graph.setItemData(self.cmb_graph.count() - 1,
                                       KIN_TIPS.get(key, "") + " Each dish is a dot; groups show "
                                       "the mean ± the chosen error across dishes. Needs X = Time.",
                                       Qt.ToolTipRole)
        self.cmb_graph.setToolTip(
            "Time course, or how fast each dish responds after its baseline (from the dish "
            "mean curve, nothing fitted): t½ max = first time the curve is half-way from the "
            "baseline level to its maximum; initial rise slope = straight line from the "
            "baseline to the first frame past half-max; maximum rate = steepest frame-to-frame "
            "step. Each dish is a dot; groups show the mean ± the chosen error across dishes.")
        self.cmb_graph.currentIndexChanged.connect(lambda _i: self._view_changed())
        g.addWidget(lab("Graph"), 0, 2)
        g.addWidget(self.cmb_graph, 0, 3)
        self.chk_window = QCheckBox("Kinetics: same time window for every movie")
        self.chk_window.setChecked(True)
        self.chk_window.setToolTip(
            "On (recommended): every dish is measured from its baseline to the same time - "
            "the end of the shortest dish shown - so a movie that simply ran longer does not "
            "get a bigger maximum and a later t½. Off: each dish to its own last frame.")
        self.chk_window.toggled.connect(lambda _on: self._view_changed())
        g.addWidget(self.chk_window, 6, 2, 1, 2)
        self.lbl_sentence = W.wrapped_label("")
        self.lbl_sentence.setStyleSheet("font-weight: bold;")
        self.lbl_sentence.setVisible(False)
        g.addWidget(self.lbl_sentence, 7, 0, 1, 4)
        self.lbl_problem = W.wrapped_label("")           # V2.8: plots that make no sense
        self.lbl_problem.setProperty("role", "danger")
        self.lbl_problem.setVisible(False)
        g.addWidget(self.lbl_problem, 8, 0, 1, 4)
        bl.addWidget(box)
        bl.addStretch(1)

        # V2.8: the file types and kinetics graphs live in the Save dialog
        self._save_opts = QDialog(self)
        self._save_opts.setWindowTitle("Save")
        sl = QVBoxLayout(self._save_opts)
        sl.addWidget(W.wrapped_label("Save what is shown as these files (nothing is "
                                     "overwritten; a log of every save: 'More ▾ > Every saved "
                                     "file...' on the left)."))
        self.chk_fmt: Dict[str, QCheckBox] = {}
        fr = QWidget()
        fl = QGridLayout(fr)
        fl.setContentsMargins(0, 0, 0, 0)
        for i, (key, text, on) in enumerate(FORMATS):
            cb = QCheckBox(text)
            cb.setChecked(on)
            self.chk_fmt[key] = cb
            cb.toggled.connect(lambda _on: self._save_view_prefs())
            fl.addWidget(cb, i // 4, i % 4)
        sl.addWidget(fr)
        self.chk_kin: Dict[str, QCheckBox] = {}
        kr = QWidget()
        kl = QGridLayout(kr)
        kl.setContentsMargins(0, 0, 0, 0)
        lab_k = QLabel("Kinetics add-on (optional):")
        lab_k.setToolTip("Off unless you tick one: how fast each dish responds (t½ max, "
                         "initial slope ...), each as its own graph and in the tables.")
        kl.addWidget(lab_k, 0, 0)
        for i, (key, name, _u) in enumerate(K.PARAMS):
            cb = QCheckBox(name)
            cb.setChecked(key in K.DEFAULT_SAVE)
            cb.setToolTip("Also save this kinetics graph (each dish a dot, mean ± error across "
                          "dishes) in every ticked picture format and as a .prism with the graph "
                          "made; the kinetics tables go into the CSV / Excel files.")
            cb.toggled.connect(lambda _on: self._save_view_prefs())
            self.chk_kin[key] = cb
            kl.addWidget(cb, 1 + i // 3, i % 3)
        sl.addWidget(kr)
        sl.addWidget(W.row(W.button("Choose name and folder...", self._save_opts.accept,
                                    strong=True),
                           W.button("Cancel", self._save_opts.reject)))
        self.btn_save = W.button(
            "Save...", self._save_clicked,
            "One .prism in the PeterPiper template look (one data set per line, legend; for groups "
            "the dish means are the replicates, so Prism computes mean ± SEM across dishes), "
            "the picture as shown (PNG / JPEG / SVG / TIFF / PDF) and the tables (CSV / Excel: "
            "the plotted numbers; for groups also each dish's mean and the pooled cells). "
            "Existing files are never replaced.", strong=True)
        self.menu_save = QMenu(self)
        self.menu_save.setToolTipsVisible(True)
        self.menu_save.addAction("Save plot settings...", self._save_plot_settings).setToolTip(
            "This plot (what is plotted against what, what is shown, error, baseline, title, "
            "file types, kinetics graphs) as a named settings file.")
        self.menu_save.addAction("Load plot settings...", self._load_plot_settings).setToolTip(
            "Plot the ticked runs the way a saved settings file says.")
        self.menu_save.addAction("Batch save...", self._batch_save).setToolTip(
            "Pick several saved plot settings: each is plotted for the ticked runs and saved "
            "(every ticked file type) into one folder.")
        self.menu_save.addSeparator()
        self.menu_save.addAction("Prism style templates...", self._templates).setToolTip(
            "Your two Prism template files: change the look in Prism once, every .prism uses "
            "it from then on.")
        self.btn_save_more = QPushButton("More ▾")
        self.btn_save_more.setMenu(self.menu_save)
        self.btn_save_more.setToolTip("Plot settings (save, load, batch save) and the Prism "
                                      "style templates.")
        self._settings_scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(bot_w)
        top_w.setMinimumHeight(150)
        self.vsplit.addWidget(top_w)
        self.vsplit.addWidget(scroll)
        self.vsplit.setStretchFactor(0, 1)
        self.vsplit.setStretchFactor(1, 0)
        left = self.vsplit
        left.setMinimumWidth(420)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        pg.setConfigOption("background", "w")
        pg.setConfigOption("foreground", "k")
        # V2.8: what the graph shows - toggles, reset, the hover readout
        self.chk_yerr = QCheckBox("Y error bars")
        self.chk_yerr.setChecked(True)
        self.chk_yerr.setToolTip("Error bars (or the band) on the Y values: the error chosen "
                                 "under 'Error'.")
        self.chk_xerr = QCheckBox("X error bars")
        self.chk_xerr.setToolTip("When X is a measure: error bars on the X values too (off by "
                                 "default - with many cells they are wide and hide the curve).")
        self.chk_cells = QCheckBox("Each cell")
        self.chk_cells.setToolTip("Draw every cell (each run, pooled) or every dish (mean of dish "
                                  "means) faintly behind its mean, to see the spread and any "
                                  "odd cell.")
        for cb in (self.chk_yerr, self.chk_xerr, self.chk_cells):
            cb.toggled.connect(lambda _on: self.refresh())
        self.btn_reset = W.button("Reset zoom", self._reset_zoom,
                                  "Drag with the left mouse button to move, scroll to zoom; "
                                  "this shows everything again.")
        trow = W.row(self.chk_yerr, self.chk_xerr, self.chk_cells)
        trow.layout().addStretch(1)
        trow.layout().addWidget(self.btn_reset)
        rl.addWidget(trow)
        rl.addWidget(self.lbl_dup)
        self.plot = pg.PlotWidget()
        self.plot.setMenuEnabled(False)
        self.legend = self.plot.addLegend(offset=(10, 10))
        for ax in ("left", "bottom", "right"):     # the values as they are (no 'x0.001')
            self.plot.getAxis(ax).enableAutoSIPrefix(False)
        self.legend.setToolTip("Click a legend entry to hide / show that line.")
        rl.addWidget(self.plot, 1)
        self.lbl_hover = W.wrapped_label("Hover a point to read its values. Click a legend "
                                         "entry to hide that line.", muted=True)
        rl.addWidget(self.lbl_hover)
        self.plot.scene().sigMouseMoved.connect(self._hover)
        self.lbl_info = W.wrapped_label("", muted=True)
        rl.addWidget(self.lbl_info)
        self.lbl_warn = W.wrapped_label("")
        self.lbl_warn.setProperty("role", "warn")
        self.lbl_warn.setVisible(False)
        rl.addWidget(self.lbl_warn)
        srow = W.row(self.btn_save, self.btn_save_more)
        srow.layout().addStretch(1)
        # 1.2: a clear way out at the bottom right - exactly what the window's X does
        self.btn_close = W.button("Close", self.close,
                                  "Close this window (the same as its X); your choices here "
                                  "are remembered for next time.")
        srow.layout().addWidget(self.btn_close)
        rl.addWidget(srow)
        right.setMinimumWidth(360)
        # 4.0: the graph builder is the main page; the averages are the second page
        srow.layout().removeWidget(self.btn_close)
        rl.removeWidget(self.lbl_dup)
        self.page_avg = right
        self.builder = GraphBuilder(multi_run=True)
        self.builder.cell_clicked.connect(self._builder_cell)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self.builder, "Graphs across runs")
        self.tabs.addTab(right, "Averages && kinetics")
        self.tabs.setTabToolTip(0, "Any per-cell measure of the ticked movies, against time or "
                                   "another measure - one line per movie, experiment or cell "
                                   "line, or all pooled.")
        self.tabs.setTabToolTip(1, "The time course of each movie's or experiment's mean "
                                   "(replicate dishes), kinetics, and saving as Prism / Excel / "
                                   "pictures.")
        # 4.4: the starred graphs (a third page) and the star button in the pages' corner
        from .starsview import StarGallery
        self.gallery = StarGallery()
        self.tabs.addTab(self.gallery, "★ Starred")
        self.tabs.setTabToolTip(2, "The graphs you starred, each kept with its movies: open "
                                   "one again, use it on other movies, send it to Prism or "
                                   "save its picture.")
        self.gallery.openRequested.connect(lambda sid: self.open_star(sid))
        self.gallery.useRequested.connect(lambda sid: self.use_star(sid))
        self.gallery.prismRequested.connect(lambda sid: self.star_to_prism(sid))
        self.gallery.pictureRequested.connect(lambda sid: self.star_picture(sid))
        self.gallery.changed.connect(self._star_count)
        self.gallery.said.connect(lambda text, role: self.say(html.escape(text), role))
        self.btn_star = W.button(STAR_TEXT, lambda: self.star_now())
        tip(self.btn_star, "Keep the graph shown now, with the movies it is made from. One "
                           "click - find it again under <b>★ Starred</b>, where you can open "
                           "it, use it on other movies, send it to Prism or save its picture.",
            title="Star this graph")
        self.btn_star.setAccessibleName("Star this graph")
        self._stars_n = 0
        self._fitting_tabs = False
        self.tabs.setCornerWidget(self.btn_star, Qt.TopRightCorner)
        self.tabs.installEventFilter(self)       # (the row of tabs: _fit_tab_row)
        self.tabs.currentChanged.connect(self._page_changed)
        rwrap = QWidget()
        rwl = QVBoxLayout(rwrap)
        rwl.setContentsMargins(0, 0, 0, 0)
        rwl.setSpacing(4)
        rwl.addWidget(self.lbl_dup)
        rwl.addWidget(self.tabs, 1)
        # 4.4: a calm line for what was saved / starred (with 'Show in folder'), the
        # background jobs still running, then Close
        self.lbl_status = QLabel("")
        self.lbl_status.setTextFormat(Qt.RichText)
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_status.linkActivated.connect(self._status_link)
        from .taskstatus import TaskStatusButton
        self.task_status = TaskStatusButton(self, hide_when_idle=True)
        crow = W.row(self.lbl_status, self.task_status, self.btn_close)
        crow.layout().setStretch(0, 1)
        rwl.addWidget(crow)
        self._star_count()
        rwrap.setMinimumWidth(360)
        split.addWidget(rwrap)
        self._rd: Dict[str, object] = {}          # run path -> graphbuilder.RunData
        split.setStretchFactor(0, 2)         # 4.1: the runs list stays narrow ...
        split.setStretchFactor(1, 5)         # ... and the graph builder gets the room
        split.setSizes([420, 940])
        self.setMinimumSize(900, 560)
        self._cap_combos()
        self.vsplit.setSizes([2000, scroll.minimumHeight()])
        split.splitterMoved.connect(lambda *_a: self._fit_settings())
        QShortcut(QKeySequence(Qt.Key_F2), self.tree, self._rename_current,
                  context=Qt.WidgetShortcut)
        from .. import platforms as PF
        if PF.IS_MAC:                     # 4.0: Finder renames with Return
            QShortcut(QKeySequence(Qt.Key_Return), self.tree, self._rename_current,
                      context=Qt.WidgetShortcut)
        self._selection_changed()

        self._width_timer = QTimer(self)
        self._width_timer.setSingleShot(True)
        self._width_timer.setInterval(400)
        self._width_timer.timeout.connect(self._save_table_state)
        # 4.2: background results are put in the list / graph a moment after they
        # arrive (several arriving together: one update)
        self._apply_timer = QTimer(self)
        self._apply_timer.setSingleShot(True)
        self._apply_timer.setInterval(30)
        self._apply_timer.timeout.connect(self._apply_loaded)
        if self.view is not None:         # 4.4: the graph panel's own exports too
            self.builder.path_guard = lambda p: self.view_folder_problem(Path(str(p)).parent)
            self.btn_close.setToolTip(
                f"Close this view (the same as its X). Nothing of {self.view.name}'s was "
                "changed; the ticks you made here are not kept.")
        self._restore_table_layout()
        self._fill_default_list(nd2_path, out_dir, image_shape, n_timepoints)
        self._missing_note()
        self._sync_levels()                 # 4.5: Show's sub-experiment choices, if any
        self._restore_view()
        sp_ = self._table_prefs.get("splits11")    # 1.1 layout: earlier sizes do not fit it
        if isinstance(sp_, list) and len(sp_) == 2:          # 4.2: the left / right split
            sz = sp_[1]                                       # is per page (_apply_split)
            try:
                if isinstance(sz, list) and len(sz) == 2 and all(int(v) > 100 for v in sz):
                    self.vsplit.setSizes([int(v) for v in sz])
            except (TypeError, ValueError):
                pass
        for w in (self.hsplit, self.vsplit):
            w.splitterMoved.connect(lambda *_a: self._width_timer.start())
        hdr.sectionResized.connect(self._section_resized)
        if hasattr(self.builder, "set_line_options"):     # 4.2 graph panel: 'One line per'
            self.builder.set_line_options(self._line_options())
        self._line_opts_set = True                # (4.5: _sync_levels keeps them right)
        self._restore_builder()
        self._fit_settings()
        self._last_page = self.page()
        self._apply_split(self.page())
        self.refresh()
        self.open_ms = (time.perf_counter() - self._t_open) * 1000.0   # 4.2: measured

    # ------------------------------------- 4.4: view mode (an Admin looks, view only)
    def _prefs(self) -> dict:
        """This window's remembered choices: the user's file, or - view mode - the
        copy in memory of the viewed person's."""
        if self.view is not None:
            return json.loads(json.dumps(self._mem_prefs))
        return load_prefs()

    def _update_prefs(self, **parts) -> None:
        if self.view is not None:
            self._mem_prefs.update(json.loads(json.dumps(parts, default=str)))
            return
        update_prefs(**parts)

    def _load_remembered(self) -> Dict[str, str]:
        return dict(self._mem_colours) if self.view is not None else load_remembered()

    def _remember(self, name: str, colour: str) -> None:
        if self.view is not None:
            self._mem_colours[str(name).strip().lower()] = colour
            return
        remember(name, colour)

    def _forget(self, name: str) -> None:
        if self.view is not None:
            self._mem_colours.pop(str(name).strip().lower(), None)
            return
        forget(name)

    def view_only(self, what: str = "", quiet: bool = False) -> bool:
        """True in view mode - the caller then changes nothing. what: the thing that
        stays as it is ('experiments', 'names' ...), said in the line at the bottom."""
        if self.view is None:
            return False
        if not quiet and hasattr(self, "lbl_status"):
            self.say(f"View only: {html.escape(self.view.name)}'s "
                     f"{html.escape(what or 'analyses')} stay as they are.", "warn")
        return True

    def _view_tip(self, what: str) -> str:
        return (f"Not in view mode: {what} would change {self.view.name}'s work. You are "
                f"only looking.")

    def view_folder_problem(self, folder) -> str:
        """View mode: '' when files may be saved into `folder`, else why not - a
        folder of the viewed person (their profile, their results) is never written."""
        if self.view is None or not folder:
            return ""
        from .. import labadmin
        f = str(folder)
        mine = [results_folder(p) for p in list(self._cells)
                + [q for qs in self._copies.values() for q in qs]]
        if labadmin.belongs_to(self.view.name, f) or \
                any(labadmin._inside(f, r) for r in mine):         # noqa: SLF001
            return (f"That folder is {self.view.name}'s - nothing of theirs is changed. "
                    f"Choose a folder of your own.")
        return ""

    def _build_view_banner(self) -> QLabel:
        from . import theme as TH
        t = TH.current()
        v = self.view
        gone = {"left": " (left the lab)", "removed": " (not on the start list)"}.get(
            v.state, "")
        lab = QLabel(f"Viewing <b>{html.escape(v.name)}</b>'s analyses{gone} - "
                     "<b>view only</b>. Nothing of theirs is changed. What you save goes to "
                     "your own folder.")
        lab.setTextFormat(Qt.RichText)
        lab.setWordWrap(True)
        lab.setObjectName("viewBanner")
        lab.setStyleSheet(f"QLabel#viewBanner {{ background: {t.accent}; color: "
                          f"{t.accent_text}; padding: 7px 12px; border-radius: 4px; "
                          f"font-weight: 600; }}")
        from .. import labadmin
        tip(lab, f"You ({html.escape(v.admin)}) are looking at {html.escape(v.name)}'s list "
                 "of analyses as an Admin. You can tick movies, make graphs, star them and "
                 "save graphs, tables and Prism files - they go to<br>"
                 f"{html.escape(plain_path(labadmin.view_save_folder(v.name)))}<br>"
                 f"Their experiments, names and colours are shown as {html.escape(v.name)} "
                 "set them and cannot be changed here; nothing is written into their "
                 "profile or next to their files.", title="View only")
        return lab

    # ------------------------------------------------------ list layout
    def _restore_table_layout(self) -> None:
        """4.2: the list shows four columns (tick, movie, cell line, cells); only the
        Cell line column's width is remembered. Older remembered layouts (order,
        sort, hidden columns) are kept in the file but not used."""
        w = (self._table_prefs.get("widths") or {}) if isinstance(
            self._table_prefs.get("widths"), dict) else {}
        try:
            v = int(w.get("Cell line") or 0)
        except (TypeError, ValueError):
            v = 0
        if 100 <= v <= 320:
            self._restoring = True
            try:
                self.tree.setColumnWidth(COL_LINE, v)
            finally:
                self._restoring = False

    def _fit_columns(self) -> None:
        """4.2: nothing to fit (the movie name stretches); kept for older callers."""

    def _restore_sort(self) -> None:
        """4.2: no sorting by column - movies are in name order inside each experiment
        (natural order: dish 2 before dish 10). Kept for older callers."""

    def _section_resized(self, logical: int, _old: int, new: int) -> None:
        if logical == COL_LINE and new > 0:       # 4.3: the experiments' counts still fit
            for g, it in getattr(self, "_gfolders", {}).items():
                ms = self.group_movies(g)
                was, self._busy = self._busy, True
                try:
                    it.setText(COL_LINE, self.count_text(
                        sum(1 for q in ms if self._is_on(q)), len(ms)))
                finally:
                    self._busy = was
        if self._restoring or self._busy or new <= 0 or logical != COL_LINE:
            return
        self._widths_touched.add(logical)
        self._width_timer.start()

    def _save_table_state(self) -> None:
        """The Cell line column's width (if changed) and the dividers ->
        compare_window.json (the rest of 'table' is left as it was)."""
        if self._restoring:
            return
        w = self._table_prefs.get("widths")
        widths = dict(w) if isinstance(w, dict) else {}
        for c in self._widths_touched:
            if self.tree.columnWidth(c) > 0:
                widths[HEADERS[c]] = int(self.tree.columnWidth(c))
        sp = self._table_prefs.get("splits42")
        sp = dict(sp) if isinstance(sp, dict) else {}
        if getattr(self, "tabs", None) is not None and self.isVisible() and \
                self.tabs.currentIndex() != 2 and all(v > 0 for v in self.hsplit.sizes()):
            # (sizes of a shown window only; 4.4: not on the Starred page - it borrows
            # the graph page's width)
            sp[self.page()] = list(self.hsplit.sizes())
        self._table_prefs = dict(self._table_prefs, widths=widths, splits42=sp)
        if self.isVisible():
            self._table_prefs["splits11"] = [list(self.hsplit.sizes()),
                                             list(self.vsplit.sizes())]
        self._update_prefs(table=self._table_prefs)

    def _apply_split(self, page: str) -> None:
        """4.2: the left side's width on this page - as the user left it there; else
        narrow on the graph page (the list needs little room) and, on the averages
        page, as 4.1 left it (its settings box needs more)."""
        sp = self._table_prefs.get("splits42")
        sz = (sp or {}).get(page) if isinstance(sp, dict) else None
        if page == "average" and sz is None:
            old = self._table_prefs.get("splits11")
            sz = old[0] if isinstance(old, list) and len(old) == 2 else None
        total = sum(self.hsplit.sizes())
        if total < 600:                       # not laid out yet: the window's width
            total = max(900, self.width() - 20)
        try:
            if isinstance(sz, list) and len(sz) == 2 and all(int(v) > 100 for v in sz):
                left = int(sz[0])             # the width the user left (in pixels)
            elif page == "graphs":
                left = min(520, max(440, total // 3))
            else:
                return
        except (TypeError, ValueError):
            return
        left = max(self.vsplit.minimumWidth(), min(left, total - 380))
        was, self._restoring = self._restoring, True
        try:
            self.hsplit.setSizes([left, max(1, total - left)])
        finally:
            self._restoring = was

    def showEvent(self, e) -> None:                                # noqa: N802
        super().showEvent(e)
        if not getattr(self, "_shown_once", False):    # 4.2: sizes once laid out
            self._shown_once = True
            QTimer.singleShot(0, lambda: self._apply_split(self.page()))

    def done(self, r: int) -> None:                                # noqa: D401
        self._flush_state()
        super().done(r)

    def closeEvent(self, e) -> None:                               # noqa: N802
        self._flush_state()
        super().closeEvent(e)

    def _flush_state(self) -> None:
        if self._width_timer.isActive():
            self._width_timer.stop()
        self._save_table_state()
        self._save_view_prefs()
        self._closing = True              # 4.2: loads still running finish unseen
        for fu in list(self._pending.values()):
            try:
                fu.cancel()
            except Exception:                                      # noqa: BLE001
                pass
        try:
            self._pool.shutdown(wait=False, cancel_futures=True)
        except TypeError:                                          # very old Python
            self._pool.shutdown(wait=False)

    # ------------------------------------------- remembered choices (V2.6)
    def _group_keys(self, path: str) -> List[str]:
        """Where a run's group is remembered: its file, then its .nd2."""
        q = (self._ident.get(path) or {}).get("quick")
        return [f"path:{self._norm(path)}"] + ([f"fp:{q}"] if q else [])

    def _remember_group(self, path: str) -> None:
        g = self._groups.get(path, "").strip()
        for k in self._group_keys(path):
            if g:
                self._saved_groups[k] = g
            else:
                self._saved_groups.pop(k, None)
        d = self._prefs().get("groups")
        d = dict(d) if isinstance(d, dict) else {}
        for k in self._group_keys(path):
            if g:
                d[k] = g
            else:
                d.pop(k, None)
        self._update_prefs(groups=d)

    def _remember_label(self, path: str) -> None:
        k = f"path:{self._norm(path)}"
        lab = self.plain_name(path)
        d = self._prefs().get("labels")
        d = dict(d) if isinstance(d, dict) else {}
        if lab and lab != Path(self._nd2.get(path, path)).stem:
            d[k] = lab
        else:
            d.pop(k, None)
        self._saved_labels = d
        self._update_prefs(labels=d)

    def _save_view_prefs(self) -> None:
        """Ticked runs, what is shown and the kinetics choices -> compare_window.json."""
        if self._restoring or not hasattr(self, "chk_kin"):
            return
        self._view_prefs = dict(
            ticked=[f"path:{self._norm(p)}" for p in self._paths if self._is_on(p)],
            mode=self.shown_mode(), comp=self.cmb_comp.currentData() or "",
            quantity=self.cmb_q.currentText(), graph=self.graph(),
            spec=(self.spec().to_dict() if self.spec() else None),
            kinetics=[k for k, cb in self.chk_kin.items() if cb.isChecked()],
            same_window=self.chk_window.isChecked(), error=self.style.error, kin_v40=True)
        self._update_prefs(view=self._view_prefs)

    def _restore_view(self) -> None:
        """Tick the runs ticked last time and show what was shown."""
        v = self._view_prefs
        if not v:
            return
        self._restoring = True
        try:
            kin = v.get("kinetics")
            # 4.0: kinetics are an add-on - ticks remembered by 1.2 (which ticked two by
            # default) are not carried over
            if isinstance(kin, list) and v.get("kin_v40"):
                for k, cb in self.chk_kin.items():
                    cb.setChecked(k in kin)
            if isinstance(v.get("same_window"), bool):
                self.chk_window.setChecked(v["same_window"])
            i = self.cmb_graph.findData(v.get("graph") or GRAPH_TIME)
            self.cmb_graph.setCurrentIndex(max(0, i))
            self.set_mode(str(v.get("mode") or "runs"))
            tk = v.get("ticked")
            want = {str(k) for k in tk} if isinstance(tk, list) else set()
            # 4.2: a remembered analysis ticks its MOVIE (the movie's current analysis);
            # the runs load in the background
            on = []
            for p in list(self._cells):
                if any(f"path:{self._norm(q)}" in want for q in [p] + self._copies.get(p, [])):
                    on.append(self.current_analysis(p))
            with self._ticking(on):
                for p in dict.fromkeys(on):
                    if p in self._cells and not self._is_on(p):
                        self._use(p).setCheckState(Qt.Checked)      # starts loading it
            self._view_wanted = dict(comp=v.get("comp"), quantity=v.get("quantity"),
                                     spec=v.get("spec"))
            self._apply_wanted_view()
        finally:
            self._restoring = False

    def _apply_wanted_view(self) -> None:
        """The averages page's measure as last time - once its ticked runs are
        loaded (4.2: they load in the background)."""
        v = getattr(self, "_view_wanted", None)
        if not v or self._loading_count():
            return
        self._view_wanted = None
        was = self._restoring
        self._restoring = True
        try:
            i = self.cmb_comp.findData(v.get("comp"))
            if i >= 0:
                self.cmb_comp.setCurrentIndex(i)
            i = self.cmb_q.findText(str(v.get("quantity") or ""))
            if i >= 0:
                self.cmb_q.setCurrentIndex(i)
            self._sync_y_row()
            sp = XP.Spec.from_dict(v.get("spec")) if isinstance(v.get("spec"), dict) else None
            if sp is not None:
                self.set_spec(sp)
        except Exception:                                          # noqa: BLE001
            pass                              # an odd remembered view: the defaults
        finally:
            self._restoring = was

    # ------------------------------------------------------------ the list
    @property
    def _paths(self) -> List[str]:
        """The movies in the list (4.2: each movie's current analysis - one row per
        movie), in the order shown (top to bottom, through the experiments)."""
        out = []

        def walk(it):
            p = it.data(0, PATH_ROLE)
            if p and it.data(0, FOLDER_ROLE) is None and it.data(0, GROUP_ROLE) is None:
                out.append(str(p))
            for j in range(it.childCount()):
                walk(it.child(j))
        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))
        return out

    def _use(self, path: str) -> _Cell:
        return self._cells[path][COL_USE]

    def _is_on(self, path: str) -> bool:
        return path in self._cells and self._use(path).checkState() == Qt.Checked

    def _fill_default_list(self, nd2_path, out_dir, image_shape, n_timepoints) -> None:
        from ..roifile import read_summary

        def read_all(progress):                     # V2.9: in the background, with a bar
            paths = []
            lo = 0.3 if nd2_path else 0.0            # 1.2: the share of the bar for the search
            if nd2_path:
                progress(None, "Looking for earlier analyses of this movie...",
                         detail=str(nd2_path))
                try:
                    prev = [r for r in history.find_previous_runs(
                        nd2_path, out_dir, image_shape, n_timepoints,
                        progress=lambda f, t: progress(lo * f, t)) if r.tracked]
                    paths += [r.path for r in sorted(prev, key=lambda r: r.kind == "session")]
                except Exception:                                  # noqa: BLE001
                    pass
            # files you saved (export ROI files, Save ROIs now) first: an autosaved
            # session with the same contents then joins that file's row (one analysis
            # = one row)
            # 4.4 view mode: the viewed person's list, only read (never the Admin's)
            idx = history.indexed_runs() if self.view is None else \
                history.indexed_runs(folder=self.view.folder)
            paths += [r["path"] for r in idx if r.get("kind") != "session"]
            paths += [r["path"] for r in idx if r.get("kind") == "session"]
            for i, p in enumerate(paths):           # each file read once (remembered)
                progress(lo + (1 - lo) * i / max(1, len(paths)), "Reading your saved runs",
                         detail=W.count_detail(i + 1, len(paths), "run", p))
                read_summary(p)
            return paths
        paths = W.run_with_progress(
            self.parent(), "Reading your saved runs" if self.view is None else
            f"Reading {self.view.name}'s saved analyses", read_all)
        self._defer_tree = True               # 4.2: the list is made once, at the end
        try:
            for p in paths:
                self.add_run_file(p, quiet=True, check=False)
        finally:
            self._defer_tree = False
        self._mark_duplicates()

    def _norm(self, p: str) -> str:
        """A path as a key: case and slash direction ignored on every system
        (Windows and Mac disks both ignore case; a run saved on Windows may be
        compared on a Mac, where its 'E:\...' path is kept as written)."""
        s = plain_path(str(p)).replace("\\", "/")
        if not re.match(r"^[A-Za-z]:/|^//", s):         # this computer's own kind of path
            s = os.path.abspath(s).replace("\\", "/")
        return s.casefold()

    def _row_of(self, path: str) -> Optional[str]:
        """The analysis (row key) a file belongs to - itself or a row it is an
        identical copy of; None = not in the list."""
        key = self._norm(path)
        for p in self._cells:
            if key in [self._norm(q) for q in [p] + self._copies.get(p, [])]:
                return p
        return None

    def add_run_file(self, path: str, quiet: bool = False, check: bool = True) -> bool:
        """Add a run to the list (ticked when check: 4.2 its movie shows this analysis
        and loads it in the background). False + a plain message (unless quiet) when
        it is not a tracked PeterPiper run."""
        from ..roifile import read_summary
        have = self._row_of(path)
        if have is not None:
            if check:
                self._tick_analysis(have)
            return True
        s = read_summary(path)
        if s is None or not s.get("tracked"):
            if not quiet:
                QMessageBox.warning(self, "Compare runs", (
                    f"{Path(path).name} is not a PeterPiper ROI / session file with tracking. "
                    "Save one from the main window after TRACK (File > Save ROIs now) - the "
                    "autosaved sessions in PeterPiper_sessions work too."))
            return False
        path = str(s["path"])
        ck = str(s.get("content_key") or "")
        same = next((p for p, k in self._ckey.items() if ck and k == ck), None)
        if same is not None:
            # the same analysis saved twice (export ROI file + autosaved session, or a
            # copy): identical ROIs, tracking, measurements and settings - one row
            self._copies.setdefault(same, []).append(path)
            self._show_files(same)
            if check:
                self._tick_analysis(same)
            return True
        self._ckey[path] = ck
        self._insert_row(path, s)
        self._show_files(path)
        if getattr(self, "_defer_tree", False):
            return True
        self._mark_duplicates()
        if check:
            self._tick_analysis(path)                                # loads + refreshes
        return True

    def _tick_analysis(self, path: str) -> None:
        """4.2: tick this analysis: its movie shows it (for this session) and it loads."""
        if path not in self._cells:
            return
        if self.current_analysis(path) != path:
            self.use_analysis(path, remember=False)
        if not self._is_on(path):
            self._use(path).setCheckState(Qt.Checked)

    # ...................................................... one row
    def _index_info(self) -> Dict[str, Tuple[str, int]]:
        """{normalised run path: (.nd2 fingerprint, .nd2 size)} from this
        computer's index of runs (for files that do not hold a fingerprint)."""
        if self._index_fp is None:
            self._index_fp = {}
            try:
                idx = history._load_index() if self.view is None else \
                    history.read_index_in(self.view.folder)        # noqa: SLF001 (read only)
                for key, ent in idx.items():
                    for r in ent.get("runs", []):
                        self._index_fp[self._norm(r["path"])] = (str(key),
                                                                  int(ent.get("size") or 0))
            except Exception:                                      # noqa: BLE001
                pass
        return self._index_fp

    def _identify(self, path: str, s: dict) -> dict:
        """What says which .nd2 this run was made from (compare.same_nd2)."""
        fp = s.get("fingerprint") if isinstance(s.get("fingerprint"), dict) else {}
        quick = str(fp.get("quick") or "")
        try:
            size = int(fp.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        if not quick:
            q2, s2 = self._index_info().get(self._norm(path), ("", 0))
            quick, size = q2, size or s2
        nd2p = str(s.get("nd2_path") or "")
        return dict(key=path, quick=quick, size=size,
                    nd2_path=self._norm(nd2p) if nd2p else "",
                    nd2_name=Path(str(s.get("nd2") or "")).name.lower())

    def run_key(self, path: str) -> str:
        """The key the chosen cell line is remembered under: the .nd2's
        fingerprint (so every analysis of that movie shares it), else the run
        file's normalised path."""
        q = (self._ident.get(path) or {}).get("quick")
        return f"fp:{q}" if q else f"path:{self._norm(path)}"

    def _insert_row(self, path: str, s: dict) -> None:
        """A row for this run (s: roifile.read_summary(), any key may be missing)."""
        from .historydlg import when_text
        nd2 = str(s.get("nd2") or "") or Path(path).name
        self._nd2[path] = nd2
        self._ident[path] = self._identify(path, s)
        lab = self._saved_labels.get(f"path:{self._norm(path)}")
        from .. import users                       # V2.9: another user's run, opened on
        who = users.owner_of(path, s.get("user"))  # purpose, says whose it is
        # (4.4 view mode: 'me' is the person whose list this is - the names are theirs)
        me = self.view.name if self.view is not None else users.current()
        theirs = f" ({who}'s)" if who and me and who.lower() != me.lower() else ""
        self._theirs[path] = theirs
        self._plain.setdefault(path, (str(lab) if lab else Path(nd2).stem) + theirs)
        self._labels.setdefault(path, self._plain[path])
        g = next((self._saved_groups[k] for k in self._group_keys(path)
                  if self._saved_groups.get(k)), "")
        self._groups.setdefault(path, str(g))
        saved = str(s.get("saved") or "")
        if not saved:
            try:
                from datetime import datetime
                saved = datetime.fromtimestamp(os.path.getmtime(path)).isoformat(
                    timespec="seconds")
            except OSError:
                saved = ""
        self._saved_at[path] = saved
        av = str(s.get("version") or "")
        app = str(s.get("app") or "PD4nav")           # PeterPiper 1.0: files name the app
        self._app_ver[path] = f"{app}V{'.'.join(av.split('.')[:2])}" if av else ""
        self._kind[path] = str(s.get("kind") or "")
        self._note[path] = note_of(path, s)
        self._who[path] = who or ""
        self._nd2_path[path] = str(s.get("nd2_path") or "")
        n0 = s.get("n_cells")
        self._n_summary[path] = int(n0) if isinstance(n0, (int, float)) else None
        ov = self._saved_lines.get(self.run_key(path))
        if ov:
            self._line_override[path] = str(ov)
        was = self.tree.isSortingEnabled()
        self.tree.setSortingEnabled(False)           # rows must not move while being made
        self._busy = True
        try:
            row = _RunItem()
            row.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable |
                         Qt.ItemIsEditable | Qt.ItemIsDragEnabled)
            items: Dict[int, _Cell] = {}
            for c in range(len(HEADERS)):
                row.setData(c, PATH_ROLE, path)
                row.setToolTip(c, path)
                items[c] = _Cell(row, c)
            items[COL_USE].setCheckState(Qt.Unchecked)
            items[COL_USE].setToolTip("Tick to plot this run.")
            items[COL_COLOUR].setToolTip("Double-click to choose the colour (remembered for "
                                         "this name).")
            items[COL_LABEL].setText(self._labels[path])
            items[COL_LABEL].setToolTip("The name in the graph's legend - double-click to "
                                        "change it.")
            items[COL_GROUP].setText(self._groups[path])
            items[COL_GROUP].setToolTip("Its group of replicate dishes - set in the Groups "
                                        "panel on the right (drag the run onto a group).")
            items[COL_FILE].setText(nd2)
            items[COL_VER].setToolTip("The app and version that saved this analysis (PD4nav, or PeterPiper from 1.0 on); for a movie "
                                      "analysed more than once also which analysis it is (by "
                                      "the date saved).")
            nd2p = str(s.get("nd2_path") or "")
            items[COL_DIR].setText(Path(nd2p).parent.name if nd2p else "")
            items[COL_DIR].setToolTip(f"The folder of the .nd2 movie:\n{nd2p}" if nd2p else
                                      "The .nd2's folder is not recorded in this run file.")
            items[COL_VER].setToolTip("Which analysis of this .nd2 this is, by the date it was "
                                      "saved (newest = the latest analysis).")
            items[COL_KIND].setText(self.kind_text(path))
            items[COL_KIND].setToolTip(self._kind_tip(path))
            items[COL_USER].setText(who or "")
            n = s.get("n_cells")
            items[COL_CELLS].setText(str(n) if n not in (None, "") else "")
            if isinstance(n, (int, float)):
                items[COL_CELLS].setData(SORT_ROLE, float(n))
            if s.get("baseline"):
                items[COL_BASE].setText(f"T{s['baseline']}")
                v = _first_number(str(s["baseline"]))
                if v is not None:
                    items[COL_BASE].setData(SORT_ROLE, v)
            saved = str(s.get("saved") or "")
            items[COL_SAVED].setText(when_text(saved) if saved else "")
            if saved:
                items[COL_SAVED].setData(SORT_ROLE, saved)          # ISO: sorts by date
            self._cells[path] = items
            self._items[path] = row
            if not getattr(self, "_defer_tree", False):   # 4.2: else placed by _rebuild_tree
                gf = getattr(self, "_gfolders", {}).get(self._groups[path].strip() or "")
                if gf is not None:
                    gf.addChild(row)
                else:
                    self.tree.addTopLevelItem(row)
                self._attach_combo(path)
        finally:
            self._busy = False
            self.tree.setSortingEnabled(was)
        self._show_line(path)
        self._show_cells(path)

    def _attach_combo(self, path: str) -> None:
        """The Cell line dropdown of a row (made again when the row moves into or
        out of a movie folder: Qt deletes a row's widgets when it is moved)."""
        cb = _LineCombo()
        cb.setEditable(True)
        cb.setInsertPolicy(QComboBox.NoInsert)
        cb.setModel(self._line_model)
        cb.setFocusPolicy(Qt.StrongFocus)
        cb.setMaxVisibleItems(20)
        cb.textActivated.connect(lambda t, p=path: self._line_chosen(p, t, True))
        cb.lineEdit().editingFinished.connect(
            lambda p=path, w=cb: self._line_chosen(p, w.currentText(), False))
        if self.view is not None:                 # 4.4: shown, not changed
            cb.setEnabled(False)
            cb.setToolTip(self._view_tip("another cell line"))
        self._combos[path] = cb
        self.tree.setItemWidget(self._items[path], COL_LINE, cb)

    def _show_files(self, path: str) -> None:
        """The '.nd2 file' cell's tooltip: the run file and any identical copies."""
        if path not in self._cells:
            return
        cp = self._copies.get(path, [])
        tip = f"Run file:\n{plain_path(path)}"
        if cp:
            tip += ("\n\nThe same analysis was also saved as (identical ROIs, tracking, "
                    "measurements and settings - listed once):\n" +
                    "\n".join(plain_path(q) for q in cp))
        self._cells[path][COL_FILE].setToolTip(tip)
        self._show_cells(path)

    # ............................................. 4.2: a movie row's text and hover
    def _show_cells(self, path: str) -> None:
        """The Cells column ('loading…' while the run loads, then the number of
        included cells) and the row's hover text (everything else about it)."""
        if path not in self._cells:
            return
        run = self._runs.get(path)
        err = self._load_errors.get(path)
        detail = ""
        if err:
            text = "can't read"
        elif run is not None:
            counts = [len(run.included.get(c) or []) for c in run.comps()]
            text = str(max(counts)) if counts else "0"
            detail = ", ".join(f"{C.COMP_LABELS.get(c, c)} {len(run.included[c])} included"
                               for c in run.comps())
        elif path in self._pending and self._is_on(path):
            text = LOADING
        else:
            n = self._n_summary.get(path)
            text = str(n) if n is not None else ""
        was, self._busy = self._busy, True
        try:
            it = self._cells[path][COL_CELLS]
            it.setText(text)
            it.setData(SORT_ROLE, _first_number(text))
            if run is not None:
                self._cells[path][COL_INT].setText(run.interval_text())
                self._cells[path][COL_BASE].setText(f"T{run.baseline}")
            tip_ = self._row_tip(path, detail)
            for c in (COL_USE, COL_LABEL, COL_CELLS, COL_COLOUR):
                self._cells[path][c].setToolTip(tip_)
            if err:
                it.setToolTip(html.escape(err))
        finally:
            self._busy = was

    def _row_tip(self, path: str, cells: str = "") -> str:
        """The hover text of a movie row: its movie, which analysis is used (kind,
        note, date, who, version), the cells, its other analyses, its file."""
        from .historydlg import when_text
        from .tips import tip_html
        e = html.escape
        lines = []
        nd2 = self._nd2.get(path, "")
        folder = Path(self._nd2_path.get(path, "")).parent.name if self._nd2_path.get(path) \
            else ""
        lines.append(f"Movie: {e(nd2)}" + (f" (folder {e(folder)})" if folder else ""))
        exp = self._groups.get(path, "").strip()
        lines.append(f"Experiment: {e(exp) if exp else e(NO_GROUP)}")
        saved = self._saved_at.get(path, "")
        used = [self.kind_text(path) or "Analysis", f"saved {when_text(saved)}" if saved else "",
                f"by {self._who.get(path)}" if self._who.get(path) else "",
                self._app_ver.get(path, "")]
        lines.append("Analysis used: " + e(" · ".join(t for t in used if t)))
        if self._labels.get(path, "") != self.plain_name(path):
            lines.append("Another movie in your list has the same name: the folder (or a "
                         "number) after the name tells them apart. Double-click the name "
                         "to type your own.")
        if cells:
            lines.append("Cells: " + e(cells))
        run = self._runs.get(path)
        if run is not None:
            lines.append(f"Baseline T{run.baseline} · {e(run.interval_text())}")
        others = [q for q in self._set_of.get(path, [path]) if q != path]
        if others:
            lines.append(f"This movie has {len(others) + 1} analyses - right-click > Use an "
                         "older analysis to pick another.")
        lines.append(f"File: {e(plain_path(path))}")
        if self._copies.get(path):
            lines.append("Also saved as: " + e(", ".join(Path(q).name
                                                          for q in self._copies[path])))
        return tip_html("<br>".join(lines), title=self._labels.get(path, Path(path).stem))

    def _add_clicked(self) -> None:
        if self.view_only("list of analyses"):
            return
        paths = self._paths
        folder = self.out_dir or (str(Path(paths[-1]).parent) if paths else "")
        paths, _f = QFileDialog.getOpenFileNames(self, "Add run file", folder,
                                                 "PeterPiper ROI / session files (*.npz)")
        if len(paths) > 1:                           # 1.2: read in the background, with a bar

            def read(progress):
                got = {}
                for i, p in enumerate(paths):
                    progress(i / len(paths), "Reading the runs",
                             detail=W.count_detail(i + 1, len(paths), "run", p))
                    try:
                        got[str(p)] = C.load_run(p)
                    except ValueError as e:
                        got[str(p)] = e
                    except Exception:                              # noqa: BLE001
                        pass                         # read again when ticked (as before)
                return got
            self._preloaded.update(W.run_with_progress(self, f"Adding {len(paths)} runs", read))
        for p in paths:
            self.add_run_file(p)
        for p in paths:                              # 1.2: not kept when not used
            self._preloaded.pop(str(p), None)

    def _my_data_is_in(self) -> None:
        """V3.0 portable profiles: runs in your list whose files are elsewhere on this
        computer are found again under a folder you point to (history.relocate_runs)."""
        if self.view_only("list of analyses"):
            return
        n_missing = len(history.missing_runs())
        if not n_missing:
            QMessageBox.information(self, "My data is in...", "Every run in your list is where "
                                    "it was saved - nothing to find.")
            return
        folder = QFileDialog.getExistingDirectory(
            self, f"Where are your runs now? ({n_missing} not found on this computer)",
            self.out_dir or "")
        if not folder:
            return
        got = W.run_with_progress(self, f"Looking for your runs in {W.place_name(folder)}",
                                  lambda p: history.relocate_runs(folder, p),
                                  stop_text=W.STOP, stop_tip=W.STOP_TIP)   # 4.5
        before = set(self._paths)
        for r in history.indexed_runs():
            if r["path"] not in before:
                self.add_run_file(r["path"], quiet=True, check=False)
        from . import findwork as FW
        QMessageBox.information(
            self, "My data is in...",
            (W.STOPPED_NOTE if got.get("stopped") else "")
            + f"Found {got['found']} of your runs under {folder}; their new place is remembered."
            + (" " + FW.still_text(history.missing_runs())      # 4.5: movies and files, both
               if got["still_missing"] else ""))
        self._missing_note()

    def _missing_note(self) -> None:
        """V3.0: how many of your runs are not on this computer (a profile from
        another computer) - with what to do. 4.5: 'List them' shows which."""
        from . import findwork as FW
        miss = history.missing_runs() if self.view is None else \
            history.missing_runs(folder=self.view.folder)       # 4.4: theirs, only read
        # 4.2: counted in movies (every analysis of one movie is one)
        n = len({(r.get("key") or r.get("path") or "") for r in miss})
        if hasattr(self, "lbl_missing"):
            self.lbl_missing.setText(
                (f"{n} movie{' is' if n == 1 else 's are'} not on this computer - "
                 + ("<a href='find'>Find them…</a> · " if self.view is None else "")
                 + f"<a href='list'>{FW.LIST_THEM}</a>"
                 + ("" if self.view is None else
                    f" (only {html.escape(self.view.name)} can find them again)."))
                if n else "")
            self.lbl_missing.setVisible(bool(n))

    def _missing_link(self, link: str) -> None:
        """The two links of the 'not on this computer' line."""
        if str(link) == "list":
            self._list_missing()
        else:
            self._my_data_is_in()

    def _list_missing(self) -> None:
        """4.5 'List them': which movies are not on this computer, and where each was
        saved - so you can tell whether to look for them. Only a list."""
        from . import findwork as FW
        miss = history.missing_runs() if self.view is None else \
            history.missing_runs(folder=self.view.folder)
        if not miss:
            self._missing_note()
            return
        dlg = FW.MissingDialog(self, miss, who="" if self.view is None else self.view.name,
                               can_find=self.view is None)
        dlg.exec()
        if dlg.find:
            self._my_data_is_in()

    def _find_in_folder(self) -> None:
        """V3.0: your runs anywhere under a folder (other computers, shared drives)."""
        if self.view_only("list of analyses"):
            return
        start = self.out_dir or (str(Path(self._paths[-1]).parent) if self._paths else "")
        folder = QFileDialog.getExistingDirectory(self, "Find my runs in a folder", start)
        if not folder:
            return
        before = set(self._paths)

        def find(progress):                         # in the background, with a bar
            from ..roifile import read_summary
            got = history.find_runs_in_folder(folder, lambda f, t: progress(0.8 * f, t))
            for i, p in enumerate(got["mine"]):     # remembered in your list of runs
                progress(0.8 + 0.2 * i / max(1, len(got["mine"])), "Adding your runs to the list",
                         detail=W.count_detail(i + 1, len(got["mine"]), "run", p))
                s = read_summary(p) or {}
                nd2 = str(s.get("nd2_path") or "")
                history.record_run(nd2 if nd2 and Path(nd2).exists() else "", p, s)
            return got
        got = W.run_with_progress(self, f"Looking for your runs in {W.place_name(folder)}",
                                  find, stop_text=W.STOP, stop_tip=W.STOP_TIP)     # 4.5
        for p in got["mine"]:
            if p not in before:
                self.add_run_file(p, quiet=True, check=False)
        added = len([p for p in self._paths if p not in before])
        msg = ((W.STOPPED_NOTE if got.get("stopped") else "")
               + f"Found {len(got['mine'])} of your tracked runs in {folder}: {added} added to "
               f"your list (the rest were already there or are the same analysis)."
               + (f" {got['others']} other users' runs were not listed." if got["others"]
                  else "")
               + (f" {got['untracked']} files without tracking were skipped." if
                  got["untracked"] else ""))
        QMessageBox.information(self, "Find my runs in a folder", msg)

    def _remove_clicked(self) -> None:
        """Take the selected movies off the list (4.2: every analysis of each; the
        files are not touched - they come back next time from your list of runs)."""
        if self.view_only("list of analyses"):
            return
        todo = []
        for p in self._selected_paths():
            todo += self._set_of.get(p, [p])
        for p in dict.fromkeys(todo):
            self.remove_run(p)
        self._mark_duplicates()
        self._recompute()

    def remove_run(self, path: str) -> None:
        """Take a run off the list (its file is not touched)."""
        if path not in self._cells:
            return
        it = self._items[path]
        par = it.parent()
        was, self._busy = self._busy, True
        try:
            if par is not None:
                par.removeChild(it)
            elif self.tree.indexOfTopLevelItem(it) >= 0:
                self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(it))
        finally:
            self._busy = was
        for d in (self._cells, self._combos, self._runs, self._ident, self._saved_at,
                  self._ckey, self._copies, self._items, self._kind, self._note, self._who,
                  self._nd2_path, self._n_summary, self._load_errors, self._pending):
            d.pop(path, None)
        self._set_of = {p: [q for q in ps if q != path] for p, ps in self._set_of.items()
                        if p != path}
        if hasattr(self, "_gfolders"):
            self._rebuild_tree()

    def _selected_paths(self) -> List[str]:
        """The selected movies (a selected experiment: every movie in it)."""
        out = []

        def walk(it):
            if it.data(0, FOLDER_ROLE) is None and it.data(0, GROUP_ROLE) is None:
                out.append(str(it.data(0, PATH_ROLE)))
            for j in range(it.childCount()):
                walk(it.child(j))
        for it in self.tree.selectedItems():
            walk(it)
        return [q for q in dict.fromkeys(out) if q in self._cells]

    def _all_groups(self) -> List[str]:
        """Every experiment and sub-experiment (the stored names), top to bottom: an
        experiment, then its sub-experiments. 4.5: a sub-experiment whose experiment
        is not listed makes that experiment exist (at the sub-experiment's place)."""
        names = list(self._group_names)
        for p in list(self._items):             # every run (also while the tree is rebuilt)
            g = self._groups.get(p, "").strip()
            if g and g not in names:
                names.append(g)
        if not any(SUB_SEP in g for g in names):
            return names                        # no sub-experiment: exactly as before 4.5
        tops: List[str] = []
        subs: Dict[str, List[str]] = {}
        for g in names:
            top = top_of(g)
            if top not in subs:
                tops.append(top)
                subs[top] = []
            if g != top and g not in subs[top]:
                subs[top].append(g)
        return [x for t in tops for x in [t] + subs[t]]

    def _tops(self) -> List[str]:
        """The experiments (no sub-experiments), top to bottom."""
        return [g for g in self._all_groups() if not is_sub(g)]

    def _subs_of(self, g: str) -> List[str]:
        """The sub-experiments of experiment g (their stored names), top to bottom."""
        if not g or is_sub(g):
            return []
        return [x for x in self._all_groups() if is_sub(x) and top_of(x) == g]

    def has_subs(self) -> bool:
        """4.5: is there a sub-experiment anywhere in the list?"""
        return any(is_sub(g) for g in self._all_groups())

    def _save_group_names(self) -> None:
        self._group_names = self._all_groups()
        self._locked &= {g for g in self._group_names if not is_sub(g)}
        self._update_prefs(group_names=self._group_names,
                           group_locks=[g for g in self._group_names if g in self._locked])

    # ............................................ 4.3: order and lock of experiments
    def group_order(self) -> List[str]:
        """The experiments, top to bottom ('Not in an experiment' is always last and
        not in this list; 4.5: nor are the sub-experiments - see sub_order)."""
        return self._tops()

    def sub_order(self, g: str) -> List[str]:
        """4.5: the sub-experiments of experiment g, top to bottom (stored names)."""
        return self._subs_of(g)

    def is_locked(self, g: str) -> bool:
        return bool(g) and g in self._locked and not is_sub(g)

    def set_locked(self, g: str, on: bool) -> None:
        """Lock / unlock experiment g's place in the list (remembered). Locked: it
        cannot be dragged or moved, and moving others never moves it. Renaming it
        and moving movies in / out still work. (4.5: a sub-experiment has no lock.)"""
        if not g or is_sub(g) or g not in self._all_groups() or \
                self.view_only("experiments"):
            return
        if on:
            self._locked.add(g)
        else:
            self._locked.discard(g)
        self._save_group_names()
        gf = getattr(self, "_gfolders", {}).get(g)
        if gf is not None:                       # the row itself changes (no rebuild)
            self._lock_look(gf, g)

    def _lock_look(self, gf, g: str) -> None:
        """An experiment row's flags (its row can be dragged unless it is locked) and
        its lock (Cells column: closed = locked, faint open = click to lock)."""
        fl = Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable | \
            Qt.ItemIsDropEnabled
        if g and g not in self._locked:
            fl |= Qt.ItemIsDragEnabled
        was, self._busy = self._busy, True
        try:
            gf.setFlags(fl)
            if not g or is_sub(g):               # (4.5: a sub-experiment has no lock)
                return
            lk = g in self._locked
            gf.setIcon(COL_CELLS, lock_icon(lk))
            gf.setToolTip(COL_CELLS, tip_html(
                "Locked: this experiment keeps its place in the list (it cannot be dragged, "
                "and moving the others never moves it). Click to unlock." if lk else
                "Click to lock this experiment's place in the list. Drag the experiment's "
                "row up or down (or right-click > Move up / Move down) to change the order.",
                title="Locked in place" if lk else "Lock the place"))
        finally:
            self._busy = was

    def _slots(self, order: List[str], g: str) -> List[int]:
        """The places in `order` that g may take (every place not held by a locked
        experiment other than g)."""
        return [i for i, x in enumerate(order) if x == g or x not in self._locked]

    def _siblings(self, g: str) -> List[str]:
        """4.5: the names g is ordered among - the experiments, or (g a
        sub-experiment) the sub-experiments of its experiment."""
        return self._subs_of(top_of(g)) if is_sub(g) else self._tops()

    def _set_siblings(self, g: str, new: Sequence[str]) -> None:
        """g's siblings in this order (every sub-experiment stays under its
        experiment) -> self._group_names."""
        tops = self._tops()
        subs = {t: self._subs_of(t) for t in tops}
        if is_sub(g):
            subs[top_of(g)] = list(new)
        else:
            tops = list(new)
        self._group_names = [x for t in tops for x in [t] + subs.get(t, [])]

    def move_group(self, g: str, to: int) -> bool:
        """Move experiment g to place `to` (0 = top) of the experiments. Locked
        experiments keep their places: g takes the free place nearest to `to` (on
        the side it moves towards) and the other unlocked ones close up around the
        locked ones. False: g is locked, unknown, or already there. 4.5: its
        sub-experiments move with it; g a sub-experiment: its place among the
        sub-experiments of its experiment."""
        order = self._siblings(g)
        if g not in order or g in self._locked or self.view_only("experiments"):
            return False
        cur = order.index(g)
        to = max(0, min(len(order) - 1, int(to)))
        slots = self._slots(order, g)
        down = to > cur
        slot = min(slots, key=lambda i: (abs(i - to), (i < to) if down else (i > to)))
        if slot == cur:
            return False
        free = [x for x in order if x not in self._locked and x != g]
        free.insert(slots.index(slot), g)
        new = list(order)
        for i, x in zip(slots, free):
            new[i] = x
        self._set_siblings(g, new)
        self._save_group_names()
        self._rebuild_tree()
        gf = self._gfolders.get(g)
        if gf is not None:                       # it stays the selected row
            self.tree.setCurrentItem(gf)
            self.tree.scrollToItem(gf)
        return True

    def can_move_group(self, g: str, step: int) -> bool:
        """Can 'Move up' (step -1) / 'Move down' (+1) move experiment g?"""
        order = self._siblings(g)
        if g not in order or g in self._locked:
            return False
        slots = self._slots(order, g)
        k = slots.index(order.index(g)) + (1 if step > 0 else -1)
        return 0 <= k < len(slots)

    def move_group_step(self, g: str, step: int) -> bool:
        """'Move up' / 'Move down': to the next place up / down that is not locked."""
        if not self.can_move_group(g, step):
            return False
        order = self._siblings(g)
        slots = self._slots(order, g)
        k = slots.index(order.index(g)) + (1 if step > 0 else -1)
        return self.move_group(g, slots[k])

    def drop_group(self, g: str, target: Optional[str], after: bool) -> bool:
        """A dragged experiment row dropped before / after experiment `target`
        (None: at the end). 4.5: a sub-experiment's row, among the sub-experiments
        of its experiment (target = its experiment: first)."""
        order = self._siblings(g)
        if g not in order or g in self._locked:
            return False
        cur = order.index(g)
        if is_sub(g) and target == top_of(g):
            ins = 0
        elif target is None or target not in order:
            ins = len(order)
        else:
            ins = order.index(target) + (1 if after else 0)
        if cur < ins:
            ins -= 1
        return self.move_group(g, ins)

    def _new_group(self) -> Optional[str]:
        """4.2 'New experiment': an empty experiment - drag movies into it."""
        if self.view_only("experiments"):
            return None
        name, _ok = self._ask_name("New experiment", "Name of the experiment (e.g. "
                                   "the day or run - '30 Nov run 1'):")
        if not name:
            return None
        if name not in self._all_groups():
            self._group_names.append(name)
            self._save_group_names()
        self._rebuild_tree()
        gf = self._gfolders.get(name)
        if gf is not None:
            self.tree.scrollToItem(gf)
        return name

    def _ask_name(self, title: str, label: str, text: str = "") -> Tuple[str, bool]:
        """The small box that asks for the name of an experiment / sub-experiment:
        (the name, OK pressed?). 4.5: a typed › becomes a plain > (clean_name) - the
        box's hover text says why."""
        def hover() -> None:                     # (the box is open by now)
            w = QApplication.activeModalWidget()
            if isinstance(w, QInputDialog) and w.windowTitle() == title:
                for part in [w] + w.findChildren(QLineEdit) + w.findChildren(QLabel):
                    tip(part, NAME_TIP, title=title)
        QTimer.singleShot(0, hover)
        name, ok = QInputDialog.getText(self, title, label, text=text)
        return (clean_name(name) if ok else ""), bool(ok)

    def _new_sub(self, top: str) -> Optional[str]:
        """4.5 'New sub-experiment...': an empty sub-experiment in experiment `top`
        (the last one there) - drag movies into it. Returns its stored name."""
        if self.view_only("experiments") or not top or is_sub(top) or \
                top not in self._all_groups():
            return None
        name, _ok = self._ask_name("New sub-experiment", f"Name of the sub-experiment in "
                                   f"'{top}' (e.g. a day, a dish or a treatment):")
        if not name:
            return None
        g = join_name(top, name)
        order = self._all_groups()
        if g not in order:
            subs = self._subs_of(top)
            order.insert(order.index(subs[-1] if subs else top) + 1, g)
            self._group_names = order
            self._save_group_names()
        self._rebuild_tree()
        gf = self._gfolders.get(g)
        if gf is not None:
            if gf.parent() is not None:
                gf.parent().setExpanded(True)
            self.tree.setCurrentItem(gf)
            self.tree.scrollToItem(gf)
        return g

    def _rename_group(self) -> None:
        if self.view_only("experiments"):
            return
        g = self._panel_group()
        if not g:
            QMessageBox.information(self, "Rename experiment", "Click an experiment first.")
            return
        # (4.5: a sub-experiment is renamed by its own name - it stays in its experiment)
        name, _ok = self._ask_name("Rename sub-experiment" if is_sub(g) else
                                   "Rename experiment", "New name:", text=own_name(g))
        if not name or name == own_name(g):
            return
        self.rename_group(g, name)

    def rename_group(self, old: str, new: str) -> None:
        """4.2: rename an experiment (every analysis in it follows; remembered). A
        name already used: the two experiments become one. 4.3: it keeps its place
        in the list (and its lock). 4.5: its sub-experiments follow (their stored
        names start with the experiment's name); old a sub-experiment: new is its
        new OWN name - it stays in its experiment."""
        old = str(old or "").strip()
        new = str(new or "").strip()
        if is_sub(old):
            top = top_of(old)
            if new.startswith(top + SUB_SEP):    # (given together with its experiment)
                new = new[len(top + SUB_SEP):]
            new = clean_name(new)
            new = join_name(top, new) if new else ""
        else:
            new = clean_name(new)
        if not old or not new or new == old or self.view_only("experiments"):
            return
        order = self._all_groups()               # 4.3: the full order, not only the
        ren = {old: new}                         # names saved so far
        for s in self._subs_of(old):
            ren[s] = join_name(new, own_name(s))
        # a name that is used already: the two become one, where that one is
        self._group_names = [ren.get(x, x) for x in order
                             if not (x in ren and ren[x] in order)]
        if old in self._locked:
            self._locked.discard(old)
            if new not in order:
                self._locked.add(new)
        self._open_as = {n: o for o, n in ren.items()}
        self.set_groups({p: ren[self._groups.get(p)] for p in list(self._cells)
                         if self._groups.get(p) in ren}, ask=False)
        for o, n in ren.items():
            self._colour_follows(o, n)
        self._stars_follow(ren)
        self._save_group_names()
        self._rebuild_tree()
        self.refresh()

    def _stars_follow(self, ren: Dict[str, str]) -> None:
        """4.5: the starred graphs follow stored names that changed ({old: new}) - an
        experiment renamed, or moved into / out of another one - so opening a star
        later does not undo it. Only where there are sub-experiments: with none a
        rename leaves the stars as it always did."""
        if self.view is not None:
            return
        if any(is_sub(o) or is_sub(n) for o, n in ren.items()) or self.has_subs():
            ST.regroup(ren)

    def _colour_follows(self, old: str, new: str) -> None:
        """A renamed / moved experiment keeps its colour: the one chosen in this
        window and (4.5, only where there are sub-experiments - with none a rename
        does what it always did) the one remembered for its name."""
        if old in self._group_colours:
            self._group_colours.setdefault(new, self._group_colours.pop(old))
        if not (is_sub(old) or is_sub(new) or self.has_subs()):
            return
        c = self._remembered.get(str(old).strip().lower())
        if c and str(new).strip().lower() not in self._remembered:
            self._remember(new, c)
            self._remembered = self._load_remembered()

    # ............................................ 4.5: promote / demote / put inside
    def _free_name(self, name: str) -> str:
        """`name`, or 'name (2)', 'name (3)' ...: the first one no experiment or
        sub-experiment has (promoting / demoting never merges two silently)."""
        used = set(self._all_groups())
        out, n = name, 1
        while out in used:
            n += 1
            out = f"{name} ({n})"
        return out

    def above_of(self, g: str) -> str:
        """The experiment directly above experiment g ('' = g is the first one)."""
        tops = self._tops()
        i = tops.index(g) if g in tops else 0
        return tops[i - 1] if i > 0 else ""

    def demote_problem(self, g: str, into: Optional[str] = None) -> str:
        """'' when experiment g can become a sub-experiment of `into` (None: of the
        experiment directly above it), else why not - in plain words."""
        tops = self._tops()
        if not g or is_sub(g) or g not in tops:
            return "Only an experiment can be put inside another one."
        if self._subs_of(g):
            return (f"'{g}' has sub-experiments itself, and a sub-experiment cannot hold "
                    "sub-experiments. Promote them or move them out first.")
        if g in self._locked:
            return f"'{g}' is locked in its place - unlock it first."
        if into is None:
            if tops.index(g) == 0:
                return ("This is the first experiment: there is none above it to go into. "
                        "'Put inside' lets you choose one.")
        elif into == g or into not in tops:
            return "Choose another experiment to put it inside."
        return ""

    def demote_group(self, g: str, into: Optional[str] = None) -> Optional[str]:
        """4.5: experiment g becomes a sub-experiment of `into` (None: of the experiment
        directly above it) - the last one there. Its movies, ticks and colour follow.
        Never merged: a name used there already gets ' (2)', ' (3)' ... Returns its
        new stored name; None: not possible (demote_problem says why)."""
        if self.demote_problem(g, into) or self.view_only("experiments"):
            return None
        return self._move_into(g, into or self.above_of(g))

    def promote_group(self, g: str) -> Optional[str]:
        """4.5: sub-experiment g becomes an experiment of its own, placed right after
        the experiment it was in. Its movies, ticks and colour follow. Never merged:
        a name an experiment has already gets ' (2)', ' (3)' ... Returns its new
        name (None: g is not a sub-experiment)."""
        if not is_sub(g) or g not in self._all_groups() or self.view_only("experiments"):
            return None
        top = top_of(g)
        new = self._free_name(clean_name(own_name(g)))
        tops = self._tops()
        subs = {t: [s for s in self._subs_of(t) if s != g] for t in tops}
        tops.insert(tops.index(top) + 1, new)
        self._renamed(g, new, [x for t in tops for x in [t] + subs.get(t, [])])
        self._say_nested(g, new)
        return new

    def put_group_inside(self, g: str, into: str) -> Optional[str]:
        """4.5 'Put inside': experiment g becomes a sub-experiment of experiment
        `into`; a sub-experiment g moves into experiment `into`. Returns its new
        stored name (None: not possible)."""
        if not is_sub(g):
            return self.demote_group(g, into)
        if g not in self._all_groups() or into not in self._tops() or into == top_of(g) \
                or self.view_only("experiments"):
            return None
        return self._move_into(g, into)

    def _move_into(self, g: str, into: str) -> str:
        new = self._free_name(join_name(into, clean_name(own_name(g))))
        tops = [t for t in self._tops() if t != g]
        subs = {t: [s for s in self._subs_of(t) if s != g] for t in tops}
        subs[into].append(new)
        self._renamed(g, new, [x for t in tops for x in [t] + subs[t]])
        self._say_nested(g, new)
        return new

    def _say_nested(self, old: str, new: str) -> None:
        """The calm line after a demote / promote / 'Put inside': where it is now, the
        name it got when its own was taken there, and how to take it out again."""
        e = html.escape
        if is_sub(new):
            text = (f"<b>{e(own_name(new))}</b> is now a sub-experiment of "
                    f"<b>{e(top_of(new))}</b> - Shift+Tab (or right-click &gt; Promote) makes it "
                    "an experiment again.")
        else:
            text = f"<b>{e(new)}</b> is an experiment of its own now."
        if own_name(new) != own_name(old):
            text += (f" It is called '{e(own_name(new))}' there, because '{e(own_name(old))}' "
                     "was taken.")
        self.say(text)

    def _renamed(self, old: str, new: str, order: Sequence[str]) -> None:
        """Stored name `old` is now `new` and the experiments are in this order: its
        movies and colour follow, the list is made again with its row selected."""
        self._open_as = {new: old}
        self._group_names = list(order)
        self._locked.discard(old)
        self.set_groups({p: new for p in list(self._cells) if self._groups.get(p) == old},
                        ask=False)
        self._colour_follows(old, new)
        self._stars_follow({old: new})
        self._save_group_names()
        self._rebuild_tree()
        gf = self._gfolders.get(new)
        if gf is not None:
            self.tree.setCurrentItem(gf)
            self.tree.scrollToItem(gf)
        self.refresh()

    def list_tab(self, back: bool) -> bool:
        """4.5: Tab (back: Shift+Tab) pressed on the list. On the selected row of an
        experiment Tab demotes it into the one above; on a sub-experiment's row
        Shift+Tab promotes it. True = the key was used (a movie's row, 'Not in an
        experiment', nothing selected: False - the usual Tab)."""
        it = self.tree.currentItem()
        g = it.data(0, GROUP_ROLE) if it is not None and it.isSelected() else None
        if not g:
            return False
        g = str(g)
        if self.view_only("experiments"):
            return True
        e = html.escape
        if back:
            if is_sub(g):
                self.promote_group(g)
            else:
                self.say(f"'{e(g)}' is an experiment already - Shift+Tab promotes a "
                         "sub-experiment.")
        elif is_sub(g):
            self.say(f"'{e(own_name(g))}' is a sub-experiment already - Shift+Tab makes it "
                     "an experiment again.")
        else:
            why = self.demote_problem(g)
            if why:
                self.say(e(why), "warn")
            else:
                self.demote_group(g)
        return True

    def group_members(self, g: str) -> List[str]:
        """4.2: the movies shown in experiment g ('' = not in an experiment). 4.5: g
        a stored name - the movies DIRECTLY in it (group_movies: everything inside)."""
        return [q for q in self._paths if (self._groups.get(q, "").strip() or "") == g]

    def group_movies(self, g: str) -> List[str]:
        """4.5: every movie inside experiment g - its own and those of its
        sub-experiments (a sub-experiment, or '': the same as group_members)."""
        if not g or is_sub(g):
            return self.group_members(g)
        return [q for q in self._paths if top_of(self._groups.get(q, "")) == g]

    def _delete_group(self) -> None:
        """4.2: delete an EMPTY experiment (its movies are moved out first)."""
        if self.view_only("experiments"):
            return
        g = self._panel_group()
        if not g:
            QMessageBox.information(self, "Delete experiment", "Click an experiment first.")
            return
        self.delete_group(g)

    def delete_problem(self, g: str) -> str:
        """'' when g can be deleted: it holds no movie and (4.5) no sub-experiment;
        else why not."""
        if self.group_members(g):
            return (f"'{own_name(g)}' still holds movies - drag them into another "
                    f"experiment (or onto '{NO_GROUP}') first.")
        if self._subs_of(g):
            return (f"'{g}' still holds sub-experiments - promote them, put them inside "
                    "another experiment or delete them first.")
        return ""

    def delete_group(self, g: str) -> bool:
        """Delete experiment g if it holds no movie (4.5: and no sub-experiment);
        False (and a note) if it does."""
        if self.view_only("experiments"):
            return False
        why = self.delete_problem(g)
        if why:
            QMessageBox.information(self, "Delete experiment", why)
            return False
        self._group_names = [x for x in self._all_groups() if x != g]
        self.set_groups({p: "" for p in list(self._cells) if self._groups.get(p) == g},
                        ask=False)               # older analyses of no listed movie
        self._save_group_names()
        self._rebuild_tree()
        self.refresh()
        return True

    def _panel_group(self) -> str:
        """The experiment of the selected row, '' for none."""
        it = self.tree.currentItem()
        while it is not None and it.data(0, GROUP_ROLE) is None:
            it = it.parent()
        return str(it.data(0, GROUP_ROLE) or "") if it is not None else ""

    def put_selected_in(self, group: str) -> None:
        """The selected movies go into this experiment ('' = none) - with every
        analysis of each (4.2: sorting them changes nothing that is plotted)."""
        if self.view_only("experiments"):
            return
        paths = self._selected_paths()
        if not paths:
            from .. import platforms as PF
            QMessageBox.information(self, "Move to an experiment", PF.key_text(
                "Select movies in the list first (click; Ctrl / Shift-click for more), then "
                "drag them onto the experiment."))
            return
        allp = []
        for q in paths:                          # a movie's analyses move together
            allp += self._set_of.get(q, [q])
        self.set_groups({q: group for q in dict.fromkeys(allp)}, ask=False)
        self._save_group_names()
        self._ask_unknown()
        self.refresh()

    def _ungroup_selected(self) -> None:
        if self.view_only("experiments"):
            return
        allp = []
        for q in self._selected_paths():
            allp += self._set_of.get(q, [q])
        self.set_groups({q: "" for q in dict.fromkeys(allp)}, ask=False)
        self.refresh()

    def _group_double(self, g: str, col: int) -> None:
        """Double-click on an experiment: its colour (Colour column) or its name."""
        if col == COL_COLOUR:
            self._group_colour_dialog(g)
        else:
            self._rename_group()

    def _group_colour_dialog(self, g: str) -> None:
        if self.view_only("colours"):
            return
        cur = self._current_colour_map().get(g, "#000000") if self.mode() != "runs" else \
            self._group_colours.get(g, "#000000")
        c = QColorDialog.getColor(QColor(cur), self, (
            f"Colour of sub-experiment {own_name(g)}" if is_sub(g) else
            f"Colour of experiment {g}"))
        if c.isValid():
            self.set_group_colour(g, c.name().upper())

    def _refresh_groups_panel(self) -> None:
        """The experiments' own rows: how many movies they hold, their tick (all /
        some / none plotted)."""
        cmap = self._current_colour_map() if self.mode() != "runs" else {}
        from . import theme as TH
        dim = QBrush(QColor(TH.current().muted))
        was, self._busy = self._busy, True
        try:
            for g, it in self._gfolders.items():
                ms = self.group_movies(g)        # 4.5: every movie inside it
                on = [q for q in ms if self._is_on(q)]
                it.setText(COL_VER, f"{len(on)} of {len(ms)} movies plotted")
                # 4.3: short enough for the Cell line column ('5 of 5 ticked'); the
                # full words in its hover
                it.setText(COL_LINE, self.count_text(len(on), len(ms)))
                what = ("sub-experiment" if is_sub(g) else
                        "experiment (its sub-experiments included)" if self._subs_of(g) else
                        "experiment")
                it.setToolTip(COL_LINE, f"{len(ms)} movie{'' if len(ms) == 1 else 's'} in "
                              f"this {what}, {len(on)} of them ticked (plotted).")
                it.setForeground(COL_LINE, dim)
                it.setCheckState(COL_USE, Qt.Checked if on and len(on) == len(ms)
                                 else Qt.PartiallyChecked if on else Qt.Unchecked)
                c = cmap.get(g) if on else None
                it.setBackground(COL_COLOUR, QBrush(QColor(c)) if c else QBrush())
                f = it.font(COL_LABEL)
                f.setBold(True)
                it.setFont(COL_LABEL, f)
        finally:
            self._busy = was

    def count_text(self, on: int, n: int) -> str:
        """4.3: an experiment's count in its row - '5 of 5 ticked', shorter when the
        Cell line column is narrow ('5/5 ticked', '5/5'); never cut off."""
        fm = self.tree.fontMetrics()
        room = self.tree.columnWidth(COL_LINE) - 14
        for t in (f"{on} of {n} ticked", f"{on}/{n} ticked", f"{on}/{n}"):
            if fm.horizontalAdvance(t) <= room:
                return t
        return f"{on}/{n}"

    def _group_by_line(self) -> None:
        """Every ticked movie in no experiment goes into one named after its cell
        line (kept for older callers: 'One line per: cell line' does it in the graph)."""
        todo = []
        for p in self._paths:
            if self._is_on(p) and not self._groups.get(p):
                name, _cl, _chosen = self.cell_line_of(p)
                if name != UNKNOWN:
                    todo.append((p, name))
        self.set_groups({p: nm for p, nm in todo}, ask=False)
        if todo and self.mode() == "runs":
            self.set_mode("dishes")
        self.refresh()

    def set_groups(self, by_path: Dict[str, str], ask: bool = True) -> None:
        """Put these runs (by path) into these experiments ('' = none); the list
        follows."""
        if self.view_only("experiments", quiet=True):       # 4.4: theirs, as they are
            return
        was, self._busy = self._busy, True
        try:
            for p, name in by_path.items():
                if p in self._cells:
                    self._groups[p] = name.strip()
                    self._cells[p][COL_GROUP].setText(name.strip())
                    self._remember_group(p)
        finally:
            self._busy = was
        if hasattr(self, "_gfolders"):
            self._rebuild_tree()
        if ask:
            self._ask_unknown()

    def set_group(self, paths: Sequence[str], name: str) -> None:
        """Put these runs into group `name` ('' = no group)."""
        self.set_groups({q: name for q in paths})
        self.refresh()

    def _cell_clicked(self, item, col: int) -> None:
        """4.3: a click on an experiment's lock locks / unlocks its place."""
        g = item.data(0, GROUP_ROLE)
        if g and not is_sub(str(g)) and col == COL_CELLS and self.view is None:
            self.set_locked(str(g), not self.is_locked(str(g)))

    def _cell_double(self, item, col: int) -> None:
        if self.view_only("names, colours and analyses"):   # 4.4: no rename / colour / open
            return
        if item.data(0, GROUP_ROLE) is not None:
            if item.data(0, GROUP_ROLE):
                self.tree.setCurrentItem(item)
                self._group_double(str(item.data(0, GROUP_ROLE)), col)
            return
        p = str(item.data(0, PATH_ROLE) or "")
        if not p or item.data(0, FOLDER_ROLE) is not None:
            return
        if col == COL_LABEL:
            self.tree.editItem(item, COL_LABEL)
        elif col == COL_COLOUR:
            key = self._group_of(p) if self.mode() != "runs" else None
            cur = self._current_colour_map().get(key or p, "#000000")
            c = QColorDialog.getColor(QColor(cur), self,
                                      f"Colour of {'group ' + key if key else 'this run'}")
            if c.isValid():
                if key:
                    self.set_group_colour(key, c.name().upper())
                else:
                    self.set_colour(p, c.name().upper())
        elif p in self._cells:
            self.open_in_analysis(p)            # 1.1: any other column opens the run

    # ------------------------------------------- 1.1 which save, open, outputs
    def kind_text(self, path: str) -> str:
        """'Saved: <note>' / 'Saved' / 'Autosave' / 'Export' - which save a row is."""
        k = self._kind.get(path, "")
        txt = KIND_TEXT.get(k, k.capitalize() if k else "")
        note = self._note.get(path, "")
        return f"{txt}: {note}" if note and txt else (note or txt)

    def _kind_tip(self, path: str) -> str:
        k = self._kind.get(path, "")
        tip = {"saved": "Saved with SAVE in the analysis window (a run you chose to keep).",
               "session": "Autosaved while you worked on this movie (PeterPiper_sessions).",
               "export": "The ROI file written with an export (Export_... folder)."}.get(
            k, "A PeterPiper run file.")
        note = self._note.get(path, "")
        if note:
            tip += f"\nYour note: {note}"
        if self._copies.get(path):
            tip += "\nThe same analysis was also saved as: " + ", ".join(
                Path(q).name for q in self._copies[path])
        return tip

    def _rename_current(self) -> None:
        if self.view_only("names"):
            return
        it = self.tree.currentItem()
        if it is not None and it.data(0, GROUP_ROLE):      # 4.2: an experiment
            self._rename_group()
            return
        p = self.current_run()
        if p is not None:
            self.tree.editItem(self._items[p], COL_LABEL)

    def current_run(self) -> Optional[str]:
        """The run the buttons act on: the clicked run (one of the selected), or
        the only selected run. None: no single run is selected."""
        sel = self._selected_paths()
        it = self.tree.currentItem()
        if it is not None and it.data(0, FOLDER_ROLE) is None and \
                it.data(0, GROUP_ROLE) is None:
            p = str(it.data(0, PATH_ROLE) or "")
            if p in self._cells and (not sel or p in sel):
                return p
        return sel[0] if len(sel) == 1 else None

    def _selection_changed(self) -> None:
        """4.2: nothing to enable - the movie actions are on its right-click menu."""

    def _pick_run(self, path: Optional[str], what: str) -> Optional[str]:
        p = path or self.current_run()
        if not p or p not in self._cells:
            QMessageBox.information(self, what, "Click a movie in the list first.")
            return None
        return p

    def find_movie(self, path: str, ask: bool = True) -> str:
        """The .nd2 a run was made from, on this computer: where it was saved,
        else where this movie (its fingerprint) was last opened (the run index,
        read only), else next to the run's OUTPUT_ folder; a movie with a
        fingerprint must have the same contents. Not found: the user is asked
        to show where it is (ask=False: ''). '' = not found / cancelled."""
        from ..roifile import read_summary
        s = read_summary(path) or {}
        fp = s.get("fingerprint") if isinstance(s.get("fingerprint"), dict) else {}
        ident = self._ident.get(path) or {}
        quick = str(fp.get("quick") or ident.get("quick") or "")
        try:
            size = int(fp.get("size") or ident.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        saved_at = str(s.get("nd2_path") or "")
        name = Path(saved_at).name if saved_at else Path(str(s.get("nd2") or
                                                               self._nd2.get(path, ""))).name
        cands: List[str] = [saved_at] if saved_at else []
        if quick:
            try:
                ent = history._load_index().get(quick) or {}       # noqa: SLF001 (read only)
                cands += [str(q) for q in reversed(ent.get("paths") or [])]
            except Exception:                                      # noqa: BLE001
                pass
        for anc in Path(plain_path(str(path))).parents:            # <dir>/OUTPUT_<movie>/...
            if anc.name.upper().startswith("OUTPUT_"):
                for nm in dict.fromkeys([name, anc.name[7:] + ".nd2"]):
                    if nm:
                        cands.append(str(anc.parent / nm))
                break

        def same(c: str) -> bool:
            if not quick:
                return True
            got = history.nd2_fingerprint(c)
            return got.get("quick") == quick and (not size or int(got.get("size") or 0) == size)
        for c in dict.fromkeys(q for q in cands if q):
            try:
                if Path(plain_path(c)).is_file() and same(c):
                    return str(Path(plain_path(c)))
            except OSError:
                continue
        if not ask:
            return ""
        start = ""
        for c in cands:
            par = Path(plain_path(c)).parent
            if par.is_dir():
                start = str(par)
                break
        got, _f = QFileDialog.getOpenFileName(
            self, f"Where is the movie {name or ''} now? (not where it was saved)",
            start or str(results_folder(path)), "Nikon movies (*.nd2);;All files (*)")
        if not got:
            return ""
        if quick and not same(got):
            r = QMessageBox.question(
                self, "Open in analysis",
                f"{Path(got).name} is not the movie this run was made from (its contents "
                f"differ). Open it with this run anyway?", QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No)
            if r != QMessageBox.Yes:
                return ""
        return str(got)

    def open_in_analysis(self, path: Optional[str] = None) -> bool:
        """1.1: close this window and open the run's movie in the analysis window
        with this run loaded: sets open_request = {"nd2", "run"}, emits
        openRequested(dict), accept(). False: no run, or no movie found. 4.4: never
        in view mode (working on it would save next to the person's files)."""
        if self.view_only("analyses"):
            return False
        p = self._pick_run(path, "Open in analysis")
        if p is None:
            return False
        nd2 = self.find_movie(p)
        if not nd2:
            return False
        self.open_request = {"nd2": nd2, "run": p}
        self.openRequested.emit(dict(self.open_request))
        self.accept()
        return True

    def open_results_folder(self, path: Optional[str] = None) -> Optional[str]:
        """1.1: open the folder holding the run's files (its results folder);
        returns the folder opened (None: none)."""
        p = self._pick_run(path, "Open results folder")
        if p is None:
            return None
        folder = results_folder(p)
        if not folder.is_dir():
            QMessageBox.information(self, "Open results folder",
                                    f"The folder is not on this computer:\n{plain_path(folder)}")
            return None
        W.open_path(str(folder))
        return str(folder)

    def show_output_files(self, path: Optional[str] = None, exec_: bool = True):
        """1.1: a small window with the run's output folders (its exports,
        autosaves, comparisons) - double-click or Open opens one. Returns the
        dialog (exec_=False: made, not shown - tests)."""
        p = self._pick_run(path, "Output files")
        if p is None:
            return None
        root = results_folder(p)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Output files - {self._labels.get(p, Path(p).stem)}")
        dlg.resize(620, 360)
        v = QVBoxLayout(dlg)
        v.addWidget(W.wrapped_label(f"Results folder of this run:\n{plain_path(root)}",
                                    muted=True))
        lst = QListWidget()
        for text, folder in output_folders(p):
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, str(folder))
            it.setToolTip(plain_path(folder))
            lst.addItem(it)
        rf = QListWidgetItem(f"This run's file: {Path(p).name}")
        rf.setData(Qt.UserRole, str(Path(p).parent))
        rf.setToolTip(plain_path(p))
        lst.addItem(rf)
        if lst.count():
            lst.setCurrentRow(0)

        def open_it(*_a):
            it = lst.currentItem()
            if it is not None:
                W.open_path(str(it.data(Qt.UserRole)))
        lst.itemDoubleClicked.connect(open_it)
        v.addWidget(lst, 1)
        v.addWidget(W.row(W.button("Open", open_it, "Open the chosen folder.", strong=True),
                          W.button("Open results folder", lambda: W.open_path(str(root))),
                          W.button("Close", dlg.reject)))
        dlg.list = lst
        self._outputs_dlg = dlg
        if exec_:
            dlg.exec()
        return dlg

    # ----------------------------------------------------------- 4.2 menus
    def _fill_more_menu(self, m: QMenu) -> None:
        """The single 'More ▾' menu: adding runs, finding moved ones, list
        housekeeping, every saved file."""
        m.clear()
        m.addAction("Add a run file...", self._add_clicked).setToolTip(
            "A PeterPiper ROI or session file (.npz) saved with tracking.")
        m.addAction("Find my movies in a folder...", self._find_in_folder).setToolTip(
            "Look through a folder (and its subfolders, e.g. the lab's shared drive) for your "
            "tracked movies - also ones made on another computer - and add them to your list.")
        m.addAction("My data is in...", self._my_data_is_in).setToolTip(
            "Movies in your list that are not where they were saved (another computer, or a "
            "moved data folder): point to the folder that holds them now - each is matched "
            "exactly and the new place is remembered.")
        m.addSeparator()
        m.addAction("Untick all", lambda: self.set_checked([], wait=False))
        m.addAction("Open all experiments", self.tree.expandAll)
        m.addAction("Close all experiments", self.tree.collapseAll)
        m.addSeparator()
        m.addAction("Every saved file...", self._saved_files).setToolTip(
            "Every file PeterPiper saved (exports, comparisons, batch runs), newest first - "
            "click to open it or its folder.")
        self._view_lock_menu(m, ("Untick all", "Open all", "Close all", "Every saved file"))

    def _view_lock_menu(self, m: QMenu, keep: Sequence[str]) -> None:
        """4.4 view mode: every entry of this menu that would change the person's
        work is greyed, with a hover that says why; `keep`: the ones that only look
        (by the start of their text)."""
        if self.view is None:
            return
        for a in m.actions():
            if a.isSeparator() or a.text().startswith(tuple(keep)):
                continue
            a.setEnabled(False)
            a.setToolTip(self._view_tip(f"'{a.text().rstrip('.')}'"))

    def _fill_put_menu(self, m: QMenu) -> None:
        """'Move to experiment ▸': every experiment (4.5: its sub-experiments under
        it, one level in), 'Not in an experiment', a new one."""
        m.clear()
        m.setToolTipsVisible(True)
        for g in self._all_groups():
            if is_sub(g):
                a = m.addAction(SUB_INDENT + own_name(g), lambda g=g: self.put_selected_in(g))
                a.setToolTip(f"Move the selected movies into this sub-experiment of "
                             f"'{top_of(g)}'.")
            else:
                a = m.addAction(g, lambda g=g: self.put_selected_in(g))
                a.setToolTip("Move the selected movies into this experiment.")
        m.addAction(NO_GROUP, lambda: self.put_selected_in("")).setToolTip(
            "Take the selected movies out of their experiment.")
        m.addSeparator()
        m.addAction("New experiment...", lambda: (lambda n: n and self.put_selected_in(n))(
            self._new_group())).setToolTip(
            "Make a new experiment and move the selected movies into it.")

    def _fill_inside_menu(self, m: QMenu, g: str) -> None:
        """4.5 'Put inside ▸': the other experiments - experiment g becomes a
        sub-experiment of the one picked; a sub-experiment g moves into it. Greyed,
        with the reason as its hover text, when that cannot be done."""
        m.clear()
        m.setToolTipsVisible(True)
        own = own_name(g)
        if is_sub(g):
            others = [t for t in self._tops() if t != top_of(g)]
            why = "" if others else "There is no other experiment to move it into."
        else:
            others = [t for t in self._tops() if t != g]
            why = self.demote_problem(g, others[0]) if others else \
                "There is no other experiment to put it inside."
        for t in others:
            m.addAction(t, lambda t=t: self.put_group_inside(g, t)).setToolTip(
                f"'{own}' becomes a sub-experiment of '{t}'. Its movies stay in it.")
        m.setEnabled(not why)
        m.menuAction().setToolTip(why or (
            f"Move '{own}' into another experiment." if is_sub(g) else
            f"Make '{own}' a sub-experiment of another experiment - pick which. Its movies "
            "stay in it."))

    def _fill_sub_menu(self, m: QMenu, g: str) -> None:
        """4.5: the right-click menu of sub-experiment g."""
        own, top = own_name(g), top_of(g)
        a = m.addAction("Promote to an experiment", lambda: self.promote_group(g))
        a.setShortcut(QKeySequence("Shift+Tab"))
        a.setShortcutVisibleInContextMenu(True)
        a.setToolTip(f"Take '{own}' out of '{top}': it becomes an experiment of its own, "
                     f"right after '{top}'. Its movies stay in it. Shift+Tab does the same.")
        self._fill_inside_menu(m.addMenu("Put inside"), g)
        m.addAction(f"Rename '{own}'...", self._rename_group).setToolTip(
            f"Another name for this sub-experiment (it stays in '{top}').")
        m.addAction("Colour...", lambda: self._group_colour_dialog(g)).setToolTip(
            "The colour of this sub-experiment's line in the graphs.")
        for text, step in (("Move up", -1), ("Move down", 1)):
            a = m.addAction(text, lambda s=step: self.move_group_step(g, s))
            a.setEnabled(self.can_move_group(g, step))
            a.setToolTip(f"{text} past the next sub-experiment of '{top}'. You can also drag "
                         "its row.")
        a = m.addAction(f"Delete '{own}'", self._delete_group)
        why = self.delete_problem(g)
        a.setEnabled(not why)
        a.setToolTip("Deletes the empty sub-experiment." if not why else
                     "Move its movies out first (drag them onto another experiment).")

    def analyses_of(self, path: str) -> List[str]:
        """4.2: every analysis of this run's movie, newest first."""
        ps = [q for q in self._set_of.get(path, [path]) if q in self._cells]
        return sorted(ps, key=lambda q: history.analysis_key(
            dict(path=q, kind="", saved=self._saved_at.get(q, ""))), reverse=True)

    def analysis_text(self, path: str) -> str:
        """'1 Nov 2026 10:00 - Saved: my note' - one analysis in the menu."""
        from .historydlg import when_text
        saved = self._saved_at.get(path, "")
        return " - ".join(t for t in ((when_text(saved) if saved else ""),
                                      self.kind_text(path) or "Analysis") if t)

    def _fill_older_menu(self, m: QMenu, path: str) -> None:
        """'Use an older analysis ▸': this movie's analyses (date, kind, note), the
        one used now ticked, the best one marked."""
        m.clear()
        m.setToolTipsVisible(True)
        ps = self.analyses_of(path)
        cur = self.current_analysis(path)
        best = self.best_of(path)
        for q in ps:
            a = m.addAction(self.analysis_text(q) + ("   (best)" if q == best else ""),
                            lambda q=q: self.use_analysis(q))
            a.setCheckable(True)
            a.setChecked(q == cur)
            a.setToolTip(f"{plain_path(q)}" + (f"\nBy {self._who[q]}" if self._who.get(q)
                                                 else ""))
        m.setEnabled(len(ps) > 1)

    def context_menu(self, it) -> QMenu:
        """The right-click menu for this row (None: empty space). 4.2: a movie -
        'Use an older analysis ▸', 'Open in analysis', 'Show in folder', rename,
        colour, move, remove; an experiment - rename, colour, delete (empty only)."""
        m = QMenu(self)
        m.setToolTipsVisible(True)
        if it is not None and it.data(0, GROUP_ROLE) is None and it.data(0, FOLDER_ROLE) is None:
            p = str(it.data(0, PATH_ROLE) or "")
            if p in self._cells:
                if not it.isSelected():
                    self.tree.clearSelection()
                    it.setSelected(True)
                self.tree.setCurrentItem(it)
                older = m.addMenu("Use an older analysis")
                self._fill_older_menu(older, p)
                older.menuAction().setToolTip(
                    "This movie's other analyses (date, which save, your note). Nothing is "
                    "ever deleted; the one you pick is used until you save a newer one."
                    if len(self.analyses_of(p)) > 1 else
                    "This movie has only one analysis.")
                m.addAction("Open in analysis", lambda: self.open_in_analysis(p)).setToolTip(
                    "Close this window and open the movie in the analysis window with this "
                    "analysis loaded.")
                m.addAction("Show in folder", lambda: self.open_results_folder(p)).setToolTip(
                    "Open the folder with this movie's results (its exports, autosaves and "
                    "saved runs).")
                m.addSeparator()
                m.addAction("Rename in the graph...",
                            lambda: self.tree.editItem(it, COL_LABEL)).setToolTip(
                    "Another name for this movie in the list and in the graphs.")
                m.addAction("Colour...", lambda: self._run_colour_dialog(p)).setToolTip(
                    "The colour of this movie's line (when experiments are plotted: of its "
                    "experiment's line).")
                put = m.addMenu("Move to experiment")
                self._fill_put_menu(put)
                put.menuAction().setToolTip("Put the selected movies into an experiment or a "
                                            "sub-experiment (the same as dragging them there).")
                a = m.addAction("Remove from the list", self._remove_clicked)
                a.setShortcuts(_delete_keys())
                a.setToolTip("Only from this list - no file is deleted.")
        elif it is not None and is_sub(str(it.data(0, GROUP_ROLE) or "")):
            self.tree.setCurrentItem(it)         # 4.5: a sub-experiment
            self._fill_sub_menu(m, str(it.data(0, GROUP_ROLE)))
        elif it is not None and it.data(0, GROUP_ROLE) is not None:
            g = str(it.data(0, GROUP_ROLE))
            self.tree.setCurrentItem(it)
            if g:
                m.addAction(f"Rename '{g}'...", self._rename_group).setToolTip(
                    "Another name for this experiment. Its movies and sub-experiments "
                    "follow.")
                m.addAction("Colour...", lambda: self._group_colour_dialog(g)).setToolTip(
                    "The colour of this experiment's line in the graphs.")
                # 4.3: the order of the experiments, and the lock that keeps one in place
                lk = self.is_locked(g)
                for text, step in (("Move up", -1), ("Move down", 1)):
                    a = m.addAction(text, lambda s=step: self.move_group_step(g, s))
                    a.setEnabled(self.can_move_group(g, step))
                    a.setToolTip("Locked - unlock it first." if lk else
                                  f"{text} past the next experiment (locked ones keep their "
                                  f"place). You can also drag the experiment's row.")
                a = m.addAction("Unlock position" if lk else "Lock position",
                                lambda: self.set_locked(g, not lk))
                a.setToolTip("Let it be moved again." if lk else
                             "Keep this experiment where it is in the list: it cannot be "
                             "dragged, and moving the others never moves it.")
                # 4.5: sub-experiments - into the experiment above (Tab), into one
                # that is picked, or a new empty one in this experiment
                m.addSeparator()
                above = self.above_of(g)
                why = self.demote_problem(g)
                a = m.addAction(f'Demote into "{above}"' if above else
                                "Demote into the experiment above",
                                lambda: self.demote_group(g))
                a.setShortcut(QKeySequence(Qt.Key_Tab))
                a.setShortcutVisibleInContextMenu(True)
                a.setEnabled(not why)
                a.setToolTip(why or f"'{g}' becomes a sub-experiment of '{above}', the "
                             "experiment above it. Its movies stay in it. Tab does the same.")
                self._fill_inside_menu(m.addMenu("Put inside"), g)
                m.addAction("New sub-experiment...", lambda: self._new_sub(g)).setToolTip(
                    f"Make an empty sub-experiment in '{g}', then drag movies into it.")
                m.addSeparator()
                a = m.addAction(f"Delete '{g}'", self._delete_group)
                empty = not self.group_members(g)
                a.setEnabled(empty and not self._subs_of(g))
                a.setToolTip("Move its movies out first (drag them onto another experiment)."
                             if not empty else
                             "It still holds sub-experiments: promote them, put them inside "
                             "another experiment or delete them first." if self._subs_of(g)
                             else "Deletes the empty experiment.")
            m.addAction("New experiment...", self._new_group).setToolTip(
                "Make a new, empty experiment - then drag movies into it.")
        else:
            m.addAction("New experiment...", self._new_group).setToolTip(
                "Make a new, empty experiment - then drag movies into it.")
            m.addAction("Untick all", lambda: self.set_checked([], wait=False)).setToolTip(
                "Untick every movie: nothing is plotted.")
        self._view_lock_menu(m, ("Use an older analysis", "Show in folder", "Untick all"))
        return m

    def _tree_menu(self, pos) -> None:
        """Right-click on the list."""
        self.context_menu(self.tree.itemAt(pos)).exec(self.tree.viewport().mapToGlobal(pos))

    def _run_colour_dialog(self, p: str) -> None:
        if self.view_only("colours"):
            return
        key = self._group_of(p) if self.mode() != "runs" else None
        cur = self._current_colour_map().get(key or p, "#000000")
        c = QColorDialog.getColor(QColor(cur), self,
                                  f"Colour of {'experiment ' + key if key else 'this movie'}")
        if c.isValid():
            if key:
                self.set_group_colour(key, c.name().upper())
            else:
                self.set_colour(p, c.name().upper())

    def set_column_shown(self, col: int, on: bool) -> None:
        """Show / hide a column of the list (4.2: developer use only - not remembered)."""
        self.tree.header().setSectionHidden(col, not on)


    def _cap_combos(self) -> None:
        """1.1: a long entry (a long channel name ...) never makes the settings wider
        than the window: each dropdown is at most so wide (the text is shortened in
        the closed dropdown), its open list as wide as its longest entry."""
        combos = [self.cmb_mode, self.cmb_graph, self.cmb_points, self.cmb_err]
        for row in (self.row_y, self.row_x, self.row_y2):
            combos += [c for c in row.findChildren(QComboBox)]
        for c in combos:
            c.setMaximumWidth(340 if c in (self.cmb_mode, self.cmb_graph, self.cmb_points)
                              else 190)
            try:
                c.view().setMinimumWidth(c.view().sizeHintForColumn(0) + 28)
            except RuntimeError:
                pass
        self._fit_settings()

    def _fit_settings(self) -> None:
        """1.1: the plot settings box as tall (and the left side as wide) as its
        contents need - so it never needs a scroll bar."""
        sc = getattr(self, "_settings_scroll", None)
        if sc is None:
            return
        w = sc.widget()
        # 4.2: only the averages page needs the left side as wide as its settings box
        avg = getattr(self, "tabs", None) is None or self.tabs.currentIndex() == 1
        mw = max(420, w.minimumSizeHint().width() + 4) if avg else 420
        if self.vsplit.minimumWidth() != mw:
            self.vsplit.setMinimumWidth(mw)
        width = max(sc.viewport().width(), mw - 4)
        h = w.heightForWidth(width) if w.hasHeightForWidth() else -1
        h = max(h, w.minimumSizeHint().height(), w.sizeHint().height() if h < 0 else 0)
        h += 2 * sc.frameWidth()
        if sc.minimumHeight() != h:
            sc.setMinimumHeight(h)

    def resizeEvent(self, e) -> None:                              # noqa: N802
        super().resizeEvent(e)
        self._fit_settings()                    # wrapped texts are taller when narrower

    def set_colour(self, p: str, colour: str) -> None:
        """This run's colour (remembered for its name)."""
        if self.view_only("colours", quiet=True):
            return
        self._colours[p] = colour
        self._remember(self.plain_name(p), colour)
        self._remembered = self._load_remembered()
        self.refresh()

    def set_group_colour(self, group: str, colour: str) -> None:
        """This group's colour (remembered for its name)."""
        if self.view_only("colours", quiet=True):
            return
        self._group_colours[group] = colour
        self._remember(group, colour)
        self._remembered = self._load_remembered()
        self.refresh()

    def set_label(self, p: str, text: str) -> None:
        if self.view_only("names", quiet=True):
            return
        self._cells[p][COL_LABEL].setText(text)

    def _item_changed(self, item, col: int) -> None:
        if self._busy:
            return
        if item.data(0, GROUP_ROLE) is not None:      # an experiment: all its movies
            if col == COL_USE:
                self._group_ticked(item)
            return
        if item.data(0, FOLDER_ROLE):                 # (4.2: no movie folders are made)
            if col == COL_USE:
                self._folder_ticked(item)
            return
        p = str(item.data(0, PATH_ROLE) or "")
        if p not in self._cells:
            return
        if col == COL_LABEL and self.view is not None:      # 4.4: the name is theirs
            was, self._busy = self._busy, True
            try:
                item.setText(COL_LABEL, self._labels.get(p, item.text(COL_LABEL)))
            finally:
                self._busy = was
        elif col == COL_LABEL:
            self._plain[p] = item.text(COL_LABEL).strip() or Path(self._nd2.get(p, p)).stem
            self._labels[p] = self._plain[p]      # (_mark_duplicates tells same names apart)
            if p in self._runs:
                self._runs[p].label = self._labels[p]
            self._remember_label(p)
            self._show_line(p)
            self._mark_duplicates()
            self.refresh()
        elif col == COL_USE:
            if item.checkState(COL_USE) == Qt.Checked and p not in self._runs:
                self._start_load(p)                   # 4.2: in the background
            self._show_cells(p)
            if self._bulk:                            # V2.9: once, when all are ticked
                self._bulk_dirty = True
                return
            self._after_ticks()

    def _after_ticks(self) -> None:
        """The ticks changed: the graph panel and the averages follow (what is loaded)."""
        self._light = True
        try:
            self._recompute()
        finally:
            self._light = False
        self._set_loading()
        self._save_view_prefs()

    # ............................................ 4.2: loading in the background
    def _start_load(self, p: str) -> None:
        """Read run p in a background job (never on the UI thread). A run read
        before (this window, or compare.load_run_cached's memory) is used at once;
        the job then only checks its file is unchanged."""
        if p in self._runs or p in self._pending or p not in self._cells:
            return
        run = self._preloaded.pop(p, None)            # V2.9: read already (Add run file)
        if isinstance(run, Exception):
            self._load_failed(p, run)
            return
        check = False
        if run is None:
            run = C.peek_run(p)                       # 4.2: in memory - no file touched
            check = run is not None                   # (its file is checked in the background)
        if run is not None:                           # (the caller redraws)
            self._use_run(p, run, getattr(run, "_rd42", None), apply=False)
            if not check:
                return
        self._load_errors.pop(p, None)
        if self._closing:                             # shown again after closing
            self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="compare-load")
            self._closing = False
        sig = self._loaded_sig

        def job(path=p):
            try:
                r = C.load_run_cached(path)
                rd = getattr(r, "_rd42", None)
                if rd is None or rd.meas is not r.meas:
                    from .. import graphbuilder as GB
                    rd = GB.RunData.from_run(r)
                    rd.meas = r.meas
                    r._rd42 = rd                       # made once per loaded run
                res = (r, rd)
            except Exception as e:                     # noqa: BLE001 (shown on its row)
                res = e
            try:
                sig.done.emit(path, res)
            except RuntimeError:                       # the window is gone
                pass
        fu = self._pool.submit(job)
        (self._checking if check else self._pending)[p] = fu

    def _on_loaded(self, p: str, res) -> None:
        """A background load finished (UI thread): keep it; the list and the graph
        are updated a moment later (several finishing together: once). A check of
        a run shown from memory: replaced only if its file changed."""
        checked = self._checking.pop(p, None) is not None and p not in self._pending
        self._pending.pop(p, None)
        if p not in self._cells:
            return
        if isinstance(res, Exception):
            if not checked:
                self._load_failed(p, res)
        else:
            run, rd = res
            if self._runs.get(p) is run:
                if checked:
                    return                             # unchanged: nothing to do
            else:
                self._use_run(p, run, rd, apply=False)
        self._apply_timer.start()

    def _use_run(self, p: str, run, rd=None, apply: bool = True) -> None:
        run.label = self._labels.get(p, run.label)
        self._runs[p] = run
        self._load_errors.pop(p, None)
        if rd is not None and rd.meas is run.meas:
            self._rd[p] = rd
        self._show_cells(p)
        if apply and not self._bulk:
            self._after_ticks()
        elif apply:
            self._bulk_dirty = True

    def _load_failed(self, p: str, e: Exception) -> None:
        """A run that cannot be read: unticked, 'can't read' on its row (the reason
        in its hover) - never a box popping up from a background job."""
        self._load_errors[p] = error_text(e) if not isinstance(e, ValueError) else str(e)
        was, self._busy = self._busy, True
        try:
            if p in self._cells:
                self._use(p).setCheckState(Qt.Unchecked)
        finally:
            self._busy = was
        self._show_cells(p)

    def _apply_loaded(self) -> None:
        """Put the runs loaded so far into the graph panel and the averages."""
        if self._bulk:
            self._bulk_dirty = True
            return
        self._after_ticks()
        if not self._loading_count():
            self._apply_wanted_view()
            self._run_after_load()

    def _when_loaded(self, fn) -> None:
        """4.4: run fn() (window thread) once every ticked movie is loaded - at once if
        none is loading. A newer request replaces one still waiting (the latest wins)."""
        self._after_load = [fn]
        if not self._loading_count() and not self._bulk:
            self._run_after_load()

    def _run_after_load(self) -> None:
        todo, self._after_load = self._after_load, []
        for fn in todo:
            try:
                fn()
            except Exception as e:                                 # noqa: BLE001
                self.say("That did not work: " + html.escape(error_text(e)), "warn")

    def _loading_count(self) -> int:
        """Ticked movies still loading."""
        return sum(1 for p in self._pending if self._is_on(p))

    def _set_loading(self) -> None:
        n = self._loading_count()
        b = getattr(self, "builder", None)
        if b is not None and hasattr(b, "set_loading"):
            b.set_loading(n)
        for p in list(self._pending):
            self._show_cells(p)

    def loading(self) -> List[str]:
        """4.2: the ticked runs still loading."""
        return [p for p in self._pending if self._is_on(p)]

    def wait_loaded(self, timeout: float = 120.0) -> bool:
        """4.2: wait (the window keeps working) until every ticked run is loaded
        and shown; False on timeout. For scripts and tests - the window itself
        never waits."""
        from PySide6.QtWidgets import QApplication
        t0 = time.perf_counter()
        while self._pending and time.perf_counter() - t0 < timeout:
            QApplication.processEvents()
            time.sleep(0.003)
        QApplication.processEvents()
        if self._apply_timer.isActive():
            self._apply_timer.stop()
            self._apply_loaded()
        return not self._pending

    def _one_per_movie(self, p: str) -> None:
        """4.2: one row per movie - nothing to untick (kept for older callers)."""

    def _group_ticked(self, gf) -> None:
        """An experiment's tick: on = every movie in it, off = none (they load in the
        background). 4.5: everything inside it - the movies of its sub-experiments too."""
        on = gf.checkState(COL_USE) != Qt.Unchecked
        kids: List[str] = []

        def walk(it) -> None:
            for j in range(it.childCount()):
                ch = it.child(j)
                if ch.data(0, GROUP_ROLE) is not None:
                    walk(ch)
                elif ch.data(0, PATH_ROLE):
                    kids.append(str(ch.data(0, PATH_ROLE)))
        walk(gf)
        with self._ticking(kids if on else []):
            for q in kids:
                if q in self._cells:
                    self._use(q).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _ticking(self, load: Sequence[str]):
        """V2.9: tick many runs at once - the lists / graph are redone once at the end
        instead of after every run. 4.2: the runs load in the background (nothing
        waits here)."""
        from contextlib import contextmanager

        @contextmanager
        def bulk():
            self._bulk += 1
            try:
                yield
            finally:
                self._bulk -= 1
                if not self._bulk and self._bulk_dirty:
                    self._bulk_dirty = False
                    self._after_ticks()
        return bulk()

    def _folder_ticked(self, folder) -> None:
        """(before 4.2) A movie folder's tick: on = its newest analysis (or the one
        already ticked), off = none of its analyses."""
        kids = [str(folder.child(j).data(0, PATH_ROLE)) for j in range(folder.childCount())]
        if folder.checkState(COL_USE) == Qt.Checked:
            if not any(self._is_on(q) for q in kids) and kids:
                newest = max(kids, key=lambda q: self._saved_at.get(q, ""))
                self._use(newest).setCheckState(Qt.Checked)
        else:
            for q in kids:
                if self._is_on(q):
                    self._use(q).setCheckState(Qt.Unchecked)

    def set_checked(self, paths: Sequence[str], wait: bool = True) -> None:
        """Tick exactly these runs (tests and 'open with these'): a run that is an
        older analysis of a movie becomes the analysis its movie shows (this
        session). wait: until they are loaded (the window keeps working)."""
        want = set()
        for p in paths:
            row = self._row_of(p)
            if row is not None:
                want.add(row)
        for p in want:
            if self.current_analysis(p) != p:
                self.use_analysis(p, remember=False)
        shown = self._paths
        with self._ticking([p for p in shown if p in want]):
            for p in shown:
                self._use(p).setCheckState(Qt.Checked if p in want else Qt.Unchecked)
        if wait:
            self.wait_loaded()

    # ............................................. 4.2: one row per movie
    def best_of(self, path: str) -> str:
        """The best analysis of this run's movie (history.best_analysis)."""
        ps = [q for q in self._set_of.get(path, [path]) if q in self._cells] or [path]
        return history.best_analysis([dict(path=q, kind=self._kind.get(q, ""),
                                           saved=self._saved_at.get(q, "")) for q in ps]) or path

    def _pin_key(self, path: str) -> str:
        return f"path:{self._norm(path)}"

    def current_analysis(self, path: str) -> str:
        """The analysis this run's movie shows: one picked with 'Use an older
        analysis' (until a newer analysis of the movie is saved), else the best."""
        ps = [q for q in self._set_of.get(path, [path]) if q in self._cells] or [path]
        newest = max((self._saved_at.get(q, "") for q in ps), default="")
        for q in ps:
            pin = self._pins.get(self._pin_key(q))
            if pin is not None and str(pin.get("newest") or "") >= newest:
                return q
        return self.best_of(path)

    def use_analysis(self, path: str, remember: bool = True) -> None:
        """4.2 'Use an older analysis': the movie shows (and plots, if ticked) this
        analysis; remembered (remember=True) until a newer analysis is saved."""
        if path not in self._cells:
            return
        ps = [q for q in self._set_of.get(path, [path]) if q in self._cells] or [path]
        cur = self.current_analysis(path)
        for q in ps:
            self._pins.pop(self._pin_key(q), None)
        if path != self.best_of(path):
            self._pins[self._pin_key(path)] = dict(
                newest=max((self._saved_at.get(q, "") for q in ps), default=""),
                remember=bool(remember))
        self._update_prefs(analysis_pins={k: v for k, v in self._pins.items()
                                          if v.get("remember", True)})
        if cur == path:
            return
        was_on = self._is_on(cur)
        was, self._busy = self._busy, True
        try:
            for q in ps:
                if q != path and self._is_on(q):
                    self._use(q).setCheckState(Qt.Unchecked)
            if was_on:
                self._use(path).setCheckState(Qt.Checked)
        finally:
            self._busy = was
        sel = cur in self._selected_paths()
        self._tell_apart()                    # 4.5: the movie now carries this one's name
        self._rebuild_tree()
        if sel and path in self._items:
            self.tree.setCurrentItem(self._items[path])
        if was_on and path not in self._runs:
            self._start_load(path)
        self._show_cells(path)
        if self._bulk:
            self._bulk_dirty = True
        else:
            self._after_ticks()

    def chosen(self) -> List[C.Run]:
        return [self._runs[p] for p in self._paths if self._is_on(p) and p in self._runs]

    def mode(self) -> str:
        """'runs' | 'dishes' | 'pooled' - how the lines are made (4.5: the two
        'Sub-experiments: ...' choices are 'dishes' / 'pooled' too - the same
        arithmetic, one line per sub-experiment; see level() and shown_mode())."""
        m = self.cmb_mode.currentData() or "runs"
        return SUB_MODE_BASE.get(m, m)

    def shown_mode(self) -> str:
        """The Show box's own choice: mode(), or 'subdishes' / 'subpooled' (4.5)."""
        return self.cmb_mode.currentData() or "runs"

    def level(self) -> str:
        """4.5: 'sub' when Show is one of the 'Sub-experiments: ...' choices (one line
        per sub-experiment), else 'top' (one line per experiment)."""
        return "sub" if self.shown_mode() in SUB_MODE_BASE else "top"

    def set_mode(self, mode: str) -> None:
        i = self.cmb_mode.findData(mode)
        if i < 0:                 # 4.5: no sub-experiment (left): the same for experiments
            i = self.cmb_mode.findData(SUB_MODE_BASE.get(mode, mode))
        self.cmb_mode.setCurrentIndex(max(0, i))

    def _line_options(self) -> List[str]:
        """The graph panel's 'One line per' choices; 4.5: 'sub-experiment' only while
        a sub-experiment exists."""
        opts = list(LINE_OPTIONS)
        if self.has_subs():
            opts.insert(1, SUB_LINE)
        return opts

    def _sync_levels(self) -> None:
        """4.5: the choices that need a sub-experiment - 'One line per: sub-experiment'
        and Show's two 'Sub-experiments: ...' entries - are offered only while at
        least one sub-experiment exists. With none, both boxes are never touched
        here: they are what they were before 4.5."""
        if not hasattr(self, "cmb_mode"):
            return
        has = self.has_subs()
        if getattr(self, "_subs_offered", False) == has:
            return
        self._subs_offered = has
        # a movie in a sub-experiment sits two levels in: the tick column is one level
        # wider then, so its tick box is never cut off
        self.tree.setColumnWidth(COL_USE, USE_WIDTH + (self.tree.indentation() if has else 0))
        cmb = self.cmb_mode
        cur = cmb.currentData()
        cmb.blockSignals(True)
        try:
            for key, _text in SUB_MODES:
                i = cmb.findData(key)
                if i >= 0:
                    cmb.removeItem(i)
            if has:
                for key, text in SUB_MODES:
                    cmb.addItem(text, key)
                    cmb.setItemData(cmb.count() - 1, MODE_TIPS[key], Qt.ToolTipRole)
            i = cmb.findData(cur)
            if i < 0:                           # its sub-experiments are gone
                i = cmb.findData(SUB_MODE_BASE.get(cur, cur))
            cmb.setCurrentIndex(max(0, i))
            # the box as wide as its longest entry now (its width is otherwise kept
            # from the first time it was shown)
            pol = cmb.sizeAdjustPolicy()
            cmb.setSizeAdjustPolicy(QComboBox.AdjustToContents)
            cmb.setSizeAdjustPolicy(pol)
        finally:
            cmb.blockSignals(False)
        if hasattr(self, "_width_timer"):        # (the settings are all there)
            self._cap_combos()
        if getattr(self, "_line_opts_set", False):
            self.builder.set_line_options(self._line_options())

    def graph(self) -> str:
        """'time' (the time course) or a kinetics parameter key."""
        return self.cmb_graph.currentData() or GRAPH_TIME

    def set_graph(self, key: str) -> None:
        self.cmb_graph.setCurrentIndex(max(0, self.cmb_graph.findData(key)))

    def _view_changed(self) -> None:
        self._save_view_prefs()
        self.refresh()

    def _group_of(self, path: str) -> str:
        """The line a movie belongs to when experiments are plotted: its experiment,
        else its own name. 4.5: its TOP experiment (every movie inside it, its
        sub-experiments included) - or, when Show is 'Sub-experiments: ...', its
        sub-experiment by its stored name (a movie directly in an experiment: that
        experiment)."""
        g = self._groups.get(path, "").strip()
        if g and self.level() != "sub":
            g = top_of(g)
        return g or self._labels.get(path, Path(path).stem)

    def groups(self) -> List[tuple]:
        """[(group name, [runs])] of the ticked runs, in list order (4.5: the name is
        the line's key - group_labels() has the names shown)."""
        out: Dict[str, List[C.Run]] = {}
        for r in self.chosen():
            out.setdefault(self._group_of(r.path), []).append(r)
        return list(out.items())

    def sub_labels(self, paths: Sequence[str]) -> Dict[str, str]:
        """4.5: {a line's key: the name shown} for one line per sub-experiment of
        these movies. Key: the stored name of the movie's sub-experiment (or of its
        experiment when it sits directly in one), else the movie's own name. A
        sub-experiment is shown by its OWN name when every line then has a different
        name; else every sub-experiment by its full name ('Experiment › Sub')."""
        short: Dict[str, str] = {}
        for q in paths:
            g = self._groups.get(q, "").strip()
            key = g or self._labels.get(q, Path(q).stem)
            short[key] = own_name(g) if g and is_sub(g) else key
        if len(set(short.values())) == len(short):
            return short
        return {k: k for k in short}

    def group_labels(self) -> Dict[str, str]:
        """{groups() key: its name in legends, tables and Prism} - only where the
        two differ (4.5: sub-experiments shown by their own names)."""
        if self.level() != "sub":
            return {}
        return self.sub_labels([r.path for r in self.chosen()])

    # --------------------------------------------------------- cell line
    def _auto_line(self, path: str) -> Optional[CL.CellLine]:
        return (CL.match(self.plain_name(path)) or CL.match(self._nd2.get(path, "")) or
                CL.match(Path(path).name))

    def cell_line_of(self, path: str) -> Tuple[str, Optional[CL.CellLine], bool]:
        """(name shown in the Cell line column, the known cell line or None,
        chosen by the user?). Name 'Unknown' = no cell line."""
        ov = self._line_override.get(path)
        if ov:
            if ov.strip().lower() == UNKNOWN.lower():
                return UNKNOWN, None, True
            cl = CL.by_name(ov)
            return (cl.name if cl else ov), cl, True
        own = self._own_line(path)               # 4.5: confirmed when the movie was done
        if own:
            cl = CL.by_name(own)
            return (cl.name if cl else own), cl, False
        cl = self._auto_line(path)
        return (cl.name if cl else UNKNOWN), cl, False

    def _own_line(self, path: str) -> str:
        """4.5: the cell type kept WITH the run (a movie done with smart detect: 'What
        was this movie?'), '' when it has none. Your own choice in this window still
        comes first; a name in the file name comes after it."""
        seen = self.__dict__.setdefault("_own_lines", {})    # (read once per run file)
        if path not in seen:
            try:
                from ..roifile import read_summary
                seen[path] = str((read_summary(path) or {}).get("cell_type") or "").strip()
            except Exception:                                      # noqa: BLE001
                seen[path] = ""
        return seen[path]

    def _colour_line(self, path: str):
        """For celllines.assign_colours(lines=...): CellLine, a typed name (str),
        '' (Unknown on purpose) or None (read it from the name)."""
        name, cl, chosen = self.cell_line_of(path)
        if cl is not None:
            return cl
        if chosen:
            return "" if name == UNKNOWN else name
        return None

    def _ensure_line_name(self, name: str) -> None:
        """A typed cell line name joins the dropdown lists (sorted)."""
        lst = self._line_model.stringList()
        if any(s.lower() == name.lower() for s in lst):
            return
        pos = 1
        while pos < len(lst) and lst[pos].lower() < name.lower():
            pos += 1
        self._line_model.insertRows(pos, 1)
        self._line_model.setData(self._line_model.index(pos, 0), name)

    def _show_line(self, path: str) -> None:
        """The dropdown and the (sort) text of this run's Cell line cell."""
        if path not in self._cells:
            return
        name, cl, chosen = self.cell_line_of(path)
        self._ensure_line_name(name)
        cb = self._combos.get(path)
        self._busy = True
        try:
            self._cells[path][COL_LINE].setText(name)
            if cb is not None:
                cb.blockSignals(True)
                i = cb.findText(name, Qt.MatchFixedString)
                cb.setCurrentIndex(i)
                cb.setEditText(name)
                cb.lineEdit().setCursorPosition(0)   # 4.3: a long name shows its start
                cb.blockSignals(False)
                cb.setToolTip(
                    ("Chosen by you - remembered for this .nd2. " if chosen else
                     "Read from the file / run name. " if cl else
                     "Not a known cell line - you choose its colour. ") +
                    "Pick another cell line from the list, or type a new name, if it is wrong "
                    "(the colour family follows).")
        finally:
            self._busy = False

    def _line_chosen(self, path: str, text: str, explicit: bool = True) -> None:
        """The user picked (explicit) / typed (Enter or leaving the field) a cell
        line for this run. Leaving the field unchanged changes nothing."""
        if self._busy or path not in self._cells:
            return
        t = str(text or "").strip()
        if not t or t.lower() in (UNKNOWN.lower(), "?"):
            name = UNKNOWN
        else:
            cl = CL.by_name(t)
            name = cl.name if cl else next(           # a typed name: its first spelling
                (s for s in self._line_model.stringList() if s.lower() == t.lower()), t)
        if self._line_override.get(path) == name or \
                (not explicit and name == self.cell_line_of(path)[0]):
            self._show_line(path)
            return
        self.set_cell_line(path, name)

    def set_cell_line(self, path: str, name: str) -> None:
        """This run's cell line (as if chosen in the dropdown): wins over the
        name match, re-colours the run, remembered for its .nd2. 4.2: a property of
        the MOVIE - every analysis of it gets it."""
        if path not in self._cells or self.view_only("cell lines", quiet=True):
            return
        for q in self._set_of.get(path, [path]):
            if q in self._cells:
                self._line_override[q] = name
                self._saved_lines[self.run_key(q)] = name
        self._line_override[path] = name
        self._saved_lines[self.run_key(path)] = name
        self._update_prefs(cell_lines=self._merged_lines())
        self._colours.pop(path, None)                       # re-colour from the new family
        self._forget(self.plain_name(path))
        self._remembered = self._load_remembered()
        self._show_line(path)
        self._ask_unknown()
        self.refresh()

    def _merged_lines(self) -> Dict[str, str]:
        cl = self._prefs().get("cell_lines")
        d = dict(cl) if isinstance(cl, dict) else {}
        d.update(self._saved_lines)
        return d

    # ------------------------------------------------------ same .nd2
    def _mark_duplicates(self) -> None:
        """Which runs are analyses of one .nd2 (compare.same_nd2) - 4.2: each such set
        is ONE movie row (self._set_of); the hidden 'Version' column says which."""
        self._dups = C.same_nd2([self._ident[p] for p in self._cells if p in self._ident])
        sets = self._sets_of(list(self._cells))
        # newest analysis first inside a set; sets ordered by their newest analysis
        for ps in sets:
            ps.sort(key=lambda q: self._saved_at.get(q, ""), reverse=True)
        sets.sort(key=lambda ps: self._saved_at.get(ps[0], ""), reverse=True)
        self._set_of = {q: list(ps) for ps in sets for q in ps}    # 4.2: a movie's analyses
        self._dup_sets = [ps for ps in sets if len(ps) > 1]
        self._tell_apart()                    # 4.5: two movies never share a name
        colour_of, ver_of, key_of = {}, {}, {}
        for k, ps in enumerate(self._dup_sets):
            for j, q in enumerate(ps):
                colour_of[q] = DUP_COLOURS[k % len(DUP_COLOURS)]
                n = len(ps)
                ver_of[q] = (f"newest ({n} of {n})" if j == 0 else
                             f"oldest (1 of {n})" if j == n - 1 else f"older ({n - j} of {n})")
        for ps in sets:
            for q in ps:
                key_of[q] = f"{self._saved_at.get(ps[0], '')}|{self._saved_at.get(q, '')}"
        was, self._busy = self._busy, True
        try:
            for p in list(self._cells):
                its = self._cells[p]
                pv = self._app_ver.get(p, "")
                v = ver_of.get(p, "")
                its[COL_VER].setText(", ".join(t for t in (pv, v.split(" (")[0] + (
                    f" of {len(next(ps for ps in self._dup_sets if p in ps))}" if v else ""))
                    if t) or "")
                its[COL_VER].setData(SORT_ROLE, key_of.get(p, ""))
                twins = self._dups.get(p, [])
                its[COL_VER].setToolTip(
                    ("Another analysis of the same .nd2 movie (one dish): " +
                     "; ".join(f"{self._twin_text(q)} ({C.SAME_REASONS[w]})" for q, w in twins) +
                     ". The movie is listed once.") if twins else
                    "The only analysis of this .nd2 in the list.")
                col = colour_of.get(p)
                for c in (COL_FILE, COL_VER):
                    its[c].setBackground(QBrush(QColor(col)) if col else QBrush())
                    its[c].setForeground(QBrush(QColor("#000000")) if col else QBrush())
        finally:
            self._busy = was
        self._make_folders(self._dup_sets)

    # ------------------------------------------- one name, two movies (4.5)
    def plain_name(self, path: str) -> str:
        """The name as typed (or the file's own name) - without the folder or number
        that tells two movies with one name apart."""
        return self._plain.get(path) or self._labels.get(path, "")

    def own_name_of(self, path: str) -> str:
        """The name you typed for this run ('' = it carries its file's name)."""
        plain = self.plain_name(path)
        auto = Path(self._nd2.get(path, path)).stem
        return "" if plain in (auto, auto + self._theirs.get(path, "")) else plain

    def _folder_parts(self, ps: Sequence[str]) -> List[str]:
        """The folders the movie's .nd2 was in when it was analysed, outermost first
        (its newest analysis that knows; [] = not known)."""
        for q in ps:
            full = str(self._nd2_path.get(q) or "")
            if full:
                parts = [s for s in re.split(r"[\\/]+", full) if s][:-1]
                if parts:
                    return parts
        return []

    def _tell_apart(self) -> None:
        """Two DIFFERENT movies never share a name in the list - one name is one line
        in every graph, table and Prism file. A movie that carries its file's own
        name gets its folder after it ('name (folder)'; as many folders as tell
        them apart). Names that are still the same (typed twice, or no folder is
        known) get ' (2)', ' (3)' ... in the order the movies were analysed.
        A movie's name is the name of the analysis it shows (current_analysis); its
        other analyses keep theirs until they are shown."""
        low = str.casefold
        movies, seen = [], set()                  # [(the analysis shown, all of them)]
        for p in self._cells:
            if p in seen:
                continue
            ps = [q for q in self._set_of.get(p, [p]) if q in self._cells] or [p]
            if p not in ps:
                ps = [p]
            seen.update(ps)
            cur = self.current_analysis(p)
            movies.append((cur if cur in ps else ps[0], ps))
        all_of = dict(movies)
        new = {cur: self.plain_name(cur) for cur, _ps in movies}

        def clashes():
            by: Dict[str, List[str]] = {}
            for cur, _ps in movies:
                by.setdefault(low(new[cur]), []).append(cur)
            return {nm: ms for nm, ms in by.items() if len(ms) > 1}

        # 1. the folder, for the movies that carry their file's name
        for nm, ms in clashes().items():
            parts = {q: self._folder_parts([q] + all_of[q]) for q in ms
                     if self.own_name_of(q) == ""}
            auto = [q for q in ms if parts.get(q)]
            if not auto:
                continue
            others = {low(v) for v in new.values()} - {nm}
            for depth in range(1, 5):
                names = {}
                for q in auto:
                    stem, th = self.plain_name(q), self._theirs.get(q, "")
                    if th and stem.endswith(th):
                        stem = stem[:-len(th)]
                    names[q] = f"{stem} ({'/'.join(parts[q][-depth:])}){th}"
                flat = [low(v) for v in names.values()]
                apart = len(set(flat)) == len(flat) and not (set(flat) & others)
                if apart or depth == 4 or all(len(parts[q]) <= depth for q in auto):
                    new.update(names)             # (not apart at any depth: step 2)
                    break
        # 2. a number, for what is still the same
        taken = {low(v) for v in new.values()}
        for nm, ms in sorted(clashes().items()):
            ms = sorted(ms, key=lambda q: (min(self._saved_at.get(x, "") for x in all_of[q]),
                                           q))
            n = 1
            for q in ms[1:]:
                n += 1
                while low(f"{new[q]} ({n})") in taken:
                    n += 1
                new[q] = f"{new[q]} ({n})"
                taken.add(low(new[q]))
        was, self._busy = self._busy, True
        try:
            for q in self._cells:
                name = new.get(q) or self.plain_name(q)
                if self._labels.get(q) == name:
                    continue
                self._labels[q] = name
                self._cells[q][COL_LABEL].setText(name)
                if q in self._runs:
                    self._runs[q].label = name
        finally:
            self._busy = was

    def _make_folders(self, sets: List[List[str]]) -> None:
        """V2.8: the list as folders - one per group. 4.2: one per experiment (in the
        order they were made; 'Not in an experiment' last), ONE row per movie in it
        (its current analysis; the others are reached by right-click). Rows keep
        their tick, name and experiment; their Cell line dropdowns are made again."""
        self._dup_sets_all = [ps for ps in sets if len(ps) > 1]
        self._rebuild_tree()

    def _movies(self) -> List[List[str]]:
        """Every movie as the list of its analyses (in the list)."""
        out, seen = [], set()
        for p in self._items:
            if p in seen:
                continue
            ps = [q for q in self._set_of.get(p, [p]) if q in self._items] or [p]
            if p not in ps:
                ps = [p]
            seen.update(ps)
            out.append(ps)
        return out

    def _rebuild_tree(self) -> None:
        if not hasattr(self, "_gfolders"):
            self._gfolders: Dict[str, _RunItem] = {}
        was_open = {g: it.isExpanded() for g, it in self._gfolders.items()}
        was = self.tree.isSortingEnabled()
        self.tree.setSortingEnabled(False)
        busy0, self._busy = self._busy, True
        load = []
        try:
            for i in reversed(range(self.tree.topLevelItemCount())):    # take everything out
                top = self.tree.takeTopLevelItem(i)
                stack = [top]
                while stack:
                    it = stack.pop()
                    for j in reversed(range(it.childCount())):
                        stack.append(it.takeChild(j))
            self._folders, self._gfolders = {}, {}
            self._combos = {}                     # Qt deleted the dropdowns with their rows
            # 4.2: one row per movie - its current analysis; a tick on another analysis
            # of the movie moves to it (one dish is never plotted twice)
            shown = []
            for ps in self._movies():
                cur = self.current_analysis(ps[0])
                if cur not in ps:
                    cur = ps[0]
                ticked = any(self._is_on(q) for q in ps)
                for q in ps:
                    if q != cur and self._is_on(q):
                        self._use(q).setCheckState(Qt.Unchecked)
                if ticked and not self._is_on(cur):
                    self._use(cur).setCheckState(Qt.Checked)
                if ticked and cur not in self._runs:
                    load.append(cur)
                shown.append(cur)
            self._shown = shown
            # 4.5: a renamed / demoted / promoted row stays as open as it was
            open_as = self.__dict__.pop("_open_as", None) or {}
            names = self._all_groups()

            def by_name(x):
                return _natural(self._labels.get(x, ""))
            for gi, g in enumerate([x for x in names if not is_sub(x)] + [""]):
                movies = [q for q in shown if (self._groups.get(q, "").strip() or "") == g]
                if not movies and not g:
                    continue
                gf = self._group_row(g, gi)
                self.tree.addTopLevelItem(gf)
                self._gfolders[g] = gf
                # 4.5: its sub-experiments first (each with its movies), then its own
                subs = [x for x in names if g and is_sub(x) and top_of(x) == g]
                for si, s in enumerate(subs):
                    sf = self._group_row(s, si)
                    gf.addChild(sf)
                    self._gfolders[s] = sf
                    for q in sorted((q for q in shown
                                     if self._groups.get(q, "").strip() == s), key=by_name):
                        sf.addChild(self._items[q])
                    sf.setExpanded(was_open.get(open_as.get(s, s), True))
                for q in sorted(movies, key=by_name):
                    gf.addChild(self._items[q])
                gf.setExpanded(was_open.get(open_as.get(g, g), True))
        finally:
            self._busy = busy0
            self.tree.setSortingEnabled(was)
        for q in self._shown:
            self._attach_combo(q)
            self._show_line(q)
            self._show_cells(q)                   # its hover: the analyses, the experiment
        self._sync_levels()                       # 4.5: choices that need a sub-experiment
        self._refresh_groups_panel()
        for q in load:                            # ticks moved onto a movie's analysis
            self._start_load(q)

    def _group_row(self, g: str, index: int) -> _RunItem:
        """The row of an experiment ('' = 'Not in an experiment') or - 4.5, g with
        the separator - of a sub-experiment (its own name; no lock)."""
        gf = _RunItem()
        gf.setData(0, GROUP_ROLE, g)
        gf.setData(0, SORT_ROLE, index)
        self._lock_look(gf, g)                     # 4.3: draggable unless locked; the lock
        gf.setCheckState(COL_USE, Qt.Unchecked)
        if is_sub(g):
            own, top = own_name(g), top_of(g)
            gf.setText(COL_LABEL, own)
            gf.setToolTip(COL_LABEL, tip_html(
                f"A sub-experiment of '{html.escape(top)}'. Tick it to plot all its movies; "
                "drag movies here to add them; drag this row up or down inside its "
                "experiment; double-click to rename it; right-click to make it an experiment "
                "of its own (Promote) and for more.", title=own))
            gf.setToolTip(COL_USE, "Tick to plot every movie of this sub-experiment.")
            return gf
        gf.setText(COL_LABEL, (g or NO_GROUP))
        gf.setToolTip(COL_LABEL, tip_html(
            "Your movies from one day or run. Tick it to plot all its movies; drag "
            "movies here to add them; drag this row up or down to change the order "
            "(the lock on the right keeps it in place); double-click to rename it; "
            "right-click for more."
            if g else "Movies not in an experiment yet - drag them onto an experiment "
            "(or make one with 'New experiment').", title=g or NO_GROUP))
        gf.setToolTip(COL_USE, "Tick to plot every movie of this experiment.")
        return gf

    def duplicate_sets(self) -> List[List[str]]:
        """Ticked runs that are analyses of one .nd2: [[path, path, ...], ...]."""
        return [ps for ps in self._sets_of([r.path for r in self.chosen()]) if len(ps) > 1]

    def _sets_of(self, on: List[str]) -> List[List[str]]:
        """These runs split into sets made from one .nd2 (singletons included)."""
        onset = set(on)
        parent = {p: p for p in on}

        def root(p):
            while parent[p] != p:
                parent[p] = parent[parent[p]]
                p = parent[p]
            return p
        for p in on:
            for q, _w in self._dups.get(p, []):
                if q in onset:
                    parent[root(p)] = root(q)
        sets: Dict[str, List[str]] = {}
        for p in on:
            sets.setdefault(root(p), []).append(p)
        return list(sets.values())

    def folder_of(self, path: str) -> Optional[_RunItem]:
        """The movie folder a run is in (None: a run of its own)."""
        it = self._items.get(path)
        par = it.parent() if it is not None else None
        return par if par is not None and par.data(0, FOLDER_ROLE) is not None else None

    def version_of(self, path: str) -> str:
        """The Version column's text of a run."""
        return self._cells[path][COL_VER].text() if path in self._cells else ""

    def _twin_text(self, path: str) -> str:
        """'movie1 (saved 1 Nov 2026 21:52)' - which other analysis it is."""
        from .historydlg import when_text
        saved = self._saved_at.get(path, "")
        lab = self._labels.get(path, Path(path).stem)
        return f"{lab} (saved {when_text(saved)})" if saved else lab

    def duplicate_warning(self) -> str:
        """'' or the plain warning about ticked runs made from one .nd2."""
        out = []
        for ps in self.duplicate_sets():
            names = [f"'{self._twin_text(p)}'" for p in ps]
            who = (", ".join(names[:-1]) + " and " + names[-1]) if len(names) > 1 else names[0]
            nd2 = self._nd2.get(ps[0], "")
            txt = (f"Runs {who} are analyses of the same .nd2 file ({nd2}): averaging them "
                   f"would count one dish twice.")
            if self.mode() != "runs":
                gs = sorted({self._group_of(p) for p in ps})
                txt += (f" They are in one group ({gs[0]})." if len(gs) == 1 else
                        " They are in different groups (" + ", ".join(gs) + "): the same "
                        "dish would be in more than one group.")
            out.append(txt)
        if out:
            out.append("Untick all but one of them (or remove the extra ones from the list).")
        return " ".join(out)

    def _confirm_duplicates(self, text: str) -> bool:
        r = QMessageBox.question(self, "The same .nd2 twice", text + "\n\nSave anyway?",
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return r == QMessageBox.Yes

    # ------------------------------------------------------------ colours
    def _current_colour_map(self) -> Dict[str, str]:
        """{run path or group name: colour} for what is shown now. Unknown cell
        lines without a chosen colour get a palette colour (and are listed in
        self._unknown, so the window can ask)."""
        self._unknown_custom = {}
        if self.mode() == "runs":
            runs = self.chosen()
            keys = [r.path for r in runs]
            # the run's cell line: from its (edited) name, else from its .nd2 name
            names = [self.plain_name(r.path) if CL.match(self.plain_name(r.path))
                     or self.plain_name(r.path).lower() in self._remembered
                     or r.path in self._line_override
                     else r.nd2 for r in runs]
            lines = [self._colour_line(r.path) for r in runs]
            mine = self._colours
        else:
            gs = self.groups()
            keys = [g for g, _r in gs]
            # the group's cell line: from its name, else from its first dish
            names = [g if CL.match(g) else (runs[0].nd2 if runs else g) for g, runs in gs]
            lines = [self._group_line(g, runs) for g, runs in gs]
            mine = self._group_colours
        rem = dict(self._remembered)
        if self.mode() != "runs":         # a remembered group colour is under the group name
            for k, nm in zip(keys, names):
                if k.lower() in rem:
                    rem[nm.lower()] = rem[k.lower()]
        auto = CL.assign_colours(names, rem, lines)
        out = {}
        for i, (k, c) in enumerate(zip(keys, auto)):
            out[k] = mine.get(k) or c or C.PLOT_PALETTE[i % len(C.PLOT_PALETTE)]
        self._unknown = [k for k, c in zip(keys, auto) if c is None and k not in mine]
        for k, ln in zip(keys, lines):
            if isinstance(ln, str) and ln.strip():
                self._unknown_custom[k] = ln.strip()
        return out

    def _group_line(self, group: str, runs: Sequence[C.Run]):
        """A group's cell line for its colour: the one chosen for all its dishes
        (if they agree), else the one in the group name, else its first dish's."""
        chosen = [self.cell_line_of(r.path) for r in runs]
        if chosen and all(c[2] for c in chosen) and len({c[0] for c in chosen}) == 1:
            return self._colour_line(runs[0].path)
        if CL.match(group):
            return None
        return self._colour_line(runs[0].path) if runs else None

    def _ask_unknown(self) -> None:
        """Ask once per name for the colour of a run / group whose cell line is
        not known (the answer is remembered). A cell line name the user typed:
        asked once for that name (its runs get shades of it)."""
        if not self.ASK_UNKNOWN:
            return
        self._current_colour_map()
        for key in list(self._unknown):
            label = self._unknown_custom.get(key) or (
                key if self.mode() != "runs" else (self.plain_name(key) or key))
            if label.lower() in self._asked:
                continue
            self._asked.add(label.lower())
            what = ("cell line" if key in self._unknown_custom else "cell line not recognised")
            c = QColorDialog.getColor(QColor(C.PLOT_PALETTE[len(self._asked) %
                                                 len(C.PLOT_PALETTE)]),
                                      self, f"Colour for '{label}' ({what})")
            if c.isValid():
                self._remember(label, c.name().upper())
                self._remembered = self._load_remembered()

    def chosen_colours(self) -> List[str]:
        cmap = self._current_colour_map()
        if self.mode() == "runs":
            return [cmap[r.path] for r in self.chosen()]
        return [cmap[g] for g, _r in self.groups()]

    def _paint_rows(self) -> None:
        """The colour swatch of every plotted run; plotted runs in bold, the others
        dimmed (V2.8: what is graphed is what is bold)."""
        cmap = self._current_colour_map()
        from . import theme as TH
        dim = QBrush(QColor(TH.current().muted))      # 1.1: the theme's own dimmed text
        self._busy = True
        try:
            for p in list(self._cells):
                it = self._cells[p][COL_COLOUR]
                on = self._is_on(p) and p in self._runs
                key = p if self.mode() == "runs" else self._group_of(p)
                c = cmap.get(key) if on else None
                it.setBackground(QColor(c) if c else QColor(0, 0, 0, 0))
                it.setText(" " if c else "")
                it.setData(SORT_ROLE, c or "")
                row = self._items.get(p)
                if row is not None:
                    for col in (COL_LABEL, COL_GROUP, COL_CELLS, COL_SAVED, COL_KIND,
                                COL_USER):
                        f = row.font(col)
                        f.setBold(on)
                        row.setFont(col, f)
                        row.setForeground(col, QBrush() if on else dim)
            for fo in self._folders.values():
                kids = [str(fo.child(j).data(0, PATH_ROLE)) for j in range(fo.childCount())]
                fo.setCheckState(COL_USE, Qt.Checked if any(self._is_on(q) for q in kids)
                                 else Qt.Unchecked)
        finally:
            self._busy = False
        self._refresh_groups_panel()

    # ----------------------------------------------------------- choices
    def _recompute(self) -> None:
        runs = self.chosen()
        comps = C.common_comps(runs)
        cur = self.cmb_comp.currentData()
        self.cmb_comp.blockSignals(True)
        self.cmb_comp.clear()
        for c in comps:
            self.cmb_comp.addItem(C.COMP_LABELS.get(c, c), c)
        if cur in comps:
            self.cmb_comp.setCurrentIndex(comps.index(cur))
        self.cmb_comp.blockSignals(False)
        self.sp_base.setMaximum(max([1] + [r.n_timepoints for r in runs]))
        self._ask_unknown()
        opts = XP.options(runs)
        self._busy_rows = True
        try:
            for row in (self.row_y, self.row_x, self.row_y2):
                row.set_options(opts)
        finally:
            self._busy_rows = False
        self._cap_combos()
        self._fill_quantities()
        self._sync_y_row()

    def _fill_quantities(self) -> None:
        runs = self.chosen()
        comp = self.cmb_comp.currentData()
        qs = C.common_quantities(runs, comp) if comp else []
        cur = self.cmb_q.currentText()
        self.cmb_q.blockSignals(True)
        self.cmb_q.clear()
        self.cmb_q.addItems(qs)
        if cur in qs:
            self.cmb_q.setCurrentIndex(qs.index(cur))
        self.cmb_q.blockSignals(False)
        self.refresh()

    # ---------------------------------------------------- V2.7 plot builder
    def _sync_y_row(self) -> None:
        """Show the Y measure held in cmb_comp / cmb_q in the Plot row."""
        comp, q = self.cmb_comp.currentData(), self.cmb_q.currentText()
        if comp and q:
            self._busy_rows = True
            try:
                self.row_y.set_measure(XP.Measure(comp, q))
            finally:
                self._busy_rows = False
        self._spec_changed()

    def _y_changed(self) -> None:
        """The Plot row changed: put its measure into cmb_comp / cmb_q."""
        if getattr(self, "_busy_rows", False):
            return
        m = self.row_y.measure()
        if m is None:
            return
        self.cmb_comp.blockSignals(True)
        i = self.cmb_comp.findData(m.comp)
        if i >= 0:
            self.cmb_comp.setCurrentIndex(i)
        self.cmb_comp.blockSignals(False)
        runs = self.chosen()
        qs = C.common_quantities(runs, m.comp) if runs else []
        self.cmb_q.blockSignals(True)
        self.cmb_q.clear()
        self.cmb_q.addItems(qs)
        self.cmb_q.setCurrentIndex(max(0, self.cmb_q.findText(m.quantity)))
        self.cmb_q.blockSignals(False)
        self._spec_changed()

    def spec(self) -> Optional[XP.Spec]:
        """What the builder says now (None: nothing to plot)."""
        comp, q = self.cmb_comp.currentData(), self.cmb_q.currentText()
        if not comp or not q:
            return None
        x = self.row_x.measure()
        pts = self.cmb_points.currentData() or "trajectory"
        return XP.Spec(y=XP.Measure(comp, q), x=x, y2=self.row_y2.measure(),
                       points=pts, at=int(self.sp_at.value()),
                       win=(int(self.sp_at.value()), int(self.sp_to.value())),
                       x_axis=self.row_x.first_choice() or XP.TIME)

    def set_spec(self, spec: XP.Spec) -> None:
        """Choose this plot (measures the ticked runs do not have are left as they are)."""
        self.row_y.set_measure(spec.y)
        self.row_x.set_measure(spec.x, first=spec.x_axis)
        self.row_y2.set_measure(spec.y2)
        self.cmb_points.setCurrentIndex(max(0, self.cmb_points.findData(spec.points)))
        self.sp_at.setValue(int(spec.win[0] if spec.points == "cells_window" else spec.at))
        self.sp_to.setValue(int(spec.win[1]))
        self._spec_changed()

    def _spec_changed(self) -> None:
        if getattr(self, "_busy_rows", False):
            return
        vs_time = self.row_x.measure() is None
        self.chk_xerr.setEnabled(not vs_time)
        for w in (self.lbl_points, self.wid_points):
            w.setVisible(not vs_time)
        self.sp_to.setVisible(self.cmb_points.currentData() == "cells_window")
        self.sp_at.setPrefix("frames " if self.cmb_points.currentData() == "cells_window"
                             else "frame ")
        self.cmb_graph.setEnabled(vs_time)
        self.cmb_graph.setToolTip("Time course, or a kinetics dot plot (hover each entry). " + (
            "" if vs_time else "Kinetics need X = Time - choose Time under 'vs' to use them."))
        if not vs_time and self.graph() != GRAPH_TIME:
            self.cmb_graph.setCurrentIndex(0)
        sp = self.spec()
        self.lbl_sentence.setText(html.escape(sp.sentence()) if sp else "")
        self.lbl_sentence.setVisible(bool(sp))
        self._save_view_prefs()
        self.refresh()

    def _mode_changed(self) -> None:
        if self.mode() != "runs":            # groups: one analysis per movie (one dish)
            kept = []
            for fo in list(self._folders.values()):
                on = [str(fo.child(j).data(0, PATH_ROLE)) for j in range(fo.childCount())
                      if self._is_on(str(fo.child(j).data(0, PATH_ROLE)))]
                if len(on) > 1:
                    keep = max(on, key=lambda q: self._saved_at.get(q, ""))
                    for q in on:
                        if q != keep:
                            self._use(q).setCheckState(Qt.Unchecked)
                    kept.append(self._twin_text(keep))
            if kept:
                QMessageBox.information(
                    self, "One analysis per movie",
                    "Groups count each dish once, so only the newest analysis of each movie is "
                    "kept ticked: " + "; ".join(kept) + ". Open its folder to tick another "
                    "analysis instead.")
        self._ask_unknown()
        self._save_view_prefs()
        self.refresh()

    def _base_toggled(self, own: bool) -> None:
        self.sp_base.setEnabled(not own)
        self.refresh()

    def _err_changed(self, _i: int) -> None:
        self.style = self.style.copy(error=self.cmb_err.currentData())
        self._save_view_prefs()
        try:                                       # V3.0: the same choice everywhere
            from ..config import load_settings, save_settings
            owner = self.parent()                  # the main / start window, if open
            s = getattr(owner, "settings", None) or load_settings()[0]
            s.graph_style = dict(s.graph_style or {}, error=self.style.error)
            save_settings(s)
            tr = getattr(owner, "traces", None)
            if tr is not None:                     # the main window's graph follows
                tr.set_style(dict(s.graph_style))
        except Exception:                                          # noqa: BLE001
            pass
        self.refresh()

    def set_style(self, style: Optional[dict]) -> None:
        self.style = GS.coerce(style)
        self.cmb_err.setCurrentIndex(max(0, self.cmb_err.findData(self.style.error)))
        self.refresh()

    # ------------------------------------------------------------- series
    def current(self):
        """(lines, colours, compartment, quantity, warning). lines: one
        compare.Series per run ('Each run') or one compare.GroupLine per group."""
        comp, q = self.cmb_comp.currentData(), self.cmb_q.currentText()
        lines, warn = self._lines_for(comp, q)
        return lines, self.chosen_colours(), comp, q, warn

    def _lines_for(self, comp: str, q: str):
        """(lines, warning) of one measure against time - see current()."""
        runs = self.chosen()
        if not runs or not comp or not q:
            return [], ""
        minutes, warn = C.time_units(runs)
        sp = self.spec() if hasattr(self, "row_x") else None
        if sp is not None and sp.x is None and sp.x_axis == XP.TIMEPOINT:
            minutes, warn = False, ""               # V2.8: timepoints from the baseline
        base = None if self.chk_own_base.isChecked() else int(self.sp_base.value())
        try:
            series = {r.path: C.series(r, comp, q, base, minutes) for r in runs}
        except KeyError as e:
            return [], f"Not every ticked run has {e} - untick the runs without it."
        empty = [s.label for s in series.values() if s.n == 0]
        if empty:
            warn = (warn + " " if warn else "") + ("No included cells in " + ", ".join(empty) +
                                                   " for this compartment.")
        if self.mode() == "runs":
            return [series[r.path] for r in runs], warn
        warn = warn.replace(" Each line uses its own interval, so the time points do not "
                            "line up.", "")
        lines = []
        shown = self.group_labels()               # 4.5: a sub-experiment's own name
        for g, rs in self.groups():
            g = shown.get(g, g)
            gl = C.group_line(g, [series[r.path] for r in rs], self.mode())
            lines.append(gl)
            if gl.note:
                warn = (warn + " " if warn else "") + f"{g}: {gl.note}"
        single = [g.label for g in lines if g.n_dishes == 1]
        if single and self.mode() == "dishes":
            warn = (warn + " " if warn else "") + (
                "Only one dish in " + ", ".join(single) + ": its line is that dish's mean and "
                "has no error bar (an SEM across dishes needs at least 2 dishes).")
        return lines, warn

    def pair_lines(self):
        """V2.7: (lines, colours, spec, warning) when X is a measure, else None."""
        sp = self.spec()
        if sp is None or sp.x is None:
            return None
        return self._pairs_for(sp)

    def _pairs_for(self, sp):
        runs = self.chosen()
        if not runs:
            return [], [], sp, ""
        minutes, warn = C.time_units(runs)
        base = None if self.chk_own_base.isChecked() else int(self.sp_base.value())
        shown = self.group_labels()               # 4.5: a sub-experiment's own name
        groups = [(r.label, [r]) for r in runs] if self.mode() == "runs" else \
            [(shown.get(g, g), list(rs)) for g, rs in self.groups()]
        try:
            lines, w2 = XP.pair_lines(sp, groups, self.mode(), base, minutes)
        except KeyError as e:
            return [], [], sp, f"Not every ticked run has {e}."
        warn = " ".join(t for t in (warn, w2) if t)
        return lines, self.chosen_colours()[:len(lines)], sp, warn

    def title_text(self, comp: str, q: str) -> str:
        t = self.ed_title.text().strip()
        return t or f"{q} - {C.COMP_LABELS.get(comp, comp)}"

    def _clear_right(self) -> None:
        vb2 = getattr(self, "_vb2", None)
        if vb2 is not None:
            vb2.clear()
        self.plot.hideAxis("right")

    def _right_axis(self):
        """The right Y axis' own view (made once, follows the main view's X)."""
        if getattr(self, "_vb2", None) is None:
            self._vb2 = pg.ViewBox()
            self.plot.scene().addItem(self._vb2)
            self.plot.getAxis("right").linkToView(self._vb2)
            self._vb2.setXLink(self.plot.getViewBox())
            main = self.plot.getViewBox()
            main.sigResized.connect(lambda *_a: self._vb2.setGeometry(main.sceneBoundingRect()))
            self._vb2.setGeometry(main.sceneBoundingRect())
        self.plot.showAxis("right")
        return self._vb2

    # ------------------------------------------------ drawing one line (V2.8)
    def _draw_line(self, name: str, x, m, lo, hi, colour: str, sym: str, *,
                   xlo=None, xhi=None, cells=None, joined: bool = True, vb=None,
                   dashed: bool = False, small: bool = False, x_name: str = "x",
                   y_name: str = "y") -> None:
        """One line: its mean (symbols, joined), the error bars the toggles ask
        for (Y: lo / hi, X: xlo / xhi), each cell / dish behind it (cells: list
        of (x, y) arrays, when 'Each cell' is ticked), in its legend entry - a
        click on the entry hides the line with its bars and cells - and in the
        hover readout."""
        st = self.style
        qc = QColor(colour)
        add = (vb.addItem if vb is not None else self.plot.addItem)
        x, m = np.asarray(x, float), np.asarray(m, float)
        ok = np.isfinite(x) & np.isfinite(m)
        linked = []
        if cells and self.chk_cells.isChecked():
            faint = QColor(qc)
            faint.setAlphaF(0.25)
            for cx, cy in cells:
                it = pg.PlotDataItem(np.asarray(cx, float), np.asarray(cy, float),
                                     pen=pg.mkPen(faint, width=1) if joined else None,
                                     symbol=None if joined else "o", symbolSize=4,
                                     symbolBrush=faint, symbolPen=None, connect="finite")
                add(it)
                linked.append(it)
        pen = pg.mkPen(qc, width=max(st.mean_width, 0.5) * PX)
        if self.chk_yerr.isChecked() and lo is not None and st.error != "none":
            lo, hi = np.asarray(lo, float), np.asarray(hi, float)
            okb = ok & np.isfinite(lo) & np.isfinite(hi)
            if okb.any():
                if st.error_style == "band" and joined and xlo is None:
                    fill = QColor(qc)
                    fill.setAlphaF(GS.BAND_ALPHA)
                    a = pg.PlotDataItem(x, lo, pen=pg.mkPen(None), connect="finite")
                    b = pg.PlotDataItem(x, hi, pen=pg.mkPen(None), connect="finite")
                    band = pg.FillBetweenItem(a, b, brush=pg.mkBrush(fill))
                    for it in (a, b, band):
                        add(it)
                        linked.append(it)
                else:
                    it = pg.ErrorBarItem(x=x[okb], y=m[okb], top=(hi - m)[okb],
                                         bottom=(m - lo)[okb], pen=pen)
                    add(it)
                    linked.append(it)
        if self.chk_xerr.isChecked() and xlo is not None and st.error != "none":
            xlo, xhi = np.asarray(xlo, float), np.asarray(xhi, float)
            okb = ok & np.isfinite(xlo) & np.isfinite(xhi)
            if okb.any():
                it = pg.ErrorBarItem(x=x[okb], y=m[okb], left=(x - xlo)[okb],
                                     right=(xhi - x)[okb], pen=pen)
                add(it)
                linked.append(it)
        open_ = sym.startswith("open_")
        main = pg.PlotDataItem(
            x[ok] if not joined else x, m[ok] if not joined else m,
            pen=(pg.mkPen(qc, width=max(st.mean_width, 0.5) * PX,
                          style=Qt.DashLine if dashed else Qt.SolidLine)
                 if joined and (st.mean_width > 0 or dashed) else None),
            symbol=None if dashed else (PG_SYM.get(sym, "o") or "o"),
            symbolSize=st.symbol_size * PX * (1.1 if small else 1.4),
            symbolBrush=None if open_ else qc,
            symbolPen=pg.mkPen(qc) if open_ else (pg.mkPen(C.edge_colour(colour))   # 1.1: pale
                                                  if C.edge_colour(colour) else None),
            connect="finite", name=html.escape(name))
        add(main)
        if vb is not None:
            self.legend.addItem(main, html.escape(name))
        for it in linked:
            main.visibleChanged.connect(lambda it=it, mm=main: it.setVisible(mm.isVisible()))
        if vb is None:
            err = st.error if st.error != "none" else ""
            self._hover_pts.append((name, x, m, lo, hi, xlo, xhi, err, x_name, y_name, main))

    def _hover(self, pos) -> None:
        """The values of the point under the mouse (main Y axis), in the line
        under the graph."""
        vb = self.plot.getViewBox()
        if not self._hover_pts or not vb.sceneBoundingRect().contains(pos):
            return
        pt = vb.mapSceneToView(pos)
        dx, dy = vb.viewPixelSize()
        best = None
        for name, x, m, lo, hi, xlo, xhi, err, xn, yn, item in self._hover_pts:
            if not item.isVisible() or not len(x):
                continue
            with np.errstate(invalid="ignore"):
                d = ((x - pt.x()) / max(dx, 1e-12)) ** 2 + ((m - pt.y()) / max(dy, 1e-12)) ** 2
            if not np.isfinite(d).any():
                continue
            i = int(np.nanargmin(d))
            if best is None or d[i] < best[0]:
                best = (float(d[i]), name, x, m, lo, hi, xlo, xhi, err, xn, yn, i)
        if best is None or best[0] > 14 ** 2:
            self.lbl_hover.setText("Hover a point to read its values.")
            return
        _d, name, x, m, lo, hi, xlo, xhi, err, xn, yn, i = best

        def pm(v, a, b):
            if a is None or not err or not (np.isfinite(a[i]) and np.isfinite(b[i])):
                return f"{v:.4g}"
            return f"{v:.4g} ± {(b[i] - a[i]) / 2:.3g} ({err})"
        self.lbl_hover.setText(f"{name}:  {xn} = {pm(x[i], xlo, xhi)};  {yn} = {pm(m[i], lo, hi)}")

    def _reset_zoom(self) -> None:
        self.plot.getViewBox().enableAutoRange()
        vb2 = getattr(self, "_vb2", None)
        if vb2 is not None:
            vb2.enableAutoRange()

    # ------------------------------------------------------------ Y vs X
    def _draw_pairs(self, lines, colours, sp, warn, right=None) -> None:
        """Y against another measure (xyplot.PairLine); right: (lines, spec) of a
        second Y measure against the same X on the right axis (V2.8)."""
        st = self.style
        self.lbl_warn.setText(warn)
        self.lbl_warn.setVisible(bool(warn))
        self.btn_save.setEnabled(bool(lines))
        self.lbl_info.setText("Plotted: " + "; ".join(
            f"{p.label} ({p.n_dishes} run{'s' if p.n_dishes != 1 else ''}, {p.n_cells} cells"
            f"{' in both compartments' if p.points != 'trajectory' or True else ''})"
            for p in lines) if lines else "")
        css = {"font-size": f"{st.font_pt:g}pt", "font-family": "Arial", "color": "#000000"}
        self.plot.getAxis("bottom").setTicks(None)
        self.plot.setLabel("bottom", html.escape(st.x_title.strip() or sp.x.short()), **css)
        self.plot.setLabel("left", html.escape(st.y_title.strip() or sp.y.short()), **css)
        self.plot.setTitle(html.escape(self.ed_title.text().strip() or
                                       f"{sp.y.short()} vs {sp.x.short()}"),
                           size=f"{st.font_pt:g}pt")
        if not lines:
            return
        from ..prismfile import series_symbols
        syms = series_symbols(st.to_dict(), len(lines))
        for p, col, sym in zip(lines, colours, syms):
            xm, xl, xh, ym, yl, yh = XP.point_stats(p, st.error)
            traj = p.points == "trajectory"
            cells = None
            if traj and p.x.shape[1] == p.y.shape[1]:
                cells = [(p.x[:, j], p.y[:, j]) for j in range(p.y.shape[1])]
            self._draw_line(XP.legend_label(p), xm, ym, yl if traj else None,
                            yh if traj else None, col, sym, xlo=xl if traj else None,
                            xhi=xh if traj else None, cells=cells, joined=traj,
                            small=False, x_name=sp.x.quantity, y_name=sp.y.quantity)
            qc = QColor(col)
            ok = np.isfinite(xm) & np.isfinite(ym)
            if traj and ok.any():            # V2.8: where the trajectory starts and ends
                i0 = int(np.argmin(np.abs(np.where(np.isfinite(p.t), p.t, np.inf))))
                i0 = i0 if ok[i0] else int(np.nonzero(ok)[0][0])
                i1 = int(np.nonzero(ok)[0][-1])
                start = pg.ScatterPlotItem([xm[i0]], [ym[i0]], symbol="o",
                                           size=self.style.symbol_size * PX * 3.2,
                                           brush=pg.mkBrush(None), pen=pg.mkPen(qc, width=2))
                end = pg.ScatterPlotItem([xm[i1]], [ym[i1]], symbol="t1",
                                         size=self.style.symbol_size * PX * 3.2,
                                         brush=pg.mkBrush(qc), pen=pg.mkPen("#000000"))
                for it in (start, end):
                    self.plot.addItem(it)
                main = self._hover_pts[-1][-1]
                for it in (start, end):
                    main.visibleChanged.connect(lambda it=it, mm=main: it.setVisible(mm.isVisible()))
            if not traj and ok.any():        # V2.8: the group's mean ± error as a cross
                ex = GS.stats(xm[ok][:, None].T, self.style.error)
                ey = GS.stats(ym[ok][:, None].T, self.style.error)
                mx, mxl, mxh = ex[0][0], ex[1][0], ex[2][0]
                my, myl, myh = ey[0][0], ey[1][0], ey[2][0]
                pen = pg.mkPen(qc, width=2.5)
                cross = pg.ErrorBarItem(x=np.array([mx]), y=np.array([my]),
                                        left=np.array([mx - mxl if np.isfinite(mxl) else 0]),
                                        right=np.array([mxh - mx if np.isfinite(mxh) else 0]),
                                        top=np.array([myh - my if np.isfinite(myh) else 0]),
                                        bottom=np.array([my - myl if np.isfinite(myl) else 0]),
                                        pen=pen, beam=0)
                centre = pg.ScatterPlotItem([mx], [my], symbol="+",
                                            size=self.style.symbol_size * PX * 4, pen=pen)
                main = self._hover_pts[-1][-1]
                for it in (cross, centre):
                    self.plot.addItem(it)
                    main.visibleChanged.connect(lambda it=it, mm=main: it.setVisible(mm.isVisible()))
        if lines and lines[0].points == "trajectory":
            self.lbl_hover.setText("○ = start (baseline)   ▲ = last timepoint.   Hover a point to "
                                   "read its values; click a legend entry to hide that line.")
        elif lines:
            self.lbl_hover.setText("Each dot = one cell (one dish for 'mean of dish means'); the "
                                   "cross = the mean ± " + (self.style.error if self.style.error
                                                            != "none" else "-") +
                                   " of the dots. Hover a dot to read its values.")
        if right:
            lines2, sp2 = right
            vb2 = self._right_axis()
            self.plot.setLabel("right", html.escape(sp2.y.short()), **css)
            for p, col in zip(lines2, colours):
                xm, xl, xh, ym, yl, yh = XP.point_stats(p, st.error)
                self._draw_line(f"{XP.legend_label(p)} - {sp2.y.quantity} (right)", xm, ym, None,
                                None, col, "none", joined=p.points == "trajectory", vb=vb2,
                                dashed=True)
            vb2.enableAutoRange()
        self.plot.getViewBox().enableAutoRange()

    def refresh(self) -> None:
        tab = self.tabs.currentIndex() if getattr(self, "tabs", None) is not None else 1
        if tab in (0, 2):                 # (4.4: on the Starred page no graph is shown -
            if tab == 0:                  # the graph pages are drawn when they are opened)
                self._update_builder()
            if self._light:
                # 4.2: runs arriving while the graph panel is shown - the averages page
                # is drawn when it is opened (not after every run)
                self._paint_rows()
                self._avg_dirty = True
                return
        self._avg_dirty = False
        self.plot.clear()
        self.legend.clear()
        self._clear_right()
        self._hover_pts = []
        self._paint_rows()
        sp = self.spec() if hasattr(self, "row_y2") else None
        probs = sp.problems() if sp is not None else []
        if hasattr(self, "lbl_problem"):
            self.lbl_problem.setText(" ".join(probs))
            self.lbl_problem.setVisible(bool(probs))
            self._fit_settings()
        pl = self.pair_lines() if hasattr(self, "row_x") else None
        if pl is not None:
            dup = self.duplicate_warning()
            self.lbl_dup.setText(("⚠ " + dup) if dup else "")
            self.lbl_dup.setVisible(bool(dup))
            right = None
            if sp is not None and sp.y2 is not None and pl[0]:
                sp2 = XP.Spec(sp.y2, sp.x, None, sp.points, sp.at, sp.win, sp.x_axis)
                r2 = self._pairs_for(sp2)
                right = (r2[0], sp2) if r2 and r2[0] else None
            self._draw_pairs(*pl, right=right)
            return
        lines, colours, comp, q, warn = self.current()
        self.lbl_warn.setText(warn)
        self.lbl_warn.setVisible(bool(warn))
        dup = self.duplicate_warning()
        self.lbl_dup.setText(("⚠ " + dup) if dup else "")
        self.lbl_dup.setVisible(bool(dup))
        self.btn_save.setEnabled(bool(lines))
        self.lbl_info.setText(self._info_text(lines))
        if not lines:
            self.plot.setTitle(html.escape("Tick the runs to compare" if not self.chosen() else
                                           "These runs have no compartment / quantity in "
                                           "common" if not q else ""))
            runs = self.chosen()
            if runs and not q:                # V2.8: say which runs have what
                by: Dict[str, List[str]] = {}
                for r in runs:
                    key = (", ".join(C.COMP_LABELS.get(c, c) for c in r.comps()) or "nothing") + \
                        " with " + "/".join(sorted(r.channels))
                    by.setdefault(key, []).append(r.label)
                self.lbl_warn.setText(
                    "Nothing can be plotted for all the ticked runs together - they were "
                    "measured in different compartments or channels: " + "; ".join(
                        f"{k}: {', '.join(v[:4])}{' …' if len(v) > 4 else ''}"
                        for k, v in by.items()) + ". Tick runs measured the same way.")
                self.lbl_warn.setVisible(True)
            return
        if self.graph() != GRAPH_TIME:
            self._draw_kinetics(lines, colours, comp, q)
            return
        self.plot.getAxis("bottom").setTicks(None)
        from ..prismfile import series_symbols
        st = self.style
        syms = series_symbols(st.to_dict(), len(lines))
        css = {"font-size": f"{st.font_pt:g}pt", "font-family": "Arial", "color": "#000000"}
        xt, yt = GS.axis_titles(st, lines[0].x_label, q)
        self.plot.setLabel("bottom", html.escape(xt), **css)
        self.plot.setLabel("left", html.escape(yt), **css)
        self.plot.setTitle(html.escape(self.title_text(comp, q)), size=f"{st.font_pt:g}pt")
        for s, col, sym in zip(lines, colours, syms):
            m, lo, hi, _n = GS.stats(s.y, st.error)
            reps = s.y if not isinstance(s, C.GroupLine) or s.kind == "pooled" else s.dish_mean
            cells = [(s.x, reps[:, j]) for j in range(reps.shape[1])]
            self._draw_line(C.legend_label(s), s.x, m, lo, hi, col, sym, cells=cells,
                            x_name="time" if "min" in s.x_label else "timepoint", y_name=q)
        # the baseline: a dashed line at time 0 (every run is aligned on its baseline)
        self._baseline_line = pg.InfiniteLine(
            pos=0.0, angle=90, movable=False,
            pen=pg.mkPen(QColor(GS.BASELINE_COLOUR), width=1.2 * PX, style=Qt.DashLine))
        self._baseline_line.setZValue(-5)
        self.plot.addItem(self._baseline_line, ignoreBounds=True)
        if sp is not None and sp.y2 is not None:            # the right Y axis
            lines2, w2 = self._lines_for(sp.y2.comp, sp.y2.quantity)
            if w2 and w2 != warn:
                self.lbl_warn.setText((warn + " " if warn else "") + "Right axis: " + w2)
                self.lbl_warn.setVisible(True)
            vb2 = self._right_axis()
            self.plot.setLabel("right", html.escape(sp.y2.short()), **css)
            for s, col in zip(lines2, colours):
                m, _lo, _hi, _n = GS.stats(s.y, st.error)
                self._draw_line(f"{C.legend_label(s)} - {sp.y2.quantity} (right)", s.x, m, None,
                                None, col, "none", vb=vb2, dashed=True)
            vb2.enableAutoRange()
        vb = self.plot.getViewBox()
        vb.enableAutoRange()
        if st.x_min is not None or st.x_max is not None or st.y_min is not None \
                or st.y_max is not None:
            (x0, x1), (y0, y1) = vb.viewRange()
            vb.setRange(xRange=(st.x_min if st.x_min is not None else x0,
                                st.x_max if st.x_max is not None else x1),
                        yRange=(st.y_min if st.y_min is not None else y0,
                                st.y_max if st.y_max is not None else y1), padding=0)

    # ------------------------------------------------------ 4.0 graph builder
    def show_page(self, page: str) -> None:
        """'graphs' (the builder), 'average' (the averages and kinetics page) or
        'starred' (4.4: the starred graphs)."""
        self.tabs.setCurrentIndex({"average": 1, "starred": 2}.get(page, 0))

    def page(self) -> str:
        """The graph page shown: 'graphs' or 'average' (on the Starred page: the graph
        page shown before it - the one a new star would be made from)."""
        i = self.tabs.currentIndex()
        if i == 2:
            return self._graph_page
        return "average" if i == 1 else "graphs"

    def on_starred_page(self) -> bool:
        return self.tabs.currentIndex() == 2

    def _page_changed(self, i: int) -> None:
        was = getattr(self, "_tab_was", None)
        self._tab_was = i
        last = getattr(self, "_last_page", None)
        if last and self.isVisible() and was != 2:   # 4.2: the page left keeps its left width
            sp = self._table_prefs.get("splits42")
            sp = dict(sp) if isinstance(sp, dict) else {}
            sp[last] = list(self.hsplit.sizes())
            self._table_prefs["splits42"] = sp
        self.btn_star.setEnabled(i != 2)
        if i == 2:                              # 4.4: the starred graphs - the list of
            self._settings_scroll.setVisible(False)   # movies stays, nothing is redrawn
            self._fit_settings()
            self._apply_split("graphs")         # (the cards get the room the graph has)
            self.gallery.reload()
            self._star_count()
            return
        self._last_page = self._graph_page = "average" if i == 1 else "graphs"
        self._settings_scroll.setVisible(i == 1)
        self._fit_settings()
        self._apply_split(self.page())        # 4.2: each page its own left width
        if i == 0:
            self._update_builder()
        else:
            self.refresh()
        if not self._restoring:
            self._update_prefs(page=self.page())

    def builder_runs(self) -> list:
        """The ticked runs as graphbuilder.RunData (cached by path; names, conditions
        (cell line) and groups as the list shows them now). 4.2: for 'One line per':
        name = the movie, group = its experiment (a movie in none: itself, as on the
        averages page), condition = its cell line ('' = not known). Made in the
        background job when the run loads. 4.5: group = its TOP experiment; subgroup
        = the name of its line for 'One line per: sub-experiment' (sub_labels);
        subkey = the sub-experiment it is in, as stored ('' = none)."""
        from .. import graphbuilder as GB
        out = []
        shown = self.sub_labels([r.path for r in self.chosen()])
        for r in self.chosen():
            rd = self._rd.get(r.path)
            if rd is None or rd.meas is not r.meas:
                rd = getattr(r, "_rd42", None)
                if rd is None or rd.meas is not r.meas:
                    rd = GB.RunData.from_run(r)
                    rd.meas = r.meas
                self._rd[r.path] = rd
            rd.name = self._labels.get(r.path) or r.label
            line = self.cell_line_of(r.path)[0]
            rd.condition = "" if line == UNKNOWN else line
            g = self._groups.get(r.path, "").strip()
            rd.group = top_of(g) or rd.name
            rd.subgroup = shown.get(g or rd.name, g or rd.name)
            rd.subkey = g if is_sub(g) else ""
            out.append(rd)
        return out

    def _builder_colours(self, rds) -> Dict[str, str]:
        """Colours for 'colour by run / condition / group': the list's run colours,
        the cell line's colour family, the group's colour."""
        cols: Dict[str, str] = {}
        try:
            cmap = self._current_colour_map() if self.mode() == "runs" else {}
        except Exception:                                      # noqa: BLE001
            cmap = {}
        for rd in rds:
            if rd.path in cmap:
                cols.setdefault(rd.name, cmap[rd.path])
            if rd.condition and rd.condition not in cols:
                cl = CL.by_name(rd.condition)
                if cl is not None:
                    cols[rd.condition] = CL.shades(cl.family, 1)[0]
            if rd.group in self._group_colours:
                cols.setdefault(rd.group, self._group_colours[rd.group])
            if rd.subkey in self._group_colours:      # 4.5: a sub-experiment's line
                cols.setdefault(rd.subgroup, self._group_colours[rd.subkey])
        return cols

    def _update_builder(self) -> None:
        if getattr(self, "builder", None) is None:
            return
        rds = self.builder_runs()
        self.builder.set_run_colours(self._builder_colours(rds))
        if hasattr(self.builder, "set_loading"):          # 4.2 graph panel
            self.builder.set_loading(self._loading_count())
        self.builder.set_runs(rds)

    def _builder_cell(self, key: str, k: int) -> None:
        """A cell clicked in the builder: select its run in the list."""
        it = self._items.get(key)
        if it is not None:
            self.tree.setCurrentItem(it)
            self.tree.scrollToItem(it)
        self.builder.lbl_read.setText(f"Cell {k + 1} of {self._labels.get(key) or Path(key).stem}"
                                      " - its run is selected in the list (double-click it there "
                                      "to open it).")

    def _restore_builder(self) -> None:
        from .. import graphbuilder as GB
        prefs = self._prefs()
        try:                                       # 4.2: an odd remembered graph: the default
            sp = GB.GraphSpec.from_dict(prefs.get("builder_spec"))
            if sp is not None:
                self.builder.set_spec(sp, record=False)
        except Exception:                                          # noqa: BLE001
            pass
        self.builder.spec_changed.connect(
            lambda s: self._update_prefs(builder_spec=s.to_dict()) if not self._restoring else None)
        self._restoring = True
        try:
            self.tabs.setCurrentIndex(1 if prefs.get("page") == "average" else 0)
        finally:
            self._restoring = False
        self._settings_scroll.setVisible(self.tabs.currentIndex() == 1)
        if self.tabs.currentIndex() == 0:
            self._update_builder()

    def kinetics_items(self, lines=None):
        from .. import kinetics as K
        if lines is None:
            lines = self.current()[0]
        return K.items_for(lines, self.chk_window.isChecked())

    def _draw_kinetics(self, lines, colours, comp, q) -> None:
        """Dot plot of one kinetics parameter: each dish a dot, the mean as a bar
        with the chosen error across the dishes (kinetics.draw, live)."""
        from .. import kinetics as K
        key = self.graph()
        st = self.style
        items = K.items_for(lines, self.chk_window.isChecked())
        css = {"font-size": f"{st.font_pt:g}pt", "font-family": "Arial", "color": "#000000"}
        self.plot.setLabel("bottom", "Group" if self.mode() != "runs" else "Run", **css)
        self.plot.setLabel("left", html.escape(K.axis_title(key, lines[0].x_label, q)), **css)
        self.plot.setTitle(html.escape(f"{K.PARAM_NAMES[key]} - {self.title_text(comp, q)}"),
                           size=f"{st.font_pt:g}pt")
        ticks = []
        for i, (it, col) in enumerate(zip(items, colours)):
            pos = i + 1
            v = it.values(key)
            fin = np.isfinite(v)
            qc = QColor(col)
            sm = K.summary(it, key)
            ticks.append((pos, f"{it.label} (n = {int(sm.n[0])})"))
            if fin.any():
                self.plot.plot((pos + K._offsets(len(v)))[fin], v[fin], pen=None, symbol="o",
                               symbolSize=max(6.0, st.symbol_size * PX * 1.6), symbolBrush=qc,
                               symbolPen=(pg.mkPen(C.edge_colour(col)) if C.edge_colour(col)
                                          else None), name=html.escape(it.label))
            m = sm.mean[0]
            if np.isfinite(m):
                self.plot.plot([pos - 0.28, pos + 0.28], [m, m],
                               pen=pg.mkPen(qc, width=max(1.0, st.mean_width * 2) * PX))
                err = {"SEM": sm.sem, "SD": sm.sd, "95% CI": sm.ci95}.get(st.error)
                if err is not None and np.isfinite(err[0]):
                    self.plot.addItem(pg.ErrorBarItem(
                        x=np.array([pos]), y=np.array([m]), height=np.array([2 * err[0]]),
                        beam=0.15, pen=pg.mkPen(qc, width=max(1.0, st.mean_width * 1.5) * PX)))
        self.plot.getAxis("bottom").setTicks([ticks])
        vb = self.plot.getViewBox()
        vb.enableAutoRange()
        vb.setXRange(0.4, len(items) + 0.6, padding=0)
        self.lbl_info.setText(self._kin_text(items, key, lines[0].x_label, q))

    def _kin_text(self, items, key: str, x_label: str, q: str) -> str:
        from .. import kinetics as K
        u = K.units(key, x_label, q)
        parts, flags = [], []
        for it in items:
            sm = K.summary(it, key)
            m, n = sm.mean[0], int(sm.n[0])
            e = {"SEM": sm.sem, "SD": sm.sd, "95% CI": sm.ci95}.get(self.style.error)
            txt = f"{it.label}: " + (f"{m:.4g}" if np.isfinite(m) else "-")
            if e is not None and np.isfinite(e[0]):
                txt += f" ± {e[0]:.3g} {GS.error_label(self.style.error)}"
            txt += f" {u}" + (f" (n = {n} dishes)" if it.mean_kin is not None else "")
            parts.append(txt)
            for nm, k in zip(it.names, it.kin):
                if k.flags:
                    flags.append(f"{nm}: {'; '.join(k.flags)}")
        out = (f"{K.PARAM_NAMES[key]}: " + "; ".join(parts) + ". " +
               K.window_text(items, x_label, self.chk_window.isChecked()))
        if flags:
            out += " Check: " + " | ".join(flags) + "."
        return out

    def _info_text(self, lines) -> str:
        if not lines or not isinstance(lines[0], C.GroupLine):
            return ""
        parts = []
        for g in lines:
            parts.append(f"{g.label}: {g.n_dishes} dish{'es' if g.n_dishes != 1 else ''} "
                         f"({', '.join(str(s.n) for s in g.dishes)} cells), "
                         f"{len(g.x)} common times")
        return "; ".join(parts) + "."

    # --------------------------------------------------------------- save
    def _default_folder(self) -> str:
        if self.view is not None:        # 4.4: the Admin's OWN folder, never the person's
            from .. import labadmin
            return str(labadmin.view_save_folder(self.view.name))
        if self.out_dir:
            return str(Path(self.out_dir) / "Comparisons")
        runs = self.chosen()
        return str(Path(runs[0].path).parent / "Comparisons") if runs else str(Path.home())

    def _ask_save_path(self, folder: str, name: str) -> str:
        from ..safety import folder_problem
        if folder_problem(folder) is not None:     # 1.0.3: e.g. a read-only drive
            from .. import users
            folder = str(users.results_home() / "Comparisons")
            if folder_problem(folder) is not None:
                folder = str(Path.home())
        path, _f = QFileDialog.getSaveFileName(
            self, "Save (the name is used for every file)",
            str(Path(folder) / f"{name}.prism"), "Prism project (*.prism)",
            options=QFileDialog.DontConfirmOverwrite)
        return path

    def default_name(self, lines, q: str) -> str:
        head = "Average_" if lines and isinstance(lines[0], C.GroupLine) else "Compare_"
        sp = self.spec() if hasattr(self, "row_x") else None
        if sp is not None and sp.x is not None:
            q = f"{q} vs {sp.x.quantity}"
        name = head + "_".join(s.label[:20] for s in lines[:3]) + "_" + \
            q.replace("/", "-").replace(" ", "_")
        return "".join(ch if ch.isalnum() or ch in "-_. ()" else "-" for ch in name)

    def _saved_files(self) -> None:
        from .outlogdlg import OutputsDialog
        OutputsDialog(self).exec()

    def _save_clicked(self) -> None:
        lines, _c, comp, q, _w = self.current()
        if not lines:
            return
        dup = self.duplicate_warning()
        if dup and not self._confirm_duplicates(dup):
            return
        if self._save_opts.exec() != QDialog.Accepted:       # file types, kinetics graphs
            return
        path = self._ask_save_path(self._default_folder(), self.default_name(lines, q))
        if not path:
            return
        p = Path(path)
        stem = p.stem if p.suffix.lower() in (".prism", ".png", ".svg", ".csv", ".xlsx",
                                              ".pdf", ".jpg", ".tif") else p.name
        # 4.4: written by a background job - the window stays usable; a line at the
        # bottom says 'Saved: ...' (no box to click away)
        self.save_in_background(str(p.parent), stem)

    # ------------------------------------------------- V2.7 saved plot settings
    def plot_settings(self) -> dict:
        sp = self.spec()
        return dict(spec=sp.to_dict() if sp else None, mode=self.shown_mode(),
                    error=self.style.error, own_base=self.chk_own_base.isChecked(),
                    base=int(self.sp_base.value()), title=self.ed_title.text(),
                    formats=[k for k, cb in self.chk_fmt.items() if cb.isChecked()],
                    kinetics=[k for k, cb in self.chk_kin.items() if cb.isChecked()],
                    same_window=self.chk_window.isChecked(), graph=self.graph())

    def apply_plot_settings(self, p: dict) -> str:
        """Show the ticked runs the way p says. Returns a plain note ('' = all
        applied) - e.g. a measure the ticked runs do not have."""
        if not isinstance(p, dict):
            return "This file has no plot settings."
        self.set_mode(str(p.get("mode") or "runs"))
        if p.get("error") in GS.ERRORS:
            self.cmb_err.setCurrentIndex(max(0, self.cmb_err.findData(p["error"])))
        self.chk_own_base.setChecked(bool(p.get("own_base", True)))
        self.sp_base.setValue(int(p.get("base") or 1))
        self.ed_title.setText(str(p.get("title") or ""))
        for k, cb in self.chk_fmt.items():
            if isinstance(p.get("formats"), list):
                cb.setChecked(k in p["formats"])
        for k, cb in self.chk_kin.items():
            if isinstance(p.get("kinetics"), list):
                cb.setChecked(k in p["kinetics"])
        self.chk_window.setChecked(bool(p.get("same_window", True)))
        sp = XP.Spec.from_dict(p.get("spec"))
        note = ""
        if sp is not None:
            self.set_spec(sp)
            got = self.spec()
            miss = [m.text() for m, g in ((sp.y, got.y if got else None),
                                          (sp.x, got.x if got else None),
                                          (sp.y2, got.y2 if got else None))
                    if m is not None and m != g]
            if miss:
                note = ("The ticked runs do not all have: " + "; ".join(miss) +
                        ". The closest available measure is shown instead.")
        i = self.cmb_graph.findData(p.get("graph") or GRAPH_TIME)
        if i >= 0 and self.cmb_graph.isEnabled():
            self.cmb_graph.setCurrentIndex(i)
        self.refresh()
        return note

    def _save_plot_settings(self) -> None:
        from .. import presets as PR
        name, ok = QInputDialog.getText(self, "Save plot settings", "Name of these settings:",
                                        text=(self.spec().sentence()[5:60] if self.spec()
                                              else "my plot"))
        if not ok or not name.strip():
            return
        try:
            path = PR.save(PR.folder() / f"{PR.safe_name(name)}.json", name.strip(),
                           plot=self.plot_settings())
        except OSError as e:
            QMessageBox.warning(self, "Save plot settings", error_text(e))
            return
        QMessageBox.information(self, "Save plot settings", f"Saved:\n{plain_path(path)}")

    def _pick_settings(self, many: bool = False) -> List[str]:
        from .. import presets as PR
        start = str(PR.folder())
        if many:
            paths, _f = QFileDialog.getOpenFileNames(self, "Saved settings", start,
                                                     "PeterPiper settings (*.json)")
            return list(paths)
        path, _f = QFileDialog.getOpenFileName(self, "Saved settings", start,
                                               "PeterPiper settings (*.json)")
        return [path] if path else []

    def _load_plot_settings(self) -> None:
        from .. import presets as PR
        for path in self._pick_settings():
            try:
                note = self.apply_plot_settings(PR.read(path).get("plot"))
            except ValueError as e:
                QMessageBox.warning(self, "Load plot settings", error_text(e))
                return
            if note:
                QMessageBox.information(self, "Load plot settings", note)

    def batch_save(self, settings_paths: Sequence[str], folder: str) -> List[Tuple[str, str]]:
        """Each saved plot setting, plotted for the ticked runs and saved into
        folder as '<settings name>.<ext>'. Returns [(settings name, note or
        'saved n files')]."""
        from .. import presets as PR
        keep = self.plot_settings()
        out = []
        try:
            for path in settings_paths:
                try:
                    blob = PR.read(path)
                    note = self.apply_plot_settings(blob.get("plot"))
                    files = self.save_to(folder, PR.safe_name(blob.get("name") or Path(path).stem),
                                         quiet=True)
                    out.append((str(blob.get("name")), (note + " " if note else "") +
                                f"saved {len(files)} file(s)"))
                except ValueError as e:
                    out.append((Path(path).stem, error_text(e)))
        finally:
            self.apply_plot_settings(keep)
        return out

    def _batch_save(self) -> None:
        if not self.chosen():
            QMessageBox.information(self, "Batch save", "Tick the runs first.")
            return
        paths = self._pick_settings(many=True)
        if not paths:
            return
        folder = QFileDialog.getExistingDirectory(self, "Save into this folder",
                                                  self._default_folder())
        if not folder:
            return
        self.batch_save_in_background(paths, folder)

    def batch_save_in_background(self, settings_paths: Sequence[str], folder: str):
        """4.4: batch_save, but the files are written by ONE background job: each
        saved plot setting is shown for a moment (to take what its files need), then
        the view is put back and the window is free while the files are written.
        Returns the task (None: nothing to save)."""
        from .. import presets as PR
        keep = self.plot_settings()
        jobs, out = [], []
        try:
            for path in settings_paths:
                try:
                    blob = PR.read(path)
                    note = self.apply_plot_settings(blob.get("plot"))
                    name = PR.safe_name(blob.get("name") or Path(path).stem)
                    formats = [k for k, cb in self.chk_fmt.items() if cb.isChecked()]
                    job = self._save_job(folder, name, formats) if formats else None
                    if job is None:
                        out.append((str(blob.get("name")), (note + " " if note else "") +
                                    "saved 0 file(s)"))
                    else:
                        jobs.append((str(blob.get("name")), name, note, job))
                except (OSError, ValueError) as e:
                    out.append((Path(path).stem, error_text(e)))
        finally:
            self.apply_plot_settings(keep)
        if not jobs:
            self.say("Batch save: " + html.escape("; ".join(f"{n}: {t}" for n, t in out)
                                                  or "nothing to save"), "warn")
            return None

        def work(progress) -> list:
            from .. import outlog
            done, n = [], len(jobs)
            for i, (shown, name, note, (write, sentence)) in enumerate(jobs):
                try:
                    files = write(lambda f=None, t="", i=i: progress(
                        None if f is None else (i + float(f)) / n, t))
                    outlog.record("compare", name, files, sentence)
                    _also_copy(files)
                    done.append((shown, (note + " " if note else "") +
                                 f"saved {len(files)} file(s)", list(files),
                                 bool(files) and not note))
                except (OSError, ValueError) as e:
                    done.append((shown, error_text(e), [], False))
            return done

        def finished(t) -> None:
            if t.state == TK.FAILED:
                self.say("Batch save did not finish: " + html.escape(str(t.error)), "warn")
                return
            if t.state != TK.DONE:
                return
            res = out + [(n_, txt) for n_, txt, _f, _ok in t.result]
            files = [f for _n, _t, fs, _ok in t.result for f in fs]
            self.saved = files
            bad = [f"{n_}: {txt}" for n_, txt in out] + \
                [f"{n_}: {txt}" for n_, txt, _f, fine in t.result if not fine]
            text = (f"Batch save: {len(files)} file{'s' if len(files) != 1 else ''} saved "
                    f"for {len(t.result)} plot setting{'s' if len(t.result) != 1 else ''}")
            links = {}
            if files:
                text += " &nbsp; <a href='show'>Show in folder</a>"
                links["show"] = lambda f=files[0]: W.reveal(f)
            if bad:
                text += "<br>" + html.escape("; ".join(bad))
            self.say(text, "warn" if bad else "ok", links=links,
                     tip_text="\n".join(f"{n_}: {txt}" for n_, txt in res))
            self.batch_result = res

        self.say(f"Batch save: writing the files of {len(jobs)} plot "
                 f"setting{'s' if len(jobs) != 1 else ''} in the background…")
        return self._submit(f"Batch save ({len(jobs)})", folder, work, finished)

    def _templates(self) -> None:
        from .templatedlg import TemplateDialog
        TemplateDialog(lambda st: self.set_style(dict(self.style.to_dict(), **st)), self).exec()

    def kinetics_to_save(self) -> List[str]:
        """The ticked kinetics graphs (plus the one shown, if a kinetics one)."""
        out = [k for k, cb in self.chk_kin.items() if cb.isChecked()]
        if self.graph() != GRAPH_TIME and self.graph() not in out:
            out.append(self.graph())
        return out

    def save_to(self, folder: str, name: str, formats: Optional[Sequence[str]] = None,
                quiet: bool = False, kinetics: Optional[Sequence[str]] = None) -> List[str]:
        """Write what is shown now (formats default: the ticked ones; kinetics
        default: the ticked kinetics graphs)."""
        formats = list(formats) if formats is not None else \
            [k for k, cb in self.chk_fmt.items() if cb.isChecked()]
        why = self.view_folder_problem(folder)       # 4.4: never into the person's folders
        if why:
            self.say(html.escape(why), "warn")
            return []
        pl = self.pair_lines()
        lines, colours, comp, q, _w = self.current()
        if not lines or (pl is not None and not pl[0]):
            return []
        if not formats:
            if not quiet:
                QMessageBox.information(self, "Compare runs", "Tick at least one file type.")
            return []
        try:
            job = self._save_job(folder, name, formats, kinetics, got=(pl, lines, colours,
                                                                       comp, q))
            write, sentence = job
            files = W.run_with_progress(               # V2.9: a bar while writing
                self, f"Saving '{name}'", write)
        except (OSError, ValueError) as e:
            if not quiet:
                QMessageBox.warning(self, "Compare runs", "The comparison could not be "
                                                          f"saved:\n{error_text(e)}")
            return []
        self.saved = files
        from .. import outlog                    # V2.8: the log of every save
        outlog.record("compare", name, files, sentence)
        _also_copy(files)
        return files

    # ------------------------------------------- 4.4: saving in the background
    def _save_job(self, folder: str, name: str, formats: Sequence[str],
                  kinetics: Optional[Sequence[str]] = None, got=None):
        """Everything a save needs, taken NOW (window thread): (write, sentence).
        write(progress) -> the files written touches no widget, so it may run in a
        background job while the window is used and the graph changed. save_to and
        save_in_background both run it - the same functions with the same arguments,
        so both write the same files. None: nothing is plotted. 4.4 view mode: a
        folder of the viewed person is refused (ValueError) - every save passes here."""
        why = self.view_folder_problem(folder)
        if why:
            raise ValueError(why)
        formats = list(formats)
        if got is None:
            pl = self.pair_lines()
            lines, colours, comp, q, _w = self.current()
            if not lines or (pl is not None and not pl[0]):
                return None
        else:
            pl, lines, colours, comp, q = got
        style = self.style            # (never changed in place: a new one replaces it)
        if pl is not None:                          # V2.7: Y vs another measure
            plines, pcols, sp, _w = pl
            title = self.ed_title.text().strip() or f"{sp.y.short()} vs {sp.x.short()}"
            right = None
            if sp.y2 is not None:
                sp2 = XP.Spec(sp.y2, sp.x, None, sp.points, sp.at, sp.win, sp.x_axis)
                r2 = self._pairs_for(sp2)
                right = (r2[0], sp2) if r2 and r2[0] else None
            notes = XP.notes_text(plines, sp, style)

            def write(progress=None):
                return XP.save(folder, name, formats, plines, pcols, style, sp, title, notes,
                               right=right, progress=progress)
        else:
            sp = self.spec()
            right = None
            if sp is not None and sp.y2 is not None:
                right = (self._lines_for(sp.y2.comp, sp.y2.quantity)[0], sp.y2.comp,
                         sp.y2.quantity)
            title = self.title_text(comp, q)
            notes = C.notes_text(lines, comp, q, style)
            kin = list(self.kinetics_to_save() if kinetics is None else kinetics)
            same = self.chk_window.isChecked()

            def write(progress=None):
                return C.save(folder, name, formats, lines, colours, style, comp, q, title,
                              notes, kinetics=kin, kinetics_same_window=same, right=right,
                              progress=progress)
        sp = self.spec()
        return write, (sp.sentence() if sp else "")

    def _submit(self, title: str, folder: str, work, finished):
        """Run work(progress) in a background job (kind 'export': the task list shows
        it; closing this window or the program does not lose it - the program waits
        for it at its end). finished(task) is heard in the window thread, unless this
        window is gone by then. Returns the task."""
        def fn(report, _cancelled):
            def progress(fraction=None, text=""):
                lines_ = str(text or "").splitlines()
                report(fraction, detail=lines_[-1] if lines_ else None)
            return work(progress)

        def done(t) -> None:
            self._bg_tasks.discard(t)
            try:
                finished(t)
            except RuntimeError:                       # this window is gone
                pass
        t = TK.center().submit("export", title, fn, on_done=done,
                               data={"folder": str(folder)})
        self._bg_tasks.add(t)
        return t

    def save_in_background(self, folder: str, name: str,
                           formats: Optional[Sequence[str]] = None,
                           kinetics: Optional[Sequence[str]] = None, on_done=None):
        """What save_to writes, written by a background job: what is shown now is taken
        at once, then the window is free (change the graph, tick other movies, close
        the window - the files are still written). A line at the bottom says 'Saved:
        <file> - Show in folder', or in plain words why it could not be saved.
        on_done(task) hears of the end. Returns the task (None: nothing to save)."""
        formats = list(formats) if formats is not None else \
            [k for k, cb in self.chk_fmt.items() if cb.isChecked()]
        why = self.view_folder_problem(folder)       # 4.4: never into the person's folders
        if why:
            self.say(html.escape(why), "warn")
            return None
        try:
            job = self._save_job(folder, name, formats, kinetics)
        except (OSError, ValueError) as e:
            self.say("The comparison could not be saved: " + html.escape(error_text(e)), "warn")
            return None
        if job is None:
            return None
        if not formats:
            self.say("Nothing was saved: tick at least one file type under Save...", "warn")
            return None
        write, sentence = job

        def work(progress) -> list:
            files = write(progress)
            from .. import outlog                # the log of every save (also when this
            outlog.record("compare", name, files, sentence)      # window is closed by now)
            _also_copy(files)
            return files

        def finished(t) -> None:
            if t.state == TK.DONE:
                self.saved = list(t.result or [])
                self._say_saved(self.saved)
            elif t.state == TK.FAILED:
                self.say(f"Could not save '{html.escape(name)}': " + html.escape(str(t.error)),
                         "warn")
            if on_done is not None:
                on_done(t)
        self.say(f"Saving '{html.escape(name)}' in the background - you can keep working…")
        return self._submit(f"Save '{name}'", folder, work, finished)

    def exports_running(self) -> int:
        """How many of this window's background saves are still being written."""
        return len(self._bg_tasks)

    def wait_exports(self, timeout: float = 600.0) -> bool:
        """Wait (the window keeps working) until this window's background saves are
        written and said; False on timeout. For scripts and tests - the window itself
        never waits."""
        from PySide6.QtWidgets import QApplication
        t0 = time.perf_counter()
        while (self._bg_tasks or self._after_load) and time.perf_counter() - t0 < timeout:
            QApplication.processEvents()
            time.sleep(0.003)
        QApplication.processEvents()
        return not self._bg_tasks and not self._after_load

    # --------------------------------------------------- 4.4: the status line
    def say(self, text: str, role: str = "", links: Optional[dict] = None,
            tip_text: str = "") -> None:
        """A calm line at the bottom of the window (never a box). text is rich text
        (names through html.escape); role '' / 'ok' / 'warn'; links {href: what a
        click on <a href='...'> does}; tip_text: its hover (e.g. the whole paths)."""
        self._status_links = dict(links or {})
        self.last_said = html.unescape(re.sub(r"<[^>]+>", " ", text.replace("&nbsp;", " ")))
        self.last_said = re.sub(r"\s+", " ", self.last_said).strip()
        lab = self.lbl_status
        lab.setProperty("role", role or "")
        lab.style().unpolish(lab)
        lab.style().polish(lab)
        lab.setText(text)
        lab.setToolTip(tip_text)

    def _status_link(self, href: str) -> None:
        fn = self._status_links.get(str(href))
        if fn is not None:
            try:
                fn()
            except Exception:                                      # noqa: BLE001
                pass

    def _say_saved(self, files: Sequence[str], word: str = "Saved", tail: str = "") -> None:
        files = [str(f) for f in files if f]
        if not files:
            return
        more = f" and {len(files) - 1} more" if len(files) > 1 else ""
        self.say(f"{word}: <b>{html.escape(Path(files[0]).name)}</b>{more} &nbsp; "
                 "<a href='show'>Show in folder</a>" + (f" &nbsp; {tail}" if tail else ""),
                 "warn" if tail else "ok",
                 links={"show": lambda f=files[0]: W.reveal(f)},
                 tip_text="\n".join(plain_path(f) for f in files))

    # ------------------------------------------------- 4.4: starred graphs
    def _star_count(self) -> int:
        """The Starred page's title says how many there are."""
        n = ST.count()
        self._stars_n = n
        self.tabs.setTabText(2, f"★ Starred ({n})" if n else "★ Starred")
        self._fit_tab_row()
        return n

    def _fit_tab_row(self) -> None:
        """4.4: the three tabs and the star button side by side, every word whole.
        Where the row is short the button says less - '☆ Star this graph', '☆ Star',
        '☆' (its hover tip says the rest) - and only then the Starred tab does
        ('★ Starred (3)' -> '★ 3'). Before, the tabs slid under the button and got
        arrows (seen on a Mac, and on Windows with bigger text)."""
        if self._fitting_tabs:
            return
        self._fitting_tabs = True
        try:
            tb = self.tabs.tabBar()
            n = self._stars_n
            shown = self.tabs.isVisible() and self.tabs.width() > 100
            room = self.tabs.width() if shown else 10 ** 6    # not laid out: all words
            for tab_text, texts in ((f"★ Starred ({n})" if n else "★ Starred", STAR_TEXTS),
                                    (f"★ {n}" if n else "★", STAR_TEXTS[1:])):
                if self.tabs.tabText(2) != tab_text:
                    self.tabs.setTabText(2, tab_text)
                for text in texts:
                    if self.btn_star.text() != text:
                        self.btn_star.setText(text)
                    if tb.sizeHint().width() + self.btn_star.sizeHint().width() + 4 <= room:
                        return
        finally:
            self._fitting_tabs = False

    def eventFilter(self, obj, ev) -> bool:                        # noqa: N802
        if obj is getattr(self, "tabs", None):
            if ev.type() in (QEvent.Resize, QEvent.Show):
                self._fit_tab_row()
            elif ev.type() in (QEvent.FontChange, QEvent.StyleChange):
                QTimer.singleShot(0, self._fit_tab_row)      # (once the new size is in)
        return super().eventFilter(obj, ev)

    def show_starred(self, select: Optional[str] = None) -> None:
        """Open the Starred page (select: a star's id to select there)."""
        if self.tabs.currentIndex() != 2:
            self.tabs.setCurrentIndex(2)             # (reads the stars again)
        else:
            self.gallery.reload()
            self._star_count()
        if select:
            self.gallery.select(select)

    def _star_movies(self) -> List[dict]:
        """The ticked (and loaded) movies as a star keeps them: the analysis file, the
        key of its movie, and how the list shows it now (name, experiment, cell line,
        colour)."""
        try:
            cmap = self._current_colour_map()
        except Exception:                                          # noqa: BLE001
            cmap = {}
        by_run = self.mode() == "runs"
        out = []
        for r in self.chosen():
            p = r.path
            name, _cl, chosen = self.cell_line_of(p)
            out.append(dict(
                path=str(p), key=self.run_key(p), nd2=str(self._nd2.get(p, "")),
                label=str(self.plain_name(p) or r.label),
                group=str(self._groups.get(p, "")).strip(),
                line=str(name) if chosen else "",
                colour=str(cmap.get(p if by_run else self._group_of(p)) or "")))
        return out

    def _star_group_colours(self, movies: Sequence[dict]) -> Dict[str, str]:
        """The colours of the experiments of these movies: the ones chosen here and,
        when experiments are plotted, the ones shown."""
        groups = {m["group"] or m["label"] for m in movies}
        groups |= {top_of(m["group"]) for m in movies if m["group"]}    # 4.5
        out = {g: c for g, c in self._group_colours.items() if g in groups and c}
        if self.mode() != "runs":
            try:
                out.update({g: c for g, c in self._current_colour_map().items()
                            if g in groups and c})
            except Exception:                                      # noqa: BLE001
                pass
        return out

    def star_view(self) -> dict:
        """What a star keeps of the graph shown on the graph page that is open (see
        page()): for 'Graphs across runs' the graph itself, for 'Averages & kinetics'
        the plot settings (without the file types - those are choices for saving)
        and what is shown (error bars, each cell)."""
        if self.page() == "graphs":
            sp = self.builder.spec()
            return {"spec": sp.to_dict() if sp is not None else None,
                    "line": self.builder.cmb_line.currentText(), "mode": self.shown_mode()}
        v = self.plot_settings()
        v.pop("formats", None)
        v.pop("kinetics", None)
        v["show"] = dict(yerr=self.chk_yerr.isChecked(), xerr=self.chk_xerr.isChecked(),
                         cells=self.chk_cells.isChecked())
        return v

    def star_title(self) -> str:
        """The graph shown, in a few plain words (a new star's name)."""
        if self.page() == "graphs":
            t = self.builder.sentence()
            for a, b in ((", per run", ", per movie"), (", per condition", ", per cell line"),
                         (", per group", ", per experiment"), (" per run", " per movie"),
                         (" per condition", " per cell line"), (" per group", " per experiment"),
                         (" per sub-group", " per sub-experiment")):          # 4.5
                t = t.replace(a, b)
            return t
        pl = self.pair_lines()
        if pl is not None:
            sp = pl[2]
            t = self.ed_title.text().strip() or f"{sp.y.short()} vs {sp.x.short()}"
        else:
            t = self.title_text(self.cmb_comp.currentData() or "", self.cmb_q.currentText())
            if self.graph() != GRAPH_TIME:
                from .. import kinetics as K
                t = f"{K.PARAM_NAMES.get(self.graph(), self.graph())} - {t}"
        how = {"runs": "each movie", "dishes": "experiments (mean of movie means)",
               "pooled": "experiments (all cells pooled)",
               "subdishes": "sub-experiments (mean of movie means)",
               "subpooled": "sub-experiments (all cells pooled)"}.get(self.shown_mode(), "")
        return f"{t}, {how}" if how else t

    def _star_picture(self, widget) -> Optional[bytes]:
        """The graph as shown, as a small PNG (the card's picture). None: no picture."""
        try:
            pm = widget.grab()
            if pm.isNull() or pm.width() < 8:
                return None
            if pm.width() > STAR_PICTURE_W:
                pm = pm.scaledToWidth(STAR_PICTURE_W, Qt.SmoothTransformation)
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.WriteOnly)
            pm.save(buf, "PNG")
            return bytes(ba)
        except Exception:                                          # noqa: BLE001
            return None

    def _graph_problem(self) -> str:
        """'' when the open graph page shows a graph, else why there is none."""
        if not self.chosen():
            return ("The ticked movies are still loading - try again in a moment."
                    if self._loading_count() else "Tick at least one movie first.")
        if self.page() == "graphs":
            self._update_builder()
            self.builder.settle()
            res = self.builder.result()
            if self.builder.spec() is None or res is None or self.builder.message() \
                    or getattr(res, "error", ""):
                return "There is no graph yet."
            return ""
        pl = self.pair_lines()
        lines = self.current()[0]
        if not lines or (pl is not None and not pl[0]):
            return "There is no graph yet."
        return ""

    def star_now(self) -> Optional[dict]:
        """One click: keep the graph shown now, with its movies. The same graph of
        the same movies is not starred twice. A line at the bottom says where to find
        it (no box). Returns the star (None: there was nothing to star)."""
        if self.on_starred_page():
            return None
        why = self._graph_problem()
        if why:
            self.say("Nothing to star: " + html.escape(why), "warn")
            return None
        on_builder = self.page() == "graphs"
        movies = self._star_movies()
        title = self.star_title()
        # 4.4 view mode: the star is the ADMIN's own (stars.py writes into the profile
        # of the user in use), named after the person whose movies it shows
        star = ST.new_star("builder" if on_builder else "averages", title,
                           self.star_view(), movies,
                           name=(f"{self.view.name}: {title}" if self.view is not None else ""),
                           group_colours=self._star_group_colours(movies))
        if self.view is not None:
            star["of"] = self.view.name
        kept, new, problem = ST.add(star, self._star_picture(
            self.builder.plot if on_builder else self.plot))
        if kept is None:
            self.say("This graph could not be starred: " + html.escape(problem), "warn")
            return None
        self._star_count()
        sid = str(kept.get("id"))
        self.say(("★ Starred: " if new else "Already starred: ") +
                 f"<b>{html.escape(str(kept.get('name') or ''))}</b> - find it under "
                 "<a href='starred'>★ Starred</a>", "ok" if new else "",
                 links={"starred": lambda: self.show_starred(sid)})
        return kept

    def _find_star(self, star) -> Optional[dict]:
        s = ST.get(star) if isinstance(star, str) else star
        if not isinstance(s, dict):
            self.say("This starred graph is no longer there.", "warn")
            self.gallery.reload()
            self._star_count()
            return None
        return s

    def open_star(self, star, show: bool = True, then=None) -> dict:
        """Show a starred graph again: tick its movies (a movie whose analysis file is
        not in the list is added to it), give them the names, experiments, cell lines
        and colours they had, and show the graph the star keeps - on its own page
        when show. Only the star's movies are touched; the other movies keep their
        experiments. Movies that are not on this computer are left out and counted in
        plain words (never an error box). then(info) runs once the graph is shown.
        Returns what was found: {wanted, found, missing} (the graph itself follows
        when the movies are loaded: see last_star_info and wait_exports / wait_loaded)."""
        from ..safety import exists
        star = self._find_star(star)
        if star is None:
            return {}
        movies = [m for m in (star.get("movies") or []) if isinstance(m, dict)]
        rows: List[Tuple[dict, str]] = []
        newer = 0
        for m in movies:
            p = str(m.get("path") or "")
            row = self._row_of(p) if p else None
            if row is None and p and exists(p) and self.view is None:   # (4.4: a view
                # shows the person's list only - nothing is added to it)
                try:
                    if self.add_run_file(p, quiet=True, check=False):
                        row = self._row_of(p)
                except Exception:                                  # noqa: BLE001
                    row = None
            elif row is not None and not exists(row):
                row = None                     # in the list, but its file is gone
            if row is None:
                # its analysis file is gone: the same movie, if the list has it
                key = str(m.get("key") or "")
                cands = [q for q in self._cells if key.startswith("fp:")
                         and self.run_key(q) == key and exists(q)]
                if cands:
                    cur = self.current_analysis(cands[0])
                    row = cur if cur in cands else cands[0]
                    newer += 1
            if row is not None and all(row != r for _m, r in rows):
                rows.append((m, row))
        n, found = len(movies), len(rows)
        name = html.escape(str(star.get("name") or ""))
        info = dict(star=str(star.get("id")), wanted=n, found=found, missing=n - found,
                    other_analysis=newer, shown=0, note="")
        self.last_star_info = info
        if not rows:
            where = "on this computer" if self.view is None else \
                f"in {html.escape(self.view.name)}'s list"
            self.say((f"None of the {n} movies of this star are {where}"
                      if n != 1 else f"The movie of this star is not {where}") +
                     " - nothing was changed.", "warn")
            return info
        for m, row in rows:                     # names, experiments, cell lines: as starred
            label = str(m.get("label") or "").strip()
            if label and label not in (self.plain_name(row), self._labels.get(row)):
                self.set_label(row, label)
        gr = {row: str(m.get("group") or "").strip() for m, row in rows
              if self._groups.get(row, "").strip() != str(m.get("group") or "").strip()}
        if gr:
            if any(is_sub(g) for g in gr.values()):
                # 4.5: sub-experiments the star brings back come in the order they had
                # in the list when it was starred (so its lines do too)
                known = self._all_groups()
                self._group_names = known + [g for g in dict.fromkeys(gr.values())
                                             if g and g not in known]
            self.set_groups(gr, ask=False)
        for m, row in rows:
            line = str(m.get("line") or "").strip()
            if line and self.cell_line_of(row)[0] != line:
                self.set_cell_line(row, line)
        if show:
            self.show_page("graphs" if star.get("page") == "builder" else "average")
        self.set_checked([row for _m, row in rows], wait=False)
        self.say(f"Opening <b>{name}</b>…")

        def loaded() -> None:
            shown = [row for _m, row in rows if self._is_on(row) and row in self._runs]
            info["shown"] = len(shown)
            info["missing"] = n - len(shown)
            if not shown:
                self.say(f"The movies of <b>{name}</b> could not be read (their rows in the "
                         "list say why).", "warn")
                return
            info["note"] = self._apply_star_view(star, show)
            self._star_colours(star, [(m, row) for m, row in rows if row in shown])
            miss = info["missing"]
            if miss:
                text = (f"{miss} of {n} movies of this star are not on this computer - the "
                        f"graph shows the other {len(shown)}.")
            else:
                text = (f"Opened <b>{name}</b>: its {n} movies are ticked." if n != 1 else
                        f"Opened <b>{name}</b>: its movie is ticked.")
            if newer:
                text += (f" {newer} movie{'s are' if newer != 1 else ' is'} shown with the "
                         "analysis in the list (the starred analysis file is gone).")
            if info["note"]:
                text += " " + html.escape(info["note"])
            self.say(text, "warn" if (miss or newer or info["note"]) else "")
            if then is not None:
                then(info)
        self._when_loaded(loaded)
        return info

    def _apply_star_view(self, star: dict, show: bool = True, mode: bool = True) -> str:
        """Show the ticked movies the way the star's graph was made (on the star's
        page when show). Returns a plain note ('' = all as starred)."""
        view = star.get("view") if isinstance(star.get("view"), dict) else {}
        if star.get("page") == "builder":
            from .. import graphbuilder as GB
            if mode and view.get("mode") and view.get("mode") != self.shown_mode():
                self.set_mode(str(view["mode"]))          # (the colours follow it)
            if show:
                self.show_page("graphs")
            self._update_builder()
            try:
                sp = GB.GraphSpec.from_dict(view.get("spec"))
            except Exception:                                      # noqa: BLE001
                sp = None
            if sp is None:
                return "This star's graph could not be read - the graph is left as it was."
            self.builder.set_spec(sp)
            self.builder.redraw()
            return self.builder.note()
        if show:
            self.show_page("average")
        note = self.apply_plot_settings(view)
        sh = view.get("show") if isinstance(view.get("show"), dict) else {}
        for key, cb in (("yerr", self.chk_yerr), ("xerr", self.chk_xerr),
                        ("cells", self.chk_cells)):
            if isinstance(sh.get(key), bool) and cb.isChecked() != sh[key]:
                cb.setChecked(sh[key])
        return note

    def _star_colours(self, star: dict, rows: Sequence[Tuple[dict, str]]) -> None:
        """The colours the star's movies / experiments had - only where they differ
        from what is shown now."""
        changed = False
        try:
            cmap = self._current_colour_map()
            if self.mode() == "runs":
                for m, row in rows:
                    c = str(m.get("colour") or "")
                    if c and cmap.get(row) and cmap[row].lower() != c.lower():
                        self.set_colour(row, c)
                        changed = True
            gc = star.get("group_colours") if isinstance(star.get("group_colours"), dict) else {}
            for g, c in gc.items():
                now = cmap.get(g) if self.mode() != "runs" else self._group_colours.get(g)
                if c and str(now or "").lower() != str(c).lower():
                    self.set_group_colour(str(g), str(c))
                    changed = True
        except Exception:                                          # noqa: BLE001
            return
        if changed and star.get("page") == "builder":
            self._update_builder()
            self.builder.redraw()

    def use_star(self, star) -> bool:
        """'Use on the ticked movies': the star's graph (only the view - what is
        plotted and how) for whatever is ticked now. The ticks, names, experiments
        and colours stay as they are."""
        star = self._find_star(star)
        if star is None:
            return False
        if not self.chosen() and not self._loading_count():
            self.say("Tick the movies to use it on first (the list on the left).", "warn")
            return False
        name = html.escape(str(star.get("name") or ""))

        def loaded() -> None:
            note = self._apply_star_view(star, True, mode=star.get("page") != "builder")
            n = len(self.chosen())
            self.say(f"The {n} ticked movie{'s' if n != 1 else ''} shown the way of "
                     f"<b>{name}</b>." + (" " + html.escape(note) if note else ""),
                     "warn" if note else "")
        self._when_loaded(loaded)
        return True

    def _starred_folder(self) -> str:
        """Where a star's files go: 'Starred graphs' under the default save folder (a
        folder that cannot be written: under the results folder of this user)."""
        from ..safety import folder_problem
        folder = Path(self._default_folder()) / STARRED_FOLDER
        if folder_problem(str(folder)) is not None:
            from .. import users
            folder = users.results_home() / "Comparisons" / STARRED_FOLDER
            if folder_problem(str(folder)) is not None:
                folder = Path.home()
        return str(folder)

    def _ask_picture_path(self, folder: str, name: str) -> str:
        """Where to save a star's picture ('' = cancelled). PNG, SVG or PDF."""
        path, chosen = QFileDialog.getSaveFileName(
            self, "Save the picture", str(Path(folder) / f"{name}.png"),
            ";;".join(t for _k, t in PICTURE_TYPES), options=QFileDialog.DontConfirmOverwrite)
        if not path:
            return ""
        if Path(path).suffix.lower().lstrip(".") not in [k for k, _t in PICTURE_TYPES]:
            path += "." + next((k for k, t in PICTURE_TYPES if t == chosen), "png")
        return path

    def star_to_prism(self, star):
        """'Send to Prism': the star's graph as a .prism file with the graph made, in
        'Starred graphs' under the default save folder (never over an older file),
        written by a background job, then opened in Prism."""
        return self._star_export(star, "prism")

    def star_picture(self, star):
        """'Save picture...': the star's graph as a PNG / SVG / PDF picture where the
        user says, written by a background job."""
        return self._star_export(star, "picture")

    def _star_export(self, star, kind: str):
        star = self._find_star(star)
        if star is None:
            return None
        return self.open_star(star, show=False,
                              then=lambda info: self._star_write(star, kind, info))

    def _star_write(self, star: dict, kind: str, info: Optional[dict] = None):
        """The star's graph is shown (its movies are loaded): take what the file needs
        and let a background job write it."""
        stem = ST.file_name(star)
        info = info or {}
        tail = ""
        if info.get("missing"):
            tail = (f"({info['missing']} of {info['wanted']} movies of this star are not on "
                    "this computer - made from the others)")
        if kind == "picture":
            path = self._ask_picture_path(self._starred_folder(), stem)
            if not path:
                self.say("")
                return None
            folder, stem = str(Path(path).parent), Path(path).stem
            fmt = Path(path).suffix.lower().lstrip(".")
        else:
            folder, fmt = self._starred_folder(), "prism"
        why = self.view_folder_problem(folder)       # 4.4: never into the person's folders
        if why:
            self.say(html.escape(why), "warn")
            return None
        if star.get("page") == "builder":
            from .. import graphbuilder as GB
            b = self.builder
            target = Path(folder) / f"{stem}.{fmt}"
            if kind == "prism":
                one = b.export_work(str(target), "prism")       # (draws what is asked)
            else:
                b.redraw()
            res, spec, sentence = b.result(), b.spec(), b.sentence()
            if res is None or spec is None or b.message() or getattr(res, "error", ""):
                self.say("There is no graph to save for this star with these movies.", "warn")
                return None
            if kind != "prism":
                def one() -> str:
                    return GB.save_figure(target, res, spec, title=sentence)

            def write(_progress=None) -> list:
                return [str(one())]
        else:
            kin = [self.graph()] if self.graph() != GRAPH_TIME else []
            try:
                job = self._save_job(folder, stem, [fmt], kinetics=kin)
            except (OSError, ValueError) as e:
                self.say("This star could not be saved: " + html.escape(error_text(e)), "warn")
                return None
            if job is None:
                self.say("There is no graph to save for this star with these movies.", "warn")
                return None
            write, sentence = job
        kin_tag = ""                 # a kinetics graph: the ending of its own files
        if star.get("page") != "builder" and self.graph() != GRAPH_TIME:
            from .. import kinetics as K
            kin_tag = str(K.FILE_TAGS.get(self.graph(), ""))
        name = html.escape(str(star.get("name") or ""))

        def work(progress) -> list:
            files = [str(f) for f in write(progress)]
            from .. import outlog
            outlog.record("compare", stem, files, sentence)
            _also_copy(files)
            return files

        def finished(t) -> None:
            if t.state == TK.FAILED:
                self.say(f"<b>{name}</b> could not be saved: " + html.escape(str(t.error)),
                         "warn")
                return
            if t.state != TK.DONE or not t.result:
                return
            files = list(t.result)
            self.saved = list(files)
            # a kinetics graph: its own file first (the time course is written with it)
            main = next((f for f in files if kin_tag and re.search(
                "_" + re.escape(kin_tag) + r"(_\d+)?$", Path(f).stem)), files[0])
            files = [main] + [f for f in files if f != main]
            if kind != "prism":
                self._say_saved(files, tail=tail)
                return
            opened = False
            try:
                opened = bool(W.open_path(main))
            except Exception:                                      # noqa: BLE001
                opened = False
            self._say_saved(files, "Sent to Prism" if opened else
                            "Saved for Prism (it could not be opened from here)", tail=tail)
        self.say(f"Writing <b>{name}</b> in the background…")
        return self._submit(f"Star '{star.get('name')}'", folder, work, finished)
