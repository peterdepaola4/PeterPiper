"""
Developer test (not shipped): PeterPiper 4.5 - looking for moved runs fast, with a Stop
button ('Find them...', 'I moved my movies or results', 'My results are in a folder').

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v45_find.py

Made-up folders and run files only - no lab data. PETERPIPER_HOME is a fresh folder under
_out. No box pops up (QMessageBox / QFileDialog are replaced).

A) findfiles.walk: every ordinary folder once, with the files that are wanted; program
   and system folders passed over (the recycle bin, dot folders, node_modules,
   __pycache__, site-packages, AppData, a hidden folder) - but the chosen folder itself
   is always looked in; a link folder that is not hidden (Box Drive's is one) is looked
   in once and never back up the tree; the bar never goes back; stop and an early break
   end the helper threads; the same files as a plain one-at-a-time walk.
B) findfiles.ask_computer: only files of the asked names under the asked folder; no
   answer, an error or too many names give [] and never an error; the text typed into
   PowerShell is plain ASCII; a helper program is ended when Stop is pressed; the real
   question on this computer answers in time.
C) history.relocate_runs: 1. the same folders under the chosen one - no walk at all;
   2. the computer's search list; 3. the walk; a file of the same name but another save
   time is not taken; as soon as one place is learned the other runs of that old folder
   are found through it; Stop keeps and remembers what was found, and looking again
   finds the rest; a run inside a program folder is found only when that folder is the
   one chosen.
D) history.find_runs_in_folder: the same runs as before, 'stopped' told.
E) the progress box: no button unless asked for (as before); with stop_text a button
   with its whole text; a click, Esc and closing the box all stop the work, which ends
   by itself and gives back what it has; meanwhile no other window takes a click; the
   four real callers ask for the button and say 'You stopped the search' afterwards.
Exit code 0 = every check passed.
"""
from __future__ import annotations

import os
import random
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_find"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ.setdefault("MPLCONFIGDIR", str(OUT / "home" / "mpl"))
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(HERE))

from PySide6.QtCore import QPoint, Qt, QTimer                          # noqa: E402
from PySide6.QtTest import QTest                                       # noqa: E402
from PySide6.QtWidgets import (QApplication, QFileDialog, QMessageBox,  # noqa: E402
                               QPushButton)

APP = QApplication.instance() or QApplication(sys.argv)
BOXES = []
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(
        lambda *a, _n=_n, **k: BOXES.append((_n, a[2] if len(a) > 2 else "")) or QMessageBox.Ok))

from peterpiper import findfiles as F                                  # noqa: E402
from peterpiper import history, users                                  # noqa: E402
from peterpiper.gui import findwork as FW                              # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402
from peterpiper.roifile import read_summary                            # noqa: E402

TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
WIN = os.name == "nt"
N = [0]
FAILS = []


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
        print(f"PASS {name}", flush=True)
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f"  [{extra}]" if extra != "" else ""), flush=True)


def helpers_alive() -> int:
    return sum(1 for t in threading.enumerate() if t.name.startswith("pp-find-"))


def wait_helpers_gone(seconds=5.0) -> bool:
    end = time.monotonic() + seconds
    while helpers_alive() and time.monotonic() < end:
        time.sleep(0.05)
    return helpers_alive() == 0


def hide(path) -> bool:
    """Windows: mark a folder hidden."""
    if not WIN:
        return False
    import ctypes
    return bool(ctypes.windll.kernel32.SetFileAttributesW(str(path), 2))


def junction(link, target) -> bool:
    """Windows: a link folder (junction), as Box Drive makes one. No admin needed."""
    if not WIN:
        return False
    r = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       stdin=subprocess.DEVNULL)
    return r.returncode == 0 and Path(link).is_dir()


def plain_walk(root, keep):
    """The 4.4 way with the 4.5 rules: one folder after another."""
    out, stack = {}, [str(root)]
    while stack:
        d = stack.pop()
        subs, names = F.list_folder(d, keep)
        out[os.path.normcase(d)] = sorted(names)
        stack += subs
    return out


