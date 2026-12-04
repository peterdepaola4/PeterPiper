"""
Developer test (not shipped): PeterPiper 4.4 - "Teach PeterPiper this kind of
movie", "Do it like ..." and "Quick mode: just pick". Synthetic movies only (made
here from a fixed seed; channels "Green" and "Red"; made-up file names).

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
    QT_QPA_FONTDIR=C:/Windows/Fonts python dev_tests/test_v44_teach.py

A) TEACH (teach.py, no window)
  A1 a taught kind is a saved-settings file + a "teach" part; one file per kind,
     written in one step; the one-line description
  A2 listed first for a movie with the same channel names, after the others (with
     the reason) for a movie with other names
  A3 apply() gives the same Settings as the equivalent saved-settings file; a channel
     the movie does not have is said plainly, never guessed
  A4 a damaged file is skipped; rename; delete; the same name replaces
B) THE WINDOW
  B1 the Teach buttons: off until the cells are tracked, on Track & check and
     Graphs & export; the window: name from the channels, at most 5 short lines, Save
  B2 a fitting movie opened afterwards has the standard settings: nothing is applied
     without picking
  B3 'Do it like ...': fitting kinds first, the others greyed with the reason; picking
     one gives exactly the Settings of 'Load analysis settings...' with the equivalent
     file; one line says what was set; Undo restores the settings and rules
  B4 the batch window offers the taught kinds
C) QUICK MODE
  C1 the five kinds of question in order ('Which picture shows your cells best?'
     first), each with 2 - 3 choices, no text longer than 8 words, driven by clicks /
     keys 1 2 3 to the end card; the thin line never goes backwards
  C2 the same choices made through the normal pages give identical ROIs, included
     cells, background and measured numbers (number for number)
  C3 Back takes one answer back (the window's own Undo) and asks again; Stop here
     keeps what was done
  C4 nothing is cut off at 1366 x 768; no wheel: a wheel over the window changes
     nothing
  C5 a taught kind picked first: the channel and the outline questions are skipped
     (taught), fewer clicks, same result as the first movie's choices
  C6 the channel question: the click sets the rule the rule row's own dropdown sets
     (and the same numbers to the end); Back restores the rules; not asked with
     cells drawn
  C7 pictures: every picture has its own brightness range (a dim cell shows, a bright
     one is not burnt out - pixel statistics); the fix cards share one crop and carry
     the ideas' own names; captions sit under the pictures
  C8 a cell that leaves the picture: said, the image edge shown, two choices only
D) screenshots (both themes) into _out/shots/v44_*.png

One part only:  python dev_tests/test_v44_teach.py C
"""
from __future__ import annotations

import dataclasses
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v44_teach"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ["PETERPIPER_NO_UPDATE_CHECK"] = "1"
os.environ.setdefault("PETERPIPER_TRACK_PROCS", "1")   # 16 cells: the workers are never used
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(HERE))

from PySide6.QtCore import QPoint, QPointF, Qt                         # noqa: E402
from PySide6.QtGui import QWheelEvent                                  # noqa: E402
from PySide6.QtTest import QTest                                       # noqa: E402
from PySide6.QtWidgets import (QApplication, QFileDialog, QLabel,      # noqa: E402
                               QMessageBox, QPushButton, QWidget)

APP = QApplication.instance() or QApplication([])

import numpy as np                                                     # noqa: E402
from peterpiper import presets as PR                                   # noqa: E402
from peterpiper import sysmem                                          # noqa: E402
from peterpiper import teach as TE                                     # noqa: E402
from peterpiper import trouble as TB                                   # noqa: E402
from peterpiper.config import Experiment, Settings                     # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402
from peterpiper.nd2io import ImageSource                               # noqa: E402

RESULTS = []
QMessageBox.exec = lambda self: 0
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
W.base_font_pt()
TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
sysmem.fake(available=16e9)
PARTS = [a.upper() for a in sys.argv[1:]] or ["A", "B", "C", "D"]


def ok(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f"  [{extra}]" if extra != "" else ""),
          flush=True)


def pump(sec=0.2):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.005)


def wait(w, limit=180):
    t = time.time()
    pump(0.2)
    while (w._busy_now() or w.bg_busy() or w.retracking() or w._retrack_timer.isActive()) \
            and time.time() - t < limit:
        pump(0.05)
    pump(0.3)


# ==========================================================================
#  The synthetic movie: 16 nuclei, two of them dim, one big, two that fade away
#  and one that jumps - so every kind of question has something to ask
# ==========================================================================
T, H, WD = 10, 200, 300
UM, SPF = 0.5, 30.0
DIM, BIG, FADES, JUMPS = (5, 10), 3, (6, 12), 9


LEAVER = 16                                        # (edge movies) walks out to the right


def centre(n, t):
    if n == LEAVER:
        return 100.0, 262.0 + 3.5 * t              # touches the right edge at the end
    cy, cx = 32 + 44 * (n // 4) + 0.4 * t, 32 + 44 * (n % 4) + 0.3 * t
    if n == JUMPS and t >= 5:
        cx += 9.0                                  # 4.5 um in one step
    return cy, cx


def make_frames(seed=11, n_ch=2, edge=False):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:WD]
    out = np.zeros((T, n_ch, H, WD), np.uint16)
    for t in range(T):
        st = np.full((n_ch, H, WD), 200.0)
        for n in range(17 if edge else 16):
            cy, cx = centre(n, t)
            r = 12.5 if n == BIG else 9.0
            inside = (yy - cy) ** 2 + (xx - cx) ** 2 < r ** 2
            amp = 520.0 if n in DIM else 1500.0 + 40 * n
            if n in FADES:
                amp *= max(0.0, 1.0 - 0.25 * max(0, t - 2))     # gone from timepoint 7
            st[0][inside] += amp
            if n_ch > 1:
                st[1][inside] += 0.5 * amp
            for c in range(2, n_ch):
                st[c][inside] += 300.0
        st += rng.normal(0, 8, st.shape)
        out[t] = np.clip(np.round(st), 0, 65535).astype(np.uint16)
    return out


FRAMES = {}


def movie(name, channels=("Green", "Red"), seed=11, edge=False):
    key = (seed, len(channels), edge)
    if key not in FRAMES:
        FRAMES[key] = make_frames(seed, len(channels), edge)
    frames = FRAMES[key]

    class Movie(ImageSource):
        def __init__(self):
            self.channels = list(channels)
            self.n_timepoints, self.height, self.width = T, H, WD

        def frame(self, t):
            return frames[int(t)]

    d = OUT / "movies"
    out = d / f"OUTPUT_{name}" / "results"
    out.mkdir(parents=True, exist_ok=True)
    exp = Experiment(nd2_path=str(d / f"{name}.nd2"), out_dir=str(out), channels=list(channels),
                     n_timepoints=T, width=WD, height=H, um_per_px=UM, seconds_per_frame=SPF)
    exp.export_tiffs = False
    if not Path(exp.nd2_path).exists():
        Path(exp.nd2_path).write_bytes((f"stands in for {name} " * 40).encode())
    return Movie(), exp


