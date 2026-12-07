"""
PeterPiper 4.0 graph builder - the engine (no Qt): "Y vs X (vs Z)" of any per-cell
quantity, per run and across runs.

RunData
    One tracked movie, light: its Measurements per compartment (the export's own
    numbers), which cells are drawn (live) and included per compartment, the
    baseline timepoint, the frame interval, the pixel size, the condition (cell
    line, celllines.py). Made from a live tracking result (from_track) or from a
    saved run that Compare loads (from_run / load_rundata).

Quantity  = compartment (or two: 'nucleus' / 'cytoplasm' = their ratio, per cell)
          + channel (or a channel ratio 'A/B')
          + measure:
              mean     mean intensity, background-subtracted (= the export's
                       BgSub_ / 'Intensity' numbers)
              total    summed total intensity = (ROI mean - background) x ROI
                       area in px (= Compare's 'Sum intensity'; the Excel Sum_
                       sheet is the RAW pixel sum, before background)
              raw      raw ROI mean (no background subtracted)
              ff0      F/F0 (the export's dFF_; 4.1: every cell kept, dim ones too)
              ratio    A/B of background-subtracted means (the export's R_)
              rr0      R/R0 (the export's dRR_)
              xbg      'x background' = raw ROI mean / background mean
              area     ROI area in um2 (px when the pixel size is not known)
          + time:
              trace    the full trace (one value per timepoint)
              at       at one time (t1)
              end      at the last timepoint
              mean / max / min / auc / slope   over t1..t2 (whole movie when not
                       given; slope = least-squares line, plots.drift_slopes - the
                       kinetics / drift add-on)
          Times: unit 'tp' = timepoints FROM THE BASELINE (T=0 is the baseline,
          as on the graphs' time axis; T=-3 is three frames before it), 'min' =
          minutes from the baseline, 'frame' = the movie's own 1-based frame
          number (as the app's 'T5' labels and the drift window).

GraphSpec = Y vs X (None = Time) with an optional Z (colour, or bins: equal
count / equal width / your own cut-offs), X bins (mean Y per X bin), filters
(removable conditions), included cells only (default), error (SD / SEM / 95% CI),
per-cell points, log axes, correlation, how runs are split (pool / run /
condition / group), and the drift-correction add-on (off by default). 4.5: split
'group' with sub = True is one line per SUB-experiment (RunData.subgroup) instead of
one per experiment (RunData.group, which pools every movie inside the experiment).

Shape rules (compute()):
    X = Time                 'traces'   each cell's trace; mean +/- error per group
                                        (group = run / condition / Z bin ...)
    scalar vs scalar         'scatter'  one point per cell; Z colours or bins;
                                        X bins -> mean Y per bin; Pearson / Spearman
    trace vs trace           'pairs'    every (cell, timepoint) point coloured by
                                        time (or by Z), or per-cell trajectories;
                                        group means as a trajectory
    trace next to a scalar   the trace takes the scalar's time ('mCherry at T=30
                             vs F/F0 GFP' -> both at T=30); with no time given it
                             is taken at the last timepoint (the notes say so)
    Z a trace (colour/bins of whole cells) -> taken at Y's / X's time, else at the
                             baseline (T=0)

Every number comes from compare / plots (the export's own arithmetic), so a value
here equals the export's value for the same cell.
"""
from __future__ import annotations

import csv
import io
import json
import math
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from .measure import Measurements

COMPS = ("nucleus", "cytoplasm", "cell", "mito")
COMP_ADJ = {"nucleus": "nuclear", "cytoplasm": "cytoplasmic", "cell": "whole cell",
            "mito": "mitochondrial"}
COMP_NOUN = {"nucleus": "Nucleus", "cytoplasm": "Cytoplasm", "cell": "Whole cell",
             "mito": "Mitochondria"}
# measure key: (label for menus, channels it needs: 0 / 1 / 2)
MEASURES = {"mean": ("Mean intensity", 1), "total": ("Summed total intensity", 1),
            "ff0": ("F/F0", 1), "rr0": ("R/R0", 2), "ratio": ("Ratio", 2),
            "xbg": ("x background", 1), "raw": ("Raw mean (no bg)", 1), "area": ("Area", 0)}
MEASURE_TIPS = {
    "mean": "The ROI's mean brightness minus the background (camera counts) - the export's "
            "'Intensity' / BgSub numbers. Shows how much of the protein is there per pixel.",
    "total": "Summed total intensity: (ROI mean - background) x the ROI's area in pixels - the "
             "whole amount of signal in the ROI (e.g. DNA content with DAPI).",
    "ff0": "F/F0: the background-subtracted intensity divided by its value at the baseline "
           "timepoint, per cell (1 = no change).",
    "rr0": "R/R0: the ratio of two channels divided by its value at the baseline timepoint, "
           "per cell (1 = no change). For ratiometric sensors.",
    "ratio": "Channel A / channel B (both background-subtracted), not normalised.",
    "xbg": "x background: the ROI's raw mean divided by the background's mean (2 = twice as "
           "bright as the background). Tells you how far above the background a cell is.",
    "raw": "The ROI's mean as recorded, background NOT subtracted (for checking).",
    "area": "The ROI's area in um2 (pixels when the pixel size is not known).",
}
TIMES = {"trace": "full trace", "at": "at a time", "end": "at the last timepoint",
         "mean": "mean over", "max": "max over", "min": "min over",
         "auc": "area under curve", "slope": "slope over"}
TIME_TIPS = {
    "trace": "Every timepoint (a trace). Against Time: the usual time course.",
    "at": "One number per cell at one time. T=0 is the baseline, T=5 five timepoints after it; "
          "'min' = minutes from the baseline; 'frame' = the movie's own frame number.",
    "end": "One number per cell: its value at the last timepoint.",
    "mean": "One number per cell: the mean over a window of time (the whole movie if no "
            "window is set).",
    "max": "One number per cell: its highest value (in the window).",
    "min": "One number per cell: its lowest value (in the window).",
    "auc": "One number per cell: the area under its curve (trapezoids, x in minutes when the "
           "frame interval is known, else in timepoints).",
    "slope": "One number per cell: the slope of a straight line fitted through the window "
             "(per minute, or per timepoint) - the kinetics / drift add-on.",
}
UNITS = ("tp", "min", "frame")
WINDOW_TIMES = ("mean", "max", "min", "auc", "slope")
ERRORS = ("SD", "SEM", "95% CI", "none")
SPLITS = ("pool", "run", "condition", "group")
DEFAULT_SLOPE = (2, 9)            # frames: Settings.drift_from / drift_to defaults
GROUP_PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000")
# viridis, cut before its palest yellow (dots must be seen on the white plot)
_RAMP = ((0.0, (68, 1, 84)), (0.15, (71, 44, 122)), (0.3, (59, 81, 139)),
         (0.45, (44, 113, 142)), (0.6, (33, 144, 141)), (0.75, (39, 173, 129)),
         (0.88, (92, 200, 99)), (1.0, (170, 220, 50)))


class QuantityError(ValueError):
    """A quantity this run cannot make (plain words)."""


# ===================================================================== quantities
@dataclass(frozen=True)
class Quantity:
    comp: str = "nucleus"
    chan: str = ""                 # 'GFP' or 'Cy5/GFP' (ratio / R/R0)
    measure: str = "mean"
    time: str = "trace"
    t1: Optional[float] = None
    t2: Optional[float] = None
    unit: str = "tp"               # 'tp' (from the baseline) | 'min' | 'frame'
    comp2: str = ""                # '' or a second compartment: comp / comp2 per cell

    @property
    def is_trace(self) -> bool:
        return self.time == "trace"

    def channels(self) -> List[str]:
        return [c for c in str(self.chan).split("/") if c] if self.chan else []

    def comps(self) -> List[str]:
        return [self.comp] + ([self.comp2] if self.comp2 else [])

    def base(self) -> "Quantity":
        """The same quantity as a full trace (the cache key)."""
        return replace(self, time="trace", t1=None, t2=None, unit="tp")

    def with_time_of(self, other: "Quantity") -> "Quantity":
        return replace(self, time=other.time, t1=other.t1, t2=other.t2, unit=other.unit)

    def what(self) -> str:
        """'R/R0 Cy5/GFP' / 'Summed total intensity DAPI' / 'Area'."""
        m = MEASURES.get(self.measure, (self.measure, 1))[0]
        if self.measure == "area":
            return "Area"
        if self.measure == "xbg":
            return f"{self.chan} x background"
        return f"{m} {self.chan}".strip()

    def short(self) -> str:
        """'summed DAPI', 'R/R0 Cy5/GFP', 'area' - legends."""
        if self.measure == "area":
            return "area"
        m = {"mean": "", "total": "summed ", "ff0": "F/F0 ", "rr0": "R/R0 ",
             "ratio": "ratio ", "xbg": "x bg ", "raw": "raw "}.get(self.measure, "")
        return (f"{m}{self.chan}" if self.measure != "xbg" else f"{self.chan} x bg").strip()

    def where(self) -> str:
        if self.comp2:
            return f"{COMP_NOUN.get(self.comp, self.comp)} / {COMP_ADJ.get(self.comp2, self.comp2)}"
        return COMP_NOUN.get(self.comp, self.comp)

    def label(self) -> str:
        """Axis title: 'R/R0 Cy5/GFP - Nucleus, at T=30'."""
        t = time_text(self)
        return f"{self.what()} - {self.where()}" + (f", {t}" if t else "")

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("comp", "chan", "measure", "time", "t1", "t2",
                                              "unit", "comp2")}

    @staticmethod
    def from_dict(d) -> Optional["Quantity"]:
        if not isinstance(d, dict) or not d.get("comp"):
            return None
        f = lambda v: None if v is None else float(v)          # noqa: E731
        return Quantity(comp=str(d["comp"]), chan=str(d.get("chan") or ""),
                        measure=str(d.get("measure") or "mean"),
                        time=str(d.get("time") or "trace"), t1=f(d.get("t1")),
                        t2=f(d.get("t2")), unit=str(d.get("unit") or "tp"),
                        comp2=str(d.get("comp2") or ""))


def _num(v: float) -> str:
    return f"{float(v):g}"


def t_text(v: float, unit: str) -> str:
    if unit == "min":
        return f"{_num(v)} min"
    if unit == "frame":
        return f"frame {_num(v)}"
    return f"T={_num(v)}"


