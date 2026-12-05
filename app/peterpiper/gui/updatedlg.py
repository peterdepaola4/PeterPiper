"""
"Check for updates" (PeterPiper 1.1): asks GitHub for the newest release - only
when pressed - and offers to update (see updater.py for exactly what is sent and
what is changed; your data is never touched).

4.4: PeterPiper updates itself in this folder. Your data is never touched. The
files that were replaced are kept in _update_backup.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from .. import __version__
from .. import updater as U
from ..safety import error_text
from . import widgets as W


def check_for_updates(parent=None) -> str:
    """Returns what happened: 'newest' | 'updated' | 'unpacked' | 'downloaded' |
    'later' | 'error' | 'developer'."""
    kind = U.kind_of_install()
    try:
        rel = W.run_with_progress(parent, "Asking GitHub for the newest version...",
                                  lambda progress: U.fetch_latest(), delay_ms=300)
    except Exception as exc:                                       # noqa: BLE001
        QMessageBox.warning(parent, "Check for updates",
                            "Could not reach GitHub (no internet, or it is blocked here).\n\n"
                            f"{error_text(exc)}")
        return "error"
    if not U.is_newer(rel["version"]):
        QMessageBox.information(parent, "Check for updates",
                                f"You have the newest version ({__version__}).")
        return "newest"
    notes = rel["notes"].strip()
    notes = (notes[:1500] + " ...") if len(notes) > 1500 else notes
    box = QMessageBox(parent)
    box.setWindowTitle("Check for updates")
    box.setText(f"PeterPiper {rel['version']} is available (you have {__version__}).")
    box.setInformativeText("PeterPiper updates itself in this folder. Your data is never "
                           "touched (profiles, settings, saved runs, logs, results).")
    box.setDetailedText(notes or "See the release page.")
    if kind == "developer":
        box.setInformativeText("This is a developer copy (a git folder): update it with git.")
        b_up = None
    else:
        b_up = box.addButton("Update now" if kind == "zip" else "Download", QMessageBox.AcceptRole)
    b_page = box.addButton("Open the release page", QMessageBox.ActionRole)
    box.addButton("Later", QMessageBox.RejectRole)
    box.exec()
    hit = box.clickedButton()
    if hit is b_page:
        W.open_path(rel["url"])
        return "later"
    if b_up is None or hit is not b_up:
        return "developer" if kind == "developer" else "later"
    asset = U.pick_asset(rel, kind)
    if asset is None:
        QMessageBox.information(parent, "Check for updates",
                                "This release has no file for this computer yet - try again "
                                "in a few minutes, or use the release page.")
        W.open_path(rel["url"])
        return "later"
    try:
        return _zip(parent, asset)
    except Exception as exc:                                       # noqa: BLE001
        QMessageBox.warning(parent, "Check for updates",
                            f"The update did not finish; nothing of yours was changed.\n\n"
                            f"{error_text(exc)}")
        return "error"


PACKAGES_NOTE = ("The new version needs other packages: the next start gets them "
                 "(a few minutes, once; it needs internet).")


def _zip(parent, asset) -> str:
    """4.0: a zip install, Windows or Mac (the same zip). 4.4: updated in this folder."""
    folder = U.program_folder()
    tmpdir = Path(tempfile.mkdtemp(prefix="pp-update-"))
    z = tmpdir / asset["name"]
    W.run_with_progress(parent, "Downloading the new PeterPiper...",
                        lambda progress: U.download(asset["url"], z, asset["size"], progress),
                        delay_ms=0)
    p = U.plan(z, folder)
    if p["mode"] == "in_place":
        n = len(p["changed"]) + len(p["new"]) + len(p.get("removed", []))
        note = ("\n\n" + PACKAGES_NOTE) if p.get("packages") else ""
        if QMessageBox.question(
                parent, "Check for updates",
                f"PeterPiper updates itself in this folder:\n{folder}\n\n"
                f"{n} program file(s) will be replaced, added or removed. Your data is never "
                "touched. The files that were replaced are kept in _update_backup."
                f"{note}\n\nGo ahead?") != QMessageBox.Yes:
            return "later"
        r = U.apply_in_place(z, folder, p)
        done = len(r["replaced"]) + len(r.get("removed", []))
        QMessageBox.information(parent, "Check for updates",
                                f"PeterPiper was updated ({done} file(s)). It closes now and "
                                f"opens again by itself.{note}")
        _restart(parent, folder)
        return "updated"
    dest = U.unpack_new_folder(z, folder)
    QMessageBox.information(
        parent, "Check for updates",
        f"The new version is a separate install ({p['why']}), so it was unpacked next to "
        f"this one:\n{dest}\n\nThis version closes now and the new one opens by itself (its "
        "first start installs its packages, about 5 minutes). Your users and runs are "
        "shared; this version stays as it is.")
    _restart(parent, dest)
    return "unpacked"


def _restart(parent, folder) -> None:
    """4.4: nothing more to click after 'Go ahead': this program closes (an analysis
    that is open is saved or asked about as on every close) and, as its last step,
    starts the launcher of `folder`, which installs what is new and opens the start
    window. If the window stays open (the close was cancelled), the new version
    opens when PeterPiper is closed."""
    U.ask_restart(Path(folder))
    win = parent.window() if parent is not None else None
    if win is None:
        return
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QDialog
    QTimer.singleShot(0, win.reject if isinstance(win, QDialog) else win.close)


_windows = _zip                             # the 1.x name
