"""
4.4: the small windows of "Teach PeterPiper this kind of movie" (teach.py).

TeachDialog(window)   a name (pre-filled from the channel names; the dropdown lists
                      the kinds taught before - picking one replaces it), how the
                      cells are picked (the standard AUTO-DETECT or one of your
                      trained auto-detects that fits), what will be remembered in at
                      most 5 short lines, Save.  .saved = the teach.Kind written.
ManageDialog(window)  rename or delete a taught kind.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QInputDialog, QLabel,
                               QMessageBox, QPushButton, QVBoxLayout)

from .. import teach as TE
from ..safety import error_text
from . import widgets as W
from .tips import tip


class TeachDialog(QDialog):
    def __init__(self, win) -> None:
        super().__init__(win)
        self.win = win
        self.saved: Optional[TE.Kind] = None
        self.setWindowTitle("Teach PeterPiper this kind of movie")
        self.setMinimumWidth(540)
        s = win.settings
        self.channels = [str(c) for c in win.exp.channels]
        self.rules = [d for d in (s.track_rules or []) if isinstance(d, dict)]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        head = QLabel("<b>Remember how this movie was done</b> - for the next movie with "
                      "the same channels.")
        head.setTextFormat(Qt.RichText)
        head.setWordWrap(True)
        lay.addWidget(head)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Name"))
        self.cmb_name = QComboBox()
        self.cmb_name.setEditable(True)
        self.cmb_name.setInsertPolicy(QComboBox.NoInsert)
        try:
            self.kinds = TE.listing(self.channels)
        except Exception:                                          # noqa: BLE001
            self.kinds = []
        for k in self.kinds:
            self.cmb_name.addItem(k.name)
        self.cmb_name.setCurrentIndex(-1)
        self.cmb_name.setEditText(TE.default_name(self.rules))
        self.cmb_name.lineEdit().setMaxLength(60)
        tip(self.cmb_name, "The name you will pick under 'Do it like ...'. It is filled in "
                           "from the channel names; the list holds the kinds you taught "
                           "before - choose one of them to replace it with this movie.",
            "Name")
        self.cmb_name.editTextChanged.connect(self._refresh)
        row.addWidget(self.cmb_name, 1)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Pick cells"))
        self.cmb_det = QComboBox()
        self.cmb_det.addItem("The standard way (AUTO-DETECT)", "")
        try:
            from .. import detectors as DT
            dets = DT.listing(self.channels)
        except Exception:                                          # noqa: BLE001
            dets = []
        for d in dets:
            self.cmb_det.addItem(f"★  {d.name}", d.name)
        used = getattr(getattr(win, "_detector_used", None), "name", "") or \
            getattr((getattr(win, "_taught", None) or {}).get("detector"), "name", "")
        i = self.cmb_det.findData(used) if used else -1
        self.cmb_det.setCurrentIndex(i if i >= 0 else 0)
        tip(self.cmb_det, "How the cells are picked on the next movie: the standard "
                          "AUTO-DETECT, or one of your trained auto-detects that fits these "
                          "channels (Draw page > Load / more > Train auto-detect from my "
                          "runs...). The one used on this movie is chosen for you.",
            "Pick cells")
        self.cmb_det.currentIndexChanged.connect(self._refresh)
        row.addWidget(self.cmb_det, 1)
        lay.addLayout(row)

        self.lbl_sum = QLabel("")
        self.lbl_sum.setTextFormat(Qt.RichText)
        self.lbl_sum.setWordWrap(True)
        tip(self.lbl_sum, "What is kept for the next movie of this kind. Nothing is used by "
                          "itself: only when you pick it under 'Do it like ...' (Draw page).",
            "What will be remembered")
        lay.addWidget(self.lbl_sum)
        self.lbl_note = W.wrapped_label("", muted=True)
        lay.addWidget(self.lbl_note)

        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setAutoDefault(False)
        self.btn_cancel.clicked.connect(self.reject)
        tip(self.btn_cancel, "Close without remembering anything.", "Cancel")
        row.addWidget(self.btn_cancel)
        self.btn_save = QPushButton("Save")
        self.btn_save.setProperty("primary", True)
        self.btn_save.setMinimumHeight(34)
        self.btn_save.setMinimumWidth(140)
        self.btn_save.clicked.connect(self._save)
        tip(self.btn_save, "Remember this kind of movie under the name above.", "Save")
        row.addWidget(self.btn_save)
        lay.addLayout(row)
        self._refresh()

    # ----------------------------------------------------------------- state
    def name(self) -> str:
        return self.cmb_name.currentText().strip()

    def detector(self) -> str:
        return str(self.cmb_det.currentData() or "")

    def _counts(self) -> tuple:
        w = self.win
        comp = next(iter(w.rules), "nucleus")
        live = w._live(comp)
        return len(live), len(w.excl.get(comp, set()) & set(live))

    def lines(self) -> list:
        w = self.win
        n, n_out = self._counts()
        return TE.summary(self.rules, self.detector(), getattr(w, "_outline_steps", None),
                          str(getattr(w, "_bg_kind", "") or ""), w.settings, n, n_out)

    def _refresh(self, *_a) -> None:
        self.lbl_sum.setText("<br>".join("•  " + ln.replace("<", "&lt;") for ln in self.lines()))
        name = self.name()
        old = next((k for k in self.kinds if k.name.lower() == name.lower()), None)
        self.lbl_note.setText(f"'{old.name}' is there already - Save replaces it with this "
                              f"movie." if old is not None else
                              "Used only when you pick it under 'Do it like ...'.")
        self.btn_save.setText("Replace" if old is not None else "Save")
        self.btn_save.setEnabled(bool(name) and bool(self.rules))

    def _save(self) -> None:
        w = self.win
        n, n_out = self._counts()
        name = self.name()
        old = next((k for k in self.kinds if k.name.lower() == name.lower()), None)
        try:
            if old is not None and TE.safe_name(old.name) != TE.safe_name(name):
                TE.delete(old.name)
            self.saved = TE.save(old.name if old is not None else name, w.settings,
                                 self.channels, detector=self.detector(),
                                 outline_steps=getattr(w, "_outline_steps", None),
                                 background=str(getattr(w, "_bg_kind", "") or ""),
                                 n_cells=n, n_out=n_out)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Teach PeterPiper this kind of movie", error_text(e))
            return
        self.accept()


class ManageDialog(QDialog):
    """Rename or delete a taught kind."""

    def __init__(self, win) -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Kinds of movie you taught")
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        self.cmb = QComboBox()
        tip(self.cmb, "The kinds of movie you taught PeterPiper.", "Taught kinds")
        self.cmb.currentIndexChanged.connect(self._show)
        lay.addWidget(self.cmb)
        self.lbl = W.wrapped_label("", muted=True)
        lay.addWidget(self.lbl)
        row = QHBoxLayout()
        self.btn_rename = QPushButton("Rename ...")
        self.btn_rename.setAutoDefault(False)
        self.btn_rename.clicked.connect(self._rename)
        tip(self.btn_rename, "Give this kind another name.", "Rename")
        self.btn_delete = QPushButton("Delete")
        self.btn_delete.setAutoDefault(False)
        self.btn_delete.clicked.connect(self._delete)
        tip(self.btn_delete, "Forget this kind (movies already analysed are not touched).",
            "Delete")
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.accept)
        tip(self.btn_close, "Close this window.", "Close")
        row.addWidget(self.btn_rename)
        row.addWidget(self.btn_delete)
        row.addStretch(1)
        row.addWidget(self.btn_close)
        lay.addLayout(row)
        self._fill()

    def _fill(self, keep: str = "") -> None:
        self.cmb.blockSignals(True)
        self.cmb.clear()
        try:
            self.kinds = TE.listing(list(self.win.exp.channels))
        except Exception:                                          # noqa: BLE001
            self.kinds = []
        for k in self.kinds:
            self.cmb.addItem(k.name)
        i = self.cmb.findText(keep) if keep else 0
        self.cmb.setCurrentIndex(max(0, i))
        self.cmb.blockSignals(False)
        self._show()

    def current(self) -> Optional[TE.Kind]:
        i = self.cmb.currentIndex()
        return self.kinds[i] if 0 <= i < len(self.kinds) else None

    def _show(self, *_a) -> None:
        k = self.current()
        self.lbl.setText((k.describe() + ".") if k is not None else "Nothing taught yet.")
        self.btn_rename.setEnabled(k is not None)
        self.btn_delete.setEnabled(k is not None)

    def _rename(self) -> None:
        k = self.current()
        if k is None:
            return
        new, ok = QInputDialog.getText(self, "Rename", "New name:", text=k.name)
        if not ok or not new.strip() or new.strip() == k.name:
            return
        try:
            TE.rename(k.name, new.strip())
        except FileExistsError:
            QMessageBox.warning(self, "Rename", f"'{new.strip()}' is there already - choose "
                                                f"another name.")
            return
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Rename", error_text(e))
            return
        self._fill(new.strip())

    def _delete(self) -> None:
        k = self.current()
        if k is None:
            return
        if QMessageBox.question(self, "Delete", f"Forget '{k.name}'? Movies you already "
                                                f"analysed are not touched.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) \
                != QMessageBox.Yes:
            return
        TE.delete(k.name)
        self._fill()
