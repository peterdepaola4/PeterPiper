"""
4.5 Smart detect: what PeterPiper remembers about one KIND of movie, and how it
learns which cells you keep.

A kind of movie (for one person - the memory is a file in your own profile):
the channel names, the objective and pixel size, and what is outlined on which
channel (nucleus and / or whole cell; the first one leads).

One memory file per kind (<your profile>/Smart detect/<id>.json) holds how movies
of this kind are done, every cell you were shown with your answer, and a log of
how often PeterPiper's own guess - written down BEFORE your answer - was your
answer. Nothing leaves the computer; 'forget' removes the file.

The cells themselves are outlined by AUTO-DETECT, unchanged. The learner only
decides which of them are kept. All of it is fixed and repeatable:

1  Numbers per cell (the definitions of the trained auto-detect, detectors.py):
   area (um2; its natural log is used), circularity (4 pi A / P^2), within
   EDGE_UM of the image edge (0 / 1), and per channel the signal-to-noise (mean
   inside minus the 25th percentile of a 3 um ring around it, over that channel's
   background pixel noise; log(1 + max(0, .)) is used) and the relative
   brightness (signal-to-noise / the REL_PCT-th percentile of the movie's cells).
2  The rule: a logistic regression on those numbers, each standardised with the
   mean and SD of the cells learned from; ridge penalty L2 on the weights (not on
   the intercept); fitted by Newton's method from zero, so the same answers always
   give the same rule. p = the chance that you keep the cell; kept at p >= 0.5.
3  Unsure: SURE_LO < p < SURE_HI. Those cells are asked one by one (the least sure
   first, at most MAX_ASK per movie). Until MIN_CELLS answers with MIN_EACH kept
   and MIN_EACH left out exist nothing is learned: every cell AUTO-DETECT found is
   kept and the unusual ones (dim, small, big, at the edge) are asked.
4  Spot checks: SPOT cells the rule is sure about are asked as well, chosen by a
   random generator seeded with the movie's fingerprint (the same movie gets the
   same ones) and mixed in among the others. Once the rule is trusted - at least
   TRUST_RIGHT of its last TRUST_N guesses were your answer - only one movie in
   SPOT_EVERY gets a (single) spot check, so a movie of a kind it knows is two
   clicks: the whole picture, and what the movie was. The score keeps being
   measured; when it drops, the spot checks come back by themselves.
5  Honest score: once a rule exists, its guess for every cell asked one by one is
   stored before the answer; 'agreed with you on 46 of the last 50' counts exactly
   those (cells asked while nothing was learned yet are not counted). For a list
   of earlier analyses, held_out() leaves each analysis out in turn, fits the rule
   on the others and scores it on the one it did not see.

Nothing here is promised to work: the numbers shown are the ones measured.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np

from . import __version__

KIND = "PeterPiper smart detect memory"
COMPS = ("nucleus", "cell")      # 4.5: nucleus and whole cell only
COMP_WORDS = {"nucleus": "nucleus", "cell": "whole cell"}
MIN_CELLS = 20                   # nothing is learned from fewer answers ...
MIN_EACH = 5                     # ... or with fewer than this many kept / left out
SURE_LO, SURE_HI = 0.25, 0.75    # between them: unsure
MAX_ASK = 6                      # unsure cells asked one by one, per movie
SPOT = 2                         # cells it is sure about, asked anyway
L2 = 1.0                         # ridge penalty of the logistic regression
EDGE_UM = 6.0
REL_PCT = 95.0
LAST = 50                        # 'agreed with you on .. of the last 50'
TRUST_N, TRUST_RIGHT = 30, 27    # trusted: this many of the last TRUST_N guesses right
SPOT_EVERY = 3                   # then: one spot check in one movie of this many
LOG_KEPT = 500                   # answers remembered for the score
MAX_MOVIES = 400                 # movies remembered per kind (the oldest go)
ProgressFn = Optional[Callable[[float, str], bool]]


# ======================================================================
#  A kind of movie
# ======================================================================
def um_text(um: float) -> str:
    return f"{float(um):.3g}"


def movie_sig(channels: Sequence[str], um: float, objective: str = "") -> str:
    """What makes two movies 'the same kind' before anything is outlined: the
    channel names in the movie's order, the objective and the pixel size."""
    return json.dumps([[str(c) for c in channels], str(objective or "").strip(), um_text(um)])


