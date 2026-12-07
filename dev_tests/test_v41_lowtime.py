"""
Developer test (not shipped): PeterPiper 4.1 - (A) cells low compared with the
background are FLAGGED, never left out; (B) every time is timepoint x YOUR interval.

    MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v41_lowtime.py

A) a synthetic movie (2 channels, background 200 counts) with four cells whose GFP
   is 0.8x, 1.2x, 3x and 10x the background at the baseline (Cy5 5x in all):
   - the multiples (cell mean / background mean at the baseline) are right, the
     flag (below 1.5x) marks cells 1 and 2 in GFP only; another level / 0 = off;
   - NO value is NaN: F/F0, ratio, R/R0 (measure, the export's panels, the graph
     builder, Compare's lines and group average, the trace panel) - also with the
     old ratio_min_snr set; IF-rule / your ticks are the only exclusions;
   - Excel: no F/F0 or ratio formula leaves anything out; the Include sheet has
     each cell's 'x background' per channel (live formulas on the Raw sheets) and
     a 'Low vs background' column; LowBgX = 1.5 on the Settings sheet;
   - CSV: every included cell's values in the quantity tables, 'Cells vs
     background.csv' with the multiples and 'low: GFP' for cells 1 and 2;
   - Prism (.pzfx): no empty value in the F/F0 tables, 'x background' tables, the
     flagged cells in the notes; the methods text says 'flagged, not removed';
   - the trace panel's cell list: an 'x bg' column ('GFP 0.8x low', both channels of
     a ratio), the low ones in the theme's warning colour + bold, a hover with the
     exact numbers at the baseline and the shown timepoint; the header '2 cells low
     vs background (flagged, still measured)'; the level changed live; screenshots
     dark + light;
   - an older settings file with ratio_min_snr (and no low_bg_multiple) loads.
B) a source whose time stamps are uneven (timepoint 10 -> 11 took 41 s, not 30 s):
   - the time axis of the trace panel, the export (CSV, Prism X column), the Excel
     Time_min formula, the graph builder and Compare are exactly (i - baseline) x
     30 s; the total duration (start window, Methods, parameter table) is (T - 1)
     x 30 s; kinetics (time to max, t1/2) on that axis;
   - the start window's note: the exact calm text, a hover, it follows the
     interval you type, a small gap needs no check (a 1 h gap still does);
     screenshot;
   - the Methods text: 'Time was taken as timepoint x the stated interval (30 s);
     the recorded time stamps were not used'.
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v41_lowtime"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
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

from PySide6.QtCore import Qt                                       # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox            # noqa: E402

APP = QApplication(sys.argv)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))

from peterpiper import compare as C                                 # noqa: E402
from peterpiper import graphbuilder as G                            # noqa: E402
from peterpiper import kinetics as K                                # noqa: E402
from peterpiper import measure as MS                                # noqa: E402
from peterpiper import provenance as PV                             # noqa: E402
from peterpiper.config import (Experiment, Settings, _settings_file, load_settings,  # noqa: E402
                               uneven_gaps)
from peterpiper.measure import Measurements                         # noqa: E402
from peterpiper.nd2io import ImageSource                            # noqa: E402
from peterpiper.gui import theme as TH                              # noqa: E402

N = [0]
FAILS = []


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
    else:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ("" if isinstance(extra, str) and extra == "" else f"  [{extra}]"),
          flush=True)


def pump(sec=0.3):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.01)


# ======================================================================= A
CH = ["GFP", "Cy5"]
GFP_X = (0.8, 1.2, 3.0, 10.0)          # the four cells' GFP at the baseline, x background
BG = 200.0
TA, HA, WA, R = 6, 96, 128, 8
CENT = [(24, 24), (24, 64), (70, 24), (70, 64)]


def movie_a() -> np.ndarray:
    """(T, C, H, W): four discs, GFP at 0.8 / 1.2 / 3 / 10 x background at the
    baseline (timepoint 1), its background-subtracted part x 1.5 from timepoint 4;
    Cy5 5x everywhere; an empty area on the right for the background."""
    rng = np.random.default_rng(41)
    yy, xx = np.mgrid[0:HA, 0:WA]
    out = np.zeros((TA, 2, HA, WA))
    for t in range(TA):
        st = np.full((2, HA, WA), BG)
        for n, (cy, cx) in enumerate(CENT):
            inside = (yy - cy) ** 2 + (xx - cx) ** 2 < R ** 2
            above = (GFP_X[n] - 1.0) * BG * (1.5 if t >= 3 else 1.0)
            st[0][inside] = BG + above
            st[1][inside] = 5 * BG
        out[t] = st + rng.normal(0, 2.0, st.shape)
    return out


def measure_movie(frames) -> Measurements:
    """Measurements of the four discs and the background area (x >= 96)."""
    T_, C_, H_, W_ = frames.shape
    yy, xx = np.mgrid[0:H_, 0:W_]
    masks = [(yy - cy) ** 2 + (xx - cx) ** 2 < R ** 2 for cy, cx in CENT]
    bgm = xx >= 96
    mean = np.zeros((T_, C_, 4))
    tot = np.zeros((T_, C_, 4))
    for t in range(T_):
        for c in range(C_):
            for n, m in enumerate(masks):
                tot[t, c, n] = frames[t, c][m].sum()
                mean[t, c, n] = frames[t, c][m].mean()
    area = np.tile(np.array([m.sum() for m in masks], float), (T_, 1))
    bgv = frames[:, :, bgm]
    return Measurements(mean=mean, background=bgv.mean(axis=2), area_px=area,
                        n_saturated=np.zeros((T_, C_, 4), int), quality=np.ones((T_, 4)),
                        channels=list(CH), background_sd=bgv.std(axis=2),
                        sum=tot, background_sum=bgv.sum(axis=2),
                        background_npx=np.full(T_, int(bgm.sum())))


def exp_a() -> Experiment:
    e = Experiment(nd2_path=str(OUT / "lowcells.nd2"), out_dir=str(OUT / "results_a"),
                   channels=list(CH), n_timepoints=TA, width=WA, height=HA, um_per_px=0.5,
                   seconds_per_frame=30.0)
    e.export_tiffs = False
    Path(e.out_dir).mkdir(parents=True, exist_ok=True)
    return e


def all_finite(a) -> bool:
    a = np.asarray(a, float)
    return bool(a.size and np.isfinite(a).all())


def part_a():
    print("\n--- A) low vs background: flagged, never left out")
    M = measure_movie(movie_a())
    mult = M.bg_multiple(0)
    ok("A the multiples at the baseline = cell mean / background mean (0.8, 1.2, 3, 10; Cy5 5)",
       np.allclose(mult[0], GFP_X, atol=0.02) and np.allclose(mult[1], 5.0, atol=0.02),
       np.round(mult, 3).tolist())
    from peterpiper.bgmultiple import multiples
    ok("A ... the same number as the image badges (bgmultiple.multiples)",
       np.allclose(multiples(M.mean[0].T, M.background[0]).T, mult, equal_nan=True))
    ok("A default flag level 1.5 (Settings and measure)",
       Settings().low_bg_multiple == 1.5 and MS.low_bg() == 1.5)
    low = M.low_vs_bg([0], 0)
    ok("A flagged in GFP: cells 1 (0.8x) and 2 (1.2x), not 3 (3x) or 4 (10x)",
       low.tolist() == [True, True, False, False], low.tolist())
    ok("A Cy5 (5x) flags none; GFP or Cy5 = the GFP flags",
       not M.low_vs_bg([1], 0).any() and M.low_vs_bg([0, 1], 0).tolist() == low.tolist())
    ok("A another level (3.5x) flags cell 3 too; 0 = no flag",
       M.low_vs_bg([0], 0, 3.5).tolist() == [True, True, True, False]
       and not M.low_vs_bg([0], 0, 0).any())
    rows = MS.bg_flags(M, [0, 1, 2, 3], 0)
    ok("A bg_flags: per cell its multiples and the low channels",
       [r["low"] for r in rows] == [["GFP"], ["GFP"], [], []]
       and abs(rows[3]["mult"][0] - 10.0) < 0.05, [r["low"] for r in rows])

    # --------------------------------------------------- nothing is NaN anywhere
    MS.set_min_snr(5.0)                       # the old ratio check at its old default
    ok("A F/F0, ratio, R/R0 of every cell: no NaN (old ratio_min_snr = 5 set too)",
       all_finite(M.ff0(0, 0)) and all_finite(M.ff0(0, 0, 50)) and
       all_finite(M.ratio_checked(0, 1, 0, 50)) and all_finite(M.rr0(0, 1, 0, 50))
       and all_finite(M.rr0(1, 0, 0)))
    ok("A ... the dimmest cell (below the background) keeps its numbers: F/F0 = 1.5 later",
       abs(float(M.ff0(0, 0)[5, 0]) - 1.5) < 0.1, float(M.ff0(0, 0)[5, 0]))
    from peterpiper.plots import _panels
    s = Settings(baseline_timepoint=1, write_ratio_sheets=True, ratio_min_snr=50.0)
    pan = _panels(M, s)
    ok(f"A the export's {len(pan)} quantities (Intensity, F/F0, ratio, R/R0): no NaN",
       all(all_finite(p[1]) for p in pan), [p[0] for p in pan if not all_finite(p[1])])
    run = G.RunData(name="lowcells", meas={"nucleus": M},
                    included={"nucleus": np.ones(4, bool)}, live={"nucleus": np.ones(4, bool)},
                    baseline=1, seconds_per_frame=30.0, um_per_px=0.5, key="k:a")
    Q = G.Quantity
    gb = [G.values(run, Q("nucleus", "GFP", m)) for m in ("ff0", "mean", "raw")] + \
         [G.values(run, Q("nucleus", "GFP/Cy5", m)) for m in ("ratio", "rr0")]
    ok("A graph builder: F/F0, ratio, R/R0 of every cell - no NaN", all(all_finite(v) for v in gb))
    crun = C.Run(path=str(OUT / "a.npz"), label="lowcells", nd2="lowcells.nd2", baseline=1,
                 seconds_per_frame=30.0, n_timepoints=TA, channels=list(CH),
                 meas={"nucleus": M}, included={"nucleus": [0, 1, 2, 3]}, um_per_px=0.5)
    sers = [C.series(crun, "nucleus", q) for q in ("F/F0 GFP", "R/R0 GFP/Cy5", "Ratio GFP/Cy5",
                                                   "ΔF/F0 GFP", "ΔR/R0 GFP/Cy5")]
    ok("A Compare: every line has all 4 cells, no NaN",
       all(s_.n == 4 and all_finite(s_.y) for s_ in sers))
    gl = C.group_line("dishes", [sers[0], C.series(crun, "nucleus", "F/F0 GFP")])
    ok("A Compare: the dish average has no gap", all_finite(gl.y) and all_finite(gl.dish_mean))
    MS.set_min_snr(5.0)

    # ---------------------------------------------------------------- Excel
    from peterpiper.excel import write_workbook
    import openpyxl
    e = exp_a()
    s = Settings(baseline_timepoint=1, write_ratio_sheets=True)
    path = write_workbook(str(OUT / "a.xlsx"), e, s, M, [0, 1, 2, 3], [],
                          include={0: 1, 1: 1, 2: 1, 3: 0}, why={3: "excluded by you"})
    wb = openpyxl.load_workbook(path)
    der = [str(c.value) for n in wb.sheetnames if n.startswith(("dFF_", "R_", "dRR_"))
           for row in wb[n].iter_rows(min_row=2, max_row=TA + 1, min_col=3, max_col=6)
           for c in row]
    ok("A Excel: no F/F0 / ratio / R/R0 formula can leave a value out (no MinSNR test)",
       der and not any("MinSNR" in f or "Noise_" in f for f in der)
       and all(f.startswith("=IFERROR(") for f in der), der[:2])
    ok("A Excel: LowBgX = 1.5 on the Settings sheet (D4), MinSNR gone",
       "LowBgX" in wb.defined_names and "MinSNR" not in wb.defined_names
       and wb["Settings"]["D4"].value == 1.5 and "Flag cells below" in str(wb["Settings"]["C4"].value))
    inc = wb["Include"]
    heads = [inc.cell(row=1, column=c).value for c in range(1, 7)]
    ok("A Excel Include sheet: x background per channel + 'Low vs background'",
       heads[3:] == ["GFP x background (baseline)", "Cy5 x background (baseline)",
                     "Low vs background (flagged, still measured)"], heads)
    raw = {ch: wb[f"Raw_{ch}"] for ch in CH}
    good = True
    for j in range(4):
        col = "CDEF"[j]
        for c, ch in enumerate(CH):
            f = str(inc.cell(row=j + 2, column=4 + c).value)
            good &= (f"INDEX('Raw_{ch}'!{col}:{col},BaselineRow)" in f
                     and f"INDEX('Raw_{ch}'!$B:$B,BaselineRow)" in f)
            # what the formula gives: Raw cell / Raw background at the baseline row (2)
            v = raw[ch][f"{col}2"].value / raw[ch]["B2"].value
            good &= abs(v - mult[c, j]) < 0.01
        fl = str(inc.cell(row=j + 2, column=6).value)
        good &= ('"GFP "' in fl and '"Cy5 "' in fl and "LowBgX" in fl and '"low: "' in fl)
    ok("A ... the formulas read the Raw sheets at the baseline row; the flag tests "
       "every channel against LowBgX", good)
    note = " ".join(str(inc.cell(row=r, column=1).value or "") for r in range(5, 9))
    ok("A ... the sheet says it is a flag only", "flagged, still measured" in note
       and "only column B includes or excludes" in note, note[:120])

    # ----------------------------------------------------- export: CSV, Prism
    from peterpiper.export import run_export
    seeds = [SimpleNamespace(source="manual", centroid=c) for c in CENT]
    comps = {"nucleus": dict(label="Nucleus", name="nucleus", M=M, cells=[0, 1, 2, 3],
                             include={0: 1, 1: 1, 2: 1, 3: 1}, why={}, qc=None, seeds=seeds,
                             channel=0, rois=[])}
    res = run_export(e.out_dir, e, s, comps, ["nucleus|csv", "nucleus|prism", "*|methods"])
    files = res["files"]
    ff_csv = next(f for f in files if Path(f).name == "F-F0 GFP.csv")
    rows_ = list(csv.reader(open(ff_csv, encoding="utf-8")))
    vals = [r[2:6] for r in rows_[1:]]
    ok("A CSV F/F0 GFP: all 4 cells, every timepoint has a value",
       rows_[0][2:6] == ["Cell_1", "Cell_2", "Cell_3", "Cell_4"]
       and all(v != "" for r in vals for v in r), rows_[0])
    fcsv = next(f for f in files if Path(f).name == "Cells vs background.csv")
    fr = list(csv.reader(open(fcsv, encoding="utf-8")))
    ok("A CSV 'Cells vs background': multiples per channel and 'low: GFP' for cells 1, 2",
       fr[0][:4] == ["Cell", "Included (1/0)", "GFP x background (timepoint 1)",
                     "Cy5 x background (timepoint 1)"]
       and [r[4] for r in fr[1:]] == ["low: GFP", "low: GFP", "", ""]
       and abs(float(fr[4][2]) - 10.0) < 0.05, fr[:3])
    pz = next(f for f in files if f.endswith(".pzfx"))
    xml = Path(pz).read_text(encoding="utf-8")
    tabs = re.findall(r"<Table ID=\"[^\"]+\"[^>]*>\s*<Title>(.*?)</Title>(.*?)</Table>", xml, re.S)
    ffe = [body for title, body in tabs if title in ("F/F0 GFP - each cell",
                                                    "R/R0 GFP/Cy5 - each cell")]
    ok("A Prism: the F/F0 and R/R0 tables of every cell have no empty value",
       len(ffe) >= 1 and all("<d/>" not in b.split("</XColumn>", 1)[1] for b in ffe),
       [t for t, _b in tabs][:6])
    ok("A Prism: 'x background' tables and the flagged cells in the notes",
       any(t == "x background at baseline - GFP" for t, _b in tabs)
       and "Low vs background (2 cells below 1.5x" in xml and "Cell_1 (GFP 0.8x)" in xml,
       [t for t, _b in tabs if "background" in t])
    meth = Path(next(f for f in files if f.endswith("_methods.txt"))).read_text(encoding="utf-8")
    ok("A Methods text: 'below 1.5× background ... were flagged, not removed'",
       "cells below 1.5× background" in meth and "were flagged, not removed" in meth
       and "left out when a channel" not in meth)
    ok("A Methods parameter table: the flag level", any(
        r[1].startswith("Low vs background flag") and r[2] == 1.5
        for r in PV.parameter_table(s, e)))

    # ------------------------------------------------------ the trace panel
    from peterpiper.gui.traces import COL_NOTE, COL_XBG, TracePanel
    for theme in ("midnight", "daylight"):
        TH.apply(APP, theme, 10.0)
        tp = TracePanel(e)
        tp.set_sort("cell")                    # 4.5: by cell number (the start is x bg order)
        tp.resize(560, 700)
        tp.set_data(M, [0, 1, 2, 3], [0, 1, 2], {3: "excluded by you"}, "Nucleus", 0, 0,
                    prefer=["F/F0 - GFP"])
        tp.show()
        pump(0.3)
        hdr = tp.table.horizontalHeaderItem(COL_XBG).text()
        texts = [tp.table.item(r, COL_XBG).text() for r in range(4)]
        if theme == "midnight":
            ok("A trace panel: 'x bg' column between Cell and Note",
               hdr == "x bg" and tp.table.horizontalHeaderItem(COL_NOTE).text() == "Note")
            ok("A ... F/F0 GFP: 'GFP 0.8x low', 'GFP 1.2x low', 'GFP 3.0x', 'GFP 10x'",
               texts == ["GFP 0.8x low", "GFP 1.2x low", "GFP 3.0x", "GFP 10x"], texts)
            ok("A ... every trace drawn, no NaN (the excluded cell too)", all_finite(tp._full))
            head = tp.header.text()
            ok("A ... header: '2 cells low vs background (flagged, still measured)'",
               "2 cells low vs background (flagged, still measured)" in head
               and "3 of 4 included" in head, head)
            ok("A ... the header hover names the cells and says they are still measured",
               "cell 1, 2" in tp.header.toolTip() and "Still measured" in tp.header.toolTip())
            tip = tp.table.item(0, COL_XBG).toolTip()
            m0, b0 = M.mean[0, 0, 0], M.background[0, 0]
            ok("A ... the hover: exact cell mean, background mean and x bg at the baseline",
               f"{m0:,.1f}" in tip and f"{b0:,.1f}" in tip and "0.8x" in tip
               and "still measured" in tip, tip[:200])
            tp.set_time(4)
            pump(0.5)
            tip = tp.table.item(0, COL_XBG).toolTip()
            ok("A ... and at the timepoint shown (follows the slider)",
               "shown (timepoint 5)" in tip and f"{M.mean[4, 0, 0]:,.1f}" in tip)
            it_low, it_ok = tp.table.item(0, COL_XBG), tp.table.item(2, COL_XBG)
            warn = TH.current().warn.lower()
            ok("A ... low = the theme's warning colour + bold, the others the normal text",
               it_low.foreground().color().name().lower() == warn and it_low.font().bold()
               and it_ok.data(Qt.ForegroundRole) is None and not it_ok.font().bold(),
               it_low.foreground().color().name())
            ok("A ... the lowest multiple kept for sorting",
               abs(float(it_low.data(Qt.UserRole + 1)) - 0.8) < 0.02)
            tp.cmb_what.setCurrentText("R/R0 - GFP/Cy5")
            pump(0.2)
            texts = [tp.table.item(r, COL_XBG).text() for r in range(4)]
            ok("A ... a ratio shows both channels ('GFP 0.8x low · Cy5 5.0x')",
               texts[0] == "GFP 0.8x low · Cy5 5.0x" and texts[3] == "GFP 10x · Cy5 5.0x",
               texts)
            ok("A ... R/R0 drawn for every cell", all_finite(tp._full))
            tp.set_low_bg(4.0)
            pump(0.1)
            ok("A ... the level changed live (4x): cell 3 low too, header follows",
               tp.low_cells() == [0, 1, 2] and "3 cells low" in tp.header.text())
            tp.set_low_bg(0.0)
            ok("A ... 0 = no flag: no 'low', no header note",
               tp.low_cells() == [] and "low vs background" not in tp.header.text()
               and "low" not in tp.table.item(0, COL_XBG).text())
            tp.set_low_bg(1.5)
            tp.cmb_what.setCurrentText("F/F0 - GFP")
            tp.set_time(0)
            pump(0.4)
        else:
            ok("A light theme: the same texts, low in the light theme's warning colour",
               texts[0] == "GFP 0.8x low" and tp.table.item(0, COL_XBG).foreground().color()
               .name().lower() == TH.current().warn.lower())
        shot = SHOTS / f"v41_traces_xbg_{'dark' if theme == 'midnight' else 'light'}.png"
        tp.grab().save(str(shot))
        ok(f"A screenshot {shot.name}", shot.exists())
        tp.close()
        tp.deleteLater()
        pump(0.1)

    # ------------------------------------------------- old settings still load
    f = _settings_file()
    f.write_text(json.dumps({"settings": {"ratio_min_snr": 2.0, "baseline_timepoint": 3}}),
                 encoding="utf-8")
    got, _x = load_settings()
    ok("A an older settings file with ratio_min_snr loads (kept, unused); the flag 1.5",
       got.ratio_min_snr == 2.0 and got.low_bg_multiple == 1.5 and got.baseline_timepoint == 3)


# ======================================================================= B
TB, BASE = 16, 9                       # 16 timepoints, baseline timepoint 9 (0-based 8)
SPF = 30.0


def stamps() -> np.ndarray:
    """The file's time stamps: 30 s apart, but timepoint 10 -> 11 took 41 s."""
    t = np.arange(TB, dtype=float) * SPF
    t[10:] += 11.0
    return t


