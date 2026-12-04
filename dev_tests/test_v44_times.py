"""
Developer test (not shipped): PeterPiper 4.4 - a movie whose TIME STEP CHANGES
part-way (fast first, then slower) gets the right time for every timepoint, and a
movie with ONE time step gives exactly what it gave before.

    MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v44_times.py

A) ONE time step = number for number as before. The same script (this file with
   --dump) is run twice in a subprocess: once on the code BEFORE this change (the
   commit BASE_COMMIT, unpacked with 'git archive' into _out/ - or the app folder
   named in PP44_BASE_APP) and once on this code. It makes a synthetic one-interval
   movie (one late timepoint in its time stamps) and writes everything that holds
   a time: the Excel workbook (every part of the .xlsx, so every cell and the
   charts), the CSV tables, the Prism .pzfx and .prism files, the PNG graph, the
   drift workbook, the Methods text, the parameter table, Compare (lines, group
   average, tables, kinetics, the saved .csv / .xlsx / .prism, notes), the graph
   builder (values, tables, Prism) and the trace panel's axis. Dates and random
   ids are masked; everything else must be the same text / the same bytes.
   Also: a run saved by this version for such a movie holds no new field.
B) movies with TWO and THREE time steps (made-up time stamps with jitter and one
   late timepoint): the parts are found, one late timepoint is no part, two movies
   of the same protocol get the SAME times; every timepoint's time is right in
   Experiment.times_s / time_axis / the time label, the trace panel, the Excel time
   column (its formulas worked out) and its chart (X at the real times), the CSV,
   the Prism X column, the graph builder ('at 3 min', slope, AUC), Compare and the
   kinetics (a ramp with a known half-time and slope in real time that comes out
   WRONG with one interval); the Methods text and the parameter table state the
   parts; Compare never averages different times silently; a run saved by the real
   window, loaded again and opened in Compare keeps its parts; a run without
   parts (4.3 and older) loads as one interval; the code before this change still
   reads a new run file.
C) the start window: the parts in plain words (no warning), the interval box
   shows the first step and cannot be changed, a queue no longer stops for such a
   movie; a movie with one time step is as before.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v44_times"
SHOTS = REPO / "_out" / "shots"
BASE_COMMIT = "1eb0915"            # the code before the 4.4 time-step change
DUMP = len(sys.argv) > 2 and sys.argv[1] == "--dump"
OLDREAD = len(sys.argv) > 2 and sys.argv[1] == "--oldread"
if not (DUMP or OLDREAD):
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    os.environ["PETERPIPER_HOME"] = str(OUT / "home")
    os.environ["PETERPIPER_RESULTS"] = str(OUT / "PeterPiper results")
    os.environ.setdefault("MPLCONFIGDIR", str(OUT / "home" / "mpl"))
    sys.path.insert(0, str(REPO / "app"))      # --dump / --oldread: PYTHONPATH decides
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass

N = [0]
FAILS = []


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
    else:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name
          + ("" if isinstance(extra, str) and extra == "" else f"  [{extra}]"), flush=True)


CH = ["GFP", "Cy5"]
BG = 100.0


# ==========================================================================
#  made-up movies (numbers only)
# ==========================================================================
def measurements(gfp_fold, cy5_sub, levels=(300.0, 450.0, 600.0), noise=0.0, seed=0):
    """Measurements of len(levels) cells: GFP - background = level x gfp_fold[t],
    Cy5 - background = cy5_sub[t] (the same in every cell)."""
    from peterpiper.measure import Measurements
    rng = np.random.default_rng(seed)
    T, n = len(gfp_fold), len(levels)
    mean = np.zeros((T, 2, n))
    mean[:, 0, :] = BG + np.asarray(levels)[None, :] * np.asarray(gfp_fold, float)[:, None]
    mean[:, 1, :] = BG + np.asarray(cy5_sub, float)[:, None]
    if noise:
        mean += rng.normal(0, noise, mean.shape)
    return Measurements(mean=mean, background=np.full((T, 2), BG),
                        area_px=np.full((T, n), 200.0), n_saturated=np.zeros((T, 2, n), int),
                        quality=np.ones((T, n)), channels=list(CH),
                        background_sd=np.full((T, 2), 5.0))


def run_file(path, M, state_exp, baseline, nd2="made up.nd2"):
    """A real tracked run file (what SAVE writes), small."""
    from peterpiper.roifile import save_roi_file
    from peterpiper.segment import Roi
    n, T = M.n_cells, M.n_timepoints
    mask = np.ones((6, 6), bool)
    anchors = [Roi((10 * k, 10, 10 * k + 6, 16), mask.copy()) for k in range(n)]
    grid = [[Roi((10 * k, 10, 10 * k + 6, 16), mask) for k in range(n)] for _t in range(T)]
    M.roi_mode = "nucleus"
    track = {"rois": {"nucleus": grid}, "meas": {"nucleus": M}, "redrawn": {}}
    state = {"v2": True, "cells": [{"nucleus": True} for _k in range(n)],
             "excl": {"nucleus": []}, "channels": list(CH), "baseline": int(baseline),
             "exp": dict(state_exp), "nd2": nd2, "nd2_path": f"movies/{nd2}",
             "fingerprint": {"quick": f"fp-{Path(path).stem}", "size": 1234}, "kind": "saved",
             "saved": "2026-11-20T10:00:00", "version": "4.3.0", "app": "PeterPiper"}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(save_roi_file(path, anchors, None, (400, 400), 0, state,
                             {"nucleus": anchors}, track))


def export_comps(M):
    n = M.n_cells
    return {"nucleus": dict(label="Nucleus", name="nucleus", M=M, cells=list(range(n)),
                            include={k: 1 for k in range(n)}, why={}, qc=None,
                            seeds=[SimpleNamespace(source="manual", centroid=(1, 1))] * n,
                            channel=0, rois=[])}


# ==========================================================================
#  --dump: everything a ONE-interval movie gives (run on the old and the new code)
# ==========================================================================
DATE = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?Z?")
UUID = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
T1, SPF1, BASE1 = 24, 30.0, 4


APPNAME = re.compile(r"PeterPiperV\d+\.\d+")                 # the program's own name ...
VERSION = re.compile(r"(?<![\d.])\d+\.\d+\.\d+(?![\d.])")    # ... and version (4.3.0 / 4.4.0)


def _mask(text: str, ids: dict) -> str:
    text = DATE.sub("<date>", text)
    # the old code is 4.3.0 and the new is 4.4.0: the name and the version it writes into
    # its files are not what this comparison is about
    text = VERSION.sub("<version>", APPNAME.sub("<program>", text))
    return UUID.sub(lambda m: ids.setdefault(m.group(0).upper(), f"<id{len(ids)}>"), text)


def file_digest(path: Path) -> dict:
    """{part: text} of one written file: text files as text, .xlsx / .prism (zip
    files) part by part, pictures as a hash of their bytes. Dates and ids masked."""
    ids: dict = {}
    raw = path.read_bytes()
    if zipfile.is_zipfile(path) and path.suffix.lower() != ".npz":
        out = {}
        with zipfile.ZipFile(path) as z:
            for i, info in enumerate(z.infolist()):
                data = z.read(info)
                name = _mask(info.filename, ids)
                try:
                    out[f"{i:03d} {name}"] = _mask(data.decode("utf-8"), ids)
                except UnicodeDecodeError:      # binary (ids are written in it as text)
                    out[f"{i:03d} {name}"] = "sha256 " + hashlib.sha256(
                        _mask(data.decode("latin-1"), ids).encode("latin-1")).hexdigest()
        return out
    if path.suffix.lower() in (".png", ".jpg", ".tif", ".pdf", ".svg"):
        return {"bytes": "sha256 " + hashlib.sha256(raw).hexdigest()}
    return {"text": _mask(raw.decode("utf-8", errors="replace"), ids)}


def _nums(a) -> list:
    return [repr(float(v)) for v in np.asarray(a, float).ravel()]


def one_part_movie():
    from peterpiper.config import Experiment, Settings, uneven_gaps
    t = np.arange(T1, dtype=float)
    fold = 1.0 + 0.004 * t + np.where(t > BASE1 - 1, 0.9 * (1 - np.exp(-(t - (BASE1 - 1)) / 4.0)),
                                      0.0)
    M = measurements(fold, 500.0 + 3.0 * t, levels=(300.0, 380.0, 450.0, 520.0, 600.0),
                     noise=1.5, seed=44)
    stamps = t * SPF1
    stamps[9:] += 11.0                         # one timepoint a little late (a drug added)
    e = Experiment(nd2_path="movies/one step.nd2", out_dir="results", channels=list(CH),
                   n_timepoints=T1, width=64, height=48, um_per_px=0.5,
                   seconds_per_frame=SPF1, frame_gaps=uneven_gaps(stamps),
                   span_s=float(stamps[-1]))
    e.export_tiffs = False
    s = Settings(baseline_timepoint=BASE1, write_ratio_sheets=True, drift_from=1, drift_to=4)
    return M, e, s


def dump(root: Path) -> None:
    os.chdir(root)
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv[:1])
    import peterpiper
    from peterpiper import compare as C
    from peterpiper import config as CFG
    from peterpiper import graphbuilder as G
    from peterpiper import kinetics as K
    from peterpiper import provenance as PV
    from peterpiper.export import run_export
    d: dict = {"meta code": str(Path(peterpiper.__file__).resolve().parent),
               "meta has_parts": str(hasattr(CFG, "find_parts"))}
    M, e, s = one_part_movie()
    # ---- the experiment's own times and texts
    for b in (0, BASE1 - 1, T1 - 1):
        x, xl = e.time_axis(T1, b)
        d[f"exp time_axis base {b}"] = json.dumps([xl] + _nums(x))
        d[f"exp time_label base {b}"] = json.dumps([e.time_label(t, b) for t in range(T1)])
    d["exp totals"] = json.dumps([repr(e.total_minutes()), repr(e.total_minutes(20.0)),
                                  repr(e.recorded_minutes()), repr(e.time_minutes(7))])
    d["exp texts"] = json.dumps([e.stamps_note(), e.stamps_note(20.0), e.gaps_text(),
                                 e.step_warning(), e.step_warning(short=True),
                                 repr(e.step_change())])
    d["methods parameter table"] = _mask(json.dumps([[str(v) for v in r]
                                                     for r in PV.parameter_table(s, e)]), {})
    d["methods text"] = _mask(PV.methods_text(s, e, versions={}), {})   # (the version in it)
    d["kinetics methods"] = json.dumps([K.methods(True), K.methods(False), K.METHODS])
    # ---- the export
    res = run_export(e.out_dir, e, s, export_comps(M),
                     ["nucleus|excel", "nucleus|csv", "nucleus|prism", "nucleus|prismgraph",
                      "nucleus|drift", "nucleus|graph|dFF_GFP", "nucleus|graph|dRR_GFP_over_Cy5",
                      "*|methods"], folder_name="Export_test")
    folder = Path(res["folder"])
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            rel = p.relative_to(folder).as_posix()
            for part, text in file_digest(p).items():
                d[f"export {rel} :: {part}"] = text
    # ---- saved runs (as 4.3 saves them), Compare and its kinetics
    Mb = measurements(1.0 + 0.03 * np.arange(20.0), 480.0 + 2.0 * np.arange(20.0), noise=1.0,
                      seed=5)
    Mc = measurements(1.0 + 0.02 * np.arange(16.0), np.full(16, 500.0), noise=1.0, seed=6)
    old = {"um_per_px": 0.5, "seconds_per_frame": SPF1, "n_timepoints": T1, "width": 64,
           "height": 48, "channels": list(CH), "bit_depth": 16}
    fa = run_file("runs/a_ROIs.npz", M, old, BASE1, "dish a.nd2")
    fb = run_file("runs/b_ROIs.npz", Mb, dict(old, n_timepoints=20), BASE1, "dish b.nd2")
    fc = run_file("runs/c_ROIs.npz", Mc, dict(old, n_timepoints=16, seconds_per_frame=60.0), 2,
                  "dish c.nd2")
    ra, rb, rc = (C.load_run(f) for f in (fa, fb, fc))
    for r in (ra, rb, rc):
        r.path = Path(r.path).name               # (the folder is not the same in both runs)
    d["compare runs"] = json.dumps([[r.label, r.nd2, r.baseline, repr(r.seconds_per_frame),
                                     r.n_timepoints, r.interval_text()] for r in (ra, rb, rc)])
    d["compare time_units"] = json.dumps([C.time_units([ra, rb]), C.time_units([ra, rc]),
                                          C.time_units([ra])])
    lines = {}
    for q in ("F/F0 GFP", "R/R0 GFP/Cy5", "Intensity Cy5"):
        for r in (ra, rb, rc):
            se = C.series(r, "nucleus", q)
            lines[(q, r.label)] = se
            d[f"compare series {q} {r.label}"] = json.dumps([se.x_label] + _nums(se.x) + ["y"]
                                                            + _nums(se.y))
        se_tp = C.series(ra, "nucleus", q, minutes=False)
        d[f"compare series {q} timepoints"] = json.dumps([se_tp.x_label] + _nums(se_tp.x))
        d[f"compare series {q} other baseline"] = json.dumps(_nums(C.series(ra, "nucleus", q,
                                                                             baseline=7).x))
    q = "F/F0 GFP"
    g1 = C.group_line("same step", [lines[(q, "dish a")], lines[(q, "dish b")]])
    g2 = C.group_line("other step", [lines[(q, "dish a")], lines[(q, "dish c")]])
    for g in (g1, g2):
        d[f"compare group {g.label}"] = json.dumps([g.note, [int(v) for r in g.rows for v in r]]
                                                   + _nums(g.x) + _nums(g.dish_mean))
    d["compare tables"] = json.dumps([C.table_rows([g1, g2], q, "nucleus"),
                                      C.dish_rows([g1, g2], q, "nucleus"),
                                      C.other_rows([g1, g2], q, "nucleus"),
                                      C.table_rows([lines[(q, "dish a")], lines[(q, "dish c")]],
                                                   q, "nucleus")], default=str)
    d["compare notes"] = json.dumps([C.notes_text([g1, g2], "nucleus", q, {}),
                                     C.notes_text([lines[(q, "dish a")], lines[(q, "dish c")]],
                                                  "nucleus", q, {})])
    for same in (True, False):
        items = K.items_for([g1, g2], same)
        d[f"kinetics tables same_window={same}"] = json.dumps(
            [K.dish_table(items, g1.x_label, q, "nucleus"),
             K.group_table(items, g1.x_label, q, "nucleus"),
             K.window_text(items, g1.x_label, same)], default=str)
    k1 = K.items_for([lines[(q, "dish a")]])[0].kin[0]
    d["kinetics one curve"] = json.dumps([repr(float(getattr(k1, a))) for a in (
        "base", "peak", "t_max", "amp", "t10", "t_half", "t90", "rise", "slope", "max_rate",
        "t_end")] + list(k1.flags))
    keys = [k for k, _n, _u in K.PARAMS]
    for name, lns in (("groups", [g1, g2]), ("runs", [lines[(q, "dish a")],
                                                       lines[(q, "dish c")]])):
        files = C.save("compare", name, ["csv", "xlsx", "prism", "png"], lns,
                       list(C.PLOT_PALETTE[:2]), {}, "nucleus", q, f"{q} - test",
                       notes=C.notes_text(lns, "nucleus", q, {}), kinetics=keys)
        for f in sorted(files):
            p = Path(f)
            for part, text in file_digest(p).items():
                d[f"compare file {p.name} :: {part}"] = text
    # ---- the graph builder
    rd = G.RunData.from_run(ra)
    rd_live = G.RunData.from_track({"meas": {"nucleus": M}}, e, {}, BASE1, name="live")
    rd_c = G.RunData.from_run(rc)
    for nm, r in (("saved", rd), ("live", rd_live), ("c", rd_c)):
        d[f"graph time {nm}"] = json.dumps([r.time_label, r.minutes] + _nums(r.time))
    vals = {}
    for nm, qq in (("at 1.5 min", G.Quantity("nucleus", "GFP", "ff0", "at", 1.5, unit="min")),
                   ("at 4.26 min", G.Quantity("nucleus", "GFP", "ff0", "at", 4.26, unit="min")),
                   ("at -1 min", G.Quantity("nucleus", "GFP", "ff0", "at", -1.0, unit="min")),
                   ("at 100 min", G.Quantity("nucleus", "GFP", "ff0", "at", 100.0, unit="min")),
                   ("at T=3", G.Quantity("nucleus", "GFP", "ff0", "at", 3.0, unit="tp")),
                   ("at frame 9", G.Quantity("nucleus", "GFP", "ff0", "at", 9.0, unit="frame")),
                   ("end", G.Quantity("nucleus", "GFP", "ff0", "end")),
                   ("mean 0-3 min", G.Quantity("nucleus", "GFP", "ff0", "mean", 0.0, 3.0, "min")),
                   ("max -1-5 min", G.Quantity("nucleus", "GFP", "ff0", "max", -1.0, 5.0, "min")),
                   ("auc 0-5 min", G.Quantity("nucleus", "GFP", "ff0", "auc", 0.0, 5.0, "min")),
                   ("auc all", G.Quantity("nucleus", "GFP", "ff0", "auc")),
                   ("slope 0-3 min", G.Quantity("nucleus", "GFP", "ff0", "slope", 0.0, 3.0, "min")),
                   ("slope default", G.Quantity("nucleus", "Cy5", "mean", "slope")),
                   ("slope frames", G.Quantity("nucleus", "Cy5", "mean", "slope", 2.0, 12.0,
                                               "frame"))):
        vals[nm] = _nums(G.values(rd, qq)) + ["live"] + _nums(G.values(rd_live, qq)) \
            + ["window", repr(rd.window(qq)), repr(rd.index(qq.t1, qq.unit))]
    d["graph values"] = json.dumps(vals)
    drifted = G.trace(rd, G.Quantity("nucleus", "Cy5", "mean"), (1, 4))
    d["graph drift corrected"] = json.dumps(_nums(drifted))
    sentence = "F/F0 GFP against time"
    for nm, spec, runs in (
            ("trace", G.GraphSpec(y=G.Quantity("nucleus", "GFP", "ff0"), split="run"), [rd, rd_c]),
            ("pool", G.GraphSpec(y=G.Quantity("nucleus", "GFP", "ff0")), [rd, G.RunData.from_run(rb)]),
            ("drift", G.GraphSpec(y=G.Quantity("nucleus", "Cy5", "mean"), drift=(1, 4)), [rd]),
            ("scatter", G.GraphSpec(y=G.Quantity("nucleus", "GFP", "ff0", "auc", 0.0, 5.0, "min"),
                                    x=G.Quantity("nucleus", "Cy5", "mean", "slope", 0.0, 6.0,
                                                 "min")), [rd])):
        r_ = G.compute(runs, spec)
        d[f"graph {nm} result"] = json.dumps([r_.error, r_.x_label, r_.y_label, list(r_.notes),
                                              r_.table(), r_.summary_table()], default=str)
        for ext in (".csv", ".xlsx"):
            p = Path(G.save_table(f"graphs/{nm}{ext}", sentence, spec, r_))
            for part, text in file_digest(p).items():
                d[f"graph file {p.name} :: {part}"] = text
        p = Path(G.save_prism(f"graphs/{nm}.prism", sentence, spec, r_))
        for part, text in file_digest(p).items():
            d[f"graph file {p.name} :: {part}"] = text
    # ---- the trace panel of the analysis window
    from peterpiper.gui.traces import TracePanel
    tp = TracePanel(e)
    tp.set_data(M, list(range(5)), list(range(5)), {}, "Nucleus", BASE1 - 1, 0,
                prefer=["F/F0 - GFP"])
    d["trace panel x"] = json.dumps([tp._xlabel] + _nums(tp._x))
    tp.close()
    root_s = [str(root), str(root).replace("\\", "/"), str(root).replace("\\", "\\\\")]
    for k in list(d):
        for r in root_s:
            d[k] = d[k].replace(r, "<root>")
    Path("digest.json").write_text(json.dumps(d, indent=0, sort_keys=True), encoding="utf-8")
    del app
    print(f"dump: {len(d)} items")


def oldread(path: str) -> None:
    """--oldread: read a run file with the code PYTHONPATH names; one JSON line."""
    from peterpiper import compare as C
    from peterpiper import config as CFG
    from peterpiper.roifile import read_summary
    r = C.load_run(path)
    se = C.series(r, "nucleus", "F/F0 GFP")
    sm = read_summary(path)
    print("OLDREAD " + json.dumps({
        "has_parts_code": hasattr(CFG, "find_parts"), "spf": r.seconds_per_frame,
        "T": r.n_timepoints, "baseline": r.baseline, "x": [float(v) for v in se.x],
        "summary": bool(sm) and int(sm.get("n_timepoints") or 0)}))


if DUMP:
    dump(Path(sys.argv[2]).resolve())
    sys.exit(0)
if OLDREAD:
    oldread(sys.argv[2])
    sys.exit(0)

# ==========================================================================
#  the suite
# ==========================================================================
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox   # noqa: E402

APP = QApplication(sys.argv)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))

from peterpiper import compare as C                                 # noqa: E402
from peterpiper import config as CFG                                # noqa: E402
from peterpiper import graphbuilder as G                            # noqa: E402
from peterpiper import kinetics as K                                # noqa: E402
from peterpiper import provenance as PV                             # noqa: E402
from peterpiper.config import (Experiment, Settings, find_parts,    # noqa: E402
                               part_times, uneven_gaps)
from peterpiper.nd2io import ImageSource, describe                  # noqa: E402
from peterpiper.gui import theme as TH                              # noqa: E402

sys.path.insert(0, str(HERE))
import synthmovie as SM                                             # noqa: E402


def pump(sec=0.3):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.01)


# ----------------------------------------------------------------- A
def base_app() -> Path:
    """The app folder of the code before this change: PP44_BASE_APP, or the commit
    BASE_COMMIT unpacked into _out/ with 'git archive'."""
    env = os.environ.get("PP44_BASE_APP")
    if env:
        return Path(env)
    dst = OUT / "base"
    z = OUT / "base.zip"
    subprocess.run(["git", "-C", str(REPO), "archive", "--format=zip", "-o", str(z), BASE_COMMIT,
                    "app/peterpiper"], check=True, capture_output=True)
    with zipfile.ZipFile(z) as zf:
        zf.extractall(dst)
    z.unlink()
    return dst / "app"


def sub(mode: str, arg: str, app_dir: Path, home: Path, cwd: Path):
    env = dict(os.environ, PYTHONPATH=str(app_dir), PETERPIPER_HOME=str(home),
               PETERPIPER_RESULTS=str(home / "results"), MPLCONFIGDIR=str(home / "mpl"),
               PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, str(Path(__file__).resolve()), mode, arg], env=env,
                          cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=1500)


BASE_APP = [None]


def part_a():
    print("\n--- A) a movie with ONE time step: number for number as before")
    try:
        BASE_APP[0] = base_app()
    except Exception as exc:                                       # noqa: BLE001
        ok("A the code before this change could be unpacked (git archive, or PP44_BASE_APP)",
           False, repr(exc))
        return
    sides = {}
    for side, app_dir in (("before", BASE_APP[0]), ("after", REPO / "app")):
        root = OUT / "one_part" / side
        root.mkdir(parents=True)
        r = sub("--dump", str(root), app_dir, root / "home", root)
        f = root / "digest.json"
        if r.returncode != 0 or not f.exists():
            ok(f"A the {side} run finished", False, (r.stdout + r.stderr)[-1500:])
            return
        sides[side] = json.loads(f.read_text(encoding="utf-8"))
    b, a = sides["before"], sides["after"]
    ok("A 'before' really ran the code before this change, 'after' this code",
       b["meta has_parts"] == "False" and a["meta has_parts"] == "True"
       and b["meta code"] != a["meta code"]
       and Path(a["meta code"]) == (REPO / "app" / "peterpiper").resolve(),
       (b["meta code"], a["meta code"]))
    keys = sorted((set(b) | set(a)) - {"meta code", "meta has_parts"})
    ok("A both runs wrote the same files and items", set(b) == set(a),
       sorted(set(b) ^ set(a))[:6])
    groups = (
        ("the Excel workbook: every sheet, every cell, the charts",
         lambda k: k.startswith("export ") and ".xlsx ::" in k and "drift" not in k),
        ("the drift workbook (slopes per minute)",
         lambda k: k.startswith("export ") and ".xlsx ::" in k and "drift" in k),
        ("the CSV tables", lambda k: k.startswith("export ") and ".csv ::" in k),
        ("the Prism .pzfx", lambda k: k.startswith("export ") and ".pzfx ::" in k),
        ("the Prism graphs (.prism)", lambda k: k.startswith("export ") and ".prism ::" in k),
        ("the PNG graphs (the same bytes)", lambda k: k.startswith("export ") and ".png ::" in k),
        ("the Methods text file, the Methods text and the parameter table",
         lambda k: (k.startswith("export ") and ".txt ::" in k) or k.startswith("methods ")),
        ("Experiment: time axis, time labels, totals, the notes",
         lambda k: k.startswith("exp ")),
        ("Compare: runs, lines, group average, tables, notes",
         lambda k: k.startswith("compare ") and not k.startswith("compare file")),
        ("Compare's saved .csv / .xlsx / .prism / .png (with the kinetics files)",
         lambda k: k.startswith("compare file")),
        ("kinetics: every value, the tables, the methods text", lambda k: k.startswith("kinetics ")),
        ("the graph builder: times, values (at / mean / max / AUC / slope), drift",
         lambda k: k.startswith("graph ") and not k.startswith("graph file")),
        ("the graph builder's saved tables and Prism files", lambda k: k.startswith("graph file")),
        ("the trace panel's time axis", lambda k: k.startswith("trace ")),
    )
    seen = set()
    for name, pick in groups:
        mine = [k for k in keys if pick(k)]
        seen.update(mine)
        diff = [k for k in mine if b.get(k) != a.get(k)]
        where = ""
        if diff:
            x, y = b.get(diff[0]) or "", a.get(diff[0]) or ""
            i = next((j for j in range(min(len(x), len(y))) if x[j] != y[j]), min(len(x), len(y)))
            where = f"{diff[0]} @ {i}: before ...{x[max(0, i - 60):i + 60]!r} / after " \
                    f"...{y[max(0, i - 60):i + 60]!r}"
        ok(f"A identical - {name} ({len(mine)} items)", bool(mine) and not diff, where)
    ok("A every item was compared", seen == set(keys), sorted(set(keys) - seen)[:5])
    n_x = sum(1 for k in keys if ".xlsx ::" in k and "worksheets/sheet" in k)
    ok("A (the comparison is not empty: sheets, tables, numbers)", n_x >= 15 and len(keys) > 150
       and "ROUND(($A2-Settings!$B$4)*0.5,4)" in "".join(
           a[k] for k in keys if ".xlsx ::" in k and "worksheets/sheet" in k)
       and any("lineChart" in a[k] for k in keys if "charts/chart" in k),
       f"{n_x} sheets, {len(keys)} items")


# ----------------------------------------------------------------- B
T2, BASE2 = 30, 4                         # 10 timepoints 10 s apart, then every 60 s
RAMP_MIN = 5.0                            # F/F0 rises 1 -> 2 in the 5 min after the baseline


def nominal_two() -> np.ndarray:
    return np.array([10.0 * i if i <= 9 else 90.0 + 60.0 * (i - 9) for i in range(T2)])


def stamps_two(seed=1, late=True) -> np.ndarray:
    """Made-up time stamps of the two-step movie: 1 ms jitter and one late timepoint."""
    rng = np.random.default_rng(seed)
    ts = nominal_two() + rng.normal(0, 0.001, T2)
    ts[0] = 0.0
    if late:
        ts[20:] += 15.0                   # timepoint 20 -> 21 took 75 s, once
    return ts


def meas_two():
    """F/F0 GFP = 1 up to the baseline, then a straight ramp to 2 over RAMP_MIN real
    minutes, then flat; Cy5 - background = 500 + 20 x real minutes (a straight line)."""
    rel = (nominal_two() - nominal_two()[BASE2 - 1]) / 60.0
    return measurements(1.0 + np.clip(rel / RAMP_MIN, 0.0, 1.0),
                        500.0 + 20.0 * nominal_two() / 60.0)


class FakeMovie(ImageSource):
    """A movie that is only its time stamps (all pictures black)."""

    def __init__(self, path, times, spf=60.0):
        self.path = str(path)
        self.channels = list(CH)
        self.n_timepoints, self.height, self.width = len(times), 48, 64
        self.um_per_px, self.bit_depth, self.objective = 0.5, 16, "Plan Apo 60x"
        self.n_positions, self.position = 1, 0
        self._times, self._spf = np.asarray(times, float), float(spf)

    def seconds_per_frame(self):
        return self._spf

    def frame_times(self):
        return self._times

    def frame(self, t):
        return np.zeros((2, self.height, self.width), np.uint16)


def exp_two(seed=1, name="two steps") -> Experiment:
    e = describe(FakeMovie(OUT / f"{name}.nd2", stamps_two(seed), spf=40.0),
                 out_dir=str(OUT / "results_two"))
    e.export_tiffs = False
    Path(e.out_dir).mkdir(parents=True, exist_ok=True)
    return e


def part_b_parts():
    print("\n--- B1) the parts are found from the time stamps")
    even = np.arange(40) * 30.0
    late = even.copy()
    late[20:] += 11.0
    jitter = np.array([30.0 * i + (7.0 if i % 9 == 0 else 0.0) for i in range(40)])
    ok("B1 one time step / one late timepoint / jitter / a 1 h pause: no parts",
       find_parts(even) == [] and find_parts(late) == [] and find_parts(jitter) == []
       and find_parts(np.concatenate([even[:20], even[20:] + 3600.0])) == [])
    p2 = find_parts(stamps_two())
    ok("B1 fast then slow (10 s, then 60 s; jitter; one late timepoint): two parts",
       p2 == [(1, 10.0), (10, 60.0)], p2)
    ok("B1 the same protocol recorded twice (other jitter, no late timepoint): the SAME "
       "parts and, bit for bit, the same times",
       find_parts(stamps_two(7, late=False)) == p2 and find_parts(stamps_two(8)) == p2
       and np.array_equal(part_times(find_parts(stamps_two(7, late=False)), T2),
                          part_times(p2, T2)))
    ok("B1 the time of every timepoint = the sum of the steps before it",
       np.array_equal(part_times(p2, T2), nominal_two()), part_times(p2, T2)[:12])
    rng = np.random.default_rng(3)
    three = np.concatenate([[0.0], np.cumsum([5.0] * 10 + [30.0] * 14 + [120.0] * 15)])
    three_j = three + rng.normal(0, 0.001, three.size)
    three_j[0] = 0.0
    three_j[18:] += 9.0                  # a late timepoint in the middle part
    p3 = find_parts(three_j)
    ok("B1 three parts (5 s, 30 s, 2 min) with a late timepoint in the middle one",
       p3 == [(1, 5.0), (11, 30.0), (25, 120.0)]
       and np.array_equal(part_times(p3, 40), three), p3)
    pause = np.concatenate([[0.0], np.cumsum([10.0] * 12 + [25.0] + [60.0] * 12)])
    ok("B1 an odd gap between two parts belongs to the part before it (it is no part)",
       find_parts(pause) == [(1, 10.0), (14, 60.0)], find_parts(pause))
    two_run = np.concatenate([[0.0], np.cumsum([30.0] * 10 + [45.0] * 2 + [30.0] * 10)])
    ok("B1 two odd gaps in a row are not a part (it takes 3); too few timepoints: no parts; "
       "broken time stamps: no parts",
       find_parts(two_run) == [] and find_parts([0, 10, 20, 80, 140, 200]) == []
       and find_parts([0.0] * 20) == [] and find_parts([0, 10, float("nan")] * 5) == []
       and find_parts(None) == [])
    ok("B1 a part's step is a clean number: 0.01 s as the interval box (0.001 s under 1 s)",
       CFG._clean_step(10.0034) == 10.0 and CFG._clean_step(59.996) == 60.0
       and CFG._clean_step(0.1251) == 0.125 and CFG._clean_step(2.504) == 2.5)
    ok("B1 parts that cannot be used are 'one interval' (clean_parts)",
       CFG.clean_parts([[1, 10.0], [10, 60.0]]) == [(1, 10.0), (10, 60.0)]
       and CFG.clean_parts(None) == [] and CFG.clean_parts([[1, 10.0]]) == []
       and CFG.clean_parts([[2, 10.0], [10, 60.0]]) == [] and CFG.clean_parts("x") == []
       and CFG.clean_parts([[1, 10.0], [1, 60.0]]) == []
       and CFG.clean_parts([[1, 10.0], [5, 0.0]]) == []
       and CFG.clean_parts([[1, 10.0], [5, float("nan")]]) == [])
    # the Experiment made from the file
    e = exp_two()
    ok("B1 describe(): the movie's parts; the interval shown is the first part's step (not "
       "the 40 s a rough look at the time stamps gave)",
       e.parts == [(1, 10.0), (10, 60.0)] and e.seconds_per_frame == 10.0
       and e.time_parts() == e.parts)
    e1 = describe(FakeMovie(OUT / "one.nd2", late, spf=30.0))
    ok("B1 describe() of a one-step movie: no parts, the interval as read, the late gap "
       "still listed", e1.parts == [] and e1.seconds_per_frame == 30.0
       and e1.frame_gaps == [(20, 41.0)] and e1.time_parts() == [])
    ok("B1 the late timepoint of the two-step movie is told apart from its steps",
       [(t_, round(s_)) for t_, s_ in e.late_gaps()] == [(20, 75)]
       and "20 → 21: 75 s" in e.gaps_text()
       and "10 →" not in e.gaps_text(), (e.late_gaps(), e.gaps_text()))


def part_b_times():
    print("\n--- B2) every timepoint's time, everywhere")
    e = exp_two()
    b0 = BASE2 - 1
    nom = nominal_two()
    want = (nom - nom[b0]) / 60.0
    x, xl = e.time_axis(T2, b0)
    ok("B2 Experiment.times_s and time_axis", np.array_equal(e.times_s(), nom)
       and np.array_equal(x, want) and xl == "Time from baseline (min)"
       and abs(want[9] - 1.0) < 1e-12 and abs(want[10] - 2.0) < 1e-12, want[7:12])
    x20, _l = e.time_axis(T2, 20)
    ok("B2 ... with the baseline in the slow part (earlier timepoints negative)",
       np.array_equal(x20, (nom - nom[20]) / 60.0) and abs(x20[0] + 12.5) < 1e-12, x20[:3])
    ok("B2 the time label of the analysis window; the total duration",
       e.time_label(b0, b0) == "baseline" and e.time_label(9, b0) == "+1 min"
       and e.time_label(10, b0) == "+2 min" and e.time_label(0, b0) == "-0.5 min"
       and abs(e.total_minutes() - nom[-1] / 60.0) < 1e-12 and e.total_minutes(999.0) ==
       e.total_minutes() and abs(e.time_minutes(10) - 2.5) < 1e-12,
       (e.time_label(10, b0), e.total_minutes()))
    M = meas_two()
    s = Settings(baseline_timepoint=BASE2, write_ratio_sheets=True, drift_from=7, drift_to=14)
    from peterpiper.gui.traces import TracePanel
    TH.apply(APP, "midnight", 10.0)
    tp = TracePanel(e)
    tp.set_data(M, [0, 1, 2], [0, 1, 2], {}, "Nucleus", b0, 0, prefer=["F/F0 - GFP"])
    ok("B2 the trace panel's graph: X at the real times (closer points in the fast part)",
       np.array_equal(tp._x, want) and abs((tp._x[2] - tp._x[1]) * 6 - (tp._x[12] - tp._x[11]))
       < 1e-12)
    tp.close()
    # ---- the export
    from peterpiper.export import run_export
    import openpyxl
    res = run_export(e.out_dir, e, s, export_comps(M),
                     ["nucleus|csv", "nucleus|prism", "nucleus|prismgraph", "nucleus|excel",
                      "nucleus|drift", "nucleus|graph|BgSub_Cy5", "*|methods"],
                     folder_name="Export_two")
    files = res["files"]
    rows_ = list(csv.reader(open(next(f for f in files if Path(f).name == "F-F0 GFP.csv"),
                                 encoding="utf-8")))
    xs = np.array([float(r[0]) for r in rows_[1:]])
    ok("B2 CSV: the time column", rows_[0][0] == "Time from baseline (min)"
       and np.allclose(xs, want, rtol=0, atol=5e-6 * np.maximum(1, np.abs(want))), xs[8:12])
    xml = Path(next(f for f in files if f.endswith(".pzfx"))).read_text(encoding="utf-8")
    xcol = re.search(r"<XColumn[^>]*>.*?<Subcolumn>(.*?)</Subcolumn>", xml, re.S).group(1)
    px = np.array([float(v) for v in re.findall(r"<d>([^<]*)</d>", xcol)])
    ok("B2 Prism .pzfx: the X column", np.allclose(px, want, atol=1e-9), px[8:12])
    ok("B2 Prism notes name the steps (not 'timepoint x your frame interval')",
       "the sum of the movie's own time steps (timepoints 1-10 every 10 s, 11-30 every 60 s)"
       in xml and "x your frame interval" not in xml)
    pr = next(f for f in files if f.endswith(".prism"))
    with zipfile.ZipFile(pr) as z:
        tabs = [[ln.split(",") for ln in z.read(n).decode("utf-8").splitlines()]
                for n in z.namelist() if n.endswith("data.csv")]
    xcols = [np.array([float(r[0]) for r in tb]) for tb in tabs if len(tb) == T2]
    ok("B2 Prism graph (.prism): the X column of its time tables",
       len(xcols) >= 2 and all(np.allclose(xc, want, atol=5e-7 * np.maximum(1, np.abs(want)))
                               for xc in xcols), [xc[8:12] for xc in xcols[:1]])
    wbp = next(f for f in files if f.endswith("_nucleus.xlsx"))
    wb = openpyxl.load_workbook(wbp)
    ws, st = wb["dFF_GFP"], wb["Settings"]
    tcol = next(c.column for c in ws[1] if c.value == "Time_min (0 = baseline)")
    forms = [ws.cell(row=r, column=tcol).value for r in range(2, T2 + 2)]
    fcol = [st.cell(row=r, column=6).value for r in range(2, T2 + 2)]
    ok("B2 Excel: the Settings sheet holds every timepoint's minutes (column F, hidden)",
       np.allclose(np.array(fcol, float), nom / 60.0, atol=1e-12)
       and st.cell(row=1, column=6).value == "Time_min from the first timepoint"
       and st.column_dimensions["F"].hidden, fcol[:3])
    ok("B2 Excel: Time_min = this timepoint's time - the baseline's time (follows the "
       "baseline dropdown)",
       forms == [f"=ROUND(Settings!$F${r}-INDEX(Settings!$F$2:$F${T2 + 1},Settings!$B$4),4)"
                 for r in range(2, T2 + 2)] and st["B4"].value == BASE2
       and st["B6"].value == f"=INDEX($F$2:$F${T2 + 1},B4)", forms[:2])
    worked = np.array([round(fcol[r] - fcol[st["B4"].value - 1], 4) for r in range(T2)])
    worked9 = np.array([round(fcol[r] - fcol[9 - 1], 4) for r in range(T2)])
    ok("B2 Excel: those formulas worked out = the right times (also with another baseline "
       "picked in the dropdown)", np.allclose(worked, np.round(want, 4), atol=1e-9)
       and np.allclose(worked9, np.round((nom - nom[8]) / 60.0, 4), atol=1e-9), worked[8:12])
    with zipfile.ZipFile(wbp) as z:
        charts = [z.read(n).decode("utf-8") for n in z.namelist() if "charts/chart" in n]
    tl = openpyxl.utils.get_column_letter(tcol)
    ok("B2 Excel charts: X at the real times (an XY chart of the time column, not a line "
       "chart that spaces the points evenly)",
       charts and all("scatterChart" in c and "lineChart" not in c
                      and f"$${tl}$2:$${tl}${T2 + 1}".replace("$$", "$") in c
                      and c.count("<xVal>") == 4 for c in charts), len(charts))
    dws = openpyxl.load_workbook(next(f for f in files if "baseline_drift" in f
                                      and f.endswith(".xlsx")))["Baseline drift"]
    head = [c.value for c in dws[3]]
    col = next(i for i, h in enumerate(head) if h and "Intensity Cy5 slope" in h)
    slopes = [dws.cell(row=r, column=col + 1).value for r in (4, 5, 6)]
    ok("B2 drift slope (timepoints 7-14, across the change): 20 counts per REAL minute "
       "(one 10 s interval would give 80)", np.allclose(slopes, 20.0, atol=1e-6)
       and "per min" in head[col], (head[col], slopes))
    meth = Path(next(f for f in files if f.endswith("_methods.txt"))).read_text(encoding="utf-8")
    ok("B2 Methods text: states the parts and how time was taken; no 'not exact', no "
       "'stated interval'",
       "30 timepoints acquired with more than one time step, 21.5 min in total" in meth
       and "The time step changed during the movie (timepoints 1-10 every 10 s, 11-30 every "
           "60 s; each part's step is the median of that part's recorded time stamps). The "
           "time of every timepoint was taken as the sum of the time steps before it; single "
           "late timepoints were not used (timepoint 20 → 21: 75 s)." in meth
       and "not exact" not in meth and "stated interval" not in meth, meth[300:900])
    table = {r[1]: r for r in PV.parameter_table(s, e)}
    ok("B2 parameter table (Excel Settings / Methods sheets): each step with its timepoints, "
       "the total, the late timepoint, the time axis",
       table["Frame interval (s)"][2] == "10 (timepoints 1-10); 60 (timepoints 11-30)"
       and "sum of these steps" in table["Frame interval (s)"][3]
       and table["Total duration (min)"][2] == 21.5
       and "20 → 21" in table["Single late timepoints (not used)"][2]
       and "Recorded time stamps (not used)" not in table
       and "sum of the movie's time steps" in table["Time axis"][3],
       table["Frame interval (s)"][2])
    ok("B2 the window's lines: the parts in plain words",
       e.step_warning() == "This movie changes its time step: timepoints 1-10 every 10 s, "
       "11-30 every 60 s. Every time (graphs, half-times, slopes, every file) uses these steps."
       and e.step_warning(short=True) == "This movie's time step changes at timepoint 10: "
       "every time here follows the movie's own steps."
       and "not right" not in e.step_warning() and "Careful" not in e.step_warning(short=True),
       e.step_warning())
    e3 = Experiment(n_timepoints=40, seconds_per_frame=5.0,
                    parts=[(1, 5.0), (11, 30.0), (25, 120.0)])
    ok("B2 ... three parts", e3.parts_text() == "timepoints 1-11 every 5 s, 12-25 every 30 s, "
       "26-40 every 2 min" and "at timepoints 11 and 25" in e3.step_warning(short=True)
       and PV.parameter_table(Settings(), e3)[5][2] ==
       "5 (timepoints 1-11); 30 (timepoints 12-25); 120 (timepoints 26-40)",
       e3.parts_text())


def part_b_kinetics():
    print("\n--- B3) the graph builder, Compare and the kinetics on the real time axis")
    e = exp_two()
    M = meas_two()
    b0 = BASE2 - 1
    nom = nominal_two()
    want = (nom - nom[b0]) / 60.0
    rd = G.RunData.from_track({"meas": {"nucleus": M}}, e, {}, BASE2, name="two steps")
    ok("B3 graph builder (the live run): the parts and the time axis",
       rd.parts == [(1, 10.0), (10, 60.0)] and np.array_equal(rd.time, want))
    ff = M.ff0(0, b0)
    at3 = G.values(rd, G.Quantity("nucleus", "GFP", "ff0", "at", 3.0, unit="min"))
    at05 = G.values(rd, G.Quantity("nucleus", "GFP", "ff0", "at", 0.5, unit="min"))
    ok("B3 graph builder 'at 3 min' = timepoint 12 (F/F0 1.6; one 10 s interval would pick "
       "timepoint 22), 'at 0.5 min' = timepoint 7",
       np.allclose(at3, ff[11]) and np.allclose(at3, 1.6) and np.allclose(at05, ff[6])
       and rd.index(3.0, "min") == 11 and rd.index(-0.5, "min") == 0
       and rd.index(-0.7, "min") is None and rd.index(21.0, "min") == 29
       and rd.index(21.6, "min") is None and rd.index(2.4, "min") == 10, at3)
    sl = G.values(rd, G.Quantity("nucleus", "GFP", "ff0", "slope", 0.0, 5.0, "min"))
    auc = G.values(rd, G.Quantity("nucleus", "GFP", "ff0", "auc", 0.0, 5.0, "min"))
    sl_c = G.values(rd, G.Quantity("nucleus", "Cy5", "mean", "slope", -0.5, 10.0, "min"))
    ok("B3 graph builder: slope over 0-5 min = 0.2 per min, AUC over 0-5 min = 7.5, the Cy5 "
       "line = 20 counts per min", np.allclose(sl, 0.2, atol=1e-9)
       and np.allclose(auc, 7.5, atol=1e-9) and np.allclose(sl_c, 20.0, atol=1e-6)
       and rd.window(G.Quantity("nucleus", "GFP", "ff0", "auc", 0.0, 5.0, "min")) == (3, 13),
       (sl, auc, sl_c))
    res = G.compute([rd], G.GraphSpec(y=G.Quantity("nucleus", "GFP", "ff0")))
    tt = np.array([float(r[3]) for r in res.table()[1:T2 + 1]])
    ok("B3 graph builder table: the Time column of every cell", res.error == ""
       and np.allclose(tt, want, atol=5e-6 * np.maximum(1, np.abs(want))), tt[8:12])
    # ---- Compare
    parts = [[1, 10.0], [10, 60.0]]
    st_new = {"um_per_px": 0.5, "seconds_per_frame": 10.0, "n_timepoints": T2, "width": 64,
              "height": 48, "channels": list(CH), "bit_depth": 16, "parts": parts}
    st_old = {k: v for k, v in st_new.items() if k != "parts"}
    fa = run_file(OUT / "runs" / "two_a_ROIs.npz", meas_two(), st_new, BASE2, "dish a.nd2")
    fb = run_file(OUT / "runs" / "two_b_ROIs.npz", meas_two(), st_new, BASE2, "dish b.nd2")
    fo = run_file(OUT / "runs" / "old_ROIs.npz", meas_two(), st_old, BASE2, "dish old.nd2")
    fbad = run_file(OUT / "runs" / "bad_ROIs.npz", meas_two(),
                    dict(st_old, parts=[[3, 10.0], [10, 60.0]]), BASE2, "dish bad.nd2")
    ra, rb, ro, rbad = (C.load_run(f) for f in (fa, fb, fo, fbad))
    ok("B3 a saved run keeps its parts; a run without them (4.3 or older) - or with parts "
       "that cannot be used - is one interval, as before",
       ra.parts == [(1, 10.0), (10, 60.0)] and ra.time_parts() == ra.parts
       and ro.parts == [] and ro.time_parts() == [] and rbad.parts == []
       and ro.interval_text() == "10 s per frame"
       and ra.interval_text() == "timepoints 1-10 every 10 s, 11-30 every 60 s",
       (ra.parts, ro.parts, rbad.parts))
    sa, sb, so = (C.series(r, "nucleus", "F/F0 GFP") for r in (ra, rb, ro))
    ok("B3 Compare: the line's X = the real times; the old-style run = (i - baseline) x 10 s",
       np.array_equal(sa.x, want) and sa.x_label == "Time from baseline (min)"
       and np.array_equal(so.x, (np.arange(T2) - b0) * 10.0 / 60.0)
       and np.array_equal(C.series(ra, "nucleus", "F/F0 GFP", minutes=False).x,
                          np.arange(T2, dtype=float) - b0))
    k = K.items_for([sa])[0].kin[0]
    ok("B3 kinetics of the ramp (1 -> 2 in 5 real minutes): t½ = 2.5 min, time to max = "
       "5 min, slope = max rate = 0.2 per min, 10-90 % rise = 4 min",
       abs(k.t_half - 2.5) < 1e-9 and abs(k.t_max - 5.0) < 1e-9 and abs(k.slope - 0.2) < 1e-9
       and abs(k.max_rate - 0.2) < 1e-9 and abs(k.rise - 4.0) < 1e-9 and abs(k.amp - 1.0) < 1e-9
       and abs(k.t10 - 0.5) < 1e-9, (k.t_half, k.t_max, k.slope, k.max_rate, k.rise))
    k_old = K.items_for([so])[0].kin[0]
    ok("B3 ... the same numbers with ONE interval (the run without parts) come out wrong: "
       "t½ 1.25 min, time to max 1.67 min - so the check above means something",
       abs(k_old.t_half - 1.25) < 1e-9 and abs(k_old.t_max - 10 * 10.0 / 60.0) < 1e-9
       and abs(k_old.slope - 0.2) > 0.05, (k_old.t_half, k_old.t_max, k_old.slope))
    ok("B3 two dishes with the same parts: no warning, every time averaged, no note",
       C.time_units([ra, rb]) == (True, "") and C.group_line("g", [sa, sb]).note == ""
       and np.array_equal(C.group_line("g", [sa, sb]).x, want))
    minutes, warn = C.time_units([ra, ro])
    ok("B3 a dish with parts next to a one-interval dish: said plainly",
       minutes and "different time steps" in warn
       and "dish a: timepoints 1-10 every 10 s, 11-30 every 60 s" in warn
       and "dish old: 10 s per frame" in warn and "do not line up" in warn, warn)
    gl = C.group_line("mixed", [sa, so])
    ok("B3 ... averaged: only the times BOTH have (13 of 30), named, nothing interpolated",
       len(gl.x) == 13 and np.allclose(gl.x, want[[*range(10), 10, 11, 12]])
       and list(gl.rows[0]) == [*range(10), 10, 11, 12]
       and list(gl.rows[1]) == [*range(10), 15, 21, 27]
       and "Only the 13 frame times that every dish has were averaged" in gl.note
       and "different time steps (10 s per frame; timepoints 1-10 every 10 s, 11-30 every "
           "60 s)" in gl.note and "Nothing was interpolated" in gl.note, gl.note)
    g2 = C.group_line("same", [sa, sb])
    rows = C.dish_rows([g2], "F/F0 GFP", "nucleus")
    ok("B3 Compare's per-dish table: the time column and each dish's steps",
       rows[0][5] == "Frame interval (s)"
       and rows[1][5] == "10 (timepoints 1-10); 60 (timepoints 11-30)"
       and np.allclose([float(r[9]) for r in rows[1:T2 + 1]], want,
                       atol=5e-6 * np.maximum(1, np.abs(want))), rows[1][5])
    notes = C.notes_text([g2], "nucleus", "F/F0 GFP", {})
    files = C.save(OUT / "compare_two", "two", ["csv", "xlsx", "prism"], [g2],
                   list(C.PLOT_PALETTE[:1]), {}, "nucleus", "F/F0 GFP", "two", notes=notes,
                   kinetics=["t_half", "slope"])
    import openpyxl
    wb = openpyxl.load_workbook(next(f for f in files if f.endswith("two.xlsx")))
    kd = {h.value: v.value for h, v in zip(wb["Kinetics per dish"][1], wb["Kinetics per dish"][2])}
    gx = [r[5].value for r in list(wb["Graph data"].iter_rows())[1:T2 + 1]]
    mtext = " ".join(str(r[0].value) for r in wb["Methods"].iter_rows())
    ok("B3 Compare's saved workbook: times, t½ = 2.5 min, slope 0.2 per min; its Methods name "
       "the steps and say the kinetics use the sum of the steps",
       np.allclose(gx, want, atol=5e-6 * np.maximum(1, np.abs(want)))
       and abs(kd["t½ max (min)"] - 2.5) < 1e-6
       and abs(kd["Initial rise slope (per min)"] - 0.2) < 1e-6
       and "timepoints 1-10 every 10 s, 11-30 every 60 s" in mtext
       and "the sum of its time steps" in mtext, (kd.get("t½ max (min)"), gx[8:12]))
    ok("B3 kinetics methods text without such a movie: word for word as before",
       K.methods(True) == K.METHODS and "the recorded time stamps not used" in K.METHODS
       and "sum of its time steps" not in K.METHODS)
    rdr = G.RunData.from_run(ra)
    ok("B3 graph builder from the saved run: the parts and the times",
       rdr.parts == [(1, 10.0), (10, 60.0)] and np.array_equal(rdr.time, want)
       and np.array_equal(G.RunData.from_run(ro).time, (np.arange(T2) - b0) * 10.0 / 60.0))
    r2 = G.compute([rdr, G.RunData.from_run(ro)],
                   G.GraphSpec(y=G.Quantity("nucleus", "GFP", "ff0"), split="pool"))
    ok("B3 graph builder: runs with other times in one line - said in its notes",
       any("different times" in n for n in r2.notes), r2.notes)
    # ---- the code before this change reads the new file
    if BASE_APP[0] is None:
        ok("B3 the code before this change reads a run file with parts", False,
           "no code from before (see A)")
    else:
        home = OUT / "oldread_home"
        r = sub("--oldread", fa, BASE_APP[0], home, OUT)
        line = next((ln for ln in r.stdout.splitlines() if ln.startswith("OLDREAD ")), "")
        got = json.loads(line[8:]) if line else {}
        ok("B3 the code before this change still reads a run file that holds parts (it uses "
           "the first step for every timepoint, as 4.3 did)",
           got.get("has_parts_code") is False and got.get("spf") == 10.0 and got.get("T") == T2
           and np.allclose(got.get("x", []), (np.arange(T2) - b0) * 10.0 / 60.0)
           and got.get("summary") == T2, (r.stdout + r.stderr)[-600:])


def wait(w, limit=120):
    t = time.time()
    pump(0.2)
    while (w._busy_now() or w.bg_busy() or w.retracking() or w._retrack_timer.isActive()) \
            and time.time() - t < limit:
        pump(0.05)
    pump(0.3)


def window(name, times):
    """The real analysis window on the shipped synthetic movie (12 timepoints), with
    made-up time stamps."""
    from peterpiper.gui.clickwin import ClickWindow
    ClickWindow._ask_previous_run = lambda self, runs, **k: None
    d = OUT / "win"
    src, exp0 = SM.load(d / f"OUTPUT_{name}" / "results")
    src.path = str(d / f"{name}.nd2")
    src.um_per_px, src.bit_depth, src.objective = 0.5, 16, ""
    src.frame_times = lambda: np.asarray(times, float)
    src.seconds_per_frame = lambda: 30.0
    exp = describe(src, out_dir=exp0.out_dir)
    exp.export_tiffs = False
    Path(exp.out_dir).mkdir(parents=True, exist_ok=True)
    Path(exp.nd2_path).write_bytes((f"stands in for {name} " * 40).encode())
    w = ClickWindow(src, exp, Settings(baseline_timepoint=3))
    w._paths_ok = lambda *a, **k: True
    w.resize(1366, 728)
    w.show()
    t0 = time.time()
    while (not w._offered or not w._bg_cands) and time.time() - t0 < 30:
        pump(0.1)
    pump(0.3)
    w._accept_background(0)
    w._auto_select()
    wait(w)
    w._track()
    wait(w)
    return w


def part_b_window():
    print("\n--- B4) the real window: graphs, the saved run, Compare")
    from peterpiper import roifile
    from peterpiper.gui.clickwin import P_GRAPHS, P_TRACK
    times = np.array([0, 10, 20, 30, 40, 100, 160, 220, 280, 340, 400, 460], float)
    nom = times.copy()
    w = window("two step movie", times + np.array([0.0] + [0.002, -0.001] * 5 + [0.001]))
    try:
        b0 = int(w.q_base.value()) - 1
        want = (nom - nom[b0]) / 60.0
        ok("B4 the window's movie: 5 timepoints 10 s apart, then every 60 s; tracked",
           w.exp.parts == [(1, 10.0), (5, 60.0)] and w.track is not None and b0 == 2,
           (w.exp.parts, b0))
        w._show_page(P_GRAPHS)
        pump(0.5)
        w._show_traces()
        pump(0.3)
        ok("B4 the Graphs page: the trace graph's X = the real times",
           w.traces._x.size == 12 and np.array_equal(w.traces._x, want), w.traces._x)
        w.slider.setValue(7)
        pump(0.2)
        ok("B4 the timepoint label: timepoint 7 is +2.3 min after timepoint 3 (not +0.67)",
           "(+2.333 min)" in w.lbl_t.text(), w.lbl_t.text())
        w._update_next()
        hint = w.flow.hint()
        w._show_page(P_TRACK)
        pump(0.2)
        w._update_next()
        ok("B4 the Track / Graphs pages say it in one plain line (no 'Careful', no 'not "
           "right')", hint == w.flow.hint() == "This movie's time step changes at timepoint 5: "
           "every time here follows the movie's own steps.", hint)
        rds = []
        real = G.RunData.from_track

        def spy(*a, **k):
            rds.append(real(*a, **k))
            return rds[-1]
        G.RunData.from_track = staticmethod(spy)
        try:
            w._graphs_dirty = True
            w._show_page(P_GRAPHS)
            pump(0.6)
        finally:
            G.RunData.from_track = staticmethod(real)
        ok("B4 the graph builder of the window gets the parts and the real times",
           rds and rds[-1].parts == [(1, 10.0), (5, 60.0)]
           and np.array_equal(rds[-1].time, want), len(rds))
        state, anchors, comps, bg, shape, t0 = w._roi_state("saved")
        ok("B4 the run's saved state holds the parts (a new optional field of 'exp'; the "
           "interval beside it is the first step)",
           state["exp"].get("parts") == [[1, 10.0], [5, 60.0]]
           and state["exp"]["seconds_per_frame"] == 10.0
           and json.loads(json.dumps(state["exp"]))["parts"] == [[1, 10.0], [5, 60.0]])
        path = roifile.save_roi_file(OUT / "win" / "two_step_ROIs.npz", anchors, bg, shape,
                                     t0 + 1, state=state, comps=comps, track=w.track)
        run = C.load_run(path)
        se = C.series(run, "nucleus", "F/F0 GFP")
        M = w.track["meas"]["nucleus"]
        ok("B4 saved, loaded again, opened in Compare: the parts and the times are kept; the "
           "measured values are the window's own",
           run.parts == [(1, 10.0), (5, 60.0)] and np.array_equal(se.x, want)
           and np.array_equal(run.meas["nucleus"].mean, M.mean), se.x)
        sm = roifile.read_summary(path)
        ok("B4 the saved file reads as a normal run (summary, 12 timepoints)",
           bool(sm) and sm["n_timepoints"] == 12 and sm["tracked"])
        w._dirty = False
    finally:
        w._dirty = False
        w.close()
        pump(0.3)
    w1 = window("one step movie", np.arange(12) * 30.0 + np.array([0.0] * 8 + [9.0] * 4))
    try:
        state = w1._roi_state("saved")[0]
        ok("B4 a movie with ONE time step (one late timepoint): its saved state holds no new "
           "field - exactly the 4.3 keys",
           w1.exp.parts == [] and sorted(state["exp"]) == sorted(
               ["um_per_px", "seconds_per_frame", "n_timepoints", "width", "height", "channels",
                "bit_depth"]) and state["exp"]["seconds_per_frame"] == 30.0,
           sorted(state["exp"]))
        b0 = int(w1.q_base.value()) - 1
        w1._update_next()
        ok("B4 ... and nothing is said about time steps; the axis is (i - baseline) x 30 s",
           "time step" not in w1.flow.hint()
           and np.array_equal(w1.exp.time_axis(12, b0)[0], (np.arange(12.0) - b0) * 30.0 / 60.0),
           w1.flow.hint())
    finally:
        w1._dirty = False
        w1.close()
        pump(0.3)


# ----------------------------------------------------------------- C
def part_c():
    print("\n--- C) the start window")
    from peterpiper import users
    from peterpiper.gui import setup as SU
    e = exp_two()
    ok("C a movie with several time steps needs no look before it is analysed (a queue goes "
       "on); a pause of more than twice its step still does",
       SU.metadata_problems(FakeMovie("x", stamps_two()), e) == [] and any(
           "vary" in p and "instead of 60 s" in p for p in SU.metadata_problems(
               FakeMovie("x", stamps_two()),
               Experiment(n_timepoints=T2, seconds_per_frame=10.0, um_per_px=0.5,
                          parts=[(1, 10.0), (10, 60.0)], frame_gaps=[(20, 3600.0)]))))
    if "Test User" not in users.all_users():
        users.add_user("Test User")
    users.activate("Test User")
    mv = OUT / "movies"
    mv.mkdir(parents=True, exist_ok=True)
    stamps = {"two steps.nd2": stamps_two(), "one step.nd2": np.arange(T2) * 30.0}
    for n in stamps:
        (mv / n).write_bytes(b"not a real nd2 " * 10)
    SU.open_source = lambda path, position=0: FakeMovie(path, stamps[Path(path).name],
                                                        spf=40.0 if "two" in Path(path).name
                                                        else 30.0)
    TH.apply(APP, "midnight", 10.0)
    d = SU.SetupDialog()
    d.resize(1366, 740)
    d.show()
    pump(0.3)
    d._load(str(mv / "two steps.nd2"))
    pump(0.5)
    text = ("This movie changes its time step: timepoints 1-10 every 10 s, 11-30 every 60 s. "
            "Every time (graphs, half-times, slopes, every file) uses these steps.")
    ok("C the parts in plain words, calm (no warning colour), with a hover that explains",
       d.lbl_gaps.isVisible() and d.lbl_gaps.text().startswith(text)
       and "20 → 21: 75 s instead of 60 s" in d.lbl_gaps.text()
       and d.lbl_gaps.property("role") != "warn" and "sum of the steps" in d.lbl_gaps.toolTip()
       and "not right" not in d.lbl_gaps.text(), d.lbl_gaps.text())
    ok("C the interval box shows the first step and cannot be changed; its hover says why",
       not d.sp_int.isEnabled() and d.sp_int.value() == 10.0 and d.sp_um.isEnabled()
       and "cannot be changed" in d.sp_int.toolTip(), (d.sp_int.isEnabled(), d.sp_int.value()))
    ok("C the movie line: the real total (21.5 min; 29 x 10 s would be 4.83)",
       "21.5 min total" in d.lbl_info.text(), d.lbl_info.text())
    shot = SHOTS / "v44_start_time_steps.png"
    d.grab().save(str(shot))
    ok(f"C screenshot {shot.name}", shot.exists())
    d._accept()
    exp = d.result_tuple[1] if d.result() == QDialog.Accepted else None
    ok("C Start: the experiment keeps the movie's parts",
       exp is not None and exp.parts == [(1, 10.0), (10, 60.0)]
       and exp.seconds_per_frame == 10.0 and exp.time_parts() == exp.parts)
    d.source.close()
    d = SU.SetupDialog()
    d.resize(1366, 740)
    d.show()
    pump(0.3)
    d._load(str(mv / "two steps.nd2"))
    pump(0.3)
    d._load(str(mv / "one step.nd2"))
    pump(0.4)
    ok("C then a movie with one time step: the box works again, its hover is the usual one, "
       "no note", d.sp_int.isEnabled() and d.sp_int.value() == 30.0
       and "as you planned them" in d.sp_int.toolTip() and not d.lbl_gaps.isVisible()
       and "14.5 min total" in d.lbl_info.text(), d.lbl_info.text())
    d.sp_int.setValue(20.0)
    pump(0.1)
    ok("C ... typing another interval is used, as before", "9.67 min total" in d.lbl_info.text())
    d._accept()
    ok("C ... Start: one interval, no parts", d.result() == QDialog.Accepted
       and d.result_tuple[1].seconds_per_frame == 20.0 and d.result_tuple[1].parts == []
       and d.result_tuple[1].time_parts() == [])
    d.source.close()


def main() -> int:
    t0 = time.time()
    for part in (part_a, part_b_parts, part_b_times, part_b_kinetics, part_b_window, part_c):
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