def plan_text(plan: Sequence[dict]) -> str:
    """'nucleus on DAPI + whole cell on GFP'."""
    return " + ".join(f"{COMP_WORDS.get(p['comp'], p['comp'])} on {p['channel']}"
                      for p in plan or [])


def uses_of(plan: Sequence[dict], channels: Sequence[str]) -> Dict[str, str]:
    """{channel name: 'nucleus' | 'cell' | ''} - what each channel is outlined for."""
    out = {str(c): "" for c in channels}
    for p in plan or []:
        if p.get("channel") in out and not out[p["channel"]]:
            out[p["channel"]] = str(p.get("comp") or "")
    return out


def plan_from_uses(uses: Dict[str, str], channels: Sequence[str],
                   lead: str = "") -> List[dict]:
    """The plan for {channel: compartment}: one channel per compartment (the first
    in the movie's order), the compartment `lead` first (else the nucleus)."""
    plan = []
    for comp in COMPS:
        ch = next((str(c) for c in channels if uses.get(str(c)) == comp), None)
        if ch is not None:
            plan.append({"comp": comp, "channel": ch})
    plan.sort(key=lambda p: (p["comp"] != lead, COMPS.index(p["comp"])))
    return plan


@dataclass
class Memory:
    channels: List[str]
    um: float
    objective: str = ""
    plan: List[dict] = field(default_factory=list)     # [{"comp", "channel"}], lead first
    outline_steps: Optional[int] = None                # the outline chosen (None: not asked)
    cell_type: str = ""                                # confirmed last (fills the next card)
    asked_earlier: bool = False                        # 'Learn from your earlier analyses?' was asked
    movies: List[dict] = field(default_factory=list)   # {key, name, when, source, feat, kept, asked}
    log: List[dict] = field(default_factory=list)      # {when, guess, answer, p, spot}
    created: str = ""
    used: str = ""
    version: str = __version__
    _model: Optional[dict] = field(default=None, repr=False, compare=False)
    _model_n: int = field(default=-1, repr=False, compare=False)

    # ------------------------------------------------------------- words
    @property
    def sig(self) -> str:
        return movie_sig(self.channels, self.um, self.objective)

    @property
    def id(self) -> str:
        text = json.dumps([self.sig, [[p["comp"], p["channel"]] for p in self.plan]])
        return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]

    @property
    def comp(self) -> str:
        return str(self.plan[0]["comp"]) if self.plan else "nucleus"

    @property
    def channel(self) -> str:
        return str(self.plan[0]["channel"]) if self.plan else ""

    def name(self) -> str:
        """'nucleus on DAPI · DAPI, GFP, Cy5 · Plan Apo 20x'."""
        bits = [plan_text(self.plan) or "not set", ", ".join(self.channels)]
        if self.objective:
            bits.append(self.objective)
        return " · ".join(bits)

    def uses(self) -> Dict[str, str]:
        return uses_of(self.plan, self.channels)

    # ----------------------------------------------------------- examples
    def n_cells(self) -> int:
        return sum(len(m.get("kept") or []) for m in self.movies)

    def has_movie(self, key: str) -> bool:
        return bool(key) and any(m.get("key") == key for m in self.movies)

    def add_movie(self, key: str, name: str, feat: Dict[str, Sequence[float]],
                  kept: Sequence[int], asked: Optional[Sequence[int]] = None,
                  source: str = "smart", run: str = "") -> None:
        """One movie's cells with your answers (a movie done again replaces itself)."""
        n = len(kept)
        rec = dict(key=str(key), name=str(name), when=_now(), source=str(source),
                   run=str(run),
                   feat={k: [float(v) for v in vals] for k, vals in feat.items()},
                   kept=[int(bool(v)) for v in kept],
                   asked=[int(bool(v)) for v in (asked if asked is not None else [0] * n)])
        self.movies = [m for m in self.movies if not key or m.get("key") != key] + [rec]
        self.movies = self.movies[-MAX_MOVIES:]
        self._model_n = -1

    def model(self) -> Optional[dict]:
        """The rule learned from every movie remembered (None: too few answers)."""
        if self._model_n != len(self.movies):
            self._model = fit_movies(self.movies, self.channels)
            self._model_n = len(self.movies)
        return self._model

    # -------------------------------------------------------------- score
    def note_answer(self, guess: bool, answer: bool, p: Optional[float] = None,
                    spot: bool = False) -> None:
        """One cell asked: the guess made before the answer, and the answer."""
        self.log.append(dict(when=_now(), guess=int(bool(guess)), answer=int(bool(answer)),
                             p=None if p is None else round(float(p), 4), spot=int(bool(spot))))
        self.log = self.log[-LOG_KEPT:]

    def take_back_answer(self) -> None:
        """'Back': the last answer is asked again, so it is not counted twice."""
        if self.log:
            self.log.pop()

    def score(self, last: int = LAST) -> tuple:
        """(agreed, asked) over the last `last` cells asked one by one."""
        rows = self.log[-int(last):]
        return sum(1 for r in rows if r.get("guess") == r.get("answer")), len(rows)

    def trusted(self) -> bool:
        """It knows this kind: TRUST_RIGHT of its last TRUST_N guesses were your answer."""
        a, n = self.score(TRUST_N)
        return n >= TRUST_N and a >= TRUST_RIGHT

    def spots_for(self, key: str) -> int:
        """How many spot checks the movie with this fingerprint gets: SPOT, or - once
        trusted - one in every SPOT_EVERY-th movie (which ones: fixed by the fingerprint)."""
        if not self.trusted():
            return SPOT
        h = int(hashlib.sha1(("spot" + str(key)).encode("utf-8")).hexdigest()[:8], 16)
        return 1 if h % SPOT_EVERY == 0 else 0

    def spot_score(self) -> tuple:
        """(agreed, asked) over every spot check remembered (cells it was sure of)."""
        rows = [r for r in self.log if r.get("spot")]
        return sum(1 for r in rows if r.get("guess") == r.get("answer")), len(rows)

    # --------------------------------------------------------------- file
    def to_dict(self) -> dict:
        return dict(kind=KIND, id=self.id, channels=list(self.channels), um=float(self.um),
                    objective=self.objective, plan=list(self.plan),
                    outline_steps=self.outline_steps, cell_type=self.cell_type,
                    asked_earlier=bool(self.asked_earlier),
                    movies=self.movies, log=self.log, created=self.created, used=self.used,
                    version=self.version)

    @staticmethod
    def from_dict(d: dict) -> Optional["Memory"]:
        if not isinstance(d, dict) or d.get("kind") != KIND or not d.get("channels"):
            return None
        plan = [dict(comp=str(p.get("comp")), channel=str(p.get("channel")))
                for p in d.get("plan") or [] if isinstance(p, dict) and p.get("comp") in COMPS]
        steps = d.get("outline_steps")
        return Memory(channels=[str(c) for c in d["channels"]], um=float(d.get("um") or 1.0),
                      objective=str(d.get("objective") or ""), plan=plan,
                      outline_steps=None if steps is None else int(steps),
                      cell_type=str(d.get("cell_type") or ""),
                      asked_earlier=bool(d.get("asked_earlier")),
                      movies=[m for m in d.get("movies") or [] if isinstance(m, dict)],
                      log=[r for r in d.get("log") or [] if isinstance(r, dict)],
                      created=str(d.get("created") or ""), used=str(d.get("used") or ""),
                      version=str(d.get("version") or ""))


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def folder() -> Path:
    """<your profile>/Smart detect - one .json per kind of movie."""
    from .config import _settings_file
    d = _settings_file().parent / "Smart detect"
    d.mkdir(parents=True, exist_ok=True)
    return d


