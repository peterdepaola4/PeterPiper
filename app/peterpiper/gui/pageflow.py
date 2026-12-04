"""
PeterPiper 4.0: the page header of the analysis window's 4-page flow.

    ◀ Back   ✓ 1 Start › 2 Draw › 3 Track & check › 4 Graphs & export   [Track 18 cells ▶]
             Pick the background first: browse the green squares, then press +.

- the current page is highlighted, finished pages carry a tick, pages that
  cannot be reached yet are greyed out (set_enabled);
- '◀ Back' is always there: the previous page (on page 2 it means "back to the
  start window" - the window decides, back() is only the request);
- 'Next ▶' carries a short state text ("Track 18 cells") and can be disabled;
- 4.4: ONE message area under it, two lines: line 1 says what to do now (set_hint,
  normal text), line 2 the last thing that happened (set_last: quiet, small, one
  line - shortened with '...' when long; the whole text on hover and behind the
  'More about this' link, which shows it in a small popup).
Every page name has a hover explanation. Colours come from the theme.

    PageFlow(pages=None, tips=None)
      set_page(i) / page()   set_done(i, bool)   set_enabled(i, bool)
      set_next(text, enabled=True)   set_hint(text)   set_last(text, short="")
      add_tool(widget)   a further button at the right of the first row
    signals: page_requested(int), back(), next()
"""
from __future__ import annotations

import re
from typing import List, Optional, Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QToolButton, QVBoxLayout, QWidget)

from . import widgets as W
from .tips import tip

PAGES = ["Start", "Draw", "Track & check", "Graphs & export"]
PAGE_TIPS = [
    "The start window: choose the movie (or a queue of movies), the lab server folder "
    "and the backup. Going here closes this movie (your work is saved first).",
    "First pick the background (a dark, empty place), then draw or auto-detect the cells "
    "and their compartments.",
    "Follow every cell through the movie, then check the traces: include or exclude "
    "cells, set the baseline timepoint, fix a cell that was followed wrongly.",
    "Build graphs of any quantity (per cell, per run, across runs) and save Excel, "
    "Prism or CSV files.",
]


_SENTENCE_END = re.compile(r"(?<=[.!?])" + r"\s+(?=[A-Z0-9'" + '"' + r"(\[])")
SHORT_MIN = 25                  # a first sentence shorter than this takes the next one too


def first_sentence(text: str) -> str:
    """The first sentence of a message (two when the first is only a word or two) -
    what line 2 of the message area shows; '' when the message is one sentence."""
    text = " ".join(str(text or "").split())
    end = 0
    for m in _SENTENCE_END.finditer(text):
        if text[:m.start()].endswith(("e.g.", "i.e.", "approx.", "vs.", "etc.")):
            continue
        end = m.start()
        if end >= SHORT_MIN:
            break
    return text[:end] if 0 < end < len(text) else ""


class _LastLine(W.ElidedLabel):
    """Line 2 of the message area. text() is the whole message (as before 4.4, when
    it was the status bar's line); what is drawn is its short form (set_short: the
    first sentence), cut with '...' if even that is too long. It tells the page
    header when the two differ (the 'More about this' link follows that)."""
    elided_changed = None
    _short = ""

    def set_message(self, text: str, short: str = "") -> None:
        self._short = " ".join(str(short or "").split())
        self.setText(text)

    def shown_text(self) -> str:
        w = max(0, self.contentsRect().width())
        return self.fontMetrics().elidedText(self._short or self.text(), self._mode, w)

    def sizeHint(self):                                               # noqa: N802
        hint = super().sizeHint()             # (as wide as the words that are drawn)
        hint.setWidth(min(1600, self.fontMetrics().horizontalAdvance(
            self._short or self.text()) + 6))
        return hint

    def _tip(self) -> None:                   # (called on every new text and resize)
        if callable(self.elided_changed):
            self.elided_changed()