def make_window(name, channels=("Green", "Red"), settings=None, size=(1366, 728), seed=11,
                edge=False):
    from peterpiper.gui.clickwin import ClickWindow
    ClickWindow._ask_previous_run = lambda self, runs, **k: None
    src, exp = movie(name, channels, seed, edge)
    w = ClickWindow(src, exp, settings or Settings(baseline_timepoint=1))
    w._paths_ok = lambda *a, **k: True
    w.resize(*size)
    w.show()
    t0 = time.time()
    while (not w._offered or not w._bg_cands) and time.time() - t0 < 30:
        pump(0.1)
    pump(0.3)
    return w


def close(w):
    try:
        w._dirty = False
        w.close()
    except Exception:                                                  # noqa: BLE001
        pass
    pump(0.3)


def same(a, b):
    a, b = np.asarray(a), np.asarray(b)
    return a.shape == b.shape and bool(np.array_equal(a, b, equal_nan=a.dtype.kind == "f"))


def same_roi(a, b):
    if a is None or b is None:
        return a is b
    return tuple(a.bbox) == tuple(b.bbox) and same(a.mask, b.mask)


def same_analysis(a, b):
    """ROIs, background, included cells and every measured number of two windows."""
    why = []
    if len(a.cells) != len(b.cells):
        return [f"cells {len(a.cells)} vs {len(b.cells)}"]
    for k, (ca, cb) in enumerate(zip(a.cells, b.cells)):
        if set(ca) != set(cb) or any(not same_roi(ca[c], cb[c]) for c in ca):
            why.append(f"cell {k + 1} drawn differently")
    if not same_roi(a.background, b.background):
        why.append("background")
    if {c: sorted(v) for c, v in a.excl.items()} != {c: sorted(v) for c, v in b.excl.items()}:
        why.append(f"included cells {a.excl} vs {b.excl}")
    if (a.track is None) != (b.track is None):
        why.append("tracked / not tracked")
    elif a.track is not None:
        for c in a.track["meas"]:
            Ma, Mb = a.track["meas"][c], b.track["meas"][c]
            for f in ("mean", "area_px", "background", "background_sd", "n_saturated",
                      "quality"):
                va, vb = getattr(Ma, f, None), getattr(Mb, f, None)
                if va is None and vb is None:
                    continue
                if va is None or vb is None or not same(va, vb):
                    why.append(f"{c}.{f}")
            ga, gb = a.track["rois"][c], b.track["rois"][c]
            if len(ga) != len(gb) or any(not same_roi(ra, rb) for la, lb in zip(ga, gb)
                                         for ra, rb in zip(la, lb)):
                why.append(f"{c} tracked outlines")
    if a.overrides.keys() != b.overrides.keys():
        why.append("per-cell choices")
    return why


def words(text):
    return len([x for x in str(text).replace("-", " ").split() if any(ch.isalnum() for ch in x)])


# ==========================================================================
#  A) teach.py
# ==========================================================================
def part_a():
    from peterpiper.rules import HELP, TrackRule
    names = ["Green", "Red"]
    s = Settings(baseline_timepoint=2, max_move_um=4.0, track_size_tol=0.4, gate_snr=6.0)
    s.track_rules = [TrackRule("nucleus", 0, HELP, -1, (1,)).to_dict(names)]
    s.graph_style = {"error": "SD", "font_pt": 14.0}
    s.export_list = ["excel", "methods"]
    k = TE.save("Green + Red", s, names, outline_steps=-2, background="proposed", n_cells=14,
                n_out=2)
    blob = json.loads(k.path.read_text(encoding="utf-8"))
    ok("A1 one file in the profile's 'Taught movies', a saved-settings file with a teach part",
       k.path.parent == TE.folder() and str(OUT / "home") in str(k.path)
       and blob["kind"] == PR.KIND and blob["analysis"] == dataclasses.asdict(s)
       and blob["teach"]["needs"] == ["Green", "Red"] and blob["teach"]["outline_steps"] == -2
       and blob["teach"]["channels"] == names and PR.read(k.path)["name"] == "Green + Red",
       k.path.name)
    ok("A1 no half-written file is left beside it (written in one step)",
       [p.name for p in TE.folder().iterdir()] == ["Green + Red.json"])
    ok("A1 the one-line description", k.describe() ==
       "Follows Green nuclei, uses Red to find them, leaves out cells without Red",
       k.describe())
    ok("A1 the name is made from the channel names", TE.default_name(s.track_rules)
       == "Green + Red")
    s2 = Settings()
    s2.track_rules = [TrackRule("nucleus", 0).to_dict(["Blue", "Far"])]
    TE.save("Blue only", s2, ["Blue", "Far"])
    fit = TE.listing(names)
    other = TE.listing(["Blue", "Far"])
    ok("A2 a movie with the same channel names: that kind first; the other after it, with "
       "the reason", [x.name for x in fit] == ["Green + Red", "Blue only"]
       and fit[0].fits(names) and not fit[1].fits(names) and fit[0].why_not(names) == ""
       and "Blue" in fit[1].why_not(names) and "Green" in fit[1].why_not(names),
       fit[1].why_not(names))
    ok("A2 a movie with other names: its own kind first, 'Green + Red' not fitting",
       [x.name for x in other] == ["Blue only", "Green + Red"] and not other[1].fits(
           ["Blue", "Far"]) and "Green and Red" in other[1].why_not(["Blue", "Far"]),
       other[1].why_not(["Blue", "Far"]))
    ok("A2 the order of the channels in the file does not matter (names, not positions)",
       fit[0].fits(["Red", "Blue", "Green"]))
    # A3
    base = Settings(ui_theme="daylight", baseline_timepoint=5, play_fps=4.0)
    p = PR.save(OUT / "equiv.json", "equiv", analysis=s)
    by_hand = PR.analysis_settings(PR.read(p), base)
    got = TE.apply(fit[0], base, names)
    ok("A3 apply() = the Settings of the equivalent saved-settings file",
       dataclasses.asdict(got.settings) == dataclasses.asdict(by_hand)
       and got.settings is not base and base.baseline_timepoint == 5)
    ok("A3 the rules for this movie's channels, the outline and one line of what was set",
       len(got.rules) == 1 and got.rules[0].a == 0 and got.rules[0].helper_list() == [1]
       and got.outline_steps == -2 and got.missing == [] and got.detector is None
       and got.said.startswith("Set like 'Green + Red': follows Green nuclei"), got.said)
    ok("A3 ... and the line says the outline the quick mode will use",
       got.said.endswith("In the quick mode: outline a little tighter."), got.said)
    sw = TE.apply(fit[0], base, ["Red", "Green"])
    ok("A3 channels in another order: the rule follows the NAME",
       sw.rules[0].a == 1 and sw.rules[0].helper_list() == [0])
    miss = TE.apply(fit[0], base, ["Green", "Blue"])
    ok("A3 a channel the movie does not have: said plainly, the rule is not guessed",
       miss.rules == [] and len(miss.missing) == 1 and "no channel Red" in miss.missing[0]
       and "Not set:" in miss.said, miss.missing)
    # A4
    (TE.folder() / "broken.json").write_text("{ this is not json", encoding="utf-8")
    (TE.folder() / "other.json").write_text(json.dumps({"kind": "something else"}),
                                            encoding="utf-8")
    (TE.folder() / "plain settings.json").write_text(
        json.dumps(PR.make_blob("plain", Settings())), encoding="utf-8")
    ok("A4 damaged / foreign files are skipped, the list still works",
       [x.name for x in TE.listing(names)] == ["Green + Red", "Blue only"])
    r = TE.rename("Blue only", "Blue nuclei")
    ok("A4 rename: one file, the new name inside", r.name == "Blue nuclei"
       and not (TE.folder() / "Blue only.json").exists()
       and json.loads(r.path.read_text(encoding="utf-8"))["name"] == "Blue nuclei"
       and [x.name for x in TE.listing(names)] == ["Green + Red", "Blue nuclei"])
    try:
        TE.rename("Blue nuclei", "Green + Red")
        taken = False
    except FileExistsError:
        taken = True
    ok("A4 rename onto a name that is taken is refused", taken
       and TE.find("Green + Red").outline_steps == -2)
    s3 = dataclasses.replace(s, baseline_timepoint=3)
    TE.save("Green + Red", s3, names, outline_steps=0)
    ok("A4 teaching the same name again replaces it (one file)",
       TE.find("Green + Red").outline_steps == 0
       and TE.find("Green + Red").blob["analysis"]["baseline_timepoint"] == 3
       and len([x for x in TE.listing() if x.name == "Green + Red"]) == 1)
    ok("A4 delete", TE.delete("Blue nuclei") and not TE.delete("Blue nuclei")
       and [x.name for x in TE.listing()] == ["Green + Red"])
    lines = TE.summary(s.track_rules, "", -2, "proposed", s, 14, 2)
    ok("A1 what will be remembered: at most 5 short lines",
       1 <= len(lines) <= 5 and all(len(x) <= 110 for x in lines), lines)
    for p_ in TE.folder().glob("*.json"):
        p_.unlink()