def path_of(mem: Memory) -> Path:
    return folder() / f"{mem.id}.json"


def save(mem: Memory) -> Path:
    if not mem.created:
        mem.created = _now()
    mem.used = _now()
    p = path_of(mem)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(mem.to_dict()), encoding="utf-8")
    tmp.replace(p)
    return p


def listing(sig: Optional[str] = None) -> List[Memory]:
    """Your memories (only those of this kind of movie, if given), last used first."""
    out = []
    for p in sorted(folder().glob("*.json")):
        try:
            m = Memory.from_dict(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            m = None
        if m is not None and (sig is None or m.sig == sig):
            out.append(m)
    return sorted(out, key=lambda m: m.used, reverse=True)


def find(channels: Sequence[str], um: float, objective: str = "") -> Optional[Memory]:
    """The memory used last for movies with these channels, objective and pixel
    size (None: a new kind - starts from nothing)."""
    got = [m for m in listing(movie_sig(channels, um, objective)) if m.plan]
    return got[0] if got else None


def forget(mem: Memory) -> bool:
    """Remove what was learned for this kind (the file goes to the Recycle Bin /
    Trash where that works, else it is deleted)."""
    p = path_of(mem)
    if not p.exists():
        return False
    try:
        from . import platforms
        if platforms.move_to_trash(str(p)) == "":
            return True
    except Exception:                                              # noqa: BLE001
        pass
    try:
        p.unlink()
        return True
    except OSError:
        return False


# ======================================================================
#  The numbers per cell
# ======================================================================
def columns(channels: Sequence[str]) -> List[str]:
    return ["area", "circ", "edge"] + [pre + str(c) for c in channels
                                       for pre in ("snr_", "rel_")]


def features(stack: np.ndarray, rois: Sequence, channels: Sequence[str],
             um: float) -> Dict[str, List[float]]:
    """{name: one value per ROI} on one frame (C x H x W raw counts): area (um2),
    circ, edge and per channel snr_<name>, rel_<name> (see the module text)."""
    from . import manual
    from . import rules as RL
    from .detectors import _circ
    st = np.asarray(stack)
    if st.ndim == 2:
        st = st[None]
    names = [str(c) for c in channels][:st.shape[0]]
    H, W = st.shape[-2:]
    um = max(float(um), 1e-6)
    rim = int(round(EDGE_UM / um))
    feat: Dict[str, List[float]] = {
        "area": [float(r.area) * um * um for r in rois],
        "circ": [float(_circ(np.asarray(r.mask, bool))) for r in rois],
        "edge": [float(r.bbox[0] < rim or r.bbox[1] < rim or r.bbox[2] > H - rim
                       or r.bbox[3] > W - rim) for r in rois]}
    norm = RL.make_norm(st)
    for c, name in enumerate(names):
        noise = float(norm.noise[c])
        s = np.array([manual._snr(st[c], r, um, noise) for r in rois], float)
        s = np.nan_to_num(s, nan=0.0, posinf=0.0, neginf=0.0)
        top = float(np.percentile(s, REL_PCT)) if s.size else 1.0
        feat["snr_" + name] = [float(v) for v in s]
        feat["rel_" + name] = [float(v) for v in s / max(top, 1e-6)]
    return feat


def matrix(feat: Dict[str, Sequence[float]], channels: Sequence[str]) -> np.ndarray:
    """cells x numbers, in the order of columns() (a number a movie does not have: 0)."""
    n = len(feat.get("area") or [])
    cols = []
    for name in columns(channels):
        v = np.asarray(feat.get(name) if feat.get(name) is not None else np.zeros(n), float)
        if v.shape[0] != n:
            v = np.zeros(n)
        v = np.nan_to_num(v, nan=0.0, posinf=0.0, neginf=0.0)
        if name == "area":
            v = np.log(np.maximum(v, 1e-3))
        elif name.startswith("snr_"):
            v = np.log1p(np.clip(v, 0.0, None))
        cols.append(v)
    return np.stack(cols, axis=1) if cols else np.zeros((n, 0))


# ======================================================================
#  The rule
# ======================================================================
def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0)))


