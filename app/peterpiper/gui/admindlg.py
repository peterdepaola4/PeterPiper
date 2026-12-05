"""
PeterPiper 4.4: the Admin's windows (the rules and the work are in labadmin.py).

    open_admin(parent, style)     the door: asks the Admin's password (an Admin with
                                  none sets one first), then shows AdminDialog; the
                                  tools are locked again when it closes
    AdminDialog                   six big plain choices:
        Look at someone's analyses  ViewPickDialog -> the Compare window in VIEW MODE
                                    (open_view_window; nothing of theirs is changed)
        Someone left the lab        LeftDialog: Mark as left / Is back / Hand their
                                    analyses to...
        Lab overview                OverviewDialog: one row per person, worked out in
                                    the background, Save as Excel...
        Share with everyone         ShareDialog: tick saved settings / Prism style
                                    templates, Give to everyone (labadmin.SHARE_KINDS)
        Back up the lab             BackupDialog: Make one zip..., Reset a forgotten
                                    password
        Lab settings...             the existing userdlg.LabSettingsDialog

A normal user never gets here: the start window shows the entry only to an Admin,
and labadmin.require() / check_view() refuse in code whatever the windows do.
"""
from __future__ import annotations

import html
import threading
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QGridLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QProgressBar, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from .. import labadmin, users
from ..safety import error_text, plain_path
from . import widgets as W
from .tips import tip

TITLE = "Lab (Admin)"


# ==================================================================== the door
def open_door(parent) -> bool:
    """Ask the Admin's password (an Admin without one sets one first). True: the
    Admin tools are open (labadmin.unlock) - lock them again with labadmin.lock()."""
    from . import userdlg as UD
    who = users.current()
    if not labadmin.is_admin_now():
        QMessageBox.information(parent, TITLE, "Only an Admin of this lab can open this.")
        return False
    if not users.has_password(who):
        QMessageBox.information(
            parent, TITLE,
            "The Admin tools open only with your password - and you have none yet.\n\n"
            "Set one now. You then type it each time you open the Admin tools.")
        UD.PasswordDialog(parent, who).exec()
        if not users.has_password(who):
            return False
    why = f"Password of the Admin '{who}':"
    for _ in range(3):
        pw = UD.ask_password(parent, who, why)
        if pw is None:
            return False
        try:
            labadmin.unlock(who, pw)
            return True
        except PermissionError as exc:
            why = f"{exc} Try again - password of the Admin '{who}':"
    return False


def open_admin(parent, style: Optional[dict] = None) -> bool:
    """The start window's 'Lab (Admin)': the door, then the Admin window. False:
    the door stayed shut."""
    if not open_door(parent):
        return False
    try:
        AdminDialog(parent, style).exec()
    finally:
        labadmin.lock()
    return True


def open_view_window(parent, person: str, style: Optional[dict] = None, exec_: bool = True):
    """The Compare window showing `person`'s analyses, view only. PermissionError
    unless an Admin's password was checked (labadmin.open_view)."""
    view = labadmin.open_view(person)
    from .comparewin import CompareWindow
    win = CompareWindow(dict(style or {}), parent=parent, view=view)
    if exec_:
        win.exec()
    return win


# ================================================================ small helpers
def _person_combo(people: List[dict], tip_text: str) -> QComboBox:
    cb = QComboBox()
    for p in people:
        cb.addItem(p["text"], p["name"])
    cb.setMinimumWidth(280)
    cb.setToolTip(tip_text)
    return cb