def meas_b() -> Measurements:
    """GFP of 3 cells: flat, then a ramp from timepoint 11 to 14 (+25 % a step), then flat."""
    rng = np.random.default_rng(3)
    lvl = np.array([400.0, 600.0, 800.0])
    f = np.ones(TB)
    f[10:14] = 1 + 0.25 * np.arange(1, 5)
    f[14:] = 2.0
    mean = np.zeros((TB, 2, 3))
    mean[:, 0, :] = 100 + lvl[None, :] * f[:, None]
    mean[:, 1, :] = 100 + 500 + rng.normal(0, 0.1, (TB, 3))
    return Measurements(mean=mean, background=np.full((TB, 2), 100.0),
                        area_px=np.full((TB, 3), 200.0), n_saturated=np.zeros((TB, 2, 3), int),
                        quality=np.ones((TB, 3)), channels=list(CH),
                        background_sd=np.full((TB, 2), 5.0))


def exp_b(spf=SPF) -> Experiment:
    ts = stamps()
    e = Experiment(nd2_path=str(OUT / "late drug.nd2"), out_dir=str(OUT / "results_b"),
                   channels=list(CH), n_timepoints=TB, width=64, height=48, um_per_px=0.5,
                   seconds_per_frame=spf, frame_gaps=uneven_gaps(ts), span_s=float(ts[-1]))
    e.export_tiffs = False
    Path(e.out_dir).mkdir(parents=True, exist_ok=True)
    return e


