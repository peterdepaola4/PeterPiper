"""
PeterPiper 4.0: background FIRST - proposed background regions.

Before any cell is drawn, the analysis window shows a handful of places that
would make a good background region, a sensible size and spread over the image
(so the user sees choices from different parts of the field, not six boxes
side by side). Each comes with its mean and SD per channel (measured exactly,
at full resolution) and a short plain reason.

4.3: the right background holds NON-TRANSFECTED cells (their own glow is part
of the background), not just empty dish. So the proposals are squares (25 - 60
um) that CONTAIN dim cells and never a bright one:
  * objects of cell / nucleus size are found in every channel (whatever shows
    them: a nuclear stain, an accessory channel, the cells' own faint glow);
  * per channel, an object is BRIGHT when it belongs to that channel's clearly
    brighter population (the transfected cells: two populations at least 2.5x
    apart), or stands far above the channel's typical cell;
  * a dim (non-transfected) cell is seen in some channel and bright in none.
Nothing assumes a DAPI channel or knows which channel is the sensor. When no
channel tells bright from dim cells, a cell counts as dim only if it is hardly
above the background in every channel (< 1.5x). When no dim cell is seen at
all (no nuclear / accessory stain), the proposals fall back to dark, even,
empty squares and say so ("no untransfected cells seen - empty area").

    propose(planes, um_per_px, occupied=None, n=6, channels=None,
            mode="auto")                                           -> [Candidate]
            mode "auto" (squares with dim cells, else empty ones) | "empty"
    measure_region(planes, roi, um_per_px, channels=None)          -> Candidate
                     (a region the user drew: the same numbers and reason,
                      and how many dim / bright cells it holds)
    find_cells(planes, um_per_px)                                  -> CellMap
    region_stats(planes, roi)                                      -> (mean[C], sd[C])

planes: one timepoint, (C, H, W). The SEARCH runs on a block-averaged copy
(about 600 px across: well under a second for 4 x 2400 x 2400); the numbers
are always taken from the full-resolution pixels. Nothing here changes how the
background is measured later (manual.BackgroundMeter) - a candidate is only
a suggestion until the user accepts it; its .roi is an ordinary segment.Roi
(kind "background", source "proposed").

Older placement helpers (segment.auto_background, segment.auto_background_large
and manual.auto_background) are unchanged; this module reuses their ideas:
a block-averaged working copy, bright = above median + k robust SD, a clear
zone around anything bright or drawn, and box sums with ndi.uniform_filter.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

import numpy as np
from scipy import ndimage as ndi

from .segment import Roi

WORK_PX = 600              # the search runs on a copy about this many px across
BRIGHT_K = 3.0             # bright (a cell, a speck): smoothed > median + 3 robust SD
CLEAR_UM = 3.0             # ... and this far around it is not background either
EDGE_UM = 5.0              # never closer to the image edge than this
MAX_UM = 40.0              # the biggest square tried ...
MIN_UM = 12.0              # ... the smallest
FREE_MIN = 0.995           # a candidate is (almost) entirely free of bright / drawn pixels
DARK_Z = 1.0               # 'dark' in a channel: at most 1 robust SD above its typical level
EVEN_SD = 1.6              # 'even': local SD within 1.6 x the channel's own noise
# 4.3: squares that hold non-transfected (dim) cells
CELL_MAX_UM = 60.0         # the biggest square with cells tried ...
CELL_MIN_UM = 25.0         # ... the smallest
OBJ_K = 3.0                # an object pixel: smoothed > typical + 3 robust SD (some channel)
OBJ_MIN_UM2 = 12.0         # cell / nucleus size: at least this ...
OBJ_MAX_UM2 = 2500.0       # ... at most this (bigger: a clump - never counted as a dim cell)
OBJ_TYPICAL_SHARE = 0.2    # ... and at least a fifth of a typical object's area (not specks)
POP_RATIO = 2.5            # two populations at least 2.5x apart (signal above typical)
POP_ETA = 0.7              # ... and clearly split (Otsu's between-class share of the spread)
BRIGHT_MIN_Z = 6.0         # a bright object is at least this many robust SD above typical
OUTLIER_X = 4.0            # ... or this many times the channel's typical cell
FAINT_X = 1.5              # no bright population anywhere: dim = < 1.5x background everywhere


@dataclass
class Candidate:
    """One proposed (or user-drawn) background region."""
    roi: Roi
    mean: np.ndarray                     # per channel, raw counts (full resolution)
    sd: np.ndarray                       # per channel
    reason: str = ""                     # short plain words
    score: float = 0.0                   # lower = better (ranking only)
    size_um: float = 0.0                 # side of the square (or sqrt of the area)
    rank: int = 0                        # 1-based; 0 = the user's own region
    channels: List[str] = field(default_factory=list)
    n_dim: int = -1                      # 4.3: dim (non-transfected) cells inside; -1 unknown
    n_bright: int = 0                    # 4.3: bright cells inside (a proposal: always 0)
    kind: str = ""                       # 4.3: "cells" (holds dim cells) | "empty" | "" (own)
    dim_seen: bool = False               # 4.3: dim cells were seen somewhere in the image

    @property
    def label(self) -> str:
        return f"BG {self.rank}" if self.rank else "Your region"

    @property
    def cells_text(self) -> str:
        """4.3: the card's line: 'Contains 4 dim cells' / 'No untransfected cells
        seen - empty area' / 'Contains 2 dim cells and 1 BRIGHT cell'."""
        if self.n_dim < 0:
            return ""
        if self.kind == "empty":
            return ("Empty area - no cells in it" if self.dim_seen else
                    "No untransfected cells seen - empty area")
        txt = f"Contains {self.n_dim} dim cell{'s' if self.n_dim != 1 else ''}"
        if self.n_bright:
            txt += f" and {self.n_bright} BRIGHT cell{'s' if self.n_bright != 1 else ''}"
        return txt

    def area_um2(self, um_per_px: float) -> float:
        return float(self.roi.area) * float(um_per_px) ** 2


