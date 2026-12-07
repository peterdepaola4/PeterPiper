"""
The Addons window (PeterPiper 4.5): what was added, and 'Add an addon...'.

    AddonsDialog(parent)       the list: each addon with Open / Read me / Remove
    ReadmeDialog(parent, row)  an addon's Read me, shown as text

One row per addon: its name and version, one line under it (what it is - or why
it does not run: 'changed since you added it', 'It could not start: ...'), and
three buttons. Adding asks once, in the window itself (no extra message box):
an addon is a program, so the person is told so before anything is copied.
Removing takes two clicks. The logic is addons.py; this file only shows it.

Tests replace `choose_folder` (the folder picker).
"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QTextBrowser, QVBoxLayout, QWidget)

from .. import addons as AD
from .. import platforms
from . import theme as TH
from . import widgets as W

INTRO = ("An addon is one folder with its own scripts and a Read me. It is a program: add "
         "only addons from someone you trust.")
EMPTY = "Nothing added yet."
TRUST = ("It is a program: it can do on this computer what PeterPiper can. Add it only if "
         "you trust where it came from.")
BIN = platforms.trash_name()


def choose_folder(parent) -> str:
    """The folder picker (tests replace it)."""
    return QFileDialog.getExistingDirectory(parent, "Choose the addon's folder")


class ReadmeDialog(QDialog):
    def __init__(self, parent, row: dict) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{row.get('name', 'Addon')} - Read me")
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 12)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(False)       # nothing opens by a click in here
        self.view.setOpenLinks(False)
        text = AD.readme_text(row["id"])
        if str(row.get("readme") or "").lower().endswith(".md"):
            self.view.setMarkdown(text)
        else:
            self.view.setPlainText(text)
        lay.addWidget(self.view, 1)
        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(W.button("Close", self.accept, "Close this window."))
        lay.addLayout(foot)
        self.resize(720, 560)


class AddonsDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Addons")
        self.setModal(True)
        self.opened = None                          # the addon window 'Open' made
        self.open_id = ""                           # ... and whose it is
        self._pending: Optional[dict] = None        # {src, manifest, old} waiting for a yes
        self._asked_remove = ""                     # the id whose Remove was clicked once
        t = TH.current()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 16, 22, 14)
        lay.setSpacing(10)
        lay.addWidget(W.wrapped_label(INTRO, muted=True))
        self.box = QWidget()
        self.box_lay = QVBoxLayout(self.box)
        self.box_lay.setContentsMargins(0, 0, 0, 0)
        self.box_lay.setSpacing(8)
        lay.addWidget(self.box, 1)
        # the one question, asked in the window itself
        self.ask = QFrame()
        self.ask.setObjectName("addonAsk")
        self.ask.setStyleSheet(f"QFrame#addonAsk{{border:1px solid {t.border};"
                               f"border-radius:6px;}}")
        al = QVBoxLayout(self.ask)
        al.setContentsMargins(12, 10, 12, 10)
        al.setSpacing(6)
        self.lbl_ask = QLabel("")
        self.lbl_ask.setStyleSheet("font-weight:600;")
        self.lbl_ask.setWordWrap(True)
        al.addWidget(self.lbl_ask)
        al.addWidget(W.wrapped_label(TRUST, muted=True))
        arow = QHBoxLayout()
        arow.addStretch(1)
        self.btn_no = W.button("Not now", self._ask_no, "Nothing is added.")
        self.btn_yes = W.button("Add it", self._ask_yes,
                                "Copy the folder into PeterPiper's own Addons folder and "
                                "start it.", strong=True)
        arow.addWidget(self.btn_no)
        arow.addWidget(self.btn_yes)
        al.addLayout(arow)
        self.ask.hide()
        lay.addWidget(self.ask)
        self.lbl_msg = W.wrapped_label("")
        self.lbl_msg.hide()
        lay.addWidget(self.lbl_msg)
        foot = QHBoxLayout()
        self.btn_add = W.button("Add an addon…", self._add,
                                "Choose an addon's folder (the one with its addon.json). "
                                "It is copied into PeterPiper's own Addons folder; the folder "
                                "you choose is not changed.")
        foot.addWidget(self.btn_add)
        foot.addStretch(1)
        self.btn_close = W.button("Close", self.accept, "Close this window.")
        foot.addWidget(self.btn_close)
        lay.addLayout(foot)
        self.rows: List[dict] = []
        self.setMinimumWidth(760)
        self._fill()

    # ------------------------------------------------------------- the list
    def _fill(self) -> None:
        while self.box_lay.count():
            w = self.box_lay.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        t = TH.current()
        self.rows = []
        items = AD.listing()
        if not items:
            lb = QLabel(EMPTY)
            lb.setStyleSheet(f"color:{t.muted};")
            self.box_lay.addWidget(lb)
        for a in items:
            line = QFrame()
            hl = QHBoxLayout(line)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(8)
            left = QVBoxLayout()
            left.setSpacing(1)
            top = QHBoxLayout()
            top.setSpacing(8)
            name = QLabel(str(a.get("name") or a["id"]))
            name.setStyleSheet("font-weight:600;")
            ver = QLabel(str(a.get("version") or ""))
            ver.setStyleSheet(f"color:{t.muted};")
            top.addWidget(name)
            top.addWidget(ver)
            name.setToolTip(self._hover(a))
            tag = None
            if a["state"] == AD.CHANGED:
                tag = QLabel(AD.CHANGED_WORDS)
                tag.setStyleSheet(f"color:{t.warn};")
                tag.setToolTip(self._hover(a))
                top.addWidget(tag)
            top.addStretch(1)
            left.addLayout(top)
            note = W.ElidedLabel(str(a.get("note") or ""), Qt.ElideRight)
            note.setStyleSheet(f"color:{t.warn if a['state'] != AD.OK else t.muted};")
            left.addWidget(note)
            hl.addLayout(left, 1)
            b_open = QPushButton("Open")
            b_open.setEnabled(bool(a["can_open"]))
            b_open.setToolTip("Open this addon's own window." if a["can_open"] else
                              "It has no window of its own." if a["state"] == AD.OK else
                              "It is not running.")
            b_open.clicked.connect(lambda _c=False, a=a: self._open(a))
            b_read = QPushButton("Read me")
            b_read.setToolTip("What this addon does, in its own words.")
            b_read.clicked.connect(lambda _c=False, a=a: self._readme(a))
            b_read.setEnabled(a["state"] != AD.MISSING)
            b_rem = QPushButton("Remove")
            b_rem.setToolTip(f"Stop this addon and put its folder into the {BIN}. What it "
                             f"kept for you stays. Click twice.")
            b_rem.clicked.connect(lambda _c=False, a=a, b=b_rem: self._remove(a, b))
            for b in (b_open, b_read, b_rem):
                b.setAutoDefault(False)
                hl.addWidget(b)
            self.box_lay.addWidget(line)
            self.rows.append(dict(a, w_name=name, w_note=note, w_tag=tag, b_open=b_open,
                                  b_read=b_read, b_remove=b_rem))
        self.box_lay.addStretch(1)

    @staticmethod
    def _hover(a: dict) -> str:
        """The hover text of a row's name: who made it, its licence, when it was added."""
        parts = []
        if a.get("author"):
            parts.append(f"By {a['author']}.")
        if a.get("licence"):
            parts.append(f"Licence: {a['licence']}.")
        if a.get("added"):
            parts.append(f"Added {str(a['added'])[:10]}.")
        if a["state"] == AD.CHANGED:
            parts.append("So it was not started. Remove it - or add it again, if the change "
                         "is yours.")
        return " ".join(p for p in parts if p)

    def say(self, text: str, bad: bool = False) -> None:
        t = TH.current()
        self.lbl_msg.setStyleSheet(f"color:{t.warn if bad else t.text};")
        self.lbl_msg.setText(text)
        self.lbl_msg.setVisible(bool(text))

    # ------------------------------------------------------------- add
    def _add(self) -> None:
        src = choose_folder(self)
        if src:
            self.offer(src)

    def offer(self, src: str) -> bool:
        """Read the chosen folder and ask the one question. False: not an addon."""
        self.say("")
        self.ask.hide()
        self._pending = None
        try:
            m = AD.read_manifest(src)
            if AD.too_old(m["needs"]):
                raise AD.AddonError(f"It needs PeterPiper {m['needs']} or newer.")
        except AD.AddonError as exc:
            self.say(str(exc), bad=True)
            return False
        old = AD.get(m["id"])
        self._pending = dict(src=src, manifest=m, old=old)
        if old is not None:
            self.lbl_ask.setText(f"Replace '{old.get('name')}' {old.get('version')} with "
                                 f"'{m['name']}' {m['version']}?")
            self.btn_yes.setText("Replace it")
        else:
            self.lbl_ask.setText(f"Add '{m['name']}' {m['version']}?")
            self.btn_yes.setText("Add it")
        self.ask.show()
        self.btn_yes.setFocus()
        return True

    def _ask_no(self) -> None:
        self._pending = None
        self.ask.hide()

    def _ask_yes(self) -> None:
        p, self._pending = self._pending, None
        self.ask.hide()
        if not p:
            return
        try:
            row = AD.add(p["src"])
        except AD.AddonError as exc:
            self.say(str(exc), bad=True)
            self._fill()
            return
        self._fill()
        if row.get("state") == AD.OK:
            self.say(f"'{row.get('name')}' is added and running.")
        else:
            self.say(f"'{row.get('name')}' is added. {row.get('note', '')}", bad=True)

    # ------------------------------------------------------------- a row's buttons
    def _open(self, a: dict) -> None:
        """The addon's own window. This window closes first: it is modal, and the
        addon's window is to be used beside PeterPiper."""
        self.open_id = a["id"]
        self.accept()
        self.opened = AD.open_addon(a["id"], self.parent())

    def _readme(self, a: dict) -> None:
        ReadmeDialog(self, a).exec()

    def _remove(self, a: dict, b: QPushButton) -> None:
        if self._asked_remove != a["id"]:
            self._asked_remove = a["id"]
            for r in self.rows:                         # only one row asks at a time
                r["b_remove"].setText("Remove")
            b.setText("Really remove?")
            return
        self._asked_remove = ""
        AD.remove(a["id"])
        self._fill()
        self.say(f"'{a.get('name')}' is removed (its folder is in the {BIN}).")


def open_addons(parent=None):
    """Show the Addons window; returns the addon window 'Open' made (or None)."""
    d = AddonsDialog(parent)
    d.exec()
    return d.opened
