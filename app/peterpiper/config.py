"""
Settings for PeterPiper (this version: peterpiper.APP_NAME / peterpiper.__version__).

Everything the user can change lives in one dataclass so that new options can be
added in one place and will automatically be saved to / loaded from JSON and
written into the Settings sheet of the output workbook.

BLOCK: add new parameters here, give them a default, and they flow everywhere.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


# --------------------------------------------------------------------------
# Experiment description (filled by the start-up dialog, mostly from metadata)
# --------------------------------------------------------------------------
@dataclass
class Experiment:
    nd2_path: str = ""
    out_dir: str = ""
    channels: List[str] = field(default_factory=list)   # user-editable channel names
    n_timepoints: int = 0
    width: int = 0
    height: int = 0
    um_per_px: float = 1.0
    seconds_per_frame: float = 0.0
    bit_depth: int = 16
    objective: str = ""
    export_tiffs: bool = True
    tiff_subdir: str = "tiffs"
    # V3.0: from every frame's time stamp (not saved; read again when a movie opens).
    # Gaps between timepoints more than GAP_TOLERANCE off the median: [(t, seconds)],
    # t = the 1-based timepoint the gap starts at; span_s = first to last frame.
    # 4.1: INFORMATION ONLY - no number anywhere uses the time stamps: every time is
    # (timepoint - baseline) x seconds_per_frame, the interval you set at start-up.
    # (4.4: a movie that changes its time step part-way is the one exception: `parts`.)
    frame_gaps: List[tuple] = field(default_factory=list)
    span_s: float = 0.0
    # 4.4: the PARTS of a movie whose time step itself changes part-way (fast first,
    # then slower ...): [(the 1-based timepoint the part's first step starts at, its
    # time step in s), ...] - from the file's time stamps (find_parts() below, filled
    # by nd2io.describe). [] = ONE time step: every time is timepoint x
    # seconds_per_frame, number for number as before. With several parts the time of a
    # timepoint is the sum of the steps before it (times_s). Saved with a run only
    # when there are several parts (the run's state 'exp' -> 'parts').
    parts: List[tuple] = field(default_factory=list)

    @property
    def n_channels(self) -> int:
        return len(self.channels)

    @property
    def sat_level(self) -> int:
        return (1 << self.bit_depth) - 1

    # ------------------------------------------------ 4.4: the time of every timepoint
    def time_parts(self) -> List[tuple]:
        """4.4: [(first timepoint, time step in s), ...] when this movie has SEVERAL
        time steps; [] when it has one (or the interval is not known): then every
        time is timepoint x seconds_per_frame, exactly as before."""
        if float(self.seconds_per_frame or 0.0) <= 0:
            return []
        return clean_parts(self.parts)

    def times_s(self, n_t: Optional[int] = None):
        """4.4: the time of every timepoint in seconds (numpy array; the first
        timepoint = 0): timepoint x the interval - or, for a movie with several time
        steps, the sum of the steps before it. All 0 when the interval is not known."""
        import numpy as np
        n = max(0, int(self.n_timepoints if n_t is None else n_t))
        p = self.time_parts()
        if p:
            return part_times(p, n)
        return np.arange(n, dtype=float) * float(self.seconds_per_frame or 0.0)

    def parts_text(self) -> str:
        """4.4: '' or the parts in words: 'timepoints 1-30 every 10 s, 31-50 every
        2 min' (timepoint 31 was taken 2 min after timepoint 30)."""
        p = self.time_parts()
        return parts_words(p, self.n_timepoints) if p else ""

    def late_gaps(self) -> List[tuple]:
        """4.4: the uneven gaps that are single late timepoints (ignored for every
        number, as before): all of frame_gaps for a movie with one time step; with
        several parts only the gaps that are off the step of their own part."""
        g = list(self.frame_gaps or [])
        p = self.time_parts()
        if not p:
            return g
        return [(t, s) for t, s in g
                if abs(float(s) - part_step(p, int(t))) > GAP_TOLERANCE * part_step(p, int(t))]

    def time_minutes(self, t: int) -> float:
        """Elapsed minutes at 0-based timepoint index t."""
        p = self.time_parts()
        if p:                                      # 4.4: the sum of the steps
            return float(part_times(p, int(t) + 1)[int(t)]) / 60.0
        return t * self.seconds_per_frame / 60.0

    def total_minutes(self, interval_s: Optional[float] = None) -> float:
        """4.1: first to last timepoint = (timepoints - 1) x YOUR interval (the
        file's time stamps are never used for a number). 0 when not known. 4.4: a
        movie with several time steps: the sum of its steps (interval_s not used)."""
        p = self.time_parts()
        if p:
            n = int(self.n_timepoints)
            return float(part_times(p, n)[-1]) / 60.0 if n > 0 else 0.0
        spf = float(self.seconds_per_frame if interval_s is None else interval_s or 0.0)
        return max(0, int(self.n_timepoints) - 1) * spf / 60.0 if spf > 0 else 0.0

    def recorded_minutes(self) -> float:
        """4.1: the total duration as every result uses it: (timepoints - 1) x the
        interval (V3.0 took the first-to-last time stamp here; no longer)."""
        return self.total_minutes()

    def stamps_note(self, interval_s: Optional[float] = None, limit: int = 3) -> str:
        """4.1: '' when the file's time stamps are even; else the calm note of the
        start window: 'The file's own time stamps vary a little (e.g. timepoint 10
        → 11: 41 s instead of 30 s). PeterPiper uses YOUR interval of 30 s for every
        timepoint in every graph and file.' interval_s: your interval (default the
        experiment's)."""
        p = self.time_parts()
        if p:                  # 4.4: several time steps - only the single late timepoints
            g = self.late_gaps()
            if not g:
                return ""
            ex = "; ".join(f"timepoint {int(t)} → {int(t) + 1}: {duration_text(s)} instead of "
                           f"{duration_text(part_step(p, int(t)))}" for t, s in g[:limit])
            ex += f"; and {len(g) - limit} more" if len(g) > limit else ""
            return (f"The file's own time stamps vary (e.g. {ex}). PeterPiper uses the "
                    f"movie's time steps for every timepoint in every graph and file.")
        g = list(self.frame_gaps or [])
        if not g:
            return ""
        spf = float(self.seconds_per_frame if interval_s is None else interval_s or 0.0)
        parts = [f"timepoint {int(t)} → {int(t) + 1}: {duration_text(s)}" for t, s in g[:limit]]
        ex = "; ".join(parts) + (f"; and {len(g) - limit} more" if len(g) > limit else "")
        if spf <= 0:
            return (f"The file's own time stamps vary (e.g. {ex}). Type your frame interval: "
                    f"PeterPiper uses it for every timepoint in every graph and file.")
        little = all(abs(float(s) - spf) <= spf for _t, s in g)
        return (f"The file's own time stamps vary{' a little' if little else ''} (e.g. {ex} "
                f"instead of {duration_text(spf)}). PeterPiper uses YOUR interval of "
                f"{duration_text(spf)} for every timepoint in every graph and file.")

    def step_change(self) -> Optional[tuple]:
        """4.3: (timepoint the other time step starts at, that step in s, how many
        steps) when the movie itself changes its time step part-way; None otherwise
        (see step_change() below)."""
        return step_change(self.frame_gaps, self.seconds_per_frame)

    def step_warning(self, short: bool = False, interval_s: Optional[float] = None) -> str:
        """'' or what to say about a movie whose time step changes part-way (fast
        first, then slower ...). 4.3: a warning (one interval was used for every
        timepoint, so the times after the change were not right). 4.4: no longer a
        warning - the plain statement that every time follows the movie's own steps
        (time_parts). interval_s: not used any more (kept for older callers)."""
        p = self.time_parts()
        if not p:
            return ""
        if short:
            at = [str(first) for first, _s in p[1:]]
            where = at[0] if len(at) == 1 else ", ".join(at[:-1]) + " and " + at[-1]
            return (f"This movie's time step changes at timepoint{'s' if len(at) > 1 else ''} "
                    f"{where}: every time here follows the movie's own steps.")
        return (f"This movie changes its time step: {self.parts_text()}. Every time (graphs, "
                f"half-times, slopes, every file) uses these steps.")

    def gaps_text(self, limit: int = 4) -> str:
        """V3.0: the uneven gaps in words ('' if none): 'timepoint 1 → 2: 3 h 17 min;
        10 → 11: 54.5 s'. 4.4: for a movie with several time steps only the single
        late timepoints (late_gaps), not the steps of its parts."""
        g = self.late_gaps()
        if not g:
            return ""
        parts = [f"{int(t)} → {int(t) + 1}: {duration_text(s)}" for t, s in g[:limit]]
        more = f"; and {len(g) - limit} more" if len(g) > limit else ""
        return f"timepoint{'s' if len(g) > 1 else ''} " + "; ".join(parts) + more

    def time_axis(self, n_t: int, base: int):
        """(x, label) with 0 at the baseline (0-based index `base`): earlier
        timepoints are negative. Minutes when the frame interval is known."""
        import numpy as np
        p = self.time_parts()
        if p:                          # 4.4: several time steps - the sum of the steps
            return part_minutes(p, n_t, base), "Time from baseline (min)"
        steps = np.arange(n_t, dtype=float) - int(base)
        if self.seconds_per_frame > 0:
            return steps * self.seconds_per_frame / 60.0, "Time from baseline (min)"
        return steps, "Timepoints from baseline"

    def time_label(self, t: int, base: int) -> str:
        """'-4.5 min' / '+3 min' / 'baseline' for the timepoint label."""
        if t == base:
            return "baseline"
        p = self.time_parts()
        if p:                                      # 4.4
            v = float(part_minutes(p, max(int(t), int(base)) + 1, base)[int(t)])
            return f"{v:+.4g} min"
        if self.seconds_per_frame > 0:
            v = (t - base) * self.seconds_per_frame / 60.0
            return f"{v:+.4g} min"
        return f"{t - base:+d}"


