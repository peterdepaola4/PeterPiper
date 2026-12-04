"""
PeterPiper 4.4: the first-time guide of the analysis window.

A small card - 'First time here?   Step 2 of 4' - with at most three short numbered
steps for the page that is shown, and two buttons: 'Got it' (hides it on this page,
for this movie) and 'Don't show again'.

It shows by itself for a person's first SHOW_FOR movies, then never by itself. The
count is kept per user, in guide.json in the user's own folder (users.home(): where
settings.json is); it goes up once for every movie opened in the analysis window.
Help > 'Show the guide again' brings the card back for the movie that is open.

PETERPIPER_NO_GUIDE=1 (the tests): never by itself, and nothing is counted.

    movie_opened() -> bool      one more movie: True = show the guide by itself
    never_again()               'Don't show again'
    state() -> {"movies": n, "off": bool}
    steps(page, ...) -> [str]   the steps of a page, in plain words
    GuideCard(parent)           set_steps(page, steps);  signals got_it(), never()

The card is never in a layout: the window places it over a free part of itself (the
bottom of the side panel; the image's corner when the panel is full), so it cannot
move or resize anything and cannot cause a scroll bar.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton,
                               QVBoxLayout, QWidget)

from .tips import tip

SHOW_FOR = 3                    # the guide shows by itself for this many movies
FILE_NAME = "guide.json"
N_PAGES = 4
TITLE = "First time here?"


def disabled_by_env() -> bool:
    return str(os.environ.get("PETERPIPER_NO_GUIDE", "")).strip() not in ("", "0")


def _file() -> Path:
    from .. import users
    return users.home() / FILE_NAME


def state() -> dict:
    """{"movies": movies opened so far (counted up to SHOW_FOR + 1), "off": bool}."""
    out = {"movies": 0, "off": False}
    try:
        blob = json.loads(_file().read_text(encoding="utf-8"))
        if isinstance(blob, dict):
            out["movies"] = max(0, int(blob.get("movies") or 0))
            out["off"] = bool(blob.get("off"))
    except (OSError, ValueError, TypeError):
        pass
    return out


def _write(st: dict) -> None:
    """Best effort (the guide never gets in the way of the work)."""
    try:
        from ..safety import replace_own_file
        with replace_own_file(_file()) as stream:
            stream.write(json.dumps({"movies": int(st["movies"]), "off": bool(st["off"])},
                                    indent=2).encode("utf-8"))
    except Exception:                                              # noqa: BLE001
        pass


def movie_opened() -> bool:
    """A movie was opened in the analysis window: count it (per user) and say whether
    the guide shows by itself for it - the first SHOW_FOR movies, unless it was
    switched off ('Don't show again', or PETERPIPER_NO_GUIDE=1)."""
    if disabled_by_env():
        return False
    st = state()
    if st["off"] or st["movies"] > SHOW_FOR:
        return False
    st["movies"] += 1
    _write(st)
    return st["movies"] <= SHOW_FOR


def never_again() -> None:
    st = state()
    if not st["off"]:
        st["off"] = True
        _write(st)


def steps(page: int, has_background: bool = True, n_cells: int = 0,
          tracked: bool = False) -> List[str]:
    """At most three short steps for a page (0 Start, 1 Draw, 2 Track & check,
    3 Graphs & export), for where the work is now."""
    if page <= 0:
        return ["Check the channels and their names", "Press Next"]
    if page == 1:
        if not has_background:
            return ["Look at the green squares on the image",
                    "Press + on a dark, empty one",
                    "Then outline the cells"]
        track = (f"Press Track {n_cells} cell{'s' if n_cells != 1 else ''}"
                 if n_cells else "Press Track cells")
        if tracked:
            track = f"Press Check {n_cells} cell{'s' if n_cells != 1 else ''}"
        return ["Press AUTO-DETECT", "Remove wrong outlines", track]
    if page == 2:
        if not tracked:
            return ["Press TRACK & MEASURE", "Wait for the bar under the image"]
        return ["Press Play: do the outlines follow?",
                "Untick the cells you do not want",
                "Press Graphs & export"]
    return ["Choose what the graph shows", "Press SAVE", "Press EXPORT..."]


class GuideCard(QFrame):
    got_it = Signal()
    never = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("guideCard")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(4)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        self.lbl_title = QLabel(TITLE)
        self.lbl_title.setObjectName("guideTitle")
        head.addWidget(self.lbl_title)
        head.addStretch(1)
        self.lbl_step = QLabel("")
        self.lbl_step.setProperty("muted", True)
        self.lbl_step.setProperty("small", True)
        head.addWidget(self.lbl_step)
        lay.addLayout(head)
        self._rows: List[QLabel] = []
        for _i in range(3):
            lab = QLabel("")
            lab.setTextFormat(Qt.PlainText)
            lab.setWordWrap(True)
            lay.addWidget(lab)
            self._rows.append(lab)
        row = QHBoxLayout()
        row.setContentsMargins(0, 4, 0, 0)
        row.setSpacing(10)
        self.btn_ok = QPushButton("Got it")
        self.btn_ok.setProperty("primary", True)
        self.btn_ok.clicked.connect(self.got_it.emit)
        tip(self.btn_ok, "Hides this card on this page, for this movie. It comes back on "
                         "the next page.", "Got it")
        row.addWidget(self.btn_ok)
        self.btn_never = QToolButton()
        self.btn_never.setObjectName("guideNever")
        self.btn_never.setText("Don't show again")
        self.btn_never.setAutoRaise(True)
        self.btn_never.setCursor(Qt.PointingHandCursor)
        self.btn_never.clicked.connect(self.never.emit)
        tip(self.btn_never, "Never show this guide by itself again. You can always get it "
                            "back: Help > Show the guide again.", "Don't show again")
        row.addWidget(self.btn_never)
        row.addStretch(1)
        lay.addLayout(row)
        self._page = -1
        self._steps: List[str] = []
        self.restyle()
        self.hide()

    def restyle(self) -> None:
        """The theme's colours (again after a theme change)."""
        from . import theme as TH
        if TH._current is None:
            self.setFrameShape(QFrame.StyledPanel)
            return
        t = TH.current()
        self.setStyleSheet(
            f"QFrame#guideCard {{ background: {t.surface}; border: 1px solid {t.accent}; "
            f"border-radius: 10px; }}"
            f"QFrame#guideCard QLabel {{ background: transparent; }}"
            f"QLabel#guideTitle {{ font-weight: 700; color: {t.accent}; }}"
            f"QToolButton#guideNever {{ color: {t.muted}; border: none; "
            f"background: transparent; padding: 2px 4px; text-decoration: underline; }}"
            f"QToolButton#guideNever:hover {{ color: {t.text}; }}")

    def set_steps(self, page: int, steps_: Sequence[str]) -> bool:
        """The page (0-based) and its steps; True when something changed."""
        steps_ = [str(s) for s in steps_][:3]
        if page == self._page and steps_ == self._steps:
            return False
        self._page, self._steps = int(page), steps_
        self.lbl_step.setText(f"Step {int(page) + 1} of {N_PAGES}")
        for i, lab in enumerate(self._rows):
            on = i < len(steps_)
            lab.setText(f"{i + 1}.  {steps_[i]}" if on else "")
            lab.setVisible(on)
        return True

    def page(self) -> int:
        return self._page

    def step_texts(self) -> List[str]:
        return list(self._steps)

    def title_text(self) -> str:
        return f"{self.lbl_title.text()}  {self.lbl_step.text()}"

    def height_for(self, width: int) -> int:
        """The height the card needs at this width (its steps may wrap)."""
        self.setFixedWidth(int(width))
        lay = self.layout()
        lay.activate()
        h = lay.heightForWidth(int(width)) if lay.hasHeightForWidth() else -1
        return int(h if h > 0 else self.sizeHint().height())
