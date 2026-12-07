"""
PeterPiper 1.1 'Storage & cloud' windows (peterpiper.cloud).

    open_storage_dialog(parent)                 4.5 'What goes where': one table - this
                                                computer, your copy folder, the lab
                                                folder - and what happens to the profile
    backup_dialog(parent, nd2_path, out_dir)    back up this analysis (with progress)
    pick_place(parent)                          a small menu of the places found +
                                                'Other folder...' -> a folder or None

PeterPiper only writes files into these folders; the service's own app (OneDrive,
Google Drive, Box, Dropbox ...) uploads them. Nothing is signed in here and
nothing here uses the network.
"""
from __future__ import annotations

import html
import os
import threading
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QMenu, QMessageBox,
                               QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from .. import cloud as C
from .. import outlog
from .. import transfers as X
from .. import userprefs as UP
from ..safety import folder_problem, plain_path
from . import widgets as W
from .tips import tip_html

NOTE = ("PeterPiper only puts files into these folders. The service's own app "
        "(OneDrive, Google Drive, Box, Dropbox ...) uploads them - nothing is signed in "
        "from PeterPiper.")
NONE_FOUND = ("No cloud or network folders found. Install the OneDrive / Google Drive / "
              "Box / Dropbox app (free; you sign in there once), or choose any folder.")


def _title(text: str) -> QLabel:
    t = QLabel(text)
    t.setProperty("role", "title")
    return t


def _bold(text: str) -> QLabel:
    lab = QLabel(text)
    f = lab.font()
    f.setBold(True)
    lab.setFont(f)
    return lab


class _PathLabel(QLabel):
    """A path in one line, shortened in the middle to fit (full path as tooltip)."""

    def __init__(self, path: str = "", empty: str = "") -> None:
        super().__init__()
        self._empty = empty
        self._path = ""
        self.setMinimumWidth(120)
        self.set_path(path)

    def set_path(self, path: str) -> None:
        self._path = plain_path(path) if path else ""
        self.setToolTip(self._path)
        self.setProperty("muted", not self._path)
        self.style().unpolish(self)
        self.style().polish(self)
        self._elide()

    def path(self) -> str:
        return self._path

    def _elide(self) -> None:
        text = self._path or self._empty
        w = max(60, self.width() - 4)
        super().setText(self.fontMetrics().elidedText(text, Qt.ElideMiddle, w))

    def resizeEvent(self, ev) -> None:                             # noqa: N802
        super().resizeEvent(ev)
        self._elide()

    def sizeHint(self):                                            # noqa: D401
        s = super().sizeHint()
        full = self.fontMetrics().horizontalAdvance(self._path or self._empty) + 8
        s.setWidth(min(full, 520))
        return s


def _check_folder(parent, path: str) -> bool:
    why = folder_problem(path)
    if why:
        QMessageBox.warning(parent, "PeterPiper",
                            f"PeterPiper cannot write in\n{plain_path(path)}\n\n{why[0].upper()}"
                            f"{why[1:]}.\nPlease choose another folder.")
        return False
    return True


# ------------------------------------------------------------------ pick a place
def place_menu(parent, places: Optional[List[C.Place]] = None, start: str = "",
               extra: Optional[List[tuple]] = None) -> QMenu:
    """The places as a menu (each action's data() is its folder) and 'Other
    folder...' (data 'other'). extra: [(text, data)] added at the end."""
    places = C.places() if places is None else places
    m = QMenu(parent)
    for p in places:
        a = m.addAction(f"{p.name}  -  {plain_path(p.path)}")
        a.setData(p.path)
        a.setToolTip(f"{p.service}: {plain_path(p.path)}")
    if places:
        m.addSeparator()
    a = m.addAction("Other folder...")
    a.setData("other")
    for text, data in (extra or []):
        m.addAction(text).setData(data)
    m.setProperty("start", start)
    return m


def _browse(parent, start: str = "") -> Optional[str]:
    d = QFileDialog.getExistingDirectory(parent, "PeterPiper - choose a folder", start or "")
    return d or None


def pick_place(parent=None, places: Optional[List[C.Place]] = None,
               start: str = "") -> Optional[str]:
    """A small menu of the cloud / network folders found, plus 'Other folder...'.
    Returns the folder chosen, or None. For other windows to start their file
    dialogs in a cloud folder."""
    places = C.places() if places is None else places
    m = place_menu(parent, places, start)
    a = m.exec(QCursor.pos())
    if a is None:
        return None
    if a.data() == "other":
        return _browse(parent, start)
    return str(a.data())