# ==========================================================================
#  Driving the quick mode
# ==========================================================================
def run_quick(w, plan, log, shots=None, stop_at=None, mouse=True):
    """Answer every question with plan(kind, dlg) -> 1 / 2 / 3; log gets one entry per
    question. Returns the dialog (at its end card, or where stop_at(kind, dlg) said)."""
    from peterpiper.gui.quickpick import QuickPick
    dlg = QuickPick(w)
    dlg.show()
    t0 = time.time()
    n = 0
    dlg.busy_seen = []                             # the texts of the waiting cards
    dlg.bars = []                                  # the thin line, at every look
    while time.time() - t0 < 600:
        pump(0.05)
        dlg.bars.append(dlg.bar.value())
        if dlg.busy():
            if dlg.question() not in dlg.busy_seen:
                dlg.busy_seen.append(dlg.question())
            if shots is not None and "busy" not in shots and w._busy_now():
                shots["busy"] = dlg.grab()
            continue
        kind = dlg.kind
        if shots is not None and kind not in shots:
            pump(0.1)
            shots[kind] = dlg.grab()
        if kind in ("end", "stuck") or (stop_at is not None and stop_at(kind, dlg)):
            break
        i = plan(kind, dlg)
        cell = None
        if kind == "keep":
            cell = dlg.keep_list[dlg.keep_i]
        elif kind in ("follow", "fix"):
            cell = dlg.follow_list[dlg.follow_i]
        entry = dict(kind=kind, q=dlg.question(), hint=dlg.hint(), n=len(dlg.choices),
                     labels=[c[0] for c in dlg.choices], pick=i, cell=cell,
                     label=dlg.choices[i - 1][0], count=dlg.lbl_n.text(), fits=fits(dlg),
                     bar=dlg.bar.value(), edge=dlg.edge,
                     boxes=[p.box for p in dlg.pics],
                     shown=[p.channel for p in dlg.pics],
                     outside=[p.inside is not None for p in dlg.pics],
                     # a caption sits in its own strip UNDER the picture
                     caps=all(p.height() == p.side + p.strip and (p.strip > 0)
                              == bool(p.caption) for p in dlg.pics))
        if kind == "fix":
            res = [r for r in dlg.fix["results"] if r.rois and not r.error]
            shown = [next(r for r in res if r.candidate.current)] + \
                [r for r in TB.ranked(res) if not r.candidate.current][:2]
            entry["cand"] = shown[i - 1].candidate
            entry["ideas"] = [r.candidate.label for r in shown]
        log.append(entry)
        n += 1
        if mouse and n % 3 == 1:                 # a real key press
            QTest.keyClick(dlg, getattr(Qt, f"Key_{i}"))
        elif mouse and n % 3 == 2:               # a real mouse click on the choice
            from peterpiper.gui.quickpick import Card
            target = ([c for c in dlg.findChildren(Card)] or
                      [b for b in dlg.stage.findChildren(QPushButton)])[i - 1]
            QTest.mouseClick(target, Qt.LeftButton, Qt.NoModifier,
                             QPoint(target.width() // 2, target.height() // 2))
        else:
            dlg.press(i)
    return dlg


def fits(dlg):
    """'' when nothing is cut off: the window fits 1366 x 768 with the task bar, every
    visible part lies inside its parent, every text has the room it asks for."""
    bad = []
    if dlg.width() > 1366 or dlg.height() > 728:
        bad.append(f"window {dlg.width()} x {dlg.height()}")
    for c in dlg.findChildren(QWidget):
        if not c.isVisibleTo(dlg):
            continue
        p = c.parentWidget()
        g = c.geometry()
        if p is not None and (g.left() < -1 or g.top() < -1 or g.right() > p.width() + 1
                              or g.bottom() > p.height() + 1):
            bad.append(f"{type(c).__name__} '{getattr(c, 'text', lambda: '')()}' outside")
        if isinstance(c, (QLabel, QPushButton)) and c.text():
            need = c.fontMetrics().horizontalAdvance(c.text().replace("&&", "&"))
            if isinstance(c, QLabel) and (c.wordWrap() or "<" in c.text()):
                continue
            if need > c.width() + 2:
                bad.append(f"'{c.text()}' needs {need} px, has {c.width()}")
    return "; ".join(bad)


def plan_main(kind, dlg):
    if kind == "channel":
        return 1                                   # Green (the channel it has by itself)
    if kind == "background":
        return 2
    if kind == "outline":
        return 1                                   # Tighter
    if kind == "keep":
        return (2, 1, 3)[dlg.keep_i % 3]           # Leave out, Keep, Not sure ...
    if kind == "follow":
        if dlg.follow_i == 0 and len(dlg.choices) == 3:
            return 3                               # Try to fix it
        return 2 if dlg.follow_i == 1 else 1       # No - leave it out / Yes
    if kind == "fix":
        return 2                                   # Another way
    return 1


def plan_red(kind, dlg):
    return 2 if kind == "channel" else plan_main(kind, dlg)


def by_hand(w, log):
    """The same choices through the normal pages' own controls."""
    comp = "nucleus"
    for e in log:
        if e["kind"] == "channel":                 # the rule row's own 'using [channel]'
            w._rows[0]["a"].setCurrentIndex(e["pick"] - 1)
            pump(0.2)
        elif e["kind"] == "background":
            w.picker._browse(e["pick"] - 1)
            w.picker.btn_use.click()
            pump(0.2)
            w.btn_auto.click()                     # AUTO-DETECT
            wait(w)
        elif e["kind"] == "outline":
            steps = {"Tighter": -2, "As found": 0, "Wider": 2}[e["label"]]
            if steps:
                w._tool_btn["resize"].click()
                w.chk_resize_all.setChecked(True)
                for _ in range(abs(steps)):        # the wheel, one notch at a time
                    w.view.wheel_steps.emit(1 if steps > 0 else -1)
                w._tool_btn["resize"].click()
                w.chk_resize_all.setChecked(False)
        elif e["kind"] == "keep":
            if e["label"] == "Leave out":
                w._set_include(comp, e["cell"], False)
        elif e["kind"] == "follow":
            if w.track is None:
                w.flow.btn_next.click()            # 'Track N cells'
                wait(w)
            if e["label"] in ("No - leave it out", "Leave it out"):
                w.traces.include_set.emit(e["cell"], False)
                pump(0.1)
        elif e["kind"] == "fix":
            cand = e["cand"]
            if not cand.current:                   # the troubleshooter's 'Use this'
                w._use_cell_overrides(e["cell"], comp, TB.choice_overrides(
                    w.overrides, e["cell"], comp, cand))
                wait(w)
    if w.track is None:
        w.flow.btn_next.click()
        wait(w)
    wait(w)


# ==========================================================================
#  C) quick mode   (B uses its tracked window)
# ==========================================================================
STATE = {}


def part_c():
    shots = {}
    log = []
    w = make_window("quick_a")
    start = dataclasses.asdict(w.settings)
    dlg = run_quick(w, plan_main, log, shots)
    wait(w)
    kinds = [e["kind"] for e in log]
    print("   questions:", [(e["kind"], e["cell"], e["label"], e["count"]) for e in log],
          flush=True)
    order = [k for i, k in enumerate(kinds) if i == 0 or kinds[i - 1] != k]
    ok("C1 the five kinds of question, in order, then the end card",
       dlg.kind == "end" and [k for k in order if k != "fix"][:5] ==
       ["channel", "background", "outline", "keep", "follow"] and "fix" in kinds, order)
    ch = log[0]
    ok("C1 the first question: 'Which picture shows your cells best?', one card per "
       "channel under its name, the SAME place in each",
       ch["q"] == "Which picture shows your cells best?" and ch["labels"] == ["Green", "Red"]
       and ch["shown"] == ["Green", "Red"] and len(set(ch["boxes"])) == 1
       and ch["hint"] == "The same place, in each channel.", (ch["labels"], ch["boxes"]))
    ok("C1 the later questions name the picture; the background is shown on every channel",
       all("on the Green picture" in e["hint"] for e in log
           if e["kind"] in ("outline", "keep") or (e["kind"] == "follow" and not e["edge"]))
       and all(e["shown"] == ["all channels"] * 3 for e in log if e["kind"] == "background")
       and dlg.hint() == "Followed on the Green picture.", sorted({e["hint"] for e in log}))
    ok("C1 every question has 2 or 3 choices", all(2 <= e["n"] <= 3 for e in log),
       [(e["kind"], e["n"]) for e in log])
    ok("C1 no question or hint is longer than 8 words",
       all(words(e["q"]) <= 8 and words(e["hint"]) <= 8 for e in log)
       and all(words(x) <= 4 for e in log for x in e["labels"]),
       sorted({(e["q"], e["hint"]) for e in log}))
    ok("C1 at most 8 'keep' and 8 'follow' questions",
       kinds.count("keep") <= 8 and len({e["cell"] for e in log if e["kind"] == "follow"}) <= 8)
    keep_cells = [e["cell"] for e in log if e["kind"] == "keep"]
    ok("C1 'Keep this cell?' asks about the dim and the big cells only",
       3 <= len(keep_cells) <= 8 and len(keep_cells) < len(w.cells), keep_cells)
    fol = [e for e in log if e["kind"] == "follow"]
    ok("C1 'Did it follow the cell?' asks about the two cells that fade away, each once; "
       "all three answers of both kinds were used",
       len(fol) == 2 and len({e["cell"] for e in fol}) == 2
       and {e["label"] for e in fol} == {"Try to fix it", "No - leave it out"}
       and {e["label"] for e in log if e["kind"] == "keep"} == {"Leave out", "Keep", "Not sure"},
       [(e["cell"], e["label"]) for e in fol])
    ok("C1 the end card: 'Done: N cells followed', See the graphs / Teach",
       dlg.question() == f"Done: {dlg.n_followed()} cells followed"
       and [c[0] for c in dlg.choices] == ["See the graphs",
                                           "Teach PeterPiper this kind of movie"]
       and dlg.lbl_n.text() == "Done", dlg.question())
    ok("C4 nothing is cut off at 1366 x 768 (every question and the end card)",
       all(e["fits"] == "" for e in log) and fits(dlg) == "",
       [e["fits"] for e in log if e["fits"]] + [fits(dlg)])
    want, off = 1, []
    for e in log:                                  # ('Try to fix it' is not an answer yet)
        if not (e["count"] == f"Question {want}" or e["count"].startswith(
                f"Question {want} \u00b7 cell ")):
            off.append(e["count"])
        want += e["label"] != "Try to fix it"
    cells_of = [e["count"].split("cell ")[1] for e in log if e["kind"] == "keep"]
    ok("C1 the progress text counts up ('Question 3'), one per answer, with no total that "
       "could jump; the cells asked about are counted ('cell 2 of 5')",
       off == [] and cells_of == [f"{i + 1} of {len(cells_of)}" for i in range(len(cells_of))],
       [e["count"] for e in log])
    ok("C1 the thin line is filled by stage and never goes backwards (full at the end)",
       all(b >= a for a, b in zip(dlg.bars, dlg.bars[1:])) and dlg.bar.value() == 1000
       and [e["bar"] for e in log] == sorted(e["bar"] for e in log)
       and len({e["bar"] for e in log if e["kind"] != "fix"}) >= 6, [e["bar"] for e in log])
    fx = next(e for e in log if e["kind"] == "fix")
    from peterpiper.gui import quickpick as QP
    ok("C7 the fix cards: ONE crop for the three cards and four moments, each card under "
       "the idea's own name (not 'Another way'), on the picture that way follows",
       len(fx["boxes"]) == 12 and len(set(fx["boxes"])) == 1 and fx["labels"][0] == "As it is"
       and fx["labels"][1:] == [QP.few_words(x) for x in fx["ideas"][1:]]
       and not {"Another way", "A third way"} & set(fx["labels"])
       and set(fx["shown"]) <= {"Green", "Red"}, (fx["labels"], fx["ideas"], fx["shown"]))
    ok("C7 a caption is never on the picture (its own strip under it), in every question",
       all(e["caps"] for e in log))
    ok("C1 while the chosen way is applied the card says 'Following this cell again ...'",
       "Following this cell again ..." in dlg.busy_seen and "Trying other ways ..."
       in dlg.busy_seen, dlg.busy_seen)
    real_low = w.traces.low_cells
    w.traces.low_cells = lambda: list(w._live("nucleus"))
    dlg._show_end()
    pump(0.1)
    notes = dlg.notes()
    w.traces.low_cells = real_low
    dlg._show_end()
    pump(0.1)
    ok("C1 the end card says it in one line when many cells are dim against the background, "
       "with the channel (none otherwise)", len(notes) == 1 and notes[0] ==
       f"{dlg.n_followed()} of {dlg.n_followed()} are dim in Green - see Track & check"
       and dlg.notes() == [] and fits(dlg) == "", (notes, dlg.notes()))
    ok("C1 quick mode changed no setting (it only presses the pages' own buttons)",
       {k: v for k, v in dataclasses.asdict(w.settings).items() if k != "seg_timepoint"}
       == {k: v for k, v in start.items() if k != "seg_timepoint"})
    left_out = sorted(w.excl["nucleus"])
    ok("C1 the answers arrived: background 'BG 2', cells left out, a cell's own tracking",
       w._bg_label == "BG 2" and len(left_out) >= 1 and w.track is not None, (w._bg_label,
                                                                             left_out,
                                                                             list(w.overrides)))
    # the end card's buttons
    dlg.press(1)
    pump(0.3)
    ok("C1 'See the graphs' closes the quick mode on the Graphs & export page (no job row "
       "left under the image)", not dlg.isVisible() and w._page == 3 and not dlg.want_teach
       and not w._prow.isVisible())
    # C2 the same by hand
    b = make_window("quick_b")
    by_hand(b, log)
    why = same_analysis(w, b)
    ok("C2 the same choices through the normal pages: identical ROIs, background, included "
       "cells and every measured number", why == [], why)
    ok("C2 ... and it was not trivially the default (outline changed, cells left out)",
       any(e["label"] == "Tighter" for e in log) and len(left_out) >= 1
       and w._outline_steps == -2 == b._outline_steps, (w._outline_steps, b._outline_steps))
    STATE.update(w=w, log=log, shots=shots)
    close(b)

    # C3 Back and Stop here
    log2 = []
    c = make_window("quick_c")
    d2 = run_quick(c, plan_main, log2, stop_at=lambda kind, d: kind == "keep" and d.keep_i == 1,
                   mouse=False)
    ex_before = sorted(c.excl["nucleus"])
    d2.back()
    pump(0.3)
    ok("C3 Back: the last answer (a cell left out) is taken back and asked again",
       d2.kind == "keep" and d2.keep_i == 0 and ex_before == [log2[-1]["cell"]]
       and sorted(c.excl["nucleus"]) == [] and d2.btn_back.isEnabled(), (ex_before, d2.kind))
    d2.back()
    pump(0.3)
    area_found = [int(x["nucleus"].area) for x in c.cells]
    ok("C3 Back again: the outline question, the cells as AUTO-DETECT found them",
       d2.kind == "outline" and c._outline_steps == 0 and len(c.cells) >= 10, d2.kind)
    d2.back()
    pump(0.5)
    ok("C3 Back again: the background question, no cells, no background",
       d2.kind == "background" and c.background is None and not any(c.cells)
       and d2.btn_back.isEnabled(), d2.kind)
    d2.back()
    pump(0.3)
    ok("C3 Back again: the first question (which picture), nothing further back",
       d2.kind == "channel" and not d2.btn_back.isEnabled() and d2.asked == [], d2.kind)
    d2.press(1)
    pump(0.3)
    d2.press(2)
    t0 = time.time()
    while d2.kind != "outline" and time.time() - t0 < 120:
        pump(0.05)
    ok("C3 forward again: the same cells are found", d2.kind == "outline"
       and [int(x["nucleus"].area) for x in c.cells] == area_found)
    QTest.keyClick(d2, Qt.Key_3)                   # Wider
    pump(0.3)
    ok("C3 key 3 answers ('Wider'): every cell bigger", c._outline_steps == 2
       and all(int(x["nucleus"].area) > a for x, a in zip(c.cells, area_found)))
    n_cells = len(c.cells)
    # C4 the wheel changes nothing
    snap = (d2.kind, d2.question(), len(d2.asked), [int(x["nucleus"].area) for x in c.cells])
    for target in [d2] + list(d2.stage.findChildren(QWidget))[:6]:
        ev = QWheelEvent(QPointF(20, 20), QPointF(target.mapToGlobal(QPoint(20, 20))),
                         QPoint(0, 0), QPoint(0, 120), Qt.NoButton, Qt.NoModifier,
                         Qt.NoScrollPhase, False)
        APP.sendEvent(target, ev)
    pump(0.2)
    ok("C4 a mouse wheel over the quick mode answers nothing and changes nothing",
       snap == (d2.kind, d2.question(), len(d2.asked),
                [int(x["nucleus"].area) for x in c.cells]))
    d2.btn_stop.click()
    pump(0.3)
    ok("C3 Stop here: the window closes, what was done stays on the normal pages",
       not d2.isVisible() and c.background is not None and len(c.cells) == n_cells
       and c.track is None and c._bg_label == "BG 2" and "background: BG 2" in
       c.lbl_counts.text(), c.lbl_counts.text())
    ok("C3 ... and the normal pages go on from there (Track N cells)",
       c.flow.btn_next.isEnabled() and "Track" in c.flow.btn_next.text(),
       c.flow.btn_next.text())
    from peterpiper.gui.quickpick import QuickPick
    d3 = QuickPick(c)
    ok("C6 with cells drawn already the channel question is not asked", d3.channel_done)
    d3.reject()
    pump(0.2)
    close(c)
    part_c_more()


def disc(cy, cx, r):
    """A round ROI (for the picture checks)."""
    from peterpiper.segment import Roi
    y0, x0, y1, x1 = int(cy - r), int(cx - r), int(cy + r) + 1, int(cx + r) + 1
    yy, xx = np.mgrid[y0:y1, x0:x1]
    return Roi((y0, x0, y1, x1), (yy - cy) ** 2 + (xx - cx) ** 2 < r ** 2, "nucleus")


def part_c_more():
    from peterpiper.gui import quickpick as QP
    from peterpiper.gui.quickpick import QuickPick
    # ---- C6 the channel question = the rule row's own dropdown
    w = make_window("quick_red")
    before_key, before_rules = w._rules_key(), list(w.settings.track_rules)
    d = QuickPick(w)
    d.show()
    t0 = time.time()
    while d.busy() and time.time() - t0 < 30:
        pump(0.05)
    ok("C6 nothing is chosen by itself: the question waits, the rules are untouched",
       d.kind == "channel" and w._rules_key() == before_key and len(d.choices) == 2, d.kind)
    QTest.keyClick(d, Qt.Key_2)                    # Red
    pump(0.3)
    hand = make_window("quick_red_rule")
    hand._rows[0]["a"].setCurrentIndex(1)          # 'Auto-detect Nucleus using [Red]'
    pump(0.2)
    ok("C6 one click on 'Red' = choosing Red in the rule row (same rule, same Settings)",
       d.kind == "background" and w._rules_key() == hand._rules_key() != before_key
       and w.settings.track_rules == hand.settings.track_rules
       and w.settings.track_rules[0]["a"] == "Red"
       and w.rules["nucleus"].text(["Green", "Red"]) == "Track nucleus using Red ONLY",
       w.settings.track_rules)
    close(hand)
    d.back()
    pump(0.3)
    ok("C6 Back from the next question: asked again, the rules as they were",
       d.kind == "channel" and w._rules_key() == before_key
       and w.settings.track_rules == before_rules and w._rows[0]["a"].currentIndex() == 0)
    d.reject()
    pump(0.2)
    log = []
    d = run_quick(w, plan_red, log, mouse=False)
    wait(w)
    ok("C6 the later pictures are the Red ones; the end card says so",
       d.kind == "end" and d.hint() == "Followed on the Red picture."
       and all("on the Red picture" in e["hint"] for e in log if e["kind"] in ("outline", "keep"))
       and all(set(e["shown"]) == {"Red"} for e in log if e["kind"] in ("outline", "keep")),
       sorted({e["hint"] for e in log}))
    ok("C6 the thin line never goes backwards here either",
       all(b >= a for a, b in zip(d.bars, d.bars[1:])))
    b = make_window("quick_red_hand")
    by_hand(b, log)
    why = same_analysis(w, b)
    ok("C6 ... and the same choices through the normal pages (Red chosen in the rule row): "
       "identical ROIs, cells and every measured number", why == [] and
       dataclasses.asdict(w.settings) == dataclasses.asdict(b.settings), why)
    d.reject()
    close(b)

    # ---- C7 every picture has its own brightness range (pixel statistics)
    rng = np.random.default_rng(5)
    plane = 200.0 + rng.normal(0, 8, (400, 400))
    yy, xx = np.mgrid[0:400, 0:400]
    spots = [(80, 80, 30000.0), (80, 300, 6000.0), (200, 200, 6000.0), (320, 80, 6000.0),
             (320, 320, 48.0)]                     # the last one: a few times the noise
    for cy, cx, amp in spots:                      # (brightest in the middle, as a cell is)
        r2 = ((yy - cy) ** 2 + (xx - cx) ** 2) / 12.0 ** 2
        plane[r2 < 1] += (amp * (1.0 - 0.6 * r2))[r2 < 1]
    plane = np.clip(np.round(plane), 0, 65535).astype(np.uint16)
    bright, dim = disc(80, 80, 12), disc(320, 320, 12)
    d = QuickPick(w)
    d._timer.stop()
    d._closing = True                              # (no question: only its picture maker)

    def box_of(roi):
        cy, cx = roi.centroid
        return QP.square(cy, cx, 36, 400, 400)

    def stats(pic, roi):
        """(mean grey inside the cell, mean grey around it, share of pure white inside)."""
        y0, x0, _y1, _x1 = pic.box
        m = np.zeros(pic.px.shape, bool)
        by0, bx0, by1, bx1 = roi.bbox
        m[by0 - y0:by1 - y0, bx0 - x0:bx1 - x0] = roi.mask
        return float(pic.px[m].mean()), float(pic.px[~m].mean()), float((pic.px[m] == 255).mean())

    def old_way(roi):
        """The same crop with ONE range for the whole image (as before 4.4's fix)."""
        lo, hi = (float(v) for v in np.percentile(plane[::4, ::4], [1.0, 99.7]))
        y0, x0, y1, x1 = box_of(roi)
        px = np.clip((plane[y0:y1, x0:x1].astype(float) - lo) * 255.0 / (hi - lo), 0, 255)
        m = np.zeros(px.shape, bool)
        by0, bx0, by1, bx1 = roi.bbox
        m[by0 - y0:by1 - y0, bx0 - x0:bx1 - x0] = roi.mask
        return float(px[m].mean()), float(px[~m].mean()), float((px[m] >= 255).mean())
    p_dim = d._crop_pic(300, plane, box_of(dim), [dim], subject=dim)
    p_bright = d._crop_pic(300, plane, box_of(bright), [bright], subject=bright)
    empty = d._crop_pic(300, plane, (240, 180, 300, 240), [])
    din, dout, _ = stats(p_dim, dim)
    bin_, bout, bwhite = stats(p_bright, bright)
    o_din, o_dout, _ = old_way(dim)
    _o1, _o2, o_white = old_way(bright)
    ok("C7 a dim cell (a few times the noise) shows: clearly lighter than its surroundings in its "
       "picture (one range for the whole image: no difference to see)",
       din - dout >= 40 and o_din - o_dout < 3, (round(din), round(dout), round(o_din, 1),
                                                 round(o_dout, 1)))
    ok("C7 a very bright cell is not burnt out in its picture (one range for the whole "
       "image: all white)", bwhite < 0.05 and bin_ > 120 and bout < 80 and o_white > 0.9,
       (round(bwhite, 3), round(bin_), round(bout), round(o_white, 3)))
    ok("C7 an empty picture stays dark (the range never ends under 12 x the noise)",
       float(empty.px.mean()) < 90 and empty.lohi[1] - empty.lohi[0] >= 12 * 7,
       (round(float(empty.px.mean())), empty.lohi))
    ok("C7 each picture has its own range", len({p_dim.lohi, p_bright.lohi}) == 2)
    d.reject()
    pump(0.2)
    close(w)

    # ---- C8 a cell that leaves the picture
    e_w = make_window("quick_edge", edge=True)
    log = []
    d = run_quick(e_w, plan_main, log, mouse=False)
    wait(e_w)
    cells = e_w.cells
    leaver = next((k for k, c in enumerate(cells) if "nucleus" in c
                   and c["nucleus"].centroid[1] > 240), None)
    asked = [e for e in log if e["kind"] == "follow" and e["cell"] == leaver]
    ok("C8 the cell that walks out of the image is asked about, and said to leave the picture",
       leaver is not None and len(asked) == 1 and asked[0]["edge"]
       and asked[0]["q"] == "Keep this cell?"
       and asked[0]["hint"] == "This cell leaves the picture.",
       [(e["cell"], e["q"], e["hint"]) for e in log if e["kind"] == "follow"])
    ok("C8 ... two choices only (no 'Try to fix it'); the picture reaches beyond the image, "
       "so its edge shows", bool(asked) and asked[0]["labels"] == ["Keep it", "Leave it out"]
       and all(asked[0]["outside"]) and asked[0]["fits"] == "",
       asked[0]["labels"] if asked else "")
    ok("C8 the other flagged cells keep 'Did it follow the cell?' with its three answers",
       any(e["kind"] == "follow" and not e["edge"] and e["n"] == 3 for e in log)
       and all(e["fits"] == "" for e in log))
    if asked:
        b = make_window("quick_edge_hand", edge=True)
        by_hand(b, log)
        why = same_analysis(e_w, b)
        ok("C8 its answer arrives as the page's own tick (same cells and numbers by hand)",
           why == [], why)
        close(b)
    d.reject()
    pump(0.2)
    close(e_w)


# ==========================================================================
#  B) the window: Teach, Do it like ...
# ==========================================================================
def part_b():
    from peterpiper.gui.teachdlg import ManageDialog, TeachDialog
    w = STATE.get("w")
    if w is None:
        w = make_window("teach_a")
        run_quick(w, plan_main, [], mouse=False).press(1)
        wait(w)
    fresh = make_window("teach_fresh")
    ok("B1 the Teach buttons are off until the cells are tracked",
       not fresh.btn_teach.isEnabled() and not fresh.btn_teach2.isEnabled()
       and w.btn_teach.isEnabled() and w.btn_teach2.isEnabled())
    w._show_page(2)
    pump(0.3)
    on_track = w.btn_teach.isVisible() and not w.btn_teach2.isVisible()
    track_txt = w.btn_teach.text()
    w._show_page(3)
    pump(0.3)
    ok("B1 one on Track & check, one on Graphs & export, the whole label shown",
       on_track and w.btn_teach2.isVisible() and track_txt ==
       "Teach PeterPiper this kind of movie" and w.btn_teach2.text() in
       ("Teach PeterPiper this kind of movie", "Teach this kind of movie"),
       (track_txt, w.btn_teach2.text(), w.btn_teach2.width()))
    ok("B1 the side panel has no scroll bar with it (1366 x 728)",
       not w._side_scroll.verticalScrollBar().isVisible()
       and not w._side_scroll.horizontalScrollBar().isVisible())
    # a tracking setting of this movie, so the kind is not the defaults
    w.settings.max_move_um = 4.0
    w.q_base.setValue(2)
    dlg = TeachDialog(w)
    dlg.show()
    pump(0.2)
    lines = dlg.lines()
    ok("B1 the Teach window: the name from the channel names, at most 5 short lines",
       dlg.name() == "Green" and 1 <= len(lines) <= 5 and lines[0] == "Follows Green nuclei."
       and "tighter" in lines[2] and "one of the proposed squares" in lines[2]
       and dlg.btn_save.isEnabled() and dlg.btn_save.text() == "Save", lines)
    ok("B1 every control of it has a hover tip", all(x.toolTip() for x in (
        dlg.cmb_name, dlg.cmb_det, dlg.lbl_sum, dlg.btn_save, dlg.btn_cancel)))
    dlg.reject()

    def answer(self):                              # the button's own way: name it, Save
        self.cmb_name.setEditText("Green + Red")
        self.btn_save.click()
        STATE["teach_dlg"] = self
        return self.result()
    real_exec, TeachDialog.exec = TeachDialog.exec, answer
    w.btn_teach2.click()
    TeachDialog.exec = real_exec
    pump(0.2)
    dlg = STATE["teach_dlg"]
    kind = TE.find("Green + Red")
    ok("B1 the button, Save: the kind is in the profile, with this movie's settings, outline "
       "and background way", dlg.saved is not None and kind is not None
       and kind.blob["analysis"] == dataclasses.asdict(w.settings)
       and kind.outline_steps == -2 and kind.part["background"] == "proposed"
       and kind.part["cells"] == {"found": len(w._live("nucleus")),
                                  "left_out": len(w.excl["nucleus"])}
       and len(w.excl["nucleus"]) == 2 and kind.part["needs"] == ["Green"]
       and kind.blob["analysis"]["baseline_timepoint"] == 2
       and "Do it like" in w.lbl_status.text(), w.lbl_status.text())
    dlg2 = TeachDialog(w)
    dlg2.cmb_name.setCurrentIndex(dlg2.cmb_name.findText("Green + Red"))
    pump(0.1)
    ok("B1 the dropdown lists what was taught; choosing one says it will be replaced",
       dlg2.cmb_name.findText("Green + Red") >= 0 and dlg2.btn_save.text() == "Replace"
       and "replaces" in dlg2.lbl_note.text(), dlg2.lbl_note.text())
    dlg2.reject()
    equiv = PR.save(OUT / "equiv_window.json", "equiv", analysis=w.settings)
    # a kind for other channels
    so = Settings()
    so.track_rules = [{"comp": "nucleus", "a": "Blue", "mode": "only", "b": ""}]
    TE.save("Blue only", so, ["Blue", "Far"])

    # B2 nothing by itself
    ok("B2 a fitting movie opened afterwards: the standard settings, nothing applied",
       dataclasses.asdict(fresh.settings) == dataclasses.asdict(
           Settings(baseline_timepoint=1, track_rules=fresh.settings.track_rules,
                    follow_rows=fresh.settings.follow_rows))
       and fresh.settings.max_move_um == 3.0 and fresh._taught is None
       and fresh.btn_like.text() == "Do it like ..." and not fresh.like_line.isVisible())
    # B3 the dropdown
    fresh._show_page(1)
    fresh._fill_like_menu()
    acts = [a for a in fresh.like_menu.actions() if not a.isSeparator()]
    ok("B3 'Do it like ...': the fitting kind first, the other greyed with the reason",
       [a.text() for a in acts] == ["Green + Red", "Blue only", "Rename or delete ..."]
       and acts[0].isEnabled() and not acts[1].isEnabled() and "Blue" in acts[1].toolTip()
       and "Follows Green nuclei" in acts[0].toolTip(), [(a.text(), a.toolTip()) for a in acts])
    ok("B3 the row sits on the Draw page, both buttons with a hover tip, nothing cut off",
       fresh.btn_like.isVisible() and fresh.btn_quick.isVisible()
       and fresh.btn_like.toolTip() and fresh.btn_quick.toolTip()
       and fresh.btn_quick.fontMetrics().horizontalAdvance(fresh.btn_quick.text())
       < fresh.btn_quick.width() and not fresh._side_scroll.verticalScrollBar().isVisible(),
       (fresh.btn_like.width(), fresh.btn_quick.width()))
    before = fresh.settings
    before_d = dataclasses.asdict(before)
    acts[0].trigger()
    pump(0.3)
    picked = dataclasses.asdict(fresh.settings)
    other = make_window("teach_hand")
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(equiv), ""))
    other._load_analysis_settings()
    pump(0.3)
    ok("B3 picking it = 'Load analysis settings...' with the equivalent file (same Settings)",
       picked == dataclasses.asdict(other.settings) and picked != before_d
       and fresh.settings.max_move_um == 4.0 and fresh.q_base.value() == 2
       and fresh.sp_move.value() == 4.0)
    ok("B3 one line says what was set; the button shows the kind; Undo is offered",
       fresh.like_line.isVisible() and fresh.lbl_like.text().startswith(
           "Set like 'Green + Red': follows Green nuclei") and fresh.btn_like.text()
       == "Like: Green + Red" and fresh._taught["outline_steps"] == -2
       and fresh.btn_like_undo.isVisible()
       and "In the quick mode: outline a little tighter." in fresh.lbl_like.text(),
       fresh.lbl_like.text())
    fresh.grab().save(str(SHOTS / "v44_like_picked_midnight.png"))
    fresh.btn_like_undo.click()
    pump(0.3)
    ok("B3 Undo: the settings and rules from before are back",
       dataclasses.asdict(fresh.settings) == before_d and fresh.settings is before
       and fresh._taught is None and not fresh.like_line.isVisible()
       and fresh.btn_like.text() == "Do it like ..." and fresh.sp_move.value() == 3.0
       and fresh.q_base.value() == 1)
    close(other)
    # a movie with other channel names: offered but greyed
    odd = make_window("teach_odd", channels=("Blue", "Far"))
    odd._fill_like_menu()
    acts = [a for a in odd.like_menu.actions() if not a.isSeparator()]
    ok("B3 a movie with other channel names: its own kind first, 'Green + Red' greyed "
       "(it needs the channel Green)", [a.text() for a in acts][:2] == ["Blue only",
                                                                        "Green + Red"]
       and acts[0].isEnabled() and not acts[1].isEnabled()
       and acts[1].toolTip() == "Needs the channel Green - this movie has Blue and Far.",
       acts[1].toolTip())
    close(odd)
    # rename / delete from the window
    md = ManageDialog(fresh)
    md.cmb.setCurrentIndex(md.cmb.findText("Blue only"))
    from PySide6.QtWidgets import QInputDialog
    QInputDialog.getText = staticmethod(lambda *a, **k: ("Blue nuclei", True))
    md.btn_rename.click()
    pump(0.1)
    renamed = [k.name for k in TE.listing()]
    md.cmb.setCurrentIndex(md.cmb.findText("Blue nuclei"))
    md.btn_delete.click()
    pump(0.1)
    ok("B3 'Rename or delete ...': rename, then delete", sorted(renamed) ==
       ["Blue nuclei", "Green + Red"] and [k.name for k in TE.listing()] == ["Green + Red"],
       renamed)
    md.accept()
    # a damaged file never breaks the menu
    (TE.folder() / "zz broken.json").write_text("not json at all", encoding="utf-8")
    fresh._fill_like_menu()
    ok("B3 a damaged file in the folder: the menu still lists the good ones",
       [a.text() for a in fresh.like_menu.actions() if not a.isSeparator()][:1]
       == ["Green + Red"])
    (TE.folder() / "zz broken.json").unlink()
    # B4 the batch window
    from peterpiper.gui.batchdlg import BatchDialog
    bd = BatchDialog(fresh.settings, fresh)
    items = [bd.cmb.itemText(i) for i in range(bd.cmb.count())]
    i = next((i for i, t_ in enumerate(items) if t_.startswith("Do it like: Green + Red")), -1)
    bd.cmb.setCurrentIndex(i)
    s_b, name_b = bd.settings() if i >= 0 else (None, "")
    ok("B4 the batch window offers the taught kind; its settings = the kind's",
       i >= 0 and name_b == "Green + Red" and dataclasses.asdict(s_b) == dataclasses.asdict(
           PR.analysis_settings(PR.read(equiv), fresh.settings)), items)
    bd.close()

    # C5 the next movie of this kind: 'Do it like', then the quick mode
    log = STATE.get("log")
    if log is not None:
        nxt = make_window("quick_next")
        nxt._fill_like_menu()
        nxt.like_menu.actions()[0].trigger()
        pump(0.3)
        log3 = []
        d3 = run_quick(nxt, plan_main, log3, mouse=False)
        wait(nxt)
        d3.press(2)                                # Teach PeterPiper this kind of movie
        pump(0.2)
        kinds3 = [e["kind"] for e in log3]
        ok("C5 after 'Do it like': no channel and no outline question (taught), fewer "
           "clicks, the end card", d3.kind == "end" and "outline" not in kinds3
           and "channel" not in kinds3 and len(log3) == len(log) - 2
           and nxt._outline_steps == -2, kinds3)
        ok("C5 the end card's 'Teach ...' asks for the Teach window", d3.want_teach
           and not d3.isVisible())
        why = same_analysis(nxt, w)                # (the first movie was tracked with 3 um)
        ok("C5 the taught kind + the same answers give the first movie's ROIs and cells",
           [x for x in why if "tracked" not in x and "." not in x] == [], why)
        hand = make_window("quick_next_hand")
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(equiv), ""))
        hand._load_analysis_settings()
        pump(0.3)
        log4 = list(log3)
        log4.insert(1, dict(kind="outline", label="Tighter"))
        by_hand(hand, log4)
        why = same_analysis(nxt, hand)
        ok("C5 ... and every number of the settings file loaded by hand + the same choices on "
           "the normal pages", why == [] and nxt.settings.max_move_um == 4.0
           == hand.settings.max_move_um, why)
        close(hand)
        close(nxt)
    close(fresh)