def range_text(a: Optional[float], b: Optional[float], unit: str) -> str:
    if a is None and b is None:
        return ""
    if unit == "min":
        return f"{_num(a if a is not None else 0)}-{_num(b) if b is not None else 'end'} min"
    if unit == "frame":
        return f"frames {_num(a if a is not None else 1)}-{_num(b) if b is not None else 'end'}"
    return f"T={_num(a if a is not None else 0)}..{_num(b) if b is not None else 'end'}"


def time_text(q: Quantity) -> str:
    """'at T=30', 'at the end', 'max over T=0..30', 'slope over frames 2-9', '' (trace)."""
    if q.time == "trace":
        return ""
    if q.time == "end":
        return "at the end"
    if q.time == "at":
        if q.t1 is None or (q.unit == "tp" and q.t1 == 0):
            return "at baseline" if q.t1 is None or q.unit == "tp" else ""
        return "at " + t_text(q.t1, q.unit)
    word = {"mean": "mean", "max": "max", "min": "min", "auc": "AUC", "slope": "slope"}[q.time]
    r = range_text(q.t1, q.t2, q.unit)
    return f"{word} over {r}" if r else word


# ======================================================================== runs
@dataclass
class RunData:
    """One tracked movie (see the module text). Arrays are indexed by cell
    column k (PeterPiper's cell numbering: the same k in every compartment)."""
    name: str
    meas: Dict[str, Measurements]
    included: Dict[str, np.ndarray]
    live: Dict[str, np.ndarray]
    baseline: int = 1                       # 1-based
    seconds_per_frame: float = 0.0
    um_per_px: float = 0.0
    condition: str = ""
    group: str = ""
    key: str = ""
    path: str = ""
    nd2: str = ""
    # 4.4: [(first timepoint, time step in s), ...] of a movie whose time step changes
    # part-way (config.find_parts); [] = one time step (seconds_per_frame), as before
    parts: List[tuple] = field(default_factory=list)
    # 4.5 sub-experiments (Compare): group = the movie's top experiment; subgroup = the
    # name of its line when there is one line per sub-experiment ('' = as group);
    # subkey = the sub-experiment it is in, as stored ('' = in none) - for the rules
    subgroup: str = ""
    subkey: str = ""
    _cache: dict = field(default_factory=dict, repr=False)

    # ---------------------------------------------------------------- shape
    @property
    def comps(self) -> List[str]:
        return [c for c in COMPS if c in self.meas] + [c for c in self.meas if c not in COMPS]

    @property
    def channels(self) -> List[str]:
        out: List[str] = []
        for c in self.comps:
            out += [ch for ch in self.meas[c].channels if ch not in out]
        return out

    @property
    def n_t(self) -> int:
        return max((M.n_timepoints for M in self.meas.values()), default=0)

    @property
    def n_cells(self) -> int:
        return max((M.n_cells for M in self.meas.values()), default=0)

    @property
    def b0(self) -> int:
        return int(np.clip(int(self.baseline) - 1, 0, max(0, self.n_t - 1)))

    @property
    def minutes(self) -> bool:
        return self.seconds_per_frame > 0

    def time_parts(self) -> List[tuple]:
        """4.4: the parts when the movie has several time steps, else []."""
        from .config import clean_parts
        return clean_parts(self.parts) if self.minutes else []

    @property
    def time(self) -> np.ndarray:
        """Time from the baseline: minutes when the frame interval is known, else timepoints.
        4.4: a movie with several time steps: the sum of its steps."""
        p = self.time_parts()
        if p:
            from .config import part_minutes
            return part_minutes(p, self.n_t, self.b0)
        steps = np.arange(self.n_t, dtype=float) - self.b0
        return steps * self.seconds_per_frame / 60.0 if self.minutes else steps

    def _at_minutes(self, v: float) -> int:
        """The 0-based timepoint at v minutes from the baseline (may be outside the
        movie). 4.4: several time steps: the nearest timepoint on the real time axis."""
        p = self.time_parts()
        if p:
            from .config import part_index
            return part_index(p, self.n_t, self.b0, v)
        return self.b0 + int(round(v * 60.0 / self.seconds_per_frame))

    @property
    def time_label(self) -> str:
        return "Time from baseline (min)" if self.minutes else "Timepoints from baseline"

    # the brief's light arrays (views of the export's Measurements)
    def mean(self, comp: str) -> np.ndarray:            # (T, C, N) raw ROI means
        return self.meas[comp].mean

    def total(self, comp: str) -> np.ndarray:           # (T, C, N) background-subtracted sums
        M = self.meas[comp]
        return M.bg_subtracted() * np.asarray(M.area_px, float)[:, None, :]

    def area(self, comp: str) -> np.ndarray:            # (T, N)
        return np.asarray(self.meas[comp].area_px, float)

    def background(self, comp: str) -> np.ndarray:      # (T, C)
        return self.meas[comp].background

    def mask(self, comp: str, included_only: bool = True) -> np.ndarray:
        N = self.n_cells
        src = self.included if included_only else self.live
        m = np.zeros(N, bool)
        v = np.asarray(src.get(comp, np.zeros(0, bool)), bool)
        m[:min(N, len(v))] = v[:N]
        return m

    # ---------------------------------------------------------------- times
    def index(self, v: Optional[float], unit: str) -> Optional[int]:
        """0-based timepoint for a time (see the module text); None when outside the movie."""
        if v is None:
            return None
        if unit == "frame":
            i = int(round(v)) - 1
        elif unit == "min" and self.minutes:
            i = self._at_minutes(v)
        else:
            i = self.b0 + int(round(v))
        return i if 0 <= i < self.n_t else None

    def window(self, q: Quantity) -> Tuple[int, int]:
        T = self.n_t
        if q.time == "slope" and q.t1 is None and q.t2 is None:
            a, b = DEFAULT_SLOPE
            return max(0, min(a, T) - 1), max(0, min(b, T) - 1)

        def clip(v, default):
            if v is None:
                return default
            if q.unit == "frame":
                i = int(round(v)) - 1
            elif q.unit == "min" and self.minutes:
                i = self._at_minutes(v)
            else:
                i = self.b0 + int(round(v))
            return int(np.clip(i, 0, T - 1))
        i1, i2 = clip(q.t1, 0), clip(q.t2, T - 1)
        return (i1, i2) if i1 <= i2 else (i2, i1)

    # ---------------------------------------------------------------- makers
    @staticmethod
    def from_track(track: dict, exp, excl: Optional[Dict[str, Iterable[int]]] = None,
                   baseline_t: int = 1, cells: Optional[Sequence[dict]] = None,
                   name: str = "", condition: Optional[str] = None, key: str = "",
                   group: str = "") -> "RunData":
        """From the analysis window's live result: track = manual.track_cells' dict
        (track['meas'] = {comp: Measurements}), exp = the Experiment (channels,
        seconds_per_frame, um_per_px, nd2_path), excl = {comp: excluded cell
        indices}, baseline_t = the 1-based baseline, cells = the window's cell
        list (cell k has comp c when c in cells[k]; None = every column)."""
        meas = {c: M for c, M in (track.get("meas") or {}).items() if M is not None}
        excl = excl or {}
        live, inc = {}, {}
        for c, M in meas.items():
            N = M.n_cells
            if cells is not None:
                lv = np.array([k < len(cells) and isinstance(cells[k], dict) and c in cells[k]
                               for k in range(N)], bool)
            else:
                lv = np.ones(N, bool)
            out = np.zeros(N, bool)
            for k in excl.get(c, ()) or ():
                if 0 <= int(k) < N:
                    out[int(k)] = True
            live[c], inc[c] = lv, lv & ~out
        nd2 = str(getattr(exp, "nd2_path", "") or "")
        nm = name or (Path(nd2).stem if nd2 else "this movie")
        return RunData(name=nm, meas=meas, included=inc, live=live,
                       baseline=int(baseline_t or 1),
                       seconds_per_frame=float(getattr(exp, "seconds_per_frame", 0) or 0),
                       um_per_px=float(getattr(exp, "um_per_px", 0) or 0),
                       condition=_condition(nm) if condition is None else str(condition),
                       group=group, key=key or nd2 or nm, path="", nd2=Path(nd2).name,
                       parts=list(exp.time_parts()) if hasattr(exp, "time_parts") else [])

    @staticmethod
    def from_run(run, condition: Optional[str] = None, group: str = "",
                 label: str = "") -> "RunData":
        """From a compare.Run (a saved run file, as Compare loads it)."""
        live, inc = {}, {}
        for c, M in run.meas.items():
            N = M.n_cells
            a = np.asarray(M.area_px, float)
            lv = np.isfinite(a).any(axis=0) & (np.nan_to_num(a) > 0).any(axis=0) \
                if a.size else np.zeros(N, bool)
            m = np.zeros(N, bool)
            for k in run.included.get(c, []) or []:
                if 0 <= int(k) < N:
                    m[int(k)] = True
            live[c], inc[c] = lv | m, m
        nm = label or run.label
        return RunData(name=nm, meas=dict(run.meas), included=inc, live=live,
                       baseline=int(run.baseline), seconds_per_frame=float(run.seconds_per_frame),
                       um_per_px=float(getattr(run, "um_per_px", 0) or 0),
                       condition=_condition(run.nd2 or nm) if condition is None else condition,
                       group=group, key=str(run.path), path=str(run.path), nd2=run.nd2,
                       parts=list(getattr(run, "parts", None) or []))


def load_rundata(path, condition: Optional[str] = None) -> RunData:
    """A saved run file (.npz) -> RunData (compare.load_run; ValueError in plain words).
    File I/O: call it in a background job."""
    from .compare import load_run
    return RunData.from_run(load_run(path), condition=condition)


def common_options(runs: Sequence[RunData]) -> Tuple[List[str], List[str]]:
    """4.2: (compartments, channels) that EVERY run has - the only choices offered, so
    a graph never asks a movie for something it does not have. Channel order: the
    first run's."""
    runs = [r for r in runs if r is not None]
    if not runs:
        return [], []
    comps = [c for c in COMPS if all(c in r.meas for r in runs)]
    have = [set(r.channels) for r in runs[1:]]
    chans = [c for c in runs[0].channels if all(c in h for h in have)]
    return comps, chans