# ---------------------------------------------------------------- the settings
# 4.5 'What goes where': one table - the places are the columns, the kinds of file
# the rows, each cell a tick box
ROWS = (("saves", "Saves and autosaves"),
        ("exports", "Exports (Excel, Prism, tables)"),
        ("pictures", "Big pictures in an export (TIFF)"),
        ("compare", "Compare results and graphs"),
        ("movies", "The movies (.nd2)"))
COLS = (("here", "This computer"), ("copy", "Your copy folder"), ("lab", "Lab folder"))
KIND_TIPS = {"saves": "Every SAVE and every autosave.",
             "exports": "Every export: Excel, Prism, tables, graphs and ROI pictures.",
             "pictures": "The raw TIFF pictures of an export. They are as big as the "
                         "movie itself. Raw TIFFs written outside an export never go "
                         "to the lab folder.",
             "compare": "What you save in Compare, and with 'Save this graph'.",
             "movies": "The .nd2 files themselves. They are big (often several GB each)."}
ROW_HINT = "Click a row's name or a column's name to tick or untick all of it."
ROW_TIP = ("Click: tick every place in this row - or untick them all when all are "
           "ticked. Only places that are chosen change.")
COL_TIP = ("Click: tick every kind of file for this place - or untick them all when "
           "all are ticked.")
COPY_FIRST = "Choose your copy folder first: 'Choose…' at the top of this column."
LAB_FIRST = ("Connect the lab folder first: on the start window, in the tab 'Lab folder "
             "& backup'.")
LAB_WHERE = ("The lab folder is connected (and changed) on the start window, in the tab "
             "'Lab folder & backup'.")
HOW = ("Copies are made by themselves right after each save and export, in the "
       "background. PeterPiper never deletes anything at a place.")
ZIP_WHAT = ("A zip of your profile, your settings and your run list (no movies, no "
            "results; a few MB). One file per day; the last 30 are kept.")
OTHER_TIP = ("Set in the user window: 'Switch user' on the start window, then 'Keep in "
             "step'.")
STEP_TIP = ("While a lab folder is connected, your profile (settings, run list, colours) "
            "is kept the same here and in the lab folder: each time you are chosen as "
            "the user and when PeterPiper closes. This has no switch.")


class _Notifier(QObject):
    """Tells other windows (the start window's Lab tab) that 'What goes where' was
    saved: NOTIFY.changed."""
    changed = Signal()


NOTIFY = _Notifier()


def _same_folder(a: str, b: str) -> bool:
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == \
        os.path.normcase(os.path.abspath(b))