def _close_row(dlg: QDialog, *left: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    for w in left:
        row.addWidget(w)
    row.addStretch(1)
    dlg.btn_close = W.button("Close", dlg.accept, "Close this window.")
    dlg.btn_close.setAutoDefault(False)
    row.addWidget(dlg.btn_close)
    return row


def _others() -> List[dict]:
    """Everyone but you (people who left are marked so)."""
    me = users.current()
    return [p for p in labadmin.people() if p["name"] != me]


# ============================================================ the Admin window
class AdminDialog(QDialog):
    """The Admin's choices. Needs the door open (labadmin.require)."""

    def __init__(self, parent=None, style: Optional[dict] = None) -> None:
        me = labadmin.require()
        super().__init__(parent)
        from .setup import BigChoice
        self.style_ = dict(style or {})
        self.setWindowTitle(f"{TITLE} - {me}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        self.lbl_top = W.wrapped_label(
            f"You are {me} ({users.role_label(me)}). {labadmin.PRIVACY_LINE}", muted=True)
        tip(self.lbl_top, "PeterPiper does not lock away or encrypt anyone's results: they "
            "are normal files that Excel and Prism open. Passwords keep people out of each "
            "other's PeterPiper profiles; who can read the files is decided by who may open "
            "the folder (the computer's or the server's own permissions).",
            title="What the password does")
        lay.addWidget(self.lbl_top)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.buttons: Dict[str, QWidget] = {}
        choices = (
            ("view", "Look at someone's analyses",
             "View only - make and save graphs from their movies", self._view,
             "Open another person's list of analyses to look, tick movies, make graphs and "
             "save them into your own folder. Nothing of theirs is changed."),
            ("left", "Someone left the lab",
             "Take a name off the start list, hand their analyses on", self._left,
             "Mark a person as 'left': their name leaves the start list, everything of "
             "theirs is kept. Their analyses can be handed to someone else. Can be undone."),
            ("overview", "Lab overview",
             "Who analysed what and when, space used, back-ups", self._overview,
             "One table: each person's movies analysed, when they were last active, how "
             "much space their PeterPiper data uses, movies that are missing, and who has "
             "no back-up."),
            ("share", "Share with everyone",
             "Give everyone your settings, taught movies, Prism templates", self._share,
             "Copy saved settings and Prism style templates from your profile to every "
             "person. Nothing of theirs is replaced."),
            ("backup", "Back up the lab",
             "One zip of everyone's settings, or reset a password", self._backup,
             "Write every person's settings and lists of analyses into one zip file (no "
             "movies, no result files, no passwords) - and reset a forgotten password."),
            ("settings", "Lab settings...",
             "The lab folder, the list of people and their roles", self._settings,
             "The lab's shared folder, who is on the lab list, who is Admin, and the lab's "
             "data folders."),
        )
        for i, (key, title, sub, fn, tip_text) in enumerate(choices):
            b = BigChoice(title, sub, fn, tip_text)
            self.buttons[key] = b
            grid.addWidget(b, i // 2, i % 2)
        lay.addLayout(grid)
        lay.addLayout(_close_row(self))
        # 4.4: wide enough for the longest line under a choice, whatever the text size
        # and the letters' width (on a Mac that line was shortened with '...' at 760)
        self.setMinimumWidth(max(760, 2 * max(b.whole_width() for b in self.buttons.values())
                                 + grid.spacing() + 32 + 8))

    def _run(self, make) -> None:
        try:
            make().exec()
        except PermissionError as exc:
            QMessageBox.warning(self, TITLE, str(exc))

    def _view(self) -> None:
        self._run(lambda: ViewPickDialog(self, self.style_))

    def _left(self) -> None:
        self._run(lambda: LeftDialog(self))

    def _overview(self) -> None:
        self._run(lambda: OverviewDialog(self))

    def _share(self) -> None:
        self._run(lambda: ShareDialog(self))

    def _backup(self) -> None:
        self._run(lambda: BackupDialog(self))

    def _settings(self) -> None:
        from .userdlg import LabSettingsDialog
        self._run(lambda: LabSettingsDialog(self, labadmin.require()))


# ================================================== look at someone's analyses
class ViewPickDialog(QDialog):
    """Whose analyses? Then the Compare window in view mode."""

    def __init__(self, parent=None, style: Optional[dict] = None) -> None:
        labadmin.require()
        super().__init__(parent)
        self.style_ = dict(style or {})
        self.setWindowTitle("Look at someone's analyses")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        lay.addWidget(W.wrapped_label(
            "You see their list of analyses as they see it, and can tick movies, make "
            "graphs, star them and save graphs, tables and Prism files into YOUR folder. "
            "View only: nothing of theirs is changed, moved or deleted.", muted=True))
        self.cmb = _person_combo(_others(), "Whose analyses to look at. People who left "
                                            "the lab are in the list too.")
        self.cmb.currentIndexChanged.connect(lambda _i: self._show())
        row = W.row(QLabel("Person"), self.cmb)
        row.layout().addStretch(1)
        lay.addWidget(row)
        self.lbl = W.wrapped_label("", muted=True)
        lay.addWidget(self.lbl)
        self.btn_open = W.button("Open (view only)", self._open,
                                 "Open this person's analyses in the Compare window. A "
                                 "banner at its top says whose they are.", strong=True)
        lay.addLayout(_close_row(self, self.btn_open))
        self.setMinimumWidth(560)
        self._show()

    def person(self) -> Optional[str]:
        return self.cmb.currentData()

    def _show(self) -> None:
        p = self.person()
        self.btn_open.setEnabled(bool(p))
        if not p:
            self.lbl.setText("There is nobody else here yet.")
            return
        c = labadmin.quick_counts(p)
        when = labadmin.day_text(c["last"])
        self.lbl.setText(
            (f"{c['movies']} movie{'' if c['movies'] == 1 else 's'} analysed"
             + (f", last on {when}." if when else "."))
            if c["movies"] else f"{p} has no saved analyses yet.")

    def _open(self) -> None:
        p = self.person()
        if not p:
            return
        try:
            open_view_window(self, p, self.style_)
        except (PermissionError, ValueError) as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))


