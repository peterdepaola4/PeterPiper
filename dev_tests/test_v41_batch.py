"""
Developer test (not shipped): PeterPiper 4.1 - Charlotte's Web removed, batch
analysis cleaned up (smoother, same numbers).

    MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v41_batch.py

A) no Charlotte's Web anywhere: no gui/charlotte*.py, the module cannot be imported, no
   'charlotte' in any file of the program (app/peterpiper), no installer in app.py, no
   catalogue entry, no extras row or pink button in the analysis window, no app-wide
   key watcher, no event listener from it.
B) old files load: a user whose folder still holds charlotte.json (collection, tray,
   growing webs, an open window) and 'charlotte' among the found extras: found(),
   hidden_count(), the Hidden extras window, the name in the user list, an analysis
   window, export + import of the profile - all without errors; charlotte.json is
   left as it was (never read).
C) the other hidden extras still work: 20 logo clicks -> palettes (every theme
   offered), 100 clicks -> the crown (and the Developer role offered), 20 clicks +
   typing 'peter' -> the crown, the Help menu's Achievements entry once found.
D) a batch run (Batch analyse, 3 synthetic movies, the automatic path): every movie
   'automatic - check', 16 nuclei found and included, and the measurements identical
   to 4.0's (a digest of every Measurements array, made with 4.0.1 before the change).
E) the UI stays responsive during that batch: a 10 ms heartbeat timer never waits
   more than MAX_GAP_MS, the UI thread is busy for less than half the time (4.0 kept
   it at ~66 % spinning processEvents), each movie's window is freed before the next
   one opens, the progress bar is updated at most a few times per 100 ms.
F) the pieces: the progress gate (200 reports in a row -> a handful shown, the last
   one shown a moment later, never over a reset); batchqueue.mark with no change
   writes nothing and sends no queue_changed; position(nd2, items); queue_changed
   sent from a worker thread updates the window's queue line on the UI thread; the
   batch's background search runs in a thread and gives the same region.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v41_batch"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(HERE))

import numpy as np                                                    # noqa: E402
from PySide6.QtCore import QTimer                                     # noqa: E402
from PySide6.QtTest import QTest                                      # noqa: E402
from PySide6.QtWidgets import (QApplication, QDialog, QLineEdit, QMessageBox,  # noqa: E402
                               QPushButton, QVBoxLayout)

APP = QApplication(sys.argv)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))

import synthmovie as SM                                               # noqa: E402
from peterpiper import achievements as A                              # noqa: E402
from peterpiper import batchqueue, events, nd2io, userprefs, users    # noqa: E402
from peterpiper.config import Experiment, Settings                    # noqa: E402

MAX_GAP_MS = 500           # 4.0 / 4.1 here: ~110 / ~75 ms; a lab movie's background: 1590 / 36
# 4.0.1's measurements of the three synthetic movies (see digest())
REFERENCE = ["b24e1cc7ed4e080b", "0a590cb4bdd93402", "f0bb6837492c8297"]

N = [0]
FAILS = []


def ok(name, cond, extra=""):
    N[0] += 1
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""), flush=True)


def pump(sec=0.2):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.005)


def become(name):
    if name not in users.list_users():
        users.add_user(name)
    users.activate(name)


# ------------------------------------------------------------ synthetic movies
_Z = np.load(SM.FILE)
_FR = _Z["frames"]


class Synth(nd2io.ImageSource):
    """The shipped synthetic movie, shifted and brighter per k: three different movies."""

    def __init__(self, path, k):
        self.path = str(path)
        self.channels = [str(c) for c in _Z["channels"]]
        self.n_timepoints, self.height, self.width = _FR.shape[0], SM.H, SM.W
        self.fr = np.roll(_FR, 7 * k, axis=3) + np.uint16(25 * k)

    def frame(self, t):
        return self.fr[int(t)]

    def close(self):
        pass


def _open_source(path):
    return Synth(path, int(Path(path).stem[-1]))


def _describe(src, out_dir=None):
    e = Experiment(nd2_path=src.path, out_dir=str(out_dir), channels=list(src.channels),
                   n_timepoints=src.n_timepoints, width=SM.W, height=SM.H,
                   um_per_px=float(_Z["um_per_px"]),
                   seconds_per_frame=float(_Z["seconds_per_frame"]))
    e.export_tiffs = False
    return e


nd2io.open_source, nd2io.describe = _open_source, _describe


def digest(comps) -> str:
    """Every Measurements array of every compartment (rounded to 1e-6), the cells and
    which are included."""
    h = hashlib.sha256()
    for c in sorted(comps):
        d = comps[c]
        h.update(c.encode())
        h.update(json.dumps(sorted(map(str, d["cells"]))).encode())
        h.update(json.dumps({str(k): v for k, v in d["include"].items()}, sort_keys=True).encode())
        for key in ("mean", "background", "area_px", "n_saturated", "quality", "sum",
                    "background_sum", "background_npx"):
            v = getattr(d["M"], key, None)
            if v is None:
                continue
            h.update(key.encode())
            h.update(np.round(np.nan_to_num(np.asarray(v, dtype=float), nan=-1.0), 6).tobytes())
    return h.hexdigest()[:16]


# ===================================================================== A
def part_a():
    print("\n=== A) no Charlotte's Web ===", flush=True)
    pkg = REPO / "app" / "peterpiper"
    ok("A no gui/charlotte*.py", not list((pkg / "gui").glob("charlotte*")))
    try:
        importlib.import_module("peterpiper.gui.charlotte")
        gone = False
    except ImportError:
        gone = True
    ok("A the module cannot be imported", gone)
    hits = []
    for p in pkg.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts:
            if b"charlotte" in p.read_bytes().lower():
                hits.append(str(p.relative_to(pkg)))
    ok("A no 'charlotte' in any file of the program (app/peterpiper)", not hits, str(hits[:5]))
    from peterpiper import app as APPMOD
    ok("A app.py installs nothing of it", not hasattr(APPMOD, "_install_charlotte"))
    ok("A the hidden extras are palettes and crown only",
       sorted(A.CATALOGUE) == ["crown", "palettes"] and not hasattr(A, "REQUIRES")
       and not hasattr(A, "WEB_EMOJI") and not hasattr(A, "web_count"))
    become("Tester A")
    w = window("plain")
    btns = [b.text() for b in w.findChildren(QPushButton)]
    ok("A the analysis window: no extras row, no pink button",
       not hasattr(w, "extras_bar") and not any("charlotte" in t.lower() for t in btns),
       str([t for t in btns if "web" in t.lower()]))
    acts = [a.text() for m in w.menuBar().actions() if m.menu() for a in m.menu().actions()]
    ok("A ... and no menu entry for it", not any("charlotte" in t.lower() for t in acts))
    ok("A no app-wide key watcher", not any(type(o).__name__ == "KeyWatcher"
                                            for o in APP.children()))
    mods = {getattr(fn, "__module__", "") or "" for fns in events._listeners.values()
            for fn in fns}
    ok("A no event listener of it", not any("charlotte" in m for m in mods), str(sorted(mods)))
    close(w)


# ===================================================================== B
def part_b():
    print("\n=== B) old files with Charlotte's Web in them ===", flush=True)
    become("Old Web")
    old = {"collection": [{"id": "w1", "seed": 5, "n": 3}], "tray": [{"id": "w2"}],
           "growing": {"x": {"id": "w3", "n": 1}}, "seeds": [5, 6], "started": 3,
           "window": {"geo": [10, 10, 400, 400], "closed": False}}
    userprefs.save("charlotte", old)
    userprefs.save("achievements", {"found": {"palettes": "2026-11-01T09:00:00",
                                              "charlotte": "2026-11-02T09:00:00"}})
    raw = userprefs.path("charlotte").read_bytes()
    try:
        f = A.found()
        res = (A.unlocked("palettes"), A.hidden_count(), A.name_flair("Old Web"))
        err = ""
    except Exception as e:                                         # noqa: BLE001
        res, err = None, repr(e)
    ok("B found / hidden_count / name_flair work", res is not None and res[0] and res[1] == 1
       and res[2] == {"prefix": "", "suffix": "", "bold": False, "colour": None}, err or str(res))
    ok("B ... the old key is kept in the file, not counted", "charlotte" in f)
    from peterpiper.gui.eggsdlg import AchievementsDialog
    d = AchievementsDialog()
    ok("B the Hidden extras window: palettes only, 1 more hidden",
       d.rows == ["palettes"] and d.hidden == 1, f"{d.rows} {d.hidden}")
    d.close()
    w = window("oldweb")
    ok("B an analysis window opens; its Achievements entry is there",
       w.isVisible() and w._act_eggs.isVisible())
    close(w)
    zp = users.export_profile("Old Web", OUT / "old web.zip")
    users.deactivate()
    try:
        r = users.import_profile(zp, into=None)
        err = ""
    except Exception as e:                                         # noqa: BLE001
        r, err = None, repr(e)
    ok("B the profile (with charlotte.json) exports and imports", r is not None, err or str(r))
    become("Old Web")
    ok("B charlotte.json left exactly as it was", userprefs.path("charlotte").read_bytes() == raw)


# ===================================================================== C
def part_c():
    print("\n=== C) the other hidden extras ===", flush=True)
    from peterpiper.gui import theme as TH
    from peterpiper.gui import widgets as W
    become("Extra P")
    dlg = QDialog()
    lay = QVBoxLayout(dlg)
    logo = W.LogoLabel(70)
    lay.addWidget(logo)
    ed = QLineEdit()
    lay.addWidget(ed)
    dlg.show()
    pump(0.1)
    got = ""
    for i in range(20):
        got = logo.logo_clicked(100.0 + i) or got
    ok("C 20 logo clicks: the palettes, every theme offered",
       got == "palettes" and A.unlocked("palettes")
       and set(TH.available_names()) == set(TH.THEMES), got)
    become("Extra C")
    got = ""
    for i in range(100):
        got = logo.logo_clicked(1000.0 + i) or got
    ok("C 100 logo clicks: the crown", got == "crown" and A.unlocked("crown"), got)
    ok("C ... the Developer role is offered", users.roles_offered("Extra C")
       == ["user", "admin", "developer"], str(users.roles_offered("Extra C")))
    ok("C ... the crown before the name", A.name_flair("Extra C")["prefix"] == A.CROWN)
    become("Extra W")
    W._EXTRAS["streak20"] = False
    for i in range(20):
        logo.logo_clicked(5000.0 + i)
    dlg.activateWindow()
    ed.setFocus()
    pump(0.1)
    QTest.keyClicks(ed, "peter")
    pump(0.1)
    ok("C 20 clicks + typing 'peter': the crown; the keys reach the field",
       A.unlocked("crown") and ed.text() == "peter", ed.text())
    dlg.close()


# ===================================================================== D + E
def part_de():
    print("\n=== D) a batch run: same results;  E) the UI stays responsive ===", flush=True)
    become("Batch")
    from peterpiper.gui import clickwin, workers
    from peterpiper.gui import widgets as W
    from peterpiper.gui.batchdlg import BatchDialog
    paths = []
    for k in range(3):
        p = OUT / "movies" / f"movie{k}.nd2"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")
        paths.append(str(p))
    digests, bars, live = [], [], []
    real_export = clickwin.ClickWindow._run_export

    def run_export(self, comps, keys):
        digests.append(digest(comps))
        return real_export(self, comps, keys)
    real_update = W.ProgressStrip.update

    def bar_update(self, *a, **k):
        bars.append(time.perf_counter())
        live.append(sum(1 for x in QApplication.topLevelWidgets()
                        if isinstance(x, clickwin.ClickWindow)))
        return real_update(self, *a, **k)
    clickwin.ClickWindow._run_export = run_export
    W.ProgressStrip.update = bar_update
    s = Settings()
    s.track_rules = [{"comp": "nucleus", "a": "Cy5", "mode": "only", "b": ""}]
    dlg = BatchDialog(s, None, paths=paths)
    dlg.resize(1000, 640)
    dlg.show()
    pump(0.2)
    gaps, last = [], [0.0]

    def beat():
        t = time.perf_counter()
        gaps.append((t - last[0]) * 1000)
        last[0] = t
    hb = QTimer()
    hb.setInterval(10)
    hb.timeout.connect(beat)
    hb.start()
    last[0] = time.perf_counter()
    cpu0, t0 = time.thread_time(), time.perf_counter()
    try:
        dlg._run()
    finally:
        hb.stop()
        clickwin.ClickWindow._run_export = real_export
        W.ProgressStrip.update = real_update
    wall, cpu = time.perf_counter() - t0, time.thread_time() - cpu0
    rows = dlg.rows
    print("   rows:", [(Path(r["File"]).name, r["Status"], r["Cells found"]) for r in rows])
    ok("D every movie: 'automatic - check', 16 nuclei found and included",
       len(rows) == 3 and all(r["Status"] == "automatic - check"
                              and r["Cells found"] == "Nucleus 16"
                              and r["Cells included"] == "Nucleus 16" for r in rows),
       str([r["Status"] for r in rows]))
    ok("D the measurements are identical to 4.0's", digests == REFERENCE, str(digests))
    ok("D every export folder written", all(Path(r["Export folder"]).is_dir() for r in rows))
    g = np.array(gaps[1:] or [0.0])
    print(f"   batch {wall:.1f} s; UI thread busy {cpu:.2f} s ({100 * cpu / wall:.0f} %); "
          f"heartbeat {len(gaps)} beats, mean {g.mean():.1f} ms, p99 "
          f"{np.percentile(g, 99):.0f} ms, max {g.max():.0f} ms", flush=True)
    ok(f"E heartbeat never waits more than {MAX_GAP_MS} ms", g.max() < MAX_GAP_MS,
       f"max {g.max():.0f} ms")
    ok("E the UI thread is busy less than half the time", cpu < 0.5 * wall,
       f"{cpu:.2f} of {wall:.2f} s")
    ok("E one movie's window at a time (each freed before the next)",
       live and max(live) <= 1 and live[-1] == 0, str(live))
    per = max((int(np.searchsorted(bars, t + 0.1)) - i for i, t in enumerate(bars)), default=0)
    ok("E the progress bars: at most 5 updates in any 100 ms", per <= 5,
       f"{per} (of {len(bars)} updates)")
    dlg.close()


# ===================================================================== F
def part_f():
    print("\n=== F) the pieces ===", flush=True)
    from peterpiper.gui import widgets as W
    from peterpiper.gui.clickwin import _progress_gate
    strip = W.ProgressStrip()
    shown = []
    real = strip.update
    strip.update = lambda *a, **k: (shown.append(a), real(*a, **k))[1]
    gate = _progress_gate(strip)
    for i in range(200):
        gate(i / 400, f"Step\nitem {i}")
    n_now = len(shown)
    pump(0.25)
    ok("F progress gate: 200 reports in a row -> a few shown, the last one a moment later",
       n_now <= 2 and shown[-1][0] == 199 / 400, f"{n_now} then {len(shown)}")
    gate(0.6, "Step")
    gate(0.7, "Step")
    strip.reset("Done.")
    pump(0.25)
    ok("F ... a held-back report never overwrites a reset", strip.msg.text() == "Done.",
       strip.msg.text())
    gate(1.0, "End")
    ok("F ... the end goes through at once", shown[-1][0] == 1.0)

    become("Queue")
    q = [str(OUT / "q" / f"m{i}.nd2") for i in range(3)]
    batchqueue.set_items(q)
    seen = []
    fn = events.on("queue_changed", lambda **k: seen.append(1))
    before = userprefs.path("queue").stat().st_mtime_ns
    time.sleep(0.02)
    batchqueue.mark(q[1], "todo")
    ok("F mark with no change: no write, no queue_changed",
       not seen and userprefs.path("queue").stat().st_mtime_ns == before)
    batchqueue.mark(q[1], "saved")
    ok("F mark with a change: written + queue_changed", seen == [1]
       and batchqueue.items()[1]["status"] == "saved")
    events.off("queue_changed", fn)
    its = batchqueue.items()
    ok("F position(nd2, items) = position(nd2)", batchqueue.position(q[2], its)
       == batchqueue.position(q[2]) == (3, 3))

    # queue_changed from a worker thread -> the window's queue line on the UI thread
    w = window("m0", nd2=q[0])
    from peterpiper.gui import clickwin
    where = []
    real_uq = clickwin.ClickWindow._update_queue

    def spy(self, **k):
        where.append(threading.get_ident())
        return real_uq(self, **k)
    clickwin.ClickWindow._update_queue = spy
    try:
        w._queueChanged.disconnect()
        w._queueChanged.connect(w._update_queue)
        th = threading.Thread(target=lambda: batchqueue.mark(q[2], "skipped"))
        th.start()
        th.join()
        pump(0.2)
    finally:
        clickwin.ClickWindow._update_queue = real_uq
    ok("F queue_changed from a worker thread: the queue line is updated on the UI thread",
       where and set(where) == {threading.main_thread().ident}
       and w.lbl_queue.text() == "Movie 1 of 3", f"{len(where)} {w.lbl_queue.text()}")
    # the batch's background search in a thread = the window's own search
    from peterpiper.gui import batchdlg
    w.background = None
    ref = w._find_auto_background()
    w.background = None
    gaps, last = [], [time.perf_counter()]

    def beat():
        t = time.perf_counter()
        gaps.append((t - last[0]) * 1000)
        last[0] = t
    hb = QTimer()
    hb.setInterval(10)
    hb.timeout.connect(beat)
    hb.start()
    batchdlg._background(w)
    hb.stop()
    same = w.background is not None and ref is not None and \
        tuple(w.background.bbox) == tuple(ref.bbox) and \
        np.array_equal(np.asarray(w.background.mask), np.asarray(ref.mask))
    ok("F the batch's background search (in a thread) gives the same region",
       same and w._bg_auto, str(getattr(w.background, "area", None)))
    close(w)


# ------------------------------------------------------------------ helpers
def window(name, nd2=None):
    from peterpiper.gui.clickwin import ClickWindow
    ClickWindow._ask_previous_run = lambda self, runs, **k: None
    out = OUT / "win" / name
    out.mkdir(parents=True, exist_ok=True)
    src = Synth(nd2 or out / f"{name}0.nd2", 0)
    w = ClickWindow(src, _describe(src, out), Settings())
    w.resize(1400, 900)
    w.show()
    t0 = time.time()
    while not w._offered and time.time() - t0 < 30:
        pump(0.1)
    pump(0.2)
    return w


def close(w):
    w._dirty = False
    w.close()
    w.deleteLater()
    pump(0.2)


if __name__ == "__main__":
    for part in (part_a, part_b, part_c, part_de, part_f):
        try:
            part()
        except Exception as e:                                     # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"{part.__name__} ran without an error", False, repr(e))
    print(f"\n{N[0] - len(FAILS)} / {N[0]} checks passed")
    for f in FAILS:
        print("  FAILED:", f)
    sys.exit(1 if FAILS else 0)