GAP_TOLERANCE = 0.2          # V3.0: a gap 20% off the median is reported as uneven

# 4.1: the hover of the start window's time-stamp note
STAMPS_TIP = ("Why your interval: the microscope writes down when each timepoint was really "
              "taken. That can be a few seconds late - for example when adding a drug between "
              "two timepoints takes a little longer. Your experiment is still planned at even "
              "steps, so PeterPiper takes time = (timepoint - baseline) x your interval for "
              "every graph, Excel, Prism and CSV file, every duration and every average across "
              "movies. The recorded time stamps are not used for any number, and the Methods "
              "say so. If the interval below is not what you set on the microscope, change it.")


def duration_text(sec: float) -> str:
    """'54.5 s' / '4 min 10 s' / '3 h 17 min'."""
    sec = float(sec)
    if sec < 120:
        return f"{sec:.3g} s" if sec < 100 else f"{sec:.0f} s"
    if sec < 7200:
        m, s = divmod(int(round(sec)), 60)
        return f"{m} min" + (f" {s} s" if s else "")
    h, m = divmod(int(round(sec / 60.0)), 60)
    return f"{h} h" + (f" {m} min" if m else "")


def uneven_gaps(times_s, tolerance: float = GAP_TOLERANCE) -> List[tuple]:
    """V3.0: [(t, gap seconds)] for gaps between timepoints that differ from the
    median gap by more than `tolerance` x the median (t = 1-based timepoint the gap
    starts at). [] for fewer than 3 time stamps or no usable median."""
    import numpy as np
    ts = np.asarray(times_s, dtype=float)
    if ts.size < 3 or not np.all(np.isfinite(ts)):
        return []
    d = np.diff(ts)
    med = float(np.median(d))
    if med <= 0:
        return []
    return [(int(i) + 1, round(float(d[i]), 3)) for i in range(d.size)
            if abs(d[i] - med) > tolerance * med]