# ======================================================== someone left the lab
class LeftDialog(QDialog):
    def __init__(self, parent=None) -> None:
        labadmin.require()
        super().__init__(parent)
        self.setWindowTitle("Someone left the lab")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        lay.addWidget(W.wrapped_label(
            "Mark as left: the name leaves the start list. Nothing is deleted - their "
            "settings, analyses and results stay where they are, and you can still look at "
            "their analyses. 'Is back' undoes it.", muted=True))
        self.cmb = QComboBox()
        self.cmb.setMinimumWidth(300)
        self.cmb.setToolTip("The person who left (or came back).")
        self.cmb.currentIndexChanged.connect(lambda _i: self._show())
        row = W.row(QLabel("Person"), self.cmb)
        row.layout().addStretch(1)
        lay.addWidget(row)
        self.lbl_state = W.wrapped_label("")
        lay.addWidget(self.lbl_state)
        self.btn_left = W.button("Mark as left", self._mark_left, "")
        self.btn_back = W.button("Is back", self._mark_back, "")
        r2 = W.row(self.btn_left, self.btn_back)
        r2.layout().addStretch(1)
        lay.addWidget(r2)
        box = QGroupBox("Hand their analyses to someone")
        bl = QVBoxLayout(box)
        bl.addWidget(W.wrapped_label(
            "Their list of analyses is added to another person's list, so that person "
            "finds them in Compare and can carry on. No file is moved, and every analysis "
            "still says who made it.", muted=True))
        self.cmb_to = QComboBox()
        self.cmb_to.setMinimumWidth(240)
        self.cmb_to.setToolTip("Who gets the list of analyses (a person on the start list).")
        self.btn_hand = W.button("Hand over", self._hand, "")
        r3 = W.row(QLabel("Give to"), self.cmb_to, self.btn_hand)
        r3.layout().addStretch(1)
        bl.addWidget(r3)
        lay.addWidget(box)
        self.lbl_note = W.wrapped_label("")
        self.lbl_note.setProperty("role", "ok")
        lay.addWidget(self.lbl_note)
        lay.addLayout(_close_row(self))
        self.setMinimumWidth(600)
        self._fill()

    def person(self) -> Optional[str]:
        return self.cmb.currentData()

    def select(self, name: str) -> None:
        i = self.cmb.findData(name)
        if i >= 0:
            self.cmb.setCurrentIndex(i)

    def _fill(self, keep: Optional[str] = None) -> None:
        keep = keep or self.person()
        self.cmb.blockSignals(True)
        self.cmb.clear()
        for p in _others():
            self.cmb.addItem(p["text"], p["name"])
        i = self.cmb.findData(keep)
        self.cmb.setCurrentIndex(max(0, i) if self.cmb.count() else -1)
        self.cmb.blockSignals(False)
        self._show()

    def _show(self) -> None:
        p = self.person()
        was_to = self.cmb_to.currentData()
        self.cmb_to.clear()
        for u in users.list_users():
            if u != p:
                self.cmb_to.addItem(u, u)
        if was_to and self.cmb_to.findData(was_to) >= 0:
            self.cmb_to.setCurrentIndex(self.cmb_to.findData(was_to))
        if not p:
            self.lbl_state.setText("There is nobody else here yet.")
            for b in (self.btn_left, self.btn_back, self.btn_hand):
                b.setEnabled(False)
            return
        here = p in users.list_users()
        left = users.left_users().get(p)
        why = labadmin.can_leave(p) if here else ""
        text = "On the start list." if here else "Not on the start list (nothing deleted)."
        if not here and left:
            when = labadmin.day_text(str(left.get("when") or ""))
            text = "Left the lab" + (f" - marked on {when}" if when else "") + \
                (f" by {left['by']}" if left.get("by") else "") + ". Everything is kept."
        h = users.handed_over().get(p)
        if h:
            text += f" Their analyses were handed to {h['to']}."
        if here and why:
            text += f" {why}"
        self.lbl_state.setText(text)
        self.btn_left.setEnabled(here and not why)
        self.btn_left.setToolTip(
            why or ("Already off the start list." if not here else
                    f"{p}'s name leaves the start list. Everything of theirs is kept; you "
                    "can still look at their analyses. 'Is back' undoes it."))
        self.btn_back.setEnabled(not here)
        self.btn_back.setToolTip(f"{p} is on the start list again, with everything as they "
                                 "left it." if not here else "Still on the start list.")
        c = labadmin.quick_counts(p)
        can = bool(c["analyses"]) and self.cmb_to.count() > 0
        self.btn_hand.setEnabled(can)
        self.btn_hand.setToolTip(
            f"Add {p}'s {c['movies']} analysed movie{'' if c['movies'] == 1 else 's'} to the "
            "chosen person's list. No file is moved." if can else
            (f"{p} has no saved analyses to hand over." if not c["analyses"] else
             "There is nobody on the start list to give them to."))

    def _do(self, fn, done: str) -> bool:
        p = self.person()
        try:
            fn()
        except (ValueError, OSError, PermissionError) as exc:
            self.lbl_note.setProperty("role", "warn")
            self.lbl_note.setText(f"Not done: {error_text(exc) if isinstance(exc, OSError) else exc}")
            self._restyle()
            return False
        self.lbl_note.setProperty("role", "ok")
        self.lbl_note.setText(done)
        self._restyle()
        self._fill(p)
        return True

    def _restyle(self) -> None:
        self.lbl_note.style().unpolish(self.lbl_note)
        self.lbl_note.style().polish(self.lbl_note)

    def _mark_left(self) -> None:
        p = self.person()
        if not p or QMessageBox.question(
                self, self.windowTitle(),
                f"Mark {p} as having left the lab?\n\n{p}'s name leaves the start list. "
                "Nothing is deleted, and 'Is back' undoes it.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._do(lambda: labadmin.mark_left(p),
                 f"{p} is marked as left: off the start list, everything kept.")

    def _mark_back(self) -> None:
        p = self.person()
        if p:
            self._do(lambda: labadmin.mark_back(p), f"{p} is back on the start list.")

    def _hand(self) -> None:
        p, to = self.person(), self.cmb_to.currentData()
        if not p or not to or QMessageBox.question(
                self, self.windowTitle(),
                f"Add {p}'s list of analyses to {to}'s list?\n\nNo file is moved or "
                f"changed. {to} then finds these movies in Compare, marked as {p}'s.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        got: dict = {}
        self._do(lambda: got.update(labadmin.hand_over(p, to)), "")
        if got:
            n = got.get("movies", 0)
            self.lbl_note.setText(
                f"{to} now also has {p}'s analyses: {n} movie{'' if n == 1 else 's'} added "
                f"to their list." if got.get("runs") else
                f"{to} already had all of {p}'s analyses in their list.")


# ================================================================ lab overview
class _Row(QTreeWidgetItem):
    def __lt__(self, other) -> bool:
        c = self.treeWidget().sortColumn() if self.treeWidget() else 0
        a, b = self.data(c, Qt.UserRole), other.data(c, Qt.UserRole)
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


class OverviewDialog(QDialog):
    HEAD = ["Name", "Role", "Movies analysed", "Last active", "Space used",
            "Movies not found", "Back-up"]
    TIPS = ["The person. People who left the lab are listed too.",
            "User or Admin.",
            "How many different movies this person analysed and saved (hover a number for "
            "how many saved analyses that is).",
            "The day of their newest saved analysis.",
            "The space their PeterPiper data takes: their profile (settings, lists) plus "
            "their results folders next to the movies. Movies are not counted.",
            "Analysed movies whose .nd2 file is no longer where it was (moved, deleted, or "
            "its drive is not plugged in).",
            "Whether this person set a back-up or a second copy on this computer (Storage "
            "& cloud, 'Keep in step', or the lab folder)."]

    def __init__(self, parent=None, start: bool = True) -> None:
        labadmin.require()
        super().__init__(parent)
        self.setWindowTitle("Lab overview")
        self.rows: List[dict] = []
        self._box: dict = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        lay.addWidget(W.wrapped_label(
            "One row per person. Click a column title to sort; hover a number for more. "
            "PeterPiper only looks - nothing is changed.", muted=True))
        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(self.HEAD))
        self.tree.setHeaderLabels(self.HEAD)
        for c, t in enumerate(self.TIPS):
            self.tree.headerItem().setToolTip(c, t)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSortingEnabled(True)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        hdr = self.tree.header()
        hdr.setStretchLastSection(False)
        for c in range(len(self.HEAD)):
            hdr.setSectionResizeMode(c, QHeaderView.Stretch if c in (0, 6)
                                     else QHeaderView.ResizeToContents)
        self.tree.sortByColumn(0, Qt.AscendingOrder)
        lay.addWidget(self.tree, 1)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setVisible(False)                 # shown only while the table is made
        lay.addWidget(self.bar)
        self.lbl = W.wrapped_label("", muted=True)
        lay.addWidget(self.lbl)
        self.btn_again = W.button("Look again", self.start,
                                  "Work the table out again (after something changed, or a "
                                  "drive was plugged in).")
        self.btn_save = W.button("Save as Excel...", self._save,
                                 "The table as an Excel file (never over an existing file).")
        lay.addLayout(_close_row(self, self.btn_again, self.btn_save))
        self.resize(1000, 600)
        self._timer = QTimer(self)
        self._timer.setInterval(80)
        self._timer.timeout.connect(self._poll)
        if start:
            self.start()

    # ..................................................... the work (background)
    def start(self) -> None:
        """Work the table out in a background thread (drives may be slow)."""
        if self._box.get("running"):
            return
        box = self._box = {"running": True, "prog": (0.0, "Starting…"), "rows": None,
                           "error": None}

        def progress(fraction, text=""):
            box["prog"] = (fraction, text)
            return not box.get("stop")

        def work() -> None:
            try:
                box["rows"] = labadmin.overview(progress)
            except Exception as exc:                               # noqa: BLE001
                box["error"] = exc
            finally:
                box["running"] = False
        self.btn_again.setEnabled(False)
        self.btn_save.setEnabled(False)
        self.bar.setVisible(True)
        threading.Thread(target=work, daemon=True, name="PeterPiper lab overview").start()
        self._timer.start()

    def _poll(self) -> None:
        box = self._box
        f, text = box.get("prog") or (0.0, "")
        self.bar.setValue(int(100 * float(f or 0)))
        if box.get("running"):
            self.lbl.setText(text)
            return
        self._timer.stop()
        self.bar.setVisible(False)
        self.btn_again.setEnabled(True)
        if box.get("error") is not None:
            self.lbl.setText(f"The overview could not be made: {box['error']}")
            return
        self.show_rows(box.get("rows") or [])

    def wait(self, timeout: float = 120.0) -> bool:
        """For scripts and tests: until the table is there."""
        import time
        from PySide6.QtWidgets import QApplication
        t0 = time.perf_counter()
        while self._box.get("running") and time.perf_counter() - t0 < timeout:
            QApplication.processEvents()
            time.sleep(0.01)
        self._poll()
        return not self._box.get("running")

    def done(self, r: int) -> None:
        self._box["stop"] = True
        self._timer.stop()
        super().done(r)

    # ..................................................................... table
    @staticmethod
    def _backup_cell(r: dict) -> str:
        """Short enough for its column: one kind is named, several are counted (the
        hover and the Excel table name them all)."""
        if not r["backup"]:
            return "None set"
        kinds = [k for k in str(r["backup_text"]).split(", ") if k]
        return f"Yes - {kinds[0]}" if len(kinds) == 1 else f"Yes - {len(kinds)} kinds"

    def show_rows(self, rows: List[dict]) -> None:
        from . import theme as TH
        dim = QBrush(QColor(TH.current().muted))
        warn = QBrush(QColor(TH.current().warn))
        self.rows = list(rows)
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        for r in rows:
            gone = {"left": "  (left the lab)", "removed": "  (not on the start list)"}.get(
                r["state"], "")
            it = _Row([r["name"] + gone, r["role"], str(r["movies"]),
                       labadmin.day_text(r["last"]) or "never",
                       labadmin.size_text(r["bytes"]),
                       str(r["missing_movies"]) if r["missing_movies"] else "none",
                       self._backup_cell(r)])
            for c, v in enumerate((r["name"].lower(), r["role"], r["movies"], r["last"],
                                   r["bytes"], r["missing_movies"], int(r["backup"]))):
                it.setData(c, Qt.UserRole, v)
            for c in (2, 4, 5):
                it.setTextAlignment(c, int(Qt.AlignRight | Qt.AlignVCenter))
            it.setToolTip(2, f"{r['analyses']} saved analys{'is' if r['analyses'] == 1 else 'es'}"
                             f" of {r['movies']} movie{'' if r['movies'] == 1 else 's'}.")
            it.setToolTip(4, f"Profile: {labadmin.size_text(r['profile_bytes'])}. Results "
                             f"folders: {labadmin.size_text(r['results_bytes'])}.")
            it.setToolTip(5, (f"{r['missing_movies']} analysed movie(s) whose .nd2 file was "
                              "not found." if r["missing_movies"] else "Every movie was found.")
                          + (f" {r['missing_files']} saved analysis file(s) were not found "
                             "either." if r["missing_files"] else ""))
            it.setToolTip(6, r["backup_text"] or "No back-up folder, no second copy and no "
                                                 "'Keep in step' folder set on this computer.")
            if r["state"]:
                for c in range(len(self.HEAD)):
                    it.setForeground(c, dim)
            if r["missing_movies"]:
                it.setForeground(5, warn)
            if not r["backup"] and not r["state"]:
                it.setForeground(6, warn)
            self.tree.addTopLevelItem(it)
        self.tree.setSortingEnabled(True)
        n = len(rows)
        no_backup = sum(1 for r in rows if not r["backup"] and not r["state"])
        self.lbl.setText(f"{n} {'person' if n == 1 else 'people'}"
                         + (f" - {no_backup} without a back-up or second copy."
                            if no_backup else " - everyone has a back-up or second copy."))
        self.btn_save.setEnabled(bool(rows))

    def save_to(self, path) -> str:
        from .. import compare as C
        return C._write_xlsx(Path(path), [("Lab overview",                # noqa: SLF001
                                           labadmin.overview_rows(self.rows))])

    def _save(self) -> None:
        from datetime import date
        path, _f = QFileDialog.getSaveFileName(
            self, "Save the lab overview",
            str(Path.home() / f"PeterPiper lab overview {date.today():%Y-%m-%d}.xlsx"),
            "Excel table (*.xlsx)", options=QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            used = self.save_to(path)
        except (OSError, ValueError) as exc:
            self.lbl.setText(f"Not saved: {error_text(exc)}")
            return
        self.lbl.setText(f"Saved: {plain_path(used)}")


# ========================================================= share with everyone
class ShareDialog(QDialog):
    def __init__(self, parent=None) -> None:
        me = labadmin.require()
        super().__init__(parent)
        self.setWindowTitle("Share with everyone")
        self.result: dict = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        to = labadmin.share_targets()
        lay.addWidget(W.wrapped_label(
            "Tick what everyone should have. Each person gets a copy in their own profile. "
            "Nothing of theirs is replaced or removed: where they already have a file of "
            "that name, yours is added next to it as '… (shared)'.", muted=True))
        self.lbl_to = W.wrapped_label(
            (f"To {len(to)} {'person' if len(to) == 1 else 'people'}: " + ", ".join(to))
            if to else "There is nobody else on the start list yet.")
        tip(self.lbl_to, "Everyone on the start list except you. People who left the lab "
                         "get nothing.", title="Everyone")
        lay.addWidget(self.lbl_to)
        cols = QHBoxLayout()
        cols.setSpacing(10)
        self.lists: Dict[str, QListWidget] = {}
        for kind in labadmin.SHARE_KINDS:               # a new category shows up by itself
            box = QGroupBox(kind.title)
            bl = QVBoxLayout(box)
            bl.setContentsMargins(8, 6, 8, 8)
            lst = QListWidget()
            lst.setMinimumHeight(150)
            lst.setToolTip(kind.hint + " Tick the ones to give.")
            for p in labadmin.share_items(kind.key, me):
                it = QListWidgetItem(p.stem)
                it.setData(Qt.UserRole, p.name)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Unchecked)
                it.setToolTip(plain_path(p))
                lst.addItem(it)
            if not lst.count():
                it = QListWidgetItem(f"(you have no {kind.title.lower()} yet)")
                it.setFlags(Qt.NoItemFlags)
                lst.addItem(it)
            lst.itemChanged.connect(lambda _it: self._update())
            self.lists[kind.key] = lst
            bl.addWidget(lst)
            b = W.button("Tick all", lambda _=False, k=kind.key: self.tick_all(k),
                         f"Tick every one of your {kind.title.lower()}.")
            b.setAutoDefault(False)
            r = W.row(b)
            r.layout().addStretch(1)
            bl.addWidget(r)
            cols.addWidget(box, 1)
        lay.addLayout(cols, 1)
        self.lbl_note = W.wrapped_label("")
        lay.addWidget(self.lbl_note)
        self.btn_give = W.button("Give to everyone", self.give,
                                 "Copy the ticked things into every person's profile.",
                                 strong=True)
        lay.addLayout(_close_row(self, self.btn_give))
        self.setMinimumWidth(940)
        self._update()

    def ticked(self) -> Dict[str, List[str]]:
        out: Dict[str, List[str]] = {}
        for key, lst in self.lists.items():
            names = [str(lst.item(i).data(Qt.UserRole)) for i in range(lst.count())
                     if lst.item(i).flags() & Qt.ItemIsUserCheckable
                     and lst.item(i).checkState() == Qt.Checked]
            if names:
                out[key] = names
        return out

    def tick_all(self, key: str, on: bool = True) -> None:
        lst = self.lists[key]
        for i in range(lst.count()):
            if lst.item(i).flags() & Qt.ItemIsUserCheckable:
                lst.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _update(self) -> None:
        n = sum(len(v) for v in self.ticked().values())
        ok = bool(n) and bool(labadmin.share_targets())
        self.btn_give.setEnabled(ok)
        self.btn_give.setToolTip(
            f"Copy the {n} ticked thing{'' if n == 1 else 's'} into every person's profile. "
            "Nothing of theirs is replaced." if ok else
            ("Tick something first." if labadmin.share_targets() else
             "There is nobody else on the start list."))

    def give(self) -> None:
        try:
            self.result = labadmin.give(self.ticked())
        except (PermissionError, ValueError, OSError) as exc:
            self.lbl_note.setText(f"Not given: {exc}")
            return
        self.lbl_note.setText(labadmin.give_summary(self.result))