# ------------------------------------------------------------------ A) the walk
def part_a():
    root = OUT / "tree"
    want_dirs = []
    for a in ("alpha", "beta", "gamma"):
        for b in ("one", "two"):
            d = root / a / b / "deep"
            d.mkdir(parents=True)
            (d / f"{a}_{b}_ROIs.npz").write_bytes(b"x")
            (d / "notes.txt").write_bytes(b"x")
            want_dirs += [root / a, root / a / b, d]
    skipped = [root / "$RECYCLE.BIN" / "S-1", root / ".cache" / "x", root / "node_modules" / "x",
               root / "alpha" / "__pycache__", root / "venv" / "Lib" / "site-packages" / "numpy",
               root / "AppData" / "Local" / "Thing", root / "My.app" / "Contents",
               root / "secret" / "inside"]
    for d in skipped:
        d.mkdir(parents=True)
        (d / "hidden_ROIs.npz").write_bytes(b"x")
    hidden_ok = hide(root / "secret")
    keep = lambda n: n.lower().endswith(".npz")                    # noqa: E731
    got = list(F.walk(root, keep))
    folders = [os.path.normcase(d) for d, _n, _f in got]
    files = sorted(n for _d, names, _f in got for n in names)
    ok("A every ordinary folder is looked in, once",
       all(os.path.normcase(str(d)) in folders for d in set(want_dirs))
       and len(folders) == len(set(folders)) and folders[0] == os.path.normcase(str(root)),
       str(len(folders)))
    ok("A the wanted files come with their folder, others do not",
       len([f for f in files if f.endswith("_ROIs.npz") and not f.startswith("hidden")]) == 6
       and "notes.txt" not in files, str(files))
    low = "|".join(folders)
    ok("A passed over: the recycle bin, dot folders, node_modules, __pycache__, "
       "site-packages, AppData, a program bundle",
       not any(x in low for x in ("$recycle.bin", ".cache", "node_modules", "__pycache__",
                                  "site-packages", "appdata", "my.app")), low[-200:])
    if WIN:
        ok("A (Windows) a hidden folder is passed over", hidden_ok
           and not any("secret" in f for f in folders))
    else:
        ok("A (Mac) Library in a home folder and the system folders at the top are named",
           "library" not in F.SKIP_ANYWHERE and "system" in F.SKIP_AT_MAC_TOP
           and F._mac_home(os.path.expanduser("~")) == (sys.platform == "darwin"))
    inside = list(F.walk(root / "AppData", keep))
    ok("A the chosen folder itself is always looked in (AppData when it is the one chosen)",
       sum(len(n) for _d, n, _f in inside) == 1, str(inside))
    fr = [f for _d, _n, f in got]
    ok("A the bar starts at 0, never goes back and stays below 1",
       fr[0] == 0.0 and all(b >= a - 1e-12 for a, b in zip(fr, fr[1:])) and 0.5 < max(fr) < 1.0,
       f"{fr[:3]} ... {fr[-2:]}")
    # the order. Folders are STARTED shallow first; with several helpers a folder that
    # takes long to list is reported a little later than a deeper one that was quick (seen
    # once on a busy computer), so the exact order is checked with ONE helper, and with
    # the usual helpers only what always holds: no folder before the one it is in
    depth = [f.count(os.sep) for f in folders]
    one = [os.path.normcase(d) for d, _n, _f in F.walk(root, keep, workers=1)]
    d1 = [f.count(os.sep) for f in one]
    ok("A shallow folders come first: the chosen folder, then its own folders, and the "
       "deepest ones last (one helper: exactly that order)",
       d1 == sorted(d1) and d1[0] == min(d1) and sorted(one) == sorted(folders), f"{d1}")
    ok("A with several helpers: the chosen folder first, and never a folder before the one "
       "it is in", depth[0] == min(depth)
       and all(folders.index(os.path.dirname(f)) < i for i, f in enumerate(folders) if i),
       f"{depth}")
    ok("A when it is done no helper thread is left", wait_helpers_gone())
    # a link folder (Box Drive's 'Box' is one): looked in once, never back up the tree
    if WIN:
        ext = OUT / "elsewhere_drive"
        (ext / "lab" / "x").mkdir(parents=True)
        (ext / "lab" / "x" / "linked_ROIs.npz").write_bytes(b"x")
        j1 = junction(root / "Box", ext)
        j2 = junction(root / "Box again", ext)
        j3 = junction(root / "beta" / "up", root)
        t = time.perf_counter()
        got2 = list(F.walk(root, keep))
        files2 = [n for _d, names, _f in got2 for n in names]
        ok("A (Windows) a link folder that is not hidden is looked in - once, although two "
           "links lead there", j1 and j2 and files2.count("linked_ROIs.npz") == 1,
           str(files2.count("linked_ROIs.npz")))
        ok("A (Windows) a link back up the tree is not followed (no endless walk)",
           j3 and len(got2) < 60 and time.perf_counter() - t < 20, str(len(got2)))
        hid = hide(root / "Box again")
        ok("A (Windows) a HIDDEN link folder is passed over (the old 'Application Data' kind)",
           hid and not any("box again" in os.path.normcase(d) for d, _n, _f in F.walk(root, keep)))
        for j in (root / "Box", root / "Box again", root / "beta" / "up"):
            try:
                os.rmdir(j)                        # removes the link only
            except OSError:
                pass
    # a bigger made-up tree: the same files as one folder after another; stop; break
    rng = random.Random(7)
    big = OUT / "big"
    dirs = [big]
    for i in range(400):
        d = rng.choice(dirs) / f"f{i}"
        d.mkdir(parents=True)
        dirs.append(d)
        if i % 3 == 0:
            (d / f"run{i}_ROIs.npz").write_bytes(b"x")
    a = {os.path.normcase(d): sorted(n) for d, n, _f in F.walk(big, keep)}
    b = plain_walk(big, keep)
    ok("A 401 folders: the same folders and files as one folder after another", a == b,
       f"{len(a)} / {len(b)}")
    seen = []
    t = time.perf_counter()
    for d, _n, _f in F.walk(big, keep, stop=lambda: len(seen) >= 25):
        seen.append(d)
    ok("A stop: it ends at once, and its helper threads end",
       25 <= len(seen) < 60 and time.perf_counter() - t < 3 and wait_helpers_gone(), str(len(seen)))
    g = F.walk(big, keep)
    first = [next(g) for _ in range(5)]
    g.close()
    ok("A an early break (the last file was found) ends the helper threads too",
       len(first) == 5 and wait_helpers_gone())
    ok("A a folder that is not there gives one empty answer, no error",
       [(n, f) for _d, n, f in F.walk(OUT / "no such folder", keep)] == [([], 0.0)])


