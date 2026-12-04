"""
"Find my earlier work" (PeterPiper 4.3) - one place, in plain words, for the tools
that bring earlier runs and analyses back into your list. Until 4.3 they sat in
different menus ('My data is in...', 'Find my movies in a folder...', 'Add a run
file...', 'Import a profile...'), and you had to know which one fits.

The window asks what happened and runs the right tool:

    I moved my movies or results      history.relocate_runs  (the new place is remembered)
    My results are in a folder        history.find_runs_in_folder + record_run
    I have run files                  history.record_run for each chosen .npz
    I used an older PeterPiper        nothing to do: every version (also the Mac app of
                                      4.2 and earlier) keeps settings and the list of
                                      runs in the same 'PeterPiper data' folder; older
                                      program folders are offered to be taken in
    I have an exported profile        userdlg.import_profile_dialog

Nothing here changes or deletes a run file: only your list of runs (and, for a moved
folder, the remembered new place) is written. `changed` is True afterwards when the
list may have changed - the start window then reads its recent analyses again.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QMessageBox, QVBoxLayout,
                               QWidget)

from .. import history, users
from . import widgets as W

TITLE = "Find my earlier work"


def missing_movies() -> int:
    """How many movies of your list have an analysis that is not on this computer
    (moved, another computer's profile, a drive not plugged in). May be slow on a
    sleeping drive: call it from a background thread."""
    try:
        return len({(r.get("key") or r.get("path") or "") for r in history.missing_runs()})
    except Exception:                                              # noqa: BLE001
        return 0


def missing_text(n: int) -> str:
    """The start window's line; '' when nothing is missing."""
    if n <= 0:
        return ""
    return f"{n} earlier analys{'is is' if n == 1 else 'es are'} not on this computer."


# ------------------------------------------------------------------ the tools
def moved(parent: Optional[QWidget]) -> bool:
    """'I moved my movies or results': look under the folder they are in now."""
    n = len(history.missing_runs())
    if not n:
        QMessageBox.information(parent, TITLE, "Every analysis in your list is where it was "
                                               "saved - nothing was moved.")
        return False
    folder = QFileDialog.getExistingDirectory(
        parent, f"Where are your movies or results now? ({n} analyses not found)", "")
    if not folder:
        return False
    got = W.run_with_progress(parent, f"Looking for your analyses in {W.place_name(folder)}",
                              lambda p: history.relocate_runs(folder, p))
    QMessageBox.information(
        parent, TITLE,
        f"Found {got['found']} of your analyses under {folder}. The new place is remembered, "
        f"so others from the same folder are found too."
        + (f"\n\n{got['still_missing']} are still not on this computer - if they are in "
           f"another folder, do this again for that folder." if got["still_missing"] else ""))
    return bool(got["found"])


def in_folder(parent: Optional[QWidget]) -> bool:
    """'My results are in a folder': every analysis of yours under it joins the list."""
    folder = QFileDialog.getExistingDirectory(parent, "The folder with your results "
                                                      "(subfolders are looked in too)", "")
    if not folder:
        return False
    before = {r["path"] for r in history.indexed_runs(100000)}

    def find(progress):
        from ..roifile import read_summary
        got = history.find_runs_in_folder(folder, lambda f, t: progress(0.8 * f, t))
        for i, p in enumerate(got["mine"]):
            progress(0.8 + 0.2 * i / max(1, len(got["mine"])), "Adding your analyses to the list",
                     detail=W.count_detail(i + 1, len(got["mine"]), "analysis", p))
            s = read_summary(p) or {}
            nd2 = str(s.get("nd2_path") or "")
            history.record_run(nd2 if nd2 and Path(nd2).exists() else "", p, s)
        return got
    got = W.run_with_progress(parent, f"Looking for your analyses in {W.place_name(folder)}",
                              find)
    added = len({r["path"] for r in history.indexed_runs(100000)} - before)
    QMessageBox.information(
        parent, TITLE,
        f"Found {len(got['mine'])} of your tracked analyses in {folder}: {added} added to your "
        f"list (the rest were already there)."
        + (f"\n{got['others']} analyses of other users were left alone." if got["others"]
           else "")
        + (f"\n{got['untracked']} files without tracking were skipped." if got["untracked"]
           else ""))
    return bool(added)


def run_files(parent: Optional[QWidget]) -> bool:
    """'I have run files': chosen ROI / session files join the list."""
    from ..roifile import read_summary
    paths, _f = QFileDialog.getOpenFileNames(parent, "Your run files", "",
                                             "PeterPiper ROI / session files (*.npz)")
    if not paths:
        return False
    added, odd = 0, []
    for p in paths:
        s = read_summary(p)
        if s is None:
            odd.append(Path(p).name)
            continue
        nd2 = str(s.get("nd2_path") or "")
        history.record_run(nd2 if nd2 and Path(nd2).exists() else "", p, s)
        added += 1
    QMessageBox.information(
        parent, TITLE,
        f"{added} run file{'' if added == 1 else 's'} added to your list - see Recent "
        f"analyses and Compare."
        + (f"\n\nNot PeterPiper run files (left alone): {', '.join(odd[:6])}"
           + (" ..." if len(odd) > 6 else "") if odd else ""))
    return bool(added)


def older(parent: Optional[QWidget]) -> bool:
    """'I used an older PeterPiper': say where everything is; offer to take in older
    program folders when there are any."""
    QMessageBox.information(
        parent, TITLE,
        "Nothing to do: everything from an older PeterPiper is already here.\n\n"
        "Every version - also the Mac app of 4.2 and earlier - keeps your settings, your "
        f"users and your list of analyses in one folder:\n{users.base_dir()}\n\n"
        "The analyses themselves are files next to your movies (or in your results folder); "
        "they are never moved or deleted by an update.\n\n"
        "If an analysis is missing from the list, its file was probably moved: choose 'I "
        "moved my movies or results'.")
    try:
        from .. import absorb as A
        from .absorbdlg import AbsorbDialog
        pl = A.default_places()
        found = A.to_offer(pl)
        if found:
            dlg = AbsorbDialog(found, parent, pl)
            dlg.exec()
    except Exception:                                              # noqa: BLE001
        pass
    return False


def profile(parent: Optional[QWidget]) -> bool:
    from .userdlg import import_profile_dialog
    return import_profile_dialog(parent) is not None


CHOICES = (
    ("moved", "I moved my movies or results",
     "To another folder, drive or computer - show PeterPiper where they are now", moved),
    ("folder", "My results are in a folder",
     "Find every analysis of yours under a folder (a shared drive, a copy)", in_folder),
    ("files", "I have run files",
     "Add single ROI / session files (.npz) to your list", run_files),
    ("older", "I used an older PeterPiper",
     "Also the old Mac app: your settings and analyses are already here", older),
    ("profile", "I have an exported profile",
     "A .zip made with 'Export my profile' on another computer", profile),
)


class FindWorkDialog(QDialog):
    """The five plain choices. `changed`: something was added or found."""

    def __init__(self, parent: Optional[QWidget] = None, missing: int = 0) -> None:
        super().__init__(parent)
        from .setup import BigChoice
        self.setWindowTitle(TITLE)
        self.changed = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        self.lbl_top = W.wrapped_label(
            (missing_text(missing)[:-1] + " (moved, or their drive is not plugged in). "
             if missing else "")
            + "What happened? PeterPiper only looks - no file of yours is changed, moved or "
              "deleted.")
        lay.addWidget(self.lbl_top)
        self.buttons = {}
        for key, title, sub, fn in CHOICES:
            b = BigChoice(title, sub, lambda fn=fn: self._run(fn), sub)
            self.buttons[key] = b
            lay.addWidget(b)
        self.btn_close = W.button("Close", self.accept)
        self.btn_close.setAutoDefault(False)
        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(self.btn_close)
        lay.addLayout(foot)
        self.setMinimumWidth(520)

    def _run(self, fn) -> None:
        try:
            if fn(self):
                self.changed = True
        except Exception as exc:                                   # noqa: BLE001
            from ..safety import error_text
            QMessageBox.warning(self, TITLE, f"That did not work; nothing of yours was "
                                             f"changed.\n\n{error_text(exc)}")