def fit_quantity(q: Quantity, comps: Sequence[str], chans: Sequence[str],
                 n_runs: int = 2, known: Optional[Sequence[str]] = None
                 ) -> Tuple[Quantity, List[str]]:
    """q with every compartment / channel switched to one of the offered ones (comps,
    chans), and a short note per switch. Nothing to switch to: q unchanged.
    known (4.4): the channels at least ONE movie has - a channel that no movie has
    (a view left from other movies, or the first view before any movie was read) is
    switched without a note: 'Not every movie has GFP' would be wrong and nobody
    chose it for these movies."""
    notes: List[str] = []
    who = "This movie has no" if n_runs <= 1 else "Not every movie has"
    if comps and q.comp not in comps:
        new = comps[0]
        notes.append(f"{who} {COMP_ADJ.get(q.comp, q.comp)} ROIs - showing "
                     f"{COMP_ADJ.get(new, new)}.")
        q = replace(q, comp=new)
    if q.comp2 and (q.comp2 not in comps or q.comp2 == q.comp):
        notes.append(f"{who} {COMP_ADJ.get(q.comp2, q.comp2)} ROIs - showing "
                     f"{COMP_ADJ.get(q.comp, q.comp)} only.")
        q = replace(q, comp2="")
    chs = q.channels()
    if chans and chs and any(c not in chans for c in chs):
        out: List[str] = []
        for c in chs:
            if c in chans and c not in out:
                out.append(c)
                continue
            new = next((v for v in chans if v not in out and v not in chs), None) or \
                next((v for v in chans if v not in out), chans[0])
            if known is None or c in known:
                notes.append(f"{who} {c} - showing {new}.")
            out.append(new)
        q = replace(q, chan="/".join(out))
    return q, notes


def fit_spec(spec: "GraphSpec", comps: Sequence[str], chans: Sequence[str],
             n_runs: int = 2, known: Optional[Sequence[str]] = None
             ) -> Tuple["GraphSpec", List[str]]:
    """spec with Y, X, Z and the value conditions moved onto offered compartments /
    channels (fit_quantity); the notes say what was switched (each once)."""
    notes: List[str] = []

    def fit(q):
        if q is None:
            return None
        q2, n = fit_quantity(q, comps, chans, n_runs, known)
        notes.extend(m for m in n if m not in notes)
        return q2
    fl = tuple(replace(f, q=fit(f.q)) if f.q is not None else f for f in spec.filters)
    out = replace(spec, y=fit(spec.y), x=fit(spec.x), z=fit(spec.z), filters=fl)
    return (spec if out == spec else out), notes


def _condition(name: str) -> str:
    try:
        from .celllines import match
        cl = match(name)
        return cl.name if cl else ""
    except Exception:                                          # noqa: BLE001
        return ""


# ================================================================= arithmetic
def _pad(a: np.ndarray, T: int, N: int) -> np.ndarray:
    a = np.asarray(a, float)
    if a.shape == (T, N):
        return a
    out = np.full((T, N), np.nan)
    out[:min(T, a.shape[0]), :min(N, a.shape[1])] = a[:T, :N]
    return out


def _chan(M: Measurements, name: str, comp: str) -> int:
    low = [c.lower() for c in M.channels]
    if name.lower() in low:
        return low.index(name.lower())
    raise QuantityError(f"The {COMP_ADJ.get(comp, comp)} ROIs have no channel '{name}' "
                        f"(they have {', '.join(M.channels)}).")


def _one_comp(run: RunData, comp: str, chan: str, measure: str) -> np.ndarray:
    """(T, N) of one compartment, the export's arithmetic (see the module text)."""
    if comp not in run.meas:
        raise QuantityError(f"This run has no {COMP_ADJ.get(comp, comp)} ROIs "
                            f"(it has {', '.join(COMP_ADJ.get(c, c) for c in run.comps)}).")
    M = run.meas[comp]
    b0 = int(np.clip(run.b0, 0, M.n_timepoints - 1))     # 4.1: every value kept
    with np.errstate(divide="ignore", invalid="ignore"):
        if measure == "area":
            um = float(run.um_per_px or 0)
            return np.asarray(M.area_px, float) * (um * um if um > 0 else 1.0)
        chs = [c for c in chan.split("/") if c]
        if measure in ("ratio", "rr0"):
            if len(chs) != 2:
                raise QuantityError(f"{MEASURES[measure][0]} needs two channels, e.g. "
                                    f"{'/'.join(M.channels[:2])}.")
            a, b = _chan(M, chs[0], comp), _chan(M, chs[1], comp)
            if a == b:
                raise QuantityError("A ratio needs two different channels.")
            return M.ratio(a, b) if measure == "ratio" else M.rr0(a, b, b0)
        if len(chs) != 1:
            raise QuantityError(f"{MEASURES.get(measure, (measure,))[0]} is of one channel "
                                f"(not '{chan}').")
        c = _chan(M, chs[0], comp)
        if measure == "mean":
            return M.bg_subtracted()[:, c, :]
        if measure == "raw":
            return np.asarray(M.mean[:, c, :], float)
        if measure == "total":
            return M.bg_subtracted()[:, c, :] * np.asarray(M.area_px, float)
        if measure == "ff0":
            return M.ff0(c, b0)
        if measure == "xbg":
            r = np.asarray(M.mean[:, c, :], float) / np.asarray(M.background[:, c], float)[:, None]
            return np.where(np.isfinite(r), r, np.nan)
    raise QuantityError(f"Unknown measure '{measure}'.")


def trace(run: RunData, q: Quantity, drift: Optional[Tuple[int, int]] = None) -> np.ndarray:
    """(T, N) full trace of q's measure (cached per run). drift = (frame a, frame b):
    the drift-correction add-on - each cell's straight-line slope through frames
    a..b is taken out: y - slope x (t - t_baseline). Area is never corrected."""
    key = (q.base(), drift if q.measure != "area" else None)
    hit = run._cache.get(key)
    if hit is not None:
        return hit
    T, N = run.n_t, run.n_cells
    if q.comp2:
        if q.measure in ("ratio", "rr0"):
            raise QuantityError("A compartment ratio (e.g. nuclear/cytoplasmic) is of one "
                                "channel - not of a channel ratio.")
        base = "mean" if q.measure == "ff0" else q.measure
        with np.errstate(divide="ignore", invalid="ignore"):
            r = _pad(_one_comp(run, q.comp, q.chan, base), T, N) / \
                _pad(_one_comp(run, q.comp2, q.chan, base), T, N)
        r = np.where(np.isfinite(r), r, np.nan)
        out = Measurements.fold_change(r, run.b0) if q.measure == "ff0" else r
    else:
        out = _pad(_one_comp(run, q.comp, q.chan, q.measure), T, N)
    if drift and q.measure != "area":
        from .plots import drift_slopes
        a, b = int(drift[0]), int(drift[1])
        a, b = max(1, min(a, T)), max(1, min(b, T))
        x = run.time
        sl = drift_slopes(out, x, min(a, b), max(a, b))
        out = out - np.nan_to_num(sl)[None, :] * (x - x[run.b0])[:, None]
    out.setflags(write=False)
    run._cache[key] = out
    if len(run._cache) > 64:                       # keep it light
        run._cache.pop(next(iter(run._cache)))
    return out