# ------------------------------------------------------------------ B) the search list
def part_b():
    root = OUT / "tree"
    inside = str(root / "alpha" / "one" / "deep" / "alpha_one_ROIs.npz")
    outside = str(OUT / "elsewhere_drive" / "alpha_one_ROIs.npz")
    other = str(root / "alpha" / "one" / "deep" / "notes.txt")
    real_w, real_m = F._ask_windows, F._ask_mac
    asked = []

    def fake(names, r, timeout, stop=None):
        asked.append(list(names))
        return [inside, inside.upper() if WIN else inside, outside, other, ""]
    F._ask_windows = F._ask_mac = fake
    try:
        got = F.ask_computer(["alpha_one_ROIs.npz", "ALPHA_ONE_rois.npz", ""], root)
        ok("B only files of the asked names under the asked folder, each once",
           got == [inside] or (sys.platform.startswith("linux") and got == []), str(got))
        F._ask_windows = F._ask_mac = lambda *a, **k: None
        ok("B no answer (no search list, switched off, too slow) gives []",
           F.ask_computer(["a.npz"], root) == [])

        def boom(*a, **k):
            raise RuntimeError("search service broke")
        F._ask_windows = F._ask_mac = boom
        ok("B an error inside gives [] - never an error to the caller",
           F.ask_computer(["a.npz"], root) == [])
        n0 = len(asked)
        F._ask_windows = F._ask_mac = fake
        many = [f"run{i}.npz" for i in range(F.ASK_MAX_NAMES + 1)]
        ok("B too many names: not asked at all", F.ask_computer(many, root) == []
           and len(asked) == n0)
    finally:
        F._ask_windows, F._ask_mac = real_w, real_m
    t = F._ps_text("it's µm - 東.npz")
    ok("B the text typed into PowerShell is plain ASCII, quotes doubled",
       t.isascii() and "''" in t and "[char]0x00B5" in t and "[char]0x6771" in t, t)
    q = F._windows_queries([f"n{i}.npz" for i in range(45)], r"C:\Users\some one")
    ok("B Windows: 20 names per question, each under the chosen folder",
       len(q) == 3 and all("SCOPE='file:C:/Users/some one'" in x for x in q)
       and q[0].count("System.FileName = ") == 20, q[0][:120])
    t0 = time.perf_counter()
    flag = {"stop": False}
    threading.Timer(0.6, lambda: flag.__setitem__("stop", True)).start()
    r = F._run([sys.executable, "-c", "import time; time.sleep(30)"], None, 25.0,
               stop=lambda: flag["stop"])
    ok("B a helper program is ended when Stop is pressed (not after its 30 s)",
       r is None and time.perf_counter() - t0 < 5, f"{time.perf_counter() - t0:.1f} s")
    r = F._run([sys.executable, "-c", "import sys; print(sys.stdin.read().upper())"],
               "typed in", 20.0)
    ok("B a helper program gets its input and its output comes back",
       r is not None and r.strip() == "TYPED IN", repr(r))
    ok("B a helper program that is not there gives no answer, no error",
       F._run([str(OUT / "no such program.exe")], None, 5.0) is None)
    t0 = time.perf_counter()
    real = F.ask_computer(["alpha_one_ROIs.npz"], root)
    dt = time.perf_counter() - t0
    ok("B the real question on this computer: a list, in time, nothing outside the folder",
       isinstance(real, list) and dt < F.ASK_SECONDS + 3
       and all(os.path.normcase(p).startswith(os.path.normcase(str(root))) for p in real),
       f"{len(real)} in {dt:.1f} s")
    print(f"   the computer's own search list answered in {dt:.2f} s ({len(real)} known)",
          flush=True)


# ------------------------------------------------------------------ made-up runs
def make_run(path, movie, seed, saved=None, user="Ana"):
    from peterpiper.measure import Measurements
    from peterpiper.roifile import save_roi_file
    from peterpiper.segment import Roi
    T, n = 6, 3
    mask = np.ones((6, 6), bool)
    anchors = [Roi((10 * k, 10, 10 * k + 6, 16), mask.copy()) for k in range(n)]
    grid = [[Roi((10 * k, 10, 10 * k + 6, 16), mask) for k in range(n)] for _t in range(T)]
    M = Measurements(mean=np.full((T, 1, n), 100.0 + seed), background=np.full((T, 1), 20.0),
                     area_px=np.full((T, n), 36.0), n_saturated=np.zeros((T, 1, n), np.int32),
                     quality=np.ones((T, n)), channels=["GFP"], roi_mode="nucleus")
    state = {"v2": True, "cells": [{"nucleus": True} for _k in range(n)],
             "excl": {"nucleus": []}, "channels": ["GFP"], "baseline": 2,
             "exp": {"seconds_per_frame": 30.0}, "nd2": f"{movie}.nd2",
             "nd2_path": str(Path(path).parent / f"{movie}.nd2"),
             "fingerprint": {"quick": f"fp-{movie}", "size": 1000 + seed,
                             "name": f"{movie}.nd2"},
             "kind": "saved", "saved": saved or f"2026-11-{(seed % 28) + 1:02d}T12:00:00",
             "user": user, "version": "4.5.0", "app": "PeterPiper"}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(save_roi_file(path, anchors, None, (400, 400), 0, state, {"nucleus": anchors},
                             {"rois": {"nucleus": grid}, "meas": {"nucleus": M}, "redrawn": {}}))


