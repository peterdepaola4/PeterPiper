"""
PeterPiper 4.5: the queue's right-click menu on the start window.

A) on the 'Continue your queue' choice: the entries and their hover texts; Show
   the queue; take the next movie off; take the finished ones off; start the
   queue again; empty it (two clicks: an entry inside an entry); no file is
   touched; the choice's text follows.
B) on a row of the Queue list: the same menu about that movie (open it, take it
   off); nothing is shown for an empty list.
C) batchqueue.remove_many / restart: one write and one 'queue_changed' each, none
   when there is nothing to change; the order stays.

Made-up movies only (files that are never read). Run:
    python dev_tests/test_v45_queue.py
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_queue"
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

from PySide6.QtCore import Qt                                         # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox      # noqa: E402

APP = QApplication(sys.argv)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))

from peterpiper import batchqueue, events, users                      # noqa: E402
from peterpiper.gui import setup as SU                                # noqa: E402
from peterpiper.gui import theme as TH                                # noqa: E402
from peterpiper.nd2io import ImageSource                              # noqa: E402

N = [0]
FAILS = []


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
    else:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""), flush=True)


def pump(sec=0.2):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.01)


class FakeMovie(ImageSource):
    def __init__(self, path, position=0):
        self.path = str(path)
        self.channels = ["Cy5", "GFP"]
        self.n_timepoints = 6
        self.height, self.width = 48, 64
        self.um_per_px = 0.5
        self.bit_depth, self.objective = 16, "Plan Apo 60x"
        self.n_positions = 1
        self.position = int(position)
        self.closed = False

    def seconds_per_frame(self):
        return 30.0

    def frame_times(self):
        return np.arange(self.n_timepoints, dtype=float) * 30.0

    def frame(self, t):
        return np.zeros((len(self.channels), self.height, self.width), np.uint16)

    def close(self):
        self.closed = True


SU.open_source = lambda path, position=0: FakeMovie(path, position)

MOVIES = OUT / "movies"
MOVIES.mkdir()
Q = []
for _i in range(5):
    _p = MOVIES / f"dish{_i + 1}.nd2"
    _p.write_bytes(b"not a real nd2 " * 10)
    Q.append(str(_p))

if "Test User" not in users.all_users():
    users.add_user("Test User")
users.activate("Test User")
TH.apply(APP, "midnight", 10.0)


def fill():
    """5 movies: exported, saved, skipped, to do, to do."""
    batchqueue.clear()
    batchqueue.set_items(Q)
    batchqueue.mark(Q[0], "exported")
    batchqueue.mark(Q[1], "saved")
    batchqueue.mark(Q[2], "skipped")


def texts(menu):
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def window():
    d = SU.SetupDialog()
    d.resize(1366, 768)
    d.show()
    pump(0.2)
    return d


# ======================================================================== A
def part_a():
    fill()
    d = window()
    ok("A the queue choice has a right-click menu and its hover text says so",
       d.btn_queue.contextMenuPolicy() == Qt.CustomContextMenu
       and "Right-click" in d.btn_queue.toolTip() and d.btn_queue.text()
       == "Continue your queue (2 left)", d.btn_queue.text())
    m = d._queue_menu(None)
    want = ["Open the next movie", "Show the queue", "Take the next movie off the queue",
            "Take the finished movies off (3)", "Start the queue again (all 5 to do)",
            "Empty the queue (5 movies)"]
    ok("A its entries, in order", texts(m) == want, str(texts(m)))
    acts = d._queue_actions
    tips = [a.toolTip() for a in acts.values()]
    ok("A every entry has a hover text of its own; open / take off name the next movie",
       all(t and t != a.text() for t, a in zip(tips, acts.values()))
       and "dish4.nd2" in acts["open"].toolTip() and "dish4.nd2" in acts["remove"].toolTip()
       and "not touched" in acts["remove"].toolTip(), str(tips))
    try:
        m.ensurePolished()
        m.adjustSize()
        m.grab().save(str(SHOTS / "v45_queue_menu.png"))
    except Exception:                                              # noqa: BLE001
        pass
    d.tabs.setCurrentIndex(0)
    acts["show"].trigger()
    ok("A 'Show the queue' turns to the Queue list", d.tabs.currentIndex() == 1)
    empty_menu = [a for a in m.actions() if a.menu() is not None]
    ok("A 'Empty the queue' only opens a second entry - one click empties nothing",
       len(empty_menu) == 1 and texts(empty_menu[0].menu()) == ["Yes, take all 5 off the queue"]
       and len(batchqueue.items()) == 5, str([texts(a.menu()) for a in empty_menu]))

    acts["remove"].trigger()
    pump(0.1)
    ok("A 'Take the next movie off': only that one leaves; the choice follows",
       [it["nd2"] for it in batchqueue.items()] == [Q[0], Q[1], Q[2], Q[4]]
       and d.btn_queue.text() == "Continue your queue (1 left)"
       and "dish5.nd2" in d.btn_queue.sub_text() and d.tree_queue.topLevelItemCount() == 4,
       d.btn_queue.text())
    d._queue_menu(None)
    d._queue_actions["remove_done"].trigger()
    pump(0.1)
    m2 = d._queue_menu(None)
    ok("A 'Take the finished movies off': saved, exported and skipped leave, to do stays",
       batchqueue.items() == [{"nd2": Q[4], "status": "todo"}]
       and texts(m2) == ["Open the next movie", "Show the queue",
                         "Take the next movie off the queue", "Empty the queue (1 movie)"],
       str(texts(m2)))
    one = [a for a in m2.actions() if a.menu() is not None][0].menu()
    ok("A one movie left: the inner entry says 'it'", texts(one) == ["Yes, take it off the queue"],
       str(texts(one)))
    ok("A no file was touched", all(Path(p).is_file() and Path(p).stat().st_size == 150
                                     for p in Q))

    fill()
    d._refresh_queue()
    d._queue_menu(None)
    d._queue_actions["restart"].trigger()
    pump(0.1)
    its = batchqueue.items()
    ok("A 'Start the queue again': every movie is to do, same order; the choice says 5 left",
       [it["nd2"] for it in its] == Q and all(it["status"] == "todo" for it in its)
       and d.btn_queue.text() == "Continue your queue (5 left)"
       and "dish1.nd2" in d.btn_queue.sub_text(), d.btn_queue.text())
    m3 = d._queue_menu(None)
    ok("A ... and with nothing finished the two 'finished' entries are not offered",
       texts(m3) == ["Open the next movie", "Show the queue",
                     "Take the next movie off the queue", "Empty the queue (5 movies)"],
       str(texts(m3)))
    d.tabs.setCurrentIndex(1)
    d._queue_actions["empty"].trigger()
    pump(0.1)
    ok("A the inner entry empties the queue; the choice disappears",
       batchqueue.items() == [] and not d.btn_queue.isVisible()
       and d.tree_queue.topLevelItemCount() == 0 and d.tabs.currentIndex() == 0)

    fill()
    d._refresh_queue()
    d._queue_menu(None)
    d._queue_actions["open"].trigger()
    ok("A 'Open the next movie' asks for the next one to do, as a click does",
       d.open_request == {"nd2": Q[3], "run": None} and d.result() == QDialog.Accepted,
       str(d.open_request))


# ======================================================================== B
def part_b():
    fill()
    d = window()
    ok("B the Queue list has a right-click menu and its hover text says so",
       d.tree_queue.contextMenuPolicy() == Qt.CustomContextMenu
       and "Right-click" in d.tree_queue.toolTip())
    m = d._queue_menu(Q[1])
    ok("B on a row: about that movie, no 'Show the queue'",
       texts(m) == ["Open this movie", "Take this movie off the queue",
                    "Take the finished movies off (3)", "Start the queue again (all 5 to do)",
                    "Empty the queue (5 movies)"]
       and "dish2.nd2" in d._queue_actions["remove"].toolTip(), str(texts(m)))
    d._queue_actions["remove"].trigger()
    pump(0.1)
    ok("B 'Take this movie off': that row leaves, the others keep order and status",
       batchqueue.items() == [{"nd2": Q[0], "status": "exported"},
                              {"nd2": Q[2], "status": "skipped"},
                              {"nd2": Q[3], "status": "todo"}, {"nd2": Q[4], "status": "todo"}]
       and d.tree_queue.topLevelItemCount() == 4)
    d._queue_menu(Q[4])
    d._queue_actions["open"].trigger()
    ok("B 'Open this movie' asks for that movie",
       d.open_request == {"nd2": Q[4], "run": None}, str(d.open_request))

    batchqueue.clear()
    d = window()
    shown = []
    real = d._queue_menu
    d._queue_menu = lambda nd2=None: shown.append(nd2) or real(nd2)
    d._queue_row_menu(d.tree_queue.viewport().rect().center())
    ok("B an empty Queue list shows no menu", shown == [] and not d.btn_queue.isVisible())


# ======================================================================== C
def part_c():
    fill()
    heard = []
    fn = events.on("queue_changed", lambda **k: heard.append(1))
    try:
        batchqueue.remove_many([Q[0], Q[4], str(MOVIES / "never_there.nd2")])
        ok("C remove_many: the named ones leave in one go (one 'queue_changed')",
           [it["nd2"] for it in batchqueue.items()] == [Q[1], Q[2], Q[3]] and heard == [1],
           str(heard))
        batchqueue.remove_many([Q[0]])
        ok("C ... nothing to take off: nothing is written", heard == [1])
        batchqueue.restart()
        ok("C restart: all to do, same order (one 'queue_changed')",
           batchqueue.items() == [{"nd2": p, "status": "todo"} for p in (Q[1], Q[2], Q[3])]
           and heard == [1, 1], str(heard))
        batchqueue.restart()
        ok("C ... already all to do: nothing is written", heard == [1, 1])
    finally:
        events.off("queue_changed", fn)
        batchqueue.clear()


PARTS = {"A": part_a, "B": part_b, "C": part_c}

if __name__ == "__main__":
    for key in ([a.upper() for a in sys.argv[1:]] or list(PARTS)):
        PARTS[key]()
    print(f"{N[0]}/{N[0] + len(FAILS)} checks passed")
    for f in FAILS:
        print("  FAILED:", f)
    sys.exit(1 if FAILS else 0)