def reduce(run: RunData, q: Quantity, tr: np.ndarray) -> np.ndarray:
    """(N,) one number per cell for q's time choice (NaN where there is none)."""
    T, N = tr.shape
    if q.time == "trace":
        raise ValueError("a trace has no single value")
    if q.time in ("at", "end"):
        i = T - 1 if q.time == "end" else (run.b0 if q.t1 is None else run.index(q.t1, q.unit))
        return np.full(N, np.nan) if i is None else np.array(tr[i], float)
    i1, i2 = run.window(q)
    w = np.asarray(tr[i1:i2 + 1], float)
    if q.time == "slope":
        from .plots import drift_slopes
        return drift_slopes(tr, run.time, i1 + 1, i2 + 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            if q.time == "mean":
                return np.nanmean(w, axis=0) if len(w) else np.full(N, np.nan)
            if q.time == "max":
                return np.nanmax(w, axis=0) if len(w) else np.full(N, np.nan)
            if q.time == "min":
                return np.nanmin(w, axis=0) if len(w) else np.full(N, np.nan)
    if q.time == "auc":
        x = run.time[i1:i2 + 1]
        out = np.full(N, np.nan)
        for k in range(N):
            ok = np.isfinite(w[:, k])
            if ok.sum() >= 2:
                xs, ys = x[ok], w[ok, k]
                out[k] = float(np.sum((xs[1:] - xs[:-1]) * (ys[1:] + ys[:-1]) / 2.0))
        return out
    raise ValueError(f"unknown time '{q.time}'")


def values(run: RunData, q: Quantity, drift=None) -> np.ndarray:
    """(T, N) for a trace quantity, (N,) for a one-number-per-cell quantity."""
    tr = trace(run, q, drift)
    return tr if q.is_trace else reduce(run, q, tr)


# ===================================================================== spec
@dataclass(frozen=True)
class BinSpec:
    kind: str = "count"            # 'count' (equal number of cells) | 'width' | 'custom'
    n: int = 3
    cuts: Tuple[float, ...] = ()   # 'custom': the cut-offs between bins

    def to_dict(self) -> dict:
        return {"kind": self.kind, "n": int(self.n), "cuts": [float(c) for c in self.cuts]}

    @staticmethod
    def from_dict(d) -> "BinSpec":
        if not isinstance(d, dict):
            return BinSpec()
        return BinSpec(kind=str(d.get("kind") or "count"), n=max(1, int(d.get("n") or 3)),
                       cuts=tuple(float(c) for c in (d.get("cuts") or ())))


VALUE_OPS = (">", ">=", "<", "<=", "between", "outside", "top", "bottom")
TEXT_KINDS = ("condition", "run", "group")


def percent_cut(v: np.ndarray, op: str, pct: float) -> float:
    """The value that keeps the top (op 'top') or bottom pct % of the finite values v:
    k = ceil(n x pct / 100) cells; 'top' keeps v >= the k-th highest, 'bottom' keeps
    v <= the k-th lowest (ties keep a few more). NaN when there is nothing to keep."""
    f = np.sort(np.asarray(v, float)[np.isfinite(np.asarray(v, float))])
    n = len(f)
    k = int(math.ceil(n * max(0.0, min(100.0, float(pct))) / 100.0 - 1e-9))
    if n == 0 or k <= 0:
        return math.nan
    return float(f[n - k]) if op == "top" else float(f[k - 1])


@dataclass(frozen=True)
class Filter:
    """A removable condition. kind 'value': q (one number per cell) op a [b]
    (op 'top' / 'bottom': a = the percent of the cells kept, highest / lowest q);
    'condition' / 'run' / 'group': text must equal (case-insensitive) the run's
    (op '!=': must not)."""
    kind: str = "value"
    q: Optional[Quantity] = None
    op: str = ">"                   # > >= < <= between outside top bottom ; text: = !=
    a: float = 0.0
    b: float = 0.0
    text: str = ""
    on: bool = True

    def __post_init__(self) -> None:
        # text kinds: '=' or '!=' only (4.0 saved them with the default op '>')
        if self.kind in TEXT_KINDS and self.op != "!=":
            object.__setattr__(self, "op", "=")

    def scalar_q(self) -> Optional[Quantity]:
        if self.q is None:
            return None
        return replace(self.q, time="at", t1=0.0, unit="tp") if self.q.is_trace else self.q

    def keep(self, v: np.ndarray, cut: Optional[float] = None) -> np.ndarray:
        """Which values pass. 'top' / 'bottom': cut = percent_cut() over the cells
        the condition is given (all runs together); None = over v itself."""
        v = np.asarray(v, float)
        with np.errstate(invalid="ignore"):
            if self.op in ("top", "bottom"):
                c = percent_cut(v, self.op, self.a) if cut is None else cut
                if not np.isfinite(c):
                    return np.zeros(v.shape, bool)
                return v >= c if self.op == "top" else v <= c
            if self.op == ">":
                return v > self.a
            if self.op == ">=":
                return v >= self.a
            if self.op == "<":
                return v < self.a
            if self.op == "<=":
                return v <= self.a
            lo, hi = min(self.a, self.b), max(self.a, self.b)
            if self.op == "between":
                return (v >= lo) & (v <= hi)
            if self.op == "outside":
                return (v < lo) | (v > hi)
        return np.isfinite(v)

    def matches(self, run: "RunData") -> bool:
        """Text kinds: does the run pass ('=' / '!=' its condition / name / group)?
        4.5: a group rule takes an experiment (every movie inside it, its
        sub-experiments included) or one sub-experiment (by its stored name)."""
        have = {"condition": run.condition, "run": run.name, "group": run.group}.get(self.kind, "")
        same = str(have).strip().lower() == self.text.strip().lower()
        if not same and self.kind == "group" and getattr(run, "subkey", ""):
            same = str(run.subkey).strip().lower() == self.text.strip().lower()
        return not same if self.op == "!=" else same

    def to_dict(self) -> dict:
        return {"kind": self.kind, "q": self.q.to_dict() if self.q else None, "op": self.op,
                "a": float(self.a), "b": float(self.b), "text": self.text, "on": bool(self.on)}

    @staticmethod
    def from_dict(d) -> Optional["Filter"]:
        if not isinstance(d, dict):
            return None
        return Filter(kind=str(d.get("kind") or "value"), q=Quantity.from_dict(d.get("q")),
                      op=str(d.get("op") or ">"), a=float(d.get("a") or 0),
                      b=float(d.get("b") or 0), text=str(d.get("text") or ""),
                      on=bool(d.get("on", True)))


@dataclass(frozen=True)
class GraphSpec:
    y: Quantity
    x: Optional[Quantity] = None          # None = Time
    z: Optional[Quantity] = None
    z_mode: str = "colour"                # 'colour' | 'bins'
    z_bins: BinSpec = BinSpec()
    x_bins: Optional[BinSpec] = None      # X scalar: mean Y per X bin
    filters: Tuple[Filter, ...] = ()
    included_only: bool = True
    error: str = "SD"
    show_cells: bool = True               # per-cell traces / points
    show_mean: bool = True                # group means (traces, bins, trajectories)
    log_x: bool = False
    log_y: bool = False
    corr: str = "pearson"                 # 'pearson' | 'spearman' | 'none'
    pairs: str = "points"                 # trace vs trace: 'points' | 'trajectories'
    split: str = "pool"                   # 'pool' | 'run' | 'condition' | 'group'
    drift: Optional[Tuple[int, int]] = None   # add-on: drift correction, frames a..b
    sub: bool = False                     # 4.5: split 'group' = one line per SUB-experiment

    def to_dict(self) -> dict:
        d = {"y": self.y.to_dict(), "x": self.x.to_dict() if self.x else None,
             "z": self.z.to_dict() if self.z else None, "z_mode": self.z_mode,
             "z_bins": self.z_bins.to_dict(),
             "x_bins": self.x_bins.to_dict() if self.x_bins else None,
             "filters": [f.to_dict() for f in self.filters],
             "included_only": self.included_only, "error": self.error,
             "show_cells": self.show_cells, "show_mean": self.show_mean,
             "log_x": self.log_x, "log_y": self.log_y, "corr": self.corr,
             "pairs": self.pairs, "split": self.split,
             "drift": list(self.drift) if self.drift else None}
        if self.sub:                      # (only when used: every other graph is saved
            d["sub"] = True               # exactly as before 4.5)
        return d

    @staticmethod
    def from_dict(d) -> Optional["GraphSpec"]:
        if not isinstance(d, dict):
            return None
        y = Quantity.from_dict(d.get("y"))
        if y is None:
            return None
        dr = d.get("drift")
        return GraphSpec(
            y=y, x=Quantity.from_dict(d.get("x")), z=Quantity.from_dict(d.get("z")),
            z_mode="bins" if d.get("z_mode") == "bins" else "colour",
            z_bins=BinSpec.from_dict(d.get("z_bins")),
            x_bins=BinSpec.from_dict(d["x_bins"]) if isinstance(d.get("x_bins"), dict) else None,
            filters=tuple(f for f in (Filter.from_dict(v) for v in d.get("filters") or ())
                          if f is not None),
            included_only=bool(d.get("included_only", True)),
            error=str(d.get("error") or "SD") if d.get("error") in ERRORS else "SD",
            show_cells=bool(d.get("show_cells", True)), show_mean=bool(d.get("show_mean", True)),
            log_x=bool(d.get("log_x")), log_y=bool(d.get("log_y")),
            corr=str(d.get("corr") or "pearson"), pairs=str(d.get("pairs") or "points"),
            split=str(d.get("split") or "pool") if d.get("split") in SPLITS else "pool",
            drift=(int(dr[0]), int(dr[1])) if isinstance(dr, (list, tuple)) and len(dr) == 2
            else None,
            sub=bool(d.get("sub")) and d.get("split") == "group")


def effective(spec: GraphSpec) -> Tuple[Quantity, Optional[Quantity], Optional[Quantity], List[str]]:
    """(Y, X, Z, notes) after the shape rules (module text)."""
    y, x, z, notes = spec.y, spec.x, spec.z, []
    if x is None:
        if not y.is_trace:
            notes.append(f"Against Time, Y is its full trace ('{time_text(y)}' left out).")
            y = y.base()
    elif y.is_trace != x.is_trace:
        if y.is_trace:
            if spec.x.time != "trace":
                y = y.with_time_of(x)
                notes.append(f"Y has no time: it is taken {time_text(y)}, like X.")
        else:
            x = x.with_time_of(y)
            notes.append(f"X has no time: it is taken {time_text(x)}, like Y.")
    if z is not None and z.is_trace:
        pairs = x is not None and y.is_trace and x.is_trace
        if not pairs:
            ref = y if not y.is_trace else None
            z = z.with_time_of(ref) if ref is not None else replace(z, time="at", t1=0.0,
                                                                     unit="tp")
            notes.append(f"Z (colour / bins) needs one number per cell: taken {time_text(z)}.")
    return y, x, z, notes


def shape_of(spec: GraphSpec) -> str:
    y, x, _z, _n = effective(spec)
    if x is None:
        return "traces"
    if y.is_trace and x.is_trace:
        return "pairs"
    return "binned" if spec.x_bins is not None else "scatter"


# ===================================================================== bins
def bin_edges(v: np.ndarray, b: BinSpec) -> np.ndarray:
    """Edges (len n + 1) of the bins over the finite values v."""
    f = np.asarray(v, float)
    f = f[np.isfinite(f)]
    if b.kind == "custom" and b.cuts:
        return np.array([-np.inf] + sorted(float(c) for c in b.cuts) + [np.inf])
    n = max(1, int(b.n))
    if not len(f):
        return np.array([-np.inf, np.inf])
    lo, hi = float(f.min()), float(f.max())
    if b.kind == "width":
        e = np.linspace(lo, hi, n + 1)
    else:
        e = np.quantile(f, np.linspace(0, 1, n + 1))
    e[0], e[-1] = -np.inf, np.inf
    return e


def assign_bins(v: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """Bin index per value (-1 = no value). Each bin is [lower, upper), the last [lower, inf]."""
    v = np.asarray(v, float)
    out = np.full(v.shape, -1, int)
    ok = np.isfinite(v)
    if ok.any():
        idx = np.searchsorted(edges[1:-1], v[ok], side="right")
        out[ok] = idx
    return out


def bin_labels(edges: np.ndarray, vals: np.ndarray, counts: Sequence[int]) -> List[str]:
    f = np.asarray(vals, float)
    f = f[np.isfinite(f)]
    lo_all = float(f.min()) if len(f) else 0.0
    hi_all = float(f.max()) if len(f) else 0.0
    out = []
    for i in range(len(edges) - 1):
        a = lo_all if not np.isfinite(edges[i]) else float(edges[i])
        b = hi_all if not np.isfinite(edges[i + 1]) else float(edges[i + 1])
        out.append(f"{_short(a)} - {_short(b)} (n = {counts[i]})")
    return out


def _short(v: float) -> str:
    """4.0 integration: readable numbers - '0.12', '512', '101k', '2.82M' (not 1.01e+05)."""
    return human(v)


def human(v, digits: int = 3) -> str:
    """A number as people write it: 3 significant digits, thousands as k / M / G
    ('101k - 282k'), only tiny values in e-notation."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "?"
    if v == 0 or not np.isfinite(v):
        return f"{v:g}"
    a = abs(v)
    for div, suf in ((1e9, "G"), (1e6, "M"), (1e3, "k")):
        if a >= div * 10 or (suf != "k" and a >= div):
            return f"{v / div:.{digits}g}{suf}"
    if a >= 1e-3:
        return f"{v:.{digits}g}"
    return f"{v:.2e}"


# ================================================================ colours
def ramp(t: float) -> str:
    """Continuous colour (viridis without its pale end) for t in 0..1."""
    t = round(float(np.clip(t if np.isfinite(t) else 0.0, 0, 1)) * 128) / 128.0  # 129 shades
    return _ramp_q(t)


@lru_cache(maxsize=256)
def _ramp_q(t: float) -> str:
    for (a, ca), (b, cb) in zip(_RAMP, _RAMP[1:]):
        if t <= b:
            f = (t - a) / (b - a) if b > a else 0.0
            c = [int(round(x + (y - x) * f)) for x, y in zip(ca, cb)]
            return "#%02X%02X%02X" % tuple(c)
    return "#%02X%02X%02X" % _RAMP[-1][1]


def ramp_many(v: np.ndarray, lo: float, hi: float, log: bool = False) -> List[str]:
    v = np.asarray(v, float)
    if log:
        with np.errstate(divide="ignore", invalid="ignore"):
            v, lo, hi = np.log10(v), math.log10(lo) if lo > 0 else lo, \
                math.log10(hi) if hi > 0 else hi
    span = (hi - lo) if hi > lo else 1.0
    # 4.4: every value at once (a dot per cell per timepoint is over a million colours;
    # one ramp() call each took seconds) - the same 129 shades, value for value:
    # ramp() rounds t * 128 half-to-even exactly as np.round does
    with np.errstate(invalid="ignore"):
        t = (v - lo) / span
        t = np.where(np.isfinite(t), t, 0.0)
        q = np.round(np.clip(t, 0, 1) * 128).astype(int)
    shades = [_ramp_q(i / 128.0) for i in range(129)]
    return [shades[i] for i in q.ravel().tolist()]


def bin_colours(n: int) -> List[str]:
    if n <= 1:
        return ["#0072B2"]
    return [ramp(0.05 + 0.85 * i / (n - 1)) for i in range(n)]


def _cell_colour_fn() -> Callable[[int], str]:
    try:
        from .gui.widgets import cell_colour
        return cell_colour
    except Exception:                                          # noqa: BLE001
        return lambda k: GROUP_PALETTE[int(k) % len(GROUP_PALETTE)]


# ================================================================= results
@dataclass
class CellSeries:
    """One cell: a point (x, y scalars), a trace (x = time) or a trajectory."""
    run: str
    run_name: str
    k: int
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    t: np.ndarray                     # time of each point ('' for one point)
    colour: str
    group: str
    colours: Optional[List[str]] = None   # per point (coloured by time / Z per point)


@dataclass
class GroupSeries:
    label: str
    colour: str
    x: np.ndarray
    y: np.ndarray
    yerr: np.ndarray
    xerr: np.ndarray
    n: np.ndarray
    kind: str = "line"                # 'line' | 'marker'


@dataclass
class Result:
    shape: str
    cells: List[CellSeries] = field(default_factory=list)
    groups: List[GroupSeries] = field(default_factory=list)
    x_label: str = ""
    y_label: str = ""
    z_label: str = ""
    colour_range: Optional[Tuple[float, float]] = None
    corr: List[Tuple[str, str, float, float, int]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    error: str = ""
    n_cells: int = 0
    n_runs: int = 0
    y: Optional[Quantity] = None
    x: Optional[Quantity] = None
    z: Optional[Quantity] = None
    counts: Optional["CellCounts"] = None

    def points(self) -> Tuple[np.ndarray, np.ndarray, List[Tuple[str, str, int, float]]]:
        """Every drawn per-cell point (x, y, [(run key, run name, k, t)]) - for hover / click."""
        xs, ys, meta = [], [], []
        for c in self.cells:
            xs.append(np.asarray(c.x, float))
            ys.append(np.asarray(c.y, float))
            tt = c.t if len(c.t) == len(c.x) else np.full(len(c.x), np.nan)
            meta += [(c.run, c.run_name, c.k, float(t)) for t in tt]
        if not xs:
            return np.zeros(0), np.zeros(0), []
        return np.concatenate(xs), np.concatenate(ys), meta

    def table(self) -> List[list]:
        """The plotted numbers, one row per point (cells) - the CSV / Excel table."""
        zl = self.z_label or "Z"
        head = ["Run", "Condition / group", "Cell", "Time" if self.shape in ("traces", "pairs")
                else "", self.x_label or "X", self.y_label or "Y"] + ([zl] if self.z else [])
        head = [h for h in head if h != ""]
        rows = [head]
        timed = self.shape in ("traces", "pairs")
        for c in self.cells:
            for i in range(len(c.y)):
                r = [c.run_name, c.group, c.k + 1]
                if timed:
                    r.append(_f(c.t[i]) if i < len(c.t) else "")
                r += [_f(c.x[i]), _f(c.y[i])]
                if self.z is not None:
                    zv = c.z[i] if len(c.z) == len(c.y) else (c.z[0] if len(c.z) else np.nan)
                    r.append(_f(zv))
                rows.append(r)
        return rows

    def summary_table(self) -> List[list]:
        rows = [["Group", self.x_label or "X", "X error", self.y_label or "Y", "Y error", "n"]]
        for g in self.groups:
            for i in range(len(g.x)):
                rows.append([g.label, _f(g.x[i]), _f(g.xerr[i]) if len(g.xerr) else "",
                             _f(g.y[i]), _f(g.yerr[i]) if len(g.yerr) else "",
                             int(g.n[i]) if len(g.n) else ""])
        return rows


def _f(v) -> str:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if not np.isfinite(v) else f"{v:.6g}"


def _stats(m: np.ndarray, error: str) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(mean, error half-width, n) over axis 1 of m (rows = x positions)."""
    from . import graphstyle as GS
    if m.size == 0:
        z = np.zeros(m.shape[0])
        return np.full(m.shape[0], np.nan), z, z.astype(int)
    s = GS.describe(m)
    err = {"SD": s.sd, "SEM": s.sem, "95% CI": s.ci95}.get(error, np.zeros_like(s.mean))
    return s.mean, np.nan_to_num(np.asarray(err, float)), np.asarray(s.n, int)


def warm_up() -> None:
    """Import the statistics library (about 0.5 s the first time) - call it in a
    background thread when the builder opens, so the first graph is fast."""
    try:
        import scipy.stats                                     # noqa: F401
    except Exception:                                          # noqa: BLE001
        pass


def _corr(x: np.ndarray, y: np.ndarray, method: str) -> Tuple[float, float, int]:
    ok = np.isfinite(x) & np.isfinite(y)
    n = int(ok.sum())
    if n < 3 or np.ptp(x[ok]) == 0 or np.ptp(y[ok]) == 0:
        return float("nan"), float("nan"), n
    try:
        import sys
        if "scipy.stats" not in sys.modules:      # still loading (warm_up): r now, p next time
            raise ImportError
        from scipy import stats
        r = stats.spearmanr(x[ok], y[ok]) if method == "spearman" else stats.pearsonr(x[ok], y[ok])
        return float(r[0]), float(r[1]), n
    except Exception:                                          # noqa: BLE001
        if method == "spearman":
            xr = np.argsort(np.argsort(x[ok])).astype(float)
            yr = np.argsort(np.argsort(y[ok])).astype(float)
            return float(np.corrcoef(xr, yr)[0, 1]), float("nan"), n
        return float(np.corrcoef(x[ok], y[ok])[0, 1]), float("nan"), n


def _group_name(run: RunData, split: str, sub: bool = False) -> str:
    if split == "run":
        return run.name
    if split == "condition":
        return run.condition or "Unknown cell line"
    if split == "group":
        if sub:                           # 4.5: one line per sub-experiment
            return getattr(run, "subgroup", "") or run.group or run.name
        return run.group or run.name
    return "All cells"


def same_name_fix(runs: Sequence["RunData"]) -> Dict[int, "RunData"]:
    """4.5: two DIFFERENT movies (different keys) that carry one name stay two lines
    (a line is found by its name, so they used to become one). {id(run): the run
    itself, or a copy named 'name (2)', 'name (3)' ... for the second, third movie
    of that name}. The runs given are never changed; one movie given twice keeps
    one name; with different names everywhere this is {id(r): r}."""
    out: Dict[int, RunData] = {}
    taken = {str(r.name).casefold() for r in runs}
    met: Dict[str, Dict[str, str]] = {}          # name -> {movie key: the name it gets}
    for r in runs:
        nm = str(r.name)
        mine = met.setdefault(nm.casefold(), {})
        k = str(r.key) if r.key else f"id:{id(r)}"
        if k not in mine:
            if not mine:
                mine[k] = nm
            else:
                n = len(mine) + 1
                while f"{nm} ({n})".casefold() in taken:
                    n += 1
                mine[k] = f"{nm} ({n})"
                taken.add(mine[k].casefold())
        out[id(r)] = r if mine[k] == nm else replace(r, name=mine[k])
    return out


def split_text(spec: "GraphSpec") -> str:
    """How the runs are split, as the tables' header says it."""
    return "sub-group" if spec.split == "group" and spec.sub else spec.split


# ================================================================= which cells
@dataclass
class CellCounts:
    """How many cells each condition keeps (all runs together), for the builder's
    'keeps 12 of 16 cells' next to every condition row. The conditions act in
    their order: 'included cells only' first, then spec.filters one after another;
    each row's count is (kept, of the cells that reached it)."""
    n_all: int = 0                      # every drawn cell with the plotted compartments
    n_included: int = 0                 # after 'included cells only' (= n_all when off)
    rows: List[Tuple[int, int]] = field(default_factory=list)     # per spec.filters
    ranges: List[Tuple[float, float]] = field(default_factory=list)  # min..max it was given
    cuts: List[float] = field(default_factory=list)  # 'top' / 'bottom': the cut value
    n_final: int = 0


def select_cells(runs: Sequence[RunData], spec: GraphSpec,
                 quantities: Sequence[Optional[Quantity]] = ()
                 ) -> Tuple[List[Tuple[RunData, np.ndarray]], CellCounts, List[str]]:
    """Which cells count, per run: [(run, bool mask)], the counts per condition and
    the runs left out (plain words). A cell counts when it has every plotted
    compartment (quantities), is included (spec.included_only) and passes every
    switched-on condition in order. 'top' / 'bottom N %' takes the N % of the cells
    still kept at that row, all runs together."""
    drift = spec.drift
    comps = sorted({c for q in quantities if q is not None for c in q.comps()})
    prep, errors = [], []
    for run in runs:
        if run is None:
            continue
        try:
            live = np.ones(run.n_cells, bool)
            start = np.ones(run.n_cells, bool)
            for c in comps:
                if c not in run.meas:
                    raise QuantityError(f"{run.name} has no {COMP_ADJ.get(c, c)} ROIs.")
                live &= run.mask(c, False)
                start &= run.mask(c, spec.included_only)
            fv = []
            for f in spec.filters:
                if f.on and f.kind == "value" and f.scalar_q() is not None:
                    fq = f.scalar_q()
                    cm = np.ones(run.n_cells, bool)
                    for c in fq.comps():
                        if c in run.meas:
                            cm &= run.mask(c, spec.included_only)
                    fv.append((np.asarray(values(run, fq, drift), float), cm))
                else:
                    fv.append(None)
            prep.append((run, live, start, fv))
        except QuantityError as e:
            errors.append(str(e))
    cnt = CellCounts(n_all=int(sum(p[1].sum() for p in prep)),
                     n_included=int(sum(p[2].sum() for p in prep)))
    masks = [p[2].copy() for p in prep]
    for i, f in enumerate(spec.filters):
        before = int(sum(m.sum() for m in masks))
        rng, cut = (math.nan, math.nan), math.nan
        if f.on and f.kind == "value" and f.scalar_q() is not None:
            seen = [v[m & cm & np.isfinite(v)] for (_r, _l, _s, fv), m in zip(prep, masks)
                    for v, cm in [fv[i]]]
            pool = np.concatenate(seen) if seen else np.zeros(0)
            if len(pool):
                rng = (float(pool.min()), float(pool.max()))
            if f.op in ("top", "bottom"):
                cut = percent_cut(pool, f.op, f.a)
            for (_r, _l, _s, fv), m in zip(prep, masks):
                v, cm = fv[i]
                m &= f.keep(v, cut if f.op in ("top", "bottom") else None) & cm
        elif f.on and f.kind in TEXT_KINDS:
            for (run, _l, _s, _fv), m in zip(prep, masks):
                if not f.matches(run):
                    m[:] = False
        cnt.rows.append((int(sum(m.sum() for m in masks)), before))
        cnt.ranges.append(rng)
        cnt.cuts.append(cut)
    cnt.n_final = int(sum(m.sum() for m in masks))
    return [(p[0], m) for p, m in zip(prep, masks)], cnt, errors


def pool_values(runs: Sequence[RunData], spec: GraphSpec, q: Quantity,
                upto: Optional[int] = None) -> np.ndarray:
    """The finite values of q (one number per cell) of the cells that reach
    condition row 'upto' (None = after every condition), all runs together - the
    builder's data range and starting value for a condition row."""
    y, x, z, _n = effective(spec)
    sub = replace(spec, filters=tuple(spec.filters)[:upto] if upto is not None else spec.filters)
    sel, _c, _e = select_cells(runs, sub, (y, x, z))
    f = Filter(q=q)
    fq = f.scalar_q()
    out = []
    for run, m in sel:
        try:
            v = np.asarray(values(run, fq, spec.drift), float)
        except QuantityError:
            continue
        cm = m.copy()
        for c in fq.comps():
            if c in run.meas:
                cm &= run.mask(c, spec.included_only)
        out.append(v[cm & np.isfinite(v)])
    return np.concatenate(out) if out else np.zeros(0)


# ================================================================= compute
def compute(runs: Sequence[RunData], spec: GraphSpec,
            cell_colour: Optional[Callable[[int], str]] = None,
            run_colours: Optional[Dict[str, str]] = None) -> Result:
    """Everything the plot shows (see the module text). Never raises for a bad
    choice: Result.error says what is wrong in plain words."""
    y, x, z, notes = effective(spec)
    shape = shape_of(spec)
    res = Result(shape=shape, notes=list(notes), y=y, x=x, z=z)
    res.y_label = y.label()
    res.z_label = z.label() if z is not None else ""
    runs = [r for r in runs if r is not None]
    if not runs:
        res.error = "No run to plot yet."
        return res
    res.x_label = x.label() if x is not None else runs[0].time_label
    if x is None and len({r.minutes for r in runs}) > 1:
        res.notes.append("Some runs have no frame interval: their time axis is in timepoints.")
    cc = cell_colour or _cell_colour_fn()
    drift = spec.drift
    if drift:
        res.notes.append(f"Drift correction on: each cell's straight-line slope through frames "
                         f"{drift[0]}-{drift[1]} was taken out of its trace.")
    # ---- per run: the values and which cells count
    per_run = []
    sel, counts, errors = select_cells(runs, spec, (y, x, z))
    res.counts = counts
    apart = same_name_fix(runs)          # 4.5: two movies with one name: two lines
    twice = sorted({str(r.name) for r in runs if apart[id(r)] is not r}, key=str.lower)
    if twice:
        res.notes.append(
            "Different movies have the same name (" + ", ".join(twice) + "): the later "
            "ones are shown as '" + twice[0] + " (2)' and so on. Give them names of "
            "their own to tell them apart.")
    for run, m in sel:
        run = apart.get(id(run), run)
        try:
            yv = values(run, y, drift)
            xv = values(run, x, drift) if x is not None else None
            zv = values(run, z, drift) if z is not None else None
            per_run.append((run, np.flatnonzero(m), yv, xv, zv))
        except QuantityError as e:
            errors.append(str(e))
    if errors and not per_run:
        res.error = errors[0]
        return res
    for e in dict.fromkeys(errors):
        res.notes.append("Left out: " + e)
    res.n_runs = sum(1 for p in per_run if len(p[1]))      # 4.1: runs with a cell plotted
    # ---- Z: continuous colour range or bins (over every cell / point drawn)
    zall = []
    for _run, ks, _yv, _xv, zv in per_run:
        if zv is not None and len(ks):
            zall.append(np.ravel(zv[..., ks] if zv.ndim == 2 else zv[ks]))
    zcat = np.concatenate(zall) if zall else np.zeros(0)
    edges = None
    if z is not None and spec.z_mode == "bins":
        edges = bin_edges(zcat, spec.z_bins)
        if spec.z_bins.kind == "count" and len(np.unique(zcat[np.isfinite(zcat)])) < len(edges) - 1:
            res.notes.append("Fewer different Z values than bins: some bins are empty.")
    zlo = zhi = None
    if z is not None and spec.z_mode == "colour" and np.isfinite(zcat).any():
        zlo, zhi = float(np.nanmin(zcat)), float(np.nanmax(zcat))
        res.colour_range = (zlo, zhi)
    nb = len(edges) - 1 if edges is not None else 0
    # ---- group keys: split (pool / run / condition / group) x Z bin
    split_names = list(dict.fromkeys(_group_name(r, spec.split, spec.sub)
                                     for r, *_ in per_run))
    base_col = {}
    for i, g in enumerate(split_names):
        rc = (run_colours or {}).get(g)
        base_col[g] = rc or (GROUP_PALETTE[i % len(GROUP_PALETTE)] if len(split_names) > 1
                             or nb == 0 else "#000000")
    bcols = bin_colours(nb) if nb else []
    if nb:
        counts = [0] * nb
        zb_all = assign_bins(zcat, edges)
        for b in zb_all[zb_all >= 0]:
            counts[b] += 1
        blabels = [s.rsplit(" (n = ", 1)[0] for s in bin_labels(edges, zcat, counts)]
    else:
        blabels = []
    gsort: Dict[str, tuple] = {}

    def gkey(run: RunData, b: int) -> Tuple[str, str]:
        g = _group_name(run, spec.split, spec.sub)
        lab0 = g if (b < 0 or not nb) else (
            f"{z.short()} {blabels[b]}" if len(split_names) == 1 else f"{g} - {blabels[b]}")
        gsort.setdefault(lab0, (split_names.index(g), b))
        if b < 0 or not nb:
            return g, base_col[g]
        lab = lab0
        if len(split_names) == 1:
            return lab, bcols[b]
        from .celllines import shades_of
        try:
            return lab, shades_of(base_col[g], nb)[b]
        except Exception:                                      # noqa: BLE001
            return lab, bcols[b]

    single = len(per_run) == 1 and spec.split == "pool"
    order: List[str] = []
    gcols: Dict[str, str] = {}
    # ---- build the per-cell series
    if shape == "traces":
        for run, ks, yv, _xv, zv in per_run:
            t = run.time
            for k in ks:
                zval = float(zv[k]) if zv is not None else np.nan
                b = int(assign_bins(np.array([zval]), edges)[0]) if nb else -1
                if nb and b < 0:
                    continue
                g, gc = gkey(run, b)
                col = (ramp_many([zval], zlo, zhi)[0] if zlo is not None else
                       gc if (nb or not single) else cc(int(k)))
                res.cells.append(CellSeries(run.key, run.name, int(k), t, yv[:, k],
                                            np.array([zval]), t, col, g))
                if g not in gcols:
                    order.append(g)
                    gcols[g] = gc
        # group means over aligned times (union; n varies where runs differ)
        for g in sorted(order, key=lambda g: gsort.get(g, (0, 0))):
            mem = [c for c in res.cells if c.group == g]
            tt = np.unique(np.round(np.concatenate([c.t for c in mem]), 9))
            M = np.full((len(tt), len(mem)), np.nan)
            for j, c in enumerate(mem):
                M[np.searchsorted(tt, np.round(c.t, 9)), j] = c.y
            mu, er, n = _stats(M, spec.error)
            res.groups.append(GroupSeries(f"{g} (n = {len(mem)})", gcols[g], tt, mu, er,
                                          np.zeros(0), n))
        if len({len(r.time) for r, *_ in per_run}) > 1 or \
                len({r.seconds_per_frame for r, *_ in per_run}) > 1 or \
                len({tuple(r.time_parts()) for r, *_ in per_run}) > 1:      # 4.4
            res.notes.append("The runs have different times: each mean uses the cells that have "
                             "a value at that time (nothing interpolated).")
    elif shape in ("scatter", "binned"):
        for run, ks, yv, xv, zv in per_run:
            for k in ks:
                zval = float(zv[k]) if zv is not None else np.nan
                b = int(assign_bins(np.array([zval]), edges)[0]) if nb else -1
                if nb and b < 0:
                    continue
                g, gc = gkey(run, b)
                col = (ramp_many([zval], zlo, zhi)[0] if zlo is not None else
                       gc if (nb or not single) else cc(int(k)))
                res.cells.append(CellSeries(run.key, run.name, int(k), np.array([xv[k]]),
                                            np.array([yv[k]]), np.array([zval]), np.zeros(0),
                                            col, g))
                if g not in gcols:
                    order.append(g)
                    gcols[g] = gc
        for g in sorted(order, key=lambda g: gsort.get(g, (0, 0))):
            mem = [c for c in res.cells if c.group == g]
            xs = np.array([c.x[0] for c in mem], float)
            ys = np.array([c.y[0] for c in mem], float)
            ok = np.isfinite(xs) & np.isfinite(ys)
            if shape == "binned":
                xe = bin_edges(np.concatenate([c.x for c in res.cells]), spec.x_bins)
                xb = assign_bins(xs, xe)
                gx, gy, gxe, gye, gn = [], [], [], [], []
                for b in range(len(xe) - 1):
                    sel = ok & (xb == b)
                    if not sel.any():
                        continue
                    mx, ex, _n = _stats(xs[sel][None, :], spec.error)
                    my, ey, ny = _stats(ys[sel][None, :], spec.error)
                    gx.append(mx[0]), gy.append(my[0]), gxe.append(ex[0]), gye.append(ey[0])
                    gn.append(ny[0])
                res.groups.append(GroupSeries(f"{g} (n = {int(ok.sum())})", gcols[g],
                                              np.array(gx), np.array(gy), np.array(gye),
                                              np.array(gxe), np.array(gn, int), "line"))
            else:
                mx, ex, _n = _stats(xs[ok][None, :], spec.error)
                my, ey, ny = _stats(ys[ok][None, :], spec.error)
                res.groups.append(GroupSeries(f"{g} (n = {int(ok.sum())})", gcols[g], mx, my, ey,
                                              ex, ny, "marker"))
            if spec.corr != "none":
                r, p, n = _corr(xs, ys, spec.corr)
                res.corr.append((g, spec.corr, r, p, n))
        if spec.corr != "none" and len(order) > 1:
            xs = np.array([c.x[0] for c in res.cells], float)
            ys = np.array([c.y[0] for c in res.cells], float)
            r, p, n = _corr(xs, ys, spec.corr)
            res.corr.insert(0, ("all", spec.corr, r, p, n))
    else:                                                   # pairs: trace vs trace
        tl = runs[0].time_label
        tall = np.concatenate([r.time for r, *_ in per_run]) if per_run else np.zeros(0)
        z_per_point = zv_is_trace = z is not None and z.is_trace
        if z is None and spec.pairs == "points":
            res.colour_range = (float(np.nanmin(tall)), float(np.nanmax(tall))) if len(tall) \
                else None
            res.z_label = tl
        for run, ks, yv, xv, zv in per_run:
            t = run.time
            for k in ks:
                zz = zv[:, k] if zv_is_trace else (np.array([float(zv[k])]) if zv is not None
                                                     else np.zeros(0))
                b = -1
                if nb and not z_per_point:
                    b = int(assign_bins(zz[:1], edges)[0])
                    if b < 0:
                        continue
                g, gc = gkey(run, b)
                cols = None
                if z is None and spec.pairs == "points" and res.colour_range:
                    cols = ramp_many(t, *res.colour_range)
                elif zlo is not None and z_per_point:
                    cols = ramp_many(zz, zlo, zhi)
                elif nb and z_per_point:
                    bb = assign_bins(zz, edges)
                    cols = [bcols[i] if i >= 0 else "#999999" for i in bb]
                col = (ramp_many(zz[:1], zlo, zhi)[0] if zlo is not None and not z_per_point
                       else gc if (nb or not single) else cc(int(k)))
                res.cells.append(CellSeries(run.key, run.name, int(k), xv[:, k], yv[:, k], zz, t,
                                            col, g, cols))
                if g not in gcols:
                    order.append(g)
                    gcols[g] = gc
        for g in sorted(order, key=lambda g: gsort.get(g, (0, 0))):
            mem = [c for c in res.cells if c.group == g]
            tt = np.unique(np.round(np.concatenate([c.t for c in mem]), 9))
            MX = np.full((len(tt), len(mem)), np.nan)
            MY = np.full((len(tt), len(mem)), np.nan)
            for j, c in enumerate(mem):
                i = np.searchsorted(tt, np.round(c.t, 9))
                MX[i, j], MY[i, j] = c.x, c.y
            mx, ex, _n = _stats(MX, spec.error)
            my, ey, ny = _stats(MY, spec.error)
            res.groups.append(GroupSeries(f"{g} (n = {len(mem)})", gcols[g], mx, my, ey, ex, ny))
            if spec.corr != "none":
                xs = np.concatenate([c.x for c in mem])
                ys = np.concatenate([c.y for c in mem])
                r, p, n = _corr(xs, ys, spec.corr)
                res.corr.append((g, spec.corr, r, p, n))
        if spec.corr != "none" and res.corr:
            res.notes.append("r over every (cell, timepoint) point: points of one cell are not "
                             "independent, so read p with care.")
    res.n_cells = len(res.cells)
    if not res.cells:
        res.error = ("No cell is left to plot - check the conditions"
                     + (" or tick 'all cells' (some are excluded)" if spec.included_only else "")
                     + ".")
    return res


# ================================================================= exports
def save_figure(path, res: Result, spec: GraphSpec, title: str = "", dpi: int = 300) -> str:
    """The graph drawn by matplotlib (.svg / .pdf keep the text as text, .png at dpi):
    the same cells, means, errors and colours as the live plot. Never overwrites."""
    import matplotlib
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import LinearSegmentedColormap, Normalize
    from matplotlib.figure import Figure
    from .safety import new_output_file
    p = Path(path)
    fmt = (p.suffix.lstrip(".") or "svg").lower()
    fig = Figure(figsize=(7.0, 4.4), dpi=dpi)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    shape = res.shape
    if spec.show_cells and res.cells:
        if shape == "traces" or (shape == "pairs" and spec.pairs == "trajectories"):
            alpha = 0.45 if spec.show_mean and res.groups else 0.9
            for c in res.cells:
                ax.plot(c.x, c.y, color=c.colour, lw=0.6, alpha=alpha)
        else:
            xs = np.concatenate([c.x for c in res.cells])
            ys = np.concatenate([c.y for c in res.cells])
            cols: List[str] = []
            for c in res.cells:
                cols += c.colours if c.colours is not None else [c.colour] * len(c.x)
            ax.scatter(xs, ys, s=4 if shape == "pairs" else 12, c=cols, linewidths=0)
    if spec.show_mean or not spec.show_cells:
        for g in res.groups:
            err = g.yerr if spec.error != "none" else None
            if shape == "traces":
                ax.plot(g.x, g.y, color=g.colour, lw=2.2, label=g.label)
                if err is not None:
                    ax.fill_between(g.x, g.y - err, g.y + err, color=g.colour, alpha=0.2, lw=0)
            elif shape == "pairs":
                ax.plot(g.x, g.y, color=g.colour, lw=2.2, marker="o", ms=2.5, label=g.label)
            else:
                xe = g.xerr if (spec.error != "none" and len(g.xerr) == len(g.x)) else None
                ax.errorbar(g.x, g.y, yerr=err, xerr=xe, color=g.colour,
                            fmt="s-" if g.kind == "line" else "s", ms=6, mec="k", lw=1.4,
                            label=g.label)
    if res.colour_range is not None:
        cmap = LinearSegmentedColormap.from_list(
            "pp", [(pos, tuple(v / 255 for v in c)) for pos, c in _RAMP])
        sm = matplotlib.cm.ScalarMappable(norm=Normalize(*res.colour_range), cmap=cmap)
        fig.colorbar(sm, ax=ax, pad=0.02).set_label(res.z_label, fontsize=8)
    if spec.log_x:
        ax.set_xscale("log")
    if spec.log_y:
        ax.set_yscale("log")
    ax.set_xlabel(res.x_label, fontsize=9)
    ax.set_ylabel(res.y_label, fontsize=9)
    ax.tick_params(labelsize=8)
    if title:
        ax.set_title(title, fontsize=9)
    if res.groups and (len(res.groups) > 1 or res.groups[0].label != "All cells"):
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    with matplotlib.rc_context({"svg.fonttype": "none", "pdf.fonttype": 42}):
        with new_output_file(p) as (used, stream):
            fig.savefig(stream, format=fmt, dpi=dpi)
    return str(used)


def header_lines(sentence: str, spec: GraphSpec, res: Result) -> List[str]:
    from . import graphparse as GP
    out = [f"Graph: {sentence}"]
    on = [GP.filter_text(f) for f in spec.filters if f.on]
    out.append("Conditions: " + ("; ".join((["included cells only"] if spec.included_only else
                                           ["all cells (also excluded ones)"]) + on)))
    out.append(f"Error: {spec.error}; split: {split_text(spec)}; cells: {res.n_cells}; runs: "
               f"{res.n_runs}")
    for g, m, r, p, n in res.corr:
        out.append(f"{'Spearman rho' if m == 'spearman' else 'Pearson r'} ({g}): {_f(r)}, "
                   f"p = {_f(p)}, n = {n}")
    out += [f"Note: {n}" for n in res.notes]
    return out


def save_table(path, sentence: str, spec: GraphSpec, res: Result) -> str:
    """The plotted table as .csv or .xlsx (by the suffix), the sentence and conditions
    on top; group means below (.csv) / on a second sheet (.xlsx). Never overwrites."""
    from .compare import _write_csv, _write_xlsx
    p = Path(path)
    head = [[h] for h in header_lines(sentence, spec, res)]
    if p.suffix.lower() == ".xlsx":
        return _write_xlsx(p, [("Cells", res.table()), ("Means", res.summary_table()),
                               ("Methods", [["Methods"]] + head)])
    rows = head + [[]] + res.table() + [[]] + res.summary_table()
    return _write_csv(p.with_suffix(".csv"), rows)


# ------------------------------------------------------------- 4.4: Prism
PRISM_MAX_CELLS = 256        # more cells in one line than this: Prism gets the line's
#                              mean (as plotted) instead of every cell side by side


def _line_cells(res: Result) -> List[Tuple[GroupSeries, List[CellSeries]]]:
    """Each line of the graph with its cells (a line's label is '<name> (n = ..)';
    its cells carry <name>)."""
    return [(g, [c for c in res.cells if c.group == g.label.rsplit(" (n = ", 1)[0]])
            for g in res.groups]


def _cell_name(c: CellSeries, many_runs: bool) -> str:
    return (f"{c.run_name} cell {c.k + 1}" if many_runs else f"Cell {c.k + 1}").replace(",", " ")


def _times_of(mem: Sequence[CellSeries]) -> np.ndarray:
    """The times of a line's rows - the same expression compute() uses."""
    return np.unique(np.round(np.concatenate([c.t for c in mem]), 9)) if mem else np.zeros(0)


def _by_time(mem: Sequence[CellSeries], tt: np.ndarray, what: str) -> np.ndarray:
    """(times x cells) of each cell's values (what: 'x' or 'y'), placed on the line's
    times exactly as compute() placed them for the mean. No number is changed."""
    M = np.full((len(tt), len(mem)), np.nan)
    for j, c in enumerate(mem):
        M[np.searchsorted(tt, np.round(c.t, 9)), j] = getattr(c, what)
    return M


def prism_content(spec: GraphSpec, res: Result) -> dict:
    """What save_prism writes, as plain arrays (nothing computed again - every number
    is one of res.cells / res.groups):
        runs     [(line label, x, y (rows x replicates))] the graph's own table
        stacked  each line its own block of rows (X is a measure, not time)
        extra    more XY tables: (title, x, 'each', y (rows x columns), column names,
                 y title, x title)
        columns  column tables: (title, y title, [(line label, values, row names)])
        look     changes to the graph look ({} = lines with symbols)
        cells    True when the graph's table holds every cell (side by side, or one
                 row each)"""
    if res is None or res.error or not res.cells or not res.groups:
        raise ValueError((res.error if res is not None and res.error else "") or
                         "There is no graph to send to Prism yet.")
    lines = _line_cells(res)
    many = len({c.run for c in res.cells}) > 1
    err = spec.error if spec.error in ("SD", "SEM", "95% CI") else ""
    xl, yl = res.x_label or "X", res.y_label or "Y"
    runs, extra, columns, look = [], [], [], {}
    shape = res.shape
    stacked = shape != "traces"
    if shape == "traces":
        fits = all(len(mem) <= PRISM_MAX_CELLS for _g, mem in lines)
        for g, mem in lines:
            names = ["Mean"] + ([err] if err else []) + ["n"]
            cols = [g.y] + ([g.yerr] if err else []) + [np.asarray(g.n, float)]
            extra.append((f"{g.label} - mean{', ' + err if err else ''}, n (as plotted)", g.x,
                          "each", np.column_stack(cols), names, yl, xl))
            runs.append((g.label, g.x, _by_time(mem, g.x, "y") if fits else
                         np.asarray(g.y, float)[:, None]))
        cells = fits
    elif shape == "pairs":
        # (dots coloured by time: compute() put the movies' time label in z_label)
        tl = res.z_label if (res.z is None and res.z_label) else "Time from baseline"
        for g, mem in lines:
            tt = _times_of(mem)
            runs.append((g.label, g.x, np.asarray(g.y, float)[:, None]))
            names = ["X mean"] + ([f"X {err}"] if err else []) + ["Y mean"] + \
                ([f"Y {err}"] if err else []) + ["n"]
            cols = [g.x] + ([g.xerr] if err else []) + [g.y] + ([g.yerr] if err else []) + \
                [np.asarray(g.n, float)]
            extra.append((f"{g.label} - means at each time (as plotted)", tt, "each",
                          np.column_stack(cols), names, yl, tl))
            if len(mem) <= PRISM_MAX_CELLS:
                nm = [_cell_name(c, many) for c in mem]
                extra.append((f"{g.label} - Y each cell", tt, "each", _by_time(mem, tt, "y"),
                              nm, yl, tl))
                extra.append((f"{g.label} - X each cell", tt, "each", _by_time(mem, tt, "x"),
                              nm, xl, tl))
        cells = False
    else:                                             # scatter / binned: one dot per cell
        per = [(g, mem, [_cell_name(c, many) for c in mem]) for g, mem in lines]
        columns.append((f"Y each cell - {yl}", yl,
                        [(g.label, [float(c.y[0]) for c in mem], nm) for g, mem, nm in per]))
        columns.append((f"X each cell - {xl}", xl,
                        [(g.label, [float(c.x[0]) for c in mem], nm) for g, mem, nm in per]))
        if res.z is not None:
            columns.append((f"Split measure each cell - {res.z_label}", res.z_label or "Z",
                            [(g.label, [float(c.z[0]) if len(c.z) else np.nan for c in mem], nm)
                             for g, mem, nm in per]))
        for g, mem, _nm in per:
            names = ["Y mean"] + ([f"Y {err}"] if err else []) + \
                ([f"X {err}"] if err and len(g.xerr) == len(g.x) else []) + ["n"]
            cols = [g.y] + ([g.yerr] if err else []) + \
                ([g.xerr] if err and len(g.xerr) == len(g.x) else []) + [np.asarray(g.n, float)]
            extra.append((f"{g.label} - mean{', ' + err if err else ''}, n (as plotted)", g.x,
                          "each", np.column_stack(cols), names, yl, xl))
            if shape == "binned":                     # the line of bin means is the graph
                runs.append((g.label, g.x, np.asarray(g.y, float)[:, None]))
            else:                                     # every cell a dot
                runs.append((g.label, np.array([float(c.x[0]) for c in mem]),
                             np.array([[float(c.y[0])] for c in mem]).reshape(len(mem), 1)))
        cells = shape == "scatter"
        if cells:
            look = {"mean_width": 0.0, "error": "none"}
    return dict(runs=runs, stacked=stacked, extra=extra, columns=columns, look=look, cells=cells)


def save_prism(path, sentence: str, spec: GraphSpec, res: Result,
               style: Optional[dict] = None) -> str:
    """4.4: the graph as a GraphPad Prism file (.prism, Prism 10 or newer) with the
    graph already made - one data set per line of the graph, in the line's colour
    (prismfile.write_compare_prism, the writer of every other .prism here):
      * against Time: X = time, each line's cells side by side (replicates), so
        Prism draws mean ± error itself; a line of more than PRISM_MAX_CELLS cells:
        its mean as plotted;
      * two traces against each other: each line's mean path (X mean, Y mean per time);
        each cell's X and Y by time in tables of their own;
      * one value per cell: every cell a dot (X, Y), one data set per line, plus
        COLUMN tables - Y (and X) of every cell, one column per line - for a dot plot
        with statistics; with bins, the line of bin means is the graph.
    Each line's mean, error and n as plotted are in '... (as plotted)' tables; the
    graph's sentence, rules and notes are the project notes. Every number is one of
    `res` (written with the writer's own 7 significant digits). Never overwrites."""
    from .prismfile import write_compare_prism
    c = prism_content(spec, res)
    st = dict(style or {})
    st["error"] = spec.error if spec.error in ERRORS else "SD"
    st.update(c["look"])
    if c["stacked"] and st.get("x_min") is None and st.get("x_max") is None:
        # X is a measure: the template's automatic X axis starts at 0 (made for time) -
        # the range of the data with 5 % room (as xyplot.save does)
        allx = np.concatenate([np.ravel(np.asarray(x, float)) for _l, x, _y in c["runs"]])
        allx = allx[np.isfinite(allx)]
        if allx.size:
            lo, hi = float(allx.min()), float(allx.max())
            pad = 0.05 * (hi - lo or abs(hi) or 1.0)
            st.update(x_min=lo - pad, x_max=hi + pad)
    notes = header_lines(sentence, spec, res)
    notes.append("Prism: " + (
        "each line's cells are side by side in the graph's table (Prism draws the mean and "
        "the error from them)." if c["cells"] and not c["stacked"] else
        "every cell is one row of the graph's table (X, Y); the column tables hold each "
        "cell's value, one column per line." if c["cells"] else
        "the graph's table holds each line's mean as plotted; its error and n are in the "
        "'(as plotted)' tables."))
    if spec.log_x or spec.log_y:
        notes.append("The axes are linear in this file (set a log axis in Prism).")
    p = Path(path)
    title = " ".join(str(sentence or "").split()) or " "
    return write_compare_prism(
        str(p.with_suffix(".prism")), c["runs"], res.x_label or "X",
        res.y.short() if res.y is not None else (res.y_label or "Y"), res.y_label or "Y",
        title, [g.colour for g in res.groups], style=st, notes="\n".join(notes),
        sheet_title=title[:60], extra=c["extra"], columns_extra=c["columns"],
        stacked=c["stacked"], table_graphs=False, sen_tables=False)


# ================================================================= recipes
RECENT_MAX = 12


def _recipes_file() -> Path:
    from .history import home_dir
    return home_dir() / "graph_recipes.json"


def load_recipes() -> dict:
    """{'favourites': [{name, sentence, spec}], 'recent': [{sentence, spec}]} of this user."""
    try:
        d = json.loads(_recipes_file().read_text(encoding="utf-8"))
        if isinstance(d, dict):
            return {"favourites": [r for r in d.get("favourites") or [] if isinstance(r, dict)],
                    "recent": [r for r in d.get("recent") or [] if isinstance(r, dict)]}
    except (OSError, ValueError):
        pass
    return {"favourites": [], "recent": []}


def _save_recipes(d: dict) -> None:
    p = _recipes_file()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        tmp.replace(p)
    except OSError:
        pass


def add_recent(sentence: str, spec: GraphSpec) -> dict:
    d = load_recipes()
    d["recent"] = [r for r in d["recent"] if r.get("sentence") != sentence]
    d["recent"].insert(0, {"sentence": sentence, "spec": spec.to_dict()})
    d["recent"] = d["recent"][:RECENT_MAX]
    _save_recipes(d)
    return d


def save_favourite(name: str, sentence: str, spec: GraphSpec) -> dict:
    d = load_recipes()
    name = str(name).strip() or sentence[:40]
    d["favourites"] = [r for r in d["favourites"] if r.get("name") != name]
    d["favourites"].append({"name": name, "sentence": sentence, "spec": spec.to_dict()})
    _save_recipes(d)
    return d


def remove_favourite(name: str) -> dict:
    d = load_recipes()
    d["favourites"] = [r for r in d["favourites"] if r.get("name") != name]
    _save_recipes(d)
    return d


def is_favourite(sentence: str) -> bool:
    return any(r.get("sentence") == sentence for r in load_recipes()["favourites"])
