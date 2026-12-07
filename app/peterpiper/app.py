"""
Program entry point.

Because this is started by double-clicking a .bat file, there is no console to
print a traceback to; an unhandled error therefore has to become a dialog box,
otherwise the window would simply vanish. Hence the exception hook below.
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path
from typing import Optional


def _install_excepthook(app) -> None:
    from PySide6.QtWidgets import QMessageBox

    from . import APP_NAME

    def hook(kind, value, tb) -> None:
        text = "".join(traceback.format_exception(kind, value, tb))
        try:
            box = QMessageBox(QMessageBox.Critical, f"{APP_NAME} - unexpected error",
                              str(value) or kind.__name__)
            box.setInformativeText("The window is still open; you can usually carry on, "
                                   "or restart if something looks wrong.")
            box.setDetailedText(text)
            box.exec()
        except Exception:
            sys.__excepthook__(kind, value, tb)

    sys.excepthook = hook


def _scrollbar_style(app) -> None:
    """Scroll bars that stand out: a track darker than the window and a solid
    handle (the default Fusion ones nearly vanish into the background)."""
    dark = app.palette().window().color().lightness() < 128
    track, handle, hover = (("#151515", "#8c8c8c", "#4a90e2") if dark else
                            ("#9e9e9e", "#3c3c3c", "#1f6fe0"))
    app.setStyleSheet(f"""
        QScrollBar:vertical {{ background: {track}; width: 14px; margin: 0; }}
        QScrollBar:horizontal {{ background: {track}; height: 14px; margin: 0; }}
        QScrollBar::handle:vertical {{ background: {handle}; min-height: 30px;
                                       border-radius: 5px; margin: 2px; }}
        QScrollBar::handle:horizontal {{ background: {handle}; min-width: 30px;
                                         border-radius: 5px; margin: 2px; }}
        QScrollBar::handle:hover {{ background: {hover}; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
    """)


# ------------------------------------------------- the loop between the windows
def request_of(obj) -> Optional[dict]:
    """The hand-over a closed window / start screen left - next_request ('Next
    movie' in the analysis window) or open_request (start screen, Compare):
    {"nd2": path, "run": file or None}; None if there is none."""
    for name in ("next_request", "open_request"):
        req = getattr(obj, name, None)
        if isinstance(req, dict) and req.get("nd2"):
            return {"nd2": str(req["nd2"]), "run": str(req["run"]) if req.get("run") else None}
    return None


def load_run(window, run: str) -> str:
    """Load a saved run into the analysis window (load_run_file when the window
    has it, else the older _load_roi_file). Returns the method used."""
    if hasattr(window, "load_run_file"):
        window.load_run_file(run)
        return "load_run_file"
    window._load_roi_file(run)
    return "_load_roi_file"


def load_run_when_ready(window, run: str, delay_ms: int = 300) -> None:
    """After the window is shown and has finished its own start-up jobs."""
    from PySide6.QtCore import QTimer

    def go() -> None:
        try:
            if not window.isVisible():
                return
            busy = getattr(window, "_busy_now", None)
            if callable(busy) and busy():
                QTimer.singleShot(delay_ms, go)
                return
        except RuntimeError:                       # the window is gone
            return
        load_run(window, run)
    QTimer.singleShot(delay_ms, go)


def update_waits() -> bool:
    """4.4: True when an update was put into this folder and the new version is to
    open once this copy has ended (updater.ask_restart). From then on this copy opens
    no further window: its program files on the disk are the new version's, so the
    next window closed is the end - whatever was clicked in it."""
    try:
        from . import updater
        return updater.restart_asked() is not None
    except Exception:                                              # noqa: BLE001
        return False


def run_loop(ui) -> int:
    """
    The start screen, the analysis window, and back - until the user really
    closes. `ui` does the showing (app.py: _QtUI; tests: a fake):
      ui.start(preload)            -> (start screen after it closed, accepted?);
                                      preload None or {"nd2", "note", "run"}
      ui.prepare(nd2)              -> (source, experiment, settings);
                                      raises NeedsCheck or a reading error
      ui.analyse(src, exp, s, run) -> (analysis window after it closed, exit code)
      ui.pick_user()               -> bool (Switch user)
      ui.error(title, text)
    A next_request / open_request opens that movie directly (prepare), loading
    its run; a movie that needs a look opens the start screen with it instead.
    """
    from .gui.setup import NeedsCheck
    pending: Optional[dict] = None     # open this directly
    preload: Optional[dict] = None     # ... or show it on the start screen
    while True:
        if pending is not None:
            req, pending = pending, None
            try:
                src, exp, s = ui.prepare(req["nd2"])
            except NeedsCheck as nc:
                preload = {"nd2": req["nd2"], "note": nc.text, "run": req.get("run")}
                continue
            except Exception as exc:                               # noqa: BLE001
                from .safety import error_text
                ui.error("Could not open the movie",
                         f"{Path(req['nd2']).name} could not be opened.\n\n{error_text(exc)}")
                continue
            run = req.get("run")
        else:
            dialog, accepted = ui.start(preload)
            preload = None
            if update_waits():
                return 0
            if not accepted:
                if getattr(dialog, "switch_user", False) and ui.pick_user():
                    continue
                return 0
            req = request_of(dialog)
            if req is not None:
                pending = req
                continue
            src, exp, s = dialog.result_tuple
            if src is None or exp is None:
                return 0
            run = getattr(dialog, "open_run", None)
        window, code = ui.analyse(src, exp, s, run)
        if update_waits():
            return code
        req = request_of(window)
        if req is not None:
            pending = req
        elif not getattr(window, "go_back", False):
            return code


class _QtUI:
    """run_loop's windows, for real."""

    def __init__(self, app, pick_user) -> None:
        self.app, self._pick_user = app, pick_user

    def start(self, preload: Optional[dict]):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QDialog
        from .gui.setup import SetupDialog
        p = preload or {}
        d = SetupDialog(preload=p.get("nd2"), note=p.get("note", ""), run=p.get("run"))
        d.setWindowState(d.windowState() | Qt.WindowMaximized)    # 1.1: the whole screen
        return d, d.exec() == QDialog.Accepted

    def prepare(self, nd2: str):
        from .gui.setup import prepare
        return prepare(nd2, None)

    def analyse(self, src, exp, s, run: Optional[str]):
        from .gui.clickwin import ClickWindow as MainWindow
        from .safety import make_dirs
        make_dirs(exp.out_dir)
        window = MainWindow(src, exp, s)
        if run:
            window._offered = True       # this run is loaded, not the 'analysed before' list
        window.show()
        if run:
            load_run_when_ready(window, run)
        return window, self.app.exec()

    def pick_user(self) -> bool:
        from . import users
        users.set_dont_ask(False)         # Switch user: ask again from now on
        return self._pick_user()

    def error(self, title: str, text: str) -> None:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(None, title, text)


def main() -> int:
    from PySide6.QtWidgets import QApplication, QDialog

    from . import APP_NAME, __version__

    # PeterPiper 1.0: the taskbar shows PeterPiper's own icon, not Python's
    from . import platforms
    platforms.set_windows_app_id("PeterPiper.App")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    from .gui.widgets import app_icon
    app.setWindowIcon(app_icon())
    _install_excepthook(app)
    try:                                  # 4.4: 4.3's stand-in launchers did their job
        from . import updater
        updater.remove_stand_ins()
    except Exception:                                              # noqa: BLE001
        pass
    # 4.3: the mouse wheel never changes a dropdown / number box by accident (the
    # image's wheel - ROI size, zoom - and graph zoom are not touched)
    from .gui.widgets import install_wheel_guard
    install_wheel_guard(app)

    from .config import load_settings
    from .gui import theme
    from .gui.widgets import apply_font_pt, base_font_pt
    base_font_pt()                                # remember the Windows default first
    saved, _ = load_settings()
    # V2.9: one theme for every window (View > Theme), instead of the grey Fusion look
    theme.apply(app, getattr(saved, "ui_theme", "") or theme.DEFAULT,
                max(10.0, base_font_pt() + 1.0))
    if saved.ui_font_pt:
        apply_font_pt(saved.ui_font_pt)

    # V2.9: who is using it - everything after this is that user's own
    from . import users
    from .gui.userdlg import UserDialog

    users.migrate_old_home()                      # V2.9 profiles -> the version-free folder
    users.adopt_copied_profiles()                 # profile folders copied in by hand

    def pick_user(ask: bool = True) -> bool:
        users.deactivate()
        if not ask and users.dont_ask():          # 'Don't ask again' on this Windows account
            chosen = users.last_user()
        else:
            d = UserDialog()
            if d.exec() != QDialog.Accepted or not d.chosen:
                return False
            chosen = d.chosen
        users.activate(chosen)
        mine, _ = load_settings()                 # this user's look and text size
        from . import measure                     # ... and ratio baseline check
        measure.set_min_snr(getattr(mine, "ratio_min_snr", 5.0))   # kept: nothing is blanked
        measure.set_low_bg(getattr(mine, "low_bg_multiple", 1.5))  # 4.1: the 'low' flag level
        theme.apply(app, getattr(mine, "ui_theme", "") or theme.DEFAULT,
                    max(10.0, base_font_pt() + 1.0))
        if mine.ui_font_pt:
            apply_font_pt(mine.ui_font_pt)
        return True
    if not pick_user(ask=False):
        return 0
    # V2.9: the computer check (long paths, Python) - first start, or when it changed
    try:
        from .gui.syscheckdlg import maybe_show
        maybe_show()
    except Exception:                                              # noqa: BLE001
        pass

    try:                                  # 4.5: the addons added on this computer (each
        from . import addons             # guarded; one whose files changed is not started)
        addons.start_all()
    except Exception:                                              # noqa: BLE001
        pass

    # The start screen, then the analysis window; "Choose another file" there
    # comes back round to the start screen, "Next movie" (the queue) and "Open"
    # on a run (start screen, Compare) open that movie directly.
    # 4.0: long jobs (exports, copies, uploads, fetching movies) run in the task center;
    # its Qt side is made once, here, in the window thread
    from . import tasks
    tasks.qt_bridge()
    try:
        return run_loop(_QtUI(app, pick_user))
    finally:
        finish_background()                   # running exports / uploads: ask first
        from . import transfers
        transfers.program_end(shutdown=False)  # the quit backup (options) - only here
        tasks.center().shutdown(5)
        try:                              # 4.5: addons end (each guarded)
            from . import addons
            addons.stop_all()
        except Exception:                                          # noqa: BLE001
            pass
        stop_workers()
        stop_troubleshooters()
        delete_closed_windows()
        try:                              # 4.4: after an update, open again by itself
            from . import updater
            updater.restart_if_asked()
        except Exception:                                          # noqa: BLE001
            pass


def _job_words(active) -> str:
    from collections import Counter
    c = Counter(t.kind for t in active)
    return ", ".join(f"{n} {k}" for k, n in c.items())


def ask_finish(active) -> str:
    """'wait' | 'cancel' | 'quit' - the question at the real end (tests replace it)."""
    from PySide6.QtWidgets import QMessageBox
    n = len(active)
    box = QMessageBox(QMessageBox.Question, "Background jobs still running",
                      f"{n} background job{'s are' if n != 1 else ' is'} still running "
                      f"({_job_words(active)}).\n\nWait for {'them' if n != 1 else 'it'} "
                      f"(recommended - a cut-off export is incomplete), cancel "
                      f"{'them' if n != 1 else 'it'}, or quit anyway?")
    wait = box.addButton("Wait for them", QMessageBox.AcceptRole)
    cancel = box.addButton("Cancel them", QMessageBox.DestructiveRole)
    box.addButton("Quit anyway", QMessageBox.RejectRole)
    box.setDefaultButton(wait)
    box.exec()
    c = box.clickedButton()
    return "wait" if c is wait else "cancel" if c is cancel else "quit"


def finish_background(ask=None, pump=None, limit: float = 6 * 3600.0) -> str:
    """4.0: at the real end, background jobs (exports, uploads, copies) still running
    are not cut off silently: the user chooses to wait for them (a bar meanwhile),
    cancel them, or quit anyway. Autosaves are always waited for. Returns the choice
    ('' = nothing was running)."""
    import time
    from . import tasks
    c = tasks.center()
    # 4.3: the last autosaves first - each may start an upload or a second copy,
    # and those must be seen below (before, they were started after the question
    # and could be cut off without a word)
    end = time.time() + 30.0
    while any(t.kind == "autosave" for t in c.active()) and time.time() < end:
        if pump is not None:
            pump()
        time.sleep(0.02)
    active = [t for t in c.active() if t.kind != "autosave"]
    if not active:
        c.wait_all(30)
        return ""
    choice = (ask or ask_finish)(active)
    if choice == "cancel":
        for t in active:
            t.cancel()
        c.wait_all(10)
        return choice
    if choice != "wait":
        return choice
    dlg = None
    if pump is None:
        try:
            from PySide6.QtWidgets import QApplication, QProgressDialog
            dlg = QProgressDialog("Waiting for the background jobs to finish ...", "Quit now",
                                  0, 0)
            dlg.setWindowTitle("Finishing")
            dlg.setMinimumDuration(0)
            dlg.show()
            pump = QApplication.processEvents
        except Exception:                                          # noqa: BLE001
            pump = lambda: None                                    # noqa: E731
    t0 = time.time()
    while c.active() and time.time() - t0 < limit:
        if dlg is not None:
            left = c.active()
            dlg.setLabelText(f"Waiting for {_job_words(left)} ...\n"
                             + "\n".join(t.summary() for t in left[:4]))
            if dlg.wasCanceled():
                break
        pump()
        time.sleep(0.05)
    if dlg is not None:
        dlg.close()
    return choice


def stop_workers(timeout: float = 10.0) -> bool:
    """4.0: the tracker's worker processes (manual.worker_pool) end with the program -
    none left behind. True when they stopped."""
    import threading
    try:
        from . import manual
    except Exception:                                              # noqa: BLE001
        return True
    with manual._PROCS_LOCK:
        ex, manual._PROCS = manual._PROCS, None
        manual._PROCS_FAILED = True
    if ex is None:
        return True
    t = threading.Thread(target=lambda: ex.shutdown(wait=True, cancel_futures=True),
                         daemon=True)
    t.start()
    t.join(timeout)
    return not t.is_alive()


def stop_troubleshooters(timeout: float = 5.0) -> bool:
    """4.4: an ROI troubleshooter that was closed while it was still trying an idea has
    a thread that goes on for a moment. It is told to stop and waited for here, before
    the windows are deleted (gui/troubledlg.stop_all). True when none is left running;
    nothing to do when the troubleshooter was never opened."""
    mod = sys.modules.get(f"{__package__}.gui.troubledlg")
    if mod is None:
        return True
    try:
        return bool(mod.stop_all(timeout))
    except Exception:                                              # noqa: BLE001
        return False


def delete_closed_windows() -> int:
    """4.4: at the very end, the windows that were closed are deleted here, one by one.

    Qt keeps a closed window in memory until it is deleted, so at the end of a session
    there are many (every start window, every Compare window, every box that was
    opened). Left alone, PySide deletes them all while Python shuts down, in no
    particular order - and, rarely, that order crashed the program after everything
    was done and saved (seen with the Admin windows: 'closed unexpectedly' although
    nothing was wrong). A window is deleted together with everything inside it, which
    is the order Qt is made for.

    Only windows that are not shown, belong to no other window and were made by
    PeterPiper are deleted; nothing is saved, asked or changed. Not done while a job
    thread still runs. Returns how many were deleted (0 on any problem: best effort)."""
    try:
        import shiboken6
        from PySide6.QtWidgets import QApplication

        from .gui import workers
        app = QApplication.instance()
        if app is None or workers.running():
            return 0
        n = 0
        for w in list(QApplication.topLevelWidgets()):
            try:
                if (shiboken6.isValid(w) and w.parent() is None and not w.isVisible()
                        and shiboken6.ownedByPython(w)):
                    shiboken6.delete(w)
                    n += 1
            except Exception:                                      # noqa: BLE001
                continue
        return n
    except Exception:                                              # noqa: BLE001
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