class PageFlow(QWidget):
    page_requested = Signal(int)
    back = Signal()
    next = Signal()

    def __init__(self, pages: Optional[Sequence[str]] = None,
                 tips: Optional[Sequence[str]] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._pages = list(pages or PAGES)
        n = len(self._pages)
        self._tips = list(tips or (PAGE_TIPS if n == len(PAGE_TIPS) else [""] * n))
        self._cur = min(1, n - 1)
        self._done = [False] * n
        self._enabled = [i <= self._cur for i in range(n)]

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 2)
        lay.setSpacing(1)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.btn_back = QPushButton("◀  Back")
        self.btn_back.clicked.connect(self.back.emit)
        row.addWidget(self.btn_back)
        row.addSpacing(8)
        self.crumbs: List[QToolButton] = []
        self.seps: List[QLabel] = []
        for i, name in enumerate(self._pages):
            if i:
                s = QLabel("›")
                s.setProperty("muted", True)
                self.seps.append(s)
                row.addWidget(s)
            b = QToolButton()
            b.setObjectName("pageCrumb")
            b.setAutoRaise(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, i=i: self._crumb(i))
            tip(b, self._tips[i] if i < len(self._tips) else "", f"{i + 1}  {name}", "view_pages")
            self.crumbs.append(b)
            row.addWidget(b)
        row.addStretch(1)
        self.btn_next = QPushButton("Next  ▶")
        self.btn_next.setProperty("primary", True)
        self.btn_next.clicked.connect(self.next.emit)
        row.addWidget(self.btn_next)
        lay.addLayout(row)
        self._row = row
        # 4.4: the one message area. Line 1: what to do now
        self.lbl_hint = W.ElidedLabel("", Qt.ElideRight)
        self.lbl_hint.setObjectName("messageNow")
        self.lbl_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.lbl_hint)
        # ... line 2: the last result (quiet, one line) + 'More about this'
        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        row2.setSpacing(8)
        self.lbl_last = _LastLine("", Qt.ElideRight)
        self.lbl_last.setObjectName("messageLast")
        self.lbl_last.setProperty("muted", True)
        self.lbl_last.setProperty("small", True)
        self.lbl_last.elided_changed = self._sync_more
        row2.addWidget(self.lbl_last)
        self.btn_more = QToolButton()
        self.btn_more.setObjectName("messageMore")
        self.btn_more.setText("More about this")
        self.btn_more.setAutoRaise(True)
        self.btn_more.setCursor(Qt.PointingHandCursor)
        self.btn_more.setProperty("small", True)
        self.btn_more.clicked.connect(self.show_more)
        tip(self.btn_more, "Shows the whole message (the line beside this is shortened "
                           "to fit).", "More about this")
        row2.addWidget(self.btn_more)
        row2.addStretch(1)                     # (the link sits right after the words)
        lay.addLayout(row2)
        self._pop: Optional[QFrame] = None
        self.popup_text = ""                   # what the popup last showed
        self._next_text = ""
        self._sync_more()
        self._update()

    # ------------------------------------------------------------ public
    def pages(self) -> List[str]:
        return list(self._pages)

    def set_page(self, i: int) -> None:
        self._cur = max(0, min(int(i), len(self._pages) - 1))
        self._enabled[self._cur] = True
        self._update()

    def page(self) -> int:
        return self._cur

    def set_done(self, i: int, done: bool = True) -> None:
        if 0 <= i < len(self._pages):
            self._done[i] = bool(done)
            self._update()

    def is_done(self, i: int) -> bool:
        return bool(self._done[i]) if 0 <= i < len(self._pages) else False

    def set_enabled(self, i: int, on: bool = True) -> None:
        """Whether page i can be reached now (the current page always can)."""
        if 0 <= i < len(self._pages):
            self._enabled[i] = bool(on)
            self._update()

    def is_enabled(self, i: int) -> bool:
        return 0 <= i < len(self._pages) and (self._enabled[i] or i == self._cur)

    def set_next(self, text: str = "", enabled: bool = True) -> None:
        """'Next ▶' with a short state text, e.g. set_next('Track 18 cells')."""
        self._next_text = str(text or "")
        txt = self._next_text.replace("&", "&&")          # '&' is not a shortcut mark
        self.btn_next.setText(f"{txt}  ▶" if txt else "Next  ▶")
        self.btn_next.setEnabled(bool(enabled))

    def set_next_tip(self, text: str) -> None:
        tip(self.btn_next, text, "Next")

    def set_hint(self, text: str) -> None:
        """The one 'what to do now' line under the bar."""
        self.lbl_hint.setText(str(text or ""))

    def hint(self) -> str:
        return self.lbl_hint.text()

    def add_tool(self, w: QWidget) -> None:
        """A further button in the first row, right of 'Next' (Results folder ...)."""
        self._row.addWidget(w)

    def set_last(self, text: str, short: Optional[str] = None) -> None:
        """Line 2: the last thing that happened - ONE quiet line. A long message
        shows its first sentence (or `short`), cut with '...' if that is still too
        long; the whole message is on hover and behind 'More about this'.
        lbl_last.text() / last() stay the whole message."""
        text = str(text or "")
        self.lbl_last.set_message(text, first_sentence(text) if short is None else short)
        self._sync_more()

    def last(self) -> str:
        return self.lbl_last.text()

    def last_shown(self) -> str:
        """What line 2 shows now."""
        return self.lbl_last.shown_text()

    def last_full(self) -> str:
        """Everything 'More about this' shows: the whole message."""
        return self.lbl_last.text()

    def _sync_more(self) -> None:
        """The link is there only when there is more to read than the line shows."""
        if not hasattr(self, "btn_more"):
            return
        on = self.lbl_last.is_elided()
        if self.btn_more.isHidden() == on:
            self.btn_more.setVisible(on)
        self.lbl_last.setToolTip(self.last_full() if on else "")

    def show_more(self) -> None:
        """'More about this': the whole message in a small popup under the link (it
        closes with a click anywhere else)."""
        from . import theme as TH
        text = self.last_full()
        if not text:
            return
        old = self._pop
        if old is not None:
            try:
                old.close()
            except RuntimeError:
                pass
        pop = QFrame(self.window(), Qt.Popup)
        pop.setObjectName("messagePop")
        if TH._current is not None:
            t = TH.current()
            pop.setStyleSheet(f"QFrame#messagePop {{ background: {t.surface}; border: 1px solid "
                              f"{t.accent}; border-radius: 10px; }} QFrame#messagePop QLabel "
                              f"{{ color: {t.text}; background: transparent; }}")
        lay = QVBoxLayout(pop)
        lay.setContentsMargins(12, 10, 12, 10)
        lab = QLabel(text)
        lab.setTextFormat(Qt.PlainText)
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lab.setFixedWidth(int(max(280, min(520, self.width() * 0.5))))
        lay.addWidget(lab)
        pop.adjustSize()
        g = self.btn_more.mapToGlobal(self.btn_more.rect().bottomRight())
        left = self.mapToGlobal(self.rect().topLeft()).x()
        pop.move(max(left, g.x() - pop.width()), g.y() + 4)
        pop.show()
        self._pop = pop
        self.popup_text = text

    # ------------------------------------------------------------ inside
    def _crumb(self, i: int) -> None:
        if i != self._cur and self.is_enabled(i):
            self.page_requested.emit(int(i))

    def changeEvent(self, e) -> None:                                # noqa: N802
        super().changeEvent(e)
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.PaletteChange and not getattr(self, "_styling", False):
            try:
                self._update()
            except RuntimeError:              # the program is closing: buttons are gone
                pass

    def crumb_text(self, i: int) -> str:
        return self.crumbs[i].text().replace("&&", "&")

    def _update(self) -> None:
        from . import theme as TH
        if TH._current is not None:
            t = TH.current()
            acc, on_acc, ok, muted = t.accent, t.accent_text, t.ok, t.muted
        else:
            acc, on_acc, ok, muted = "#3d7fd6", "white", "#2e8b57", "#888888"
        self._styling = True
        try:
            for i, b in enumerate(self.crumbs):
                cur = i == self._cur
                done = self._done[i] and not cur
                b.setText(("✓ " if done else "") + f"{i + 1} {self._pages[i]}".replace("&", "&&"))
                b.setEnabled(self.is_enabled(i))
                if cur:
                    css = (f"QToolButton#pageCrumb {{ background: {acc}; color: {on_acc}; "
                           f"font-weight: 700; border-radius: 4px; padding: 3px 8px; }}")
                elif done:
                    css = (f"QToolButton#pageCrumb {{ color: {ok}; padding: 3px 8px; }}"
                           f"QToolButton#pageCrumb:disabled {{ color: {muted}; }}")
                else:
                    css = (f"QToolButton#pageCrumb {{ padding: 3px 8px; }}"
                           f"QToolButton#pageCrumb:disabled {{ color: {muted}; }}")
                if b.styleSheet() != css:
                    b.setStyleSheet(css)
            if hasattr(self, "btn_more"):     # a quiet link in the theme's accent
                css = (f"QToolButton#messageMore {{ color: {acc}; border: none; "
                       f"background: transparent; padding: 0px 4px; "
                       f"text-decoration: underline; }}")
                if self.btn_more.styleSheet() != css:
                    self.btn_more.setStyleSheet(css)
        finally:
            self._styling = False
        back_tip = ("Back to the start window (your work here is saved first)."
                    if self._cur <= 1 else
                    f"Back to page {self._cur}: {self._pages[self._cur - 1]}.")
        tip(self.btn_back, back_tip, "Back")
        self.btn_back.setEnabled(self._cur > 0)