def new_user(name, lab, movies):
    """A user with one tracked run per movie under lab/2026/<exp>/OUTPUT_<m>/<name>/."""
    users.add_user(name)
    users.activate(name)
    files = {}
    for i, (exp, m) in enumerate(movies):
        p = lab / "2026" / exp / f"OUTPUT_{m}" / name / f"{m}_ROIs.npz"
        files[m] = make_run(p, m, i + 1, user=name)
        history.record_run("", files[m], read_summary(files[m]))
    return files


def no_list(*a, **k):
    return []


def part_c():
    real_ask = F.ask_computer
    try:
        # 1. the same folders under the chosen one: no walk at all
        F.ask_computer = no_list
        lab = OUT / "pc" / "lab"
        files = new_user("Ana", lab, [("expA", f"a{i}") for i in range(4)]
                         + [("expB", f"b{i}") for i in range(3)])
        ok("C seven runs recorded, none missing", len(history.missing_runs()) == 0
           and len(history.indexed_runs()) == 7)
        new = OUT / "laptop" / "copies" / "from the lab pc"
        new.parent.mkdir(parents=True)
        shutil.move(str(lab), str(new / "lab"))
        ok("C after the folder was moved all seven are missing", len(history.missing_runs()) == 7)
        said = []
        t = time.perf_counter()
        got = history.relocate_runs(new, lambda f, x: said.append((f, x)) or True)
        ok("C 1. the same folders under the chosen one: all found without any walk",
           got["found"] == 7 and got["still_missing"] == 0 and not got["stopped"]
           and got["by"]["walk"] == 0 and got["by"]["list"] == 0 and got["by"]["same"] == 7,
           str(got))
        ok("C ... told in the box ('trying the same folders'), and quickly",
           any("trying the same folders" in x for _f, x in said)
           and not any("\nfolder " in x for _f, x in said) and time.perf_counter() - t < 10)
        ok("C ... the new place is remembered and every run opens from it",
           (users.home() / "moved_data.json").exists()
           and all(Path(history.resolve(p)).exists() and history.resolve(p) != p
                   for p in files.values()))
        users.deactivate()

        # 3. the walk; a decoy of the same name; one find settles its neighbours
        lab = OUT / "pc2" / "lab"
        files = new_user("Ben", lab, [("expA", f"c{i}") for i in range(5)]
                         + [("expB", "d0")])
        root = OUT / "new disk"
        (root / "sorted" / "2027").mkdir(parents=True)
        shutil.move(str(lab / "2026" / "expA"), str(root / "sorted" / "2027" / "experiment A"))
        lone = root / "odd" / "place" / "d0_ROIs.npz"           # another folder shape
        lone.parent.mkdir(parents=True)
        shutil.move(files["d0"], str(lone))
        decoy = root / "aaa" / "c0_ROIs.npz"                     # same name, another save time
        make_run(decoy, "c0", 1, saved="2020-01-01T00:00:00", user="Ben")
        prog = OUT / "new disk" / "AppData" / "Local" / "x"
        ok("C six runs missing after they were sorted into other folders",
           len(history.missing_runs()) == 6)
        said = []
        got = history.relocate_runs(root, lambda f, x: said.append((f, x)) or True)
        n_files = len([x for _f, x in said if "\nfile " in x])
        ok("C 3. the walk finds them where the folders have other names",
           got["found"] == 6 and got["still_missing"] == 0 and got["by"]["walk"] == 6
           and got["by"]["same"] == 0, str(got))
        ok("C ... a file of the same name but another save time is not taken",
           history.resolve(files["c0"]) != str(decoy)
           and "experiment A" in history.resolve(files["c0"]), history.resolve(files["c0"]))
        ok("C ... one find teaches the place: its neighbours are found through it, not one "
           "file at a time (at most 3 files were opened for 6 runs)", 2 <= n_files <= 3,
           str(n_files))
        fr = [f for f, _x in said if f is not None]
        ok("C ... the bar never goes back", all(b >= a - 1e-12 for a, b in zip(fr, fr[1:]))
           and all(0.0 <= f < 1.0 for f in fr), f"{fr[:2]} ... {fr[-2:]}")
        users.deactivate()

        # 2. the computer's own search list
        lab = OUT / "pc3" / "lab"
        files = new_user("Cara", lab, [("expA", f"e{i}") for i in range(3)])
        root = OUT / "big disk"
        (root / "x" / "y").mkdir(parents=True)
        shutil.move(str(lab / "2026" / "expA"), str(root / "x" / "y" / "renamed"))
        hits = [str(root / "x" / "y" / "renamed" / "OUTPUT_e0" / "Cara" / "e0_ROIs.npz"),
                str(root / "gone" / "e1_ROIs.npz")]              # an out-of-date entry
        asked = []
        F.ask_computer = lambda names, r, **k: asked.append(sorted(names)) or hits
        got = history.relocate_runs(root)
        ok("C 2. the search list: asked once for the missing file names, its answer checked "
           "(an entry for a file that is gone does no harm)",
           len(asked) == 1 and asked[0] == ["e0_ROIs.npz", "e1_ROIs.npz", "e2_ROIs.npz"]
           and got["found"] == 3 and got["by"]["list"] == 3 and got["by"]["walk"] == 0,
           str(got))
        users.deactivate()

        # Stop keeps what was found; looking again finds the rest
        F.ask_computer = no_list
        lab = OUT / "pc4" / "lab"
        files = new_user("Dan", lab, [("expA", "g0"), ("expB", "h0"), ("expC", "i0")])
        root = OUT / "stop disk"
        for k, m in enumerate(("g0", "h0", "i0")):
            d = root / f"n{k}" / ("deep/" * (4 * k)) / "kept"
            d.mkdir(parents=True)
            shutil.move(files[m], str(d / f"{m}_ROIs.npz"))
        state = {"n": 0}

        def until_first(f, x):
            if "\nfile " in x:
                state["n"] += 1
            return not ("- 1 found" in x)
        got = history.relocate_runs(root, until_first)
        ok("C Stop: it ends, says so, and keeps what it found until then",
           got["stopped"] and got["found"] == 1 and got["still_missing"] == 2
           and len(history.missing_runs()) == 2 and wait_helpers_gone(), str(got))
        again = history.relocate_runs(root)
        ok("C ... looking again finds the rest", again["found"] == 2 and not again["stopped"]
           and again["still_missing"] == 0, str(again))
        ok("C stopped before anything was looked at: nothing found, nothing lost",
           history.relocate_runs(root, lambda f, x: False)["found"] == 0)
        users.deactivate()

        # a run inside a program folder: only when that folder is the one chosen
        lab = OUT / "pc5" / "lab"
        files = new_user("Eve", lab, [("expA", "j0")])
        prog.mkdir(parents=True)
        shutil.move(files["j0"], str(prog / "j0_ROIs.npz"))
        got = history.relocate_runs(OUT / "new disk")
        ok("C a run inside a program folder (AppData) is not looked for there ...",
           got["found"] == 0 and got["still_missing"] == 1, str(got))
        got = history.relocate_runs(OUT / "new disk" / "AppData")
        ok("C ... unless that folder is the one chosen", got["found"] == 1, str(got))
        ok("C nothing missing: an answer at once, in the same form",
           history.relocate_runs(OUT) == dict(found=0, still_missing=0, moves=[],
                                              stopped=False, by=dict(same=0, list=0, walk=0)))
        users.deactivate()
    finally:
        F.ask_computer = real_ask
        users.deactivate()