class _Name(QPushButton):
    """The name of a row or a column of the table: it looks like text and is
    clicked like a button (it ticks / unticks its whole row or column)."""

    def __init__(self, text: str, bold: bool = False) -> None:
        super().__init__(text)
        self.setFlat(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        from . import theme as TH
        self.setStyleSheet(
            "QPushButton { border: none; background: transparent; text-align: left; "
            "padding: 2px 0px; min-height: 0px;" + (" font-weight: 600;" if bold else "")
            + " } QPushButton:hover { color: " + TH.current().accent + "; }")


class _Link(QLabel):
    """A small text link ('Change…'). click() does the same as clicking it."""

    def __init__(self, text: str, on_click, tip_text: str = "") -> None:
        super().__init__()
        self._on_click = on_click
        self._plain = ""
        self.setTextFormat(Qt.RichText)
        self.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
        self.linkActivated.connect(lambda _href: self._on_click())
        self.setToolTip(tip_text)
        self.set_plain(text)

    def set_plain(self, text: str) -> None:
        self._plain = str(text)
        self.setText(f"<a href='go'>{html.escape(self._plain)}</a>")

    def plain(self) -> str:
        return self._plain

    def click(self) -> None:
        self._on_click()


class _PlaceLabel(QLabel):
    """One quiet line that is shortened when it is too long to fit (a folder keeps
    its end, the folder's own name; other words keep their start). The hover text
    has the whole of it."""

    def __init__(self, text: str = "", mode=Qt.ElideRight) -> None:
        super().__init__()
        self._full = ""
        self._mode = mode
        self.setProperty("muted", True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.set(text)

    def set(self, text: str, tip_text: str = "") -> None:
        self._full = str(text)
        self.setToolTip(tip_text or self._full)
        self._fit()

    def full(self) -> str:
        return self._full

    def _fit(self) -> None:
        super().setText(self.fontMetrics().elidedText(self._full, self._mode,
                                                      max(40, self.width() - 4)))

    def needed(self) -> int:
        """The width at which nothing is shortened."""
        return self.fontMetrics().horizontalAdvance(self._full) + 6

    def resizeEvent(self, ev) -> None:                             # noqa: N802
        super().resizeEvent(ev)
        self._fit()

    def minimumSizeHint(self):                                     # noqa: N802
        s = super().minimumSizeHint()
        s.setWidth(40)
        return s


class StorageDialog(QDialog):
    """4.5 'What goes where' (Storage & cloud): one table. Columns: this computer,
    your copy folder, the lab folder. Rows: the kinds of file. Under it, everything
    that happens to the profile by itself. Nothing changes until Save.

        box[(place, kind)]       the tick boxes (place 'copy' / 'lab')
        row_name[kind] / col_name[place]     click: the whole row / column
        results_folder() / copy_folder() / backup_folder()    as shown now
        chk_close / chk_daily / chk_zip      the profile's back-up zips

    Tests replace _menu_choice / _pick (the folder menus) and _open_saved."""

    def __init__(self, parent=None, places: Optional[List[C.Place]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("PeterPiper - storage & cloud")
        self.places = C.places() if places is None else places
        self._results = C.results_root()
        self._copy = C.copy_root()
        self._backup = C.backup_root()
        self._lab = ""
        self._lab_name = ""
        try:
            from .. import labshare
            if X.connected():
                self._lab = str(labshare.linked_folder() or "")
                self._lab_name = labshare.lab_name(self._lab)
        except Exception:                                          # noqa: BLE001
            pass
        rules = X.rules()
        opts = UP.server_options()
        facts = X.profile_facts()

        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        lay.addWidget(_title("Storage & cloud"))

        # ------------------------------------------------------------ the table
        table = QGroupBox("What goes where")
        g = QGridLayout(table)
        g.setContentsMargins(10, 8, 10, 8)
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(5)
        self.box: Dict[tuple, QCheckBox] = {}
        self.row_name: Dict[str, _Name] = {}
        self.col_name: Dict[str, QWidget] = {}
        self.col_place: Dict[str, _PlaceLabel] = {}
        self.col_link: Dict[str, _Link] = {}
        self.cell_word: Dict[tuple, QLabel] = {}
        for ci, (place, title) in enumerate(COLS, start=1):
            head = QWidget()
            hv = QVBoxLayout(head)
            hv.setContentsMargins(0, 0, 0, 4)
            hv.setSpacing(1)
            if place == "here":
                name = QLabel(title)
                f = name.font()
                f.setBold(True)
                name.setFont(f)
                name.setContentsMargins(0, 2, 0, 2)
                name.setToolTip("Your results are always kept on this computer (or the "
                                "folder you choose here). Nothing to tick.")
            else:
                name = _Name(title, bold=True)
                name.clicked.connect(lambda _on=False, p=place: self.toggle_col(p))
            self.col_name[place] = name
            hv.addWidget(name)
            self.col_place[place] = _PlaceLabel(
                mode=Qt.ElideRight if place == "lab" else Qt.ElideLeft)
            hv.addWidget(self.col_place[place])
            if place == "here":
                self.col_link[place] = _Link("Change…", self._choose_results)
            elif place == "copy":
                self.col_link[place] = _Link("Choose…", self._choose_copy)
            if place in self.col_link:
                hv.addWidget(self.col_link[place])
            hv.addStretch(1)
            g.addWidget(head, 0, ci)
            g.setColumnStretch(ci, 1)
            g.setColumnMinimumWidth(ci, 190)
        line = QFrame()                              # a quiet line under the places
        line.setFixedHeight(1)
        from . import theme as TH
        line.setStyleSheet(f"background: {TH.current().border}; border: none;")
        g.addWidget(line, 1, 0, 1, len(COLS) + 1)
        for ri, (kind, text) in enumerate(ROWS, start=2):
            rn = _Name(text)
            rn.setToolTip(tip_html(KIND_TIPS[kind] + " " + ROW_TIP, title=text))
            rn.clicked.connect(lambda _on=False, k=kind: self.toggle_row(k))
            self.row_name[kind] = rn
            g.addWidget(rn, ri, 0, Qt.AlignLeft | Qt.AlignVCenter)
            for ci, (place, _title_) in enumerate(COLS, start=1):
                if place == "here" or (place == "copy" and kind == "movies"):
                    word = ("stay where they are" if kind == "movies" else "always") \
                        if place == "here" else "never"
                    lab = QLabel(word)
                    lab.setProperty("muted", True)
                    lab.setToolTip(
                        "PeterPiper never moves, copies or changes a movie by itself."
                        if (place, kind) == ("here", "movies") else
                        "Movies never go to your copy folder: they are big, and they are "
                        "already where you keep them." if place == "copy" else
                        "These are always written on this computer first.")
                    self.cell_word[(place, kind)] = lab
                    g.addWidget(lab, ri, ci, Qt.AlignLeft | Qt.AlignVCenter)
                    continue
                c = QCheckBox()
                c.setChecked(bool(rules[place].get(kind)))
                c.setAccessibleName(f"{text} - {_title_}")
                self.box[(place, kind)] = c
                g.addWidget(c, ri, ci, Qt.AlignLeft | Qt.AlignVCenter)
        g.setColumnMinimumWidth(0, 250)
        lay.addWidget(table)
        hint = W.wrapped_label(ROW_HINT, muted=True)
        lay.addWidget(hint)

        # -------------------------------------------- your profile and settings
        prof = QGroupBox("Your profile and settings")
        pg = QGridLayout(prof)
        pg.setContentsMargins(10, 8, 10, 8)
        pg.setHorizontalSpacing(18)
        pg.setVerticalSpacing(5)
        self.chk_close = QCheckBox("Back-up zip to the lab folder when PeterPiper closes")
        self.chk_close.setChecked(bool(opts.get("backup_on_close", True)))
        self.chk_daily = QCheckBox("Back-up zip to the lab folder once a day")
        self.chk_daily.setChecked(bool(opts.get("backup_daily", True)))
        self.chk_zip = QCheckBox("")
        self._zip_was = X.own_zip_on(on_close=True)
        self.chk_zip.setChecked(self._zip_was)
        self.lbl_zip_folder = _PlaceLabel(mode=Qt.ElideLeft)
        self.link_zip = _Link("Change…", self._choose_backup,
                              "Choose another back-up folder (a cloud drive folder, your "
                              "own drive or any folder).")
        zrow = QHBoxLayout()
        zrow.setSpacing(8)
        zrow.addWidget(self.chk_zip)
        zrow.addWidget(self.lbl_zip_folder, 100)
        zrow.addWidget(self.link_zip)
        zrow.addStretch(1)
        pg.addWidget(self.chk_close, 0, 0)
        pg.addWidget(self.chk_daily, 1, 0)
        pg.addLayout(zrow, 2, 0)
        self.lbl_step = QLabel("")
        self.lbl_step.setProperty("muted", True)
        self.lbl_step.setToolTip(tip_html(STEP_TIP, title="Kept in step with the lab folder"))
        self.lbl_other = _PlaceLabel()
        other = facts.get("other") or ""
        self.lbl_other.set("Keep in step with your other computer: "
                           + (f"on ({W.place_name(other)})" if other else "off"),
                           tip_html((f"Through {plain_path(other)}. " if other else "")
                                    + OTHER_TIP, title="Keep in step"))
        self.lbl_other.setMinimumWidth(min(440, self.lbl_other.needed()))
        self._lab_step = bool(facts.get("lab_step"))
        self.lbl_last_zip = QLabel("")
        self.lbl_last_zip.setProperty("muted", True)
        last = _when_words(facts.get("last_backup") or "")
        self.lbl_last_zip.setText(f"Last back-up zip: {last}" if last else
                                  "Last back-up zip: none yet")
        self.lbl_last_zip.setToolTip(ZIP_WHAT)
        pg.addWidget(self.lbl_step, 0, 1)
        pg.addWidget(self.lbl_other, 1, 1)
        pg.addWidget(self.lbl_last_zip, 2, 1)
        pg.setColumnStretch(0, 3)
        pg.setColumnStretch(1, 2)
        lay.addWidget(prof)

        lay.addWidget(W.wrapped_label(HOW, muted=True))

        # -------------------------------------------------------- what was sent
        sl = QHBoxLayout()
        self.lbl_sent = _PlaceLabel()
        self.lbl_sent.set("Last sent: " + outlog.last_sent_text(),
                          "The newest copy PeterPiper made by itself. 'Show what was "
                          "sent' lists every save with where it was also copied.")
        sl.addWidget(self.lbl_sent, 1)
        self.btn_sent = W.button("Show what was sent", self._show_sent,
                                 "Opens Saved files: every save, newest first, with where "
                                 "PeterPiper also copied it.")
        self.btn_sent.setAutoDefault(False)
        sl.addWidget(self.btn_sent)
        lay.addLayout(sl)

        lay.addStretch(1)
        bl = QHBoxLayout()
        bl.addStretch(1)
        bl.addWidget(W.button("Cancel", self.reject, "Close without changes."))
        self.btn_save = W.button("Save", self._save, "Use this from now on.", strong=True)
        bl.addWidget(self.btn_save)
        lay.addLayout(bl)
        self._refresh()
        self.setMinimumWidth(940)
        self.resize(1040, self.sizeHint().height())

    # --------------------------------------------------------------- what is shown
    def results_folder(self) -> str:
        """'' = next to each movie."""
        return self._results

    def copy_folder(self) -> str:
        return self._copy

    def backup_folder(self) -> str:
        return self._backup

    def lab_folder(self) -> str:
        return self._lab

    def ticks(self) -> Dict[str, Dict[str, bool]]:
        """The table as it is ticked now: {"copy": {kind: bool}, "lab": {kind: bool}}."""
        out: Dict[str, Dict[str, bool]] = {"copy": {}, "lab": {}}
        for (place, kind), c in self.box.items():
            out[place][kind] = c.isChecked()
        return out

    def set_results_folder(self, path: str) -> None:
        self._results = plain_path(path) if path else ""
        self._refresh()

    def set_copy_folder(self, path: str) -> None:
        new = plain_path(path) if path else ""
        if new and self._backup and _same_folder(self._backup, self._copy):
            self._backup = new                  # the back-up zip follows the copy folder
        self._copy = new
        self._refresh()

    def set_backup_folder(self, path: str) -> None:
        self._backup = plain_path(path) if path else ""
        self._refresh()

    def _refresh(self) -> None:
        """Places, links, which boxes can be ticked and every hover text."""
        res, cp = self._results, self._copy
        self.col_place["here"].set(
            res or "Next to each movie",
            tip_html((f"{res} - each movie gets its own results folder (OUTPUT_ and "
                      f"the movie's name) in this folder."
                      if res else "Each movie gets its own results folder (OUTPUT_ and the "
                                  "movie's name) beside it.")
                     + " Movies are never moved or changed.", title="This computer"))
        self.col_link["here"].setToolTip(
            "Choose where your results are kept: next to each movie, a cloud drive "
            "folder, or any folder." + ("" if self.places else " " + NONE_FOUND))
        self.col_place["copy"].set(
            cp or "None chosen",
            tip_html((f"{cp} - the copies go into the same OUTPUT_ folders there. "
                      if cp else "") + NOTE, title="Your copy folder"))
        self.col_link["copy"].set_plain("Change…" if cp else "Choose…")
        self.col_link["copy"].setToolTip(
            "A second place for your files: a cloud drive folder, your own drive or any "
            "folder." + ("" if self.places else " " + NONE_FOUND))
        self.col_place["lab"].set(
            f"Connected: {self._lab_name or W.place_name(self._lab)}" if self._lab
            else "Not connected",
            tip_html((f"{self._lab}. " if self._lab else "") + LAB_WHERE, title="Lab folder"))
        for place, first in (("copy", COPY_FIRST), ("lab", LAB_FIRST)):
            ready = bool(cp if place == "copy" else self._lab)
            where = "your copy folder" if place == "copy" else \
                "the lab folder (your own folder there)"
            self.col_name[place].setToolTip(tip_html(
                (COL_TIP if ready else first), title=dict(COLS)[place]))
            for kind, text in ROWS:
                c = self.box.get((place, kind))
                if c is None:
                    continue
                c.setEnabled(ready)
                extra = (" Off unless you tick it: movies fill the lab's storage. Movies "
                         "already in the lab folder are never copied again."
                         if kind == "movies" else "")
                c.setToolTip(tip_html(
                    (f"Ticked: these also go to {where}, right after they are written. "
                     f"{KIND_TIPS[kind]}{extra}") if ready else first, title=text))
        lab = bool(self._lab)
        for c, when in ((self.chk_close, "when PeterPiper closes"),
                        (self.chk_daily, "once a day while PeterPiper is open")):
            c.setEnabled(lab)
            c.setToolTip(tip_html((f"Goes to your own folder in the lab folder, {when}. "
                                   + ZIP_WHAT) if lab else LAB_FIRST, title=c.text()))
        self.lbl_step.setText(
            "Kept in step with the lab folder: "
            + ("always while connected" if self._lab_step else
               "not yet - you are not on the lab's list" if lab else "not connected"))
        bk = self._backup
        other = bool(bk) and not _same_folder(bk, cp)
        can = bool(bk or cp)
        self.chk_zip.setText("Back-up zip to your back-up folder when PeterPiper closes"
                             if other else
                             "Back-up zip to your copy folder when PeterPiper closes")
        self.lbl_zip_folder.set(W.place_name(bk) if other else "",
                                plain_path(bk) if other else "")
        self.lbl_zip_folder.setMaximumWidth(max(40, self.lbl_zip_folder.needed()))
        self.lbl_zip_folder.setVisible(other)
        self.link_zip.setVisible(other)
        self.chk_zip.setEnabled(can)
        if not can:
            self.chk_zip.setChecked(False)
        self.chk_zip.setToolTip(tip_html(
            (f"Goes to {plain_path(bk or cp)} (in 'PeterPiper backup'), when PeterPiper "
             f"closes and each time the lab folder gets one. " + ZIP_WHAT)
            if can else COPY_FIRST, title="Back-up zip"))

    # ------------------------------------------------------- rows and columns
    @staticmethod
    def _toggle(boxes) -> None:
        """Tick every box that can be ticked - or untick them all when all were."""
        live = [b for b in boxes if b.isEnabled()]
        if not live:
            return
        on = not all(b.isChecked() for b in live)
        for b in live:
            b.setChecked(on)

    def toggle_row(self, kind: str) -> None:
        self._toggle([c for (_p, k), c in self.box.items() if k == kind])

    def toggle_col(self, place: str) -> None:
        self._toggle([c for (p, _k), c in self.box.items() if p == place])

    # ----------------------------------------------------------- choosing folders
    # where a menu would choose (tests replace this)
    def _menu_choice(self, button: QWidget, extra=None) -> Optional[str]:
        m = place_menu(self, self.places, extra=extra)
        a = m.exec(button.mapToGlobal(button.rect().bottomLeft()))
        return None if a is None else str(a.data())

    def _pick(self, button: QWidget, for_results: bool, extra=None) -> Optional[str]:
        choice = self._menu_choice(button, extra)
        if choice is None or choice in ("none", "next"):
            return choice
        if choice == "other":
            path = _browse(self)
        else:
            place = next((p for p in self.places if p.path == choice), None)
            path = C.suggested_results_folder(place) if (for_results and place) else choice
        if path and _check_folder(self, path):
            return path
        return None

    def _choose_results(self) -> None:
        path = self._pick(self.col_link["here"], True,
                          extra=[("Next to each movie (the usual)", "next")]
                          if self._results else None)
        if path == "next":
            self.set_results_folder("")
        elif path and path != "none":
            self.set_results_folder(path)

    def _choose_copy(self) -> None:
        path = self._pick(self.col_link["copy"], True,
                          extra=[("No copy folder", "none")] if self._copy else None)
        if path == "none":
            self.set_copy_folder("")
        elif path and path != "next":
            self.set_copy_folder(path)

    def _choose_backup(self) -> None:
        path = self._pick(self.link_zip, False,
                          extra=[("No backup folder (ask each time)", "none")])
        if path == "none":
            self.set_backup_folder("")
            self.chk_zip.setChecked(False)
        elif path and path != "next":
            self.set_backup_folder(path)
            self.chk_zip.setChecked(True)

    # ------------------------------------------------------------ what was sent
    def _open_saved(self) -> None:                       # tests replace this
        from .outlogdlg import OutputsDialog
        OutputsDialog(self).exec()

    def _show_sent(self) -> None:
        self._open_saved()
        self.lbl_sent.set("Last sent: " + outlog.last_sent_text(), self.lbl_sent.toolTip())

    # ---------------------------------------------------------------------- Save
    def _save(self) -> None:
        res, cp = self._results, self._copy
        if _same_folder(cp, res):
            QMessageBox.information(self, "PeterPiper", "Your copy folder needs a different "
                                                        "folder from where your results go.")
            return
        try:
            if res != C.results_root():
                C.set_results_root(res or None)
            if cp != C.copy_root():
                C.set_copy_root(cp or None)
            want = self.ticks()
            if want["copy"] != {k: v for k, v in C.copy_rules().items() if k in want["copy"]}:
                C.set_copy_rules(**want["copy"])
            opts = UP.server_options()
            for kind, key in X.LAB_KEYS.items():
                if kind in want["lab"] and bool(opts.get(key)) != want["lab"][kind]:
                    UP.set_server_option(key, want["lab"][kind])
            for key, c in (("backup_on_close", self.chk_close), ("backup_daily", self.chk_daily)):
                if bool(opts.get(key)) != c.isChecked():
                    UP.set_server_option(key, c.isChecked())
            zip_on = self.chk_zip.isChecked()
            bk = self._backup or (cp if zip_on else "")
            if bk != C.backup_root():
                C.set_backup_root(bk or None)
            if zip_on != self._zip_was:
                C.set_profile_zip(zip_on)
        except ValueError as exc:
            QMessageBox.warning(self, "PeterPiper", str(exc))
            return
        try:
            NOTIFY.changed.emit()
        except RuntimeError:
            pass
        self.accept()


def _when_words(iso: str) -> str:
    """'today 14:02' / '3 Dec 2026 14:02' / ''."""
    from datetime import datetime
    try:
        t = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    if t.date() == datetime.now().date():
        return t.strftime("today %H:%M")
    return f"{t.day} {t:%b %Y %H:%M}"


def open_storage_dialog(parent=None) -> bool:
    """The 'Storage & cloud' window. True if the user saved changes."""
    return bool(StorageDialog(parent).exec())


# ------------------------------------------------------------------- the backup
class BackupDialog(QDialog):
    """Back up one analysis (results folder, optionally the movie) into a cloud /
    network folder, with a progress bar and Cancel."""

    def __init__(self, parent, nd2_path, out_dir,
                 places: Optional[List[C.Place]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("PeterPiper - back up")
        self.nd2 = str(nd2_path)
        self.out_dir = str(out_dir) if out_dir else ""
        self.places = C.places() if places is None else places
        self.report: Optional[C.BackupReport] = None
        self._cancel = threading.Event()
        self._state: dict = {}
        self._thread: Optional[threading.Thread] = None

        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addWidget(_title("Back up this analysis"))
        lay.addWidget(W.wrapped_label(NOTE, muted=True))

        box = QGroupBox("What")
        g = QGridLayout(box)
        g.setContentsMargins(10, 8, 10, 8)
        g.setHorizontalSpacing(14)
        g.addWidget(_bold("Movie"), 0, 0)
        g.addWidget(_PathLabel(self.nd2), 0, 1)
        g.addWidget(_bold("Results"), 1, 0)
        g.addWidget(_PathLabel(self.out_dir, "no results folder yet"), 1, 1)
        g.setColumnStretch(1, 1)
        size = self._movie_size()
        self.chk_movie = QCheckBox(f"Include the movie (.nd2, {C.human_size(size)})"
                                   if size is not None else "Include the movie (.nd2)")
        self.chk_movie.setToolTip("Copy the .nd2 too, so the backup can be opened anywhere.")
        self.chk_movie.setChecked(size is not None)
        self.chk_movie.setEnabled(size is not None)
        g.addWidget(self.chk_movie, 2, 0, 1, 2)
        warn = C.online_warning(self.nd2, found=self.places) if size is not None else ""
        self.lbl_online = W.wrapped_label(warn)
        self.lbl_online.setProperty("role", "warn")
        self.lbl_online.setVisible(bool(warn))
        g.addWidget(self.lbl_online, 3, 0, 1, 2)
        lay.addWidget(box)

        box = QGroupBox("Back up to")
        v = QVBoxLayout(box)
        v.setContentsMargins(10, 8, 10, 8)
        target = C.backup_root() or (self.places[0].path if self.places else "")
        self.lbl_target = _PathLabel(target, "choose a folder")
        self.btn_change = W.button("Change...", self._change,
                                   "Pick a cloud or network folder, or any folder.")
        r = QHBoxLayout()
        r.addWidget(self.lbl_target, 1)
        r.addWidget(self.btn_change)
        v.addLayout(r)
        v.addWidget(W.wrapped_label(f"Copied into <folder>/{C.BACKUP_DIR}/<movie>. Files already "
                                    "there are kept; nothing is overwritten.", muted=True))
        lay.addWidget(box)

        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setVisible(False)
        self.lbl_status = W.wrapped_label("")
        self.lbl_status.setVisible(False)
        lay.addWidget(self.bar)
        lay.addWidget(self.lbl_status)
        lay.addStretch(1)

        bl = QHBoxLayout()
        self.btn_open = W.button("Open backup folder", self._open,
                                 "Show the backup in Explorer / Finder.")
        self.btn_open.setVisible(False)
        bl.addWidget(self.btn_open)
        bl.addStretch(1)
        self.btn_cancel = W.button("Cancel", self._cancel_or_close, "Stop / close.")
        self.btn_go = W.button("Back up", self._start, "Start copying.", strong=True)
        bl.addWidget(self.btn_cancel)
        bl.addWidget(self.btn_go)
        lay.addLayout(bl)
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._poll)
        self.resize(660, self.sizeHint().height())

    def _movie_size(self) -> Optional[int]:
        try:
            import os
            from ..safety import long_path
            return os.stat(long_path(self.nd2)).st_size
        except OSError:
            return None

    def _menu_choice(self) -> Optional[str]:                     # tests replace this
        m = place_menu(self, self.places)
        a = m.exec(self.btn_change.mapToGlobal(self.btn_change.rect().bottomLeft()))
        return None if a is None else str(a.data())

    def _change(self) -> None:
        choice = self._menu_choice()
        if choice is None:
            return
        path = _browse(self) if choice == "other" else choice
        if path and _check_folder(self, path):
            self.lbl_target.set_path(path)

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _start(self) -> None:
        target = self.lbl_target.path()
        if not target:
            self._change()
            target = self.lbl_target.path()
            if not target:
                return
        if not _check_folder(self, target):
            return
        if target != C.backup_root():
            try:
                C.set_backup_root(target, check=False)
            except (OSError, ValueError):
                pass
        self._cancel.clear()
        self._state = {"done": 0, "total": 0, "name": "", "report": None, "error": None}
        include = self.chk_movie.isChecked()

        def progress(done, total, name):
            self._state.update(done=done, total=total, name=name)

        def work():
            try:
                self._state["report"] = C.backup(self.nd2, self.out_dir, target, include,
                                                 progress, self._cancel)
            except Exception as exc:                               # noqa: BLE001
                self._state["error"] = exc

        for w in (self.btn_go, self.btn_change, self.chk_movie):
            w.setEnabled(False)
        self.btn_open.setVisible(False)
        self.bar.setValue(0)
        self.bar.setVisible(True)
        self._eta = W.TimeLeft()                    # 1.2: the time left under the bar
        self.lbl_status.setVisible(True)
        self.lbl_status.setText("Looking at what is already backed up...")
        self.btn_cancel.setText("Stop")
        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        self._timer.start()

    def _poll(self) -> None:
        s = self._state
        eta = getattr(self, "_eta", None)
        if s.get("total"):
            self.bar.setValue(int(1000 * s["done"] / max(1, s["total"])))
            if eta is not None:
                eta.feed(s["done"] / max(1, s["total"]))
            left = eta.text() if eta is not None else ""
            self.lbl_status.setText(f"Copying {s['name']} - {C.human_size(s['done'])} of "
                                    f"{C.human_size(s['total'])}"
                                    + (f" - {left}" if left else ""))
        elif eta is not None and self.running() and eta.text():
            self.lbl_status.setText(f"Looking at what is already backed up... ({eta.text()})")
        if self.running():
            return
        self._timer.stop()
        self._finish()

    def _finish(self) -> None:
        rep = self._state.get("report")
        err = self._state.get("error")
        self.report = rep
        self.btn_cancel.setText("Close")
        self.btn_go.setText("Back up again")
        for w in (self.btn_go, self.btn_change):
            w.setEnabled(True)
        self.chk_movie.setEnabled(self._movie_size() is not None)
        if err is not None or rep is None:
            self.lbl_status.setText(f"Not backed up: {err}")
            self.lbl_status.setProperty("role", "danger")
        else:
            text = rep.summary()
            if rep.failed:
                text += "\n" + "\n".join(f"- {Path(a).name}: {b}" for a, b in rep.failed[:3])
            self.lbl_status.setText(text)
            self.lbl_status.setProperty("role", "ok" if rep.ok else
                                        ("warn" if rep.cancelled else "danger"))
            self.bar.setValue(1000 if rep.ok else self.bar.value())
            self.btn_open.setVisible(bool(rep.folder) and not rep.problem)
        self.lbl_status.style().unpolish(self.lbl_status)
        self.lbl_status.style().polish(self.lbl_status)

    def _cancel_or_close(self) -> None:
        if self.running():
            self._cancel.set()
            self.lbl_status.setText("Stopping...")
            return
        self.reject()

    def reject(self) -> None:                                      # noqa: D401
        if self.running():                     # finish the file in progress, then close
            self._cancel.set()
            self._thread.join(timeout=30)
        super().reject()

    def _open(self) -> None:
        if self.report and self.report.folder:
            W.open_path(self.report.folder)


def backup_dialog(parent, nd2_path, out_dir) -> Optional[C.BackupReport]:
    """'Back up this analysis'. Returns the last backup's report (None if none ran)."""
    d = BackupDialog(parent, nd2_path, out_dir)
    d.exec()
    return d.report


__all__ = ["open_storage_dialog", "backup_dialog", "pick_place", "place_menu",
           "StorageDialog", "BackupDialog", "NOTIFY"]