def fit(X: np.ndarray, y: Sequence[int], l2: float = L2) -> Optional[dict]:
    """The logistic rule for cells X (rows) with answers y (1 kept, 0 left out);
    None when there are too few answers (MIN_CELLS, MIN_EACH)."""
    X = np.asarray(X, float)
    y = np.asarray(y, float).ravel()
    n = int(y.size)
    kept = int(y.sum())
    if n < MIN_CELLS or kept < MIN_EACH or n - kept < MIN_EACH or X.shape[0] != n:
        return None
    mean = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd < 1e-9] = 1.0
    A = np.hstack([(X - mean) / sd, np.ones((n, 1))])
    d = A.shape[1]
    R = np.eye(d) * float(l2)
    R[-1, -1] = 0.0
    w = np.zeros(d)
    for _ in range(60):
        p = _sigmoid(A @ w)
        g = A.T @ (p - y) + R @ w
        Hm = (A.T * (p * (1.0 - p))) @ A + R + 1e-8 * np.eye(d)
        step = np.linalg.solve(Hm, g)
        big = float(np.abs(step).max())
        if big > 5.0:                               # (a far step: shortened)
            step *= 5.0 / big
        w = w - step
        if big < 1e-9:
            break
    return dict(mean=[float(v) for v in mean], sd=[float(v) for v in sd],
                w=[float(v) for v in w[:-1]], b=float(w[-1]), n=n, kept=kept, l2=float(l2))