# ------------------------------------------------------------------ D) runs in a folder
def part_d():
    users.activate("Ben")
    root = OUT / "new disk"
    got = history.find_runs_in_folder(root)
    ok("D 'My results are in a folder': Ben's six runs, the decoy too (it is his), "
       "'stopped' told", len(got["mine"]) == 7 and got["stopped"] is False
       and got["others"] == 0 and got["mine"] == sorted(got["mine"]), str(got)[:200])
    users.activate("Ana")
    got = history.find_runs_in_folder(root)
    ok("D ... another user's runs are counted, not listed", not got["mine"]
       and got["others"] == 7, str(got)[:120])
    said = []
    got = history.find_runs_in_folder(root, lambda f, x: said.append(x) or len(said) < 4)
    ok("D Stop: it ends and says so", got["stopped"] is True and len(said) == 4
       and wait_helpers_gone(), str(got)[:120])
    users.deactivate()


# ------------------------------------------------------------------ E) the box
def panels():
    return [w for w in APP.topLevelWidgets() if isinstance(w, W.BusyPanel) and w.isVisible()]


def part_e():
    p0 = W.BusyPanel(None, "Looking for your runs in Users")
    ok("E no Stop button unless asked for (every other progress box is as before)",
       p0.btn_stop is None and not p0.findChildren(QPushButton))
    p0.ask_stop()
    ok("E ... and such a box cannot be stopped", p0.stop_asked is False)
    h0 = p0.sizeHint().height()
    p0.deleteLater()
    p = W.BusyPanel(None, "Looking for your runs in Users", W.STOP, W.STOP_TIP)
    p.appear()
    APP.processEvents()
    b = p.btn_stop
    ok("E with stop_text: a button 'Stop' with a hover text, its whole text shown",
       b is not None and b.text() == "Stop" and b.toolTip() == W.STOP_TIP and b.isVisible()
       and b.width() >= b.sizeHint().width() and b.geometry().right() <= p.width())
    ok("E the box stays small (fits a 1366 x 768 screen with room to spare)",
       p.height() < 260 and p.width() <= 560 and p.sizeHint().height() > h0,
       f"{p.width()} x {p.height()}")
    p.update_progress(0.47, "Looking for your missing runs - 0 found\nfolder C:\\x\\y")
    b.click()
    p.update_progress(0.48, "Looking for your missing runs - 0 found\nfolder C:\\x\\z")
    ok("E after Stop the box says it is stopping (the next progress text does not replace "
       "it) and the button cannot be pressed twice",
       p.stop_asked and p.lbl.text() == W.BusyPanel.STOPPING and not b.isEnabled())
    p.close()
    p.deleteLater()

    def looping(progress):
        n = 0
        t0 = time.perf_counter()
        while progress(None, f"Looking for your missing runs - 0 found\nfolder {n}"):
            n += 1
            time.sleep(0.01)
            if time.perf_counter() - t0 > 20:
                return "never stopped"
        return f"stopped after {time.perf_counter() - t0:.2f} s"

    other = QPushButton("another window")
    other.resize(200, 60)
    other.show()
    clicks = []
    other.clicked.connect(lambda: clicks.append(1))
    seen = {}

    def press(how):
        ps = panels()
        if not ps:
            QTimer.singleShot(50, lambda: press(how))
            return
        seen["panel"] = ps[0]
        seen["modal"] = ps[0].windowModality() == Qt.ApplicationModal
        # clicks and keys as the system sends them (to the window, not straight to a
        # button): the other window must take none, the box must take them
        QTest.mouseClick(other.windowHandle(), Qt.LeftButton, Qt.NoModifier, QPoint(20, 20))
        if how == "click":
            b = ps[0].btn_stop
            QTest.mouseClick(ps[0].windowHandle(), Qt.LeftButton, Qt.NoModifier,
                             b.mapTo(ps[0], b.rect().center()))
        elif how == "esc":
            QTest.keyClick(ps[0].windowHandle(), Qt.Key_Escape)
        else:
            seen["closed"] = ps[0].close()
            seen["still"] = ps[0].isVisible()
    for how in ("click", "esc", "close"):
        seen.clear()
        QTimer.singleShot(250, lambda how=how: press(how))
        t = time.perf_counter()
        got = W.run_with_progress(None, "Looking for your runs in Users", looping, delay_ms=50,
                                  stop_text=W.STOP, stop_tip=W.STOP_TIP)
        dt = time.perf_counter() - t
        what = {"click": "a click on Stop", "esc": "Esc", "close": "closing the box"}[how]
        ok(f"E {what} stops the work: it ends by itself and gives back what it has",
           str(got).startswith("stopped after") and dt < 5 and not panels(), f"{got} / {dt:.1f}")
        if how == "close":
            ok("E ... the box does not go away while the work is still going on",
               seen.get("closed") is False and seen.get("still") is True, str(seen))
    ok("E meanwhile no other window takes a click", not clicks and seen.get("modal") is not False,
       str(clicks))
    got = W.run_with_progress(None, "Quick", lambda progress: progress(0.5, "x"), delay_ms=50,
                              stop_text=W.STOP)
    ok("E work that is not stopped hears True from progress, as before", got is True)
    ok("E without a Stop button progress always says True (as before)",
       W.run_with_progress(None, "No stop", lambda progress: [progress(0.1, "a"),
                                                              time.sleep(0.2),
                                                              progress(0.2, "b")][-1]) is True)
    other.close()
    # the four real callers ask for the button, and say so when it was stopped
    calls = []
    real_rwp, real_dir = W.run_with_progress, QFileDialog.getExistingDirectory
    real_reloc, real_find = history.relocate_runs, history.find_runs_in_folder
    real_missing = history.missing_runs
    W.run_with_progress = lambda parent, title, fn, *a, **k: (
        calls.append(k) if title.startswith("Looking for your") else None,
        fn(lambda *x, **y: False))[1]
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(OUT / "tree"))
    history.relocate_runs = lambda folder, p=None: dict(found=1, still_missing=2, moves=[],
                                                        stopped=True)
    history.missing_runs = lambda *a, **k: [dict(path="x", key="k", saved="s", nd2_name="n")]
    try:
        users.activate("Ana")
        del BOXES[:]
        FW.moved(None)
        FW.in_folder(None)
        from peterpiper.gui.comparewin import CompareWindow
        CompareWindow.ASK_UNKNOWN = False
        cw = CompareWindow()
        cw._my_data_is_in()
        cw._find_in_folder()
        cw.close()
        ok("E the four real searches ask for the Stop button",
           len(calls) == 4 and all(k.get("stop_text") == "Stop" and k.get("stop_tip")
                                   for k in calls), str(calls))
        texts = [t for _kind, t in BOXES if "Found" in str(t)]
        ok("E ... and each says 'You stopped the search' before what was found",
           len(texts) == 4 and all(str(t).startswith("You stopped the search") for t in texts),
           str([str(t)[:40] for t in texts]))
    finally:
        W.run_with_progress, QFileDialog.getExistingDirectory = real_rwp, real_dir
        history.relocate_runs, history.find_runs_in_folder = real_reloc, real_find
        history.missing_runs = real_missing
        users.deactivate()


