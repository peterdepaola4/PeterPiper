"""
Developer test (not shipped): PeterPiper 4.3 - mistakes found by reading the whole
program (a review), each one fixed and proven here. Synthetic numbers and made-up
file names only.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
    QT_QPA_FONTDIR=C:/Windows/Fonts python dev_tests/test_v43_fixes.py

A) WORKBOOK  a cell with no value at a timepoint: the Raw cell is empty and the
   background-subtracted cell stays empty too (Excel counts an empty cell as 0, so
   "raw - background" gave minus the background there)
B) COMPARE WORKBOOK  names that look like numbers ("007", "1e3", "NaN") stay text;
   numbers stay numbers
C) SETTINGS  written whole or not at all; a damaged file is put aside and said so;
   a file that cannot be read just now is never written over
D) COMPARE'S REMEMBERED CHOICES  the same for groups / cell lines / labels / colours
E) PROFILE SYNC  what was removed on one side stays removed; both changed = united;
   a damaged copy never wins; a copy that cannot be read is left alone; the run list
   is written with what is on disk at that moment
F) AUTOSAVE  a failed autosave is tried again (and when the window closes)
G) MAC FILE NAMES  a movie renamed on a Mac (: ? * " | < >) still gets its session,
   ROI and export files; a name Windows allows is unchanged
H) WINDOWS PATHS ON A MAC  'My data is in...' finds runs recorded on Windows
I) MAC MEMORY  asked at most twice a second (each answer starts a small program)
J) WHEEL  a wheel event without movement does not move the contrast bar
K) WORDS  "Ctrl / Shift + click" reads "Cmd / Shift + click" on a Mac
L) THE END  the last autosave is waited for before the question about background
   jobs, so the upload / copy it starts is seen
M) TRACKPAD  resizing an ROI with the wheel: a mouse wheel is exactly as before; a
   trackpad's many tiny events are added up to notches (each one was a whole notch),
   the glide after the fingers lift is left out, "natural" scrolling is turned back
N) A NEW VERSION IS OUT  asked at most once a day, never from a developer copy, off
   with one switch; the start window shows one line with 'Update now' / 'Not now'
O) FIND MY EARLIER WORK  one window with five plain choices; the start window says
   how many earlier analyses are not on this computer
P) THE TIME STEP CHANGES PART-WAY (fast first, then slow): said plainly - start
   window, analysis pages, Methods; a single late timepoint is NOT such a change; a
   movie with one time step says nothing new
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v43_fixes"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ["PETERPIPER_RESULTS"] = str(OUT / "PeterPiper results")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPLCONFIGDIR", str(OUT / "home" / "mpl"))
sys.path.insert(0, str(REPO / "app"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass

N = [0]
FAILS = []
KEEP = []                                # the start window of part N, used by part O


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
    else:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name
          + ("" if isinstance(extra, str) and extra == "" else f"  [{extra}]"), flush=True)


# ======================================================================= A
def part_a():
    print("\n--- A) workbook: no value at a timepoint")
    import openpyxl
    from peterpiper.config import Experiment, Settings
    from peterpiper.excel import write_workbook
    from peterpiper.measure import Measurements
    T, C, K = 5, 2, 3
    rng = np.random.default_rng(43)
    mean = 500.0 + rng.normal(0, 5, (T, C, K))
    mean[2, 0, 1] = np.nan                       # cell 2, channel 1, timepoint 3: no value
    bg = np.full((T, C), 200.0)
    M = Measurements(mean=mean, background=bg, area_px=np.full((T, K), 100.0),
                     n_saturated=np.zeros((T, C, K), int), quality=np.ones((T, K)),
                     channels=["GFP", "Cy5"], background_sd=np.full((T, C), 2.0),
                     sum=mean * 100.0, background_sum=bg * 50.0,
                     background_npx=np.full(T, 50))
    e = Experiment(nd2_path=str(OUT / "gap.nd2"), out_dir=str(OUT / "results_a"),
                   channels=["GFP", "Cy5"], n_timepoints=T, width=64, height=64,
                   um_per_px=0.5, seconds_per_frame=30.0)
    Path(e.out_dir).mkdir(parents=True, exist_ok=True)
    path = write_workbook(str(OUT / "gap.xlsx"), e, Settings(baseline_timepoint=1), M,
                          [0, 1, 2], [], include={0: 1, 1: 1, 2: 1})
    wb = openpyxl.load_workbook(path)
    raw = next(n for n in wb.sheetnames if n.startswith("Raw_") and "GFP" in n)
    bs = next(n for n in wb.sheetnames if n.startswith("BgSub_") and "GFP" in n)
    first = next(c.column for c in wb[raw][1] if str(c.value or "").strip() and c.column > 2)
    col = first + 1                                # the second cell
    from openpyxl.utils import get_column_letter as L
    ok("A the Raw cell without a value is empty", wb[raw].cell(row=4, column=col).value is None
       and wb[raw].cell(row=3, column=col).value is not None)
    a, b = f"'{raw}'!{L(col)}4", f"'{raw}'!$B4"
    want = f'=IF(AND(ISNUMBER({a}),ISNUMBER({b})),{a}-{b},"")'
    got = wb[bs].cell(row=4, column=col).value
    ok("A background-subtracted: empty unless both the cell and the background are numbers",
       got == want, got)
    forms = [str(c.value) for row in wb[bs].iter_rows(min_row=2, max_row=T + 1, min_col=first,
                                                     max_col=first + K - 1) for c in row]
    ok("A every background-subtracted cell is guarded the same way",
       len(forms) == T * K and all(f.startswith("=IF(AND(ISNUMBER(") for f in forms))


# ======================================================================= B
def part_b():
    print("\n--- B) Compare workbook: names stay names")
    import openpyxl
    from peterpiper import compare as C
    rows = [["Group", "Statistic", "Common time #", "Mean", "SEM"],
            ["007", "pooled", 1, "1.5", "0.25"],
            ["1e3", "pooled", 2, "2", ""],
            ["NaN", "pooled", 3, "-0.5", "1e-3"],
            ["Inf", "pooled", 4, "3", "0.1"]]
    used = C._write_xlsx(OUT / "names.xlsx", [("Graph data", rows), ("Methods", [["Methods"],
                                                                                 ["007"]])])
    ws = openpyxl.load_workbook(used)["Graph data"]
    names = [ws.cell(row=r, column=1).value for r in range(2, 6)]
    ok("B '007', '1e3', 'NaN', 'Inf' stay text in the Group column",
       names == ["007", "1e3", "NaN", "Inf"], names)
    nums = [(ws.cell(row=r, column=4).value, ws.cell(row=r, column=5).value)
            for r in range(2, 6)]
    ok("B the numbers are numbers; an empty value is an empty cell",
       nums == [(1.5, 0.25), (2.0, None), (-0.5, 0.001), (3.0, 0.1)], nums)
    used = C._write_xlsx(OUT / "nan.xlsx", [("Graph data", [["Group", "Mean"], ["a", "nan"]])])
    v = openpyxl.load_workbook(used)["Graph data"].cell(row=2, column=2).value
    ok("B a value that is not a finite number is never written as a number", v == "nan", v)


# ======================================================================= C
def part_c():
    print("\n--- C) settings.json")
    from peterpiper import config as CF
    from peterpiper import safety
    p = CF._settings_file()
    s, _ = CF.load_settings()
    s.play_fps = 17
    CF.save_settings(s)
    blob = json.loads(p.read_text(encoding="utf-8"))
    left = [f.name for f in p.parent.iterdir() if f.name.endswith(".tmp")]
    ok("C saved whole, nothing temporary left", blob["settings"]["play_fps"] == 17 and not left,
       left)
    good = p.read_bytes()

    real = safety._replace                       # the disk fails in the last step
    safety._replace = lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
    try:
        s.play_fps = 3
        CF.save_settings(s)
    finally:
        safety._replace = real
    left = [f.name for f in p.parent.iterdir() if f.name.endswith(".tmp")]
    ok("C a save that fails leaves the old file exactly as it was", p.read_bytes() == good
       and not left, left)

    real_read = CF._read_blob                    # in use by another program
    CF._read_blob = lambda q: (None, "locked")
    try:
        s2, _ = CF.load_settings()
        note = CF.settings_note()
        s2.play_fps = 99
        CF.save_settings(s2)
    finally:
        CF._read_blob = real_read
    ok("C not readable just now: standard settings, said so, and the file is NOT written "
       "over", s2.play_fps == 99 and "untouched" in note and p.read_bytes() == good, note)
    ok("C the note is given once", CF.settings_note() == "")
    s3, _ = CF.load_settings()
    s3.play_fps = 21
    CF.save_settings(s3)
    ok("C readable again: saving works again",
       json.loads(p.read_text(encoding="utf-8"))["settings"]["play_fps"] == 21)

    p.write_bytes(b'{"settings": {"play_fps": 2')            # cut off
    s4, _ = CF.load_settings()
    note = CF.settings_note()
    aside = p.with_name(CF.DAMAGED_NAME)
    ok("C a damaged file: put aside, said so, standard settings", aside.exists()
       and not p.exists() and "damaged" in note and s4.play_fps == CF.Settings().play_fps, note)
    CF.save_settings(s4)
    ok("C ... and a new file is written", p.exists()
       and "settings" in json.loads(p.read_text(encoding="utf-8")))


# ======================================================================= D
def part_d():
    print("\n--- D) Compare's remembered choices")
    from peterpiper.gui import comparewin as CW
    p = CW._prefs_file()
    CW.update_prefs(groups={"run1": "A", "run2": "A"}, labels={"run1": "dish 1"})
    CW.update_prefs(view={"x": 1})
    d = CW.load_prefs()
    ok("D parts are merged", d.get("groups") == {"run1": "A", "run2": "A"}
       and d.get("view") == {"x": 1})
    good = p.read_bytes()
    real = Path.read_text

    def locked(self, *a, **k):
        if self.name == p.name:
            raise PermissionError("in use")
        return real(self, *a, **k)
    Path.read_text = locked
    try:
        CW.update_prefs(view={"x": 2})
        got = CW.load_prefs()
    finally:
        Path.read_text = real
    ok("D not readable just now: nothing is written (groups and labels kept)",
       p.read_bytes() == good and got == {})
    p.write_text('{"groups": {"run1"', encoding="utf-8")
    CW.update_prefs(view={"x": 3})
    ok("D a damaged file is put aside, then written new",
       p.with_name("compare_window (damaged).json").exists() and CW.load_prefs() == {"view": {"x": 3}})
    CW.remember("HeLa", "#112233")
    CW.remember("U2OS", "#445566")
    CW.forget("hela")
    ok("D colours: remember / forget", CW.load_remembered() == {"u2os": "#445566"},
       CW.load_remembered())
    cf = CW._colour_file()
    good = cf.read_bytes()

    def locked2(self, *a, **k):
        if self.name == cf.name:
            raise PermissionError("in use")
        return real(self, *a, **k)
    Path.read_text = locked2
    try:
        CW.remember("COS7", "#000000")
    finally:
        Path.read_text = real
    ok("D colours not readable just now: not written over", cf.read_bytes() == good)


# ======================================================================= E
def part_e():
    print("\n--- E) profile sync")
    from peterpiper import profilesync as PS
    loc, rem = OUT / "sync" / "here", OUT / "sync" / "folder"
    loc.mkdir(parents=True)
    rem.mkdir(parents=True)
    name = "compare_window.json"

    def put(side, d):
        (side / name).write_text(json.dumps(d), encoding="utf-8")

    def get(side):
        return json.loads((side / name).read_text(encoding="utf-8"))
    put(loc, {"groups": {"r1": "A", "r2": "A", "r3": "B"}})
    res = PS.sync_dirs(loc, rem, {})
    base = res["base"]
    ok("E first sync: the folder gets the file", get(rem) == get(loc))
    put(loc, {"groups": {"r1": "A", "r3": "B"}})                 # r2 taken out here
    res = PS.sync_dirs(loc, rem, base)
    base = res["base"]
    ok("E removed on one side: stays removed on both (it came back before)",
       get(rem) == {"groups": {"r1": "A", "r3": "B"}} and get(loc) == get(rem), get(rem))
    put(loc, {"groups": {"r1": "A", "r3": "B"}, "view": {"x": 1}})
    put(rem, {"groups": {"r1": "A", "r3": "B", "r9": "C"}})
    res = PS.sync_dirs(loc, rem, base)
    base = res["base"]
    ok("E both sides changed: united, nothing lost", get(loc) == get(rem)
       and get(loc)["groups"].get("r9") == "C" and get(loc).get("view") == {"x": 1}, get(loc))

    good = (loc / name).read_bytes()
    (rem / name).write_bytes(b"")                                # the folder's copy: cut off
    res = PS.sync_dirs(loc, rem, base)
    ok("E a damaged copy never wins: the readable one is kept and put back",
       (loc / name).read_bytes() == good and (rem / name).read_bytes() == good)
    (loc / name).write_bytes(b"")                                # ... and the other way round
    res = PS.sync_dirs(loc, rem, res["base"])
    base = res["base"]
    ok("E ... also when the damaged one is on this computer",
       (loc / name).read_bytes() == good and (rem / name).read_bytes() == good)

    put(rem, {"groups": {"zz": "Z"}})
    real = PS._read
    PS._read = lambda q: None if Path(q) == loc / name else real(q)
    try:
        res = PS.sync_dirs(loc, rem, base)
    finally:
        PS._read = real
    ok("E a file that is there but cannot be read is left alone (not taken for missing)",
       (loc / name).read_bytes() == good and res["base"].get(name) == base.get(name))

    # the run list: written under its lock, with what is on disk at that moment
    lp = loc / "run_history.json"
    a = {"fp1": {"nd2_name": "a.nd2", "runs": [{"path": "/x/a_1.npz"}], "paths": []}}
    now = {"fp1": {"nd2_name": "a.nd2", "runs": [{"path": "/x/a_1.npz"},
                                                 {"path": "/x/a_2.npz"}], "paths": []}}
    final = {"fp1": {"nd2_name": "a.nd2", "runs": [{"path": "/x/a_1.npz"}], "paths": []},
             "fp2": {"nd2_name": "b.nd2", "runs": [{"path": "/y/b_1.npz"}], "paths": []}}
    enc = lambda d: json.dumps(d).encode("utf-8")                 # noqa: E731
    lp.write_bytes(enc(now))                     # a run was recorded after `a` was read
    wrote = json.loads(PS._write_run_list(loc, lp, enc(a), enc(final)).decode("utf-8"))
    runs = [r["path"] for r in wrote["fp1"]["runs"]]
    ok("E the run list: a run recorded meanwhile is kept, the folder's movie comes in",
       runs == ["/x/a_1.npz", "/x/a_2.npz"] and "fp2" in wrote
       and json.loads(lp.read_text(encoding="utf-8")) == wrote
       and not (loc / "run_history.lock").exists(), runs)


# ======================================================================= F
def part_f():
    print("\n--- F) a failed autosave is tried again")
    from peterpiper.gui.clickwin import ClickWindow

    class Timer:
        started = 0

        def start(self):
            self.started += 1
    fake = SimpleNamespace(_save_log=[{}], _dirty=False, _last_key="k1", _save_timer=Timer(),
                           lbl_saved=SimpleNamespace(setText=lambda t: setattr(fake, "said", t)))
    ClickWindow._on_session_saved(fake, "x.npz", "disk full", 12.0)
    ok("F after an error: still to save, tried again shortly and at closing",
       fake._dirty is True and fake._last_key is None and fake._save_timer.started == 1
       and "Could not save" in fake.said, fake.said)


# ======================================================================= G
def part_g():
    print("\n--- G) a movie renamed on a Mac")
    from peterpiper import history as H
    from peterpiper import safety as S
    from peterpiper.roifile import roi_path
    plain = "2026-12-04 HeLa dish 1 (GFP+Cy5) ü #3"
    ok("G a name Windows allows is unchanged", S.plain_name(plain) == plain
       and S.movie_stem(f"folder/{plain}.nd2") == plain)
    odd = '12:04 HeLa "dish 1"? <a|b>*'
    safe = S.plain_name(odd)
    ok("G the characters Windows refuses become _", safe == "12_04 HeLa _dish 1__ _a_b__", safe)
    sp = H.session_path(str(OUT / "res"), f"movies/{odd}.nd2", "2026-12-04_10-00-00")
    try:
        S.validate_filename_part(sp.name, "Output filename")
        with S.replace_own_file(sp) as stream:
            stream.write(b"x")
        fine = sp.read_bytes() == b"x"
    except Exception as exc:                                       # noqa: BLE001
        fine = False
        print("   ", exc)
    ok("G its session file can be written", fine, sp.name)
    ok("G ... and is recognised as this movie's file",
       H._named_for(sp.name, S.movie_stem(f"movies/{odd}.nd2")))
    rp = roi_path(str(OUT / "res"), f"movies/{odd}.nd2")
    try:
        S.validate_filename_part(rp.name)
        fine = True
    except ValueError:
        fine = False
    ok("G its ROI file name is allowed too", fine, rp.name)


# ======================================================================= H
def part_h():
    print("\n--- H) runs recorded on Windows, read on a Mac")
    from peterpiper import history as H
    new_root = OUT / "moved" / "2026"
    (new_root / "dishA" / "PeterPiper_sessions").mkdir(parents=True)
    f = new_root / "dishA" / "PeterPiper_sessions" / "a_session_1.npz"
    f.write_bytes(b"x")
    old = "D:\\lab data\\2026\\dishA\\PeterPiper_sessions\\a_session_1.npz"
    was = H._POSIX
    H._POSIX = True                              # as on a Mac
    try:
        ok("H the file's name is found in a Windows path", H._leaf(old) == "a_session_1.npz",
           H._leaf(old))
        mv = H._common_move(old, str(f))
        ok("H the old and the new folder are told apart",
           mv is not None and mv[0] == "D:\\lab data" and Path(mv[1]) == new_root.parent, mv)
        H._add_move(*mv)
        ok("H the run is found at its new place", Path(H.resolve(old)) == f, H.resolve(old))
        other = "D:\\lab data\\2026\\dishB\\b_session_1.npz"
        ok("H a run that is not there stays as recorded", H.resolve(other) == other)
    finally:
        H._POSIX = was
    ok("H on this computer's own paths nothing changed",
       H._leaf(str(f)) == f.name and H._common_move(str(OUT / "a" / "x" / "r.npz"),
                                                     str(OUT / "b" / "x" / "r.npz"))
       == (str(OUT / "a"), str(OUT / "b")))


# ======================================================================= I
def part_i():
    print("\n--- I) the Mac's memory is asked at most twice a second")
    import subprocess
    from peterpiper import sysmem as SM
    calls = []
    vm = ("Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
          "Pages free:                               100000.\n"
          "Pages inactive:                           200000.\n"
          "Pages speculative:                         50000.\n"
          "Pages purgeable:                           50000.\n")

    def fake(cmd, **_k):
        calls.append(Path(cmd[0]).name)
        return SimpleNamespace(stdout="17179869184\n" if "sysctl" in cmd[0] else vm)
    real = subprocess.run
    subprocess.run = fake
    SM._MAC_TOTAL, SM._MAC_LAST = None, (0.0, None)
    try:
        got = [SM._mac() for _ in range(20)]
        first = list(calls)
        time.sleep(SM.MAC_KEEP_S + 0.1)
        SM._mac()
    finally:
        subprocess.run = real
        SM._MAC_TOTAL, SM._MAC_LAST = None, (0.0, None)
    ok("I 20 questions in a row: two small programs, not forty", first == ["sysctl", "vm_stat"],
       first)
    ok("I the answer is right (16 GB; free + inactive + speculative + purgeable)",
       got[0] == (17179869184, 400000 * 4096) and all(g == got[0] for g in got), got[0])
    ok("I later it is asked again - the installed memory only once",
       calls == ["sysctl", "vm_stat", "vm_stat"], calls)


# ======================================================================= J
def part_j(app):
    print("\n--- J) a wheel event without movement")
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from peterpiper.gui.imageview import ScaleBar
    bar = ScaleBar()
    bar.resize(300, 30)
    bar.show()
    app.processEvents()
    w0 = bar._white

    def wheel(dx, dy):
        ev = QWheelEvent(QPointF(150, 15), QPointF(150, 15), QPoint(0, 0), QPoint(dx, dy),
                         Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        bar.wheelEvent(ev)
    wheel(0, 0)
    wheel(40, 0)                                 # a sideways swipe
    ok("J no movement / sideways: the contrast stays (it stepped darker before)",
       bar._white == w0, (w0, bar._white))
    wheel(0, 120)
    w1 = bar._white
    wheel(0, -120)
    ok("J one notch up and one down still work as before", w1 != w0, (w0, w1, bar._white))
    bar.close()


# ======================================================================= K
def part_k():
    print("\n--- K) the words on a Mac")
    from peterpiper.platforms import key_text
    ok("K Ctrl / Shift + click -> Cmd / Shift + click on a Mac; unchanged on Windows",
       key_text("(Ctrl / Shift + click)", "darwin") == "(Cmd / Shift + click)"
       and key_text("(Ctrl / Shift + click)", "windows") == "(Ctrl / Shift + click)"
       and key_text("Undo (Ctrl+Z)", "darwin") == "Undo (Cmd+Z)")


# ======================================================================= L
def part_l():
    print("\n--- L) the end: the last autosave first")
    from peterpiper import app as A
    from peterpiper import tasks as TK
    c = TK.center()
    gate = threading.Event()

    def copy(_p, _c):
        gate.wait(5)

    def autosave(_p, _c):
        time.sleep(0.4)                          # still writing when the program ends ...
        c.submit("copy", "Second copy of made-up.nd2", copy, heavy=False)   # ... then this
    c.submit("autosave", "Autosave of made-up.nd2", autosave, heavy=False)
    seen = []

    def ask(active):
        seen.extend(t.kind for t in active)
        gate.set()
        return "wait"
    t0 = time.time()
    choice = A.finish_background(ask=ask, pump=lambda: None)
    ok("L the copy started by the last autosave is seen and asked about (it was cut off "
       "without a word)", seen == ["copy"] and choice == "wait", (seen, choice))
    ok("L ... and everything has ended", not c.active() and time.time() - t0 < 5)
    ok("L nothing running: no question", A.finish_background(ask=lambda a: seen.append("?"),
                                                           pump=lambda: None) == ""
       and "?" not in seen)


# ======================================================================= M
def part_m(app):
    print("\n--- M) the wheel on a trackpad")
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from peterpiper.gui.imageview import ImageView, WheelNotches

    def ev(dy, phase=Qt.NoScrollPhase, inverted=False, pixel=0):
        return QWheelEvent(QPointF(50, 50), QPointF(50, 50), QPoint(0, pixel), QPoint(0, dy),
                           Qt.NoButton, Qt.NoModifier, phase, inverted)

    def old(dy):                                 # the rule before 4.3
        return int(round(dy / 120.0)) or (1 if dy > 0 else -1)
    w = WheelNotches()
    mouse = [120, -120, 240, -240, 360, 180, -300, 120, 120, -120]
    got = [w.notches(ev(d)) for d in mouse]
    ok("M a mouse wheel: every event gives exactly the notches it gave before",
       got == [old(d) for d in mouse], got)
    w = WheelNotches()
    got = [w.notches(ev(8, Qt.ScrollBegin if i == 0 else Qt.ScrollUpdate, pixel=4))
           for i in range(30)]                   # one swipe: 30 events of 8 = 240
    ok("M a trackpad swipe of 240: 2 notches (it was 30 - the ROI jumped)",
       sum(got) == 2 and sum(old(8) for _ in range(30)) == 30, sum(got))
    glide = [w.notches(ev(6, Qt.ScrollMomentum, pixel=3)) for _ in range(40)]
    ok("M the glide after the fingers lift does nothing", sum(glide) == 0 and
       w.notches(ev(0, Qt.ScrollEnd)) == 0)
    w = WheelNotches()
    got = sum(w.notches(ev(-10, Qt.ScrollUpdate, inverted=True, pixel=-5)) for _ in range(12))
    ok("M 'natural' scrolling (macOS) is turned back: the same finger movement = bigger",
       got == 1, got)
    w = WheelNotches()
    a = sum(w.notches(ev(30)) for _ in range(3))             # 90 up: not a notch yet
    b = w.notches(ev(-30))                                    # then the other way
    c = sum(w.notches(ev(-30)) for _ in range(3))             # 120 down in all
    ok("M a Windows touchpad (small steps, no phase): added up; turning round starts anew",
       (a, b, c) == (0, 0, -1), (a, b, c))
    v = ImageView()
    v.resize(300, 300)
    v.show()
    app.processEvents()
    seen = []
    v.wheel_steps.connect(seen.append)
    v.wheel_adjust = True
    for e in [ev(120), ev(-240)] + [ev(10, Qt.ScrollUpdate, pixel=5) for _ in range(24)]:
        took = v.eventFilter(v, e)
    ok("M in the image view: mouse notches as before, the swipe = 2 single notches; the "
       "wheel never zooms while an ROI is sized", seen == [1, -2, 1, 1] and took is True, seen)
    v.wheel_adjust = False
    ok("M not sizing an ROI: the wheel is left to the picture (zoom)",
       v.eventFilter(v, ev(120)) is False and e.type() == QEvent.Wheel)
    v.close()


# ======================================================================= N
def part_n(app):
    print("\n--- N) a new version is out")
    from datetime import datetime, timedelta
    from peterpiper import __version__
    from peterpiper import updatecheck as UC
    from peterpiper import updater as U
    UC.state_path().unlink(missing_ok=True)
    ok("N never asked from a developer copy (this one) - the tests use no network",
       U.kind_of_install() == "developer" and not UC.allowed() and not UC.due())
    ok("N a released copy: asked the first time", UC.allowed("zip") and UC.due(kind="zip"))
    calls = []
    newer = ".".join(str(int(x) + (1 if i == 0 else 0))
                     for i, x in enumerate(__version__.split(".")[:3]))

    def fetch():
        calls.append(1)
        return {"version": newer, "url": "https://example.org/release", "notes": "",
                "assets": []}
    t0 = datetime(2026, 12, 4, 9, 0, 0)
    got = UC.check_now(fetch, now=t0)
    ok("N a newer version is found and remembered", got.get("version") == newer
       and UC.newer_known("zip") == got and len(calls) == 1, got)
    ok("N not asked again the same day; asked again the next day",
       not UC.due(t0 + timedelta(hours=5), "zip") and UC.due(t0 + timedelta(hours=21), "zip"))
    got = UC.check_now(lambda: {"version": __version__, "url": "u"}, now=t0)
    ok("N the same version: nothing to tell", got == {} and UC.newer_known("zip") == {})

    def offline():
        raise OSError("no internet")
    UC.check_now(fetch, now=t0)
    got = UC.check_now(offline, now=t0 + timedelta(days=2))
    ok("N no internet: no error, the last answer is kept, tried again tomorrow (not at "
       "every start)", got == {} and UC.newer_known("zip").get("version") == newer
       and not UC.due(t0 + timedelta(days=2, hours=1), "zip"))
    UC.set_enabled(False)
    ok("N switched off: never asked, nothing shown", not UC.allowed("zip")
       and not UC.due(kind="zip") and UC.newer_known("zip") == {})
    UC.set_enabled(True)
    os.environ[UC.ENV_OFF] = "1"
    off = not UC.allowed("zip")
    del os.environ[UC.ENV_OFF]
    ok("N switched off by IT (PETERPIPER_NO_UPDATE_CHECK=1)", off and UC.allowed("zip"))

    # the start window
    from peterpiper.gui import setup as SU
    os.environ["PETERPIPER_NO_ABSORB"] = "1"
    d = SU.SetupDialog()
    d.resize(1366, 740)
    d.show()
    t = time.time()
    while time.time() - t < 1.3:
        app.processEvents()
        time.sleep(0.01)
    ok("N the start window of a developer copy: no line, nothing asked",
       not d.lbl_update.isVisible() and len(calls) == 2, len(calls))
    d._update_found({"version": newer, "url": "u"})
    text = d.lbl_update.text()
    ok("N the line: which version, 'Update now', 'Not now', your data is safe",
       d.lbl_update.isVisible() and f"PeterPiper {newer} is available" in text
       and "Update now" in text and "Not now" in text and "never" in text, text)
    opened = []
    d._check_updates = lambda: opened.append(1)
    d._update_link("update")
    d._update_link("later")
    ok("N 'Update now' opens the update window; 'Not now' hides the line",
       opened == [1] and not d.lbl_update.isVisible())
    act = d._more_actions["update_notice"]
    ok("N the switch is in the More menu, ticked", act.isCheckable() and act.isChecked())
    act.setChecked(False)
    ok("N unticked: remembered for this computer", not UC.enabled())
    act.setChecked(True)
    return d


# ======================================================================= O
def part_o(app, d):
    print("\n--- O) find my earlier work")
    from PySide6.QtWidgets import QMessageBox
    from peterpiper import users
    from peterpiper.gui import findwork as FW
    ok("O the words for the line", FW.missing_text(0) == "" and
       FW.missing_text(1).startswith("1 earlier analysis is not on this computer")
       and FW.missing_text(3).startswith("3 earlier analyses are not on this computer"))
    ok("O the start window: the button and its line are on the Recent analyses tab",
       d.btn_find.text() == "Find my earlier work..." and d.btn_find.isVisible()
       and d.lbl_find.text() == "Something missing from this list?", d.lbl_find.text())
    d._show_missing(3)
    ok("O ... and it says how many are not on this computer", d.lbl_find.text() ==
       FW.missing_text(3) and d._missing_n == 3)
    ok("O also in the More menu", d._more_actions["find_work"].text() ==
       "Find my earlier work...")
    dlg = FW.FindWorkDialog(d, missing=3)
    dlg.show()
    app.processEvents()
    titles = [b.text() for b in dlg.buttons.values()]
    ok("O five plain choices", titles == ["I moved my movies or results",
                                           "My results are in a folder", "I have run files",
                                           "I used an older PeterPiper",
                                           "I have an exported profile"], titles)
    ok("O the window says what is missing and that nothing of yours is changed",
       "3 earlier analyses" in dlg.lbl_top.text() and "no file of yours" in dlg.lbl_top.text())
    fm = d.lbl_find.fontMetrics()
    ok("O the line is not cut off at 1366 x 768",
       fm.horizontalAdvance(FW.missing_text(88)) <= d.lbl_find.width(),
       (fm.horizontalAdvance(FW.missing_text(88)), d.lbl_find.width()))
    said = []
    real = QMessageBox.information
    QMessageBox.information = staticmethod(lambda *a, **k: said.append(a[2]))
    # this computer's own older versions are no part of the check: with one that can be
    # taken in, 'older' opens the take-in window, which waits for a click (the suite
    # then never ends)
    from peterpiper import absorb as AB
    real_offer = AB.to_offer
    AB.to_offer = lambda *a, **k: []
    try:
        r1 = FW.moved(dlg)
        r2 = FW.older(dlg)
    finally:
        QMessageBox.information = real
        AB.to_offer = real_offer
    ok("O nothing moved: says so, asks for no folder", r1 is False and "nothing was moved"
       in said[0], said[:1])
    ok("O an older PeterPiper (also the Mac app): everything is already here - and where",
       r2 is False and "already here" in said[1] and str(users.base_dir()) in said[1]
       and "Mac app" in said[1])
    fit = dlg.sizeHint().width() <= 1366 and dlg.sizeHint().height() <= 700
    ok("O the window fits a 1366 x 768 screen", fit, dlg.sizeHint())
    dlg.close()
    d.close()


# ======================================================================= P
def part_p():
    print("\n--- P) the time step changes part-way")
    from peterpiper import provenance as PV
    from peterpiper.config import Experiment, find_parts, step_change, uneven_gaps
    even = [30.0 * i for i in range(40)]
    late = list(even)
    for i in range(20, 40):
        late[i] += 11.0                           # a drug added a little late, once
    two = [10.0 * i for i in range(30)] + [290.0 + 120.0 * (i + 1) for i in range(20)]
    jitter = [30.0 * i + (7.0 if i % 9 == 0 else 0.0) for i in range(40)]
    ok("P one time step: no change; one late timepoint: no change; jitter: no change",
       step_change(uneven_gaps(even), 30) is None and step_change(uneven_gaps(late), 30) is None
       and step_change(uneven_gaps(jitter), 30) is None, uneven_gaps(late))
    sc = step_change(uneven_gaps(two), 10)
    ok("P fast then slow (30 x 10 s, then 20 x 2 min): found - from timepoint 30, every 2 min",
       sc == (30, 120.0, 20), sc)

    def exp(times, spf):
        return Experiment(nd2_path=str(OUT / "steps.nd2"), out_dir=str(OUT / "res_p"),
                          channels=["GFP"], n_timepoints=len(times), width=64, height=64,
                          um_per_px=0.5, seconds_per_frame=spf, frame_gaps=uneven_gaps(times),
                          parts=find_parts(times))   # 4.4 times: the movie's parts, as
    #                                                  nd2io.describe fills them
    e2, e1, el = exp(two, 10.0), exp(even, 30.0), exp(late, 30.0)
    w = e2.step_warning()
    # 4.4 times: no longer a warning - the parts in plain words (was: 'from timepoint 30
    # on ... not every 10 s ... are not right ... The measured values ... are right')
    ok("P the line says where and how, and that every time uses these steps",
       "timepoints 1-30 every 10 s" in w and "31-50 every 2 min" in w
       and "uses these steps" in w and "not right" not in w, w)
    # 4.4 times: (was: 'Careful: ... times after it are not right here ...')
    ok("P the short line for the analysis pages", e2.step_warning(short=True) ==
       "This movie's time step changes at timepoint 30: every time here follows the movie's "
       "own steps.")
    ok("P one time step / one late timepoint: no warning at all",
       e1.step_warning() == "" and el.step_warning() == "" and e1.step_change() is None)
    s = PV._step_sentence(e2)
    # 4.4 times: the Methods state the parts (was: 'from timepoint 30 on: one image every
    # 2 min, 20 steps ... not exact')
    ok("P the Methods say so too (and nothing for an even movie)",
       "timepoints 1-30 every 10 s, 31-50 every 2 min" in s and "sum of the time steps" in s
       and "not exact" not in s
       and PV._step_sentence(e1) == "" and PV._step_sentence(el) == "", s)
    x2, _l = e2.time_axis(50, 0)
    x1, _l = e1.time_axis(40, 0)
    # 4.4 times: the two-step movie now follows its steps (was: x2[49] == 49 * 10 / 60);
    # the one-step movie is untouched
    ok("P one time step: time = timepoint x the interval; two steps: the sum of the steps",
       float(x2[49]) == (29 * 10.0 + 20 * 120.0) / 60.0 and float(x1[39]) == 39 * 30.0 / 60.0)


def main():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv[:1])
    want = [a.upper() for a in sys.argv[1:]]
    parts = [("A", part_a), ("B", part_b), ("C", part_c), ("D", part_d), ("E", part_e),
             ("F", part_f), ("G", part_g), ("H", part_h), ("I", part_i),
             ("J", lambda: part_j(app)), ("K", part_k), ("L", part_l),
             ("M", lambda: part_m(app)), ("N", lambda: KEEP.append(part_n(app))),
             ("O", lambda: part_o(app, KEEP[-1] if KEEP else None)), ("P", part_p)]
    for key, fn in parts:
        if want and key not in want:
            continue
        try:
            fn()
        except Exception:                                          # noqa: BLE001
            import traceback
            traceback.print_exc()
            FAILS.append(f"{key} raised")
    total = N[0] + len(FAILS)
    print(f"\n{N[0]} / {total} checks passed")
    if FAILS:
        print("FAILED:", FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