# --------------------------------------------------------------------------
#  helpers
# --------------------------------------------------------------------------
def _um(exp_or_um) -> float:
    v = getattr(exp_or_um, "um_per_px", exp_or_um)
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = 1.0
    return v if v > 0 else 1.0


def _names(planes, channels, exp_or_um) -> List[str]:
    if channels:
        return [str(c) for c in channels]
    got = getattr(exp_or_um, "channels", None)
    if got and len(got) == len(planes):
        return [str(c) for c in got]
    return [f"Ch{i + 1}" for i in range(len(planes))]


def _block(plane: np.ndarray, f: int) -> np.ndarray:
    """f x f block mean (float32) - the alias-free shrink of segment._block_mean,
    done on the integer data without a full-size float copy."""
    if f <= 1:
        return np.asarray(plane, np.float32)
    h, w = plane.shape
    h2, w2 = h - h % f, w - w % f
    return plane[:h2, :w2].reshape(h2 // f, f, w2 // f, f).mean(axis=(1, 3), dtype=np.float32)


def _block_any(mask: np.ndarray, f: int, shape) -> np.ndarray:
    m = np.asarray(mask, bool)
    if f > 1:
        h, w = shape
        m = m[:h * f, :w * f].reshape(h, f, w, f).any(axis=(1, 3))
    return m[:shape[0], :shape[1]]


def _robust(v: np.ndarray) -> Tuple[float, float]:
    med = float(np.median(v))
    noise = 1.4826 * float(np.median(np.abs(v - med)))
    return med, (noise if noise > 0 else max(1.0, abs(med) * 0.01))


def region_stats(planes: np.ndarray, roi: Roi) -> Tuple[np.ndarray, np.ndarray]:
    """Mean and SD per channel of the region's raw pixels (full resolution,
    float64) - the same pixels BackgroundMeter will use."""
    y0, x0, y1, x1 = (int(v) for v in roi.bbox)
    crop = np.asarray(planes)[:, y0:y1, x0:x1]
    m = np.asarray(roi.mask, bool)
    if not m.any():
        n = len(planes)
        return np.full(n, np.nan), np.full(n, np.nan)
    vals = crop[:, m].astype(np.float64)
    return vals.mean(axis=1), vals.std(axis=1)


class _Work:
    """The block-averaged working copy and its per-channel statistics."""

    def __init__(self, planes: np.ndarray, um: float, occupied: Optional[np.ndarray]) -> None:
        C, H, W = planes.shape
        self.f = f = int(max(1, round(min(H, W) / WORK_PX)))
        self.small = np.stack([_block(planes[c], f) for c in range(C)])
        _, self.h, self.w = self.small.shape
        self.um_s = um * f                                  # um per working pixel
        self.med = np.zeros(C)
        self.noise = np.zeros(C)
        self.z = np.empty_like(self.small)                  # robust z per channel
        self.zs = np.empty_like(self.small)                 # ... of the smoothed copy (4.3)
        bright = np.zeros((self.h, self.w), bool)
        sub = (slice(None, None, 2), slice(None, None, 2))
        for c in range(C):
            med, noise = _robust(self.small[c][sub])
            self.med[c], self.noise[c] = med, noise
            self.z[c] = (self.small[c] - med) / noise
            sm = ndi.gaussian_filter(self.small[c], 1.0)
            self.zs[c] = (sm - med) / noise
            bright |= sm > med + BRIGHT_K * noise
        self.occ = None
        if occupied is not None and np.asarray(occupied).any():
            self.occ = _block_any(occupied, f, (self.h, self.w))
            bright |= self.occ
        self.clear = clear = max(1, int(round(CLEAR_UM / max(self.um_s, 1e-6))))
        self.forbidden = ndi.binary_dilation(bright, iterations=clear)
        self.sorted = [np.sort(self.small[c][sub].ravel()) for c in range(C)]

    def percentile_of(self, c: int, value: float) -> float:
        """Share of the channel's (working) pixels darker than value."""
        s = self.sorted[c]
        return float(np.searchsorted(s, value)) / max(1, s.size)

    def z_of(self, c: int, value: float) -> float:
        """value in robust SD units above the channel's typical (median) level."""
        return (float(value) - self.med[c]) / self.noise[c]


def _reason(work: _Work, names: Sequence[str], mean: np.ndarray, local_sd: np.ndarray,
            size_um: float, free: float = 1.0) -> str:
    """Short plain words: dark? even? in every channel or which not."""
    dark = [work.z_of(c, float(mean[c])) <= DARK_Z for c in range(len(names))]
    even = [float(local_sd[c]) <= EVEN_SD for c in range(len(names))]
    not_dark = [n for n, d in zip(names, dark) if not d]
    uneven = [n for n, e in zip(names, even) if not e]
    if not not_dark and not uneven:
        txt = "dark and even in every channel"
    elif not not_dark:
        txt = "dark in every channel; a little uneven in " + ", ".join(uneven)
    elif not uneven:
        txt = "even, but a little brighter in " + ", ".join(not_dark)
    else:
        txt = "brighter in " + ", ".join(not_dark) + "; uneven in " + ", ".join(uneven)
    if free < 0.98:
        txt += "; something bright is inside"
    if size_um >= 30:
        txt = "large, " + txt
    elif size_um < 16:
        txt = "small gap between cells, " + txt
    return txt


# --------------------------------------------------------------------------
#  4.3: the cells - dim (non-transfected) or bright, whatever the channels
# --------------------------------------------------------------------------
@dataclass
class CellMap:
    """The cell-like objects of one timepoint, on the working copy (f x f blocks)."""
    f: int
    um_s: float
    labels: np.ndarray                   # (h, w) int32: the object of each pixel (0 = none)
    dim: np.ndarray                      # (n + 1,) bool per object: a dim (non-transfected) cell
    bright: np.ndarray                   # (n + 1,) bool: bright in some channel - avoid
    centroids: np.ndarray                # (n + 1, 2) (y, x) in working pixels
    bright_px: np.ndarray                # (h, w) bool: above a channel's bright level
    split: List[bool]                    # per channel: a bright population was found there
    levels: np.ndarray                   # per channel: the 'bright' level (robust SD units)

    @property
    def n_dim(self) -> int:
        return int(self.dim.sum())

    @property
    def n_bright(self) -> int:
        return int(self.bright.sum())

    def avoid(self) -> np.ndarray:
        """(h, w) bool: the bright objects' pixels and every bright pixel."""
        return self.bright[self.labels] | self.bright_px

    def count_in(self, box_full: Tuple[int, int, int, int],
                 mask: Optional[np.ndarray] = None) -> Tuple[int, int]:
        """(dim cells whose centre is inside, bright objects touching) a full-
        resolution box (y0, x0, y1, x1), optionally only where mask (the box's own
        mask, full resolution) is True."""
        f = self.f
        y0, x0, y1, x1 = (int(v) for v in box_full)
        cy = self.centroids[:, 0] * f + f / 2.0
        cx = self.centroids[:, 1] * f + f / 2.0
        inside = (cy >= y0) & (cy < y1) & (cx >= x0) & (cx < x1)
        if mask is not None and inside.any():
            m = np.asarray(mask, bool)
            iy = np.clip((cy - y0).astype(int), 0, m.shape[0] - 1)
            ix = np.clip((cx - x0).astype(int), 0, m.shape[1] - 1)
            inside &= m[iy, ix]
        n_dim = int((inside & self.dim).sum())
        sy = slice(y0 // f, max(y0 // f + 1, -(-y1 // f)))
        sx = slice(x0 // f, max(x0 // f + 1, -(-x1 // f)))
        lab = self.labels[sy, sx]
        sel = np.ones(lab.shape, bool) if mask is None else \
            _shrink_mask(np.asarray(mask, bool), f, lab.shape, (y0 % f, x0 % f))
        touched = np.unique(lab[sel & (lab > 0)])
        n_bright = int(self.bright[touched].sum()) if touched.size else 0
        if not n_bright and (self.bright_px[sy, sx] & sel).any():
            n_bright = 1
        return n_dim, n_bright


def _shrink_mask(mask: np.ndarray, f: int, shape, offset=(0, 0)) -> np.ndarray:
    """A full-resolution mask (starting `offset` pixels into its first block) as
    working pixels of `shape` (a block counts when any of its pixels does)."""
    m = np.asarray(mask, bool)
    h, w = shape
    oy, ox = (int(v) for v in offset)
    pad = np.zeros((h * f, w * f), bool)
    ph, pw = min(m.shape[0], h * f - oy), min(m.shape[1], w * f - ox)
    if ph > 0 and pw > 0:
        pad[oy:oy + ph, ox:ox + pw] = m[:ph, :pw]
    return pad.reshape(h, f, w, f).any(axis=(1, 3))


def _bright_level(vals: np.ndarray) -> Tuple[float, bool]:
    """(level, split): the 'bright' level of one channel from its objects' mean
    signal (robust SD units above the channel's typical level). An object far above
    the channel's typical object (OUTLIER_X x) is always bright; when the objects
    fall into two clearly separate populations (Otsu split on the log signal,
    classes at least POP_RATIO apart), the upper one is bright too (split True)."""
    v = np.asarray(vals, float)
    v = v[np.isfinite(v)]
    if not v.size:
        return float("inf"), False
    level = max(BRIGHT_MIN_Z, OUTLIER_X * max(float(np.median(v)), 1.0))
    split = False
    if v.size >= 4:
        s = np.sort(v)
        lv = np.log(np.maximum(s, 0.5))
        n = lv.size
        k = np.arange(1, n)
        cs = np.cumsum(lv)
        m0 = cs[k - 1] / k
        m1 = (cs[-1] - cs[k - 1]) / (n - k)
        between = (k / n) * (1.0 - k / n) * (m0 - m1) ** 2
        total = float(lv.var())
        i = int(np.argmax(between))
        eta = float(between[i]) / total if total > 1e-12 else 0.0
        lo, hi = s[:i + 1], s[i + 1:]
        if eta >= POP_ETA and hi.size and float(hi.mean()) >= POP_RATIO * max(float(lo.mean()), 1.0) \
                and float(hi.mean()) >= BRIGHT_MIN_Z:
            cut = max(BRIGHT_MIN_Z, math.sqrt(max(float(lo.max()), 1e-3) * float(hi.min())))
            level = min(level, cut)
            split = True
    return float(level), split


def _cells(work: _Work) -> CellMap:
    """Every cell-like object (seen in ANY channel) and whether it is dim or bright."""
    C = work.small.shape[0]
    um2 = work.um_s ** 2
    zs = work.zs
    obj = (zs > OBJ_K).any(axis=0)
    lab, n = ndi.label(obj)
    lab = lab.astype(np.int32)
    idx = lab.ravel()
    area = np.bincount(idx, minlength=n + 1).astype(float)
    zbar = np.stack([np.bincount(idx, weights=zs[c].ravel().astype(np.float64), minlength=n + 1)
                     for c in range(C)], axis=1) / np.maximum(area, 1.0)[:, None]
    cell_like = (area * um2 >= OBJ_MIN_UM2) & (area * um2 <= OBJ_MAX_UM2)
    cell_like[0] = False
    if cell_like.sum() >= 4:                     # specks merged by the smoothing are no cells:
        typical = float(np.percentile(area[cell_like], 75))     # at least a fifth of a
        cell_like &= area >= OBJ_TYPICAL_SHARE * typical          # typical cell's area
    levels = np.full(C, np.inf)
    split = []
    for c in range(C):
        lv, sp = _bright_level(zbar[cell_like, c]) if cell_like.any() else (float("inf"), False)
        levels[c] = lv
        split.append(sp)
    bright_px = (zs > levels[:, None, None]).any(axis=0)
    n_bpx = np.bincount(idx, weights=bright_px.ravel().astype(np.float64), minlength=n + 1)
    bright = (zbar > levels[None, :]).any(axis=1) | (n_bpx >= np.maximum(3.0, 0.2 * area))
    bright[0] = False
    if any(split):
        dim = cell_like & ~bright
    else:
        # nothing tells transfected from untransfected cells: only cells hardly
        # above the background in every channel count as dim; the others are avoided
        typ = np.maximum(np.abs(work.med), np.maximum(3.0 * work.noise, 1.0))
        rel = (work.med[None, :] + zbar * work.noise[None, :]) / typ[None, :]
        faint = (rel <= FAINT_X).all(axis=1)
        dim = cell_like & ~bright & faint
        bright |= cell_like & ~dim
        bright[0] = False
    yy, xx = np.mgrid[0:work.h, 0:work.w]
    cy = np.bincount(idx, weights=yy.ravel().astype(np.float64), minlength=n + 1)
    cx = np.bincount(idx, weights=xx.ravel().astype(np.float64), minlength=n + 1)
    cent = np.stack([cy, cx], axis=1) / np.maximum(area, 1.0)[:, None]
    return CellMap(f=work.f, um_s=work.um_s, labels=lab, dim=dim, bright=bright,
                   centroids=cent, bright_px=bright_px, split=split, levels=levels)


def find_cells(planes, exp_or_um) -> CellMap:
    """The cell-like objects of one timepoint (C, H, W) and which are dim
    (non-transfected) or bright - see the module text."""
    planes = np.asarray(planes)
    if planes.ndim == 2:
        planes = planes[np.newaxis]
    return _cells(_Work(planes, _um(exp_or_um), None))


def _cells_reason(n_dim: int, size_um: float) -> str:
    """The card's second line for a square with dim cells (the first says how many)."""
    txt = "no bright cell inside; the whole square is measured, cells included"
    if size_um >= 45:
        txt = "large square, " + txt
    return txt


def _propose_cells(planes, work: _Work, cm: CellMap, names, um: float, n: int,
                   max_um: float, min_um: float) -> List[Candidate]:
    """Squares (max_um down to min_um) that hold dim cells and never a bright one,
    most dim cells first (up to 8 count), then bigger; spread over the image."""
    H, W = planes.shape[1:]
    h, w, f = work.h, work.w, work.f
    bad = cm.avoid()
    if work.occ is not None:
        bad = bad | work.occ
    forb = ndi.binary_dilation(bad, iterations=work.clear).astype(np.float32)
    cent = np.zeros((h, w), np.float32)
    for i in np.nonzero(cm.dim)[0]:
        y, x = cm.centroids[i]
        cent[int(np.clip(round(y), 0, h - 1)), int(np.clip(round(x), 0, w - 1))] += 1.0
    dark_map = np.clip(work.z, -6.0, 12.0).mean(axis=0)
    margin = max(1, int(math.ceil(EDGE_UM / max(work.um_s, 1e-6))))
    spread = max(h, w) / 6.0
    min_box = max(3, int(round(min_um / work.um_s)))
    picked: List[Tuple[float, int, int, int]] = []
    yy, xx = np.ogrid[0:h, 0:w]
    size, tries = float(max_um), 0
    while size >= min_um - 1e-6 and len(picked) < n and tries < 12:
        tries += 1
        box = max(3, int(round(size / work.um_s)))
        size *= 0.85
        if box + 2 * margin >= min(h, w):
            continue
        area = float(box * box)
        nbad = ndi.uniform_filter(forb, box, mode="constant", cval=1.0) * area
        cnt = ndi.uniform_filter(cent, box, mode="constant", cval=0.0) * area
        dark = ndi.uniform_filter(dark_map, box, mode="nearest")
        score = -np.minimum(np.round(cnt), 8.0) - 0.6 * math.log2(box / min_box + 1e-9) \
            + 0.02 * np.clip(dark, -10, 50)
        ok = (nbad < 0.5) & (cnt >= 0.5)
        e = margin + box // 2 + 1
        ok[:e, :] = ok[-e:, :] = False
        ok[:, :e] = ok[:, -e:] = False
        score = np.where(ok, score, np.inf)
        for (_s, cy, cx, b) in picked:
            r = max(spread, 0.5 * (b + box) * 1.2)
            score[(yy - cy) ** 2 + (xx - cx) ** 2 < r * r] = np.inf
        while len(picked) < n:
            i = int(np.argmin(score))
            best = float(score.flat[i])
            if not np.isfinite(best):
                break
            cy, cx = divmod(i, w)
            picked.append((best, cy, cx, box))
            r = max(spread, box * 1.2)
            score[(yy - cy) ** 2 + (xx - cx) ** 2 < r * r] = np.inf
    picked.sort(key=lambda p: p[0])
    out: List[Candidate] = []
    for sc, cy, cx, box in picked:
        y0 = int(np.clip(cy - box // 2, 0, h - box)) * f
        x0 = int(np.clip(cx - box // 2, 0, w - box)) * f
        bb = box * f
        y1, x1 = min(H, y0 + bb), min(W, x0 + bb)
        n_dim, n_bright = cm.count_in((y0, x0, y1, x1))
        if n_dim < 1 or n_bright:                          # (never seen: the search forbids it)
            continue
        roi = Roi((y0, x0, y1, x1), np.ones((y1 - y0, x1 - x0), bool), "background")
        roi.source = "proposed"
        mean, sdv = region_stats(planes, roi)
        cand = Candidate(roi=roi, mean=mean, sd=sdv, score=float(sc),
                         size_um=float((x1 - x0) * um), channels=list(names),
                         n_dim=n_dim, n_bright=0, kind="cells")
        cand.reason = _cells_reason(n_dim, cand.size_um)
        roi.score, roi.why = float(sc), cand.reason
        out.append(cand)
    return out


# --------------------------------------------------------------------------
#  the proposals
# --------------------------------------------------------------------------
def propose(planes, exp_or_um, occupied: Optional[np.ndarray] = None, n: int = 6,
            channels: Optional[Sequence[str]] = None, max_um: Optional[float] = None,
            min_um: Optional[float] = None, mode: str = "auto") -> List[Candidate]:
    """
    Up to n ranked background candidates for one timepoint.

    planes: (C, H, W) raw counts (one timepoint, e.g. the drawing timepoint);
    exp_or_um: the Experiment (its um_per_px and channel names) or um per px;
    occupied: (H, W) bool of pixels already taken by ROIs (or None).
    mode "auto" (4.3): squares of CELL_MAX_UM down to CELL_MIN_UM that hold dim
    (non-transfected) cells and no bright one, most dim cells first; when no dim
    cell is seen anywhere - or to fill up to n - dark, even, empty squares follow
    (kind "empty"). mode "empty": only those (the 4.0 proposals).
    Empty squares: max_um (MAX_UM) first, then smaller ones (x 0.8, down to
    min_um, MIN_UM) to fill up to n; ranked darkest + evenest (in robust
    SD units of each channel, averaged over the channels), a little bonus for
    a bigger square. Candidates keep apart (at least a sixth of the image, or
    their own size) so they are spread over the field.
    """
    planes = np.asarray(planes)
    if planes.ndim == 2:
        planes = planes[np.newaxis]
    um = _um(exp_or_um)
    names = _names(planes, channels, exp_or_um)
    work = _Work(planes, um, occupied)
    cells: List[Candidate] = []
    seen = False
    if mode != "empty":
        cm = _cells(work)
        seen = cm.n_dim > 0
        if seen:
            # a small image: squares at most ~a third of its smaller side
            side_um = min(planes.shape[1:]) * um
            hi = min(CELL_MAX_UM if max_um is None else max_um, max(MIN_UM, side_um / 3.0))
            lo = min(CELL_MIN_UM if min_um is None else min_um, hi)
            cells = _propose_cells(planes, work, cm, names, um, n, hi, lo)
    if len(cells) >= n:
        out = cells[:n]
    else:
        if cells:                                  # empty squares keep away from those
            taken = np.zeros(planes.shape[1:], bool)
            for c in cells:
                y0, x0, y1, x1 = c.roi.bbox
                taken[y0:y1, x0:x1] = True
            occ = taken if occupied is None else (np.asarray(occupied, bool) | taken)
            work = _Work(planes, um, occ)
        own_sizes = mode == "empty" or not seen          # the sizes asked for are for these
        empty = _propose_empty(planes, work, names, um, n - len(cells),
                               max_um if (own_sizes and max_um is not None) else MAX_UM,
                               min_um if (own_sizes and min_um is not None) else MIN_UM)
        for c in empty:
            c.kind, c.n_dim = "empty", 0
            c.dim_seen = seen
            c.score = 1000.0 + c.score if cells else c.score
        out = cells + empty
    for rank, c in enumerate(out, start=1):
        c.rank = rank
    return out


def _propose_empty(planes, work: _Work, names, um: float, n: int, max_um: float,
                   min_um: float) -> List[Candidate]:
    """The 4.0 proposals: dark, even, empty squares."""
    C, H, W = planes.shape
    h, w = work.h, work.w
    free = (~work.forbidden).astype(np.float32)
    # per-channel z clipped (one very bright channel must not decide everything)
    zc = np.clip(work.z, -6.0, 12.0)
    dark_map = zc.mean(axis=0)
    margin = max(1, int(math.ceil(EDGE_UM / max(work.um_s, 1e-6))))
    picked: List[Tuple[float, int, int, int, float, np.ndarray]] = []
    spread = max(h, w) / 6.0
    size = float(max_um)
    min_box = max(3, int(round(min_um / work.um_s)))
    tries = 0
    while size >= min_um - 1e-6 and len(picked) < n and tries < 12:
        tries += 1
        box = max(3, int(round(size / work.um_s)))
        size *= 0.8
        if box + 2 * margin >= min(h, w):
            continue
        frac = ndi.uniform_filter(free, box, mode="constant", cval=0.0)
        dark = ndi.uniform_filter(dark_map, box, mode="nearest")
        # evenness: local SD of each channel's z inside the box, averaged
        sd = np.zeros((C, h, w), np.float32)
        for c in range(C):
            m1 = ndi.uniform_filter(zc[c], box, mode="nearest")
            m2 = ndi.uniform_filter(zc[c] * zc[c], box, mode="nearest")
            sd[c] = np.sqrt(np.clip(m2 - m1 * m1, 0.0, None))
        flat = sd.mean(axis=0)
        score = dark + 0.5 * flat - 0.6 * math.log2(box / min_box + 1e-9)
        e = margin + box // 2 + 1
        ok = frac >= FREE_MIN
        ok[:e, :] = ok[-e:, :] = False
        ok[:, :e] = ok[:, -e:] = False
        score = np.where(ok, score, np.inf)
        # positions too close to an earlier pick are out
        yy, xx = np.ogrid[0:h, 0:w]
        for (_s, cy, cx, b, _sz, _l) in picked:
            r = max(spread, 0.5 * (b + box) * 1.2)
            score[(yy - cy) ** 2 + (xx - cx) ** 2 < r * r] = np.inf
        while len(picked) < n:
            i = int(np.argmin(score))
            best = float(score.flat[i])
            if not np.isfinite(best):
                break
            cy, cx = divmod(i, w)
            picked.append((best, cy, cx, box, box * work.um_s, sd[:, cy, cx].copy()))
            r = max(spread, box * 1.2)
            y0, y1 = max(0, int(cy - r)), min(h, int(cy + r) + 1)
            x0, x1 = max(0, int(cx - r)), min(w, int(cx + r) + 1)
            sub_y, sub_x = np.ogrid[y0:y1, x0:x1]
            score[y0:y1, x0:x1][(sub_y - cy) ** 2 + (sub_x - cx) ** 2 < r * r] = np.inf
    picked.sort(key=lambda p: p[0])
    out: List[Candidate] = []
    f = work.f
    for rank, (sc, cy, cx, box, size_um, lsd) in enumerate(picked, start=1):
        y0 = int(np.clip(cy - box // 2, 0, h - box)) * f
        x0 = int(np.clip(cx - box // 2, 0, w - box)) * f
        bb = box * f
        y1, x1 = min(H, y0 + bb), min(W, x0 + bb)
        roi = Roi((y0, x0, y1, x1), np.ones((y1 - y0, x1 - x0), bool), "background")
        roi.source = "proposed"
        mean, sdv = region_stats(planes, roi)
        cand = Candidate(roi=roi, mean=mean, sd=sdv, score=float(sc),
                         size_um=float((x1 - x0) * um), rank=rank, channels=list(names))
        cand.reason = _reason(work, names, mean, lsd, cand.size_um)
        roi.score = float(sc)
        roi.why = cand.reason
        out.append(cand)
    return out


def measure_region(planes, roi: Roi, exp_or_um, channels: Optional[Sequence[str]] = None
                   ) -> Candidate:
    """A region the user drew (or placed), described like a proposal: exact
    mean / SD per channel and the same kind of plain reason (rank 0); 4.3: how
    many dim (non-transfected) and bright cells it holds."""
    planes = np.asarray(planes)
    if planes.ndim == 2:
        planes = planes[np.newaxis]
    um = _um(exp_or_um)
    names = _names(planes, channels, exp_or_um)
    mean, sd = region_stats(planes, roi)
    work = _Work(planes, um, None)
    f = work.f
    y0, x0, y1, x1 = (int(v) for v in roi.bbox)
    sy = slice(y0 // f, max(y0 // f + 1, y1 // f))
    sx = slice(x0 // f, max(x0 // f + 1, x1 // f))
    lsd = np.array([float(np.std(work.z[c][sy, sx])) for c in range(len(names))])
    freed = 1.0 - float(work.forbidden[sy, sx].mean()) if work.forbidden[sy, sx].size else 1.0
    size_um = math.sqrt(max(roi.area, 1)) * um
    cand = Candidate(roi=roi, mean=mean, sd=sd, score=float("nan"), size_um=size_um,
                     rank=0, channels=list(names))
    try:
        cm = _cells(work)
        cand.n_dim, cand.n_bright = cm.count_in((y0, x0, y1, x1), roi.mask)
        cand.dim_seen = cm.n_dim > 0
        cand.kind = "cells" if cand.n_dim else ("empty" if not cand.n_bright else "")
    except Exception:                                              # noqa: BLE001
        cand.n_dim = -1
    if cand.n_bright:
        cand.reason = (f"{cand.n_bright} BRIGHT cell{'s' if cand.n_bright != 1 else ''} inside "
                       f"- better leave {'them' if cand.n_bright != 1 else 'it'} out")
    elif cand.n_dim > 0:
        cand.reason = _cells_reason(cand.n_dim, size_um)
    else:
        cand.reason = _reason(work, names, mean, lsd, size_um, free=freed)
    return cand