# ============================================================ back up the lab
class BackupDialog(QDialog):
    def __init__(self, parent=None) -> None:
        labadmin.require()
        super().__init__(parent)
        self.setWindowTitle("Back up the lab")
        self.task = None
        self.last_zip = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        b1 = QGroupBox("One zip of everyone's settings")
        l1 = QVBoxLayout(b1)
        l1.addWidget(W.wrapped_label(
            "Every person's settings, saved settings, Prism templates and LIST of analyses "
            "in one zip file. Not in it: the movies, the result files (they stay next to "
            "the movies) and passwords. An existing file is never replaced.", muted=True))
        self.btn_zip = W.button("Make one zip...", self._zip,
                                "Choose where the zip goes; it is written in the background.",
                                strong=True)
        r1 = W.row(self.btn_zip)
        r1.layout().addStretch(1)
        l1.addWidget(r1)
        self.lbl_zip = QLabel("")
        self.lbl_zip.setTextFormat(Qt.RichText)
        self.lbl_zip.setWordWrap(True)
        self.lbl_zip.linkActivated.connect(lambda _l: W.reveal(self.last_zip))
        l1.addWidget(self.lbl_zip)
        lay.addWidget(b1)
        b2 = QGroupBox("Reset a forgotten password")
        l2 = QVBoxLayout(b2)
        l2.addWidget(W.wrapped_label(
            "The person then has no password and sets a new one themselves ('Who is using "
            "it?' > More > Password...). Nothing else of theirs changes.", muted=True))
        self.cmb = QComboBox()
        self.cmb.setMinimumWidth(260)
        self.cmb.setToolTip("People who have a password.")
        self.btn_reset = W.button("Reset password...", self._reset, "")
        r2 = W.row(QLabel("Person"), self.cmb, self.btn_reset)
        r2.layout().addStretch(1)
        l2.addWidget(r2)
        self.lbl_pw = W.wrapped_label("")
        l2.addWidget(self.lbl_pw)
        lay.addWidget(b2)
        lay.addLayout(_close_row(self))
        self.setMinimumWidth(620)
        self._fill()

    # ......................................................................... zip
    def _zip(self) -> None:
        path, _f = QFileDialog.getSaveFileName(
            self, "Where should the lab's back-up go?",
            str(Path.home() / labadmin.backup_name()), "Zip file (*.zip)",
            options=QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        if not path.lower().endswith(".zip"):
            path += ".zip"
        self.make_zip(path)

    def make_zip(self, path):
        """Write the lab's back-up in a background job; returns the task."""
        from .. import tasks as TK
        TK.qt_bridge()                         # the end is heard in the window thread
        labadmin.require()

        def fn(report, _cancelled):
            return labadmin.backup_lab(path, lambda f, t="": report(f, detail=t or None))

        def done(t) -> None:
            try:
                self.btn_zip.setEnabled(True)
                if t.state == TK.DONE:
                    self.last_zip = str(t.result["path"])
                    n = len(t.result["people"])
                    self.lbl_zip.setText(
                        f"Saved: <b>{html.escape(Path(self.last_zip).name)}</b> - "
                        f"{n} {'person' if n == 1 else 'people'}, {t.result['files']} files "
                        "&nbsp; <a href='show'>Show in folder</a>")
                    self.lbl_zip.setToolTip(plain_path(self.last_zip))
                elif t.state == TK.FAILED:
                    self.lbl_zip.setText("The back-up could not be written: "
                                         + html.escape(str(t.error)))
            except RuntimeError:                 # this window is gone - the zip is written
                pass
        self.btn_zip.setEnabled(False)
        self.lbl_zip.setText("Writing the back-up in the background…")
        self.task = TK.center().submit("backup", "Lab back-up", fn, on_done=done,
                                       data={"folder": str(Path(path).parent)})
        return self.task

    def wait(self, timeout: float = 120.0) -> bool:
        """For scripts and tests: until the zip is written and said."""
        import time
        from PySide6.QtWidgets import QApplication
        t0 = time.perf_counter()
        while self.task is not None and not self.btn_zip.isEnabled() \
                and time.perf_counter() - t0 < timeout:
            QApplication.processEvents()
            time.sleep(0.01)
        return self.btn_zip.isEnabled()

    # .................................................................... password
    def _fill(self) -> None:
        self.cmb.clear()
        for p in _others():
            if users.has_password(p["name"]):
                self.cmb.addItem(p["text"], p["name"])
        has = self.cmb.count() > 0
        self.btn_reset.setEnabled(has)
        self.btn_reset.setToolTip("Take the chosen person's password away - asks once."
                                  if has else "Nobody else has a password.")
        if not has and not self.lbl_pw.text():
            self.lbl_pw.setText("Nobody else has a password.")

    def _reset(self) -> None:
        p = self.cmb.currentData()
        if not p or QMessageBox.question(
                self, self.windowTitle(),
                f"Reset {p}'s password?\n\n{p} then has no password and can set a new one. "
                "Nothing else of theirs changes.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            labadmin.reset_password(p)
        except (PermissionError, ValueError, OSError) as exc:
            self.lbl_pw.setText(f"Not reset: {exc}")
            return
        self.lbl_pw.setText(f"{p} has no password now - they can set a new one in 'Who is "
                            "using it?' (More > Password...).")
        self._fill()