STEP_RUN = 3                 # 4.3: this many odd gaps in a row = the time step changed


def step_change(gaps, interval_s: float = 0.0, min_run: int = STEP_RUN,
                tolerance: float = GAP_TOLERANCE) -> Optional[tuple]:
    """4.3: does the movie itself change its time step part-way (a two-phase time
    loop: fast first, then slow)? gaps: uneven_gaps() - [(t, seconds)]. Found as at
    least `min_run` gaps IN A ROW that agree with each other (within `tolerance`) but
    not with the interval; the longest such stretch wins. Returns (the 1-based
    timepoint it starts at, its time step in s, how many steps) - or None: single
    late timepoints (a drug added between two pictures) are not a change of step."""
    g = sorted((int(t), float(s)) for t, s in (gaps or []))
    spf = float(interval_s or 0.0)
    best: Optional[tuple] = None
    i = 0
    while i < len(g):
        j = i
        while (j + 1 < len(g) and g[j + 1][0] == g[j][0] + 1
               and abs(g[j + 1][1] - g[i][1]) <= tolerance * max(g[i][1], 1e-9)):
            j += 1
        n = j - i + 1
        vals = sorted(s for _t, s in g[i:j + 1])
        step = vals[len(vals) // 2]
        differs = spf <= 0 or abs(step - spf) > tolerance * spf
        if n >= min_run and differs and (best is None or n > best[2]):
            best = (g[i][0], round(step, 3), n)
        i = j + 1
    return best


# --------------------------------------------------------------------------
# 4.4: a movie whose time step changes part-way - its PARTS and its times
# --------------------------------------------------------------------------
# 4.4: the hover of the start window's note for a movie with several time steps
STEPS_TIP = ("Why these steps: this movie was recorded with more than one time step (for "
             "example fast first, then slower). PeterPiper reads the steps from the movie's "
             "own time stamps: a new step counts when at least 3 gaps in a row agree with "
             "each other. The time of a timepoint is the sum of the steps before it - in "
             "every graph, Excel, Prism and CSV file, every half-time and slope and every "
             "average across movies. One picture taken a few seconds late (a drug added "
             "between two timepoints) changes nothing, as before. The Methods name the steps.")


def _clean_step(sec: float) -> float:
    """4.4: a part's time step as a clean number: to 0.01 s, as the start window's
    interval box holds it (to 0.001 s under 1 s, as read from the file)."""
    sec = float(sec)
    return round(sec, 2) if sec >= 1.0 else round(sec, 3)


def find_parts(times_s, min_run: int = STEP_RUN, tolerance: float = GAP_TOLERANCE) -> List[tuple]:
    """4.4: the PARTS of a movie from every timepoint's time stamp (seconds):
    [(the 1-based timepoint the part's first step starts at, its time step in s), ...]
    - or [] when the movie has ONE time step (or too few usable time stamps to tell).

    A part is a run of at least `min_run` gaps IN A ROW that agree with each other
    (within `tolerance`, the same rule as step_change). Shorter stretches - one late
    timepoint, a drug added between two pictures - are no part: they stay with the
    part before them and are ignored for every number, as before. Runs next to each
    other (or with only such late timepoints between them) whose steps agree are one
    part. A part's step = the median of its runs' gaps, as a clean number
    (_clean_step). Example: 30 timepoints every 10 s, then 20 every 2 min ->
    [(1, 10.0), (30, 120.0)]: the step from timepoint 30 to 31 is the first 2 min one."""
    import numpy as np
    try:
        ts = np.asarray(times_s, dtype=float).ravel()
    except (TypeError, ValueError):
        return []
    if ts.size < 2 * min_run + 1 or not np.all(np.isfinite(ts)):
        return []
    d = np.diff(ts)
    runs = []                                  # (index of the first gap, its gaps)
    i = 0
    while i < d.size:
        j = i
        while j + 1 < d.size and abs(d[j + 1] - d[i]) <= tolerance * max(d[i], 1e-9):
            j += 1
        if j - i + 1 >= min_run:
            runs.append((i, d[i:j + 1]))
        i = j + 1
    merged: List[list] = []                    # [index of the first gap, [gaps, ...]]
    for start, gaps in runs:
        if merged:
            med = float(np.median(np.concatenate(merged[-1][1])))
            if abs(float(np.median(gaps)) - med) <= tolerance * max(med, 1e-9):
                merged[-1][1].append(gaps)
                continue
        merged.append([start, [gaps]])
    if len(merged) < 2:
        return []
    out = []
    for k, (start, gl) in enumerate(merged):
        step = _clean_step(float(np.median(np.concatenate(gl))))
        if not step > 0:
            return []
        out.append((1 if k == 0 else int(start) + 1, step))
    return clean_parts(out)


def clean_parts(parts) -> List[tuple]:
    """4.4: parts as [(int first timepoint, float step), ...] when they are usable
    (at least two, the first at timepoint 1, each starting later than the one before,
    every step > 0 and finite); [] otherwise = one time step. Also reads the lists a
    saved run holds."""
    import math
    out = []
    try:
        for first, step in parts or []:
            first, step = int(first), float(step)
            if not (step > 0 and math.isfinite(step)) or first < 1:
                return []
            if (not out and first != 1) or (out and first <= out[-1][0]):
                return []
            out.append((first, step))
    except (TypeError, ValueError):
        return []
    return out if len(out) >= 2 else []


def parts_of(exp) -> List[tuple]:
    """4.4: exp.time_parts() - [] for an experiment object that has none (one time
    step, or a stand-in object without the method)."""
    f = getattr(exp, "time_parts", None)
    try:
        return list(f()) if callable(f) else []
    except Exception:                                              # noqa: BLE001
        return []


def parts_words(parts, n_timepoints: int = 0) -> str:
    """4.4: the parts in words: 'timepoints 1-30 every 10 s, 31-50 every 2 min'
    (timepoint 31 was taken 2 min after timepoint 30). n_timepoints: the movie's
    (0 = not known: the last part reads 'from 31 on')."""
    T = int(n_timepoints or 0)
    out = []
    for k, (first, step) in enumerate(parts):
        a = 1 if k == 0 else int(first) + 1
        b = int(parts[k + 1][0]) if k + 1 < len(parts) else T
        rng = f"{a}-{b}" if b > a else (f"{a}" if b == a else f"from {a} on")
        out.append(f"{rng} every {step_text(step)}")
    return "timepoints " + ", ".join(out)


def step_text(sec: float) -> str:
    """4.4: a time step in words, EXACT (duration_text rounds to 3 digits): '10 s',
    '10.01 s', '0.125 s', '2 min', '2 min 30 s', '1 h', '150.5 s'."""
    sec = float(sec)
    if sec >= 120 and abs(sec - round(sec)) < 1e-9:
        whole = int(round(sec))
        if whole < 7200:
            m, s = divmod(whole, 60)
            return f"{m} min" + (f" {s} s" if s else "")
        if whole % 60 == 0:
            h, m = divmod(whole // 60, 60)
            return f"{h} h" + (f" {m} min" if m else "")
    return f"{sec:.10g} s"


def part_step(parts, timepoint: int) -> float:
    """4.4: the time step (s) from this 1-based timepoint to the next one."""
    step = float(parts[0][1])
    for first, s in parts:
        if int(timepoint) >= int(first):
            step = float(s)
    return step


def part_times(parts, n_t: int):
    """4.4: the time (s) of timepoints 0 .. n_t - 1 of a movie with several parts:
    the sum of the steps before each (the first timepoint = 0). The same parts
    always give the same numbers, so movies recorded the same way share one time
    axis. parts: clean_parts()."""
    import numpy as np
    n_t = max(0, int(n_t))
    out = np.zeros(n_t, dtype=float)
    t0 = 0.0
    for k, (first, step) in enumerate(parts):
        a = int(first) - 1                              # 0-based timepoint the part starts at
        b = int(parts[k + 1][0]) - 1 if k + 1 < len(parts) else max(a, n_t - 1)
        idx = np.arange(a, min(b, n_t - 1) + 1)
        out[idx] = t0 + (idx - a) * float(step)
        t0 = t0 + (b - a) * float(step)
    return out


def part_minutes(parts, n_t: int, base: int):
    """4.4: minutes from the baseline (0-based timepoint index `base`; earlier
    timepoints negative) for timepoints 0 .. n_t - 1 of a movie with several parts."""
    n_t, b = max(0, int(n_t)), max(0, int(base))
    ts = part_times(parts, max(n_t, b + 1))
    return (ts[:n_t] - ts[b]) / 60.0


def part_index(parts, n_t: int, base: int, minutes: float) -> int:
    """4.4: the 0-based timepoint nearest to a time (minutes from the baseline) in a
    movie with several parts; -1 / n_t when the time is more than half a step before
    the first / after the last timepoint (as rounding does for one time step)."""
    import numpy as np
    n_t = int(n_t)
    if n_t <= 0:
        return -1
    x = part_minutes(parts, n_t, base)
    v = float(minutes)
    if v < x[0] - part_step(parts, 1) / 120.0:
        return -1
    if v > x[-1] + part_step(parts, n_t) / 120.0:
        return n_t
    return int(np.argmin(np.abs(x - v)))


# --------------------------------------------------------------------------
# Analysis settings
# --------------------------------------------------------------------------
@dataclass
class Settings:
    # --- which channel drives detection, and what we are measuring ---
    ref_channel: int = 0                 # index into Experiment.channels
    roi_mode: str = "nucleus"            # "nucleus" | "cytoplasm"
    seg_timepoint: int = 1               # 1-based, shown to the user

    # --- nucleus detection ---
    smooth_sigma_px: float = 2.0         # Gaussian smoothing before thresholding
    background_radius_px: float = 60.0   # local-background scale; > nuclear radius
    threshold_factor: float = 1.0        # multiplies the automatic threshold
    core_fraction: float = 0.0           # keep pixels > frac * object's own bright level
    min_area_um2: float = 30.0
    max_area_um2: float = 900.0
    split_touching: bool = True
    split_strength: float = 4.0          # lower splits more readily
    shrink_px: int = 1                   # erode outline inward
    min_solidity: float = 0.80           # 0 disables
    exclude_border: bool = True
    max_shared_border: float = 0.35      # reject watershed fragments; 0 disables
    reject_attached: bool = True         # reject pieces cut off a rejected clump

    # --- optional "only expressing cells" pre-filter ---
    sensor_filter: bool = False
    sensor_channel: int = 1
    min_sensor_signal: float = 50.0      # counts above local background

    # --- cytoplasm (perinuclear ring) ---
    ring_width_um: float = 3.0           # ring thickness outward from nuclear edge
    ring_gap_um: float = 0.5             # gap between nucleus edge and ring start
    ring_exclude_neighbour_um: float = 1.0   # keep clear of neighbouring nuclei
    ring_min_signal_frac: float = 0.0    # drop ring pixels dimmer than frac*nuc signal

    # --- tracking ---
    track_mode: str = "resegment"        # "resegment" | "shift" | "static"
    max_shift_px: int = 25               # largest expected movement per timepoint
    min_overlap: float = 0.15            # IoU needed to call it the same cell
    max_area_change: float = 1.8         # refuse a match that grows/shrinks more than this

    # --- automatic quality control after tracking ---
    qc_enabled: bool = True              # exclude cells that fail QC automatically
    qc_max_lost_frac: float = 0.20       # fraction of timepoints not re-detected
    qc_max_area_jump: float = 2.0        # largest frame-to-frame area ratio
    qc_min_snr: float = 3.0              # signal / background noise, reference channel
    qc_max_saturated_frac: float = 0.02  # fraction of ROI pixels saturated
    qc_spike_sigma: float = 6.0          # one-frame artefact size in robust SDs; 0 disables
    expr_gate: float = 5.0               # biosensor gate, x background noise at baseline

    # --- channel roles and extra compartments (v1.7) ---
    channel_roles: List[str] = field(default_factory=list)   # per channel: nuclear/cell/mito/other
    compartments: List[str] = field(default_factory=list)    # extra: 'cytoplasm', 'mito'
    cell_max_um: float = 30.0            # a cell territory never reaches further than this
    mito_k: float = 3.0                  # mitochondria: x local noise above background
    ref_preblur_um: float = 0.0          # blur before finding cells (old mito method)
    cell_finder: str = ""                # "" = nucleus finder; "cell" / "mito" = whole cells
                                         # from a fill / mito channel (no nuclear stain)
    natural_cutoff: float = -3.0         # start excluded below this naturalness (0 = typical)
    qc_min_area_frac: float = 0.35       # smaller than this x the median cell = speck; 0 off

    # --- responders only: drop cells that never leave +/- resp_threshold of baseline
    resp_enabled: bool = False          # off: cells are chosen in the image / in Excel
    resp_threshold: float = 0.10         # 0.10 = must change by more than 10% from F0
    # what decides it: "any channel", or "; "-separated "F/F0 - <ch>" / "R/R0 - <a>/<b>";
    # a cell is kept if ANY listed quantity responds. Names missing from a file are
    # ignored (all missing -> any channel). 480 = GFP, 647 = Cy5.
    resp_quantity: str = "F/F0 - GFP; R/R0 - GFP/Cy5"
    resp_direction: str = "either"       # "either" (+/-), "rise", "fall"

    # --- display ---
    ui_font_pt: float = 0.0              # text size of the whole app; 0 = Windows default
    ui_theme: str = "midnight"            # V2.9: "midnight" (dark) | "daylight" (light)
    ui_fold_steps: bool = True           # V2.9: the steps you are not on fold to their title
    # 4.5: the order of the cell list beside the graph (traces.sort_text): "xbg" = the
    # brightest over background first, "cell" = by cell number; a "-" at the end = the
    # other way round. Only the rows of the list - no number or file depends on it
    ui_cell_sort: str = "xbg"
    # V3.0 ratio check (k x the noise of the ROI's mean). 4.1: still read from older
    # settings files, but it leaves nothing out any more (every value is kept)
    ratio_min_snr: float = 5.0
    # 4.1: cells whose ROI mean is below this x the background region's mean (same
    # channel, baseline timepoint) are FLAGGED ('low vs background') - never left
    # out. measure.set_low_bg / Measurements.low_vs_bg. 0 = no flag
    low_bg_multiple: float = 1.5
    # v2.1: 'Follow [compartment] - measure [channels]' rows, e.g. [["nucleus", ["GFP", "Cy5"]]]
    follow_rows: List[list] = field(default_factory=list)
    export_list: List[str] = field(default_factory=list)    # your remembered export list
    prism_template: str = ""            # a Prism-saved .pzfx whose graphs are reused
    drift_from: int = 2                 # baseline drift slope: straight line through
    drift_to: int = 9                   #   timepoints drift_from..drift_to
    play_fps: float = 8.0
    # 4.3: 'Smaller previews' when a movie does not fit in memory (display only - see
    # gui/framecache.py; never used to draw, track or measure)
    small_previews: bool = False
    seen_prismgraph: bool = False       # v2.2: the .prism graphs were offered once
    seen_methods: bool = False          # v2.3: the Methods text file was offered once
    track_size_tol: float = 0.25        # v2.2: tracked ROI area within +/- this of the drawn size

    # --- v2.3: tracking rules, e.g. "Track [whole cell] using [mRuby] [WITH] intensity in [GFP]"
    # one dict per rule: {"comp": "cell", "a": "mRuby", "mode": "with", "b": "GFP"}
    # (channel NAMES; mode only / with / and / if - see rules.py). Replaces follow_rows.
    track_rules: List[dict] = field(default_factory=list)
    max_move_um: float = 3.0            # largest movement of a cell between two timepoints
    gate_snr: float = 5.0               # IF rule: the second channel must be this x its noise
    overlap_k: float = 3.0              # AND rule: pixel kept if second channel > bg + k x noise
    # --- v2.3: how graphs look (live graph panel, PNG and Prism export) - see graphstyle.py
    graph_style: dict = field(default_factory=dict)
    # --- v2.3: remembering earlier analyses of the same .nd2 (history.py)
    autosave_sessions: bool = True      # keep the session (ROIs + tracking) saved as you work
    ask_previous_runs: bool = True      # on opening an .nd2 analysed before: offer to load it

    # --- automatic tuning ---
    auto_tuned: str = ""                 # summary of the last auto-tune, for the record

    # --- background ROI ---
    background_box_um: float = 25.0      # smallest automatic box (and the hand-drawn default)
    background_max_um: float = 150.0     # the automatic region starts this large (V2.5: 150,
                                         # it may hold non-transfected cells)
    bg_v25: bool = False                 # V2.5: the old 120 um default was moved to 150 once
    sd_v29: bool = False                 # V3.0: a saved SEM (the old default) became SD once

    # --- normalisation / export ---
    baseline_timepoint: int = 1          # 1-based; the dropdown default in Excel
    write_ratio_sheets: bool = True
    normalisation: str = "F/F0"          # fold change, baseline reads 1.0

    # ---------------------------------------------------------------- helpers
    def area_limits_px(self, um_per_px: float) -> tuple[float, float]:
        a = um_per_px * um_per_px
        return self.min_area_um2 / a, self.max_area_um2 / a

    def px(self, microns: float, um_per_px: float) -> float:
        return microns / um_per_px if um_per_px > 0 else microns


# --------------------------------------------------------------------------
# Persistence: remember the last-used settings between runs
# --------------------------------------------------------------------------
def _settings_file() -> Path:
    import os
    custom = os.environ.get("PETERPIPER_HOME")          # set by IT / testing: keep all here
    from . import users
    base = users.home()                             # V2.9: the user's own folder
    base.mkdir(parents=True, exist_ok=True)
    new = base / "settings.json"
    # PeterPiper 1.0 starts empty: no settings are taken over from PD4nav
    olds = [] if custom or not users.gets_old_data() else [
        Path.home() / d / "settings.json" for d in users.OLD_HOMES]
    old = next((o for o in olds if o.exists()), None)
    if not new.exists() and old is not None:        # carry earlier settings over once
        try:
            new.write_bytes(old.read_bytes())
        except OSError:
            pass
    # V2.6: the Compare window's remembered colours / cell lines / groups, once
    for name in ("compare_colours.json", "compare_window.json"):
        dst = base / name
        src = next((o.parent / name for o in olds if (o.parent / name).exists()), None)
        if not dst.exists() and src is not None:
            try:
                dst.write_bytes(src.read_bytes())
            except OSError:
                pass
    return base / "settings.json"


# 4.3: a settings file that is there but could not be read is never written over
# (before, the standard settings silently took its place at the next save), and a
# damaged one is put aside. settings_note() is what to tell the user, once.
_NO_SAVE: set = set()
_note = ""
DAMAGED_NAME = "settings (damaged).json"


def _read_blob(p: Path) -> tuple[Optional[dict], str]:
    """(the file's contents, 'ok') - or (None, 'missing' | 'locked' | 'damaged')."""
    import time
    text = None
    for _ in range(3):
        try:
            text = p.read_text(encoding="utf-8")
            break
        except FileNotFoundError:
            return None, "missing"
        except OSError:                             # in use (a sync app, a scanner)
            time.sleep(0.15)
        except ValueError:                          # not text at all
            return None, "damaged"
    if text is None:
        return None, "locked"
    try:
        blob = json.loads(text)
        if not isinstance(blob, dict):
            raise ValueError("not a dict")
    except ValueError:
        return None, "damaged"
    return blob, "ok"


def settings_note(clear: bool = True) -> str:
    """4.3: '' or what happened to the saved settings at the last load (plain
    words, for the user). Asked once: clear empties it."""
    global _note
    n = _note
    if clear:
        _note = ""
    return n


def save_settings(settings: Settings, experiment: Optional[Experiment] = None) -> None:
    """Best-effort save; never raise into the GUI. 4.3: the file is either fully
    the old or fully the new one (safety.replace_own_file)."""
    try:
        p = _settings_file()
        if str(p) in _NO_SAVE:                     # could not be read: left alone
            return
        blob = {"settings": dataclasses.asdict(settings)}
        if experiment is None:                     # V2.9: keep the last folders
            old, _state = _read_blob(p)
            for k in ("last_dir", "last_out"):
                if old is not None and k in old:
                    blob[k] = old[k]
        if experiment is not None:
            blob["last_dir"] = str(Path(experiment.nd2_path).parent) if experiment.nd2_path else ""
            blob["last_out"] = experiment.out_dir
        from .safety import replace_own_file
        with replace_own_file(p) as stream:
            stream.write(json.dumps(blob, indent=2).encode("utf-8"))
    except Exception:
        pass


def load_settings() -> tuple[Settings, dict]:
    """Return (settings, extras). Unknown / renamed keys are ignored."""
    global _note
    s = Settings()
    extras: dict = {}
    try:
        p = _settings_file()
        blob, state = _read_blob(p)
        if state == "locked":
            _NO_SAVE.add(str(p))
            _note = ("Your saved settings could not be read just now (the file is in use by "
                     "another program), so PeterPiper started with the standard settings. "
                     "Your saved settings are untouched: close PeterPiper and open it again.")
        else:
            _NO_SAVE.discard(str(p))
        if state == "damaged":
            import os
            try:
                os.replace(p, p.with_name(DAMAGED_NAME))
                _note = ("Your saved settings file was damaged, so PeterPiper started with "
                         f"the standard settings. The damaged file is kept as '{DAMAGED_NAME}' "
                         f"in {p.parent}.")
            except OSError:
                _NO_SAVE.add(str(p))
        known = {f.name for f in dataclasses.fields(Settings)}
        for k, v in ((blob or {}).get("settings") or {}).items():
            if k in known:
                setattr(s, k, v)
        extras = {k: v for k, v in (blob or {}).items() if k != "settings"}
    except Exception:
        pass
    if not s.bg_v25:                     # V2.5: the automatic background starts at 150 um
        if abs(float(s.background_max_um) - 120.0) < 1e-9:     # (120 was the old default)
            s.background_max_um = 150.0
        # ... and a graph look still at the old (V2.3/V2.4) defaults takes the new
        # template defaults; anything the user changed is kept
        gs = dict(s.graph_style or {})
        for k, old, new in (("mean_colour", "#000000", "#28D2F0"), ("mean_width", 1.0, 0.59),
                            ("symbol_size", 3.0, 4.32), ("font_pt", 12.0, 18.0)):
            if k in gs and (gs[k] == old if isinstance(old, str) else
                            abs(float(gs[k]) - old) < 1e-9):
                gs[k] = new
        s.graph_style = gs
        s.bg_v25 = True
    if not s.sd_v29:                     # V3.0: mean ± SD is the default everywhere; SEM was
        gs = dict(s.graph_style or {})   # only ever saved as the old default - choose it
        if gs.get("error") == "SEM":     # again under Error if you want it
            gs["error"] = "SD"
        s.graph_style = gs
        s.sd_v29 = True
    return s, extras