# ------------------------------------------------------------------ F) which are missing
def part_f():
    """'List them': 3 movies with 7 analysis files that are gone - the message after a
    search and the window say the same numbers, and a list shows which and where."""
    lab = OUT / "pc6" / "lab"
    users.add_user("Fay")
    users.activate("Fay")
    plan = (("alpha_movie", "day1", ("a1", "a2", "a3")), ("alpha_movie", "day1 copy", ("a4",)),
            ("beta_movie", "day2", ("b1", "b2")), ("gamma_movie", "day3", ("c1",)))
    k = 0
    for movie, exp, files in plan:
        for f in files:
            k += 1
            p = make_run(lab / exp / "OUTPUT" / f"{movie}_{f}_ROIs.npz", movie,
                         {"alpha_movie": 1, "beta_movie": 2, "gamma_movie": 3}[movie],
                         saved=f"2026-11-{k:02d}T09:30:00", user="Fay")
            history.record_run("", p, read_summary(p))
    shutil.rmtree(lab)
    runs = history.missing_runs()
    movies = history.missing_by_movie(runs)
    ok("F the made-up list: 7 analysis files of 3 movies are not on this computer",
       len(runs) == 7 and len(movies) == 3, (len(runs), len(movies)))
    ok("F movie by movie: name, how many files, the newest save time, each folder once",
       [(m["name"], m["runs"], m["saved"][:10], len(m["folders"])) for m in movies] ==
       [("alpha_movie.nd2", 4, "2026-11-04", 2), ("beta_movie.nd2", 2, "2026-11-06", 1),
        ("gamma_movie.nd2", 1, "2026-11-07", 1)],
       str([(m["name"], m["runs"], m["saved"], m["folders"]) for m in movies]))
    ok("F the words name both numbers (3 movies, 7 files) - not 7 in one place and 3 in another",
       FW.missing_words(runs) == "3 movies (7 analysis files)" and FW.missing_words([]) == ""
       and FW.missing_words(runs[-1:]) == "1 movie"
       and FW.missing_words([runs[0], runs[4], runs[6]]) == "3 movies", FW.missing_words(runs))
    st = FW.still_text(runs)
    ok("F after a search: '3 movies (7 analysis files) are still not on this computer', and "
       "where to see which", st.startswith("3 movies (7 analysis files) are still not on this "
                                           "computer") and "'List them' shows which" in st
       and FW.still_text(runs[-1:]).startswith("1 movie is still") and FW.still_text([]) == "", st)
    # the list
    d = FW.MissingDialog(None, runs)
    d.show()
    QApplication.processEvents()
    t = d.tree
    rows = [[t.topLevelItem(i).text(c) for c in range(t.columnCount())]
            for i in range(t.topLevelItemCount())]
    ok("F the list: one row a movie - name, files, last saved, the folder it was saved in",
       [r[:3] for r in rows] == [["alpha_movie.nd2", "4", "4 Nov 2026 09:30"],
                                 ["beta_movie.nd2", "2", "6 Nov 2026 09:30"],
                                 ["gamma_movie.nd2", "1", "7 Nov 2026 09:30"]]
       and rows[0][3].endswith("OUTPUT  (+1 more)") and rows[1][3] == str(lab / "day2" / "OUTPUT"),
       str(rows))
    ok("F ... the hover text of a row has every file's whole path",
       all(p in t.topLevelItem(0).toolTip(3) for p in movies[0]["paths"]))
    ok("F ... the top line says how many, in the same words; nothing is cut off sideways",
       "3 movies" in d.lbl_top.text() and "(7 files)" in d.lbl_top.text()
       and not t.horizontalScrollBar().isVisible() and not t.verticalScrollBar().isVisible(),
       d.lbl_top.text())
    ok("F ... it fits a 1366 x 768 screen with room to spare", d.width() <= 900 and
       d.height() <= 520, (d.width(), d.height()))
    ok("F ... buttons: Copy the list, Find them…, Close - each with its whole text",
       all(not b.isHidden() and b.width() >= b.fontMetrics().horizontalAdvance(b.text()) + 8
           for b in (d.btn_copy, d.btn_find, d.btn_close))
       and d.btn_find.text() == "Find them…" and bool(d.btn_find.toolTip()))
    lines = d.as_text().split("\n")
    d.btn_copy.click()
    ok("F 'Copy the list': a line a movie, tabs between, every folder named",
       len(lines) == 4 and lines[0].split("\t") == list(d.HEADERS)
       and lines[1].split("\t")[3].count(" ; ") == 1
       and QApplication.clipboard().text() in (d.as_text(), "") and d.btn_copy.text() == "Copied",
       str(lines))
    d.btn_find.click()
    ok("F 'Find them…' closes the list and says so", d.find is True and not d.isVisible())
    d2 = FW.MissingDialog(None, runs, who="Sam", can_find=False)
    d2.show()
    QApplication.processEvents()
    ok("F another person's list (only looked at): named, and no 'Find them…'",
       "Sam's list" in d2.lbl_top.text() and d2.btn_find.isHidden()
       and "Find them" not in d2.lbl_top.text())
    d2.close()
    # a long list with long names: still no sideways scrolling, still fits
    many = [dict(path=str(lab / ("a very long experiment folder name " * 3) / f"exp {i}" /
                          "OUTPUT" / f"movie_{i}_ROIs.npz"),
                 nd2_name="a_movie_with_a_very_long_file_name_" * 2 + f"{i}.nd2",
                 saved="2026-11-01T10:00:00", key=f"k{i}") for i in range(60)]
    d3 = FW.MissingDialog(None, many)
    d3.show()
    QApplication.processEvents()
    ok("F 60 movies with long names: the list scrolls down only, the window still fits",
       d3.tree.topLevelItemCount() == 60 and not d3.tree.horizontalScrollBar().isVisible()
       and d3.tree.verticalScrollBar().isVisible() and d3.width() <= 900 and d3.height() <= 600
       and d3.tree.columnWidth(0) <= d3.NAME_WIDTH
       and d3.tree.topLevelItem(5).toolTip(0).startswith(many[5]["nd2_name"]),
       (d3.width(), d3.height(), d3.tree.columnWidth(0)))
    d3.close()
    # the Compare window: the link next to 'Find them…', and the message after a search
    shown, searched = [], []
    real_exec, real_dir = FW.MissingDialog.exec, QFileDialog.getExistingDirectory
    real_reloc, real_rwp = history.relocate_runs, W.run_with_progress
    try:
        from peterpiper.gui.comparewin import CompareWindow
        CompareWindow.ASK_UNKNOWN = False
        cw = CompareWindow()
        text = cw.lbl_missing.text()
        ok("F Compare: '3 movies are not on this computer - Find them… · List them'",
           not cw.lbl_missing.isHidden() and text.startswith("3 movies are not on this computer")
           and "<a href='find'>Find them…</a>" in text and "<a href='list'>List them</a>" in text
           and "List them" in cw.lbl_missing.toolTip(), text)
        FW.MissingDialog.exec = lambda self: shown.append(self) or 0
        cw._my_data_is_in = lambda: searched.append(1)
        cw.lbl_missing.linkActivated.emit("list")
        ok("F ... 'List them' opens the list of the 3 movies and searches nothing",
           len(shown) == 1 and len(shown[0].movies) == 3 and not searched
           and not shown[0].btn_find.isHidden())
        FW.MissingDialog.exec = lambda self: (shown.append(self), setattr(self, "find", True))[0]
        cw.lbl_missing.linkActivated.emit("list")
        cw.lbl_missing.linkActivated.emit("find")
        ok("F ... 'Find them…' in the list, and the old link, both start the search",
           len(searched) == 2, str(searched))
        del cw._my_data_is_in
        QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(OUT / "tree"))
        history.relocate_runs = lambda folder, p=None: dict(found=0, still_missing=7, moves=[],
                                                            stopped=False)
        W.run_with_progress = lambda parent, title, fn, *a, **k: fn(lambda *x, **y: True)
        del BOXES[:]
        cw._my_data_is_in()
        FW.moved(None)
        texts = [str(t) for _kind, t in BOXES if "Found" in str(t)]
        ok("F after a search both messages say '3 movies (7 analysis files) are still not on "
           "this computer' - the number the window shows",
           len(texts) == 2 and all("3 movies (7 analysis files) are still not on this computer"
                                   in x for x in texts)
           and "'List them' shows which" in texts[0]
           and "'List what is missing' shows which" in texts[1], str(texts))
        cw.close()
        fd = FW.FindWorkDialog(None, missing=3)
        fd.show()
        QApplication.processEvents()
        fd0 = FW.FindWorkDialog(None, missing=0)
        fd0.show()
        QApplication.processEvents()
        ok("F 'Find my earlier work': a button 'List what is missing' only when something is; "
           "the window is no taller for it",
           not fd.btn_list.isHidden() and fd0.btn_list.isHidden() and bool(fd.btn_list.toolTip())
           and fd.btn_list.width() >= fd.btn_list.fontMetrics().horizontalAdvance(
               fd.btn_list.text()) + 8
           and fd.height() <= fd0.height() + fd.lbl_top.fontMetrics().height() * 2 + 4,
           (fd.height(), fd0.height()))
        FW.MissingDialog.exec = lambda self: shown.append(self) or 0
        fd.btn_list.click()
        ok("F ... it opens the same list", len(shown) == 3 and len(shown[-1].movies) == 3)
        fd.close()
        fd0.close()
    finally:
        FW.MissingDialog.exec, QFileDialog.getExistingDirectory = real_exec, real_dir
        history.relocate_runs, W.run_with_progress = real_reloc, real_rwp
        users.deactivate()


def main() -> int:
    for name, part in (("A", part_a), ("B", part_b), ("C", part_c), ("D", part_d),
                       ("E", part_e), ("F", part_f)):
        try:
            part()
        except Exception as e:                                     # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"part {name} ran without an error", False, repr(e))
    ok("no helper thread is left at the end", wait_helpers_gone())
    total = N[0] + len(FAILS)
    print(f"\n{N[0]} / {total} checks passed")
    if FAILS:
        print("FAILED: " + "; ".join(FAILS))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