# ==========================================================================
#  D) screenshots, both themes
# ==========================================================================
def part_d():
    from peterpiper.gui.teachdlg import TeachDialog
    made = []
    for theme in ("midnight", "daylight"):
        TH.apply(APP, theme, max(10.0, W.base_font_pt() + 1.0))
        w = make_window(f"shots_{theme}")
        shots = {}
        if not TE.find("Green + Red"):
            s = Settings(baseline_timepoint=1)
            s.track_rules = [{"comp": "nucleus", "a": "Green", "mode": "only", "b": ""}]
            TE.save("Green + Red", s, ["Green", "Red"], outline_steps=None)
        pump(0.3)
        w._fill_like_menu()
        w.like_menu.popup(w.btn_like.mapToGlobal(QPoint(0, w.btn_like.height())))
        pump(0.3)
        p = SHOTS / f"v44_like_row_{theme}.png"
        w.grab().save(str(p))
        made.append(p)
        p = SHOTS / f"v44_like_menu_{theme}.png"
        w.like_menu.grab().save(str(p))
        made.append(p)
        w.like_menu.hide()
        d = run_quick(w, plan_main, [], shots, mouse=False)
        wait(w)
        for kind in ("channel", "background", "outline", "keep", "follow", "fix", "end",
                     "busy"):
            if kind in shots:
                p = SHOTS / f"v44_quick_{kind}_{theme}.png"
                shots[kind].save(str(p))
                made.append(p)
        d.reject()
        pump(0.2)
        w._show_page(2)
        pump(0.4)
        p = SHOTS / f"v44_teach_button_track_{theme}.png"
        w.grab().save(str(p))
        made.append(p)
        w._show_page(3)
        pump(0.4)
        p = SHOTS / f"v44_teach_button_graphs_{theme}.png"
        w.grab().save(str(p))
        made.append(p)
        td = TeachDialog(w)
        td.show()
        pump(0.3)
        p = SHOTS / f"v44_teach_dialog_{theme}.png"
        td.grab().save(str(p))
        made.append(p)
        td.reject()
        ok(f"D the pictures of the {theme} theme were written",
           all(x.exists() and x.stat().st_size > 1000 for x in made),
           [x.name for x in made if theme in x.name])
        close(w)
    TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))


def main():
    if "A" in PARTS:
        part_a()
    if "C" in PARTS:
        part_c()
    if "B" in PARTS:
        part_b()
    if "D" in PARTS:
        part_d()
    for w in list(APP.topLevelWidgets()):
        try:
            if hasattr(w, "_dirty"):
                w._dirty = False
            w.close()
        except Exception:                                              # noqa: BLE001
            pass
    pump(0.5)
    n = sum(1 for _n, c in RESULTS if c)
    print(f"\n{n} / {len(RESULTS)} checks passed")
    for name, c in RESULTS:
        if not c:
            print("FAILED:", name)
    return 0 if n == len(RESULTS) else 1


if __name__ == "__main__":
    code = main()
    try:                                           # background jobs end; no worker is left
        from peterpiper import tasks as TK
        from peterpiper.app import stop_workers
        TK.center().wait_all(30)
        stop_workers()
    except Exception:                                                  # noqa: BLE001
        pass
    sys.stdout.flush()
    sys.exit(code)
