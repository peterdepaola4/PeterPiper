"""
PeterPiper 4.4: the 'Starred' page of the Compare window - a gallery of the graphs
the user starred (peterpiper.stars): a card each (small picture, name, date, number
of movies) and, for the card clicked, what to do with it.

    StarGallery()            the page
      .reload(select=None)   read the stars again (select: a star id to select)
      .count()               how many stars there are
      .current()             the selected star (dict) or None
    signals (the window does the work): openRequested(id), useRequested(id),
      prismRequested(id), pictureRequested(id); changed() after a rename / remove;
      said(text, role) a plain line for the window's status line.

Rename and Remove are done here (they only touch stars.json). Remove asks once and
takes away the star and its small picture - never a movie, an analysis or a saved
file. The cards are drawn by a delegate in the theme's own colours (the pictures
keep the graphs' white background in every theme).
"""
from __future__ import annotations

import html
from typing import Dict, List, Optional

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QInputDialog, QLabel, QListView, QListWidget,
                               QListWidgetItem, QMessageBox, QStackedWidget, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

from .. import stars as ST
from . import theme as TH
from . import widgets as W
from .graphbuilder import FlowLayout
from .tips import tip

STAR_ROLE = int(Qt.UserRole) + 1
CARD_MIN_W = 200             # a card is at least this wide (px); the row is filled evenly
PAD = 8                      # inside a card
GAP = 5                      # around a card
PIC_RATIO = 0.60             # the picture's height / its width
NAME_LINES = 2
EMPTY_HINT = ("No starred graphs yet. Make a graph you like, then click "
              "“☆ Star this graph” at the top right - it is kept here with its movies.")
PAGE_WORDS = {"builder": "Graphs across runs", "averages": "Averages & kinetics"}


def star_tip(star: dict) -> str:
    """The hover of a card: its name, what the graph is and the movies it was made from."""
    names = [str(m.get("label") or m.get("nd2") or "?") for m in star.get("movies") or []]
    shown = names[:12] + ([f"… and {len(names) - 12} more"] if len(names) > 12 else [])
    title = str(star.get("title") or "")
    parts = [f"<b>{html.escape(str(star.get('name') or ''))}</b>"]
    if title and title != star.get("name"):
        parts.append(html.escape(title))
    parts.append(html.escape(f"{PAGE_WORDS.get(str(star.get('page')), '')} · starred "
                             f"{ST.when_text(star)} · {ST.movies_text(star)}"))
    parts.append("Movies: " + html.escape(", ".join(shown)))
    return "<div style='max-width:340px'>" + "<br>".join(parts) + "</div>"