def predict(model: dict, X: np.ndarray) -> np.ndarray:
    """p (the chance that you keep it) per cell."""
    X = np.asarray(X, float)
    z = ((X - np.asarray(model["mean"])) / np.asarray(model["sd"])) @ np.asarray(model["w"]) \
        + float(model["b"])
    return _sigmoid(z)


def _stack_movies(movies: Sequence[dict], channels: Sequence[str]):
    Xs, ys = [], []
    for m in movies:
        kept = list(m.get("kept") or [])
        X = matrix(m.get("feat") or {}, channels)
        if X.shape[0] != len(kept) or not kept:
            continue
        Xs.append(X)
        ys.append(np.asarray(kept, float))
    if not Xs:
        return np.zeros((0, len(columns(channels)))), np.zeros(0)
    return np.vstack(Xs), np.concatenate(ys)


def fit_movies(movies: Sequence[dict], channels: Sequence[str]) -> Optional[dict]:
    X, y = _stack_movies(movies, channels)
    return fit(X, y)


def held_out(movies: Sequence[dict], channels: Sequence[str]) -> Optional[dict]:
    """Leave each movie out in turn, fit on the others, score on the one left out.
    {right, n, kept_right, kept_n, out_right, out_n, movies} over the movies that
    could be scored; None when no movie could (too few answers without it)."""
    tot = dict(right=0, n=0, kept_right=0, kept_n=0, out_right=0, out_n=0, movies=0)
    for i, m in enumerate(movies):
        kept = np.asarray(m.get("kept") or [], int)
        X = matrix(m.get("feat") or {}, channels)
        if not kept.size or X.shape[0] != kept.size:
            continue
        model = fit_movies([o for j, o in enumerate(movies) if j != i], channels)
        if model is None:
            continue
        guess = predict(model, X) >= 0.5
        yes = kept == 1
        tot["movies"] += 1
        tot["n"] += int(kept.size)
        tot["right"] += int((guess == yes).sum())
        tot["kept_n"] += int(yes.sum())
        tot["kept_right"] += int((guess & yes).sum())
        tot["out_n"] += int((~yes).sum())
        tot["out_right"] += int((~guess & ~yes).sum())
    return tot if tot["movies"] else None


def held_out_text(res: Optional[dict]) -> str:
    """'On analyses it had not seen: right for 52 of 60 cells (45 of 48 you kept, 7
    of 12 you left out).'"""
    if not res:
        return ("Too few answers to test it on an analysis it had not seen (it needs "
                f"{MIN_CELLS} cells, at least {MIN_EACH} kept and {MIN_EACH} left out, "
                "without the one it is tested on).")
    return (f"Tested on each analysis after learning only from the others: right for "
            f"{res['right']} of {res['n']} cells ({res['kept_right']} of {res['kept_n']} you "
            f"kept, {res['out_right']} of {res['out_n']} you left out).")