NOTE = ("The file's own time stamps vary a little (e.g. timepoint 10 → 11: 41 s instead of "
        "30 s). PeterPiper uses YOUR interval of 30 s for every timepoint in every graph and "
        "file.")


class FakeMovie(ImageSource):
    """A movie whose time stamps are uneven (gap: extra seconds at timepoint 10 -> 11)."""

    def __init__(self, path, extra=11.0, T=12):
        self.path = str(path)
        self.channels = list(CH)
        self.n_timepoints, self.height, self.width = T, 48, 64
        self.um_per_px, self.bit_depth, self.objective = 0.5, 16, "Plan Apo 60x"
        self.n_positions, self.position = 1, 0
        self._extra = float(extra)

    def seconds_per_frame(self):
        return SPF

    def frame_times(self):
        t = np.arange(self.n_timepoints, dtype=float) * SPF
        t[10:] += self._extra
        return t

    def frame(self, t):
        return np.zeros((2, self.height, self.width), np.uint16)

    def close(self):
        pass


def part_b():
    print("\n--- B) time = timepoint x YOUR interval (the file's time stamps never used)")
    e = exp_b()
    b0 = BASE - 1
    want = (np.arange(TB) - b0) * SPF / 60.0
    ok("B the stamps really are uneven (one gap 41 s at timepoint 10 -> 11)",
       e.frame_gaps == [(10, 41.0)], e.frame_gaps)
    x, xl = e.time_axis(TB, b0)
    ok("B Experiment.time_axis = (i - baseline) x 30 s exactly", np.array_equal(x, want)
       and xl == "Time from baseline (min)")
    ok("B total duration = (T - 1) x 30 s = 7.5 min (not the stamps' 7.68 min)",
       e.recorded_minutes() == 7.5 and e.total_minutes() == 7.5 and e.total_minutes(20.0) == 5.0)
    ok("B the time label of the analysis window: '+1 min' two timepoints after the baseline",
       e.time_label(b0 + 2, b0) == "+1 min" and e.time_label(b0 + 3, b0) == "+1.5 min")
    M = meas_b()
    s = Settings(baseline_timepoint=BASE, write_ratio_sheets=True)
    # the trace panel
    from peterpiper.gui.traces import TracePanel
    TH.apply(APP, "midnight", 10.0)
    tp = TracePanel(e)
    tp.set_data(M, [0, 1, 2], [0, 1, 2], {}, "Nucleus", b0, 0, prefer=["F/F0 - GFP"])
    ok("B trace panel x axis = (i - baseline) x 30 s", np.array_equal(tp._x, want))
    tp.close()
    # graph builder
    run = G.RunData(name="late drug", meas={"nucleus": M},
                    included={"nucleus": np.ones(3, bool)}, live={"nucleus": np.ones(3, bool)},
                    baseline=BASE, seconds_per_frame=SPF, um_per_px=0.5, key="k:b")
    ok("B graph builder time = (i - baseline) x 30 s", np.array_equal(run.time, want))
    at = G.values(run, G.Quantity("nucleus", "GFP", "ff0", "at", 1.5, unit="min"))
    ok("B graph builder 'at T = 1.5 min' = timepoint 12 (baseline + 3)",
       np.allclose(at, M.ff0(0, b0)[b0 + 3]))
    # Compare + kinetics
    crun = C.Run(path=str(OUT / "b.npz"), label="late drug", nd2="late drug.nd2", baseline=BASE,
                 seconds_per_frame=SPF, n_timepoints=TB, channels=list(CH),
                 meas={"nucleus": M}, included={"nucleus": [0, 1, 2]}, um_per_px=0.5)
    se = C.series(crun, "nucleus", "F/F0 GFP")
    ok("B Compare x = (i - baseline) x 30 s", np.array_equal(se.x, want))
    crun2 = C.Run(path=str(OUT / "b2.npz"), label="other", nd2="other.nd2", baseline=BASE,
                  seconds_per_frame=SPF, n_timepoints=TB, channels=list(CH),
                  meas={"nucleus": M}, included={"nucleus": [0, 1, 2]}, um_per_px=0.5)
    gl = C.group_line("g", [se, C.series(crun2, "nucleus", "F/F0 GFP")])
    ok("B Compare averaging: all 16 times line up, no note", np.array_equal(gl.x, want)
       and gl.note == "")
    kin = K.items_for([se])[0].kin[0]
    ok("B kinetics on that axis: time to max = 2.5 min (timepoint 14), t½ max = 1.5 min "
       "(timepoint 12)", abs(kin.t_max - 2.5) < 1e-9 and abs(kin.t_half - 1.5) < 1e-9,
       (kin.t_max, kin.t_half))
    ok("B kinetics methods say how time was taken", "the recorded time stamps not used" in K.METHODS)
    # the export: CSV, Prism, Excel
    from peterpiper.export import run_export
    import openpyxl
    comps = {"nucleus": dict(label="Nucleus", name="nucleus", M=M, cells=[0, 1, 2],
                             include={0: 1, 1: 1, 2: 1}, why={}, qc=None,
                             seeds=[SimpleNamespace(source="manual", centroid=(1, 1))] * 3,
                             channel=0, rois=[])}
    res = run_export(e.out_dir, e, s, comps,
                     ["nucleus|csv", "nucleus|prism", "nucleus|excel", "*|methods"])
    files = res["files"]
    rows_ = list(csv.reader(open(next(f for f in files if Path(f).name == "F-F0 GFP.csv"),
                                 encoding="utf-8")))
    xs = np.array([float(r[0]) for r in rows_[1:]])
    ok("B CSV time column = (i - baseline) x 30 s", rows_[0][0] == "Time from baseline (min)"
       and np.allclose(xs, want, atol=1e-12), xs[:4])
    xml = Path(next(f for f in files if f.endswith(".pzfx"))).read_text(encoding="utf-8")
    xcol = re.search(r"<XColumn[^>]*>.*?<Subcolumn>(.*?)</Subcolumn>", xml, re.S).group(1)
    px = np.array([float(v) for v in re.findall(r"<d>([^<]*)</d>", xcol)])
    ok("B Prism X column = (i - baseline) x 30 s", np.allclose(px, want, atol=1e-12), px[:4])
    ok("B Prism notes: timepoint x your interval, stamps not used",
       "the file's time stamps are not used" in xml)
    wb = openpyxl.load_workbook(next(f for f in files if f.endswith(".xlsx")))
    ws = wb["dFF_GFP"]
    tcol = next(c.column for c in ws[1] if c.value == "Time_min (0 = baseline)")
    forms = [ws.cell(row=r, column=tcol).value for r in range(2, TB + 2)]
    ok("B Excel Time_min = (timepoint - baseline) x 0.5 min on every row",
       forms == [f"=ROUND(($A{r}-Settings!$B$4)*0.5,4)" for r in range(2, TB + 2)]
       and wb["Settings"]["B4"].value == BASE
       and [ws.cell(row=r, column=1).value for r in range(2, TB + 2)] == list(range(1, TB + 1)),
       forms[:2])
    ok("B Excel: time of the baseline = (B4 - 1) x 30 s", wb["Settings"]["B6"].value ==
       "=(B4-1)*30.0/60")
    meth = Path(next(f for f in files if f.endswith("_methods.txt"))).read_text(encoding="utf-8")
    ok("B Methods: 'Time was taken as timepoint × the stated interval (30 s); the recorded "
       "time stamps were not used'",
       "Time was taken as timepoint × the stated interval (30 s); the recorded time stamps "
       "were not used" in meth and "7.5 min in total" in meth
       and "approximate" not in meth, meth[:400])
    table = {r[1]: r[2] for r in PV.parameter_table(s, e)}
    ok("B parameter table: total 7.5 min from the interval; the stamps 'not used'",
       table.get("Total duration (min)") == 7.5 and
       "10 → 11: 41 s" in str(table.get("Recorded time stamps (not used)")), table.get(
           "Total duration (min)"))
    e2 = exp_b()
    e2.frame_gaps, e2.span_s = [], 0.0
    ok("B the Methods text does not depend on the stamps' total any more",
       "7.5 min in total" in PV.methods_text(s, e2))

    # ------------------------------------------------------------ start window
    from peterpiper import users
    from peterpiper.gui import setup as SU
    ok("B the start window note: the exact calm text", e.stamps_note() == NOTE, e.stamps_note())
    ok("B a small late gap needs no check before analysing; a 1 h gap still does",
       SU.metadata_problems(FakeMovie("x"), e) == [] and
       any("vary" in p for p in SU.metadata_problems(
           FakeMovie("x"), Experiment(n_timepoints=12, seconds_per_frame=30.0, um_per_px=0.5,
                                      frame_gaps=[(1, 3630.0)]))))
    if "Test User" not in users.all_users():
        users.add_user("Test User")
    users.activate("Test User")
    mv = OUT / "movies" / "late drug.nd2"
    mv.parent.mkdir(parents=True, exist_ok=True)
    mv.write_bytes(b"not a real nd2 " * 10)
    SU.open_source = lambda path, position=0: FakeMovie(path)
    d = SU.SetupDialog()
    d.resize(1366, 740)
    d.show()
    pump(0.3)
    d._load(str(mv))
    pump(0.5)
    ok("B start window shows the note, calm (not the warning colour), with a hover",
       d.lbl_gaps.isVisible() and d.lbl_gaps.text() == NOTE
       and d.lbl_gaps.property("role") != "warn" and "drug" in d.lbl_gaps.toolTip(),
       d.lbl_gaps.text())
    ok("B ... the movie line: '5.5 min total' = 11 x 30 s (the stamps say 5.68)",
       "5.5 min total" in d.lbl_info.text(), d.lbl_info.text())
    shot = SHOTS / "v41_start_time_note.png"
    d.grab().save(str(shot))
    ok(f"B screenshot {shot.name}", shot.exists())
    d.sp_int.setValue(20.0)
    pump(0.1)
    ok("B ... typing another interval (20 s): the note and the total follow",
       "YOUR interval of 20 s" in d.lbl_gaps.text() and "instead of 20 s" in d.lbl_gaps.text()
       and "3.67 min total" in d.lbl_info.text(), d.lbl_info.text())
    d.sp_int.setValue(30.0)
    TH.apply(APP, "daylight", 10.0)
    pump(0.3)
    shot = SHOTS / "v41_start_time_note_light.png"
    d.grab().save(str(shot))
    ok(f"B screenshot {shot.name}", shot.exists())
    d.reject()
    pump(0.2)


def main() -> int:
    t0 = time.time()
    for part in (part_a, part_b):
        try:
            part()
        except Exception as exc:                                   # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"{part.__name__} ran without an error", False, repr(exc))
    print(f"\n{N[0]} / {N[0] + len(FAILS)} checks passed ({time.time() - t0:.1f} s)")
    if FAILS:
        print("FAILED:\n  " + "\n  ".join(FAILS))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