class CardDelegate(QStyledItemDelegate):
    """One starred graph as a card: the picture, the name (two lines at most), then
    the date and the number of movies in the quiet text colour."""

    def __init__(self, view: QListView) -> None:
        super().__init__(view)
        self._view = view
        self._pix: Dict[str, QPixmap] = {}

    def forget_pictures(self) -> None:
        self._pix.clear()

    # ---- sizes (the view's grid is one card + GAP on every side)
    def fonts(self):
        base = QFont(self._view.font())
        bold = QFont(base)
        bold.setBold(True)
        return base, bold

    def card_height(self, card_w: int) -> int:
        base, bold = self.fonts()
        return (PAD + int(round((card_w - 2 * PAD) * PIC_RATIO)) + 6 +
                NAME_LINES * QFontMetrics(bold).lineSpacing() + 3 +
                QFontMetrics(base).lineSpacing() + PAD)

    def sizeHint(self, opt, index) -> QSize:                          # noqa: N802
        return self._view.gridSize()

    def name_rect(self, card: QRect) -> QRect:
        _base, bold = self.fonts()
        top = card.top() + PAD + int(round((card.width() - 2 * PAD) * PIC_RATIO)) + 6
        return QRect(card.left() + PAD, top, card.width() - 2 * PAD,
                     NAME_LINES * QFontMetrics(bold).lineSpacing())

    def name_fits(self, text: str, card_w: int) -> bool:
        """The whole name shows on the card (within its two lines)."""
        _base, bold = self.fonts()
        fm = QFontMetrics(bold)
        r = fm.boundingRect(QRect(0, 0, card_w - 2 * PAD, 10000),
                            int(Qt.TextWordWrap | Qt.AlignLeft), text)
        return r.height() <= NAME_LINES * fm.lineSpacing() + 1 and r.width() <= card_w - 2 * PAD

    def _picture(self, star: dict) -> Optional[QPixmap]:
        sid = str(star.get("id"))
        pm = self._pix.get(sid)
        if pm is None:
            pm = QPixmap(str(ST.picture_path(sid))) if ST.has_picture(sid) else QPixmap()
            self._pix[sid] = pm
        return None if pm.isNull() else pm

    def paint(self, g: QPainter, opt, index) -> None:
        star = index.data(STAR_ROLE) or {}
        t = TH.current()
        base, bold = self.fonts()
        card = QRect(opt.rect).adjusted(GAP, GAP, -GAP, -GAP)
        sel = bool(opt.state & QStyle.State_Selected)
        hov = bool(opt.state & QStyle.State_MouseOver)
        g.save()
        g.setRenderHint(QPainter.Antialiasing)
        g.setRenderHint(QPainter.SmoothPixmapTransform)
        g.setPen(QPen(QColor(t.accent if (sel or hov) else t.border), 2.0 if sel else 1.0))
        g.setBrush(QColor(t.hover if sel else t.surface2))
        g.drawRoundedRect(QRectF(card).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        # the picture on white (graphs are white in every theme)
        pw = card.width() - 2 * PAD
        pic = QRect(card.left() + PAD, card.top() + PAD, pw, int(round(pw * PIC_RATIO)))
        g.setPen(QPen(QColor(t.border), 1.0))
        g.setBrush(QColor("#FFFFFF"))
        g.drawRoundedRect(QRectF(pic).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        pm = self._picture(star)
        inner = pic.adjusted(3, 3, -3, -3)
        if pm is not None:
            ratio = max(1.0, self._view.devicePixelRatioF())
            sc = pm.scaled(inner.size() * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            sc.setDevicePixelRatio(ratio)
            w, h = int(sc.width() / ratio), int(sc.height() / ratio)
            g.drawPixmap(inner.left() + (inner.width() - w) // 2,
                         inner.top() + (inner.height() - h) // 2, sc)
        else:
            g.setPen(QColor("#8A93A3"))
            g.setFont(base)
            g.drawText(inner, int(Qt.AlignCenter), "no picture")
        # the name: two lines at most, '…' when it is longer (the hover has it all)
        nr = self.name_rect(card)
        g.setFont(bold)
        g.setPen(QColor(t.text))
        fm = QFontMetrics(bold)
        name = str(star.get("name") or "")
        if self.name_fits(name, card.width()):
            g.drawText(nr, int(Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop), name)
        else:
            self._draw_two_lines(g, nr, fm, name)
        g.setFont(base)
        g.setPen(QColor(t.muted))
        sub = QRect(nr.left(), nr.bottom() + 4, nr.width(), QFontMetrics(base).lineSpacing())
        text = " · ".join(x for x in (ST.when_text(star), ST.movies_text(star)) if x)
        g.drawText(sub, int(Qt.AlignLeft | Qt.AlignVCenter),
                   QFontMetrics(base).elidedText(text, Qt.ElideRight, sub.width()))
        g.restore()

    @staticmethod
    def _draw_two_lines(g: QPainter, r: QRect, fm: QFontMetrics, text: str) -> None:
        words, line1 = text.split(), ""
        while words and fm.horizontalAdvance((line1 + " " + words[0]).strip()) <= r.width():
            line1 = (line1 + " " + words.pop(0)).strip()
        if not line1 and words:                     # one very long word
            line1 = fm.elidedText(words.pop(0), Qt.ElideRight, r.width())
        rest = fm.elidedText(" ".join(words), Qt.ElideRight, r.width())
        g.drawText(QRect(r.left(), r.top(), r.width(), fm.lineSpacing()),
                   int(Qt.AlignLeft | Qt.AlignVCenter), line1)
        g.drawText(QRect(r.left(), r.top() + fm.lineSpacing(), r.width(), fm.lineSpacing()),
                   int(Qt.AlignLeft | Qt.AlignVCenter), rest)


class _CardList(QListWidget):
    """The cards, left to right and wrapping; the row is filled evenly at any width."""

    def __init__(self) -> None:
        super().__init__()
        self.setViewMode(QListView.IconMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setSpacing(0)
        self.setFrameShape(QListWidget.NoFrame)
        self.setObjectName("starCards")
        # the cards draw their own background, hover and selection
        self.setStyleSheet("QListWidget#starCards { background: transparent; border: none; "
                           "padding: 0px; } QListWidget#starCards::item { background: "
                           "transparent; border: none; padding: 0px; } "
                           "QListWidget#starCards::item:selected, "
                           "QListWidget#starCards::item:hover { background: transparent; }")
        self.cards = CardDelegate(self)
        self.setItemDelegate(self.cards)
        self.fit_grid()

    def columns(self) -> int:
        return max(1, self._room() // (CARD_MIN_W + 2 * GAP))

    def _room(self) -> int:
        """The width the cards of one row may take: what Qt itself lays the row out in
        (the whole width less the room it keeps for a scroll bar, shown or not)."""
        keep = max(self.verticalScrollBar().sizeHint().width(),
                   self.style().pixelMetric(QStyle.PM_ScrollBarExtent, None, self))
        return max(CARD_MIN_W + 2 * GAP, self.maximumViewportSize().width() - keep - 2)

    def fit_grid(self) -> None:
        cell_w = self._room() // self.columns()
        size = QSize(cell_w, self.cards.card_height(cell_w - 2 * GAP) + 2 * GAP)
        if size != self.gridSize():
            self.setGridSize(size)

    def resizeEvent(self, e) -> None:                                # noqa: N802
        super().resizeEvent(e)
        self.fit_grid()

    def event(self, ev) -> bool:
        if ev.type() in (QEvent.FontChange, QEvent.StyleChange) and hasattr(self, "cards"):
            self.fit_grid()                 # (not while the list is still being made)
        return super().event(ev)


class StarGallery(QWidget):
    openRequested = Signal(str)
    useRequested = Signal(str)
    prismRequested = Signal(str)
    pictureRequested = Signal(str)
    changed = Signal()
    said = Signal(str, str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)
        self.lbl_head = W.wrapped_label(
            "The graphs you starred, each kept with the movies it was made from. Click one, "
            "then choose what to do with it.", muted=True)
        lay.addWidget(self.lbl_head)
        self.list = _CardList()
        tip(self.list, "Each card is a graph you starred. Click a card to choose it, "
                       "double-click it to open it. Hover a card for its movies.",
            title="Starred graphs")
        self.lbl_empty = QLabel(EMPTY_HINT)
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setWordWrap(True)
        self.lbl_empty.setProperty("role", "subtitle")
        self.lbl_empty.setContentsMargins(40, 40, 40, 40)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.lbl_empty)
        self.stack.addWidget(self.list)
        lay.addWidget(self.stack, 1)
        self.lbl_sel = W.ElidedLabel("", Qt.ElideRight)
        lay.addWidget(self.lbl_sel)
        self.bar = QWidget()
        fl = FlowLayout(self.bar, spacing=6)
        self.btn_open = W.button("Open", lambda: self._ask(self.openRequested), strong=True)
        tip(self.btn_open, "Show this graph again as it was starred: its movies are ticked "
                           "(added to your list if they are not in it), with the names, "
                           "experiments and colours they had, and the graph is shown on its "
                           "page. A double-click on the card does the same.", title="Open")
        self.btn_use = W.button("Use on the ticked movies", lambda: self._ask(self.useRequested))
        tip(self.btn_use, "Make this kind of graph from the movies that are ticked NOW: only "
                          "the view is taken from the star (what is plotted against what, the "
                          "lines, the rules); your ticks stay as they are.",
            title="Use on the ticked movies")
        self.btn_prism = W.button("Send to Prism", lambda: self._ask(self.prismRequested))
        tip(self.btn_prism, "Write this graph as a Prism file (the graph already made, with "
                            "its numbers) into the folder 'Starred graphs' and open it in "
                            "GraphPad Prism. The star's movies are ticked first, so you see "
                            "what is sent. Written in the background; nothing is overwritten.",
            title="Send to Prism")
        self.btn_pic = W.button("Save picture...", lambda: self._ask(self.pictureRequested))
        tip(self.btn_pic, "Save this graph as a picture (PNG, SVG or PDF) under a name you "
                          "choose. The star's movies are ticked first. Nothing is overwritten.",
            title="Save picture")
        self.btn_rename = W.button("Rename", lambda: self.rename_current())
        tip(self.btn_rename, "Give this starred graph another name.", title="Rename")
        self.btn_remove = W.button("Remove", lambda: self.remove_current())
        tip(self.btn_remove, "Take this star away (asks first). Only the star goes - your "
                             "movies, their analyses and every saved file stay.",
            title="Remove")
        self.buttons = [self.btn_open, self.btn_use, self.btn_prism, self.btn_pic,
                        self.btn_rename, self.btn_remove]
        for b in self.buttons:
            fl.addWidget(b)
        lay.addWidget(self.bar)
        self.list.itemSelectionChanged.connect(self._selection_changed)
        self.list.itemDoubleClicked.connect(lambda _it: self._ask(self.openRequested))
        self._stars: List[dict] = []
        self.reload()

    # ------------------------------------------------------------ the cards
    def reload(self, select: Optional[str] = None) -> None:
        """Read the stars again (newest first). select: the star to select (else the
        one selected before, else the newest)."""
        want = select or self.current_id()
        self._stars = list(reversed(ST.load()))
        self.list.cards.forget_pictures()
        self.list.blockSignals(True)
        self.list.clear()
        for s in self._stars:
            it = QListWidgetItem()
            it.setData(STAR_ROLE, s)
            it.setToolTip(star_tip(s))
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.list.addItem(it)
        self.list.blockSignals(False)
        self.stack.setCurrentWidget(self.list if self._stars else self.lbl_empty)
        self.list.fit_grid()
        row = next((i for i, s in enumerate(self._stars) if str(s.get("id")) == str(want)), 0)
        if self._stars:
            self.list.setCurrentRow(row)
        self._selection_changed()

    def count(self) -> int:
        return len(self._stars)

    def stars(self) -> List[dict]:
        return list(self._stars)

    def current(self) -> Optional[dict]:
        it = self.list.currentItem() if self.list.selectedItems() else None
        return dict(it.data(STAR_ROLE)) if it is not None and it.data(STAR_ROLE) else None

    def current_id(self) -> str:
        s = self.current()
        return str(s.get("id")) if s else ""

    def select(self, star_id: str) -> bool:
        for i, s in enumerate(self._stars):
            if str(s.get("id")) == str(star_id):
                self.list.setCurrentRow(i)
                return True
        return False

    def _selection_changed(self) -> None:
        s = self.current()
        for b in self.buttons:
            b.setEnabled(s is not None)
        self.bar.setVisible(bool(self._stars))
        self.lbl_sel.setVisible(bool(self._stars))
        if s is None:
            self.lbl_sel.setText("Click a card to choose it." if self._stars else "")
            return
        names = [str(m.get("label") or m.get("nd2") or "?") for m in s.get("movies") or []]
        self.lbl_sel.setText(f"{s.get('title') or s.get('name')}  -  "
                             f"{PAGE_WORDS.get(str(s.get('page')), '')}  -  " + ", ".join(names))

    def _ask(self, signal) -> None:
        sid = self.current_id()
        if sid:
            signal.emit(sid)

    # ------------------------------------------------------- rename / remove
    def rename_current(self, name: Optional[str] = None) -> bool:
        s = self.current()
        if s is None:
            return False
        if name is None:
            name, okd = QInputDialog.getText(self, "Rename", "Name of this starred graph:",
                                             text=str(s.get("name") or ""))
            if not okd:
                return False
        why = ST.rename(str(s["id"]), name)
        if why:
            self.said.emit(why, "danger")
            return False
        self.reload(select=str(s["id"]))
        self.changed.emit()
        self.said.emit(f"Renamed to '{ST.short_name(name)}'.", "")
        return True

    def remove_current(self, ask: bool = True) -> bool:
        s = self.current()
        if s is None:
            return False
        if ask:
            r = QMessageBox.question(
                self, "Remove this star?",
                f"Remove the star '{s.get('name')}'?\n\nOnly the star goes away - your movies, "
                "their analyses and every saved file stay.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return False
        why = ST.remove(str(s["id"]))
        if why:
            self.said.emit(why, "danger")
            return False
        self.reload()
        self.changed.emit()
        self.said.emit(f"Removed the star '{s.get('name')}' (nothing else was touched).", "")
        return True