# ======================================================================
#  Which cells to ask
# ======================================================================
def choose(p: Optional[np.ndarray], n: int, unusual: Sequence[int] = (), key: str = "",
           max_ask: int = MAX_ASK, spot: int = SPOT) -> dict:
    """What happens to the n cells of a movie.

    p: the rule's chance per cell (None: nothing learned yet). unusual: the cells
    the plain checks find unusual, most unusual first (used when p is None).
    {keep: the guess per cell (bool), ask: cells asked one by one, in the order
    asked, spot: which of those are spot checks, learned: was a rule used}."""
    n = int(n)
    if p is None:
        ask = [int(i) for i in unusual if 0 <= int(i) < n][:max_ask]
        return dict(keep=np.ones(n, bool), ask=ask, spot=[], learned=False, p=None)
    p = np.asarray(p, float).ravel()[:n]
    keep = p >= 0.5
    unsure = [int(i) for i in np.argsort(np.abs(p - 0.5), kind="stable")
              if SURE_LO < p[i] < SURE_HI][:max_ask]
    rng = np.random.default_rng(int(hashlib.sha1(str(key).encode("utf-8")).hexdigest()[:8], 16))
    sure = [i for i in range(n) if i not in set(unsure)]
    spots = sorted(int(i) for i in rng.choice(sure, size=min(int(spot), len(sure)),
                                              replace=False)) if sure and spot > 0 else []
    ask = unsure + spots
    order = rng.permutation(len(ask)) if ask else []
    return dict(keep=keep, ask=[ask[int(i)] for i in order], spot=spots, learned=True, p=p)


# ======================================================================
#  Earlier analyses
# ======================================================================
HOW_HAND, HOW_CHECKED, HOW_AUTO = "picked by hand", "checked by hand", \
    "auto-detect, never checked"
HOW_OTHER, HOW_GONE, HOW_SMART = "another compartment", "movie not on this computer", \
    "done with smart detect"
HOW_UNKNOWN = "not known if checked"


def look_at_run(run_path, comp: str) -> Optional[dict]:
    """What an earlier analysis holds, for the list: {path, saved, channels, um,
    comps, t0, kept, left_out, how, nd2_path, key, name}. how: HOW_HAND (at least
    half of its cells were added by hand), HOW_CHECKED (found by AUTO-DETECT, and a
    cell was left out, removed or added by hand), HOW_AUTO (neither), HOW_OTHER (it
    has no ROI of this compartment) or HOW_UNKNOWN. A run says how it was made from
    4.5 on (state 'made': cells added / removed by hand - the ROIs themselves do not
    tell: AUTO-DETECT in the window makes them like a click does). An older run is
    HOW_CHECKED when a cell is left out in it, else HOW_UNKNOWN. None: not a
    readable analysis."""
    from . import roifile
    try:
        state, comps = roifile.load_roi_state(run_path)
        anchors, _bg, _shape, seg = roifile.load_roi_file(run_path)
    except Exception:                                              # noqa: BLE001
        return None
    if not state:
        return None
    exp = state.get("exp") if isinstance(state.get("exp"), dict) else {}
    fp = state.get("fingerprint") if isinstance(state.get("fingerprint"), dict) else {}
    out = dict(path=str(run_path), saved=str(state.get("saved") or ""),
               channels=[str(c) for c in (state.get("channels") or exp.get("channels") or [])],
               um=float(exp.get("um_per_px") or 0.0), comps=sorted(comps),
               t0=int(state.get("t0") if state.get("t0") is not None else max(0, (seg or 1) - 1)),
               nd2_path=str(state.get("nd2_path") or ""), key=str(fp.get("quick") or ""),
               name=str(state.get("nd2") or ""), kept=0, left_out=0, how=HOW_OTHER,
               smart=bool(state.get("smart")))
    rois = [r for r in (comps.get(comp) or [])]
    cells = [k for k, r in enumerate(rois) if r is not None and r.area]
    if not cells:
        return out
    excl = {int(k) for k in ((state.get("excl") or {}).get(comp) or [])}
    out["left_out"] = len([k for k in cells if k in excl])
    out["kept"] = len(cells) - out["left_out"]
    made = state.get("made") if isinstance(state.get("made"), dict) else None
    if out["smart"]:
        out["how"] = HOW_SMART
    elif made is not None:                     # 4.5 on: the run says how it was made
        by_hand = min(len(cells), int(made.get("hand") or 0))
        if by_hand * 2 >= len(cells):
            out["how"] = HOW_HAND
        elif by_hand or int(made.get("removed") or 0) or out["left_out"]:
            out["how"] = HOW_CHECKED
        else:
            out["how"] = HOW_AUTO
    elif out["left_out"]:                      # an earlier PeterPiper: only this is known
        out["how"] = HOW_CHECKED
    else:
        out["how"] = HOW_UNKNOWN
    return out


