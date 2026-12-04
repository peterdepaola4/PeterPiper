"""
PeterPiper 4.4 - "First look": the picture guide (PDF) and the 1-minute movie for
someone new, shipped in the program folder (docs/guide; made by build/make_guide.py).

Help > First look (analysis window) and More > First look (start window) open them
with the computer's own PDF reader / movie player. When the files are not there (a
copy without docs/), the menu entries are simply not shown.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

FOLDER = Path(__file__).resolve().parents[2] / "docs" / "guide"
# kind -> (file name, menu text, hover)
ITEMS = {
    "pdf": ("PeterPiper - first look.pdf", "First look: picture guide (PDF)",
            "A short guide in pictures: from opening a movie to the graphs."),
    "movie": ("PeterPiper - first look.mp4", "First look: 1-minute movie",
              "The same steps as a short movie."),
}


def path(kind: str, folder: Optional[Path] = None) -> Optional[Path]:
    """The guide file of this kind ('pdf' | 'movie'), or None when it is not there."""
    item = ITEMS.get(kind)
    if item is None:
        return None
    p = (folder or FOLDER) / item[0]
    return p if p.is_file() else None


def entries(folder: Optional[Path] = None) -> List[Tuple[str, str, str]]:
    """[(kind, menu text, hover)] for the guide files that are there."""
    return [(k, v[1], v[2]) for k, v in ITEMS.items() if path(k, folder) is not None]


def open_guide(kind: str, folder: Optional[Path] = None) -> bool:
    """Open the guide file with its own program. False when it is not there or
    could not be opened."""
    p = path(kind, folder)
    if p is None:
        return False
    from .platforms import open_path
    return bool(open_path(str(p)))


def add_to_menu(menu, parent=None) -> list:
    """Add the entries that exist to a QMenu (nothing when no file is there).
    Returns the actions added."""
    out = []
    for kind, text, tip in entries():
        act = menu.addAction(text)
        act.setToolTip(tip)
        act.triggered.connect(lambda _=False, k=kind: _open(k, parent))
        out.append(act)
    return out


def _open(kind: str, parent=None) -> None:
    if open_guide(kind):
        return
    from PySide6.QtWidgets import QMessageBox
    p = FOLDER / ITEMS[kind][0]
    QMessageBox.information(
        parent, "First look",
        f"This file could not be opened:\n{p}\n\nOpen it yourself from the PeterPiper "
        "folder (docs > guide).")
