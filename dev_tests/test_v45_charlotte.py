"""
Developer test (not shipped): PeterPiper 4.5 - the Charlotte's Web addon
(addons/charlotte in the repository), added and run through addons.py.
The synthetic movie only (dev_tests/synthmovie.py). No lab data.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
    QT_QPA_FONTDIR=C:/Windows/Fonts python dev_tests/test_v45_charlotte.py

A) THE FOLDER
   it is an addon (addon.json, entry file, Read me); none of its files imports
   PeterPiper's own code; its Read me says nothing of what is hidden
B) IN THE ANALYSIS WINDOW
   added: it runs; a movie's window gets the pink button at the right end of its
   bottom line - the line is no higher than without it, nothing is cut off; a cell
   added by hand grows the web, AUTO-DETECT cells do not; SAVE finishes the web
   (a kind word) and it is in the collection; the ROIs and the saved file are the
   same as without the addon; 'Open' shows the web window
C) REMOVED AND ADDED AGAIN
   removing takes the button and the window away and it hears nothing more; the
   webs are kept; added again they are there; the webs of PeterPiper 1.1 - 4.0
   are taken over once (that older file is not changed)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_charlotte"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ["PETERPIPER_RESULTS"] = str(OUT / "PeterPiper results")
os.environ["PETERPIPER_NO_UPDATE_CHECK"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(HERE))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass

from PySide6.QtWidgets import (QApplication, QLabel, QMessageBox,   # noqa: E402
                               QPushButton)

APP = QApplication.instance() or QApplication([])
QMessageBox.exec = lambda self: 0
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)

import numpy as np                                                     # noqa: E402
import synthmovie as SM                                                # noqa: E402
from peterpiper import addons as AD                                    # noqa: E402
from peterpiper import batchqueue, platforms, userprefs                # noqa: E402
from peterpiper import roifile as RF                                   # noqa: E402
from peterpiper.config import Settings                                 # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402

RESULTS = []
ADDON = REPO / "addons" / "charlotte"
W.base_font_pt()
TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
PARTS = [a.upper() for a in sys.argv[1:]] or ["A", "B", "C"]


def _no_bin(path, *a, **k):                       # (never the real Recycle Bin in a test)
    shutil.rmtree(path, ignore_errors=True)
    return ""


platforms.move_to_trash = _no_bin


def ok(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f"  [{extra}]" if extra != "" else ""),
          flush=True)


def pump(sec=0.2):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.005)


def wait(w, limit=120):
    t = time.time()
    pump(0.2)
    while (w._busy_now() or w.bg_busy() or w.retracking()) and time.time() - t < limit:
        pump(0.05)
    pump(0.3)


def movie(name: str):
    d = OUT / "data"
    d.mkdir(parents=True, exist_ok=True)
    src, exp = SM.load(d / f"OUTPUT_{name}" / "results")
    exp.nd2_path = str(d / f"{name}.nd2")
    Path(exp.out_dir).mkdir(parents=True, exist_ok=True)
    if not Path(exp.nd2_path).exists():
        Path(exp.nd2_path).write_bytes((f"stands in for {name} " * 40).encode())
    return src, exp


def make_window(name: str, size=(1366, 728)):
    from peterpiper.gui.clickwin import ClickWindow
    ClickWindow._ask_previous_run = lambda self, runs, **k: None
    src, exp = movie(name)
    w = ClickWindow(src, exp, Settings(baseline_timepoint=2))
    w._paths_ok = lambda *a, **k: True
    w.resize(*size)
    w.show()
    t0 = time.time()
    while not w._offered and time.time() - t0 < 30:
        pump(0.1)
    pump(0.3)
    return w


def by_hand(w, which):
    """Click the cells `which` (numbers of the synthetic movie) by hand."""
    w.cmb_comp.setCurrentIndex(w.cmb_comp.findData("nucleus"))
    w._set_tool("add")
    for i in which:
        y, x = SM.centres(0)[i]
        w._on_point(x, y, False)
        pump(0.15)
    w._set_tool(None)
    wait(w)


def roi_bytes(w) -> list:
    return [(tuple(int(v) for v in c["nucleus"].bbox), c["nucleus"].mask.tobytes())
            for c in w.cells if "nucleus" in c]


def store() -> dict:
    return userprefs.load("addon_charlotte")


def close(w) -> None:
    w._dirty = False
    w.close()
    pump(0.3)


def pink(w):
    return [b for b in w.statusBar().findChildren(QPushButton)
            if b.objectName() == "charlotteButton"]


# ==========================================================================
#  A) the folder
# ==========================================================================
def part_a():
    m = AD.read_manifest(ADDON)
    ok("A1 it is an addon: its name, one line, entry file and Read me",
       m["id"] == "charlotte" and m["name"] == "Charlotte's Web"
       and m["about"] == "A web that grows as you analyse movies" and m["entry"] == "addon.py"
       and m["readme"] == "README.md" and m["needs"] == "4.5" and m["licence"] == "MIT", m)
    files = sorted(p.name for p in ADDON.iterdir() if p.is_file())
    ok("A1 ONE folder with its scripts and its Read me",
       files == ["README.md", "addon.json", "addon.py", "draw.py", "host.py", "themes.py",
                 "web.py", "words.py"], files)
    code = {p.name: p.read_text(encoding="utf-8") for p in ADDON.glob("*.py")}
    bad = [n for n, t in code.items()
           if "import peterpiper" in t or "from peterpiper" in t or "from .." in t]
    ok("A2 none of its files imports PeterPiper's own code (host.py is the one link)",
       not bad, bad)
    readme = (ADDON / "README.md").read_text(encoding="utf-8").lower()
    ok("A3 its Read me: what it does, what it does not, how to add and remove it",
       all(x in readme for x in ("what it does", "what it does not", "add it", "remove it",
                                 "never reads, changes or writes your analysis")))
    ok("A3 ... and nothing of what is hidden",
       not any(x in readme for x in ("hidden", "secret", "cheat", "easter", "hold ")), "")
    about = json.loads((ADDON / "addon.json").read_text(encoding="utf-8"))
    ok("A3 addon.json names no person", "@" not in json.dumps(about)
       and about.get("author") == "the PeterPiper project", about.get("author"))


# ==========================================================================
#  B) in the analysis window
# ==========================================================================
def part_b():
    batchqueue.clear()
    # without the addon: the bottom line's height, the ROIs and the saved file
    w0 = make_window("movie_plain")
    h0 = w0.statusBar().height()
    side0 = w0.height()
    by_hand(w0, [5, 9])
    rois0 = roi_bytes(w0)
    p0 = w0._save_rois(silent=True)
    st0, comps0 = RF.load_roi_state(p0)
    ok("B0 without the addon: no pink button", pink(w0) == [] and len(rois0) == 2)
    close(w0)

    row = AD.add(ADDON)
    ok("B1 added: it runs, and it has a window of its own to open",
       row["state"] == AD.OK and row["running"] and row["can_open"]
       and row["name"] == "Charlotte's Web" and row["version"] == "1.0", row.get("note"))
    w = make_window("movie_web")
    btn = pink(w)
    ok("B2 a movie's window: the pink button at the right end of its bottom line",
       len(btn) == 1 and "Charlotte's Web" in btn[0].text() and btn[0].isVisibleTo(w)
       and "little game" in btn[0].toolTip(), [b.text() for b in btn])
    b = btn[0]
    sb = w.statusBar()
    ok("B2 the bottom line is no higher than without it, and the window no bigger",
       sb.height() <= h0 and w.height() == side0, (sb.height(), h0, w.height(), side0))
    ok("B2 the button is shown whole, inside the line",
       b.fontMetrics().horizontalAdvance(b.text()) <= b.width()
       and b.geometry().top() >= 0 and b.geometry().bottom() <= sb.height()
       and b.mapTo(w, b.rect().bottomRight()).x() <= w.width(),
       (b.width(), b.height(), sb.height()))
    view = next(a.menu() for a in w.menuBar().actions()
                if a.menu() is not None and a.text().replace("&", "").lower() == "view")
    ok("B2 ... and 'Charlotte's Web' in the View menu",
       any(a.text() == "Charlotte's Web" for a in view.actions()))
    key_n = lambda: [int(x.get("n", 0)) for x in store().get("growing", {}).values()]  # noqa: E731
    ok("B3 the movie's web has started (nothing drawn yet)", key_n() == [0], key_n())
    by_hand(w, [5, 9])
    ok("B3 two cells added by hand: the web has grown twice", key_n() == [2], key_n())
    ok("B3 the ROIs are the same as without the addon, byte for byte", roi_bytes(w) == rois0)
    w._auto_select()
    wait(w)
    n_auto = len([c for c in w.cells if c])
    ok("B3 AUTO-DETECT cells do not grow it", key_n() == [2] and n_auto > 2, (key_n(), n_auto))
    w._undo()                                         # (back to the two cells by hand)
    wait(w)
    p1 = w._save_rois(silent=True)
    pump(0.3)
    st1, comps1 = RF.load_roi_state(p1)
    d = store()
    web = (d.get("collection") or [{}])[-1]
    from pp_addon_charlotte.words import WORDS
    ok("B4 SAVE finishes the web: in the collection, with a kind word and the date",
       len(d.get("collection", [])) == 1 and d.get("growing") == {} and web.get("done")
       and web.get("word") in WORDS and int(web.get("n", 0)) == 2 and web.get("date")
       and web.get("movie") == "movie_web" and not web.get("queued"),
       {k: web.get(k) for k in ("word", "n", "movie", "queued")})
    same = [k for k in ("excl", "t0", "cells", "rules", "baseline", "made")
            if st0.get(k) != st1.get(k)]
    ok("B4 the saved file holds the same ROIs and choices as without the addon",
       not same and all(np.array_equal(a.mask, b2.mask) and tuple(a.bbox) == tuple(b2.bbox)
                        for a, b2 in zip(comps0["nucleus"], comps1["nucleus"]))
       and len(comps0["nucleus"]) == len(comps1["nucleus"]) == 2, same)
    ui = AD.open_addon("charlotte", w)
    pump(0.5)
    shown = [x.text() for x in ui.findChildren(QLabel) if x.isVisibleTo(ui)] if ui else []
    ok("B5 the game's window says nothing of another part of PeterPiper",
       ui is not None and not any("auto-select" in s.lower() or "smart" in s.lower() for s in shown),
       [s for s in shown if "mart" in s])
    ok("B5 'Open': the web window, with the finished web",
       ui is not None and ui.isVisible() and "Charlotte" in ui.windowTitle()
       and ui.width() <= 1366 and ui.height() <= 728, getattr(ui, "windowTitle", lambda: "")())
    if ui is not None:
        ui.grab().save(str(SHOTS / "v45_charlotte_window.png"))
        ui.show_page(ui.PAGE_COLL)
        pump(0.3)
        ui.grab().save(str(SHOTS / "v45_charlotte_collection.png"))
    w.grab().save(str(SHOTS / "v45_charlotte_analysis.png"))
    return w, ui


# ==========================================================================
#  C) removed and added again
# ==========================================================================
def part_c(w, ui):
    before = store()
    ok("C1 remove: off the list", AD.remove("charlotte") and AD.get("charlotte") is None)
    pump(0.3)
    gone = True
    try:
        gone = ui is None or not ui.isVisible()
    except RuntimeError:
        pass
    view = next(a.menu() for a in w.menuBar().actions()
                if a.menu() is not None and a.text().replace("&", "").lower() == "view")
    ok("C1 the pink button, the View entry and the web window are gone",
       pink(w) == [] and gone and not any(a.text() == "Charlotte's Web" for a in view.actions()))
    by_hand(w, [12])
    after = store()
    ok("C1 it hears nothing more; the webs are kept",
       after.get("collection") == before["collection"] and after.get("growing") == before["growing"]
       and userprefs.path("addon_charlotte").is_file() and len(before["collection"]) == 1,
       (len(after.get("collection", [])), after.get("growing")))
    ok("C1 nothing of it is left loaded",
       not any(k.startswith("pp_addon_charlotte") for k in sys.modules))
    close(w)
    row = AD.add(ADDON)
    w2 = make_window("movie_again")
    ok("C2 added again: it runs, the webs are there, the next window has its button",
       row["state"] == AD.OK and len(store().get("collection", [])) == 1 and len(pink(w2)) == 1)
    close(w2)
    # the webs of PeterPiper 1.1 - 4.0: taken over once
    AD.stop_all()
    old = dict(before, collection=before["collection"] * 2)
    old.pop("taken_over", None)
    userprefs.path("addon_charlotte").unlink()
    userprefs.save("charlotte", old)
    old_bytes = userprefs.path("charlotte").read_bytes()
    AD.start_all()
    from pp_addon_charlotte import web as WEB
    got = WEB._load()
    ok("C3 the webs of PeterPiper 1.1 - 4.0 are taken over the first time",
       len(got["collection"]) == 2 and store().get("taken_over")
       and len(store()["collection"]) == 2, len(got["collection"]))
    ok("C3 ... that older file is not changed",
       userprefs.path("charlotte").read_bytes() == old_bytes)
    AD.remove("charlotte")


def main():
    w = ui = None
    if "A" in PARTS:
        print("--- A", flush=True)
        part_a()
    if "B" in PARTS:
        print("--- B", flush=True)
        w, ui = part_b()
    if "C" in PARTS and w is not None:
        print("--- C", flush=True)
        part_c(w, ui)
    bad = [n for n, good in RESULTS if not good]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} checks passed"
          + (f" - {len(bad)} failures" if bad else ""))
    for n in bad:
        print("  FAILED:", n)
    return 1 if bad else 0


if __name__ == "__main__":
    code = main()
    try:
        from peterpiper import tasks as TK
        from peterpiper.app import stop_workers
        TK.center().wait_all(30)
        stop_workers()
    except Exception:                                                  # noqa: BLE001
        pass
    sys.stdout.flush()
    sys.exit(code)