def example_from_run(run_path, nd2_path, comp: str, channel: str, settings=None,
                     progress: ProgressFn = None) -> dict:
    """One earlier analysis as cells with answers (for Memory.add_movie): its ROIs of
    this compartment (kept, or left out where you had unticked them) plus what
    AUTO-DETECT outlines on the same frame and you did not have (left out). The
    .nd2 is only read (one frame)."""
    from . import manual, roifile
    from .config import Settings
    from .nd2io import open_source
    state, comps = roifile.load_roi_state(run_path)
    state = state or {}
    rois = comps.get(comp) or []
    excl = {int(k) for k in ((state.get("excl") or {}).get(comp) or [])}
    pairs = [(k, r) for k, r in enumerate(rois) if r is not None and r.area]
    if not pairs:
        raise ValueError("no ROI of this compartment")
    t0 = int(state.get("t0") or 0)
    src = open_source(str(nd2_path))
    try:
        stack = np.asarray(src.frame(t0))
        channels = [str(c) for c in src.channels]
        um = float(src.um_per_px)
    finally:
        try:
            src.close()
        except Exception:                                          # noqa: BLE001
            pass
    if channel not in channels:
        raise ValueError(f"the movie has no channel {channel}")
    mine = [r for _k, r in pairs]
    extra = manual.auto_select(stack[channels.index(channel)], comp, um, settings or Settings(),
                               [], list(mine), None, progress)
    feat = features(stack, mine + list(extra), channels, um)
    fp = state.get("fingerprint") if isinstance(state.get("fingerprint"), dict) else {}
    return dict(key=str(fp.get("quick") or str(nd2_path)), name=Path(str(nd2_path)).name,
                feat=feat, kept=[0 if k in excl else 1 for k, _r in pairs] + [0] * len(extra),
                run=str(run_path))


def earlier_analyses(mem: Memory, progress: ProgressFn = None) -> List[dict]:
    """Your earlier analyses of movies with this kind's channels, newest first: the
    best analysis per movie (history.best_analysis), each as look_at_run() says,
    with `tick` (ticked to begin with: this compartment, picked or checked by hand,
    the movie still here) and `nd2` (where the movie is now, '' = not found).
    Movies this memory has learned from already are not listed."""
    from . import history
    try:
        idx = history._load_index()
    except Exception:                                              # noqa: BLE001
        return []
    want = sorted(str(c) for c in mem.channels)
    ents = [e for e in idx.values() if isinstance(e, dict)]
    out = []
    for i, ent in enumerate(ents):
        if progress and not progress(i / max(1, len(ents)), "Reading your earlier analyses ..."):
            break
        runs = [dict(r, path=history.resolve(r.get("path") or ""))
                for r in ent.get("runs") or [] if isinstance(r, dict)]
        runs = [r for r in runs if r["path"] and Path(r["path"]).exists()]
        best = history.best_analysis(runs)
        if not best:
            continue
        row = look_at_run(best, mem.comp)
        if row is None or sorted(row["channels"]) != want:
            continue
        if row["how"] == HOW_SMART or mem.has_movie(row["key"]):
            continue
        nd2 = next((p for p in [row["nd2_path"]] + list(reversed(ent.get("paths") or []))
                    if p and Path(history.resolve(p)).exists()), "")
        row["nd2"] = history.resolve(nd2) if nd2 else ""
        if row["how"] != HOW_OTHER and not row["nd2"]:
            row["how"] = HOW_GONE
        row["tick"] = row["how"] in (HOW_HAND, HOW_CHECKED)
        row["can"] = row["how"] in (HOW_HAND, HOW_CHECKED, HOW_AUTO, HOW_UNKNOWN)
        out.append(row)
    out.sort(key=lambda r: r["saved"], reverse=True)
    return out
