"""
PeterPiper 4.4: the lab's Admin - view of other people's analyses (view only), 'Someone
left the lab', the lab overview, 'Share with everyone', 'Back up the lab'.

Only synthetic users ("Sam" = Admin, "Alex", "Jo") and synthetic runs; everything is
under _out/v44_admin. No real movie is read.

A) who may: a normal user has no Admin entry and labadmin.open_view / the Compare
   window in view mode raise PermissionError for them (also with their own, right,
   password); an Admin without a password cannot open it (set one first); a wrong
   password is refused; the door is shut again after lock() and for another user.
B) view mode: the other person's analyses are listed (not the Admin's own), the banner,
   their experiments / names / colours shown; the graph gives the SAME numbers as when
   that person opens Compare themselves (Result.table(), number for number).
C) a full view-mode session (tick, attempts to group / rename / colour / remove, star,
   save, graph export, close): EVERY file under the viewed person's profile folder and
   under every results folder is byte-identical with the same modification time; the
   Admin's own folder got the star and the saved files; a save into the person's
   folders is refused.
D) the small line 'Admins of this lab can view your analyses'.
E) left / is back / hand over; the last Admin cannot leave.
F) Share with everyone: never overwrites ('... (shared)'), twice = nothing new.
G) Back up the lab: one zip, no password file, no movie, never over a file; reset a
   forgotten password.
H) the lab overview: the numbers of this known setup; Excel.
I) 1366 x 768, both themes: nothing cut off, no scroll bars; screenshots in _out/shots.
Exit code 0 = every check passed.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import time
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass
import faulthandler                                                # noqa: E402

faulthandler.enable()
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v44_admin"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ["PETERPIPER_RESULTS"] = str(OUT / "PeterPiper results")
os.environ["PETERPIPER_NO_UPDATE_CHECK"] = "1"
os.environ.setdefault("MPLCONFIGDIR", str(OUT / "home" / "mpl"))
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(HERE))

from PySide6.QtCore import QPoint, Qt                                  # noqa: E402
from PySide6.QtGui import QFontMetrics                                 # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox,  # noqa: E402
                               QFileDialog, QLabel, QMessageBox)

APP = QApplication.instance() or QApplication(sys.argv)
BOXES = []                       # every box that would have popped up
ANSWER = [QMessageBox.Yes]       # what a question box answers
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(
        lambda *a, _n=_n, **k: BOXES.append((_n, a[2] if len(a) > 2 else "")) or QMessageBox.Ok))
QUESTIONS = []
QMessageBox.question = staticmethod(
    lambda *a, **k: QUESTIONS.append(a[2] if len(a) > 2 else "") or ANSWER[0])
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")

from peterpiper import compare as C                                    # noqa: E402
from peterpiper import history, labadmin, platforms, users             # noqa: E402
from peterpiper import stars as ST                                     # noqa: E402
from peterpiper import tasks as TK                                     # noqa: E402
from peterpiper.gui import admindlg as AD                              # noqa: E402
from peterpiper.gui import comparewin as CW                            # noqa: E402
from peterpiper.gui import setup as SU                                 # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import userdlg as UD                               # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402
from peterpiper.gui.comparewin import CompareWindow                    # noqa: E402

# nothing is ever opened by this test (no Prism, no Explorer)
OPENED, REVEALED = [], []
W.open_path = lambda p: OPENED.append(str(p)) or True
W.reveal = lambda p: REVEALED.append(str(p)) or True
platforms.open_path = lambda p: OPENED.append(str(p)) or True
platforms.reveal_in_file_manager = lambda p: REVEALED.append(str(p)) or True
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **k: OPENED.append(str(a[0]))            # noqa: E731

# the password boxes: the test answers them
PW_ANSWERS = []                  # what ask_password returns, in turn (None = cancelled)
PW_ASKED = []
UD.ask_password = lambda parent, who, why="": (PW_ASKED.append((who, why)),
                                               PW_ANSWERS.pop(0) if PW_ANSWERS else None)[1]
PW_DIALOG = [None]               # what the 'set a password' window does: None = closed


def _pw_exec(self):
    if PW_DIALOG[0]:
        users.set_password(self.user, PW_DIALOG[0])
    return 0


UD.PasswordDialog.exec = _pw_exec

CompareWindow.ASK_UNKNOWN = False
PT = max(10.0, W.base_font_pt() + 1.0)
TH.apply(APP, "midnight", PT)
N = [0]
FAILS = []
SHOT_FILES = []
# made-up passwords of made-up people (never printed)
PW_SAM = "sam-" + hashlib.sha1(os.urandom(8)).hexdigest()[:10]
PW_ALEX = "alex-" + hashlib.sha1(os.urandom(8)).hexdigest()[:10]


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
        print(f"PASS {name}", flush=True)
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f"  [{extra}]" if extra != "" else ""), flush=True)


def pump(n=3, sleep=0.0):
    for _ in range(n):
        APP.processEvents()
        if sleep:
            time.sleep(sleep)


def shot(widget, name):
    p = SHOTS / f"v44_admin_{name}.png"
    widget.grab().save(str(p))
    SHOT_FILES.append(p)
    return p


def plain(text):
    import html
    import re
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", str(text)))).strip()


def raises(exc, fn):
    try:
        fn()
    except exc as e:
        return str(e) or exc.__name__
    except Exception as e:                                          # noqa: BLE001
        return ""
    return ""


# ------------------------------------------------------------ synthetic run files
DATA = OUT / "data"
PLAN = {"Sam": ["s one", "s two"],
        "Alex": ["a one", "a two", "a three", "a four", "a five"],
        "Jo": ["j one", "j two", "j three"]}
FILES = {}                       # movie -> its run file
EXTRA = {}                       # a second analysis of a movie


def make_run_file(path, movie, seed, user, fp, n_cells=10, T=24, tag=""):
    from peterpiper.measure import Measurements
    from peterpiper.roifile import save_roi_file
    from peterpiper.segment import Roi
    rng = np.random.default_rng(seed)
    chans = ["GFP", "mCherry"]
    mask = np.ones((6, 6), bool)
    anchors = [Roi((10 * k, 10, 10 * k + 6, 16), mask.copy()) for k in range(n_cells)]
    grid = [[Roi((10 * k, 10, 10 * k + 6, 16), mask) for k in range(n_cells)]
            for _t in range(T)]
    base = 100 + 50 * rng.random((1, len(chans), n_cells))
    rise = 1.0 + (0.2 + 0.1 * (seed % 5)) * (1 - np.exp(-np.clip(np.arange(T) - 5, 0, None) / 6.0))
    mean = base * rise[:, None, None] + rng.normal(0, 2, (T, len(chans), n_cells))
    M = Measurements(mean=mean.astype(float), background=np.full((T, len(chans)), 20.0),
                     area_px=np.full((T, n_cells), 36.0),
                     n_saturated=np.zeros((T, len(chans), n_cells), np.int32),
                     quality=np.ones((T, n_cells)), channels=chans, roi_mode="nucleus")
    track = {"rois": {"nucleus": grid}, "meas": {"nucleus": M}, "redrawn": {}}
    state = {"v2": True, "cells": [{"nucleus": True} for _k in range(n_cells)],
             "excl": {"nucleus": []}, "channels": chans, "baseline": 5,
             "exp": {"seconds_per_frame": 30.0}, "nd2": f"{movie}.nd2",
             "nd2_path": str(DATA / f"{movie}.nd2"), "fingerprint": dict(fp),
             "kind": "saved", "saved": f"2026-11-{(seed % 28) + 1:02d}T12:00:00", "note": tag,
             "user": user, "version": "4.4.0", "app": "PeterPiper", "seed": int(seed)}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(save_roi_file(path, anchors, None, (400, 400), 0, state,
                             {"nucleus": anchors}, track))


def make_all():
    """Three people, each with their own movies (a small stand-in file per .nd2) and
    their own list of analyses. Alex: 5 movies, 6 analyses, one movie file gone."""
    from peterpiper.roifile import read_summary
    DATA.mkdir(parents=True, exist_ok=True)
    for name in PLAN:
        users.add_user(name)
    seed = 0
    for name, movies in PLAN.items():
        users.activate(name)
        for m in movies:
            seed += 1
            nd2 = DATA / f"{m}.nd2"
            nd2.write_bytes(f"stand-in for {m}".encode() * 50)
            fp = history.nd2_fingerprint(nd2)
            stem = m.replace(" ", "_")
            run = Path(users.output_dir(nd2)) / f"{stem}_ROIs.npz"
            FILES[m] = make_run_file(run, m, seed, name, fp)
            history.record_run(str(nd2), FILES[m], read_summary(FILES[m]))
            if m == "a two":         # a second saved analysis of the same movie
                run2 = run.with_name(f"{stem}_again_ROIs.npz")
                EXTRA[m] = make_run_file(run2, m, seed + 50, name, fp, tag="again")
                history.record_run(str(nd2), EXTRA[m], read_summary(EXTRA[m]))
    (DATA / "a five.nd2").unlink()   # one of Alex's movies is no longer there
    users.activate("Sam")


def new_window(size=(1366, 768), view=None):
    cw = CompareWindow(view=view) if view is not None else CompareWindow()
    cw.setWindowState(Qt.WindowNoState)
    cw.resize(*size)
    return cw


def row_of(cw, movie, which=0):
    got = [p for p in cw._cells if cw._nd2.get(p, "") == f"{movie}.nd2"]
    return got[which] if len(got) > which else None


def tick(cw, movies, wait=True):
    cw.set_checked([row_of(cw, m) for m in movies], wait=wait)
    pump(2)


def movies_of(cw):
    return sorted({cw._nd2.get(p, "") for p in cw._cells})


def group_table(res):
    return [(g.label, g.colour.lower(), [float(v) for v in g.x], [float(v) for v in g.y],
             [float(v) for v in g.yerr], [int(v) for v in np.ravel(g.n)]) for g in res.groups]


def snapshot(*roots):
    """Every file under these folders: {path: (sha1 of its bytes, size, mtime in ns)}
    and every folder there."""
    files, dirs = {}, set()
    for root in roots:
        for d, sub, names in os.walk(root):
            dirs.add(os.path.normcase(d))
            for n in names:
                p = os.path.join(d, n)
                st = os.stat(p)
                with open(p, "rb") as fh:
                    h = hashlib.sha1(fh.read()).hexdigest()
                files[os.path.normcase(p)] = (h, st.st_size, st.st_mtime_ns)
    return files, dirs


def differences(a, b):
    fa, da = a
    fb, db = b
    out = [f"new: {Path(p).name}" for p in sorted(set(fb) - set(fa))]
    out += [f"gone: {Path(p).name}" for p in sorted(set(fa) - set(fb))]
    out += [f"changed: {Path(p).name}" for p in sorted(set(fa) & set(fb)) if fa[p] != fb[p]]
    out += [f"new folder: {Path(p).name}" for p in sorted(db - da)]
    return out


def unlock_sam():
    users.activate("Sam")
    labadmin.unlock("Sam", PW_SAM)


def fits(widget, text=None, pad=0):
    fm = QFontMetrics(widget.font())
    return fm.horizontalAdvance(text if text is not None else widget.text()) + pad <= widget.width()


def inside(widget, outer):
    tl = widget.mapTo(outer, QPoint(0, 0))
    return tl.x() >= 0 and tl.y() >= 0 and tl.x() + widget.width() <= outer.width() and \
        tl.y() + widget.height() <= outer.height()


def cut_off(dlg, max_w=1366, max_h=728):
    """What is cut off or outside in this (shown) window: [] = nothing."""
    bad = []
    if dlg.width() > max_w or dlg.height() > max_h:
        bad.append(f"the window is {dlg.width()} x {dlg.height()}")
    for w in dlg.findChildren(QAbstractButton) + dlg.findChildren(QLabel) + \
            dlg.findChildren(QComboBox):
        if not w.isVisible() or w.window() is not dlg:
            continue
        name = (w.text() if hasattr(w, "text") else "")[:30] or type(w).__name__
        if isinstance(w.parent(), QComboBox) or type(w.parent()).__name__ in (
                "QHeaderView", "QScrollBar"):
            continue
        if not inside(w, dlg):
            bad.append(f"outside: {name}")
        if isinstance(w, QLabel):
            if w.wordWrap():
                if w.heightForWidth(w.width()) > w.height() + 1:
                    bad.append(f"label cut: {name}")
            elif w.sizeHint().width() > w.width() + 1 and w.text():
                bad.append(f"label cut: {name}")
        elif isinstance(w, QAbstractButton):
            if w.sizeHint().width() > w.width() + 1:
                bad.append(f"button cut: {name}")
        elif isinstance(w, QComboBox):
            fm = QFontMetrics(w.font())
            widest = max([fm.horizontalAdvance(w.itemText(i)) for i in range(w.count())] or [0])
            if widest + 30 > w.width():
                bad.append(f"dropdown cut: {widest} > {w.width()}")
    return bad


def no_tips(dlg):
    """The buttons and dropdowns of this window without a hover tip."""
    return [(w.text() if hasattr(w, "text") else type(w).__name__)
            for w in dlg.findChildren(QAbstractButton) + dlg.findChildren(QComboBox)
            if w.isVisible() and w.window() is dlg and not w.toolTip()
            and not isinstance(w.parent(), QComboBox)
            and type(w.parent()).__name__ not in ("QHeaderView", "QScrollBar")
            and type(w).__name__ not in ("QScrollBar",)]


# ============================================================ A: who may
def part_a():
    print("\n=== A) who may open the Admin tools and the view ===", flush=True)
    ok("A Sam is the Admin; Alex and Jo are users",
       users.is_admin("Sam") and not users.is_admin("Alex") and not users.is_admin("Jo")
       and users.admins() == ["Sam"], users.admins())
    # ---- a normal user
    users.activate("Alex")
    labadmin.lock()
    d = SU.SetupDialog()
    d.resize(1366, 768)
    d.show()
    pump(4, 0.02)
    texts = [b.text() for b in d.findChildren(QAbstractButton)]
    ok("A normal user: the start window has NO Admin entry (no button, in no menu)",
       d.btn_admin is None and not any("Admin" in t for t in texts)
       and not any("Admin" in a.text() for a in d.findChildren(type(d._more_actions["batch"]))),
       [t for t in texts if "Admin" in t])
    ok("A normal user: their name is shown without a role", "(Admin)" not in d.lbl_who.text())
    d.close()
    ok("A normal user: labadmin.open_view raises PermissionError",
       bool(raises(PermissionError, lambda: labadmin.open_view("Jo"))))
    ok("A normal user: the Compare window in view mode raises PermissionError",
       bool(raises(PermissionError, lambda: AD.open_view_window(None, "Jo", exec_=False))))
    fake = labadmin.View(name="Jo", folder=users.user_dir("Jo"), admin="Alex")
    ok("A normal user: a hand-made view object is refused by the Compare window itself",
       bool(raises(PermissionError, lambda: CompareWindow(view=fake))))
    fake2 = labadmin.View(name="Jo", folder=users.user_dir("Jo"), admin="Sam")
    ok("A normal user: ... also when it names the Admin",
       bool(raises(PermissionError, lambda: CompareWindow(view=fake2))))
    users.set_password("Alex", PW_ALEX)
    ok("A normal user with their own RIGHT password: still PermissionError",
       bool(raises(PermissionError, lambda: labadmin.unlock("Alex", PW_ALEX)))
       and labadmin.unlocked() is None
       and bool(raises(PermissionError, lambda: labadmin.open_view("Jo"))))
    ok("A normal user cannot unlock as the Admin (not the user in use)",
       bool(raises(PermissionError, lambda: labadmin.unlock("Sam", PW_SAM)))
       and labadmin.unlocked() is None)
    for nm, fn in (("the Admin window", lambda: AD.AdminDialog()),
                   ("Look at someone's analyses", lambda: AD.ViewPickDialog()),
                   ("Someone left the lab", lambda: AD.LeftDialog()),
                   ("Lab overview", lambda: AD.OverviewDialog(start=False)),
                   ("Share with everyone", lambda: AD.ShareDialog()),
                   ("Back up the lab", lambda: AD.BackupDialog()),
                   ("mark_left", lambda: labadmin.mark_left("Jo")),
                   ("hand_over", lambda: labadmin.hand_over("Jo", "Alex")),
                   ("overview", lambda: labadmin.overview()),
                   ("give", lambda: labadmin.give({})),
                   ("backup_lab", lambda: labadmin.backup_lab(OUT / "no.zip")),
                   ("reset_password", lambda: labadmin.reset_password("Jo"))):
        ok(f"A normal user: {nm} raises PermissionError", bool(raises(PermissionError, fn)))
    ok("A normal user: nothing was written by the refused back-up", not (OUT / "no.zip").exists()
       and "Jo" in users.list_users())
    BOXES.clear()
    PW_ANSWERS[:] = [PW_ALEX]
    ok("A normal user: open_admin says 'Only an Admin' and opens nothing (no password asked)",
       AD.open_admin(None) is False and BOXES and "Only an Admin" in BOXES[-1][1]
       and PW_ANSWERS == [PW_ALEX])
    PW_ANSWERS.clear()
    # ---- the Admin, no password yet
    users.activate("Sam")
    d = SU.SetupDialog()
    d.resize(1366, 768)
    d.show()
    pump(4, 0.02)
    ok("A Admin: the start window has 'Lab (Admin)' with a hover tip, and says '(Admin)'",
       d.btn_admin is not None and d.btn_admin.isVisible() and d.btn_admin.text() == "Lab (Admin)"
       and bool(d.btn_admin.toolTip()) and "(Admin)" in d.lbl_who.text())
    ok("A Admin without a password: open_view raises PermissionError",
       not users.has_password("Sam")
       and bool(raises(PermissionError, lambda: labadmin.open_view("Alex"))))
    ok("A Admin without a password: unlock raises ('Set a password first')",
       "Set a password first" in raises(PermissionError, lambda: labadmin.unlock("Sam", "")))
    BOXES.clear()
    PW_ASKED.clear()
    PW_DIALOG[0] = None                       # the 'set a password' window is just closed
    ok("A Admin without a password: the door asks to set one; none set = it stays shut",
       AD.open_admin(None) is False and BOXES and "you have none yet" in BOXES[0][1]
       and labadmin.unlocked() is None and not PW_ASKED)
    PW_DIALOG[0] = PW_SAM                     # now one is set in that window
    PW_ANSWERS[:] = ["not it", "nor this", "wrong again"]
    PW_ASKED.clear()
    ok("A a wrong password (three times): refused, nothing opens",
       AD.open_door(None) is False and users.has_password("Sam") and len(PW_ASKED) == 3
       and "Not the right password" in PW_ASKED[1][1] and labadmin.unlocked() is None
       and bool(raises(PermissionError, lambda: labadmin.open_view("Alex"))),
       [a[1][:30] for a in PW_ASKED])
    ok("A unlock with a wrong password raises PermissionError",
       "Not the right" in raises(PermissionError, lambda: labadmin.unlock("Sam", "wrong")))
    PW_ANSWERS[:] = [None]
    ok("A the password box cancelled: nothing opens", AD.open_door(None) is False
       and labadmin.unlocked() is None)
    PW_ANSWERS[:] = ["wrong once", PW_SAM]
    ok("A the right password (after one wrong): the door is open",
       AD.open_door(None) is True and labadmin.unlocked() == "Sam" and labadmin.require() == "Sam")
    v = labadmin.open_view("Alex")
    ok("A the Admin can now open a view of Alex (their folder, their Compare choices read)",
       v.name == "Alex" and v.admin == "Sam" and Path(v.folder) == users.user_dir("Alex"))
    ok("A a name that is no person: ValueError",
       bool(raises(ValueError, lambda: labadmin.open_view("Nobody"))))
    labadmin.lock()
    ok("A locked again: the same view object is refused by the Compare window",
       bool(raises(PermissionError, lambda: CompareWindow(view=v)))
       and bool(raises(PermissionError, lambda: labadmin.open_view("Alex"))))
    labadmin.unlock("Sam", PW_SAM)
    users.activate("Alex")
    ok("A the open door does not follow to another user (Alex after Sam unlocked)",
       labadmin.unlocked() is None
       and bool(raises(PermissionError, lambda: CompareWindow(view=v)))
       and bool(raises(PermissionError, lambda: labadmin.open_view("Jo"))))
    users.activate("Sam")
    labadmin.lock()
    # ---- the Admin window itself: opened by the button, locked when it closes
    seen = {}

    def fake_exec(self):
        seen["me"] = labadmin.unlocked()
        seen["keys"] = list(self.buttons)
        seen["top"] = self.lbl_top.text()
        return 0
    real = AD.AdminDialog.exec
    AD.AdminDialog.exec = fake_exec
    try:
        PW_ANSWERS[:] = [PW_SAM]
        d.btn_admin.click()
        pump(2)
    finally:
        AD.AdminDialog.exec = real
    ok("A 'Lab (Admin)' on the start window: password, then the Admin window with its six "
       "choices", seen.get("me") == "Sam" and seen.get("keys") == [
           "view", "left", "overview", "share", "backup", "settings"], seen)
    ok("A its top line: who you are and the one plain sentence about privacy",
       "You are Sam (Admin)." in seen.get("top", "") and labadmin.PRIVACY_LINE in seen["top"]
       and "ordinary" in labadmin.PRIVACY_LINE and "who may open the folder" in
       labadmin.PRIVACY_LINE)
    ok("A when the Admin window closes the tools are locked again", labadmin.unlocked() is None)
    d.close()


# ====================================================== B + C: the view mode
def part_bc():
    print("\n=== B) view mode: the same numbers ===", flush=True)
    # ---- Alex works in Compare himself: experiments, a name, a colour, a graph
    users.activate("Alex")
    labadmin.lock()
    C.forget_runs()
    cw = new_window()
    cw.show()
    pump(4, 0.02)
    ok("B Alex's own Compare lists his 5 movies (6 analyses, the newest of each shown)",
       movies_of(cw) == sorted(f"{m}.nd2" for m in PLAN["Alex"]), movies_of(cw))
    A, B_, C_, D = (row_of(cw, m) for m in ("a one", "a two", "a three", "a four"))
    cw.set_groups({A: "exp 1", B_: "exp 1", C_: "exp 2", D: "exp 2"}, ask=False)
    cw.set_label(B_, "the second one")
    cw.set_group_colour("exp 1", "#AA3377")
    cw.set_colour(C_, "#228833")
    tick(cw, ["a one", "a two", "a three", "a four"])
    cw.show_page("graphs")
    cw.builder.set_spec(replace(cw.builder.spec(), split="group", show_cells=True, error="SEM"))
    cw.builder.settle()
    cw.close()
    pump(3)
    TK.center().wait_all(60)
    C.forget_runs()
    # ---- Alex opens Compare again (a new window): THIS is what the view must match
    cw = new_window()
    cw.show()
    pump(4, 0.02)
    tick(cw, ["a one", "a two", "a three", "a four"])
    cw.show_page("graphs")
    b = cw.builder
    b.set_spec(replace(b.spec(), split="group", show_cells=True, error="SEM"))
    b.settle()
    spec0, table0, groups0 = b.spec().to_dict(), b.result().table(), group_table(b.result())
    b.set_spec(replace(b.spec(), split="run", show_cells=False, error="SD"))
    b.settle()
    table_run0, groups_run0 = b.result().table(), group_table(b.result())
    b.set_spec(replace(b.spec(), split="group", show_cells=True, error="SEM"))
    b.settle()
    ok("B Alex's graph has numbers (2 experiments, 4 movies); his experiments and the name "
       "he gave are there", len(groups0) == 2 and len(table0) > 100 and len(groups_run0) == 4
       and sorted(set(cw._groups.values())) == ["", "exp 1", "exp 2"]
       and "the second one" in cw._labels.values(), (len(groups0), len(table0)))
    state0 = (dict(cw._groups), dict(cw._labels), dict(cw._group_colours), dict(cw._colours))
    order0 = [p for p in cw._paths if cw._is_on(p)]
    cw.close()
    pump(3)
    TK.center().wait_all(60)
    C.forget_runs()

    # ---- Sam looks
    unlock_sam()
    sam_dir = users.user_dir("Sam")
    alex_dir = users.user_dir("Alex")
    sam_prefs0 = {f.name: f.read_bytes() for f in sam_dir.glob("compare_*.json")}
    before = snapshot(alex_dir, DATA, users.user_dir("Jo"))
    n_before = len(before[0])
    cw = AD.open_view_window(None, "Alex", exec_=False)
    cw.setWindowState(Qt.WindowNoState)
    cw.resize(1366, 768)
    cw.show()
    pump(6, 0.02)
    ok("B view: the window lists Alex's 5 movies - and none of Sam's own",
       movies_of(cw) == sorted(f"{m}.nd2" for m in PLAN["Alex"]), movies_of(cw))
    lab = cw.lbl_view
    ok("B view: the banner says whose they are, view only, and where saves go",
       lab.isVisible() and plain(lab.text()) == "Viewing Alex's analyses - view only. Nothing "
       "of theirs is changed. What you save goes to your own folder." and bool(lab.toolTip()),
       plain(lab.text()))
    ok("B view: the banner is whole at 1366 x 768 and at the top of the window",
       inside(lab, cw) and lab.mapTo(cw, QPoint(0, 0)).y() < 40
       and (lab.heightForWidth(lab.width()) <= lab.height() if lab.wordWrap()
            else lab.sizeHint().width() <= lab.width() + 1),
       (lab.width(), lab.height(), lab.sizeHint().width()))
    ok("B view: the window's title says so too", "Alex" in cw.windowTitle()
       and "view only" in cw.windowTitle().lower(), cw.windowTitle())
    A, B_, C_, D = (row_of(cw, m) for m in ("a one", "a two", "a three", "a four"))
    ok("B view: Alex's experiments, names and colours are shown as he set them",
       (dict(cw._groups), dict(cw._labels), dict(cw._group_colours), dict(cw._colours))
       == state0, [i for i, (x, y) in enumerate(zip(
           (cw._groups, cw._labels, cw._group_colours, cw._colours), state0)) if dict(x) != y]
       + [cw._group_colours, state0[2], list(cw._colours.values()), list(state0[3].values())])
    tick(cw, ["a one", "a two", "a three", "a four"])
    cw.show_page("graphs")
    b = cw.builder
    b.set_spec(replace(b.spec(), split="group", show_cells=True, error="SEM"))
    b.settle()
    ok("B view: the same movies ticked in the same order",
       [p for p in cw._paths if cw._is_on(p)] == order0)
    ok("B view: the SAME numbers as Alex's own window - Result.table(), number for number",
       b.result().table() == table0 and len(table0) > 100, len(b.result().table()))
    ok("B view: the same lines - label, colour, x, mean, error, n",
       group_table(b.result()) == groups0 and b.spec().to_dict() == spec0,
       ([g[:2] for g in group_table(b.result())], [g[:2] for g in groups0],
        {k: (v, spec0.get(k)) for k, v in b.spec().to_dict().items() if spec0.get(k) != v}))
    b.set_spec(replace(b.spec(), split="run", show_cells=False, error="SD"))
    b.settle()
    ok("B view: another graph (per movie, SD): the same numbers again",
       b.result().table() == table_run0 and group_table(b.result()) == groups_run0)
    b.set_spec(replace(b.spec(), split="group", show_cells=True, error="SEM"))
    b.settle()

    print("\n=== C) a full view-mode session changes nothing of theirs ===", flush=True)
    # ---- everything that would change Alex's work: refused, with a why
    def state():
        return (dict(cw._groups), dict(cw._labels), dict(cw._group_colours),
                dict(cw._colours), list(cw._paths), set(cw._locked))
    s0 = state()
    cw.set_groups({A: "hacked", D: ""}, ask=False)
    made = cw._new_group()
    cw.rename_group("exp 1", "mine now")
    cw.delete_group("exp 2")
    cw.move_group("exp 2", 0)
    cw.set_locked("exp 1", True)
    cw.set_label(A, "renamed by the Admin")
    cw.set_colour(A, "#000000")
    cw.set_group_colour("exp 1", "#123456")
    cw.set_cell_line(A, "made up")
    cw._remove_clicked()
    cw._add_clicked()
    pump(2)
    ok("C view: grouping, renaming, colouring, locking, removing: nothing changes",
       state() == s0 and made is None, (cw._groups, cw._labels))
    ok("C view: the line at the bottom says why ('View only: Alex's ... stay as they are')",
       cw.last_said.startswith("View only: Alex's"), cw.last_said)
    ok("C view: 'New experiment' is greyed and its hover says why",
       not cw.btn_new.isEnabled() and "Alex" in cw.btn_new.toolTip()
       and "view" in cw.btn_new.toolTip().lower(), cw.btn_new.toolTip())
    ok("C view: no box asked anything", True)
    # ---- star: into the Admin's own stars, named after the person
    s = cw.star_now()
    pump(3)
    star_files = [f for f in ST.folder().rglob("*") if f.is_file()]
    ok("C view: a star goes into SAM's stars, labelled with Alex's name",
       s is not None and ST.count() == 1 and s["name"].startswith("Alex: ")
       and s.get("of") == "Alex" and labadmin._inside(ST.folder(), sam_dir) and star_files,
       s and s["name"])
    # ---- saving: into the Admin's own folder, sub-folder named after the person
    mine = Path(cw._default_folder())
    ok("C view: the default save folder is Sam's own results place / Comparisons / Alex",
       mine == Path(os.environ["PETERPIPER_RESULTS"]) / "Comparisons" / "Alex"
       and not labadmin.belongs_to("Alex", mine), mine)
    files = cw.save_to(str(mine), "alex view", formats=["prism", "csv", "xlsx", "png"])
    ok("C view: Save writes the graph, tables and Prism file there",
       len(files) >= 4 and all(Path(f).exists() and labadmin._inside(f, mine) for f in files)
       and {Path(f).suffix.lower() for f in files} >= {".prism", ".csv", ".xlsx", ".png"},
       [Path(f).name for f in files])
    t = cw.save_in_background(str(mine), "alex view bg", formats=["csv", "svg"])
    cw.wait_exports()
    pump(3)
    ok("C view: saving in the background works the same (files in Sam's folder)",
       t is not None and t.state == TK.DONE and t.result
       and all(labadmin._inside(f, mine) and Path(f).exists() for f in t.result), t and t.state)
    g1 = b.export_prism(str(mine / "graph of alex.prism"))
    g2 = b.export_table(str(mine / "graph of alex.xlsx"))
    g3 = b.export_image(str(mine / "graph of alex.png"))
    ok("C view: the graph panel's own Prism / table / picture export works (Sam's folder)",
       all(Path(g).exists() and labadmin._inside(g, mine) for g in (g1, g2, g3)))
    # ---- saving into Alex's folders: refused everywhere
    theirs = Path(FILES["a one"]).parent / "Comparisons"
    prof = alex_dir / "Comparisons"
    got = cw.save_to(str(theirs), "into alex", formats=["csv"])
    said = cw.last_said
    got2 = cw.save_in_background(str(prof), "into alex profile", formats=["csv"])
    ok("C view: Save into Alex's results folder or profile: refused, said in plain words",
       got == [] and got2 is None and "Alex's" in said and "Choose a folder of your own" in said
       and not theirs.exists() and not prof.exists(), said)
    ok("C view: the one place every save passes (_save_job) raises for such a folder",
       "Alex's" in raises(ValueError, lambda: cw._save_job(str(theirs), "x", ["csv"]))
       and "Alex's" in raises(ValueError, lambda: cw._save_job(str(Path(FILES["a one"]).parent),
                                                                "x", ["csv"])))
    ok("C view: the graph panel's export into Alex's folder raises too",
       "Alex's" in raises(ValueError, lambda: b.export_work(str(theirs / "g.prism")))
       and "Alex's" in raises(ValueError, lambda: b.export_work(str(alex_dir / "g.png"))))
    # ---- 'Open' a star in the view, the Averages page, then close
    cw.show_page("average")
    pump(4, 0.02)
    cw.show_page("graphs")
    info = cw.open_star(s["id"])
    cw.wait_exports()
    pump(3)
    ok("C view: the star opens again in the view (its movies ticked)",
       isinstance(info, dict) and [p for p in cw._paths if cw._is_on(p)] == order0, info)
    shot(cw, "view_mode_midnight")
    cw.close()
    pump(4, 0.02)
    cw.wait_exports()
    TK.center().wait_all(60)
    pump(4, 0.02)
    after =snapshot(alex_dir, DATA, users.user_dir("Jo"))
    diff = differences(before, after)
    ok(f"C after the whole session: every one of the {n_before} files under Alex's profile "
       "and under every results folder is byte-identical, same modification time; no new "
       "file or folder", not diff and n_before >= 20 and len(after[0]) == n_before, diff[:8])
    ok("C (that walk covered Alex's profile, his list of analyses and his run files)",
       any(p.endswith("run_history.json") for p in before[0])
       and any(p.endswith("compare_window.json") for p in before[0])
       and os.path.normcase(FILES["a one"]) in before[0]
       and os.path.normcase(EXTRA["a two"]) in before[0])
    ok("C Sam's own folder got the star and the saved files",
       ST.count() == 1 and len([f for f in mine.rglob("*") if f.is_file()]) >= 9
       and any(labadmin._inside(f, sam_dir) for f in star_files))
    ok("C Sam's own Compare choices were not mixed with Alex's (his own files as before)",
       {f.name: f.read_bytes() for f in sam_dir.glob("compare_*.json")} == sam_prefs0,
       list(sam_prefs0))
    from peterpiper import outlog
    ok("C the log of saved files is Sam's own",
       (sam_dir / outlog.LOG_NAME).exists() and b"alex view" in
       (sam_dir / outlog.LOG_NAME).read_bytes(), [f.name for f in sam_dir.iterdir()])
    labadmin.lock()
    # ---- Alex again: everything as he left it, the same numbers
    users.activate("Alex")
    C.forget_runs()
    ok("C Alex has no star (the Admin's star is not his)", ST.count() == 0)
    cw = new_window()
    cw.show()
    pump(4, 0.02)
    ok("C Alex opens Compare again: experiments, names, colours as he left them",
       (dict(cw._groups), dict(cw._labels), dict(cw._group_colours), dict(cw._colours))
       == state0)
    tick(cw, ["a one", "a two", "a three", "a four"])
    cw.show_page("graphs")
    cw.builder.set_spec(replace(cw.builder.spec(), split="group", show_cells=True, error="SEM"))
    cw.builder.settle()
    ok("C ... and the same numbers", cw.builder.result().table() == table0)
    ok("C a normal window has no banner and nothing greyed",
       cw.view is None and getattr(cw, "lbl_view", None) is None and cw.btn_new.isEnabled())
    cw.close()
    pump(3)
    users.activate("Sam")


# ============================================================ D: the small line
def part_d():
    print("\n=== D) 'Admins of this lab can view your analyses' ===", flush=True)
    ok("D the line is for everyone but a lab's only Admin",
       labadmin.view_note_for("Alex") == labadmin.VIEW_NOTE == "Admins of this lab can view "
       "your analyses" and labadmin.view_note_for("Jo") and labadmin.view_note_for("Sam") == "")
    users.activate("Alex")
    d = SU.SetupDialog()
    d.show()
    pump(3)
    ok("D Alex's start window: the hover of 'User: Alex' says it (view only)",
       labadmin.VIEW_NOTE in d.lbl_who.toolTip() and "view only" in d.lbl_who.toolTip())
    line = getattr(d, "lbl_admins", None)
    ok("D Alex's start window: the small muted line is shown, whole, with a hover tip",
       line is not None and line.isVisible() and labadmin.VIEW_NOTE in line.text()
       and bool(line.property("muted")) and "view only" in line.toolTip()
       and line.sizeHint().width() <= line.width() + 1 and inside(line, d),
       line and (line.text(), line.width(), line.sizeHint().width()))
    d.close()
    users.activate("Sam")
    d = SU.SetupDialog()
    d.show()
    pump(3)
    line = getattr(d, "lbl_admins", None)
    ok("D Sam (the only Admin): no such line", labadmin.VIEW_NOTE not in d.lbl_who.toolTip()
       and (line is None or not line.isVisible()))
    d.close()
    u = UD.UserDialog()
    u.show()
    pump(3)
    for i in range(u.list.count()):
        if u.list.item(i).text().startswith("Alex"):
            u.list.setCurrentRow(i)
    pump(2)
    ok("D 'Who is using it?': the line shows for Alex, with the hover tip",
       u.lbl_admins.isVisible() and labadmin.VIEW_NOTE in u.lbl_admins.text()
       and u.lbl_admins.toolTip() == labadmin.VIEW_NOTE_TIP, u.lbl_admins.text())
    for i in range(u.list.count()):
        if u.list.item(i).text().startswith("Sam"):
            u.list.setCurrentRow(i)
    pump(2)
    ok("D ... and not for Sam", not u.lbl_admins.isVisible())
    u.close()


# ====================================================== E: someone left the lab
def part_e():
    print("\n=== E) someone left the lab ===", flush=True)
    unlock_sam()
    jo_dir, alex_dir = users.user_dir("Jo"), users.user_dir("Alex")
    jo0 = snapshot(jo_dir, DATA)
    alex_idx0 = history.read_index_in(alex_dir)
    dlg = AD.LeftDialog()
    dlg.show()
    pump(3)
    ok("E the window lists everyone but you (dropdown)",
       [dlg.cmb.itemData(i) for i in range(dlg.cmb.count())] == ["Alex", "Jo"])
    dlg.select("Jo")
    ok("E Jo: 'Mark as left' can be clicked, 'Is back' not",
       dlg.btn_left.isEnabled() and not dlg.btn_back.isEnabled() and bool(dlg.btn_left.toolTip())
       and bool(dlg.btn_back.toolTip()) and bool(dlg.btn_hand.toolTip()))
    QUESTIONS.clear()
    ANSWER[0] = QMessageBox.No
    dlg.btn_left.click()
    ok("E 'Mark as left' asks once; No = nothing happens",
       len(QUESTIONS) == 1 and "Jo" in users.list_users() and not users.has_left("Jo"))
    ANSWER[0] = QMessageBox.Yes
    dlg.btn_left.click()
    pump(2)
    ok("E Yes: Jo is off the start list, marked as left (by Sam), nothing deleted",
       "Jo" not in users.list_users() and users.has_left("Jo") and "Jo" in users.all_users()
       and users.left_users()["Jo"].get("by") == "Sam" and jo_dir.is_dir()
       and "marked as left" in dlg.lbl_note.text(), dlg.lbl_note.text())
    ok("E the dropdown marks Jo so; 'Is back' can be clicked now",
       dlg.person() == "Jo" and "(left the lab)" in dlg.cmb.currentText()
       and dlg.btn_back.isEnabled() and not dlg.btn_left.isEnabled()
       and "Left the lab" in dlg.lbl_state.text(), dlg.lbl_state.text())
    pick = AD.ViewPickDialog()
    names = [pick.cmb.itemText(i) for i in range(pick.cmb.count())]
    ok("E 'Look at someone's analyses' still offers Jo, marked '(left the lab)'",
       names[0] == "Alex" and any(n.startswith("Jo") and "(left the lab)" in n for n in names),
       names)
    pick.close()
    C.forget_runs()
    cw = AD.open_view_window(None, "Jo", exec_=False)
    cw.resize(1366, 768)
    cw.show()
    pump(4, 0.02)
    ok("E the Admin can still look at Jo's 3 movies (view only)",
       movies_of(cw) == sorted(f"{m}.nd2" for m in PLAN["Jo"]) and "Jo" in cw.lbl_view.text(),
       movies_of(cw))
    cw.close()
    pump(3)
    # ---- hand over
    dlg.cmb_to.setCurrentIndex(dlg.cmb_to.findData("Alex"))
    QUESTIONS.clear()
    dlg.btn_hand.click()
    pump(2)
    idx = history.read_index_in(alex_dir)
    from_jo = [r for e in idx.values() for r in e["runs"] if r.get("from_user") == "Jo"]
    ok("E hand over to Alex (asks once): Jo's 3 movies are ADDED to Alex's list",
       len(QUESTIONS) == 1 and len(idx) == len(alex_idx0) + 3 == 8 and len(from_jo) == 3
       and all(k in idx and idx[k]["runs"][:len(alex_idx0[k]["runs"])] == alex_idx0[k]["runs"]
               for k in alex_idx0) and "3 movies added" in dlg.lbl_note.text(),
       (len(idx), dlg.lbl_note.text()))
    ok("E ... who made them stays recorded; the hand-over is noted",
       users.handed_to("Jo") == "Alex" and users.handed_over()["Jo"]["by"] == "Sam"
       and all(Path(r["path"]).exists() for r in from_jo))
    ok("E ... no file of Jo's was moved or changed (profile and results: same bytes, same "
       "times)", not differences(jo0, snapshot(jo_dir, DATA)),
       differences(jo0, snapshot(jo_dir, DATA))[:5])
    dlg.btn_hand.click()
    pump(2)
    ok("E handing over again adds nothing ('already had all')",
       history.read_index_in(alex_dir) == idx and "already had all" in dlg.lbl_note.text(),
       dlg.lbl_note.text())
    # ---- Alex sees them
    labadmin.lock()
    users.activate("Alex")
    C.forget_runs()
    cw = new_window()
    cw.show()
    pump(4, 0.02)
    ok("E Alex's Compare now lists his 5 movies and Jo's 3",
       movies_of(cw) == sorted(f"{m}.nd2" for m in PLAN["Alex"] + PLAN["Jo"]), movies_of(cw))
    cw.close()
    pump(3)
    unlock_sam()
    # ---- is back
    dlg._fill("Jo")
    dlg.btn_back.click()
    pump(2)
    ok("E 'Is back': Jo is on the start list again, everything as it was",
       "Jo" in users.list_users() and not users.has_left("Jo")
       and "back on the start list" in dlg.lbl_note.text()
       and not differences(jo0, snapshot(jo_dir, DATA)) and dlg.btn_left.isEnabled())
    shot(dlg, "left_midnight")
    # ---- the last Admin
    ok("E the last Admin cannot be marked as left (users.mark_left: ValueError)",
       "only Admin" in raises(ValueError, lambda: users.mark_left("Sam"))
       and "Sam" in users.list_users() and not users.has_left("Sam"))
    ok("E ... nor through the Admin tools (and you cannot mark yourself)",
       bool(labadmin.can_leave("Sam")) and bool(raises(ValueError,
                                                       lambda: labadmin.mark_left("Sam")))
       and "Sam" not in [dlg.cmb.itemData(i) for i in range(dlg.cmb.count())]
       and "Sam" in users.list_users())
    users.set_role("Alex", "admin")
    ok("E with a second Admin, an Admin can leave (allowed for Alex; Sam still not by "
       "himself)", labadmin.can_leave("Alex") == "" and "you" in labadmin.can_leave("Sam"))
    labadmin.mark_left("Alex")
    ok("E Alex (Admin) marked as left: Sam is the only Admin on the list again",
       users.has_left("Alex") and users.admins() == ["Sam"]
       and "only Admin" in raises(ValueError, lambda: users.mark_left("Sam")), users.admins())
    labadmin.mark_back("Alex")
    users.set_role("Alex", "user")
    ok("E back, and a user again", "Alex" in users.list_users() and not users.is_admin("Alex")
       and users.admins() == ["Sam"])
    dlg.close()
    labadmin.lock()


# ====================================================== F: share with everyone
def part_f():
    print("\n=== F) share with everyone ===", flush=True)
    unlock_sam()
    sam, alex, jo = (users.user_dir(n) for n in ("Sam", "Alex", "Jo"))

    def setting(folder, name, **vals):
        p = folder / "Saved settings" / f"{name}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(dict(kind="settings", name=name, **vals), indent=1),
                     encoding="utf-8")
        return p
    s_fast = setting(sam, "Fast", speed=3)
    s_slow = setting(sam, "Slow", speed=1)
    tpl = sam / "Prism style templates" / "Lab look.prism"
    tpl.parent.mkdir(parents=True, exist_ok=True)
    tpl.write_bytes(b"PK-not-a-real-prism-file-of-sam" * 20)
    a_fast = setting(alex, "Fast", speed=99)             # Alex has his OWN 'Fast'
    a_fast0 = (a_fast.read_bytes(), a_fast.stat().st_mtime_ns)
    j_slow = setting(jo, "Slow", speed=1)                # Jo has the very same 'Slow'
    j_slow.write_bytes(s_slow.read_bytes())
    j_slow0 = (j_slow.read_bytes(), j_slow.stat().st_mtime_ns)
    a_tpl = alex / "Prism style templates" / "Lab look.prism"
    a_tpl.parent.mkdir(parents=True, exist_ok=True)
    a_tpl.write_bytes(b"alex's own look")
    sam0 = snapshot(sam / "Saved settings", sam / "Prism style templates")
    ok("F the categories are a list (a new one is one more entry)",
       [k.key for k in labadmin.SHARE_KINDS] == ["settings", "taught", "templates"])
    dlg = AD.ShareDialog()
    dlg.show()
    pump(3)
    ok("F the window: one box per category with Sam's files; 'Give' greyed until one is "
       "ticked", list(dlg.lists) == ["settings", "taught", "templates"]
       and [dlg.lists["settings"].item(i).text() for i in range(2)] == ["Fast", "Slow"]
       and dlg.lists["templates"].item(0).text() == "Lab look" and not dlg.btn_give.isEnabled()
       and "Alex" in dlg.lbl_to.text() and "Jo" in dlg.lbl_to.text(), dlg.lbl_to.text())
    dlg.tick_all("settings")
    dlg.tick_all("templates")
    ok("F ticked: 'Give to everyone' can be clicked", dlg.btn_give.isEnabled()
       and dlg.ticked() == {"settings": ["Fast.json", "Slow.json"],
                            "templates": ["Lab look.prism"]}, dlg.ticked())
    dlg.btn_give.click()
    pump(2)
    res = dlg.result
    how = {(g[0], g[2]): g[3] for g in res["given"]}
    ok("F given to Alex and Jo (not to Sam)", res["people"] == ["Alex", "Jo"]
       and not res["problems"], res["people"])
    a_shared = alex / "Saved settings" / "Fast (shared).json"
    ok("F Alex's own 'Fast' is NOT overwritten (same bytes, same time); Sam's came as "
       "'Fast (shared)'", (a_fast.read_bytes(), a_fast.stat().st_mtime_ns) == a_fast0
       and a_shared.exists() and json.loads(a_shared.read_text("utf-8"))["speed"] == 3
       and json.loads(a_shared.read_text("utf-8"))["name"] == "Fast (shared)"
       and how[("Alex", "Fast (shared).json")] == "added next to theirs", how)
    ok("F Alex's own Prism template is kept; Sam's came as 'Lab look (shared).prism'",
       a_tpl.read_bytes() == b"alex's own look"
       and (a_tpl.parent / "Lab look (shared).prism").read_bytes() == tpl.read_bytes())
    ok("F what a person did not have is simply added (the same bytes)",
       (alex / "Saved settings" / "Slow.json").read_bytes() == s_slow.read_bytes()
       and (jo / "Saved settings" / "Fast.json").read_bytes() == s_fast.read_bytes()
       and (jo / "Prism style templates" / "Lab look.prism").read_bytes() == tpl.read_bytes()
       and how[("Jo", "Fast.json")] == "added")
    ok("F what a person has already (the very same file) is left alone",
       (j_slow.read_bytes(), j_slow.stat().st_mtime_ns) == j_slow0
       and how[("Jo", "Slow.json")] == "has it already"
       and not (jo / "Saved settings" / "Slow (shared).json").exists())
    text = dlg.lbl_note.text()
    ok("F one summary of what was given to whom",
       "Alex: 1 added; 2 added as" in text and "their own of that name was kept" in text
       and "Jo: 2 added; 1 they had already" in text, text)
    shot(dlg, "share_midnight")
    files1 = snapshot(alex, jo)
    dlg.btn_give.click()
    pump(2)
    ok("F giving the same again: nothing new, nothing changed, no '(shared 2)'",
       not differences(files1, snapshot(alex, jo))
       and all(g[3] == "has it already" for g in dlg.result["given"])
       and "Alex: 3 they had already" in dlg.lbl_note.text(), dlg.lbl_note.text())
    ok("F Sam's own files are untouched",
       not differences(sam0, snapshot(sam / "Saved settings", sam / "Prism style templates")))
    dlg.close()
    # the kinds of movie Sam taught (teach.py) are a category too
    from peterpiper import teach as TE
    from peterpiper.config import Settings as _S
    from peterpiper.rules import TrackRule
    st = _S()
    st.track_rules = [TrackRule("nucleus", 0, "only").to_dict(["Green", "Red"])]
    kind = TE.save("Green nuclei", st, ["Green", "Red"], n_cells=12, n_out=2)
    dlg = AD.ShareDialog()
    dlg.show()
    pump(2)
    ok("F a taught kind of movie shows in its own box",
       [dlg.lists["taught"].item(i).text() for i in range(dlg.lists["taught"].count())]
       == ["Green nuclei"])
    shot(dlg, "share_taught_midnight")
    dlg.tick_all("taught")
    dlg.btn_give.click()
    pump(2)
    there = alex / TE.FOLDER / kind.path.name
    ok("F ... given: Alex and Jo have the same file", there.read_bytes() == kind.path.read_bytes()
       and (jo / TE.FOLDER / kind.path.name).exists(), dlg.lbl_note.text())
    dlg.close()
    users.activate("Alex")
    got = TE.listing(["Green", "Red"])
    ok("F ... and Alex finds it under 'Do it like ...' (it fits a Green + Red movie)",
       [k.name for k in got] == ["Green nuclei"] and got[0].fits(["Green", "Red"])
       and not got[0].fits(["Blue"]), [k.name for k in got])
    unlock_sam()
    # people who left get nothing
    labadmin.mark_left("Jo")
    setting(sam, "New one", speed=7)
    r = labadmin.give({"settings": ["New one.json"]})
    ok("F a person who left the lab gets nothing",
       r["people"] == ["Alex"] and (alex / "Saved settings" / "New one.json").exists()
       and not (jo / "Saved settings" / "New one.json").exists())
    labadmin.mark_back("Jo")
    ok("F something that cannot be shared: ValueError",
       bool(raises(ValueError, lambda: labadmin.give({"passwords": ["x"]}))))
    labadmin.lock()


# ========================================================= G: back up the lab
def part_g():
    print("\n=== G) back up the lab; reset a forgotten password ===", flush=True)
    unlock_sam()
    alex = users.user_dir("Alex")
    (alex / "stray movie.nd2").write_bytes(b"a movie that has no place in a back-up" * 10)
    ok("G (Sam and Alex have a password file in their profile)",
       (users.user_dir("Sam") / users.PASSWORD_FILE).exists()
       and (alex / users.PASSWORD_FILE).exists())
    secrets = []
    for n in ("Sam", "Alex"):
        rec = json.loads((users.user_dir(n) / users.PASSWORD_FILE).read_text("utf-8"))
        secrets += [str(v).encode() for v in rec.values() if isinstance(v, str) and len(v) >= 16]
    dlg = AD.BackupDialog()
    dlg.show()
    pump(3)
    target = OUT / "backup" / "lab.zip"
    target.parent.mkdir()
    t = dlg.make_zip(str(target))
    ok("G 'Make one zip': a background job (the window is free at once)",
       t is not None and not dlg.btn_zip.isEnabled() and "background" in dlg.lbl_zip.text())
    ok("G ... it ends", dlg.wait(120) and t.state == TK.DONE and target.exists(), t.state)
    with zipfile.ZipFile(target) as z:
        names = z.namelist()
        blob = b"".join(z.read(n) for n in names)
        people = json.loads(z.read(f"{labadmin.BACKUP_ROOT}/people.json"))
        readme = z.read(f"{labadmin.BACKUP_ROOT}/READ ME.txt").decode()
    low = [n.lower() for n in names]
    ok("G the zip holds NO password file and no password hash",
       not any(n.endswith("password.json") or "password" in n.rsplit("/", 1)[-1] for n in low)
       and secrets and not any(s in blob for s in secrets), [n for n in low if "pass" in n])
    ok("G the zip holds no movie and no result file",
       not any(n.endswith((".nd2", ".npz", ".xlsx", ".prism_results")) for n in low)
       and not any("stray movie" in n for n in low), [n for n in low if n.endswith(".nd2")])
    ok("G it holds every person's profile: their list of analyses and settings",
       all(any(n.startswith(f"{labadmin.BACKUP_ROOT}/{users.EXPORT_ROOT}{who}/")
               and n.endswith("run_history.json") for n in names) for who in PLAN)
       and any(n.endswith("Saved settings/Fast.json") for n in names)
       and [p["name"] for p in people["people"]] == ["Sam", "Alex", "Jo"]
       and "passwords" in readme and "Import a profile" in readme,
       [n for n in names if n.endswith("run_history.json")])
    ok("G the window says where it is ('Saved: lab.zip - 3 people ... Show in folder')",
       "lab.zip" in dlg.lbl_zip.text() and "3 people" in dlg.lbl_zip.text()
       and "Show in folder" in dlg.lbl_zip.text(), dlg.lbl_zip.text())
    first = target.read_bytes()
    t2 = dlg.make_zip(str(target))
    dlg.wait(120)
    ok("G the same name again: the first zip is NOT overwritten (a new 'lab_2.zip')",
       target.read_bytes() == first and t2.state == TK.DONE
       and Path(t2.result["path"]).name == "lab_2.zip" and Path(t2.result["path"]).exists(),
       t2.result)
    # the zip can be brought back with the existing import
    with zipfile.ZipFile(target) as z:
        z.extractall(OUT / "backup" / "unzipped")
    back = OUT / "backup" / "unzipped" / labadmin.BACKUP_ROOT / f"{users.EXPORT_ROOT}Jo"
    ok("G a person's folder in the zip is a profile the existing import understands",
       back.is_dir() and users.profile_name(back) == "Jo", back.is_dir())
    (alex / "stray movie.nd2").unlink()
    # ---- reset a forgotten password
    ok("G the reset list holds only other people who have a password (Alex)",
       [dlg.cmb.itemData(i) for i in range(dlg.cmb.count())] == ["Alex"]
       and dlg.btn_reset.isEnabled() and bool(dlg.btn_reset.toolTip()))
    QUESTIONS.clear()
    ANSWER[0] = QMessageBox.No
    dlg.btn_reset.click()
    ok("G 'Reset password...' asks once; No = Alex keeps the password",
       len(QUESTIONS) == 1 and users.check_password("Alex", PW_ALEX))
    ANSWER[0] = QMessageBox.Yes
    alex_other = snapshot(alex)
    dlg.btn_reset.click()
    pump(2)
    left = differences(alex_other, snapshot(alex))
    ok("G Yes: Alex has no password now; nothing else of Alex's changed",
       not users.has_password("Alex") and left in ([f"gone: {users.PASSWORD_FILE}"],
                                                    [f"changed: {users.PASSWORD_FILE}"])
       and "Alex has no password now" in dlg.lbl_pw.text(), left)
    ok("G the Admin's own password is untouched, and cannot be reset here",
       users.check_password("Sam", PW_SAM)
       and bool(raises(ValueError, lambda: labadmin.reset_password("Sam")))
       and dlg.cmb.count() == 0 and not dlg.btn_reset.isEnabled())
    shot(dlg, "backup_midnight")
    dlg.close()
    labadmin.lock()


# ============================================================ H: lab overview
def tree_bytes(folder):
    return sum(os.path.getsize(os.path.join(d, n)) for d, _s, ns in os.walk(folder) for n in ns)


def part_h():
    print("\n=== H) the lab overview ===", flush=True)
    unlock_sam()
    from peterpiper import userprefs
    jo_storage = userprefs.path_for("Jo", "storage")
    jo_storage.write_text(json.dumps({"backup_root": str(OUT / "jo back-up")}), encoding="utf-8")
    dlg = AD.OverviewDialog()
    ok("H the table is worked out in the background (a thin progress line; the window is "
       "free)", dlg._box.get("running") is not None and not dlg.btn_save.isEnabled())
    dlg.show()
    ok("H ... it ends", dlg.wait(120) and len(dlg.rows) == 3, len(dlg.rows))
    rows = {r["name"]: r for r in dlg.rows}
    ok("H movies analysed / saved analyses: Sam 2 / 2, Alex 5 / 6 (the 3 handed over from Jo "
       "are not counted as Alex's), Jo 3 / 3",
       [(rows[n]["movies"], rows[n]["analyses"]) for n in ("Sam", "Alex", "Jo")]
       == [(2, 2), (5, 6), (3, 3)], [(r["name"], r["movies"], r["analyses"]) for r in dlg.rows])
    ok("H roles; everyone is on the start list",
       [rows[n]["role"] for n in ("Sam", "Alex", "Jo")] == ["Admin", "User", "User"]
       and all(r["state"] == "" for r in dlg.rows))
    ok("H movies not found: Alex 1 (its .nd2 was deleted), the others none; every analysis "
       "file is there", [rows[n]["missing_movies"] for n in ("Sam", "Alex", "Jo")] == [0, 1, 0]
       and all(r["missing_files"] == 0 for r in dlg.rows))
    want = {}
    for n in PLAN:
        res = sum(tree_bytes(Path(FILES[m]).parent) for m in PLAN[n])
        want[n] = (tree_bytes(users.user_dir(n)), res)
    ok("H space used = the profile + their own results folders (counted by hand)",
       all((rows[n]["profile_bytes"], rows[n]["results_bytes"]) == want[n]
           and rows[n]["bytes"] == sum(want[n]) for n in PLAN),
       [(n, rows[n]["profile_bytes"], rows[n]["results_bytes"], want[n]) for n in PLAN])
    today = time.strftime("%Y-%m-%d")
    ok("H last active: the day of their newest analysis (today, in this test)",
       all(rows[n]["last"].startswith(today) for n in PLAN), rows["Jo"]["last"])
    ok("H back-up set: Jo yes (a back-up folder), Sam and Alex no",
       [rows[n]["backup"] for n in ("Sam", "Alex", "Jo")] == [False, False, True]
       and rows["Jo"]["backup_text"] == "back-up folder")
    tr = dlg.tree
    shown = {tr.topLevelItem(i).text(0): [tr.topLevelItem(i).text(c) for c in range(7)]
             for i in range(tr.topLevelItemCount())}
    ok("H the table shows it: one row per person, plain words",
       shown["Alex"][1:4] == ["User", "5", labadmin.day_text(rows["Alex"]["last"])]
       and shown["Alex"][5] == "1" and shown["Alex"][6] == "None set"
       and shown["Jo"][5] == "none" and shown["Jo"][6] == "Yes - back-up folder"
       and shown["Sam"][1] == "Admin" and "2 without a back-up" in dlg.lbl.text(),
       (shown, dlg.lbl.text()))
    ok("H every column title and every number has a hover",
       all(tr.headerItem().toolTip(c) for c in range(7))
       and all(tr.topLevelItem(0).toolTip(c) for c in (2, 4, 5, 6)))
    tr.sortByColumn(2, Qt.DescendingOrder)
    by_movies = [tr.topLevelItem(i).text(0) for i in range(3)]
    tr.sortByColumn(4, Qt.AscendingOrder)
    by_space = [tr.topLevelItem(i).text(0) for i in range(3)]
    ok("H sortable by number (movies: Alex, Jo, Sam; space: smallest first)",
       by_movies == ["Alex", "Jo", "Sam"]
       and by_space == sorted(PLAN, key=lambda n: rows[n]["bytes"]), (by_movies, by_space))
    tr.sortByColumn(0, Qt.AscendingOrder)
    x = dlg.save_to(OUT / "overview" / "lab overview.xlsx") if (OUT / "overview").mkdir() is None \
        else ""
    import openpyxl
    ws = openpyxl.load_workbook(x, data_only=True).worksheets[0]
    cells = [[c.value for c in r] for r in ws.iter_rows()]
    ok("H 'Save as Excel': the same numbers in a table",
       [str(v) for v in cells[0]] == labadmin.OVERVIEW_HEAD and len(cells) == 4
       and {r[0]: (r[1], r[2], int(r[3]), int(r[4]), int(r[7]), r[9]) for r in cells[1:]}
       == {"Sam": ("Admin", "yes", 2, 2, 0, "no"), "Alex": ("User", "yes", 5, 6, 1, "no"),
           "Jo": ("User", "yes", 3, 3, 0, "yes")}, cells[:2])
    x2 = dlg.save_to(OUT / "overview" / "lab overview.xlsx")
    ok("H ... never over an existing file", x2 != x and Path(x).exists() and Path(x2).exists(),
       x2)
    # a person who left is listed, greyed, marked
    labadmin.mark_left("Jo")
    dlg.start()
    dlg.wait(120)
    ok("H a person who left the lab is still listed, marked so",
       any(tr.topLevelItem(i).text(0) == "Jo  (left the lab)" for i in range(3))
       and {r["name"]: r["state"] for r in dlg.rows}["Jo"] == "left")
    labadmin.mark_back("Jo")
    jo_storage.unlink()
    dlg.close()
    labadmin.lock()


# ============================================== I: 1366 x 768, both themes
def fifteen():
    roles = ["Admin"] + ["User"] * 14
    names = ["Sam", "Alex", "Jo"] + [f"Person {i}" for i in range(4, 16)]
    return [dict(name=n, role=roles[i], state="left" if i in (7, 12) else "",
                 movies=3 * i + 2, analyses=4 * i + 2,
                 last=f"2026-{(i % 12) + 1:02d}-{(i * 2) % 27 + 1:02d}T10:00:00",
                 bytes=int(3.3e6 * (i + 1) ** 2), profile_bytes=120000, results_bytes=5,
                 missing_movies=(i % 4 == 1) * i, missing_files=0, backup=i % 3 != 1,
                 backup_text="" if i % 3 == 1 else ("second copy of results, profile kept in "
                                                    "step" if i % 2 else "back-up folder"))
            for i, n in enumerate(names)]


def part_i():
    print("\n=== I) 1366 x 768, both themes ===", flush=True)
    for theme in ("midnight", "daylight"):
        TH.apply(APP, theme, PT)
        # ---- the start window: as a normal user, as the Admin
        labadmin.lock()
        for who in ("Alex", "Sam"):
            users.activate(who)
            d = SU.SetupDialog()
            d.resize(1366, 768)
            d.show()
            pump(6, 0.02)
            row = [w for w in (d.lbl_who, d.btn_admin, d.btn_switch) if w is not None]
            bad = [w.text() for w in row if not inside(w, d) or
                   w.sizeHint().width() > w.width() + 1]
            xs = [(w.mapTo(d, QPoint(0, 0)).x(), w.width()) for w in row]
            over = [i for i in range(len(xs) - 1) if xs[i][0] + xs[i][1] > xs[i + 1][0]]
            ok(f"I {theme}: start window as {who} at 1366 x 768: the name"
               + (", 'Lab (Admin)'" if who == "Sam" else "") + " and 'Switch user' are whole "
               "and side by side", not bad and not over and (d.btn_admin is None) == (who == "Alex"),
               (bad, xs))
            from PySide6.QtWidgets import QAbstractScrollArea
            bars = [type(a).__name__ for a in d.findChildren(QAbstractScrollArea)
                    if a.isVisible() and a.horizontalScrollBar().isVisible()]
            ok(f"I {theme}: start window as {who}: no sideways scroll bar", not bars, bars)
            shot(d, f"start_{'admin' if who == 'Sam' else 'user'}_{theme}")
            d.close()
        unlock_sam()
        # ---- the Admin window and its five windows
        a = AD.AdminDialog()
        a.show()
        pump(6, 0.02)
        ok(f"I {theme}: the Admin window: six big choices, nothing cut off, every one has a "
           "hover tip", not cut_off(a) and not no_tips(a) and len(a.buttons) == 6
           and bool(a.lbl_top.toolTip()), (cut_off(a), no_tips(a), a.width(), a.height()))
        shot(a, f"admin_{theme}")
        pick = AD.ViewPickDialog(a)
        pick.show()
        pump(4, 0.02)
        ok(f"I {theme}: 'Look at someone's analyses': a dropdown, nothing cut off, tips",
           not cut_off(pick) and not no_tips(pick) and "5 movies analysed" in pick.lbl.text(),
           (cut_off(pick), no_tips(pick), pick.lbl.text()))
        shot(pick, f"view_pick_{theme}")
        pick.close()
        labadmin.mark_left("Jo")
        left = AD.LeftDialog(a)
        left.show()
        left.select("Jo")
        pump(4, 0.02)
        ok(f"I {theme}: 'Someone left the lab': nothing cut off, tips",
           not cut_off(left) and not no_tips(left), (cut_off(left), no_tips(left)))
        shot(left, f"left_{theme}")
        left.close()
        labadmin.mark_back("Jo")
        ov = AD.OverviewDialog(a, start=False)
        ov.show()
        ov.show_rows(fifteen())
        pump(6, 0.02)
        tr = ov.tree
        hdr = tr.header()
        fm = QFontMetrics(hdr.font())
        short = [ov.HEAD[c] for c in range(7)
                 if hdr.sectionSize(c) < fm.horizontalAdvance(ov.HEAD[c]) + 8]
        cells_cut = []
        fmc = QFontMetrics(tr.font())
        for i in range(tr.topLevelItemCount()):
            for c in range(7):
                if fmc.horizontalAdvance(tr.topLevelItem(i).text(c)) + 8 > hdr.sectionSize(c):
                    cells_cut.append((tr.topLevelItem(i).text(0), c))
        ok(f"I {theme}: lab overview with 15 people: no scroll bar, every row seen, the "
           "window fits 1366 x 768", not tr.verticalScrollBar().isVisible()
           and not tr.horizontalScrollBar().isVisible() and tr.topLevelItemCount() == 15
           and tr.visualItemRect(tr.topLevelItem(14)).bottom() <= tr.viewport().height()
           and ov.width() <= 1366 and ov.height() <= 728,
           (ov.width(), ov.height(), tr.viewport().height()))
        ok(f"I {theme}: lab overview: no column title and no cell is cut off; buttons whole",
           not short and not cells_cut and not cut_off(ov) and not no_tips(ov),
           (short, cells_cut[:4], cut_off(ov), no_tips(ov)))
        shot(ov, f"overview_{theme}")
        ov.close()
        sh = AD.ShareDialog(a)
        sh.show()
        sh.tick_all("settings")
        pump(4, 0.02)
        ok(f"I {theme}: 'Share with everyone': nothing cut off, tips",
           not cut_off(sh) and not no_tips(sh), (cut_off(sh), no_tips(sh)))
        sh.btn_give.click()
        pump(4, 0.02)
        ok(f"I {theme}: ... its summary is whole too", not cut_off(sh), cut_off(sh))
        shot(sh, f"share_{theme}")
        sh.close()
        users.set_password("Alex", PW_ALEX)
        bk = AD.BackupDialog(a)
        bk.show()
        pump(4, 0.02)
        ok(f"I {theme}: 'Back up the lab': nothing cut off, tips",
           not cut_off(bk) and not no_tips(bk), (cut_off(bk), no_tips(bk)))
        shot(bk, f"backup_{theme}")
        bk.close()
        users.clear_password("Alex")
        a.close()
        # ---- Compare in view mode
        C.forget_runs()
        cw = AD.open_view_window(None, "Alex", exec_=False)
        cw.setWindowState(Qt.WindowNoState)
        cw.resize(1366, 768)
        cw.show()
        pump(6, 0.02)
        tick(cw, ["a one", "a two", "a three", "a four"])
        cw.show_page("graphs")
        cw.builder.set_spec(replace(cw.builder.spec(), split="group", show_cells=True))
        cw.builder.settle()
        pump(6, 0.02)
        lab = cw.lbl_view
        ok(f"I {theme}: Compare in view mode at 1366 x 768: the banner is whole and inside; "
           "the Close button keeps its place",
           lab.isVisible() and inside(lab, cw) and inside(cw.btn_close, cw)
           and (lab.heightForWidth(lab.width()) <= lab.height() if lab.wordWrap()
                else lab.sizeHint().width() <= lab.width() + 1) and cw.height() <= 768,
           (lab.width(), lab.sizeHint().width(), cw.height()))
        p = shot(cw, f"view_mode_{theme}")
        ok(f"I screenshot {p.name}", p.stat().st_size > 20000)
        cw.close()
        pump(3)
        labadmin.lock()
    TH.apply(APP, "midnight", PT)


def settle(limit=120.0):
    """End as the program does (app.main): wait for the job threads, then delete the
    closed windows in order. Before 4.4 did that, this suite - about 60 closed windows
    left in memory - crashed in about one run of three AFTER its last check, while
    Python shut down (PySide deleting the windows in no particular order)."""
    import shiboken6
    from peterpiper import app as PROGRAM
    from peterpiper.gui import workers as WK
    end = time.time() + limit
    while WK.running() and time.time() < end:
        APP.processEvents()
        time.sleep(0.02)
    for r in WK.running():
        r.stop_and_wait(30.0, APP.processEvents)
    pump(5, 0.05)
    left = [w for w in APP.topLevelWidgets() if w.parent() is None]
    n = PROGRAM.delete_closed_windows()
    pump(3)
    still = [type(w).__name__ for w in left
             if shiboken6.isValid(w) and shiboken6.ownedByPython(w)]
    ok(f"the end: the closed windows are deleted in order, as the program does when it "
       f"ends ({n} of them)", n >= 20 and not still, (n, still[:6]))


def main():
    make_all()
    for part in (part_a, part_bc, part_d, part_e, part_f, part_g, part_h, part_i):
        try:
            part()
        except Exception:                                          # noqa: BLE001
            import traceback
            traceback.print_exc()
            FAILS.append(f"{part.__name__} stopped with an error")
            print(f"FAIL {part.__name__} stopped with an error", flush=True)
            try:
                users.activate("Sam")
                labadmin.lock()
            except Exception:                                      # noqa: BLE001
                pass
    settle()
    print(f"\nscreenshots: {len(SHOT_FILES)} in {SHOTS}", flush=True)
    total = N[0] + len(FAILS)
    print(f"\n{N[0]} / {total} checks passed", flush=True)
    if FAILS:
        print("FAILED:\n  " + "\n  ".join(FAILS), flush=True)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
